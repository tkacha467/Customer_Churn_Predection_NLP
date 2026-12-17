"""
Phase 6 Regression Suite: Production Analytics Integrity Repair & Event Provenance.
Covers all 12 required scenarios in an isolated scratch SQLite database:
1. Production customer event -> counted in customer analytics
2. Local development event -> excluded from customer analytics
3. Automated test event (including spoofed client metadata) -> excluded from customer analytics
4. Preview event -> excluded from customer analytics
5. Internal admin event -> excluded from customer analytics
6. Demo/seed event -> excluded from customer analytics
7. Session ID attribution on review_ideas_generated vs missing/anonymous legacy session
8. Duplicate lifecycle events -> deduplicated
9. Single rating across multiple lifecycle events -> counted once per session (no 6-10x inflation)
10. Cross-tenant event isolation -> 403 & zero cross-tenant leakage
11. Date-range filters & Asia/Kolkata timezone boundary
12. Historical unknown provenance disclosure & assert_not_production_db safety guard
"""

import time
import uuid
from datetime import datetime
import zoneinfo
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.database.storage import ReviewStore, assert_not_production_db
from backend.app.api.document_storage import _document_services
from backend.app.api.service import review_service, classify_event_source
from backend.app.core.auth.auth import (
    _stores,
    hash_password,
    hash_token,
    generate_session_token,
    OWNER_COOKIE,
    SESSION_TTL_SECONDS,
    _login_attempts,
    _login_lock,
)


@pytest.fixture
def isolated_env(tmp_path, monkeypatch):
    db_path = tmp_path / "provenance_test.sqlite3"
    docs_path = tmp_path / "provenance_docs"
    docs_path.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("REVIEW_DB_PATH", str(db_path))
    monkeypatch.setenv("DOCUMENTS_PATH", str(docs_path))
    monkeypatch.setenv("ENVIRONMENT", "test")

    _stores.clear()
    _document_services.clear()
    with _login_lock:
        _login_attempts.clear()
    review_service._rate_limits.clear()
    review_service._dedup_cache.clear()
    review_service._active_sessions.clear()

    store = ReviewStore(database_path=str(db_path))
    orig_store = review_service._store
    review_service._store = store

    store.upsert_tenant({
        "id": "prov_alpha",
        "business_name": "Alpha Provenance",
        "category": "Restaurant",
        "status": "active",
        "entitlements": ["review_manager"],
    })
    store.upsert_tenant({
        "id": "prov_beta",
        "business_name": "Beta Provenance",
        "category": "Cafe",
        "status": "active",
        "entitlements": ["review_manager"],
    })

    owner_a = store.create_user("alpha@prov.test", hash_password("Pass123!"), "Alpha Owner", is_active=1)
    owner_b = store.create_user("beta@prov.test", hash_password("Pass123!"), "Beta Owner", is_active=1)
    store.add_membership(owner_a["id"], "prov_alpha", role="owner")
    store.add_membership(owner_b["id"], "prov_beta", role="owner")

    def client_for(user_id: str, tenant_id: str) -> TestClient:
        raw_token = generate_session_token()
        store.create_session(
            token_hash=hash_token(raw_token),
            user_id=user_id,
            active_tenant_id=tenant_id,
            expires_at=time.time() + SESSION_TTL_SECONDS,
        )
        c = TestClient(app, base_url="https://testserver")
        c.cookies.set(OWNER_COOKIE, raw_token)
        return c

    try:
        yield {
            "store": store,
            "owner_a": owner_a,
            "owner_b": owner_b,
            "client_for": client_for,
        }
    finally:
        review_service._store = orig_store
        _stores.clear()
        _document_services.clear()


def test_01_to_06_event_source_classification_and_isolation(isolated_env, monkeypatch):
    c = isolated_env["client_for"](isolated_env["owner_a"]["id"], "prov_alpha")

    # 2. Local development event (ENVIRONMENT=development, outside pytest) -> excluded
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.delenv("VAJRA_SIMULATE_PRODUCTION_EVENT", raising=False)
    res_local = review_service.record_event("session_created", str(uuid.uuid4()), tenant_id="prov_alpha", request_host="127.0.0.1:8000")
    assert res_local["event_source"] == "local_development"

    # 2b. Production env with localhost host -> still local_development
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("VAJRA_SIMULATE_PRODUCTION_EVENT", "1")
    res_local_host = review_service.record_event("session_created", str(uuid.uuid4()), tenant_id="prov_alpha", request_host="127.0.0.1:8000")
    assert res_local_host["event_source"] == "local_development"

    # 3. Automated test event (even with spoofed client metadata) -> automated_test, excluded
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.delenv("VAJRA_SIMULATE_PRODUCTION_EVENT", raising=False)
    res_test = review_service.record_event(
        "session_created",
        str(uuid.uuid4()),
        metadata={"event_source": "production_customer"},
        tenant_id="prov_alpha",
        request_host="reviews.vajra.ai",
    )
    assert res_test["event_source"] == "automated_test"

    # 4 & 5. Preview and internal_admin events -> excluded & segregated
    monkeypatch.setenv("VAJRA_SIMULATE_PRODUCTION_EVENT", "1")
    res_prev = review_service.record_event("session_created", str(uuid.uuid4()), tenant_id="prov_alpha", traffic_source="preview", request_host="reviews.vajra.ai")
    res_adm = review_service.record_event("session_created", str(uuid.uuid4()), tenant_id="prov_alpha", traffic_source="internal_admin", request_host="reviews.vajra.ai")
    assert res_prev["event_source"] == "preview"
    assert res_adm["event_source"] == "internal_admin"

    # 6. Demo/seed event -> excluded
    res_demo = review_service.record_event("session_created", str(uuid.uuid4()), tenant_id="prov_alpha", explicit_demo_seed=True, request_host="reviews.vajra.ai")
    assert res_demo["event_source"] == "demo_seed"

    # Before any production_customer event: analytics MUST be 0!
    d_zero = c.get("/api/reviews/analytics?business_id=prov_alpha").json()
    assert d_zero["qr_scans"] == 0
    assert d_zero["provenance_summary"]["verified_production_events"] == 0
    assert d_zero["provenance_summary"]["excluded_non_customer_events"] == 4  # local + local_host + test + demo (preview/admin in separate table)

    # 1. Production customer event -> counted!
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("VAJRA_SIMULATE_PRODUCTION_EVENT", "1")
    s_prod = str(uuid.uuid4())
    res_prod = review_service.record_event(
        "session_created",
        s_prod,
        metadata={"table_number": "Table 2"},
        tenant_id="prov_alpha",
        request_host="reviews.vajra.ai",
    )
    assert res_prod["event_source"] == "production_customer"

    d_one = c.get("/api/reviews/analytics?business_id=prov_alpha").json()
    assert d_one["qr_scans"] == 1
    assert d_one["provenance_summary"]["provenance_status"] == "verified_production"
    assert d_one["provenance_summary"]["verified_production_events"] == 1


def test_07_and_08_ideas_session_attribution_and_deduplication(isolated_env, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("VAJRA_SIMULATE_PRODUCTION_EVENT", "1")
    c = isolated_env["client_for"](isolated_env["owner_a"]["id"], "prov_alpha")

    # Simulate production ideas call with session_id attached
    s_id = str(uuid.uuid4())
    review_service.record_event("session_created", s_id, tenant_id="prov_alpha", request_host="reviews.vajra.ai")
    res_ideas = review_service.record_event(
        "review_ideas_generated",
        session_id=s_id,
        metadata={"business_id": "prov_alpha", "rating": 5},
        tenant_id="prov_alpha",
        session_verified=True,
        request_host="reviews.vajra.ai",
    )
    assert res_ideas["event_source"] == "production_customer"
    assert res_ideas["session_verified"] is True

    # Missing session_id stays anonymous and excluded from verified conversion
    review_service.record_event("review_ideas_generated", session_id=None, metadata={"business_id": "prov_alpha"}, tenant_id="prov_alpha", request_host="reviews.vajra.ai")

    # Duplicate Google clicks in same session deduplicate to 1
    review_service.record_event("google_maps_redirect", s_id, tenant_id="prov_alpha", request_host="reviews.vajra.ai")
    review_service.record_event("google_review_link_clicked", s_id, tenant_id="prov_alpha", request_host="reviews.vajra.ai")

    d = c.get("/api/reviews/analytics?business_id=prov_alpha").json()
    assert d["total_generations"] == 2
    assert d["google_clicks"] == 1


def test_09_single_rating_across_multiple_lifecycle_events(isolated_env, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("VAJRA_SIMULATE_PRODUCTION_EVENT", "1")
    c = isolated_env["client_for"](isolated_env["owner_a"]["id"], "prov_alpha")

    s_journey = str(uuid.uuid4())
    review_service.record_event("session_created", s_journey, tenant_id="prov_alpha", request_host="reviews.vajra.ai")
    # Guest initially taps 4 then switches to 5, then proceeds through 7 lifecycle events carrying rating: 5
    review_service.record_event("rating_selected", s_journey, metadata={"rating": 4}, tenant_id="prov_alpha", request_host="reviews.vajra.ai")
    review_service.record_event("rating_selected", s_journey, metadata={"rating": 5}, tenant_id="prov_alpha", request_host="reviews.vajra.ai")
    for ev_name in (
        "aspects_selected",
        "review_ideas_generated",
        "idea_selected",
        "review_selected",
        "review_approved",
        "review_clipboard_success",
        "google_maps_redirect",
    ):
        review_service.record_event(ev_name, s_journey, metadata={"rating": 5}, tenant_id="prov_alpha", request_host="reviews.vajra.ai")

    d = c.get("/api/reviews/analytics?business_id=prov_alpha").json()
    assert d["rating_overview"]["total_ratings"] == 1
    assert d["rating_overview"]["average_rating"] == 5.0
    assert d["rating_overview"]["distribution"] == {"5": 1}
    assert d["rating_overview"]["deduplicated"] is True
    assert d["rating_overview"]["authoritative_event"] == "rating_selected"


def test_10_and_11_cross_tenant_isolation_and_ist_timezone(isolated_env, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("VAJRA_SIMULATE_PRODUCTION_EVENT", "1")
    store = isolated_env["store"]
    c_a = isolated_env["client_for"](isolated_env["owner_a"]["id"], "prov_alpha")
    c_b = isolated_env["client_for"](isolated_env["owner_b"]["id"], "prov_beta")

    tz_utc = zoneinfo.ZoneInfo("UTC")
    utc_dt = datetime(2026, 7, 10, 23, 30, 0, tzinfo=tz_utc)  # 05:00 IST on 2026-07-11
    store.add_event({
        "event_id": str(uuid.uuid4()),
        "event_name": "session_created",
        "session_id": str(uuid.uuid4()),
        "business_id": "prov_alpha",
        "timestamp": utc_dt.timestamp(),
        "event_source": "production_customer",
        "metadata": {"event_source": "production_customer"},
    }, tenant_id="prov_alpha")

    d_a = c_a.get("/api/reviews/analytics?business_id=prov_alpha&start_date=2026-07-11&end_date=2026-07-11&timezone=Asia/Kolkata").json()
    assert d_a["qr_scans"] == 1
    assert d_a["hourly_distribution"]["05:00"] == 1

    d_b = c_b.get("/api/reviews/analytics?business_id=prov_beta").json()
    assert d_b["qr_scans"] == 0
    assert c_b.get("/api/reviews/analytics?business_id=prov_alpha").status_code == 403


def test_12_historical_unknown_disclosure_and_prod_db_guard(isolated_env):
    store = isolated_env["store"]
    c_a = isolated_env["client_for"](isolated_env["owner_a"]["id"], "prov_alpha")

    # Legacy event without event_source
    store.add_event({
        "event_id": str(uuid.uuid4()),
        "event_name": "session_created",
        "session_id": str(uuid.uuid4()),
        "business_id": "prov_alpha",
        "timestamp": time.time() - 30,
        "metadata": {},
    }, tenant_id="prov_alpha")

    d = c_a.get("/api/reviews/analytics?business_id=prov_alpha").json()
    assert d["provenance_summary"]["provenance_status"] == "historical_unknown"
    assert d["provenance_summary"]["has_unverified_historical_data"] is True
    assert d["provenance_summary"]["historical_unknown_events"] == 1
    assert "unknown origin" in d["provenance_summary"]["historical_warning"]

    # Guard must refuse the real production-development SQLite path
    with pytest.raises(RuntimeError, match="Refusing to run test/audit write operation"):
        assert_not_production_db("Project_Files/Data/nasta-ghar/reviews.sqlite3")
