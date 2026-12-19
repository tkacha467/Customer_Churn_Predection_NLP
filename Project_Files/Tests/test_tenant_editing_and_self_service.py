"""Tests for Super Admin Edit Tenant, immutable billing history, session revoke, and customer self-service."""

from __future__ import annotations

import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.core.auth.admin_policy import SUPER_ADMIN_EMAIL
from backend.app.core.auth.auth import ADMIN_COOKIE, OWNER_COOKIE, hash_password, hash_token
from backend.app.core.database.storage import ReviewStore
from backend.app.core.subscriptions import create_subscription_in_tx
from backend.app.core.tenants.google_reviews import GoogleReviewManager
from backend.app.main import app


@pytest.fixture
def edit_env(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "edit_qa.sqlite3"
    links_path = tmp_path / "links.json"
    links_path.write_text("{}", encoding="utf-8")

    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("REVIEW_DB_PATH", str(db_path))
    monkeypatch.setattr("backend.app.core.tenants.google_reviews.CONFIG_FILE", links_path)

    store = ReviewStore(str(db_path))
    monkeypatch.setattr("backend.app.core.auth.auth.get_store", lambda: store)
    monkeypatch.setattr("backend.app.api.admin_tenant_routes.get_store", lambda: store)
    monkeypatch.setattr("backend.app.api.auth_routes.get_store", lambda: store)
    monkeypatch.setattr("backend.app.api.card_routes.get_store", lambda: store)
    monkeypatch.setattr("backend.app.api.tenant_service.get_store", lambda: store)
    monkeypatch.setattr("backend.app.api.tenant_service.google_review_manager", GoogleReviewManager())

    store.upsert_tenant({"id": "demo_edit", "business_name": "Demo Edit Cafe", "slug": "demo-edit", "category": "Cafe", "entitlements": ["review_manager", "digital_card"]})
    admin = store.create_user(SUPER_ADMIN_EMAIL, hash_password("AdminPass!1234", admin=True), "Super Admin", 1, 1)
    owner = store.create_user("owner@demo-edit.test", hash_password("OwnerPass!1234"), "Initial Owner", 1, 0)
    store.add_membership(admin["id"], "default_business", "owner")
    store.add_membership(owner["id"], "demo_edit", "owner")

    with store._connect() as db:
        create_subscription_in_tx(
            db,
            tenant_id="demo_edit",
            plan_code="growth",
            entitlements=["review_manager", "digital_card"],
            payment_status="paid",
            payment_reference="UPI-EDIT-01",
            discount_amount=100.0,
        )
        db.commit()

    now = time.time()
    adm_tok = "adm_" + uuid.uuid4().hex
    own_tok = "own_" + uuid.uuid4().hex
    store.create_session(hash_token(adm_tok), admin["id"], "default_business", now + 3600, session_id=f"sa_{uuid.uuid4().hex[:12]}", session_scope="admin", last_activity_at=now, absolute_expires_at=now + 7200)
    store.create_session(hash_token(own_tok), owner["id"], "demo_edit", now + 3600, session_id=f"so_{uuid.uuid4().hex[:12]}", session_scope="owner", last_activity_at=now, absolute_expires_at=now + 7200)

    admin_client = TestClient(app)
    admin_client.cookies.set(ADMIN_COOKIE, adm_tok)
    owner_client = TestClient(app)
    owner_client.cookies.set(OWNER_COOKIE, own_tok)
    return {"store": store, "admin_client": admin_client, "owner_client": owner_client, "owner": owner}


def test_admin_edit_tenant_persists_audits_and_skips_unnecessary_email(edit_env):
    c = edit_env["admin_client"]
    store = edit_env["store"]

    res = c.patch(
        "/api/platform/tenants/demo_edit",
        json={
            "business_name": "Demo Edit Bistro",
            "category": "Restaurant",
            "branch": "Westside",
            "description": "Updated artisan kitchen",
            "contact_phone": "+91 98765 00000",
            "contact_email": "hello@demo-edit.test",
            "address": "12 MG Road, Rajkot",
            "website_url": "https://demo-edit.example",
            "opening_hours": "9 AM – 11 PM",
            "owner_name": "Updated Owner Name",
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert "business_name" in body["updated_fields"]
    assert "owner_name" in body["updated_fields"]

    # Persists in DB and profile
    det = c.get("/api/platform/tenants/demo_edit").json()
    assert det["business_name"] == "Demo Edit Bistro"
    assert det["branch"] == "Westside"
    assert det["owner_name"] == "Updated Owner Name"
    assert det["profile"]["address"] == "12 MG Road, Rajkot"
    assert det["profile"]["opening_hours"] == "9 AM – 11 PM"

    # Audit log recorded & NO unnecessary email sent
    with store._connect() as db:
        aud = db.execute("SELECT event_type FROM client_security_audit WHERE tenant_id='demo_edit'").fetchall()
        outbox_cnt = db.execute("SELECT COUNT(*) FROM email_outbox WHERE tenant_id='demo_edit'").fetchone()[0]
    assert any(r[0] == "tenant_profile_updated" for r in aud)
    assert outbox_cnt == 0


def test_admin_edit_rejects_immutable_identity_and_non_admin(edit_env):
    assert edit_env["admin_client"].patch("/api/platform/tenants/demo_edit", json={"slug": "hacked"}).status_code == 422
    assert edit_env["admin_client"].patch("/api/platform/tenants/demo_edit", json={"tenant_id": "other"}).status_code == 422
    assert edit_env["owner_client"].patch("/api/platform/tenants/demo_edit", json={"business_name": "Nope"}).status_code == 403


def test_customer_self_service_update_own_profile_only(edit_env):
    oc = edit_env["owner_client"]
    ok = oc.patch("/api/auth/me", json={"display_name": "Self Edited Owner"})
    assert ok.status_code == 200
    assert ok.json()["display_name"] == "Self Edited Owner"

    # Restricted fields rejected via extra="forbid"
    for bad in ({"role": "admin"}, {"is_platform_admin": 1}, {"email": "evil@x.com"}, {"tenant_id": "other"}):
        assert oc.patch("/api/auth/me", json={"display_name": "X", **bad}).status_code == 422


def test_subscription_history_and_session_revocation(edit_env):
    ac = edit_env["admin_client"]
    oc = edit_env["owner_client"]

    subs = ac.get("/api/platform/tenants/demo_edit/subscriptions")
    assert subs.status_code == 200
    items = subs.json()
    assert len(items) == 1
    assert items[0]["final_amount"] == 1599.0
    assert items[0]["receipt_number"].startswith("RCP-")

    rev = ac.post("/api/platform/tenants/demo_edit/revoke-sessions")
    assert rev.status_code == 200
    assert rev.json()["revoked_sessions"] == 1

    # Owner's previously valid session is now immediately invalidated
    assert oc.patch("/api/auth/me", json={"display_name": "Should Fail"}).status_code == 401


def test_customer_self_service_verified_email_change_and_cross_product_sync(edit_env):
    from unittest.mock import patch

    oc = edit_env["owner_client"]
    ac = edit_env["admin_client"]
    store = edit_env["store"]
    sent = []

    def fake_send(*, recipient, subject, body, **_kw):
        sent.append({"to": recipient, "subject": subject, "body": body})

    # Wrong password -> 403
    assert (
        oc.post(
            "/api/auth/email-change/request",
            json={"current_password": "WrongPassword!", "new_email": "new@demo-edit.test"},
        ).status_code
        == 403
    )

    # Duplicate email -> 409
    assert (
        oc.post(
            "/api/auth/email-change/request",
            json={"current_password": "OwnerPass!1234", "new_email": SUPER_ADMIN_EMAIL},
        ).status_code
        == 409
    )

    # Valid email change request -> sends verification to new email + notice to old email
    with patch("backend.app.core.email_outbox.send_email", side_effect=fake_send):
        req = oc.post(
            "/api/auth/email-change/request",
            json={"current_password": "OwnerPass!1234", "new_email": "verified-new@demo-edit.test"},
        )
    assert req.status_code == 200
    verify_body = next(m["body"] for m in sent if m["to"] == "verified-new@demo-edit.test")
    tok = verify_body.split("verify-email#token=")[1].split()[0].strip()

    # Confirm email change
    conf = TestClient(app).post("/api/auth/email-change/confirm", json={"token": tok})
    assert conf.status_code == 200
    assert store.get_user_by_email("verified-new@demo-edit.test") is not None
    # Prior session revoked after email change
    assert oc.patch("/api/auth/me", json={"display_name": "Revoked"}).status_code == 401

    # Cross-product synchronization check (including canonical review_url in public studio config)
    ac.patch(
        "/api/platform/tenants/demo_edit",
        json={
            "business_name": "Synced Roastery",
            "category": "Coffee Roastery",
            "address": "99 Sync Ave",
            "contact_phone": "+91 90000 11111",
            "review_url": "https://search.google.com/local/writereview?placeid=ChIJSyncPlace123",
        },
    )
    pub_cfg = TestClient(app).get("/api/public/businesses/demo_edit/config")
    assert pub_cfg.status_code == 200
    assert pub_cfg.json()["googleReviewUrl"] == "https://search.google.com/local/writereview?placeid=ChIJSyncPlace123"
    slug_res = TestClient(app).get("/api/tenants/by-slug/demo-edit")
    assert slug_res.status_code == 200
    assert slug_res.json()["business_name"] == "Synced Roastery"

    # Publish profile so Product B public card reflects shared fields
    ac.put("/api/businesses/demo_edit/profile", json={"is_published": True})
    card_res = TestClient(app).get("/api/businesses/demo_edit/card")
    assert card_res.status_code == 200
    assert card_res.json()["business_name"] == "Synced Roastery"
    assert card_res.json()["address"] == "99 Sync Ave"
    assert card_res.json()["phone_number"] == "+91 90000 11111"
