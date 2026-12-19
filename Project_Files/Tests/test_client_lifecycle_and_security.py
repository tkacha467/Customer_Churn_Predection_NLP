"""Comprehensive Phase 19 tests for automated client onboarding, subscriptions, activation, and tenant recovery."""

from __future__ import annotations

import asyncio
import os
import time
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.app.core.auth.admin_policy import SUPER_ADMIN_EMAIL
from backend.app.core.auth.auth import hash_password
from backend.app.core.auth.login_rate_limit_store import get_redis_client
from backend.app.core.database.storage import ReviewStore
from backend.app.core.email_outbox import REDACTED_MARKER, dispatch_outbox_item
from backend.app.core.subscriptions import process_subscription_reminders
from backend.app.main import app


@pytest.fixture
def lifecycle_env(tmp_path, monkeypatch):
    db_path = tmp_path / "lifecycle.sqlite3"
    sec_db = tmp_path / "sec.sqlite3"
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("REVIEW_DB_PATH", str(db_path))
    monkeypatch.setenv("SECURITY_DB_PATH", str(sec_db))
    monkeypatch.setenv("OWNER_SESSION_SECRET", "test-owner-session-secret-32-characters-min")
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_SECRET", "test-cust-session-secret-32-characters-min")
    monkeypatch.setenv("SECURITY_HMAC_SECRET", "test-security-hmac-secret-32-characters-min")
    monkeypatch.setenv("VAJRA_OTP_HMAC_SECRET", "test-otp-hmac-secret-32-characters-min-1234")
    monkeypatch.setenv("VAJRA_TENANT_OTP_HMAC_SECRET", "test-tenant-otp-hmac-secret-32-chars-min")
    if not os.getenv("REDIS_URL"):
        monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    monkeypatch.setenv("REDIS_FAILURE_POLICY", "fail_closed")
    monkeypatch.setenv("VAJRA_EMAIL_PROVIDER", "smtp")

    store = ReviewStore(db_path)
    store.upsert_tenant({"id": "default_business", "business_name": "Default", "slug": "default-biz", "status": "active"})
    admin_user = store.create_user(
        email=SUPER_ADMIN_EMAIL,
        password_hash=hash_password("SuperAdminPass123!", admin=True),
        display_name="VAJRA Admin",
        is_active=1,
        is_platform_admin=1,
    )
    import hashlib
    admin_tok = "tok_lifecycle_admin_001"
    store.create_session(hashlib.sha256(admin_tok.encode()).hexdigest(), admin_user["id"], "default_business", time.time() + 3600)

    r = get_redis_client()
    if r is not None:
        async def _flush_tenant_keys():
            async for k in r.scan_iter("vajra:tenant-auth:v1:*"):
                await r.delete(k)
        asyncio.run(_flush_tenant_keys())
        import backend.app.core.auth.login_rate_limit_store as rls
        rls._redis_client = None

    return {"store": store, "admin_tok": admin_tok, "admin_pw": "SuperAdminPass123!"}


def test_onboarding_packages_subscriptions_and_welcome_outbox(lifecycle_env):
    store = lifecycle_env["store"]
    admin_headers = {"Authorization": f"Bearer {lifecycle_env['admin_tok']}"}
    sent_emails = []

    def fake_send(*, recipient, subject, body):
        sent_emails.append({"to": recipient, "subject": subject, "body": body})

    with patch("backend.app.core.email_outbox.send_email", side_effect=fake_send):
        with TestClient(app) as client:
            # 1. Product A only, 6 months, paid, no explicit password (activation invite)
            r1 = client.post(
                "/api/platform/tenants",
                headers=admin_headers,
                json={
                    "tenant_id": "synth_prod_a",
                    "business_name": "Synth Prod A Cafe",
                    "owner_email": "owner-a@example.com",
                    "entitlements": ["review_manager"],
                    "plan_code": "starter",
                    "billing_cycle": "6_months",
                    "payment_status": "paid",
                    "send_welcome_email": True,
                },
            )
            assert r1.status_code == 201
            d1 = r1.json()
            assert d1["slug"] == "synth-prod-a-cafe"
            assert d1["login_url"] == "https://vajra-tech.in/b/synth-prod-a-cafe/login"
            assert d1["review_url"] == "https://vajra-tech.in/b/synth-prod-a-cafe/review"
            assert d1["activation_status"] == "pending_activation"
            assert d1["welcome_email_status"] == "sent"
            assert d1["subscription"]["status"] == "active"

            # 2. Product B only, Annual, pending payment (not auto-activated)
            r2 = client.post(
                "/api/platform/tenants",
                headers=admin_headers,
                json={
                    "tenant_id": "synth_prod_b",
                    "business_name": "Synth Prod B Studio",
                    "owner_email": "owner-b@example.com",
                    "entitlements": ["digital_card"],
                    "plan_code": "growth",
                    "billing_cycle": "12_months",
                    "payment_status": "pending",
                    "send_welcome_email": True,
                },
            )
            assert r2.status_code == 201
            assert r2.json()["subscription"]["status"] == "pending_payment"

    assert len(sent_emails) == 3
    subjects = [e["subject"] for e in sent_emails]
    assert sum("Welcome to VAJRA" in s for s in subjects) == 2
    assert sum("Payment Receipt" in s for s in subjects) == 1
    assert "Not a GST Tax Invoice" in next(e["body"] for e in sent_emails if "Payment Receipt" in e["subject"])
    assert "Welcome to VAJRA" in sent_emails[0]["subject"]
    assert "/b/synth-prod-a-cafe/activate#token=" in sent_emails[0]["body"]

    # Sensitive body scrubbed from outbox after delivery
    with store._connect() as db:
        row = db.execute("SELECT body_text, status FROM email_outbox WHERE tenant_id = 'synth_prod_a'").fetchone()
        assert row[0] == REDACTED_MARKER
        assert row[1] == "sent"


def test_activation_single_use_replay_change_pw_and_tenant_otp_recovery(lifecycle_env):
    store = lifecycle_env["store"]
    admin_headers = {"Authorization": f"Bearer {lifecycle_env['admin_tok']}"}
    sent_emails = []

    def fake_send(*, recipient, subject, body):
        sent_emails.append({"to": recipient, "subject": subject, "body": body})

    with patch("backend.app.core.email_outbox.send_email", side_effect=fake_send):
        with TestClient(app) as client:
            r = client.post(
                "/api/platform/tenants",
                headers=admin_headers,
                json={
                    "tenant_id": "rajkot_cafe",
                    "business_name": "Rajkot Cafe",
                    "slug": "rajkot-cafe",
                    "owner_email": "rajkot@example.com",
                    "entitlements": ["review_manager", "digital_card"],
                    "plan_code": "business-pro",
                    "billing_cycle": "12_months",
                },
            )
            assert r.status_code == 201

            # Extract activation token from rendered welcome email
            act_body = next(e["body"] for e in sent_emails if "activate#token=" in e["body"])
            token = act_body.split("activate#token=")[1].splitlines()[0].strip()

            # Cross-tenant slug mismatch rejected
            bad_slug = client.post(
                "/api/auth/activate",
                json={"token": token, "new_password": "ClientPass#2026!", "tenant_slug": "other-biz"},
            )
            assert bad_slug.status_code == 403

            # Valid activation succeeds once
            ok_act = client.post(
                "/api/auth/activate",
                json={"token": token, "new_password": "ClientPass#2026!", "tenant_slug": "rajkot-cafe"},
            )
            assert ok_act.status_code == 200

            # Replay rejected
            replay = client.post(
                "/api/auth/activate",
                json={"token": token, "new_password": "AnotherPass#2026!", "tenant_slug": "rajkot-cafe"},
            )
            assert replay.status_code == 400

            # Client login succeeds and cannot access platform admin
            login_res = client.post(
                "/api/auth/login",
                json={"email": "rajkot@example.com", "password": "ClientPass#2026!", "tenant_id": "rajkot_cafe"},
            )
            assert login_res.status_code == 200
            assert client.get("/api/platform/tenants").status_code == 403

            # Change password: reject wrong current password & unchanged password
            assert client.post(
                "/api/auth/change-password",
                json={"current_password": "WrongPassword1!", "new_password": "NewClientPass#2026!"},
            ).status_code == 400
            assert client.post(
                "/api/auth/change-password",
                json={"current_password": "ClientPass#2026!", "new_password": "ClientPass#2026!"},
            ).status_code == 400

            # Valid change password revokes prior session
            chg = client.post(
                "/api/auth/change-password",
                json={"current_password": "ClientPass#2026!", "new_password": "NewClientPass#2026!"},
            )
            assert chg.status_code == 200
            assert client.get("/api/auth/account-summary").status_code == 401

            # Tenant Forgot Password: unregistered email returns identical generic message, sends NO email
            before_cnt = len(sent_emails)
            unreg = client.post(
                "/api/auth/tenant/recovery/request",
                json={"tenant_slug": "rajkot-cafe", "email": "nobody@example.com"},
            )
            assert unreg.status_code == 200
            assert len(sent_emails) == before_cnt

            # Registered email sends 6-digit OTP
            reg = client.post(
                "/api/auth/tenant/recovery/request",
                json={"tenant_slug": "rajkot-cafe", "email": "rajkot@example.com"},
            )
            assert reg.status_code == 200
            assert len(sent_emails) == before_cnt + 1
            otp_line = [l for l in sent_emails[-1]["body"].splitlines() if "verification code is:" in l][0]
            otp = otp_line.split(":")[-1].strip()

            # Resend within cooldown returns 429
            assert client.post(
                "/api/auth/tenant/recovery/request",
                json={"tenant_slug": "rajkot-cafe", "email": "rajkot@example.com"},
            ).status_code == 429

            # Wrong OTP rejected
            assert client.post(
                "/api/auth/tenant/recovery/verify",
                json={"tenant_slug": "rajkot-cafe", "email": "rajkot@example.com", "otp": "000000"},
            ).status_code == 400

            # Correct OTP issues single-use reset_token; OTP replay rejected
            ver = client.post(
                "/api/auth/tenant/recovery/verify",
                json={"tenant_slug": "rajkot-cafe", "email": "rajkot@example.com", "otp": otp},
            )
            assert ver.status_code == 200
            reset_token = ver.json()["reset_token"]
            assert client.post(
                "/api/auth/tenant/recovery/verify",
                json={"tenant_slug": "rajkot-cafe", "email": "rajkot@example.com", "otp": otp},
            ).status_code == 400

            # Reset password with single-use reset_token; replay rejected; old password rejected
            rst = client.post(
                "/api/auth/tenant/recovery/reset",
                json={"tenant_slug": "rajkot-cafe", "email": "rajkot@example.com", "reset_token": reset_token, "new_password": "ResetPass#2026!"},
            )
            assert rst.status_code == 200
            assert client.post(
                "/api/auth/tenant/recovery/reset",
                json={"tenant_slug": "rajkot-cafe", "email": "rajkot@example.com", "reset_token": reset_token, "new_password": "ResetPass2#2026!"},
            ).status_code == 400
            assert client.post(
                "/api/auth/login",
                json={"email": "rajkot@example.com", "password": "NewClientPass#2026!", "tenant_id": "rajkot_cafe"},
            ).status_code == 401
            assert client.post(
                "/api/auth/login",
                json={"email": "rajkot@example.com", "password": "ResetPass#2026!", "tenant_id": "rajkot_cafe"},
            ).status_code == 200


def test_outbox_retry_and_subscription_reminders(lifecycle_env):
    store = lifecycle_env["store"]
    admin_headers = {"Authorization": f"Bearer {lifecycle_env['admin_tok']}"}

    with patch("backend.app.core.email_outbox.send_email", side_effect=RuntimeError("SMTP down")):
        with TestClient(app) as client:
            r = client.post(
                "/api/platform/tenants",
                headers=admin_headers,
                json={
                    "tenant_id": "retry_biz",
                    "business_name": "Retry Biz",
                    "owner_email": "retry@example.com",
                    "billing_cycle": "custom",
                    "duration_days": 5,
                },
            )
            assert r.status_code == 201
            assert r.json()["welcome_email_status"] == "pending"

    # Background worker or explicit scheduler queues 7d reminder idempotently (never duplicated)
    sent = []
    with patch("backend.app.core.email_outbox.send_email", side_effect=lambda **kw: sent.append(kw)):
        process_subscription_reminders(store)
        res2 = process_subscription_reminders(store)
        assert len(res2) == 0
    with store._connect() as db:
        cnt = db.execute(
            "SELECT COUNT(*) FROM subscription_notifications WHERE tenant_id = 'retry_biz' AND notification_type = 'reminder_7d'"
        ).fetchone()[0]
        assert cnt == 1


def test_sensitive_outbox_encryption_at_rest_and_expiry_scrubbing(lifecycle_env):
    store = lifecycle_env["store"]
    from backend.app.core.email_outbox import ENC_PREFIX, enqueue_email

    with store._connect() as db:
        out = enqueue_email(
            db,
            idempotency_key="enc_test_1",
            recipient_email="enc@example.com",
            template_type="tenant_password_recovery_otp",
            subject="VAJRA — Secure Password Recovery Request",
            body_text="Your six-digit verification code is: 654321",
            body_html="<p>654321</p>",
            tenant_id="default_business",
            sensitive_redacted=True,
            expires_at=time.time() - 10,  # Already expired
        )
        db.commit()
        raw_body = db.execute("SELECT body_text FROM email_outbox WHERE id = ?", (out["id"],)).fetchone()[0]
        assert raw_body.startswith(ENC_PREFIX)
        assert "654321" not in raw_body

    # Expired sensitive item must NOT be delivered and must be scrubbed
    sent = []
    with patch("backend.app.core.email_outbox.send_email", side_effect=lambda **kw: sent.append(kw)):
        res = dispatch_outbox_item(store, out["id"])
        assert res["status"] == "failed"
    assert len(sent) == 0
    with store._connect() as db:
        scrubbed = db.execute("SELECT body_text FROM email_outbox WHERE id = ?", (out["id"],)).fetchone()[0]
        assert scrubbed == REDACTED_MARKER


def test_unified_dashboard_entitlements_and_cross_tenant_isolation(lifecycle_env):
    admin_headers = {"Authorization": f"Bearer {lifecycle_env['admin_tok']}"}
    with patch("backend.app.core.email_outbox.send_email"):
        with TestClient(app) as client:
            for tid, biz, ents in [
                ("e2e_prod_a", "E2E Prod A", ["review_manager"]),
                ("e2e_prod_b", "E2E Prod B", ["digital_card"]),
                ("e2e_both", "E2E Both", ["review_manager", "digital_card"]),
            ]:
                r = client.post(
                    "/api/platform/tenants",
                    headers=admin_headers,
                    json={
                        "tenant_id": tid,
                        "business_name": biz,
                        "owner_email": f"{tid}@example.com",
                        "owner_password": "UnifiedPass#2026!",
                        "entitlements": ents,
                        "send_welcome_email": False,
                    },
                )
                assert r.status_code == 201

            # Product A only owner: can access review config, rejected (403) on Digital Card & other tenant
            assert client.post(
                "/api/auth/login",
                json={"email": "e2e_prod_a@example.com", "password": "UnifiedPass#2026!", "tenant_id": "e2e_prod_a"},
            ).status_code == 200
            assert client.get("/api/auth/account-summary").status_code == 200
            assert client.get("/api/businesses/e2e_prod_a/profile").status_code == 403
            assert client.get("/api/businesses/e2e_both/review-link").status_code == 200
            assert client.post("/api/businesses/e2e_both/config", json={"business_name": "Hacked"}).status_code == 403

            # Product B only owner: can update Digital Card profile and see on public /card, rejected (403) on Review analytics
            assert client.post(
                "/api/auth/login",
                json={"email": "e2e_prod_b@example.com", "password": "UnifiedPass#2026!", "tenant_id": "e2e_prod_b"},
            ).status_code == 200
            assert client.put(
                "/api/businesses/e2e_prod_b/profile",
                json={"tagline": "Artisanal Roastery", "is_published": True},
            ).status_code == 200
            card_pub = client.get("/api/businesses/e2e_prod_b/card")
            assert card_pub.status_code == 200
            assert card_pub.json()["tagline"] == "Artisanal Roastery"
            assert client.get("/api/reviews/analytics", params={"business_id": "e2e_prod_b"}).status_code == 403

            # Both products owner: can access both Review config and Digital Card profile
            assert client.post(
                "/api/auth/login",
                json={"email": "e2e_both@example.com", "password": "UnifiedPass#2026!", "tenant_id": "e2e_both"},
            ).status_code == 200
            assert client.get("/api/businesses/e2e_both/profile").status_code == 200
            assert client.get("/api/reviews/analytics", params={"business_id": "e2e_both"}).status_code == 200


def test_aesgcm_outbox_fail_closed_superseded_otp_and_worker_recovery(lifecycle_env, monkeypatch):
    from backend.app.core.email_outbox import (
        ENC_PREFIX,
        REDACTED_MARKER,
        cancel_pending_by_type,
        decrypt_sensitive_body,
        encrypt_sensitive_body,
        enqueue_email,
        process_pending_outbox,
    )

    store = lifecycle_env["store"]
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("VAJRA_OUTBOX_ENCRYPTION_KEY", raising=False)
    try:
        try:
            encrypt_sensitive_body("OTP 123456")
            assert False, "Expected fail-closed RuntimeError when VAJRA_OUTBOX_ENCRYPTION_KEY is missing in production"
        except RuntimeError:
            pass
    finally:
        monkeypatch.setenv("ENVIRONMENT", "test")

    monkeypatch.setenv("VAJRA_OUTBOX_ENCRYPTION_KEY", "independent-outbox-aesgcm-key-32-chars-minimum!")
    ct = encrypt_sensitive_body("Secret OTP 654321")
    assert ct.startswith(ENC_PREFIX)
    assert "654321" not in ct
    assert decrypt_sensitive_body(ct) == "Secret OTP 654321"

    # Superseded OTP cancellation & stale 'processing' worker recovery
    now = time.time()
    with store._connect() as db:
        m1 = enqueue_email(
            db,
            idempotency_key="sup_otp_1",
            recipient_email="sup@example.com",
            template_type="tenant_password_recovery_otp",
            subject="OTP 1",
            body_text="Your code is 111111",
            body_html="<p>111111</p>",
            tenant_id="t1",
            sensitive_redacted=True,
            expires_at=now + 300,
        )
        m2 = enqueue_email(
            db,
            idempotency_key="rec_interrupted_1",
            recipient_email="rec@example.com",
            template_type="welcome_activation",
            subject="Welcome",
            body_text="Hello recovered",
            body_html="<p>Hello recovered</p>",
            tenant_id="t1",
            sensitive_redacted=False,
        )
        # Simulate worker crash mid-processing 200 seconds ago
        db.execute("UPDATE email_outbox SET status='processing', updated_at=? WHERE id=?", (now - 200, m2["id"]))
        cancelled = cancel_pending_by_type(
            db,
            recipient_email="sup@example.com",
            template_type="tenant_password_recovery_otp",
            tenant_id="t1",
        )
        assert cancelled == 1
        db.commit()

    with patch("backend.app.core.email_outbox.send_email") as mock_send:
        process_pending_outbox(store, limit=10)
        assert mock_send.call_count == 1
        assert mock_send.call_args.kwargs["recipient"] == "rec@example.com"

    with store._connect() as db:
        row1 = db.execute("SELECT status, body_text FROM email_outbox WHERE id=?", (m1["id"],)).fetchone()
        row2 = db.execute("SELECT status FROM email_outbox WHERE id=?", (m2["id"],)).fetchone()
        assert tuple(row1) == ("failed", REDACTED_MARKER)
        assert tuple(row2) == ("sent",)
