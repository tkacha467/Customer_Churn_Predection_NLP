"""Mandatory security, concurrency, and reconciliation tests for Phase 4B controlled live checkout."""

from __future__ import annotations

import secrets
import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from backend.app.core import razorpay_billing as rzp
from backend.app.core.auth.auth import ADMIN_COOKIE, hash_password, hash_token
from backend.app.core.database.storage import ReviewStore
from backend.app.main import app


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("JWT_SECRET", "S" * 48)
    monkeypatch.setenv("ADMIN_JWT_SECRET", "A" * 48)
    monkeypatch.setenv("RAZORPAY_ENABLED", "false")
    monkeypatch.setenv("RAZORPAY_PRIVATE_CHECKOUT_ENABLED", "true")
    monkeypatch.setenv("RAZORPAY_MODE", "test")
    key_secret = secrets.token_hex(16)
    wh_secret = secrets.token_hex(16)
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_unitkey00002")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", key_secret)
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", wh_secret)
    monkeypatch.setenv("PRIMARY_PLATFORM_DOMAIN", "localhost:8443")

    db_path = tmp_path / "controlled.sqlite3"
    links_path = tmp_path / "links.json"
    links_path.write_text('{"businesses": {}}', encoding="utf-8")
    monkeypatch.setenv("REVIEW_DB_PATH", str(db_path))
    monkeypatch.setenv("VAJRA_OUTBOX_ENCRYPTION_KEY", "a" * 64)
    monkeypatch.setattr("backend.app.core.tenants.google_reviews.CONFIG_FILE", links_path)
    store = ReviewStore(str(db_path))

    monkeypatch.setattr("backend.app.core.auth.auth.get_store", lambda: store)
    monkeypatch.setattr("backend.app.api.razorpay_routes.get_store", lambda: store)
    monkeypatch.setattr("backend.app.api.admin_tenant_routes.get_store", lambda: store)
    monkeypatch.setattr("backend.app.api.tenant_service.get_store", lambda: store)
    monkeypatch.setattr("backend.app.core.email_outbox.process_pending_outbox", lambda *a, **k: {"sent": 0})

    admin = store.create_user("vajra.techworks@gmail.com", hash_password("AdminPass!1234"), "Admin", 1, 1)
    admin_tok = "adm_" + "x" * 40
    now = time.time()
    store.create_session(
        hash_token(admin_tok),
        admin["id"],
        "default_business",
        now + 3600,
        session_id="sad1",
        session_scope="platform_admin",
        last_activity_at=now,
        absolute_expires_at=now + 7200,
    )

    owner = store.create_user("normal@example.com", hash_password("OwnerPass!1234"), "Normal", 1, 0)
    owner_tok = "own_" + "y" * 40
    store.create_session(
        hash_token(owner_tok),
        owner["id"],
        "default_business",
        now + 3600,
        session_id="sown1",
        session_scope="owner",
        last_activity_at=now,
        absolute_expires_at=now + 7200,
    )

    return {"store": store, "admin_tok": admin_tok, "owner_tok": owner_tok, "key_secret": key_secret}


def _mock_razorpay_client(monkeypatch, order_id="order_rzp_priv_1", payment_id="pay_rzp_priv_1", amount_paise=99900):
    client = MagicMock()
    counter = {"n": 0}

    def create_order(payload):
        counter["n"] += 1
        return {"id": f"{order_id}_{counter['n']}", "amount": payload["amount"], "currency": "INR"}

    client.order.create.side_effect = create_order
    client.order.fetch.return_value = {
        "id": f"{order_id}_1",
        "status": "paid",
        "amount": amount_paise,
        "amount_paid": amount_paise,
        "currency": "INR",
    }
    client.payment.fetch.return_value = {
        "id": payment_id,
        "order_id": f"{order_id}_1",
        "status": "captured",
        "amount": amount_paise,
        "currency": "INR",
    }
    monkeypatch.setattr(rzp, "get_razorpay_client", lambda: client)
    return client


def _issue_grant(admin_client, **overrides):
    payload = {
        "allowed_email": "canary@example.com",
        "allowed_slug": "canary-biz",
        "allowed_plan_code": "starter",
        "allowed_billing_cycle": "12_months",
        "ttl_seconds": 900,
        "max_orders": 1,
        **overrides,
    }
    res = admin_client.post("/api/platform/billing/razorpay/private-grants", json=payload)
    assert res.status_code == 200, res.text
    return res.json()


def _verify_otp(store, headers, email="canary@example.com"):
    c = TestClient(app)
    r1 = c.post("/api/billing/razorpay/email/request-otp", json={"email": email}, headers=headers)
    assert r1.status_code == 200, r1.text
    with store._connect() as db:
        row = db.execute("SELECT id FROM checkout_email_verifications WHERE email = ? ORDER BY created_at DESC LIMIT 1", (email,)).fetchone()
    # Replace otp_hash with known test OTP '123456'
    with store._connect() as db:
        db.execute("UPDATE checkout_email_verifications SET otp_hash = ? WHERE id = ?", (rzp._hash_secret(f"{email}:123456"), row[0]))
        db.commit()
    r2 = c.post("/api/billing/razorpay/email/verify-otp", json={"email": email, "otp": "123456"}, headers=headers)
    assert r2.status_code == 200, r2.text
    return r2.json()["onboarding_verification_token"]


def test_public_disabled_and_unauthorized_private_checkout_rejected(env):
    c = TestClient(app)
    cfg = c.get("/api/billing/razorpay/config").json()
    assert cfg["enabled"] is False
    assert cfg["key_id"] == ""

    assert c.post("/api/billing/razorpay/email/request-otp", json={"email": "canary@example.com"}).status_code == 503
    assert c.post(
        "/api/billing/razorpay/create-order",
        json={
            "plan_code": "starter",
            "billing_cycle": "12_months",
            "owner_email": "canary@example.com",
            "owner_name": "Canary",
            "business_name": "Canary Biz",
            "requested_slug": "canary-biz",
            "idempotency_key": "idem_pub_0001",
            "onboarding_verification_token": "tok",
        },
    ).status_code == 503

    # Non-admin cannot issue grant
    owner_c = TestClient(app)
    owner_c.cookies.set(ADMIN_COOKIE, env["owner_tok"])
    assert owner_c.post(
        "/api/platform/billing/razorpay/private-grants",
        json={"allowed_email": "a@b.com", "allowed_slug": "abc-biz", "allowed_plan_code": "starter"},
    ).status_code in (401, 403)

    # Invalid grant header rejected
    assert c.post(
        "/api/billing/razorpay/email/request-otp",
        json={"email": "canary@example.com"},
        headers={"X-Private-Checkout-Grant": "bogus-grant"},
    ).status_code == 403


def test_expired_revoked_and_scope_mismatch_rejected(env, monkeypatch):
    _mock_razorpay_client(monkeypatch)
    adm = TestClient(app, base_url="https://testserver")
    adm.cookies.set(ADMIN_COOKIE, env["admin_tok"])

    grant = _issue_grant(adm)
    headers = {"X-Private-Checkout-Grant": grant["grant_token"]}
    verif_tok = _verify_otp(env["store"], headers)

    pub = TestClient(app)
    # Wrong email on OTP
    assert pub.post("/api/billing/razorpay/email/request-otp", json={"email": "other@example.com"}, headers=headers).status_code == 403

    # Mismatched slug / plan / email on create-order
    base_order = {
        "plan_code": "starter",
        "billing_cycle": "12_months",
        "owner_email": "canary@example.com",
        "owner_name": "Canary",
        "business_name": "Canary Biz",
        "requested_slug": "wrong-slug",
        "idempotency_key": "idem_mismatch_001",
        "onboarding_verification_token": verif_tok,
    }
    assert pub.post("/api/billing/razorpay/create-order", json=base_order, headers=headers).status_code == 403
    assert pub.post("/api/billing/razorpay/create-order", json={**base_order, "requested_slug": "canary-biz", "plan_code": "growth"}, headers=headers).status_code == 403

    # Revoked grant rejected
    assert adm.post(f"/api/platform/billing/razorpay/private-grants/{grant['grant_id']}/revoke").status_code == 200
    assert pub.post("/api/billing/razorpay/create-order", json={**base_order, "requested_slug": "canary-biz"}, headers=headers).status_code == 403

    # Expired grant rejected
    grant2 = _issue_grant(adm)
    with env["store"]._connect() as db:
        db.execute("UPDATE private_checkout_grants SET expires_at = ? WHERE id = ?", (time.time() - 5, grant2["grant_id"]))
        db.commit()
    assert pub.post(
        "/api/billing/razorpay/email/request-otp",
        json={"email": "canary@example.com"},
        headers={"X-Private-Checkout-Grant": grant2["grant_token"]},
    ).status_code == 403


def test_concurrent_order_limit_and_idempotent_replay_and_post_expiry_reconciliation(env, monkeypatch):
    client = _mock_razorpay_client(monkeypatch)
    adm = TestClient(app, base_url="https://testserver")
    adm.cookies.set(ADMIN_COOKIE, env["admin_tok"])
    grant = _issue_grant(adm, max_orders=1)
    headers = {"X-Private-Checkout-Grant": grant["grant_token"]}

    # Verify config returns enabled=True only with valid grant
    pub = TestClient(app)
    assert pub.get("/api/billing/razorpay/config").json()["enabled"] is False
    cfg_ok = pub.get("/api/billing/razorpay/config", headers=headers).json()
    assert cfg_ok["enabled"] is True
    assert cfg_ok["private_grant"]["allowed_slug"] == "canary-biz"

    # Verify no secret token leaked in list endpoint
    listed = adm.get("/api/platform/billing/razorpay/private-grants").json()
    assert len(listed) == 1
    assert "grant_token" not in listed[0] and "token_hash" not in listed[0]

    verif_tok = _verify_otp(env["store"], headers)

    # Concurrent create-order with different idempotency keys: only 1 may succeed
    def attempt(idx: int):
        tc = TestClient(app)
        return tc.post(
            "/api/billing/razorpay/create-order",
            json={
                "plan_code": "starter",
                "billing_cycle": "12_months",
                "owner_email": "canary@example.com",
                "owner_name": "Canary",
                "business_name": "Canary Biz",
                "requested_slug": "canary-biz",
                "idempotency_key": f"idem_conc_{idx}_001",
                "onboarding_verification_token": verif_tok,
            },
            headers=headers,
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, [1, 2]))
    codes = sorted([r.status_code for r in results])
    assert codes == [200, 403], [r.text for r in results]
    ok_res = [r.json() for r in results if r.status_code == 200][0]
    assert client.order.create.call_count == 1

    # Idempotent replay with same key works even when max_orders is reached
    idem_key = [f"idem_conc_{i}_001" for i, r in zip([1, 2], results) if r.status_code == 200][0]
    replay = pub.post(
        "/api/billing/razorpay/create-order",
        json={
            "plan_code": "starter",
            "billing_cycle": "12_months",
            "owner_email": "canary@example.com",
            "owner_name": "Canary",
            "business_name": "Canary Biz",
            "requested_slug": "canary-biz",
            "idempotency_key": idem_key,
            "onboarding_verification_token": verif_tok,
        },
        headers=headers,
    )
    assert replay.status_code == 200
    assert replay.json()["idempotent_replay"] is True
    assert replay.json()["order_id"] == ok_res["order_id"]

    # Unauthorized replay without onboarding_verification_token must not reissue checkout_token
    replay_no_tok = pub.post(
        "/api/billing/razorpay/create-order",
        json={
            "plan_code": "starter",
            "billing_cycle": "12_months",
            "owner_email": "canary@example.com",
            "owner_name": "Canary",
            "business_name": "Canary Biz",
            "requested_slug": "canary-biz",
            "idempotency_key": idem_key,
            "onboarding_verification_token": "wrong_tok",
        },
        headers=headers,
    )
    assert replay_no_tok.status_code == 200
    assert "checkout_token" not in replay_no_tok.json()

    # Cross-grant replay (different grant with identical scope) must be rejected (403)
    other_grant = _issue_grant(adm, max_orders=1)
    cross_replay = pub.post(
        "/api/billing/razorpay/create-order",
        json={
            "plan_code": "starter",
            "billing_cycle": "12_months",
            "owner_email": "canary@example.com",
            "owner_name": "Canary",
            "business_name": "Canary Biz",
            "requested_slug": "canary-biz",
            "idempotency_key": idem_key,
            "onboarding_verification_token": verif_tok,
        },
        headers={"X-Private-Checkout-Grant": other_grant["grant_token"]},
    )
    assert cross_replay.status_code == 403

    # Mismatched scope on replay must be rejected (403)
    mismatch_replay = pub.post(
        "/api/billing/razorpay/create-order",
        json={
            "plan_code": "growth",
            "billing_cycle": "12_months",
            "owner_email": "canary@example.com",
            "owner_name": "Canary",
            "business_name": "Canary Biz",
            "requested_slug": "canary-biz",
            "idempotency_key": idem_key,
            "onboarding_verification_token": verif_tok,
        },
        headers=headers,
    )
    assert mismatch_replay.status_code == 403

    # Revoke grant AND disable private checkout feature AFTER order creation, then verify reconciliation still succeeds
    adm.post(f"/api/platform/billing/razorpay/private-grants/{grant['grant_id']}/revoke")
    monkeypatch.setenv("RAZORPAY_PRIVATE_CHECKOUT_ENABLED", "false")
    import hmac, hashlib

    sig = hmac.new(env["key_secret"].encode(), f"{ok_res['razorpay_order_id']}|pay_rzp_priv_1".encode(), hashlib.sha256).hexdigest()
    ver = pub.post(
        "/api/billing/razorpay/verify-payment",
        json={
            "razorpay_order_id": ok_res["razorpay_order_id"],
            "razorpay_payment_id": "pay_rzp_priv_1",
            "razorpay_signature": sig,
        },
        headers={"X-Checkout-Token": replay.json()["checkout_token"]},
    )
    assert ver.status_code == 200, ver.text
    assert ver.json()["provisioning_status"] == "completed"
    assert env["store"].get_tenant("canary-biz") is not None
