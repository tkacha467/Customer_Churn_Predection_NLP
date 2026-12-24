"""Regression tests for centralized email URLs, HTML email design system, and PDF receipts."""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.core import email_templates as et
from backend.app.core.auth.auth import OWNER_COOKIE, hash_password, hash_token
from backend.app.core.database.storage import ReviewStore
from backend.app.core.email_urls import (
    build_activation_url,
    build_card_url,
    build_login_url,
    build_review_url,
    build_verify_email_url,
    get_platform_base_url,
)
from backend.app.core.receipt_pdf import format_indian_amount, generate_payment_receipt_pdf
from backend.app.main import app


def test_email_urls_production_strict_validation(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("PUBLIC_BASE_URL", raising=False)
    monkeypatch.setenv("PRIMARY_PLATFORM_DOMAIN", "vajra-tech.in")
    assert get_platform_base_url() == "https://vajra-tech.in"
    assert build_login_url("my-cafe") == "https://vajra-tech.in/b/my-cafe/login"
    assert build_activation_url("my-cafe", "tok123") == "https://vajra-tech.in/b/my-cafe/activate#token=tok123"
    assert build_verify_email_url("my-cafe", "tok456") == "https://vajra-tech.in/b/my-cafe/verify-email#token=tok456"
    assert build_review_url("my-cafe") == "https://vajra-tech.in/b/my-cafe/review"
    assert build_card_url("my-cafe") == "https://vajra-tech.in/b/my-cafe/card"

    for bad in ("http://vajra-tech.in", "https://localhost:8443", "https://127.0.0.1", "https://10.0.0.5", "https://vajra-tech.in:8443"):
        monkeypatch.setenv("PUBLIC_BASE_URL", bad)
        with pytest.raises(ValueError):
            get_platform_base_url()


def test_email_urls_staging_consistent(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://localhost:8443")
    assert build_login_url("demo") == "https://localhost:8443/b/demo/login"
    assert build_review_url("demo") == "https://localhost:8443/b/demo/review"
    assert build_card_url("demo") == "https://localhost:8443/b/demo/card"
    assert "vajra-tech.in" not in build_login_url("demo")


def test_all_email_templates_render_html_and_escape_xss():
    xss = '<script>alert("xss")</script>'
    templates = [
        et.render_welcome_email(
            owner_name=xss,
            business_name=xss,
            purchased_products=["Review Management System", "Digital Business Card"],
            plan_name="Business Pro Plan",
            duration_label="12 Months (Annual)",
            activation_date="19 Dec 2026 (IST)",
            expiry_date="19 Dec 2027 (IST)",
            renewal_due_date="19 Dec 2027 (IST)",
            activation_status="Pending Activation",
            activation_url="https://vajra-tech.in/b/x/activate#token=abc",
            login_url="https://vajra-tech.in/b/x/login",
            is_test=False,
        ),
        et.render_payment_receipt_email(
            owner_name=xss,
            business_name=xss,
            receipt_number="RCP-20261219-ABC123",
            payment_reference="UPI-123",
            payment_status="paid",
            payment_date="19 Dec 2026 (IST)",
            purchased_products=["Review Management System"],
            plan_name="Growth Plan",
            duration_label="12 Months (Annual)",
            activation_date="19 Dec 2026 (IST)",
            expiry_date="19 Dec 2027 (IST)",
            currency="INR",
            base_price=1699.0,
            discount_amount=200.0,
            final_amount=1499.0,
            login_url="https://vajra-tech.in/b/x/login",
            is_test=False,
        ),
        et.render_subscription_lifecycle_email(
            notification_type="renewed",
            business_name=xss,
            plan_name="Business Pro Plan",
            activation_date="19 Dec 2027 (IST)",
            expiry_date="19 Dec 2028 (IST)",
            login_url="https://vajra-tech.in/b/x/login",
            payment_date="19 Dec 2026 (IST)",
            current_expiry_date="19 Dec 2027 (IST)",
            is_test=True,
        ),
        et.render_tenant_otp_email(business_name=xss, otp="123456", is_test=True),
        et.render_entitlement_change_email(
            business_name=xss,
            previous_products=["Review Management System"],
            new_products=["Review Management System", "Digital Business Card"],
            login_url="https://vajra-tech.in/b/x/login",
        ),
        et.render_account_status_email(
            business_name=xss,
            event_status="suspended",
            login_url="https://vajra-tech.in/b/x/login",
        ),
    ]
    for subj, txt, htm in templates:
        assert subj and txt and htm
        assert "<script>" not in htm
        assert "cid:vajra-logo" in htm
        assert "VAJRA Techworks" in htm
        assert "vajra.techworks@gmail.com" in htm

    # Renewal email distinguishes current expiry vs renewed service period
    renewal_html = templates[2][2]
    assert "Current Subscription Expiry" in renewal_html
    assert "Renewed Service Period" in renewal_html
    assert "Next Renewal Date" in renewal_html
    assert "Staging Test" in renewal_html


def test_pdf_receipt_generation_and_pending_guard():
    assert format_indian_amount(123456.5, "INR") == "INR 1,23,456.50"
    assert format_indian_amount(2199, "INR") == "INR 2,199.00"

    pdf_bytes = generate_payment_receipt_pdf(
        receipt_number="RCP-20261219-DEMO01",
        customer_name="Test Owner",
        business_name="VAJRA Demo Cafe",
        customer_email="owner@example.com",
        payment_date="19 Dec 2026 (IST)",
        payment_reference="UPI-DEMO-001",
        payment_status="paid",
        purchased_products=["Review Management System", "Digital Business Card"],
        plan_name="Business Pro Plan",
        duration_label="12 Months (Annual)",
        start_date="19 Dec 2026 (IST)",
        expiry_date="19 Dec 2027 (IST)",
        base_price=2199.0,
        discount_amount=199.0,
        final_amount=2000.0,
        currency="INR",
        is_test=True,
    )
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 2000

    with pytest.raises(ValueError):
        generate_payment_receipt_pdf(
            receipt_number="RCP-PENDING-1",
            customer_name="Pending User",
            business_name="Pending Biz",
            customer_email="p@example.com",
            payment_date="19 Dec 2026 (IST)",
            payment_reference="",
            payment_status="pending",
            purchased_products=["Review Management System"],
            plan_name="Starter Plan",
            duration_label="12 Months (Annual)",
            start_date="19 Dec 2026 (IST)",
            expiry_date="19 Dec 2027 (IST)",
            base_price=999.0,
            discount_amount=0.0,
            final_amount=999.0,
            currency="INR",
        )


def test_receipt_download_endpoint_tenant_isolation(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "rcp_iso.sqlite3"
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("REVIEW_DB_PATH", str(db_path))
    store = ReviewStore(str(db_path))
    monkeypatch.setattr("backend.app.core.auth.auth.get_store", lambda: store)
    monkeypatch.setattr("backend.app.api.admin_tenant_routes.get_store", lambda: store)

    store.upsert_tenant({"id": "biz_a", "business_name": "Biz A", "slug": "biz-a"})
    store.upsert_tenant({"id": "biz_b", "business_name": "Biz B", "slug": "biz-b"})
    ua = store.create_user("a@example.com", hash_password("OwnerPass!1234"), "Owner A", 1, 0)
    ub = store.create_user("b@example.com", hash_password("OwnerPass!1234"), "Owner B", 1, 0)
    store.add_membership(ua["id"], "biz_a", "owner")
    store.add_membership(ub["id"], "biz_b", "owner")

    from backend.app.core.subscriptions import create_subscription_in_tx

    with store._connect() as db:
        sub_a = create_subscription_in_tx(
            db,
            tenant_id="biz_a",
            plan_code="starter",
            entitlements=["review_manager"],
            payment_status="paid",
            payment_reference="UPI-A-1",
        )
        db.commit()

    tok_a = "a" * 40
    tok_b = "b" * 40
    now = time.time()
    store.create_session(hash_token(tok_a), ua["id"], "biz_a", now + 3600, session_id="sa", session_scope="owner", last_activity_at=now, absolute_expires_at=now + 7200)
    store.create_session(hash_token(tok_b), ub["id"], "biz_b", now + 3600, session_id="sb", session_scope="owner", last_activity_at=now, absolute_expires_at=now + 7200)

    # Unauthenticated -> 401
    assert TestClient(app).get(f"/api/subscriptions/{sub_a['id']}/receipt").status_code == 401

    # Cross-tenant -> 404
    cb = TestClient(app)
    cb.cookies.set(OWNER_COOKIE, tok_b)
    assert cb.get(f"/api/subscriptions/{sub_a['id']}/receipt").status_code == 404

    # Owning tenant -> 200 PDF
    ca = TestClient(app)
    ca.cookies.set(OWNER_COOKIE, tok_a)
    r = ca.get(f"/api/subscriptions/{sub_a['id']}/receipt")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF-")


def test_canonical_emerald_logo_asset_no_legacy_purple():
    from io import BytesIO
    from PIL import Image
    from backend.app.core.brand_assets import get_vajra_logo_png

    png_bytes = get_vajra_logo_png(96)
    with Image.open(BytesIO(png_bytes)) as im:
        assert im.size == (96, 96)
        assert im.mode == "RGBA"
        pixels = list(im.getdata())
    # Legacy purple lightning (#863BFF) must never appear
    assert (134, 59, 255, 255) not in pixels
    # Emerald-green circular mark must have prominent green channel pixels
    assert any(g > r and g > b and a > 200 for (r, g, b, a) in pixels)


def test_checkout_otp_and_refund_confirmation_templates():
    xss = '<script>alert("xss")</script>'
    otp_subj, otp_txt, otp_html = et.render_checkout_otp_email(
        otp="654321",
        ttl_minutes=10,
        recipient_email="buyer@example.com",
        is_test=False,
    )
    assert otp_subj == "VAJRA Techworks — Verify your email to continue checkout"
    assert "654321" in otp_html and "654321" in otp_txt
    assert "10 minutes" in otp_html and "10 minutes" in otp_txt
    assert "cid:vajra-logo" in otp_html
    assert "#174D3A" in otp_html
    assert "https://vajra-tech.in" in otp_html
    assert "<script>" not in otp_html
    assert "fonts.googleapis.com" not in otp_html

    # Partial refund + XSS escaping + bank settlement disclaimer
    p_subj, p_txt, p_html = et.render_refund_confirmation_email(
        customer_name=xss,
        business_name=xss,
        payment_reference="pay_test_001",
        refund_reference="rfnd_part_001",
        refund_amount_inr=400.0,
        original_amount_inr=999.0,
        currency="INR",
        refund_date="24 Dec 2026 (IST)",
        is_full_refund=False,
        refund_status_label="Processed (Partial Refund)",
        subscription_status_label="Active",
        is_test=False,
    )
    assert "Partial Refund" in p_subj and "Partial Refund" in p_html and "Partial Refund" in p_txt
    assert "rfnd_part_001" in p_html and "pay_test_001" in p_html
    assert "5 to 10 business days" in p_html and "5 to 10 business days" in p_txt
    assert "<script>" not in p_html
    assert "cid:vajra-logo" in p_html

    # Full refund + suspended subscription
    f_subj, f_txt, f_html = et.render_refund_confirmation_email(
        customer_name="Asha Patel",
        business_name="Sunrise Cafe",
        payment_reference="pay_test_002",
        refund_reference="rfnd_full_002",
        refund_amount_inr=999.0,
        original_amount_inr=999.0,
        currency="INR",
        refund_date="24 Dec 2026 (IST)",
        is_full_refund=True,
        refund_status_label="Processed (Full Refund)",
        subscription_status_label="Suspended (Full Refund Processed)",
        is_test=False,
    )
    assert "Full Refund" in f_subj and "Suspended (Full Refund Processed)" in f_html and "Full Refund" in f_txt


