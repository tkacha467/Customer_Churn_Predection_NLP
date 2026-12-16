"""
Isolated scratch-database test suite for VAJRA AI Tenant Account Removal & Suspension-Gated Deletion.

Covers all 13 mandatory test scenarios:
1. Active tenant cannot be removed.
2. Suspended tenant can be removed.
3. Incorrect tenant ID confirmation is rejected.
4. Unauthorized administrator cannot remove tenants.
5. Removed tenant cannot log in (and active sessions are revoked).
6. Removed tenant cannot access public business routes.
7. Removed tenant does not appear in normal tenant listings.
8. Removed tenant appears in the removed accounts listing.
9. Restore operation works.
10. Restored tenant remains suspended.
11. Existing analytics, private tickets, and audit history remain intact.
12. Concurrent removal requests do not create inconsistent state.
13. Existing Suspend and Reactivate operations still work.
"""

import json
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.database.storage import ReviewStore
from backend.app.core.auth.auth import (
    _stores,
    hash_password,
)
from backend.app.api.service import review_service
from backend.app.core.security.security_store import SecurityStore
from backend.app.core.security.security_shield import security_shield
from backend.app.core.tenants.google_reviews import google_review_manager


@pytest.fixture
def removal_env(tmp_path, monkeypatch):
    """Isolated scratch SQLite environment for tenant removal & restoration tests."""
    main_db_path = tmp_path / "test_removal_main.sqlite3"
    sec_db_path = tmp_path / "test_removal_security.sqlite3"
    legacy_json_path = tmp_path / "business_links.json"
    docs_path = tmp_path / "test_docs"
    docs_path.mkdir(parents=True, exist_ok=True)
    legacy_json_path.write_text("{}", encoding="utf-8")

    monkeypatch.setenv("REVIEW_DB_PATH", str(main_db_path))
    monkeypatch.setenv("SECURITY_DB_PATH", str(sec_db_path))
    monkeypatch.setenv("BUSINESS_LINKS_PATH", str(legacy_json_path))
    monkeypatch.setenv("DOCUMENTS_PATH", str(docs_path))
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("MOCK_EMAIL_TRANSPORT", "true")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "super-secret-key-for-test-32-chars!!")
    monkeypatch.setattr(google_review_manager, "config_path", legacy_json_path, raising=False)

    _stores.clear()
    SecurityStore._instances.clear()
    review_service._rate_limits.clear()
    review_service._dedup_cache.clear()
    review_service._verified_preview_sessions.clear()

    sec_store = SecurityStore(db_path=str(sec_db_path))
    sec_store.clear()
    security_shield._store = sec_store
    security_shield.clear()

    main_store = ReviewStore(database_path=str(main_db_path))
    now = time.time()

    with main_store._connect() as db:
        db.execute(
            """
            INSERT OR REPLACE INTO tenants (
                id, business_name, status, platform, review_url, branch, category,
                description, topics_json, primary_accent, domain, slug, entitlements_json,
                created_at, updated_at
            ) VALUES
            ('tenant_active', 'Active Bistro', 'active', 'google', 'https://maps.google.com/?cid=101', 'Main', 'Cafe', 'Active cafe', '[]', '#174F3D', '', 'active-bistro', '["review_manager", "digital_card"]', ?, ?),
            ('tenant_susp', 'Suspended Roasters', 'suspended', 'google', 'https://maps.google.com/?cid=202', 'West', 'Cafe', 'Suspended cafe', '[]', '#174F3D', '', 'suspended-roasters', '["review_manager", "digital_card"]', ?, ?)
            """,
            (now, now, now, now),
        )

        db.execute(
            """
            INSERT OR REPLACE INTO users (id, email, password_hash, display_name, is_active, is_platform_admin, created_at, updated_at)
            VALUES
            ('u_admin', 'vajra.techworks@gmail.com', ?, 'Super Admin', 1, 1, ?, ?),
            ('u_owner_active', 'owner.active@vajra.test', ?, 'Active Owner', 1, 0, ?, ?),
            ('u_owner_susp', 'owner.susp@vajra.test', ?, 'Suspended Owner', 1, 0, ?, ?)
            """,
            (
                hash_password("AdminPass123!"), now, now,
                hash_password("OwnerPass123!"), now, now,
                hash_password("OwnerPass123!"), now, now,
            ),
        )

        db.execute(
            """
            INSERT OR REPLACE INTO tenant_memberships (id, user_id, tenant_id, role, created_at)
            VALUES
            ('m_active', 'u_owner_active', 'tenant_active', 'owner', ?),
            ('m_susp', 'u_owner_susp', 'tenant_susp', 'owner', ?)
            """,
            (now, now),
        )

        # Seed historical analytics event & private ticket for tenant_active to verify data preservation
        db.execute(
            """
            INSERT INTO analytics_events (event_id, created_at, payload, tenant_id)
            VALUES ('evt_preserve_1', ?, ?, 'tenant_active')
            """,
            (now, json.dumps({"event_id": "evt_preserve_1", "event": "review_ideas_generated", "metadata": {"business_id": "tenant_active"}})),
        )
        db.execute(
            """
            INSERT INTO private_tickets (ticket_id, created_at, payload, tenant_id)
            VALUES ('tkt_preserve_1', ?, ?, 'tenant_active')
            """,
            (now, json.dumps({"ticket_id": "tkt_preserve_1", "business_id": "tenant_active", "status": "OPEN", "note": "Preserve me"})),
        )

    return main_store, sec_store


def _login(client: TestClient, email: str, password: str, session_scope: str = "owner"):
    return client.post(
        "/api/auth/login",
        json={"email": email, "password": password, "session_scope": session_scope},
    )


def test_active_tenant_cannot_be_removed(removal_env):
    with TestClient(app) as client:
        res = _login(client, "vajra.techworks@gmail.com", "AdminPass123!", "admin")
        assert res.status_code == 200

        rm = client.post(
            "/api/platform/tenants/tenant_active/remove",
            json={"confirm_tenant_id": "tenant_active"},
        )
        assert rm.status_code == 409
        assert "Suspend this account before removing it" in rm.json()["detail"]


def test_incorrect_tenant_id_confirmation_rejected(removal_env):
    with TestClient(app) as client:
        res = _login(client, "vajra.techworks@gmail.com", "AdminPass123!", "admin")
        assert res.status_code == 200

        rm = client.post(
            "/api/platform/tenants/tenant_susp/remove",
            json={"confirm_tenant_id": "wrong_tenant_id"},
        )
        assert rm.status_code == 400
        assert "does not match" in rm.json()["detail"]


def test_unauthorized_admin_cannot_remove_or_restore(removal_env):
    with TestClient(app) as anon_client:
        unauth = anon_client.post(
            "/api/platform/tenants/tenant_susp/remove",
            json={"confirm_tenant_id": "tenant_susp"},
        )
        assert unauth.status_code in (401, 403)

    with TestClient(app) as owner_client:
        login_res = _login(owner_client, "owner.active@vajra.test", "OwnerPass123!", "owner")
        assert login_res.status_code == 200

        forbidden_rm = owner_client.post(
            "/api/platform/tenants/tenant_susp/remove",
            json={"confirm_tenant_id": "tenant_susp"},
        )
        assert forbidden_rm.status_code == 403

        forbidden_list = owner_client.get("/api/platform/tenants/removed")
        assert forbidden_list.status_code == 403

        forbidden_restore = owner_client.post("/api/platform/tenants/tenant_susp/restore")
        assert forbidden_restore.status_code == 403


def test_full_removal_blocking_and_restoration_lifecycle(removal_env):
    main_store, sec_store = removal_env

    # 1. Owner logs into active tenant first so we can verify session revocation upon removal
    owner_client = TestClient(app)
    admin_client = TestClient(app)
    public_client = TestClient(app)

    assert _login(owner_client, "owner.active@vajra.test", "OwnerPass123!", "owner").status_code == 200
    sess_before = owner_client.get("/api/auth/session-status?scope=owner")
    assert sess_before.status_code == 200
    assert sess_before.json()["authenticated"] is True

    assert _login(admin_client, "vajra.techworks@gmail.com", "AdminPass123!", "admin").status_code == 200

    # 2. Suspend tenant_active (existing Suspend operation works)
    susp_res = admin_client.patch(
        "/api/platform/tenants/tenant_active/status",
        json={"status": "suspended"},
    )
    assert susp_res.status_code == 200
    assert susp_res.json()["status"] == "suspended"

    # 3. Remove suspended tenant
    rm_res = admin_client.post(
        "/api/platform/tenants/tenant_active/remove",
        json={"confirm_tenant_id": "tenant_active"},
    )
    assert rm_res.status_code == 200
    body = rm_res.json()
    assert body["tenant_id"] == "tenant_active"
    assert body["status"] == "removed"
    assert body["previous_status"] == "suspended"
    assert body["deleted_by"] == "vajra.techworks@gmail.com"
    assert body["deleted_at"] is not None

    # 4. Removed tenant excluded from normal tenant listings
    active_list = admin_client.get("/api/platform/tenants")
    assert active_list.status_code == 200
    active_ids = [t["id"] for t in active_list.json()]
    assert "tenant_active" not in active_ids

    # 5. Removed tenant appears in removed accounts listing
    removed_list = admin_client.get("/api/platform/tenants/removed")
    assert removed_list.status_code == 200
    removed_items = removed_list.json()
    assert any(t["id"] == "tenant_active" and t["deleted_by"] == "vajra.techworks@gmail.com" for t in removed_items)

    # 6. Removed tenant's existing session is revoked & login is blocked
    sess_after = owner_client.get("/api/auth/session-status?scope=owner")
    assert sess_after.status_code == 200
    assert sess_after.json()["authenticated"] is False
    assert owner_client.get("/api/reviews/analytics?business_id=tenant_active").status_code in (401, 403)
    relogin = _login(owner_client, "owner.active@vajra.test", "OwnerPass123!", "owner")
    assert relogin.status_code == 403

    # 7. Removed tenant cannot access public business routes
    pub_rev = public_client.get("/api/businesses/tenant_active/review-link")
    assert pub_rev.status_code == 403
    pub_slug = public_client.get("/api/tenants/by-slug/active-bistro")
    assert pub_slug.status_code == 403

    # 8. Direct status mutation on removed tenant is rejected until restored
    bypass_status = admin_client.patch(
        "/api/platform/tenants/tenant_active/status",
        json={"status": "active"},
    )
    assert bypass_status.status_code == 409

    # 9. Historical analytics, private tickets, and security audit logs remain intact
    with main_store._connect() as db:
        evt_count = db.execute("SELECT COUNT(*) FROM analytics_events WHERE tenant_id = 'tenant_active'").fetchone()[0]
        tkt_count = db.execute("SELECT COUNT(*) FROM private_tickets WHERE tenant_id = 'tenant_active'").fetchone()[0]
        assert evt_count == 1
        assert tkt_count == 1

    events_list, _ = sec_store.list_events(limit=50, tenant_id="tenant_active")
    event_types = [e["event_type"] for e in events_list]
    assert "TENANT_ACCOUNT_REMOVED" in event_types

    # 10. Restore tenant -> must return in SUSPENDED state (never auto-reactivated)
    restore_res = admin_client.post("/api/platform/tenants/tenant_active/restore")
    assert restore_res.status_code == 200
    assert restore_res.json()["status"] == "suspended"

    # Restored tenant is back in normal listing as suspended, and gone from removed listing
    assert "tenant_active" in [t["id"] for t in admin_client.get("/api/platform/tenants").json()]
    assert "tenant_active" not in [t["id"] for t in admin_client.get("/api/platform/tenants/removed").json()]

    # Restored tenant still cannot log in or access public routes while suspended
    assert _login(owner_client, "owner.active@vajra.test", "OwnerPass123!", "owner").status_code == 403
    assert public_client.get("/api/businesses/tenant_active/review-link").status_code == 403

    # 11. Explicit Reactivate works after restore
    react_res = admin_client.patch(
        "/api/platform/tenants/tenant_active/status",
        json={"status": "active"},
    )
    assert react_res.status_code == 200
    assert react_res.json()["status"] == "active"
    assert _login(owner_client, "owner.active@vajra.test", "OwnerPass123!", "owner").status_code == 200

    events_after, _ = sec_store.list_events(limit=50, tenant_id="tenant_active")
    assert "TENANT_ACCOUNT_RESTORED" in [e["event_type"] for e in events_after]


def test_concurrent_removal_requests_are_atomic(removal_env):
    main_store, _ = removal_env

    def attempt_remove(_idx: int):
        try:
            res = main_store.remove_tenant(
                tenant_id="tenant_susp",
                admin_email="vajra.techworks@gmail.com",
                admin_user_id="u_admin",
            )
            return ("ok", res["status"])
        except ValueError as e:
            return ("err", str(e))

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(attempt_remove, range(5)))

    successes = [r for r in results if r[0] == "ok"]
    failures = [r for r in results if r[0] == "err"]
    assert len(successes) == 1
    assert len(failures) == 4
    t = main_store.get_tenant("tenant_susp")
    assert t is not None
    assert t["status"] == "removed"
    assert t["deleted_at"] is not None


def test_repeated_removal_returns_409_conflict(removal_env):
    with TestClient(app) as client:
        assert _login(client, "vajra.techworks@gmail.com", "AdminPass123!", "admin").status_code == 200
        first = client.post(
            "/api/platform/tenants/tenant_susp/remove",
            json={"confirm_tenant_id": "tenant_susp"},
        )
        assert first.status_code == 200

        second = client.post(
            "/api/platform/tenants/tenant_susp/remove",
            json={"confirm_tenant_id": "tenant_susp"},
        )
        assert second.status_code == 409
        assert "already removed" in second.json()["detail"].lower()


def test_audit_failure_rolls_back_removal_transaction(removal_env, monkeypatch):
    main_store, _ = removal_env
    owner_client = TestClient(app)
    admin_client = TestClient(app)

    # First make tenant_susp active, log owner in, then suspend it so we have an active session to check rollback
    assert _login(admin_client, "vajra.techworks@gmail.com", "AdminPass123!", "admin").status_code == 200
    assert admin_client.patch("/api/platform/tenants/tenant_susp/status", json={"status": "active"}).status_code == 200
    assert _login(owner_client, "owner.susp@vajra.test", "OwnerPass123!", "owner").status_code == 200
    assert admin_client.patch("/api/platform/tenants/tenant_susp/status", json={"status": "suspended"}).status_code == 200

    # Simulate audit logging failure
    monkeypatch.setattr(
        "backend.app.api.routes.emit_security_event",
        lambda **_kwargs: (_ for _ in ()).throw(RuntimeError("Simulated audit DB write failure")),
    )

    res = admin_client.post(
        "/api/platform/tenants/tenant_susp/remove",
        json={"confirm_tenant_id": "tenant_susp"},
    )
    assert res.status_code == 500
    detail = res.json()["detail"]
    assert "No changes were applied" in detail
    assert "Simulated audit DB write failure" not in detail  # no internal leak

    # Verify DB state rolled back cleanly
    t = main_store.get_tenant("tenant_susp")
    assert t["status"] == "suspended"
    assert t.get("deleted_at") is None


def test_unmigrated_legacy_tenants_schema_remove_and_restore(tmp_path, monkeypatch):
    """Reproduces the exact reviews.sqlite3 schema without deleted_at/deleted_by/previous_status."""
    main_db_path = tmp_path / "legacy_unmigrated.sqlite3"
    sec_db_path = tmp_path / "legacy_sec.sqlite3"
    legacy_json_path = tmp_path / "business_links.json"
    legacy_json_path.write_text("{}", encoding="utf-8")

    monkeypatch.setenv("REVIEW_DB_PATH", str(main_db_path))
    monkeypatch.setenv("SECURITY_DB_PATH", str(sec_db_path))
    monkeypatch.setenv("BUSINESS_LINKS_PATH", str(legacy_json_path))
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "super-secret-key-for-test-32-chars!!")
    monkeypatch.setattr(google_review_manager, "config_path", legacy_json_path, raising=False)

    _stores.clear()
    SecurityStore._instances.clear()
    sec_store = SecurityStore(db_path=str(sec_db_path))
    security_shield._store = sec_store

    store = ReviewStore(database_path=str(main_db_path))
    now = time.time()
    with store._connect() as db:
        # Recreate tenants table WITHOUT deleted_at, deleted_by, previous_status
        db.execute("PRAGMA foreign_keys = OFF")
        db.execute("DROP TABLE tenants")
        db.execute("""
            CREATE TABLE tenants (
                id TEXT PRIMARY KEY,
                business_name TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                platform TEXT NOT NULL DEFAULT 'google',
                review_url TEXT NOT NULL DEFAULT '',
                branch TEXT DEFAULT '',
                category TEXT DEFAULT 'Cafe',
                description TEXT DEFAULT '',
                topics_json TEXT DEFAULT '[]',
                primary_accent TEXT DEFAULT '#f97316',
                domain TEXT DEFAULT '',
                slug TEXT DEFAULT NULL,
                entitlements_json TEXT DEFAULT '["review_manager"]',
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
        """)
        db.execute("""
            INSERT INTO tenants (id, business_name, status, slug, created_at, updated_at)
            VALUES
            ('default_business', 'Nasta Ghar', 'active', 'nasta-ghar', ?, ?),
            ('artisan_coffee', 'Artisan Coffee Roasters', 'suspended', 'artisan-coffee', ?, ?)
        """, (now, now, now, now))
        db.execute("""
            INSERT INTO users (id, email, password_hash, display_name, is_active, is_platform_admin, created_at, updated_at)
            VALUES ('u_admin', 'vajra.techworks@gmail.com', ?, 'Super Admin', 1, 1, ?, ?)
        """, (hash_password("AdminPass123!"), now, now))
        db.execute("PRAGMA foreign_keys = ON")

    with TestClient(app) as client:
        assert _login(client, "vajra.techworks@gmail.com", "AdminPass123!", "admin").status_code == 200
        rm = client.post(
            "/api/platform/tenants/artisan_coffee/remove",
            json={"confirm_tenant_id": "artisan_coffee"},
        )
        assert rm.status_code == 200
        assert rm.json()["status"] == "removed"

        removed_list = client.get("/api/platform/tenants/removed")
        assert removed_list.status_code == 200
        assert any(t["id"] == "artisan_coffee" for t in removed_list.json())

        rest = client.post("/api/platform/tenants/artisan_coffee/restore")
        assert rest.status_code == 200
        assert rest.json()["status"] == "suspended"
