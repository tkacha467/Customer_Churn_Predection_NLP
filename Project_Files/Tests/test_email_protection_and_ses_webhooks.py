"""Comprehensive tests for email suppression, intelligent retry classification, and secure SNS webhooks."""

from __future__ import annotations

import base64
import concurrent.futures
import datetime
import json
import smtplib
import sqlite3
import time
import uuid

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.x509.oid import NameOID
from fastapi.testclient import TestClient

from backend.app.api import ses_webhooks
from backend.app.core.auth.auth import ADMIN_COOKIE, OWNER_COOKIE, get_store, hash_password, hash_token
from backend.app.core.database.storage import ReviewStore
from backend.app.core.email_delivery import (
    EmailConfigurationError,
    EmailPermanentFailure,
    EmailTransientFailure,
    send_email,
)
from backend.app.core.email_outbox import dispatch_outbox_item, enqueue_email
from backend.app.core.email_suppression import (
    get_email_protection_metrics,
    is_email_suppressed,
    record_email_suppression,
)
from backend.app.main import app
from scripts.migrate_email_protection import migrate_email_protection

TEST_TOPIC_ARN = "arn:aws:sns:ap-south-1:564931231177:vajra-ses-feedback"
TEST_CERT_URL = "https://sns.ap-south-1.amazonaws.com/SimpleNotificationService-test.pem"


def _make_self_signed_cert():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "sns.ap-south-1.amazonaws.com")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=30))
        .sign(key, hashes.SHA256())
    )
    pem = cert.public_bytes(serialization.Encoding.PEM)
    return key, pem


def _sign_sns_payload(key, payload: dict, version: str = "2") -> dict:
    p = dict(payload)
    p["SignatureVersion"] = version
    p["SigningCertURL"] = TEST_CERT_URL
    canonical = ses_webhooks.build_sns_canonical_message(p).encode("utf-8")
    algo = hashes.SHA256() if version == "2" else hashes.SHA1()
    sig = key.sign(canonical, padding.PKCS1v15(), algo)
    p["Signature"] = base64.b64encode(sig).decode("ascii")
    return p


@pytest.fixture()
def email_env(tmp_path, monkeypatch):
    db_path = tmp_path / "email_prot.sqlite3"
    store = ReviewStore(str(db_path))
    monkeypatch.setenv("SES_FEEDBACK_TOPIC_ARN", TEST_TOPIC_ARN)
    monkeypatch.setenv("ENVIRONMENT", "test")

    key, pem = _make_self_signed_cert()
    ses_webhooks._CERT_CACHE.clear()
    monkeypatch.setattr(ses_webhooks, "get_sns_certificate_pem", lambda url: pem if ses_webhooks.validate_sns_url(url, require_pem=True) else b"")

    admin = store.create_user("vajra.techworks@gmail.com", hash_password("AdminPass!123"), "Admin", 1, 1)
    owner = store.create_user("owner@vajra.test", hash_password("OwnerPass!123"), "Owner", 1, 0)
    now = time.time()
    with store._connect() as db:
        db.execute(
            "INSERT INTO tenants (id, business_name, status, slug, created_at, updated_at) VALUES ('biz1', 'Biz One', 'active', 'biz-one', ?, ?)",
            (now, now),
        )
        db.execute(
            "INSERT INTO tenant_memberships (tenant_id, user_id, role, created_at) VALUES ('biz1', ?, 'owner', ?)",
            (owner["id"], now),
        )
        db.commit()
    adm_tok = "adm_tok_" + uuid.uuid4().hex
    own_tok = "own_tok_" + uuid.uuid4().hex
    store.create_session(hash_token(adm_tok), admin["id"], "biz1", now + 3600, session_id="sa1", session_scope="platform_admin", last_activity_at=now, absolute_expires_at=now + 7200)
    store.create_session(hash_token(own_tok), owner["id"], "biz1", now + 3600, session_id="so1", session_scope="owner", last_activity_at=now, absolute_expires_at=now + 7200)

    monkeypatch.setattr("backend.app.core.auth.auth.get_store", lambda: store)
    monkeypatch.setattr("backend.app.api.ses_webhooks.get_store", lambda: store)
    app.dependency_overrides[get_store] = lambda: store
    try:
        yield {"store": store, "db_path": str(db_path), "key": key, "pem": pem, "adm_tok": adm_tok, "own_tok": own_tok}
    finally:
        app.dependency_overrides.clear()
        ses_webhooks._CERT_CACHE.clear()


def test_permanent_bounce_complaint_and_simulator_isolation(email_env):
    store = email_env["store"]
    key = email_env["key"]
    c = TestClient(app)

    # 1. Permanent bounce -> suppressed & future delivery prevented
    bounce_msg = {
        "eventType": "Bounce",
        "mail": {"messageId": "ses-msg-1"},
        "bounce": {
            "bounceType": "Permanent",
            "feedbackId": "fb-bounce-1",
            "bouncedRecipients": [{"emailAddress": "DeadUser@Example.COM"}],
        },
    }
    payload = _sign_sns_payload(key, {
        "Type": "Notification",
        "MessageId": "sns-perm-1",
        "TopicArn": TEST_TOPIC_ARN,
        "Timestamp": "2026-12-24T10:00:00.000Z",
        "Message": json.dumps(bounce_msg),
    })
    r = c.post("/api/webhooks/ses/feedback", json=payload)
    assert r.status_code == 200 and r.json()["suppressed_count"] == 1

    with store._connect() as db:
        sup = is_email_suppressed(db, "deaduser@example.com")
        assert sup is not None and sup["reason"] == "permanent_bounce"
        out = enqueue_email(
            db,
            idempotency_key="sup-test-1",
            recipient_email="deaduser@example.com",
            template_type="welcome_onboarding",
            subject="Hello",
            body_text="Hi",
            body_html="<p>Hi</p>",
        )
        db.commit()
    res = dispatch_outbox_item(store, out["id"])
    assert res["status"] == "failed" and res.get("suppressed") is True

    # 2. Temporary bounce -> NOT suppressed
    trans_msg = {
        "eventType": "Bounce",
        "mail": {"messageId": "ses-msg-2"},
        "bounce": {
            "bounceType": "Transient",
            "feedbackId": "fb-bounce-2",
            "bouncedRecipients": [{"emailAddress": "temp@example.com"}],
        },
    }
    p_trans = _sign_sns_payload(key, {
        "Type": "Notification",
        "MessageId": "sns-trans-1",
        "TopicArn": TEST_TOPIC_ARN,
        "Timestamp": "2026-12-24T10:01:00.000Z",
        "Message": json.dumps(trans_msg),
    })
    assert c.post("/api/webhooks/ses/feedback", json=p_trans).status_code == 200
    with store._connect() as db:
        assert is_email_suppressed(db, "temp@example.com") is None

    # 3. Complaint -> suppressed
    comp_msg = {
        "eventType": "Complaint",
        "mail": {"messageId": "ses-msg-3"},
        "complaint": {
            "feedbackId": "fb-comp-1",
            "complainedRecipients": [{"emailAddress": "complainer@example.com"}],
        },
    }
    p_comp = _sign_sns_payload(key, {
        "Type": "Notification",
        "MessageId": "sns-comp-1",
        "TopicArn": TEST_TOPIC_ARN,
        "Timestamp": "2026-12-24T10:02:00.000Z",
        "Message": json.dumps(comp_msg),
    })
    assert c.post("/api/webhooks/ses/feedback", json=p_comp).status_code == 200
    with store._connect() as db:
        sup_c = is_email_suppressed(db, "complainer@example.com")
        assert sup_c is not None and sup_c["reason"] == "complaint"

    # 4. Simulator addresses -> excluded from persistent customer suppression
    sim_msg = {
        "eventType": "Bounce",
        "mail": {"messageId": "ses-msg-sim"},
        "bounce": {
            "bounceType": "Permanent",
            "feedbackId": "fb-sim-1",
            "bouncedRecipients": [
                {"emailAddress": "bounce@simulator.amazonses.com"},
                {"emailAddress": "complaint@simulator.amazonses.com"},
            ],
        },
    }
    p_sim = _sign_sns_payload(key, {
        "Type": "Notification",
        "MessageId": "sns-sim-1",
        "TopicArn": TEST_TOPIC_ARN,
        "Timestamp": "2026-12-24T10:03:00.000Z",
        "Message": json.dumps(sim_msg),
    })
    r_sim = c.post("/api/webhooks/ses/feedback", json=p_sim)
    assert r_sim.status_code == 200 and r_sim.json()["suppressed_count"] == 0
    with store._connect() as db:
        assert is_email_suppressed(db, "bounce@simulator.amazonses.com") is None


def test_sns_security_ssrf_signature_replay_and_cloudwatch(email_env, monkeypatch):
    store = email_env["store"]
    key = email_env["key"]
    c = TestClient(app)

    # Invalid signature -> 401
    bad_sig = _sign_sns_payload(key, {
        "Type": "Notification",
        "MessageId": "sns-bad-sig",
        "TopicArn": TEST_TOPIC_ARN,
        "Timestamp": "2026-12-24T10:00:00.000Z",
        "Message": "{}",
    })
    bad_sig["Signature"] = base64.b64encode(b"tampered").decode("ascii")
    assert c.post("/api/webhooks/ses/feedback", json=bad_sig).status_code == 401

    # Unauthorized TopicArn -> 403
    bad_topic = _sign_sns_payload(key, {
        "Type": "Notification",
        "MessageId": "sns-bad-topic",
        "TopicArn": "arn:aws:sns:ap-south-1:111111111111:evil-topic",
        "Timestamp": "2026-12-24T10:00:00.000Z",
        "Message": "{}",
    })
    assert c.post("/api/webhooks/ses/feedback", json=bad_topic).status_code == 403

    # Malicious SigningCertURL / SSRF checks
    for evil_url in (
        "http://sns.ap-south-1.amazonaws.com/cert.pem",
        "https://169.254.169.254/latest/meta-data.pem",
        "https://evil.example.com/cert.pem",
        "https://sns.ap-south-1.amazonaws.com:8443/cert.pem",
        "https://sns.ap-south-1.amazonaws.com/not-a-pem.txt",
    ):
        with pytest.raises(Exception):
            ses_webhooks.validate_sns_url(evil_url, require_pem=True)

    # Redirect blocking in _NoRedirectHandler
    with pytest.raises(ValueError, match="redirects are forbidden"):
        ses_webhooks._NoRedirectHandler().redirect_request(None, None, 302, "Found", {}, "https://evil.example.com")

    # Malformed & oversized payloads
    assert c.post("/api/webhooks/ses/feedback", content=b"{not-json", headers={"Content-Type": "application/json"}).status_code == 400
    assert c.post("/api/webhooks/ses/feedback", content=b"x" * (256 * 1024 + 5)).status_code == 413

    # SubscriptionConfirmation
    confirmed_urls = []
    monkeypatch.setattr(ses_webhooks, "_fetch_sns_url", lambda url, max_bytes=16384: confirmed_urls.append(url) or b"ok")
    sub_pl = _sign_sns_payload(key, {
        "Type": "SubscriptionConfirmation",
        "MessageId": "sns-sub-1",
        "TopicArn": TEST_TOPIC_ARN,
        "Token": "tok-abc",
        "SubscribeURL": "https://sns.ap-south-1.amazonaws.com/?Action=ConfirmSubscription&Token=tok-abc",
        "Timestamp": "2026-12-24T10:00:00.000Z",
        "Message": "You have chosen to subscribe.",
    }, version="1")
    r_sub = c.post("/api/webhooks/ses/feedback", json=sub_pl)
    assert r_sub.status_code == 200 and r_sub.json()["status"] == "confirmed"
    assert len(confirmed_urls) == 1

    # CloudWatch Alarm + DeliveryDelay
    cw_pl = _sign_sns_payload(key, {
        "Type": "Notification",
        "MessageId": "sns-cw-1",
        "TopicArn": TEST_TOPIC_ARN,
        "Subject": "ALARM: BounceRate",
        "Timestamp": "2026-12-24T10:04:00.000Z",
        "Message": json.dumps({"AlarmName": "VAJRA-SES-BounceRate", "NewStateValue": "ALARM"}),
    })
    r_cw = c.post("/api/webhooks/ses/feedback", json=cw_pl)
    assert r_cw.status_code == 200 and r_cw.json()["event_category"] == "cloudwatch_alarm"

    # Duplicate / Concurrent SNS replay protection
    dup_pl = _sign_sns_payload(key, {
        "Type": "Notification",
        "MessageId": "sns-dup-concurrent-1",
        "TopicArn": TEST_TOPIC_ARN,
        "Timestamp": "2026-12-24T10:05:00.000Z",
        "Message": json.dumps({"eventType": "DeliveryDelay", "mail": {"messageId": "m-delay-1"}}),
    })
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        futs = [pool.submit(c.post, "/api/webhooks/ses/feedback", json=dup_pl) for _ in range(2)]
        statuses = sorted(f.result().json()["status"] for f in futs)
    assert statuses == ["duplicate", "processed"]


def test_intelligent_retry_classification_and_admin_suppression_management(email_env, monkeypatch):
    store = email_env["store"]

    # 1. Permanent failure -> fails immediately (attempts=1, no retry)
    monkeypatch.setattr("backend.app.core.email_outbox.send_email", lambda **kw: (_ for _ in ()).throw(EmailPermanentFailure("Rejected")))
    with store._connect() as db:
        out_p = enqueue_email(db, idempotency_key="cls-perm", recipient_email="p@example.com", template_type="t", subject="S", body_text="B", body_html="<p>B</p>")
        db.commit()
    r_p = dispatch_outbox_item(store, out_p["id"])
    assert r_p["status"] == "failed" and r_p["attempts"] == 1 and r_p["category"] == "permanent"

    # 2. Configuration failure -> fails immediately (no repeated retry)
    monkeypatch.setattr("backend.app.core.email_outbox.send_email", lambda **kw: (_ for _ in ()).throw(EmailConfigurationError("AccessDenied")))
    with store._connect() as db:
        out_c = enqueue_email(db, idempotency_key="cls-cfg", recipient_email="c@example.com", template_type="t", subject="S", body_text="B", body_html="<p>B</p>")
        db.commit()
    r_c = dispatch_outbox_item(store, out_c["id"])
    assert r_c["status"] == "failed" and r_c["attempts"] == 1 and r_c["category"] == "configuration"

    # 3. Transient failure -> stays pending for bounded retry
    monkeypatch.setattr("backend.app.core.email_outbox.send_email", lambda **kw: (_ for _ in ()).throw(EmailTransientFailure("Throttling")))
    with store._connect() as db:
        out_t = enqueue_email(db, idempotency_key="cls-tr", recipient_email="t@example.com", template_type="t", subject="S", body_text="B", body_html="<p>B</p>")
        db.commit()
    r_t = dispatch_outbox_item(store, out_t["id"])
    assert r_t["status"] == "pending" and r_t["attempts"] == 1 and r_t["category"] == "transient"

    # 4. SMTP permanent exception classification + SES MessageRejected policy vs recipient
    monkeypatch.setenv("VAJRA_EMAIL_PROVIDER", "smtp")
    monkeypatch.setenv("SMTP_USER", "u")
    monkeypatch.setenv("SMTP_PASS", "p")

    class _DummySMTP:
        def __init__(self, *a, **kw):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def starttls(self, **kw):
            pass
        def login(self, u, p):
            pass
        def send_message(self, *a, **kw):
            raise smtplib.SMTPRecipientsRefused({"x@y.com": (550, b"User unknown")})

    monkeypatch.setattr("smtplib.SMTP", _DummySMTP)
    with pytest.raises(EmailPermanentFailure):
        send_email(recipient="x@y.com", subject="S", body="B")

    # 5. Admin suppression list & audited removal (non-admin rejected)
    with store._connect() as db:
        record_email_suppression(db, email="suppressed@example.com", reason="permanent_bounce", event_reference="ref-1")
        db.commit()

    pub = TestClient(app, base_url="https://testserver")
    assert pub.get("/api/platform/email/suppressions").status_code == 401
    own = TestClient(app, base_url="https://testserver")
    assert own.get("/api/platform/email/suppressions", headers={"Authorization": f"Bearer {email_env['own_tok']}"}).status_code in (401, 403)

    adm = TestClient(app, base_url="https://testserver")
    adm.cookies.set(ADMIN_COOKIE, email_env["adm_tok"])
    lst = adm.get("/api/platform/email/suppressions")
    assert lst.status_code == 200 and len(lst.json()["suppressions"]) == 1
    rem = adm.post("/api/platform/email/suppressions/remove", json={"email": "suppressed@example.com", "reason": "Customer updated mailbox"})
    assert rem.status_code == 200 and rem.json()["removed"] is True
    assert get_email_protection_metrics()["processed_feedback_events"] >= 0


def test_email_protection_migration_idempotency(tmp_path):
    db_file = tmp_path / "pre_mig.sqlite3"
    conn = sqlite3.connect(str(db_file))
    conn.execute("CREATE TABLE users (id TEXT PRIMARY KEY)")
    conn.commit()
    conn.close()

    r1 = migrate_email_protection(str(db_file))
    assert set(r1["applied"]) == {"email_suppressions", "sns_webhook_events"}
    r2 = migrate_email_protection(str(db_file))
    assert r2["applied"] == []


def test_codex_p2_and_fail_closed_topic_arn_regressions(email_env, monkeypatch):
    """Verify 4xx SMTPRecipientsRefused is transient, failed SubscriptionConfirmation stays retryable, and missing TopicArn fails closed."""
    key = email_env["key"]
    c = TestClient(app)

    # 1. Missing SES_FEEDBACK_TOPIC_ARN fails closed (503)
    monkeypatch.delenv("SES_FEEDBACK_TOPIC_ARN", raising=False)
    pl_fc = _sign_sns_payload(key, {
        "Type": "Notification",
        "MessageId": "sns-fail-closed-1",
        "TopicArn": TEST_TOPIC_ARN,
        "Timestamp": "2026-12-24T10:00:00.000Z",
        "Message": "{}",
    })
    assert c.post("/api/webhooks/ses/feedback", json=pl_fc).status_code == 503
    monkeypatch.setenv("SES_FEEDBACK_TOPIC_ARN", TEST_TOPIC_ARN)

    # 2. Failed SubscriptionConfirmation must NOT mark message_id duplicate, so retry succeeds
    attempts = {"n": 0}
    def flaky_confirm(url, max_bytes=16384):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise TimeoutError("SNS confirm timeout")
        return b"ok"
    monkeypatch.setattr(ses_webhooks, "_fetch_sns_url", flaky_confirm)
    sub_pl = _sign_sns_payload(key, {
        "Type": "SubscriptionConfirmation",
        "MessageId": "sns-sub-retry-1",
        "TopicArn": TEST_TOPIC_ARN,
        "Token": "tok-retry",
        "SubscribeURL": "https://sns.ap-south-1.amazonaws.com/?Action=ConfirmSubscription&Token=tok-retry",
        "Timestamp": "2026-12-24T10:00:00.000Z",
        "Message": "Confirm",
    })
    assert c.post("/api/webhooks/ses/feedback", json=sub_pl).status_code == 502
    r_retry = c.post("/api/webhooks/ses/feedback", json=sub_pl)
    assert r_retry.status_code == 200 and r_retry.json()["status"] == "confirmed"

    # 3. 4xx SMTPRecipientsRefused -> EmailTransientFailure (retryable), 5xx -> EmailPermanentFailure
    monkeypatch.setenv("VAJRA_EMAIL_PROVIDER", "smtp")
    monkeypatch.setenv("SMTP_USER", "u")
    monkeypatch.setenv("SMTP_PASS", "p")

    class _Dummy4xxSMTP:
        def __init__(self, *a, **kw):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def starttls(self, **kw):
            pass
        def login(self, u, p):
            pass
        def send_message(self, *a, **kw):
            raise smtplib.SMTPRecipientsRefused({"temp@y.com": (450, b"Mailbox busy")})

    monkeypatch.setattr("smtplib.SMTP", _Dummy4xxSMTP)
    with pytest.raises(EmailTransientFailure):
        send_email(recipient="temp@y.com", subject="S", body="B")

