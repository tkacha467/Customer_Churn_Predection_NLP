"""Comprehensive tests for Razorpay Standard Checkout, Security Hardening, Webhooks, and Legacy Preservation."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.app.core.auth.admin_policy import SUPER_ADMIN_EMAIL
from backend.app.core.auth.auth import ADMIN_COOKIE, OWNER_COOKIE, hash_password, hash_token
from backend.app.core.database.storage import ReviewStore
from backend.app.core.entitlements.entitlements import check_tenant_entitlement
from backend.app.core.subscriptions import create_subscription_in_tx
from backend.app.core.tenants.google_reviews import GoogleReviewManager
from backend.app.main import app


def _sign_payment(order_id: str, payment_id: str, secret: str) -> str:
    return hmac.new(secret.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()


def _sign_webhook(raw_body: bytes, secret: str) -> str:
    return hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()


def _verify_checkout_email(client: TestClient, email: str) -> str:
    captured_bodies: list[str] = []

    def _capture_send(recipient: str, subject: str, body: str = "", **kwargs):
        captured_bodies.append(body)

    with patch("backend.app.core.email_outbox.send_email", side_effect=_capture_send):
        req_res = client.post("/api/billing/razorpay/email/request-otp", json={"email": email})
    assert req_res.status_code == 200, req_res.text
    assert captured_bodies, "OTP email was not sent"
    match = re.search(r"\b(\d{6})\b", captured_bodies[-1])
    assert match, f"6-digit OTP not found in {captured_bodies[-1]}"
    otp = match.group(1)

    ver_res = client.post("/api/billing/razorpay/email/verify-otp", json={"email": email, "otp": otp})
    assert ver_res.status_code == 200, ver_res.text
    return ver_res.json()["onboarding_verification_token"]


@pytest.fixture
def rzp_env(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "rzp.sqlite3"
    links_path = tmp_path / "links.json"
    links_path.write_text('{"businesses": {}}', encoding="utf-8")

    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("REVIEW_DB_PATH", str(db_path))
    monkeypatch.setenv("RAZORPAY_ENABLED", "true")
    monkeypatch.setenv("RAZORPAY_MODE", "test")
    key_secret = secrets.token_hex(16)
    wh_secret = secrets.token_hex(16)
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_test_unitkey00001")
    monkeypatch.setenv("RAZORPAY_KEY_SECRET", key_secret)
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", wh_secret)
    monkeypatch.setenv("VAJRA_OUTBOX_ENCRYPTION_KEY", "a" * 64)
    monkeypatch.setattr("backend.app.core.tenants.google_reviews.CONFIG_FILE", links_path)

    store = ReviewStore(str(db_path))
    monkeypatch.setattr("backend.app.core.auth.auth.get_store", lambda: store)
    monkeypatch.setattr("backend.app.api.razorpay_routes.get_store", lambda: store)
    monkeypatch.setattr("backend.app.api.admin_tenant_routes.get_store", lambda: store)
    monkeypatch.setattr("backend.app.api.tenant_service.get_store", lambda: store)
    monkeypatch.setattr("backend.app.api.tenant_service.google_review_manager", GoogleReviewManager())

    store.upsert_tenant({"id": "legacy_narta", "business_name": "Legacy Narta", "slug": "legacy-narta", "entitlements": ["review_manager"]})
    store.upsert_tenant({"id": "tenant_b", "business_name": "Tenant B", "slug": "tenant-b", "entitlements": ["review_manager"]})

    admin = store.create_user(SUPER_ADMIN_EMAIL, hash_password("AdminPass!1234", admin=True), "Super Admin", 1, 1)
    owner_b = store.create_user("ownerb@b.test", hash_password("OwnerPass!1234"), "Owner B", 1, 0)
    store.add_membership(admin["id"], "default_business", "owner")
    store.add_membership(owner_b["id"], "tenant_b", "owner")

    now = time.time()
    adm_tok = "adm_rzp_" + "a" * 24
    own_b_tok = "own_rzp_" + "b" * 24
    store.create_session(hash_token(adm_tok), admin["id"], "default_business", now + 3600, session_id="sa_r", session_scope="admin", last_activity_at=now, absolute_expires_at=now + 7200)
    store.create_session(hash_token(own_b_tok), owner_b["id"], "tenant_b", now + 3600, session_id="sb_r", session_scope="owner", last_activity_at=now, absolute_expires_at=now + 7200)

    ac = TestClient(app)
    ac.cookies.set(ADMIN_COOKIE, adm_tok)
    bc = TestClient(app)
    bc.cookies.set(OWNER_COOKIE, own_b_tok)
    return {"store": store, "public": TestClient(app), "admin": ac, "owner_b": bc, "key_secret": key_secret, "wh_secret": wh_secret}


def test_feature_flag_and_mode_isolation(rzp_env, monkeypatch):
    c = rzp_env["public"]
    monkeypatch.setenv("RAZORPAY_ENABLED", "false")
    cfg = c.get("/api/billing/razorpay/config")
    assert cfg.status_code == 200
    assert cfg.json()["enabled"] is False
    assert cfg.json()["key_id"] == ""
    assert (
        c.post(
            "/api/billing/razorpay/create-order",
            json={"plan_code": "starter", "owner_email": "x@y.test", "idempotency_key": "idem_flag_001"},
        ).status_code
        == 503
    )

    monkeypatch.setenv("RAZORPAY_ENABLED", "true")
    monkeypatch.setenv("RAZORPAY_KEY_ID", "rzp_live_forbidden")
    assert (
        c.post(
            "/api/billing/razorpay/create-order",
            json={"plan_code": "starter", "owner_email": "x@y.test", "idempotency_key": "idem_flag_002"},
        ).status_code
        == 500
    )


def test_server_side_entitlements_and_pricing_tamper_guards(rzp_env):
    c = rzp_env["public"]
    token = _verify_checkout_email(c, "entitle@biz.test")

    mock_sdk = MagicMock()
    mock_sdk.order.create.return_value = {"id": "order_ent_001", "amount": 99900, "currency": "INR"}

    with patch("backend.app.core.razorpay_billing.get_razorpay_client", return_value=mock_sdk):
        # Cannot buy Starter and request Business Pro entitlements
        esc = c.post(
            "/api/billing/razorpay/create-order",
            json={
                "plan_code": "starter",
                "entitlements": ["review_manager", "digital_card"],
                "owner_email": "entitle@biz.test",
                "business_name": "Entitle Biz",
                "requested_slug": "entitle-biz",
                "idempotency_key": "idem_esc_001",
                "onboarding_verification_token": token,
            },
        )
        assert esc.status_code == 422

        # Unsupported product rejected
        bad_prod = c.post(
            "/api/billing/razorpay/create-order",
            json={
                "plan_code": "starter",
                "entitlements": ["unknown_module"],
                "owner_email": "entitle@biz.test",
                "business_name": "Entitle Biz",
                "requested_slug": "entitle-biz",
                "idempotency_key": "idem_esc_002",
                "onboarding_verification_token": token,
            },
        )
        assert bad_prod.status_code == 422

        # Extra price/discount/expiry fields rejected
        for extra_field in ({"amount": 100}, {"discount_amount": 500}, {"expires_at": 9999999999}):
            payload = {
                "plan_code": "starter",
                "owner_email": "entitle@biz.test",
                "business_name": "Entitle Biz",
                "requested_slug": "entitle-biz",
                "idempotency_key": "idem_esc_003",
                "onboarding_verification_token": token,
                **extra_field,
            }
            assert c.post("/api/billing/razorpay/create-order", json=payload).status_code == 422

        # Valid Starter without entitlements derives ["review_manager"] authoritatively
        ok = c.post(
            "/api/billing/razorpay/create-order",
            json={
                "plan_code": "starter",
                "owner_email": "entitle@biz.test",
                "business_name": "Entitle Biz",
                "requested_slug": "entitle-biz",
                "idempotency_key": "idem_esc_004",
                "onboarding_verification_token": token,
            },
        )
        assert ok.status_code == 200
        assert ok.json()["entitlements"] == ["review_manager"]
        assert ok.json()["amount_paise"] == 99900


def test_email_verification_and_slug_reservation_security(rzp_env):
    c = rzp_env["public"]

    # Existing user email cannot request onboarding OTP
    assert c.post("/api/billing/razorpay/email/request-otp", json={"email": "ownerb@b.test"}).status_code == 409

    # Checkout without verified email -> 403
    no_tok = c.post(
        "/api/billing/razorpay/create-order",
        json={
            "plan_code": "starter",
            "owner_email": "unverified@biz.test",
            "business_name": "Unverified",
            "requested_slug": "unverified-biz",
            "idempotency_key": "idem_noverif_1",
        },
    )
    assert no_tok.status_code == 403

    # Wrong OTP increments attempts and locks after 5 tries
    with patch("backend.app.core.email_outbox.send_email"):
        assert c.post("/api/billing/razorpay/email/request-otp", json={"email": "lock@biz.test"}).status_code == 200
    for _ in range(5):
        assert c.post("/api/billing/razorpay/email/verify-otp", json={"email": "lock@biz.test", "otp": "000000"}).status_code == 400
    assert c.post("/api/billing/razorpay/email/verify-otp", json={"email": "lock@biz.test", "otp": "000000"}).status_code == 429

    # Token bound to verified email only; cannot be used for another email
    tok_a = _verify_checkout_email(c, "usera@biz.test")
    tok_b = _verify_checkout_email(c, "userb@biz.test")

    mock_sdk = MagicMock()
    mock_sdk.order.create.return_value = {"id": "order_slug_001", "amount": 169900, "currency": "INR"}

    with patch("backend.app.core.razorpay_billing.get_razorpay_client", return_value=mock_sdk):
        # Cross-email token rejected
        assert (
            c.post(
                "/api/billing/razorpay/create-order",
                json={
                    "plan_code": "growth",
                    "owner_email": "userb@biz.test",
                    "business_name": "User B",
                    "requested_slug": "user-b-slug",
                    "idempotency_key": "idem_cross_tok_1",
                    "onboarding_verification_token": tok_a,
                },
            ).status_code
            == 403
        )

        # Reserved platform subdomain rejected (422)
        assert (
            c.post(
                "/api/billing/razorpay/create-order",
                json={
                    "plan_code": "growth",
                    "owner_email": "usera@biz.test",
                    "business_name": "Admin",
                    "requested_slug": "admin",
                    "idempotency_key": "idem_res_sub_1",
                    "onboarding_verification_token": tok_a,
                },
            ).status_code
            == 422
        )

        # Existing tenant slug rejected (409)
        assert (
            c.post(
                "/api/billing/razorpay/create-order",
                json={
                    "plan_code": "growth",
                    "owner_email": "usera@biz.test",
                    "business_name": "Legacy",
                    "requested_slug": "legacy-narta",
                    "idempotency_key": "idem_dup_slug_1",
                    "onboarding_verification_token": tok_a,
                },
            ).status_code
            == 409
        )

        # User A reserves slug 'shared-cafe'
        res_a = c.post(
            "/api/billing/razorpay/create-order",
            json={
                "plan_code": "growth",
                "owner_email": "usera@biz.test",
                "business_name": "Shared Cafe",
                "requested_slug": "shared-cafe",
                "idempotency_key": "idem_shared_a",
                "onboarding_verification_token": tok_a,
            },
        )
        assert res_a.status_code == 200

        # Verification token cannot be replayed on a second order
        assert (
            c.post(
                "/api/billing/razorpay/create-order",
                json={
                    "plan_code": "growth",
                    "owner_email": "usera@biz.test",
                    "business_name": "Another Cafe",
                    "requested_slug": "another-cafe",
                    "idempotency_key": "idem_replay_tok",
                    "onboarding_verification_token": tok_a,
                },
            ).status_code
            == 403
        )

        # User B cannot hijack reserved slug 'shared-cafe'
        res_b = c.post(
            "/api/billing/razorpay/create-order",
            json={
                "plan_code": "growth",
                "owner_email": "userb@biz.test",
                "business_name": "Shared Cafe",
                "requested_slug": "shared-cafe",
                "idempotency_key": "idem_shared_b",
                "onboarding_verification_token": tok_b,
            },
        )
        assert res_b.status_code == 409


def test_order_ownership_polling_and_checkout_token_security(rzp_env):
    c = rzp_env["public"]
    ac = rzp_env["admin"]
    bc = rzp_env["owner_b"]
    tok = _verify_checkout_email(c, "poll@biz.test")

    mock_sdk = MagicMock()
    mock_sdk.order.create.return_value = {"id": "order_poll_001", "amount": 169900, "currency": "INR"}

    with patch("backend.app.core.razorpay_billing.get_razorpay_client", return_value=mock_sdk):
        ord_res = c.post(
            "/api/billing/razorpay/create-order",
            json={
                "plan_code": "growth",
                "owner_email": "poll@biz.test",
                "business_name": "Poll Cafe",
                "requested_slug": "poll-cafe",
                "idempotency_key": "idem_poll_001",
                "onboarding_verification_token": tok,
            },
        )
    assert ord_res.status_code == 200
    oid = ord_res.json()["order_id"]
    chk_tok = ord_res.json()["checkout_token"]

    # Unauthenticated or ?owner_email=... query param alone MUST be rejected (403)
    assert c.get(f"/api/billing/razorpay/orders/{oid}").status_code == 403
    assert c.get(f"/api/billing/razorpay/orders/{oid}?owner_email=poll@biz.test").status_code == 403
    # Cross-tenant owner rejected (403)
    assert bc.get(f"/api/billing/razorpay/orders/{oid}").status_code == 403
    # Valid X-Checkout-Token succeeds (200)
    ok_poll = c.get(f"/api/billing/razorpay/orders/{oid}", headers={"X-Checkout-Token": chk_tok})
    assert ok_poll.status_code == 200
    assert ok_poll.json()["order_id"] == oid
    # Super Admin succeeds (200)
    assert ac.get(f"/api/billing/razorpay/orders/{oid}").status_code == 200


def test_verify_payment_signatures_authorized_failed_captured_and_idempotency(rzp_env):
    c = rzp_env["public"]
    ac = rzp_env["admin"]
    store = rzp_env["store"]
    tok = _verify_checkout_email(c, "pro@biz.test")

    mock_sdk = MagicMock()
    mock_sdk.order.create.return_value = {"id": "order_test_cap1", "amount": 219900, "currency": "INR"}

    with patch("backend.app.core.razorpay_billing.get_razorpay_client", return_value=mock_sdk):
        ord_res = c.post(
            "/api/billing/razorpay/create-order",
            json={
                "plan_code": "business-pro",
                "owner_email": "pro@biz.test",
                "owner_name": "Pro Owner",
                "business_name": "Pro Cafe",
                "requested_slug": "pro-cafe-rzp",
                "idempotency_key": "idem_pro_cap_001",
                "onboarding_verification_token": tok,
            },
        )
        assert ord_res.status_code == 200
        rzp_oid = ord_res.json()["razorpay_order_id"]
        chk_tok = ord_res.json()["checkout_token"]
        hdrs = {"X-Checkout-Token": chk_tok}

        # Missing checkout token rejected (403)
        assert (
            c.post(
                "/api/billing/razorpay/verify-payment",
                json={"razorpay_order_id": rzp_oid, "razorpay_payment_id": "pay_001", "razorpay_signature": "bad_" + "0" * 60},
            ).status_code
            == 403
        )

        # Invalid signature -> 400
        assert (
            c.post(
                "/api/billing/razorpay/verify-payment",
                json={"razorpay_order_id": rzp_oid, "razorpay_payment_id": "pay_001", "razorpay_signature": "bad_" + "0" * 60},
                headers=hdrs,
            ).status_code
            == 400
        )

        valid_sig = _sign_payment(rzp_oid, "pay_001", rzp_env["key_secret"])

        # Authorized but NOT captured -> pending_verification (must NOT provision)
        mock_sdk.payment.fetch.return_value = {"id": "pay_001", "order_id": rzp_oid, "amount": 219900, "currency": "INR", "status": "authorized"}
        mock_sdk.order.fetch.return_value = {"id": rzp_oid, "amount_paid": 0}
        auth_res = c.post(
            "/api/billing/razorpay/verify-payment",
            json={"razorpay_order_id": rzp_oid, "razorpay_payment_id": "pay_001", "razorpay_signature": valid_sig},
            headers=hdrs,
        )
        assert auth_res.status_code == 200 and auth_res.json()["status"] == "pending_verification"
        assert store.get_user_by_email("pro@biz.test") is None

        # Amount mismatch -> 400
        mock_sdk.payment.fetch.return_value = {"id": "pay_001", "order_id": rzp_oid, "amount": 100, "currency": "INR", "status": "captured"}
        assert (
            c.post(
                "/api/billing/razorpay/verify-payment",
                json={"razorpay_order_id": rzp_oid, "razorpay_payment_id": "pay_001", "razorpay_signature": valid_sig},
                headers=hdrs,
            ).status_code
            == 400
        )

        # Captured & paid -> provisions tenant + subscription + receipt + outbox emails
        mock_sdk.payment.fetch.return_value = {"id": "pay_001", "order_id": rzp_oid, "amount": 219900, "currency": "INR", "status": "captured"}
        mock_sdk.order.fetch.return_value = {"id": rzp_oid, "amount_paid": 219900}
        with patch("backend.app.core.email_outbox.send_email"):
            cap_res = c.post(
                "/api/billing/razorpay/verify-payment",
                json={"razorpay_order_id": rzp_oid, "razorpay_payment_id": "pay_001", "razorpay_signature": valid_sig},
                headers=hdrs,
            )
        assert cap_res.status_code == 200
        cd = cap_res.json()
        assert cd["status"] == "paid" and cd["provisioning_status"] == "completed"
        tid = cd["tenant_id"]

        # Duplicate callback -> idempotent, zero duplicate subscriptions
        dup_res = c.post(
            "/api/billing/razorpay/verify-payment",
            json={"razorpay_order_id": rzp_oid, "razorpay_payment_id": "pay_001", "razorpay_signature": valid_sig},
            headers=hdrs,
        )
        assert dup_res.status_code == 200 and dup_res.json()["already_processed"] is True

        subs = ac.get(f"/api/platform/tenants/{tid}/subscriptions").json()
        assert len(subs) == 1
        assert subs[0]["payment_provider"] == "razorpay"
        assert subs[0]["payment_mode"] == "test"
        assert subs[0]["razorpay_order_id"] == rzp_oid
        assert subs[0]["razorpay_payment_id"] == "pay_001"

        # Same payment_id cannot be reused on a second order (409)
        tok2 = _verify_checkout_email(c, "pro2@biz.test")
        mock_sdk.order.create.return_value = {"id": "order_test_cap2", "amount": 219900, "currency": "INR"}
        ord2 = c.post(
            "/api/billing/razorpay/create-order",
            json={
                "plan_code": "business-pro",
                "owner_email": "pro2@biz.test",
                "business_name": "Pro2 Cafe",
                "requested_slug": "pro2-cafe-rzp",
                "idempotency_key": "idem_pro_cap_002",
                "onboarding_verification_token": tok2,
            },
        )
        assert ord2.status_code == 200
        rzp_oid2 = ord2.json()["razorpay_order_id"]
        chk_tok2 = ord2.json()["checkout_token"]
        sig2 = _sign_payment(rzp_oid2, "pay_001", rzp_env["key_secret"])
        mock_sdk.payment.fetch.return_value = {"id": "pay_001", "order_id": rzp_oid2, "amount": 219900, "currency": "INR", "status": "captured"}
        mock_sdk.order.fetch.return_value = {"id": rzp_oid2, "amount_paid": 219900}
        reuse_res = c.post(
            "/api/billing/razorpay/verify-payment",
            json={"razorpay_order_id": rzp_oid2, "razorpay_payment_id": "pay_001", "razorpay_signature": sig2},
            headers={"X-Checkout-Token": chk_tok2},
        )
        assert reuse_res.status_code == 409


def test_webhook_deduplication_out_of_order_and_refund_handling(rzp_env):
    c = rzp_env["public"]
    ac = rzp_env["admin"]
    store = rzp_env["store"]
    tok = _verify_checkout_email(c, "wh@biz.test")

    mock_sdk = MagicMock()
    mock_sdk.order.create.return_value = {"id": "order_wh_001", "amount": 99900, "currency": "INR"}

    with patch("backend.app.core.razorpay_billing.get_razorpay_client", return_value=mock_sdk):
        ord_res = c.post(
            "/api/billing/razorpay/create-order",
            json={
                "plan_code": "starter",
                "owner_email": "wh@biz.test",
                "owner_name": "WH Owner",
                "business_name": "WH Bakery",
                "requested_slug": "wh-bakery-rzp",
                "idempotency_key": "idem_wh_001",
                "onboarding_verification_token": tok,
            },
        )
        assert ord_res.status_code == 200
        rzp_oid = ord_res.json()["razorpay_order_id"]
        internal_oid = ord_res.json()["order_id"]
        chk_tok = ord_res.json()["checkout_token"]

    wh_payload = json.dumps(
        {
            "event": "payment.captured",
            "payload": {"payment": {"entity": {"id": "pay_wh_001", "order_id": rzp_oid, "amount": 99900, "currency": "INR"}}},
        }
    ).encode()

    # Invalid webhook signature -> 401
    assert c.post("/api/billing/razorpay/webhook", content=wh_payload, headers={"X-Razorpay-Signature": "invalid"}).status_code == 401

    wh_sig = _sign_webhook(wh_payload, rzp_env["wh_secret"])

    # Synthetic/forged signed webhook when Razorpay API says payment is NOT captured MUST NOT provision
    mock_sdk.payment.fetch.return_value = {"id": "pay_wh_001", "order_id": rzp_oid, "amount": 99900, "currency": "INR", "status": "authorized"}
    mock_sdk.order.fetch.return_value = {"id": rzp_oid, "amount_paid": 0}
    with patch("backend.app.core.razorpay_billing.get_razorpay_client", return_value=mock_sdk):
        r_unverified = c.post(
            "/api/billing/razorpay/webhook",
            content=wh_payload,
            headers={"X-Razorpay-Signature": wh_sig, "X-Razorpay-Event-Id": "evt_wh_unverified"},
        )
    assert r_unverified.status_code == 200
    assert r_unverified.json()["status"] == "pending_verification"
    assert store.get_user_by_email("wh@biz.test") is None

    # Now Razorpay API confirms payment is captured & paid -> simulate provisioning failure -> payment preserved, provisioning_status='failed'
    mock_sdk.payment.fetch.return_value = {"id": "pay_wh_001", "order_id": rzp_oid, "amount": 99900, "currency": "INR", "status": "captured"}
    mock_sdk.order.fetch.return_value = {"id": rzp_oid, "amount_paid": 99900}
    with patch("backend.app.core.razorpay_billing.get_razorpay_client", return_value=mock_sdk), patch(
        "backend.app.api.tenant_service.onboard_new_tenant", side_effect=RuntimeError("Simulated provisioning outage")
    ):
        r_fail = c.post(
            "/api/billing/razorpay/webhook",
            content=wh_payload,
            headers={"X-Razorpay-Signature": wh_sig, "X-Razorpay-Event-Id": "evt_wh_001"},
        )
    assert r_fail.status_code == 200
    assert r_fail.json()["result"]["status"] == "paid"
    assert r_fail.json()["result"]["provisioning_status"] == "failed"

    # Duplicate webhook event_id -> deduplicated
    r_dup = c.post(
        "/api/billing/razorpay/webhook",
        content=wh_payload,
        headers={"X-Razorpay-Signature": wh_sig, "X-Razorpay-Event-Id": "evt_wh_001"},
    )
    assert r_dup.status_code == 200 and r_dup.json()["deduplicated"] is True

    # Admin retries provisioning safely without charging again -> succeeds!
    with patch("backend.app.core.email_outbox.send_email"):
        r_retry = ac.post(f"/api/billing/razorpay/orders/{internal_oid}/retry-provisioning")
    assert r_retry.status_code == 200
    assert r_retry.json()["provisioning_status"] == "completed"
    sub_id = r_retry.json()["subscription_id"]

    # Out-of-order payment.failed webhook MUST NOT downgrade already-paid order
    fail_payload = json.dumps(
        {
            "event": "payment.failed",
            "payload": {"payment": {"entity": {"id": "pay_wh_old_attempt", "order_id": rzp_oid, "error_description": "Card declined"}}},
        }
    ).encode()
    r_late_fail = c.post(
        "/api/billing/razorpay/webhook",
        content=fail_payload,
        headers={"X-Razorpay-Signature": _sign_webhook(fail_payload, rzp_env["wh_secret"]), "X-Razorpay-Event-Id": "evt_wh_fail_late"},
    )
    assert r_late_fail.status_code == 200
    assert c.get(f"/api/billing/razorpay/orders/{internal_oid}", headers={"X-Checkout-Token": chk_tok}).json()["status"] == "paid"

    # Partial refund -> partially_refunded
    part_ref_payload = json.dumps(
        {
            "event": "refund.processed",
            "payload": {
                "payment": {"entity": {"id": "pay_wh_001", "order_id": rzp_oid, "amount_refunded": 30000}},
                "refund": {"entity": {"id": "rfnd_001", "payment_id": "pay_wh_001", "amount": 30000}},
            },
        }
    ).encode()
    r_part = c.post(
        "/api/billing/razorpay/webhook",
        content=part_ref_payload,
        headers={"X-Razorpay-Signature": _sign_webhook(part_ref_payload, rzp_env["wh_secret"]), "X-Razorpay-Event-Id": "evt_wh_ref_part"},
    )
    assert r_part.status_code == 200 and r_part.json()["refund_status"] == "partially_refunded"
    order_state = c.get(f"/api/billing/razorpay/orders/{internal_oid}", headers={"X-Checkout-Token": chk_tok}).json()
    assert order_state["status"] == "partially_refunded"
    assert order_state["refunded_amount_paise"] == 30000

    # Full refund -> refunded + subscription suspended
    full_ref_payload = json.dumps(
        {
            "event": "refund.processed",
            "payload": {
                "payment": {"entity": {"id": "pay_wh_001", "order_id": rzp_oid, "amount_refunded": 99900}},
                "refund": {"entity": {"id": "rfnd_002", "payment_id": "pay_wh_001", "amount": 69900}},
            },
        }
    ).encode()
    r_full = c.post(
        "/api/billing/razorpay/webhook",
        content=full_ref_payload,
        headers={"X-Razorpay-Signature": _sign_webhook(full_ref_payload, rzp_env["wh_secret"]), "X-Razorpay-Event-Id": "evt_wh_ref_full"},
    )
    assert r_full.status_code == 200 and r_full.json()["refund_status"] == "refunded"
    with store._connect() as db:
        sub_row = db.execute("SELECT status, payment_status FROM subscriptions WHERE id = ?", (sub_id,)).fetchone()
    assert tuple(sub_row) == ("suspended", "refunded")


def test_authenticated_tenant_renewal_and_legacy_preservation(rzp_env):
    bc = rzp_env["owner_b"]
    store = rzp_env["store"]

    # Legacy tenant remains active & entitled; manual payment records still work
    assert check_tenant_entitlement("legacy_narta", "review_manager") is True
    with store._connect() as db:
        man_sub = create_subscription_in_tx(
            db,
            tenant_id="tenant_b",
            plan_code="starter",
            entitlements=["review_manager"],
            payment_status="manual_confirmed",
            payment_reference="UPI-MAN-01",
        )
        db.commit()
    assert man_sub["payment_provider"] == "manual"

    # Authenticated owner of tenant_b can renew via Razorpay without email OTP
    mock_sdk = MagicMock()
    mock_sdk.order.create.return_value = {"id": "order_renew_b1", "amount": 169900, "currency": "INR"}
    with patch("backend.app.core.razorpay_billing.get_razorpay_client", return_value=mock_sdk):
        ord_res = bc.post(
            "/api/billing/razorpay/create-order",
            json={
                "plan_code": "growth",
                "tenant_id": "tenant_b",
                "owner_email": "ownerb@b.test",
                "idempotency_key": "idem_renew_b_001",
            },
        )
        assert ord_res.status_code == 200
        rzp_oid = ord_res.json()["razorpay_order_id"]
        sig = _sign_payment(rzp_oid, "pay_renew_b1", rzp_env["key_secret"])
        mock_sdk.payment.fetch.return_value = {"id": "pay_renew_b1", "order_id": rzp_oid, "amount": 169900, "currency": "INR", "status": "captured"}
        mock_sdk.order.fetch.return_value = {"id": rzp_oid, "amount_paid": 169900}
        with patch("backend.app.core.email_outbox.send_email"):
            ver = bc.post(
                "/api/billing/razorpay/verify-payment",
                json={"razorpay_order_id": rzp_oid, "razorpay_payment_id": "pay_renew_b1", "razorpay_signature": sig},
            )
    assert ver.status_code == 200
    assert ver.json()["provisioning_status"] == "completed"
    assert ver.json()["tenant_id"] == "tenant_b"


def test_checkout_token_expiry_late_capture_and_concurrent_finalization(rzp_env):
    import concurrent.futures

    c = rzp_env["public"]
    store = rzp_env["store"]
    tok = _verify_checkout_email(c, "edge@biz.test")

    mock_sdk = MagicMock()
    mock_sdk.order.create.return_value = {"id": "order_edge_001", "amount": 99900, "currency": "INR"}

    with patch("backend.app.core.razorpay_billing.get_razorpay_client", return_value=mock_sdk):
        ord_res = c.post(
            "/api/billing/razorpay/create-order",
            json={
                "plan_code": "starter",
                "owner_email": "edge@biz.test",
                "owner_name": "Edge Owner",
                "business_name": "Edge Cafe",
                "requested_slug": "edge-cafe-rzp",
                "idempotency_key": "idem_edge_001",
                "onboarding_verification_token": tok,
            },
        )
    assert ord_res.status_code == 200
    oid = ord_res.json()["order_id"]
    rzp_oid = ord_res.json()["razorpay_order_id"]
    chk_tok = ord_res.json()["checkout_token"]

    # 1. Expired checkout_token rejected on both polling & verify-payment (403)
    with store._connect() as db:
        db.execute("UPDATE payment_orders SET checkout_token_expires_at = ? WHERE id = ?", (time.time() - 10, oid))
        db.commit()
    assert c.get(f"/api/billing/razorpay/orders/{oid}", headers={"X-Checkout-Token": chk_tok}).status_code == 403
    assert (
        c.post(
            "/api/billing/razorpay/verify-payment",
            json={"razorpay_order_id": rzp_oid, "razorpay_payment_id": "pay_edge_001", "razorpay_signature": _sign_payment(rzp_oid, "pay_edge_001", rzp_env["key_secret"])},
            headers={"X-Checkout-Token": chk_tok},
        ).status_code
        == 403
    )

    # Restore valid expiry for concurrency & late-capture checks
    with store._connect() as db:
        db.execute("UPDATE payment_orders SET checkout_token_expires_at = ? WHERE id = ?", (time.time() + 3600, oid))
        db.commit()

    # 2. Initial payment.failed followed by late payment.captured webhook recovers & provisions
    fail_wh = json.dumps(
        {
            "event": "payment.failed",
            "payload": {"payment": {"entity": {"id": "pay_edge_fail", "order_id": rzp_oid, "error_description": "Bank timeout"}}},
        }
    ).encode()
    assert (
        c.post(
            "/api/billing/razorpay/webhook",
            content=fail_wh,
            headers={"X-Razorpay-Signature": _sign_webhook(fail_wh, rzp_env["wh_secret"]), "X-Razorpay-Event-Id": "evt_edge_fail_1"},
        ).status_code
        == 200
    )
    assert c.get(f"/api/billing/razorpay/orders/{oid}", headers={"X-Checkout-Token": chk_tok}).json()["status"] == "failed"

    # 3. Concurrent callback + late payment.captured webhook finalization -> exactly 1 subscription & 0 duplicate emails
    sig = _sign_payment(rzp_oid, "pay_edge_ok", rzp_env["key_secret"])
    mock_sdk.payment.fetch.return_value = {"id": "pay_edge_ok", "order_id": rzp_oid, "amount": 99900, "currency": "INR", "status": "captured"}
    mock_sdk.order.fetch.return_value = {"id": rzp_oid, "amount_paid": 99900}
    cap_wh = json.dumps(
        {
            "event": "payment.captured",
            "payload": {"payment": {"entity": {"id": "pay_edge_ok", "order_id": rzp_oid, "amount": 99900, "currency": "INR"}}},
        }
    ).encode()
    cap_sig = _sign_webhook(cap_wh, rzp_env["wh_secret"])

    def _run_callback():
        return c.post(
            "/api/billing/razorpay/verify-payment",
            json={"razorpay_order_id": rzp_oid, "razorpay_payment_id": "pay_edge_ok", "razorpay_signature": sig},
            headers={"X-Checkout-Token": chk_tok},
        )

    def _run_webhook():
        return c.post(
            "/api/billing/razorpay/webhook",
            content=cap_wh,
            headers={"X-Razorpay-Signature": cap_sig, "X-Razorpay-Event-Id": "evt_edge_cap_1"},
        )

    with patch("backend.app.core.razorpay_billing.get_razorpay_client", return_value=mock_sdk), patch("backend.app.core.email_outbox.send_email"):
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_run_callback)
            f2 = pool.submit(_run_webhook)
            r1 = f1.result()
            r2 = f2.result()

    assert r1.status_code == 200
    assert r2.status_code == 200

    with store._connect() as db:
        subs = db.execute("SELECT id, receipt_number FROM subscriptions WHERE razorpay_order_id = ?", (rzp_oid,)).fetchall()
        outbox = db.execute("SELECT template_type, COUNT(*) FROM email_outbox WHERE recipient_email = 'edge@biz.test' GROUP BY template_type").fetchall()
    assert len(subs) == 1
    assert subs[0][1]
    counts = {row[0]: row[1] for row in outbox}
    assert counts.get("checkout_email_verification") == 1
    assert counts.get("welcome_activation", 0) <= 1
    assert counts.get("payment_receipt", 0) <= 1


def test_complete_razorpay_onboarding_activation_and_login_flow(rzp_env):
    c = rzp_env["public"]
    store = rzp_env["store"]
    tok = _verify_checkout_email(c, "activateflow@biz.test")

    mock_sdk = MagicMock()
    mock_sdk.order.create.return_value = {"id": "order_act_001", "amount": 219900, "currency": "INR"}

    with patch("backend.app.core.razorpay_billing.get_razorpay_client", return_value=mock_sdk):
        ord_res = c.post(
            "/api/billing/razorpay/create-order",
            json={
                "plan_code": "business-pro",
                "owner_email": "activateflow@biz.test",
                "owner_name": "Activate Owner",
                "business_name": "Activate Cafe",
                "requested_slug": "activate-cafe-rzp",
                "idempotency_key": "idem_act_001",
                "onboarding_verification_token": tok,
            },
        )
    assert ord_res.status_code == 200
    rzp_oid = ord_res.json()["razorpay_order_id"]
    chk_tok = ord_res.json()["checkout_token"]
    sig = _sign_payment(rzp_oid, "pay_act_001", rzp_env["key_secret"])

    mock_sdk.payment.fetch.return_value = {"id": "pay_act_001", "order_id": rzp_oid, "amount": 219900, "currency": "INR", "status": "captured"}
    mock_sdk.order.fetch.return_value = {"id": rzp_oid, "amount_paid": 219900}

    sent_emails: list[dict] = []

    def _capture_welcome(recipient: str, subject: str, body: str = "", html_body: str = "", **kwargs):
        sent_emails.append({"recipient": recipient, "subject": subject, "body": body, "html": html_body})

    with patch("backend.app.core.razorpay_billing.get_razorpay_client", return_value=mock_sdk), patch(
        "backend.app.core.email_outbox.send_email", new=_capture_welcome
    ):
        ver = c.post(
            "/api/billing/razorpay/verify-payment",
            json={"razorpay_order_id": rzp_oid, "razorpay_payment_id": "pay_act_001", "razorpay_signature": sig},
            headers={"X-Checkout-Token": chk_tok},
        )
    assert ver.status_code == 200
    assert ver.json()["provisioning_status"] == "completed"

    welcome_mails = [m for m in sent_emails if "/b/activate-cafe-rzp/activate#token=" in m["body"]]
    assert len(welcome_mails) == 1
    assert "Or open this link directly: <a href=\"https://vajra-tech.in/b/activate-cafe-rzp/activate#token=" in welcome_mails[0]["html"]

    act_match = re.search(r"/b/activate-cafe-rzp/activate#token=([^\s\"'<]+)", welcome_mails[0]["body"])
    assert act_match, "Activation token missing from welcome email"
    raw_act_token = act_match.group(1)

    # Unauthenticated owner sets password via /api/auth/activate
    act_res = c.post(
        "/api/auth/activate",
        json={
            "token": raw_act_token,
            "new_password": "StrongClientPassword!2026",
            "tenant_slug": "activate-cafe-rzp",
        },
    )
    assert act_res.status_code == 200, act_res.text

    # Single-use token cannot be replayed
    replay_res = c.post(
        "/api/auth/activate",
        json={
            "token": raw_act_token,
            "new_password": "AnotherPassword!2026",
            "tenant_slug": "activate-cafe-rzp",
        },
    )
    assert replay_res.status_code in (400, 404, 410)

    # Owner can now sign in with their newly created password
    login_res = c.post(
        "/api/auth/login",
        json={
            "email": "activateflow@biz.test",
            "password": "StrongClientPassword!2026",
            "tenant_id": "activate-cafe-rzp",
        },
    )
    assert login_res.status_code == 200, login_res.text
    assert store.get_user_by_email("activateflow@biz.test")["account_activated_at"] is not None


def test_webhook_skips_synchronous_smtp_and_survives_slow_or_failing_smtp(rzp_env, monkeypatch):
    """Webhook must persist durable email_outbox rows and return 200 fast even when SMTP is slow or failing."""
    c = TestClient(app)
    store = rzp_env["store"]
    otp_tok = _verify_checkout_email(c, "fastwh@biz.test")

    class SlowSmtpClient:
        class payment:
            @staticmethod
            def fetch(pid):
                return {"id": pid, "order_id": "order_fast_wh_1", "status": "captured", "amount": 99900, "currency": "INR"}

        class order:
            @staticmethod
            def fetch(oid):
                return {"id": oid, "amount": 99900, "amount_paid": 99900, "currency": "INR", "status": "paid"}
                
            @staticmethod
            def create(data):
                return {"id": "order_fast_wh_1", "amount": data["amount"], "currency": "INR", "receipt": data["receipt"]}

    monkeypatch.setattr("backend.app.core.razorpay_billing.get_razorpay_client", lambda: SlowSmtpClient)

    order_res = c.post(
        "/api/billing/razorpay/create-order",
        json={
            "plan_code": "starter",
            "billing_cycle": "12_months",
            "owner_email": "fastwh@biz.test",
            "owner_name": "Fast Webhook Owner",
            "business_name": "Fast Webhook Cafe",
            "requested_slug": "fast-webhook-cafe",
            "idempotency_key": "idem_fast_wh_0001",
            "onboarding_verification_token": otp_tok,
        },
    )
    assert order_res.status_code == 200, order_res.text

    # Simulate both slow/broken SMTP during webhook execution
    def _broken_dispatch(*args, **kwargs):
        time.sleep(2.5)
        raise RuntimeError("SMTP temporarily unreachable")

    monkeypatch.setattr("backend.app.core.email_outbox.dispatch_outbox_item", _broken_dispatch)

    wh_payload = json.dumps({
        "event": "payment.captured",
        "payload": {"payment": {"entity": {"id": "pay_fast_wh_1", "order_id": "order_fast_wh_1", "amount": 99900, "currency": "INR"}}},
    }).encode()
    wh_sig = _sign_webhook(wh_payload, rzp_env["wh_secret"])

    t0 = time.monotonic()
    wh_res = c.post(
        "/api/billing/razorpay/webhook",
        content=wh_payload,
        headers={"X-Razorpay-Signature": wh_sig, "X-Razorpay-Event-Id": "evt_fast_wh_1"},
    )
    elapsed = time.monotonic() - t0
    assert wh_res.status_code == 200, wh_res.text
    assert elapsed < 1.5, f"Webhook blocked on SMTP ({elapsed:.2f}s)"
    assert wh_res.json()["result"]["provisioning_status"] == "completed"

    # Durable outbox rows persisted before HTTP 200 despite broken SMTP
    with store._connect() as db:
        rows = db.execute(
            "SELECT template_type, status FROM email_outbox WHERE lower(recipient_email) = ? AND template_type != 'checkout_email_verification' ORDER BY template_type",
            ("fastwh@biz.test",),
        ).fetchall()
    assert [(r[0], r[1]) for r in rows] == [("payment_receipt", "pending"), ("welcome_onboarding", "pending")]

    # Background worker recovery succeeds once SMTP recovers, with zero duplicate rows
    sent_after = []

    def _ok_dispatch(st, oid):
        sent_after.append(oid)
        with st._connect() as db:
            db.execute("UPDATE email_outbox SET status = 'sent' WHERE id = ?", (oid,))
            db.commit()
        return {"id": oid, "status": "sent"}

    monkeypatch.setattr("backend.app.core.email_outbox.dispatch_outbox_item", _ok_dispatch)
    from backend.app.core.email_outbox import process_pending_outbox
    process_pending_outbox(store, limit=10)
    assert len(sent_after) == 2

    with store._connect() as db:
        rows_after = db.execute(
            "SELECT template_type, status FROM email_outbox WHERE lower(recipient_email) = ? AND template_type != 'checkout_email_verification' ORDER BY template_type",
            ("fastwh@biz.test",),
        ).fetchall()
    assert [(r[0], r[1]) for r in rows_after] == [("payment_receipt", "sent"), ("welcome_onboarding", "sent")]


def test_migration_script_idempotent_and_compatible_with_authoritative_schema(tmp_path):
    """Issue 1: migrate_razorpay_billing.py upgrades pre-PR19 DBs cleanly and idempotently."""
    import sqlite3
    from backend.app.core.database.schema import init_dev_test_db, validate_authoritative_schema
    from scripts.migrate_razorpay_billing import migrate_razorpay_billing

    db_path = tmp_path / "pre_pr19_prod.sqlite3"
    conn = sqlite3.connect(str(db_path))
    init_dev_test_db(conn)
    # Simulate pre-PR19 DB by dropping PR19 tables and stripping PR19 subscription columns
    for tbl in ("payment_orders", "payment_webhook_events", "checkout_email_verifications"):
        conn.execute(f"DROP TABLE IF EXISTS {tbl}")
    conn.execute("INSERT INTO tenants (id, business_name, status, created_at, updated_at) VALUES ('keep_me', 'Keep Cafe', 'active', 1.0, 1.0)")
    conn.commit()
    conn.close()

    res1 = migrate_razorpay_billing(str(db_path))
    assert res1 is not None
    # Second run is strictly idempotent
    res2 = migrate_razorpay_billing(str(db_path))
    assert res2 == {"applied": []}

    chk = sqlite3.connect(str(db_path))
    validate_authoritative_schema(chk, "production", db_path)
    assert chk.execute("SELECT business_name FROM tenants WHERE id = 'keep_me'").fetchone()[0] == "Keep Cafe"
    tables = {r[0] for r in chk.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"payment_orders", "payment_webhook_events", "checkout_email_verifications"} <= tables
    chk.close()


def test_idempotent_replay_recovers_checkout_token_only_when_authorized(rzp_env, monkeypatch):
    """Issue 2: Lost HTTP response allows token recovery with verified ownership, never by idempotency_key alone."""
    class MockClient:
        class order:
            @staticmethod
            def create(data):
                return {"id": "order_replay_mock_1", "amount": data["amount"], "currency": "INR", "receipt": data["receipt"]}

    monkeypatch.setattr("backend.app.core.razorpay_billing.get_razorpay_client", lambda: MockClient)
    c = TestClient(app)
    otp_tok = _verify_checkout_email(c, "replay@biz.test")

    payload = {
        "plan_code": "starter",
        "billing_cycle": "12_months",
        "owner_email": "replay@biz.test",
        "owner_name": "Replay Owner",
        "business_name": "Replay Cafe",
        "requested_slug": "replay-cafe",
        "idempotency_key": "idem_replay_lost_resp_1",
        "onboarding_verification_token": otp_tok,
    }
    first = c.post("/api/billing/razorpay/create-order", json=payload)
    assert first.status_code == 200, first.text
    oid = first.json()["order_id"]

    # Unauthorized replay with idempotency_key alone (no onboarding_verification_token) must NOT issue checkout_token
    unauth_payload = {**payload, "onboarding_verification_token": ""}
    unauth_replay = c.post("/api/billing/razorpay/create-order", json=unauth_payload)
    assert unauth_replay.status_code == 200
    assert unauth_replay.json()["idempotent_replay"] is True
    assert "checkout_token" not in unauth_replay.json()

    # Legitimate retry with the same verified onboarding_verification_token recovers a fresh checkout_token
    auth_replay = c.post("/api/billing/razorpay/create-order", json=payload)
    assert auth_replay.status_code == 200
    assert auth_replay.json()["idempotent_replay"] is True
    assert auth_replay.json()["order_id"] == oid
    recovered_tok = auth_replay.json().get("checkout_token")
    assert recovered_tok and recovered_tok != first.json()["checkout_token"]

    # Recovered token authorizes polling; old token was rotated
    assert c.get(f"/api/billing/razorpay/orders/{oid}", headers={"X-Checkout-Token": recovered_tok}).status_code == 200
    assert c.get(f"/api/billing/razorpay/orders/{oid}", headers={"X-Checkout-Token": first.json()["checkout_token"]}).status_code == 403


def test_refund_created_and_failed_do_not_suspend_subscription(rzp_env, monkeypatch):
    """Issue 3: refund.created is pending-only and refund.failed clears pending without suspending."""
    class MockClient:
        class order:
            @staticmethod
            def create(data):
                return {"id": "order_refund_safe_mock_1", "amount": data["amount"], "currency": "INR", "receipt": data["receipt"]}

    monkeypatch.setattr("backend.app.core.razorpay_billing.get_razorpay_client", lambda: MockClient)
    c = TestClient(app)
    store = rzp_env["store"]
    otp_tok = _verify_checkout_email(c, "refundsafe@biz.test")

    order_res = c.post(
        "/api/billing/razorpay/create-order",
        json={
            "plan_code": "starter",
            "billing_cycle": "12_months",
            "owner_email": "refundsafe@biz.test",
            "owner_name": "Refund Safe",
            "business_name": "Refund Safe Cafe",
            "requested_slug": "refund-safe-cafe",
            "idempotency_key": "idem_refund_safe_1",
            "onboarding_verification_token": otp_tok,
        },
    )
    assert order_res.status_code == 200
    oid = order_res.json()["order_id"]
    rzp_oid = order_res.json()["razorpay_order_id"]
    chk_tok = order_res.json()["checkout_token"]

    from backend.app.core.razorpay_billing import finalize_paid_order, _load_order_by_rzp_id
    fin = finalize_paid_order(store, _load_order_by_rzp_id(store, rzp_oid), "pay_ref_safe_1")
    sub_id = fin["subscription_id"]

    # 1. refund.created (full amount) must NOT mark order refunded or suspend subscription
    created_payload = json.dumps({
        "event": "refund.created",
        "payload": {
            "payment": {"entity": {"id": "pay_ref_safe_1", "order_id": rzp_oid}},
            "refund": {"entity": {"id": "rfnd_safe_1", "payment_id": "pay_ref_safe_1", "amount": 99900}},
        },
    }).encode()
    r1 = c.post(
        "/api/billing/razorpay/webhook",
        content=created_payload,
        headers={"X-Razorpay-Signature": _sign_webhook(created_payload, rzp_env["wh_secret"]), "X-Razorpay-Event-Id": "evt_ref_created_1"},
    )
    assert r1.status_code == 200 and r1.json()["refund_status"] == "pending"
    assert c.get(f"/api/billing/razorpay/orders/{oid}", headers={"X-Checkout-Token": chk_tok}).json()["status"] == "paid"
    with store._connect() as db:
        assert tuple(db.execute("SELECT status, payment_status FROM subscriptions WHERE id = ?", (sub_id,)).fetchone()) == ("active", "paid")

    # 2. refund.failed must leave order paid and subscription active
    failed_payload = json.dumps({
        "event": "refund.failed",
        "payload": {
            "payment": {"entity": {"id": "pay_ref_safe_1", "order_id": rzp_oid}},
            "refund": {"entity": {"id": "rfnd_safe_1", "payment_id": "pay_ref_safe_1", "amount": 99900}},
        },
    }).encode()
    r2 = c.post(
        "/api/billing/razorpay/webhook",
        content=failed_payload,
        headers={"X-Razorpay-Signature": _sign_webhook(failed_payload, rzp_env["wh_secret"]), "X-Razorpay-Event-Id": "evt_ref_failed_1"},
    )
    assert r2.status_code == 200 and r2.json()["refund_status"] == "failed"
    assert c.get(f"/api/billing/razorpay/orders/{oid}", headers={"X-Checkout-Token": chk_tok}).json()["status"] == "paid"
    with store._connect() as db:
        assert tuple(db.execute("SELECT status, payment_status FROM subscriptions WHERE id = ?", (sub_id,)).fetchone()) == ("active", "paid")

    # 3. refund.processed (full amount) finally suspends subscription
    proc_payload = json.dumps({
        "event": "refund.processed",
        "payload": {
            "payment": {"entity": {"id": "pay_ref_safe_1", "order_id": rzp_oid, "amount_refunded": 99900}},
            "refund": {"entity": {"id": "rfnd_safe_1", "payment_id": "pay_ref_safe_1", "amount": 99900}},
        },
    }).encode()
    r3 = c.post(
        "/api/billing/razorpay/webhook",
        content=proc_payload,
        headers={"X-Razorpay-Signature": _sign_webhook(proc_payload, rzp_env["wh_secret"]), "X-Razorpay-Event-Id": "evt_ref_proc_1"},
    )
    assert r3.status_code == 200 and r3.json()["refund_status"] == "refunded"
    with store._connect() as db:
        assert tuple(db.execute("SELECT status, payment_status FROM subscriptions WHERE id = ?", (sub_id,)).fetchone()) == ("suspended", "refunded")


def test_refund_confirmation_email_outbox_async_and_deduplicated(rzp_env, monkeypatch):
    """refund.created/failed must not enqueue refund emails; refund.processed enqueues asynchronously and deduplicates by refund_id."""
    class MockClient:
        class order:
            @staticmethod
            def create(data):
                return {"id": "order_refund_mail_mock_1", "amount": data["amount"], "currency": "INR", "receipt": data["receipt"]}

    monkeypatch.setattr("backend.app.core.razorpay_billing.get_razorpay_client", lambda: MockClient)
    sync_send_calls = []
    monkeypatch.setattr("backend.app.core.email_outbox.send_email", lambda **kw: sync_send_calls.append(kw))

    c = TestClient(app)
    store = rzp_env["store"]
    otp_tok = _verify_checkout_email(c, "refundmail@biz.test")

    order_res = c.post(
        "/api/billing/razorpay/create-order",
        json={
            "plan_code": "starter",
            "billing_cycle": "12_months",
            "owner_email": "refundmail@biz.test",
            "owner_name": "Meera Shah",
            "business_name": "Meera Bakery",
            "requested_slug": "meera-bakery",
            "idempotency_key": "idem_refund_mail_1",
            "onboarding_verification_token": otp_tok,
        },
    )
    assert order_res.status_code == 200
    rzp_oid = order_res.json()["razorpay_order_id"]

    from backend.app.core.razorpay_billing import finalize_paid_order, _load_order_by_rzp_id
    finalize_paid_order(store, _load_order_by_rzp_id(store, rzp_oid), "pay_ref_mail_1")
    sync_send_calls.clear()

    for ev, eid in (("refund.created", "evt_rm_c1"), ("refund.failed", "evt_rm_f1")):
        pl = json.dumps({
            "event": ev,
            "payload": {"payment": {"entity": {"id": "pay_ref_mail_1", "order_id": rzp_oid}}, "refund": {"entity": {"id": "rfnd_mail_1", "amount": 40000}}},
        }).encode()
        assert c.post("/api/billing/razorpay/webhook", content=pl, headers={"X-Razorpay-Signature": _sign_webhook(pl, rzp_env["wh_secret"]), "X-Razorpay-Event-Id": eid}).status_code == 200

    with store._connect() as db:
        assert db.execute("SELECT COUNT(*) FROM email_outbox WHERE template_type = 'refund_confirmation'").fetchone()[0] == 0

    p1 = json.dumps({
        "event": "refund.processed",
        "payload": {"payment": {"entity": {"id": "pay_ref_mail_1", "order_id": rzp_oid, "amount_refunded": 40000}}, "refund": {"entity": {"id": "rfnd_part_mail_1", "amount": 40000}}},
    }).encode()
    assert c.post("/api/billing/razorpay/webhook", content=p1, headers={"X-Razorpay-Signature": _sign_webhook(p1, rzp_env["wh_secret"]), "X-Razorpay-Event-Id": "evt_rm_p1"}).status_code == 200
    assert len(sync_send_calls) == 0

    # Duplicate delivery with different event_id but same refund_id -> still 1 row
    assert c.post("/api/billing/razorpay/webhook", content=p1, headers={"X-Razorpay-Signature": _sign_webhook(p1, rzp_env["wh_secret"]), "X-Razorpay-Event-Id": "evt_rm_p1_dup"}).status_code == 200

    p2 = json.dumps({
        "event": "refund.processed",
        "payload": {"payment": {"entity": {"id": "pay_ref_mail_1", "order_id": rzp_oid, "amount_refunded": 99900}}, "refund": {"entity": {"id": "rfnd_full_mail_2", "amount": 59900}}},
    }).encode()
    assert c.post("/api/billing/razorpay/webhook", content=p2, headers={"X-Razorpay-Signature": _sign_webhook(p2, rzp_env["wh_secret"]), "X-Razorpay-Event-Id": "evt_rm_p2"}).status_code == 200

    with store._connect() as db:
        rows = db.execute("SELECT idempotency_key, subject, body_html FROM email_outbox WHERE template_type = 'refund_confirmation' ORDER BY created_at ASC").fetchall()
        assert len(rows) == 2
        assert rows[0][0] == "refund-confirmation:rfnd_part_mail_1"
        assert "Partial Refund" in rows[0][1]
        assert rows[1][0] == "refund-confirmation:rfnd_full_mail_2"
        assert "Full Refund" in rows[1][1] and "Suspended (Full Refund Processed)" in rows[1][2]

