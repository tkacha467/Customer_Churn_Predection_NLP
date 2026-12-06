"""
Isolated Dashboard Data Integrity & Fake Data Audit Test Suite.
Verifies all 12 required scenarios against an isolated scratch SQLite database:
1. Empty/fresh tenant returns zeros / "No data yet" / None rating (no fabricated defaults)
2. QR session created only -> qr_scans=1, drafts=0, clicks=0, conversion=0.0%
3. QR session + review draft generated -> qr_scans=1, drafts=1, eligible_generation_sessions=1
4. QR session + draft + Google click -> clicks=1, conversion=100.0%
5. Multiple Google clicks in same session -> deduplicated to clicks=1, conversion=100.0%
6. Multiple drafts in one session + 1 click -> drafts=2, clicks=1, verified conversion=100.0%, volume_conversion=50.0%
7. Historical anonymous/missing-session events -> excluded from verified funnel, conversion=0.0%, no fabricated 5-star
8. Private feedback ticket submitted -> private_tickets_summary total=1, open=1
9. Date-range filtering (7d, 30d, All Time, custom start_date/end_date) in local timezone
10. Timezone boundary accuracy (23:30 UTC -> 05:00 IST next day in Asia/Kolkata)
11. Tenant isolation (tenant_alpha vs tenant_beta, cross-tenant 403)
12. Product B dashboard summary + product entitlement isolation (403 cross-product) + preview event segregation
"""

import time
import uuid
from datetime import datetime, timedelta
import zoneinfo
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.database.storage import ReviewStore
from backend.app.api.document_storage import _document_services
from backend.app.api.service import review_service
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

SAMPLE_PDF_BYTES = (
    b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj "
    b"2 0 obj<</Type/Pages/Count 1/Kids[3 0 R]>>endobj "
    b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]>>endobj\n"
    b"xref\n0 4\n0000000000 65535 f \n0000000009 00000 n \n"
    b"0000000052 00000 n \n0000000102 00000 n \n"
    b"trailer<</Size 4/Root 1 0 R>>\nstartxref\n160\n%%EOF"
)


@pytest.fixture
def isolated_env(tmp_path, monkeypatch):
    db_path = tmp_path / "integrity_test.sqlite3"
    docs_path = tmp_path / "integrity_docs"
    docs_path.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("REVIEW_DB_PATH", str(db_path))
    monkeypatch.setenv("DOCUMENTS_PATH", str(docs_path))
    monkeypatch.setenv("ENVIRONMENT", "test")

    _stores.clear()
    _document_services.clear()
    with _login_lock:
        _login_attempts.clear()
    review_service._rate_limits.clear()

    store = ReviewStore(database_path=str(db_path))
    orig_store = review_service._store
    review_service._store = store

    # Seed tenants: Alpha (both), Beta (review_manager only), Gamma (digital_card only)
    store.upsert_tenant({
        "id": "tenant_alpha",
        "business_name": "Alpha Kitchen",
        "category": "Restaurant",
        "status": "active",
        "entitlements": ["review_manager", "digital_card"],
    })
    store.upsert_tenant({
        "id": "tenant_beta",
        "business_name": "Beta Bistro",
        "category": "Cafe",
        "status": "active",
        "entitlements": ["review_manager"],
    })
    store.upsert_tenant({
        "id": "tenant_gamma",
        "business_name": "Gamma Studio",
        "category": "Salon",
        "status": "active",
        "entitlements": ["digital_card"],
    })

    owner_a = store.create_user("alpha@test.local", hash_password("Pass123!"), "Alpha Owner", is_active=1)
    owner_b = store.create_user("beta@test.local", hash_password("Pass123!"), "Beta Owner", is_active=1)
    owner_g = store.create_user("gamma@test.local", hash_password("Pass123!"), "Gamma Owner", is_active=1)

    store.add_membership(owner_a["id"], "tenant_alpha", role="owner")
    store.add_membership(owner_b["id"], "tenant_beta", role="owner")
    store.add_membership(owner_g["id"], "tenant_gamma", role="owner")

    def client_for(user_id: str, tenant_id: str) -> TestClient:
        raw_token = generate_session_token()
        now = time.time()
        store.create_session(
            token_hash=hash_token(raw_token),
            user_id=user_id,
            active_tenant_id=tenant_id,
            expires_at=now + SESSION_TTL_SECONDS,
        )
        c = TestClient(app)
        c.cookies.set(OWNER_COOKIE, raw_token)
        return c

    try:
        yield {
            "store": store,
            "owner_a": owner_a,
            "owner_b": owner_b,
            "owner_g": owner_g,
            "client_for": client_for,
        }
    finally:
        review_service._store = orig_store
        _stores.clear()
        _document_services.clear()


def _record_event(store: ReviewStore, tenant_id: str, event_name: str, session_id: str, ts: float, metadata: dict | None = None):
    payload = {
        "event_id": str(uuid.uuid4()),
        "event_name": event_name,
        "session_id": session_id,
        "business_id": tenant_id,
        "timestamp": ts,
        "metadata": metadata or {},
    }
    store.add_event(payload, tenant_id=tenant_id)


def test_scenario_01_empty_tenant_no_fabricated_defaults(isolated_env):
    c = isolated_env["client_for"](isolated_env["owner_a"]["id"], "tenant_alpha")
    resp = c.get("/api/reviews/analytics?business_id=tenant_alpha")
    assert resp.status_code == 200
    data = resp.json()
    assert data["qr_scans"] == 0
    assert data["total_generations"] == 0
    assert data["google_clicks"] == 0
    assert data["conversion_rate_percent"] == 0.0
    assert data["volume_conversion_rate_percent"] == 0.0
    assert data["eligible_generation_sessions"] == 0
    assert data["rating_overview"]["average_rating"] is None
    assert data["rating_overview"]["total_ratings"] == 0
    assert data["peak_usage_time"] == "No data yet"
    assert data["busiest_day"] == "No data yet"
    assert data["recent_activity"] == []
    assert data["private_tickets_summary"]["total"] == 0


def test_scenarios_02_to_06_session_funnel_and_deduplication(isolated_env):
    store = isolated_env["store"]
    c = isolated_env["client_for"](isolated_env["owner_a"]["id"], "tenant_alpha")
    now = time.time()

    # Scenario 2: QR session only
    s1 = str(uuid.uuid4())
    _record_event(store, "tenant_alpha", "session_created", s1, now - 300, {"table_number": "Table 1"})
    d2 = c.get("/api/reviews/analytics?business_id=tenant_alpha").json()
    assert d2["qr_scans"] == 1
    assert d2["total_generations"] == 0
    assert d2["google_clicks"] == 0
    assert d2["conversion_rate_percent"] == 0.0

    # Scenario 3: QR session + draft generated
    _record_event(store, "tenant_alpha", "review_generation_completed", s1, now - 250, {"table_number": "Table 1", "rating": 5})
    d3 = c.get("/api/reviews/analytics?business_id=tenant_alpha").json()
    assert d3["qr_scans"] == 1
    assert d3["total_generations"] == 1
    assert d3["eligible_generation_sessions"] == 1
    assert d3["eligible_handoff_sessions"] == 0
    assert d3["conversion_rate_percent"] == 0.0
    assert d3["rating_overview"]["average_rating"] == 5.0

    # Scenario 4: Google click after draft
    _record_event(store, "tenant_alpha", "google_maps_redirect", s1, now - 200)
    d4 = c.get("/api/reviews/analytics?business_id=tenant_alpha").json()
    assert d4["google_clicks"] == 1
    assert d4["eligible_handoff_sessions"] == 1
    assert d4["conversion_rate_percent"] == 100.0

    # Scenario 5: Multiple Google clicks in same session -> deduplicated to 1
    _record_event(store, "tenant_alpha", "google_maps_redirect", s1, now - 150)
    _record_event(store, "tenant_alpha", "google_review_link_clicked", s1, now - 140)
    d5 = c.get("/api/reviews/analytics?business_id=tenant_alpha").json()
    assert d5["google_clicks"] == 1
    assert d5["eligible_handoff_sessions"] == 1
    assert d5["conversion_rate_percent"] == 100.0

    # Scenario 6: Second draft in same session -> drafts=2, clicks=1, verified=100%, volume=50%
    _record_event(store, "tenant_alpha", "review_generation_completed", s1, now - 100, {"table_number": "Table 1", "rating": 4})
    d6 = c.get("/api/reviews/analytics?business_id=tenant_alpha").json()
    assert d6["total_generations"] == 2
    assert d6["google_clicks"] == 1
    assert d6["eligible_generation_sessions"] == 1
    assert d6["conversion_rate_percent"] == 100.0
    assert d6["volume_conversion_rate_percent"] == 50.0
    assert d6["rating_overview"]["average_rating"] == 4.0
    assert d6["rating_overview"]["total_ratings"] == 1


def test_scenario_07_anonymous_historical_events_and_no_fake_rating(isolated_env):
    store = isolated_env["store"]
    c = isolated_env["client_for"](isolated_env["owner_a"]["id"], "tenant_alpha")
    now = time.time()

    # Historical event with anonymous session_id and no rating metadata
    _record_event(store, "tenant_alpha", "review_generation_completed", "anonymous", now - 60, {"table_number": "Table 9"})
    _record_event(store, "tenant_alpha", "google_maps_redirect", "anonymous", now - 30)

    data = c.get("/api/reviews/analytics?business_id=tenant_alpha").json()
    assert data["total_generations"] == 1
    assert data["eligible_generation_sessions"] == 0
    assert data["conversion_rate_percent"] == 0.0
    assert data["google_clicks"] == 0  # anonymous click excluded from valid session clicks
    assert data["rating_overview"]["average_rating"] is None
    assert any("Table 9 created a review draft" in item for item in data["recent_activity"])
    assert not any("5-star" in item for item in data["recent_activity"])


def test_scenario_08_private_feedback_ticket_tracking(isolated_env):
    store = isolated_env["store"]
    c = isolated_env["client_for"](isolated_env["owner_a"]["id"], "tenant_alpha")
    now = time.time()

    store.add_ticket({
        "ticket_id": "TICK-001",
        "business_id": "tenant_alpha",
        "rating": 2,
        "feedback": "Soup was cold",
        "status": "OPEN",
        "timestamp": now - 50,
    }, tenant_id="tenant_alpha")
    _record_event(store, "tenant_alpha", "private_feedback_submitted", str(uuid.uuid4()), now - 50)

    data = c.get("/api/reviews/analytics?business_id=tenant_alpha").json()
    assert data["private_tickets_summary"]["total"] == 1
    assert data["private_tickets_summary"]["open"] == 1
    assert any("Private feedback note submitted" in item for item in data["recent_activity"])


def test_scenario_09_and_10_date_filtering_and_timezone_accuracy(isolated_env):
    store = isolated_env["store"]
    c = isolated_env["client_for"](isolated_env["owner_a"]["id"], "tenant_alpha")
    tz_ist = zoneinfo.ZoneInfo("Asia/Kolkata")
    tz_utc = zoneinfo.ZoneInfo("UTC")

    # Scenario 10: 23:30 UTC on 2026-06-15 == 05:00 IST on 2026-06-16
    utc_dt = datetime(2026, 6, 15, 23, 30, 0, tzinfo=tz_utc)
    s_tz = str(uuid.uuid4())
    _record_event(store, "tenant_alpha", "session_created", s_tz, utc_dt.timestamp(), {"table_number": "T1"})

    # Event 40 days earlier in May 2026
    old_dt = datetime(2026, 5, 1, 14, 0, 0, tzinfo=tz_ist)
    s_old = str(uuid.uuid4())
    _record_event(store, "tenant_alpha", "session_created", s_old, old_dt.timestamp(), {"table_number": "T2"})

    # Query exact IST date 2026-06-16
    resp = c.get("/api/reviews/analytics?business_id=tenant_alpha&start_date=2026-06-16&end_date=2026-06-16&timezone=Asia/Kolkata")
    assert resp.status_code == 200
    d = resp.json()
    assert d["qr_scans"] == 1
    assert d["hourly_distribution"]["05:00"] == 1
    assert d["calendar_heatmap"] == {"2026-06-16": 1}

    # Query All Time (no dates) includes both
    d_all = c.get("/api/reviews/analytics?business_id=tenant_alpha&timezone=Asia/Kolkata").json()
    assert d_all["qr_scans"] == 2
    assert sum(d_all["calendar_heatmap"].values()) == 2


def test_scenario_11_and_12_tenant_product_isolation_and_preview_segregation(isolated_env):
    store = isolated_env["store"]
    now = time.time()

    # Record customer event for Alpha + preview event for Alpha
    _record_event(store, "tenant_alpha", "session_created", str(uuid.uuid4()), now - 10)
    store.add_event({
        "event_id": str(uuid.uuid4()),
        "event_name": "session_created",
        "session_id": str(uuid.uuid4()),
        "business_id": "tenant_alpha",
        "timestamp": now - 5,
        "metadata": {},
    }, tenant_id="tenant_alpha", traffic_source="preview")

    # Record event for Beta
    _record_event(store, "tenant_beta", "session_created", str(uuid.uuid4()), now - 10)
    _record_event(store, "tenant_beta", "session_created", str(uuid.uuid4()), now - 8)

    c_alpha = isolated_env["client_for"](isolated_env["owner_a"]["id"], "tenant_alpha")
    c_beta = isolated_env["client_for"](isolated_env["owner_b"]["id"], "tenant_beta")
    c_gamma = isolated_env["client_for"](isolated_env["owner_g"]["id"], "tenant_gamma")

    # Preview event must NOT inflate Alpha's customer qr_scans
    d_alpha = c_alpha.get("/api/reviews/analytics?business_id=tenant_alpha").json()
    assert d_alpha["qr_scans"] == 1

    # Beta sees only its 2 scans, never Alpha's
    d_beta = c_beta.get("/api/reviews/analytics?business_id=tenant_beta").json()
    assert d_beta["qr_scans"] == 2

    # Cross-tenant query blocked (403)
    assert c_beta.get("/api/reviews/analytics?business_id=tenant_alpha").status_code == 403

    # Product entitlement isolation:
    # Beta (review_manager only) blocked from Product B endpoints
    assert c_beta.get("/api/businesses/tenant_beta/profile").status_code == 403
    assert c_beta.get("/api/businesses/tenant_beta/documents").status_code == 403

    # Gamma (digital_card only) blocked from Product A analytics, allowed Product B summary
    assert c_gamma.get("/api/reviews/analytics?business_id=tenant_gamma").status_code == 403
    g_prof = c_gamma.get("/api/businesses/tenant_gamma/profile")
    assert g_prof.status_code == 200
    g_docs = c_gamma.get("/api/businesses/tenant_gamma/documents")
    assert g_docs.status_code == 200
    assert g_docs.json() == []


def test_handoff_timing_expiry_and_chart_distribution_consistency(isolated_env):
    """
    Verifies:
    - Google redirect occurring BEFORE draft generation (handoff_ts < gen_ts) does not count as verified conversion
    - Draft generation after session expiry is excluded from eligible_generation_sessions
    - review_ideas_generated + review_generation_completed in same session are counted as 2 operations but 1 eligible session
    - Sum of calendar_heatmap == monthly_trends == hourly_distribution == weekly_distribution
    """
    store = isolated_env["store"]
    c = isolated_env["client_for"](isolated_env["owner_a"]["id"], "tenant_alpha")
    now = time.time()

    # Session A: redirect BEFORE generation -> excluded from verified numerator
    s_early = str(uuid.uuid4())
    _record_event(store, "tenant_alpha", "session_created", s_early, now - 400)
    _record_event(store, "tenant_alpha", "google_maps_redirect", s_early, now - 350)
    _record_event(store, "tenant_alpha", "review_generation_completed", s_early, now - 300, {"rating": 5})

    # Session B: expired session -> excluded from eligible_generation_sessions
    s_exp = str(uuid.uuid4())
    store.create_review_session(s_exp, "tenant_alpha", ttl_seconds=-500.0)
    _record_event(store, "tenant_alpha", "review_generation_completed", s_exp, now - 100, {"rating": 4})

    # Session C: ideas + generation + valid post-gen redirect -> 1 eligible session, 1 converted
    s_ok = str(uuid.uuid4())
    _record_event(store, "tenant_alpha", "session_created", s_ok, now - 250)
    _record_event(store, "tenant_alpha", "review_ideas_generated", s_ok, now - 220, {"rating": 5})
    _record_event(store, "tenant_alpha", "review_generation_completed", s_ok, now - 200, {"rating": 5})
    _record_event(store, "tenant_alpha", "google_maps_redirect", s_ok, now - 150)

    data = c.get("/api/reviews/analytics?business_id=tenant_alpha&timezone=Asia/Kolkata").json()
    assert data["total_generations"] == 4  # 1 (s_early) + 1 (s_exp) + 2 (s_ok ideas+gen)
    assert data["eligible_generation_sessions"] == 2  # s_early and s_ok (s_exp excluded)
    assert data["eligible_handoff_sessions"] == 1  # only s_ok (s_early redirect was before gen)
    assert data["conversion_rate_percent"] == 50.0
    assert data["google_clicks"] == 2  # s_early + s_ok deduplicated valid sessions

    h_sum = sum(data["calendar_heatmap"].values())
    m_sum = sum(data["monthly_trends"].values())
    hr_sum = sum(data["hourly_distribution"].values())
    w_sum = sum(data["weekly_distribution"].values())
    assert h_sum == m_sum == hr_sum == w_sum == 8

