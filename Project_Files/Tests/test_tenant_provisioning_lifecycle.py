"""Comprehensive isolated tests for transactional tenant provisioning and lifecycle."""

from __future__ import annotations

import concurrent.futures
import time
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.app.core.auth.admin_policy import SUPER_ADMIN_EMAIL
from backend.app.core.auth.auth import ADMIN_COOKIE, hash_password
from backend.app.core.database.storage import ReviewStore
from backend.app.core.tenants.google_reviews import GoogleReviewManager
from backend.app.main import app


@pytest.fixture
def isolated_env(tmp_path: Path, monkeypatch):
    """Provide an isolated SQLite DB, isolated business_links.json, and authenticated Super Admin client."""
    db_path = tmp_path / "test_provisioning.sqlite3"
    links_path = tmp_path / "business_links.json"
    links_path.write_text("{}", encoding="utf-8")

    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("REVIEW_DB_PATH", str(db_path))
    monkeypatch.setenv("PRIMARY_PLATFORM_DOMAIN", "localhost:5173")

    store = ReviewStore(str(db_path))
    monkeypatch.setattr("backend.app.core.tenants.google_reviews.CONFIG_FILE", links_path)
    iso_grm = GoogleReviewManager()

    admin = store.create_user(
        email=SUPER_ADMIN_EMAIL,
        password_hash=hash_password("SuperAdminTestPass!1234", admin=True),
        display_name="Platform Super Admin",
        is_active=1,
        is_platform_admin=1,
    )
    store.add_membership(admin["id"], "default_business", role="owner")

    raw_token = "adm_tok_" + "a" * 32
    from backend.app.core.auth.auth import hash_token

    store.create_session(
        token_hash=hash_token(raw_token),
        user_id=admin["id"],
        active_tenant_id="default_business",
        expires_at=time.time() + 3600,
        session_id="sess_test_admin_1",
        session_scope="admin",
        last_activity_at=time.time(),
        absolute_expires_at=time.time() + 7200,
    )

    monkeypatch.setattr("backend.app.core.auth.auth.get_store", lambda: store)
    monkeypatch.setattr("backend.app.api.admin_tenant_routes.get_store", lambda: store)
    monkeypatch.setattr("backend.app.api.tenant_service.get_store", lambda: store)
    monkeypatch.setattr("backend.app.api.tenant_service.google_review_manager", iso_grm)

    client = TestClient(app)
    client.cookies.set(ADMIN_COOKIE, raw_token)
    return {
        "client": client,
        "store": store,
        "admin": admin,
        "admin_token": raw_token,
        "grm": iso_grm,
        "links_path": links_path,
    }


def _payload(
    tenant_id: str,
    email: str,
    *,
    business_name: str = "Synthetic Cafe",
    entitlements=None,
    slug: str | None = None,
    plan_code: str = "starter",
    billing_cycle: str = "12_months",
    duration_days: int | None = None,
    payment_status: str = "paid",
    send_welcome_email: bool = False,
):
    body = {
        "tenant_id": tenant_id,
        "business_name": business_name,
        "owner_email": email,
        "plan_code": plan_code,
        "billing_cycle": billing_cycle,
        "payment_status": payment_status,
        "send_welcome_email": send_welcome_email,
        "category": "Cafe",
    }
    if entitlements is not None:
        body["entitlements"] = entitlements
    if slug is not None:
        body["slug"] = slug
    if duration_days is not None:
        body["duration_days"] = duration_days
    return body


def test_provision_three_product_packages_and_verify_urls(isolated_env):
    client = isolated_env["client"]

    # 1. Full Suite
    r_both = client.post(
        "/api/platform/tenants",
        json=_payload(
            "suite_cafe",
            "suite@example.com",
            business_name="Suite Cafe",
            entitlements=["review_manager", "digital_card"],
        ),
    )
    assert r_both.status_code == 201, r_both.text
    d_both = r_both.json()
    assert d_both["entitlements"] == ["review_manager", "digital_card"]
    assert d_both["activation_status"] == "pending_activation"
    assert d_both["review_url"] is not None
    assert d_both["card_url"] is not None

    # 2. Review System Only
    r_rev = client.post(
        "/api/platform/tenants",
        json=_payload(
            "review_only_cafe",
            "revonly@example.com",
            business_name="Review Only Cafe",
            entitlements=["review_manager"],
        ),
    )
    assert r_rev.status_code == 201, r_rev.text
    d_rev = r_rev.json()
    assert d_rev["entitlements"] == ["review_manager"]
    assert d_rev["review_url"] is not None
    assert d_rev["card_url"] is None

    # 3. Digital Business Card Only
    r_card = client.post(
        "/api/platform/tenants",
        json=_payload(
            "card_only_biz",
            "cardonly@example.com",
            business_name="Card Only Biz",
            entitlements=["digital_card"],
        ),
    )
    assert r_card.status_code == 201, r_card.text
    d_card = r_card.json()
    assert d_card["entitlements"] == ["digital_card"]
    assert d_card["review_url"] is None
    assert d_card["card_url"] is not None

    # Tenant directory reflects all 3 + default_business
    all_tenants = client.get("/api/platform/tenants").json()
    ids = {t["id"] for t in all_tenants}
    assert {"suite_cafe", "review_only_cafe", "card_only_biz"}.issubset(ids)


def test_structured_conflicts_duplicate_id_slug_and_email(isolated_env):
    client = isolated_env["client"]

    ok = client.post(
        "/api/platform/tenants",
        json=_payload("alpha_cafe", "alpha@example.com", business_name="Alpha Cafe", slug="alpha-cafe"),
    )
    assert ok.status_code == 201

    # Duplicate active tenant ID
    dup_id = client.post(
        "/api/platform/tenants",
        json=_payload("alpha_cafe", "other@example.com", business_name="Alpha Duplicate"),
    )
    assert dup_id.status_code == 409
    err_id = dup_id.json()
    assert err_id["error_code"] == "TENANT_ALREADY_EXISTS"
    assert err_id["field"] == "tenant_id"
    assert err_id["existing_status"] == "active"
    assert "already exists" in err_id["detail"]

    # Duplicate slug
    dup_slug = client.post(
        "/api/platform/tenants",
        json=_payload("beta_cafe", "beta@example.com", business_name="Beta Cafe", slug="alpha-cafe"),
    )
    assert dup_slug.status_code == 409
    err_slug = dup_slug.json()
    assert err_slug["error_code"] == "TENANT_SLUG_EXISTS"
    assert err_slug["field"] == "slug"
    assert err_slug["existing_tenant_id"] == "alpha_cafe"

    # Duplicate owner email — must NOT silently attach existing user to a new tenant
    dup_email = client.post(
        "/api/platform/tenants",
        json=_payload("gamma_cafe", "ALPHA@example.com", business_name="Gamma Cafe"),
    )
    assert dup_email.status_code == 409
    err_email = dup_email.json()
    assert err_email["error_code"] == "OWNER_EMAIL_EXISTS"
    assert err_email["field"] == "owner_email"
    assert isolated_env["store"].get_tenant("gamma_cafe") is None


def test_removed_tenant_conflict_and_restoration(isolated_env):
    client = isolated_env["client"]

    # Create, suspend, and remove
    res = client.post(
        "/api/platform/tenants",
        json=_payload("sunset_cafe", "sunset@example.com", business_name="Sunset Cafe", slug="sunset-cafe"),
    )
    assert res.status_code == 201
    assert client.patch("/api/platform/tenants/sunset_cafe/status", json={"status": "suspended"}).status_code == 200
    assert (
        client.post("/api/platform/tenants/sunset_cafe/remove", json={"confirm_tenant_id": "sunset_cafe"}).status_code
        == 200
    )

    # Re-provisioning with same ID returns TENANT_REMOVED + restorable=True
    re_id = client.post(
        "/api/platform/tenants",
        json=_payload("sunset_cafe", "newowner@example.com", business_name="Sunset Again"),
    )
    assert re_id.status_code == 409
    body = re_id.json()
    assert body["error_code"] == "TENANT_REMOVED"
    assert body["existing_status"] == "removed"
    assert body["restorable"] is True

    # Re-provisioning with removed tenant's owner email returns OWNER_ACCOUNT_REMOVED_TENANT
    re_email = client.post(
        "/api/platform/tenants",
        json=_payload("brand_new_cafe", "sunset@example.com", business_name="Brand New Cafe"),
    )
    assert re_email.status_code == 409
    body_e = re_email.json()
    assert body_e["error_code"] == "OWNER_ACCOUNT_REMOVED_TENANT"
    assert body_e["restorable"] is True

    # Restore returns tenant in suspended state
    rest = client.post("/api/platform/tenants/sunset_cafe/restore")
    assert rest.status_code == 200
    assert rest.json()["status"] == "suspended"

    # Re-provisioning suspended tenant returns TENANT_ALREADY_EXISTS with existing_status=suspended
    re_susp = client.post(
        "/api/platform/tenants",
        json=_payload("sunset_cafe", "newowner2@example.com", business_name="Sunset Susp"),
    )
    assert re_susp.status_code == 409
    assert re_susp.json()["error_code"] == "TENANT_ALREADY_EXISTS"
    assert re_susp.json()["existing_status"] == "suspended"


def test_orphaned_owner_account_conflict(isolated_env):
    client = isolated_env["client"]
    store = isolated_env["store"]
    store.create_user(
        email="orphan@example.com",
        password_hash=hash_password("OrphanTestPass!1234"),
        display_name="Orphan User",
        is_active=1,
        is_platform_admin=0,
    )

    res = client.post(
        "/api/platform/tenants",
        json=_payload("orphan_cafe", "orphan@example.com", business_name="Orphan Cafe"),
    )
    assert res.status_code == 409
    body = res.json()
    assert body["error_code"] == "OWNER_ACCOUNT_ORPHANED"
    assert body["field"] == "owner_email"
    assert store.get_tenant("orphan_cafe") is None


def test_unauthenticated_and_unauthorized_access(isolated_env):
    unauth = TestClient(app)
    assert unauth.get("/api/platform/tenants").status_code == 401
    assert unauth.get("/api/platform/tenants/removed").status_code == 401
    assert unauth.patch("/api/platform/tenants/test_cafe/status", json={"status": "suspended"}).status_code == 401
    assert (
        unauth.post(
            "/api/platform/tenants",
            json=_payload("unauth_cafe", "unauth@example.com"),
        ).status_code
        == 401
    )

    # Non-admin owner gets 403
    store = isolated_env["store"]
    owner = store.create_user(
        email="regular_owner@example.com",
        password_hash=hash_password("OwnerPass!123456"),
        display_name="Regular Owner",
        is_active=1,
        is_platform_admin=0,
    )
    store.add_membership(owner["id"], "default_business", role="owner")
    from backend.app.core.auth.auth import OWNER_COOKIE, hash_token

    owner_tok = "own_tok_" + "b" * 32
    store.create_session(
        token_hash=hash_token(owner_tok),
        user_id=owner["id"],
        active_tenant_id="default_business",
        expires_at=time.time() + 3600,
        session_id="sess_test_owner_1",
        session_scope="owner",
        last_activity_at=time.time(),
        absolute_expires_at=time.time() + 7200,
    )
    owner_client = TestClient(app)
    owner_client.cookies.set(OWNER_COOKIE, owner_tok)
    assert (
        owner_client.post(
            "/api/platform/tenants",
            json=_payload("forbidden_cafe", "forb@example.com"),
        ).status_code
        == 403
    )


def test_transaction_rollback_prevents_orphaned_records(isolated_env):
    client = isolated_env["client"]
    store = isolated_env["store"]

    with patch(
        "backend.app.core.subscriptions.create_subscription_in_tx",
        side_effect=RuntimeError("simulated subscription db failure"),
    ):
        res = client.post(
            "/api/platform/tenants",
            json=_payload("rollback_cafe", "rollback@example.com", business_name="Rollback Cafe"),
        )
    assert res.status_code == 500
    assert res.json()["error_code"] == "PROVISIONING_FAILED"

    # Zero orphaned rows anywhere
    assert store.get_tenant("rollback_cafe") is None
    assert store.get_user_by_email("rollback@example.com") is None
    assert store.get_business_profile("rollback_cafe") is None
    assert "rollback_cafe" not in isolated_env["links_path"].read_text(encoding="utf-8")


def test_concurrent_provisioning_only_one_succeeds(isolated_env):
    token = isolated_env["admin_token"]

    def _submit(_idx: int):
        c = TestClient(app)
        c.cookies.set(ADMIN_COOKIE, token)
        return c.post(
            "/api/platform/tenants",
            json=_payload("race_cafe", "race@example.com", business_name="Race Cafe", slug="race-cafe"),
        )

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(_submit, [1, 2]))

    codes = sorted(r.status_code for r in results)
    assert codes == [201, 409], f"Expected [201, 409], got {codes}"
    conflict = next(r for r in results if r.status_code == 409).json()
    assert conflict["error_code"] in ("TENANT_ALREADY_EXISTS", "PROVISIONING_CONFLICT")


def test_pending_payment_and_qr_deactivation_failure_resilience(isolated_env):
    client = isolated_env["client"]

    res = client.post(
        "/api/platform/tenants",
        json=_payload(
            "pending_cafe",
            "pending@example.com",
            business_name="Pending Cafe",
            payment_status="pending",
            billing_cycle="custom",
            duration_days=90,
        ),
    )
    assert res.status_code == 201
    assert res.json()["subscription"]["status"] == "pending_payment"

    # QR failure during suspend should not break tenant status transition
    with patch("backend.app.core.qr.qr_client.get_qr_client", side_effect=RuntimeError("QR service down")):
        susp = client.patch("/api/platform/tenants/pending_cafe/status", json={"status": "suspended"})
    assert susp.status_code == 200
    assert susp.json()["status"] == "suspended"
