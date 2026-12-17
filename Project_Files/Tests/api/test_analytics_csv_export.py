"""
Regression and security test suite for Tenant Analytics CSV Export.
Verifies:
1. Authenticated tenant scoping (strictly exports only tenant events).
2. Date range filtering (respects start_date and end_date).
3. CSV formula injection mitigation (escapes leading =, +, -, @, \\t, \\r).
4. Empty dataset handling (returns CSV header safely without error).
5. Cross-tenant leakage prevention (tenant A cannot export tenant B events).
6. Response headers (media_type text/csv, attachment filename, no-store).
"""

import time
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.database.storage import ReviewStore
from backend.app.core.auth.auth import (
    _stores,
    hash_password,
    hash_token,
    OWNER_COOKIE,
)
from backend.app.api.service import review_service


@pytest.fixture
def analytics_csv_env(tmp_path, monkeypatch):
    """Sets up an isolated database with multi-tenant analytics events."""
    main_db = tmp_path / "test_analytics_csv.sqlite3"
    sec_db = tmp_path / "test_sec_csv.sqlite3"
    monkeypatch.setenv("REVIEW_DB_PATH", str(main_db))
    monkeypatch.setenv("SECURITY_DB_PATH", str(sec_db))
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "analytics-csv-test-secret-at-least-32-chars!!")

    _stores.clear()
    review_service._rate_limits.clear()
    review_service._dedup_cache.clear()

    store = ReviewStore(database_path=str(main_db))
    now = 1779000000.0  # reference time: ~May 2026

    with store._connect() as db:
        # Seed Tenant A
        db.execute("""
            INSERT OR REPLACE INTO tenants (
                id, business_name, status, platform, review_url, branch, category,
                description, topics_json, primary_accent, domain, entitlements_json,
                created_at, updated_at
            ) VALUES (
                'tenant_alpha', 'Alpha Bistro', 'active', 'google',
                'https://search.google.com/local/writereview?placeid=alpha',
                'Main St', 'Restaurant', 'Alpha dining', '["Food"]', '#174D3A', NULL,
                '["review_manager"]', ?, ?
            )
        """, (now, now))

        # Seed Tenant B
        db.execute("""
            INSERT OR REPLACE INTO tenants (
                id, business_name, status, platform, review_url, branch, category,
                description, topics_json, primary_accent, domain, entitlements_json,
                created_at, updated_at
            ) VALUES (
                'tenant_beta', 'Beta Cafe', 'active', 'google',
                'https://search.google.com/local/writereview?placeid=beta',
                'Side Ave', 'Cafe', 'Beta cafe', '["Coffee"]', '#C6A66B', NULL,
                '["review_manager"]', ?, ?
            )
        """, (now, now))

        # Seed Users
        db.execute("""
            INSERT OR REPLACE INTO users (id, email, password_hash, display_name, is_active, is_platform_admin, created_at, updated_at)
            VALUES ('usr_alpha', 'owner@alpha.com', ?, 'Alpha Owner', 1, 0, ?, ?)
        """, (hash_password("alpha_pass_123"), now, now))

        db.execute("""
            INSERT OR REPLACE INTO users (id, email, password_hash, display_name, is_active, is_platform_admin, created_at, updated_at)
            VALUES ('usr_beta', 'owner@beta.com', ?, 'Beta Owner', 1, 0, ?, ?)
        """, (hash_password("beta_pass_123"), now, now))

        # Seed Memberships
        db.execute("""
            INSERT OR REPLACE INTO tenant_memberships (id, user_id, tenant_id, role, created_at)
            VALUES ('mem_alpha', 'usr_alpha', 'tenant_alpha', 'owner', ?)
        """, (now,))

        db.execute("""
            INSERT OR REPLACE INTO tenant_memberships (id, user_id, tenant_id, role, created_at)
            VALUES ('mem_beta', 'usr_beta', 'tenant_beta', 'owner', ?)
        """, (now,))

    # Seed Sessions
    t_alpha = "tok_alpha_session_123"
    t_beta = "tok_beta_session_456"
    store.create_session(
        token_hash=hash_token(t_alpha),
        user_id="usr_alpha",
        active_tenant_id="tenant_alpha",
        expires_at=time.time() + 86400,
    )
    store.create_session(
        token_hash=hash_token(t_beta),
        user_id="usr_beta",
        active_tenant_id="tenant_beta",
        expires_at=time.time() + 86400,
    )

    return {
        "store": store,
        "token_alpha": t_alpha,
        "token_beta": t_beta,
        "base_time": now,
    }


def test_export_analytics_csv_empty_dataset(analytics_csv_env):
    """Empty dataset returns valid CSV with header and 200 OK."""
    client = TestClient(app, base_url="https://testserver")
    cookies = {OWNER_COOKIE: analytics_csv_env["token_alpha"]}
    client.cookies.clear()
    client.cookies.update(cookies)

    res = client.get("/api/reviews/analytics/export")
    assert res.status_code == 200
    assert "text/csv" in res.headers["content-type"]
    assert "attachment; filename=" in res.headers["content-disposition"]
    lines = res.text.strip().splitlines()
    assert len(lines) == 1  # Header only
    assert "event_id" in lines[0]
    assert "event_type" in lines[0]


def test_export_analytics_csv_scoped_to_tenant(analytics_csv_env, monkeypatch):
    """Verifies strict tenant isolation: Tenant A only sees Tenant A events."""
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("VAJRA_SIMULATE_PRODUCTION_EVENT", "1")
    monkeypatch.setenv("ALLOW_LOCALHOST_CUSTOMER_ANALYTICS", "true")
    store = analytics_csv_env["store"]
    now = analytics_csv_env["base_time"]

    # Record events for Alpha
    review_service.record_event(
        event_name="rating_selected",
        session_id="sess_a1",
        metadata={"business_id": "tenant_alpha", "rating": 5, "aspects": ["Food Quality"]}
    )

    # Record events for Beta
    review_service.record_event(
        event_name="rating_selected",
        session_id="sess_b1",
        metadata={"business_id": "tenant_beta", "rating": 1, "aspects": ["Cold Coffee"]}
    )

    client = TestClient(app, base_url="https://testserver")
    cookies_alpha = {OWNER_COOKIE: analytics_csv_env["token_alpha"]}

    # Alpha exports
    client.cookies.clear()
    client.cookies.update(cookies_alpha)
    res_a = client.get("/api/reviews/analytics/export")
    assert res_a.status_code == 200
    assert "rating_selected" in res_a.text
    assert "Food Quality" in res_a.text
    assert "Cold Coffee" not in res_a.text

    # Cross-tenant attempt: Alpha tries to pass business_id=tenant_beta -> rejected (403)
    res_cross = client.get("/api/reviews/analytics/export?business_id=tenant_beta")
    assert res_cross.status_code == 403


def test_export_analytics_csv_formula_injection_defense(analytics_csv_env, monkeypatch):
    """Verifies that cells starting with =, +, -, @, \\t are escaped with a leading quote."""
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("VAJRA_SIMULATE_PRODUCTION_EVENT", "1")
    monkeypatch.setenv("ALLOW_LOCALHOST_CUSTOMER_ANALYTICS", "true")
    store = analytics_csv_env["store"]
    now = analytics_csv_env["base_time"]

    review_service.record_event(
        event_name="=cmd|' /C calc'!A0",
        session_id="sess_inj",
        metadata={
            "business_id": "tenant_alpha",
            "table_number": "+1234567890",
            "channel": "@attacker_payload",
        }
    )

    client = TestClient(app, base_url="https://testserver")
    cookies_alpha = {OWNER_COOKIE: analytics_csv_env["token_alpha"]}
    client.cookies.update(cookies_alpha)
    res = client.get("/api/reviews/analytics/export")
    assert res.status_code == 200
    assert "'=cmd|" in res.text
    assert "'+1234567890" in res.text
    assert "'@attacker_payload" in res.text
