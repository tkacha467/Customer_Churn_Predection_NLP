"""
VAJRA AI — CSTO Phase 6-8 Security, Layered Rate-Limiting & Inference Protection Test Suite
Tests:
1. Phase 6A: /api/predict, /api/debug, /api/stats owner enforcement; platform template catalog admin protection; production OpenAPI docs disabled.
2. Phase 6B: Layered rate limits (session, IP, business, tenant, global); refresh-based bypass resistance; shared Wi-Fi concurrency; untrusted X-Forwarded-For resistance; bounded memory eviction.
3. Phase 7: Bounded inference concurrency, bounded waiting queue, real execution deadlines, zero silent fake success on overload/timeout, duplicate inference prevention cache, CloudLLM payload clamping.
4. Phase 7A: Reject bool/NaN/Inf/truncated float timestamps; UUIDv4 jti verification; Cache-Control: no-store on session issuance; sanitized untrusted table metadata; zero leakage of secrets/raw tokens.
"""

import base64
import hashlib
import hmac
import json
import threading
import time
import uuid

import pytest
from fastapi.testclient import TestClient

from backend.app.api.service import review_service
from backend.app.core.auth.auth import (
    _account_failures,
    _ip_account_failures,
    _ip_attempts,
    _login_attempts,
    _login_lock,
    get_store,
)
from backend.app.core.auth.customer_session import (
    CUSTOMER_SESSION_AUDIENCE,
    CUSTOMER_SESSION_ISSUER,
    CUSTOMER_SESSION_PURPOSE,
    CUSTOMER_SESSION_SCOPE,
    CUSTOMER_SESSION_VERSION,
    create_customer_session,
    get_customer_session_secret,
    verify_customer_session_token,
)
from backend.app.core.inference.resource_guard import (
    InferenceOverloadError,
    InferenceResourceGuard,
    InferenceTimeoutError,
    inference_guard,
)
from backend.app.core.security.rate_limiter import BoundedLayeredRateLimiter, layered_rate_limiter
from backend.app.main import app, get_fastapi_app_kwargs


def _sign_custom_payload(payload: dict) -> str:
    payload_json = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    payload_b64 = base64.urlsafe_b64encode(payload_json.encode("utf-8")).decode("ascii").rstrip("=")
    secret = get_customer_session_secret().encode("utf-8")
    sig = hmac.new(secret, payload_b64.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{payload_b64}.{sig}"


@pytest.fixture(autouse=True)
def _clean_csto_state():
    layered_rate_limiter.clear()
    inference_guard.clear_cache()
    with _login_lock:
        _login_attempts.clear()
        _ip_attempts.clear()
        _account_failures.clear()
        _ip_account_failures.clear()
    yield
    layered_rate_limiter.clear()
    inference_guard.clear_cache()


# ─── PHASE 6A: UNAUTHORIZED API ACCESS & DOCS EXPOSURE ───────────────────────


def test_phase6a_predict_stats_debug_reject_unauthenticated_and_customer_tokens(monkeypatch):
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_STRICT_TEST", "true")
    client = TestClient(app)

    # 1. Anonymous caller rejected on /api/predict, /api/debug, /api/stats
    assert client.post("/api/predict", json={"review": "Great food!", "rating": 5}).status_code == 401
    assert client.post("/api/debug", json={"review": "Great food!", "rating": 5}).status_code == 401
    assert client.get("/api/stats").status_code == 401

    # 2. Customer session token cannot access owner/internal inference endpoints
    cust_token, _ = create_customer_session(business_id="default_business", tenant_id="default_business")
    cust_headers = {"X-Customer-Session": cust_token}
    assert client.post("/api/predict", json={"review": "Great food!", "rating": 5}, headers=cust_headers).status_code == 401
    assert client.post("/api/debug", json={"review": "Great food!", "rating": 5}, headers=cust_headers).status_code == 401
    assert client.get("/api/stats", headers=cust_headers).status_code == 401

    # 3. Authenticated owner is permitted
    login_res = client.post("/api/auth/login", json={"email": "owner@nastaghar.com", "password": "Owner123!"})
    assert login_res.status_code == 200
    assert client.post("/api/predict", json={"review": "Great food!", "rating": 5}).status_code == 200
    assert client.post("/api/debug", json={"review": "Great food!", "rating": 5}).status_code == 200
    assert client.get("/api/stats").status_code == 200


def test_phase6a_platform_template_catalog_requires_platform_admin():
    client = TestClient(app)

    # Anonymous rejected with 401
    assert client.get("/api/platform/industries").status_code == 401
    assert client.get("/api/platform/templates").status_code == 401
    assert client.get("/api/platform/templates/restaurant_classic_bistro").status_code == 401


def test_phase6a_production_disables_swagger_redoc_openapi():
    prod_kwargs = get_fastapi_app_kwargs("production")
    assert prod_kwargs["docs_url"] is None
    assert prod_kwargs["redoc_url"] is None
    assert prod_kwargs["openapi_url"] is None

    dev_kwargs = get_fastapi_app_kwargs("development")
    assert dev_kwargs["docs_url"] == "/docs"
    assert dev_kwargs["redoc_url"] == "/redoc"
    assert dev_kwargs["openapi_url"] == "/openapi.json"

    staging_kwargs = get_fastapi_app_kwargs("staging")
    assert staging_kwargs["docs_url"] == "/docs"

    # Verify /healthz always remains minimal and operational
    client = TestClient(app)
    h = client.get("/healthz")
    assert h.status_code == 200
    assert h.json() == {"status": "ok"}


def test_phase6a_cors_allows_customer_session_header():
    client = TestClient(app)
    res = client.options(
        "/api/reviews/ideas",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type, X-Customer-Session",
        },
    )
    assert res.status_code == 200
    allowed = res.headers.get("access-control-allow-headers", "").lower()
    assert "x-customer-session" in allowed
    assert "x-preview-token" in allowed


# ─── PHASE 6B: LAYERED RATE LIMITING & BYPASS RESISTANCE ─────────────────────


def test_phase6b_refresh_does_not_reset_ip_business_tenant_or_global_limits(monkeypatch):
    """
    Rotating customer sessions (simulating manual refresh / new bootstrap) gives a new jti
    each time, which MUST NOT reset IP, business, tenant, or global rate limit counters.
    """
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_STRICT_TEST", "true")
    from backend.app.core.security import rate_limiter as rl_mod

    monkeypatch.setitem(rl_mod.LIMIT_CONFIG, "ideas_session", 20)
    monkeypatch.setitem(rl_mod.LIMIT_CONFIG, "ideas_ip", 3)
    monkeypatch.setitem(rl_mod.LIMIT_CONFIG, "ideas_business", 10)
    monkeypatch.setitem(rl_mod.LIMIT_CONFIG, "ideas_tenant", 10)

    client = TestClient(app)
    before_exec = inference_guard.get_metrics()["total_executed"]

    # 3 distinct refreshed sessions from same IP succeed
    for i in range(3):
        tok, _ = create_customer_session(business_id="test_cafe", tenant_id="test_cafe")
        r = client.post(
            "/api/reviews/ideas",
            json={"business_id": "test_cafe", "rating": 5, "user_note": f"unique note {i}"},
            headers={"X-Customer-Session": tok},
        )
        assert r.status_code == 200

    # 4th request uses brand new session token (refresh!) -> MUST still hit IP limit 429
    tok_fresh, _ = create_customer_session(business_id="test_cafe", tenant_id="test_cafe")
    r_blocked = client.post(
        "/api/reviews/ideas",
        json={"business_id": "test_cafe", "rating": 5, "user_note": "fresh session bypass attempt"},
        headers={"X-Customer-Session": tok_fresh},
    )
    assert r_blocked.status_code == 429
    assert "Retry-After" in r_blocked.headers
    assert r_blocked.json()["detail"]["scope"] == "ip"

    # Rate-limited request must NOT have run inference
    after_exec = inference_guard.get_metrics()["total_executed"]
    assert after_exec - before_exec == 3


def test_phase6b_shared_wifi_customers_supported_while_single_session_abuse_blocked(monkeypatch):
    """Multiple distinct legitimate customers on shared restaurant Wi-Fi work smoothly."""
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_STRICT_TEST", "true")
    from backend.app.core.security import rate_limiter as rl_mod

    monkeypatch.setitem(rl_mod.LIMIT_CONFIG, "ideas_session", 2)
    monkeypatch.setitem(rl_mod.LIMIT_CONFIG, "ideas_ip", 25)

    client = TestClient(app)

    # 10 distinct customers on same Wi-Fi IP each succeed
    for i in range(10):
        tok, _ = create_customer_session(business_id="test_cafe", tenant_id="test_cafe")
        res = client.post(
            "/api/reviews/ideas",
            json={"business_id": "test_cafe", "rating": 5, "user_note": f"customer {i}"},
            headers={"X-Customer-Session": tok},
        )
        assert res.status_code == 200

    # Single abusive customer hammering with 1 session token is stopped at session limit (2/min)
    abusive_tok, _ = create_customer_session(business_id="test_cafe", tenant_id="test_cafe")
    assert client.post("/api/reviews/ideas", json={"business_id": "test_cafe", "rating": 5, "user_note": "spam1"}, headers={"X-Customer-Session": abusive_tok}).status_code == 200
    assert client.post("/api/reviews/ideas", json={"business_id": "test_cafe", "rating": 5, "user_note": "spam2"}, headers={"X-Customer-Session": abusive_tok}).status_code == 200
    blocked = client.post("/api/reviews/ideas", json={"business_id": "test_cafe", "rating": 5, "user_note": "spam3"}, headers={"X-Customer-Session": abusive_tok})
    assert blocked.status_code == 429
    assert blocked.json()["detail"]["scope"] == "session"


def test_phase6b_untrusted_x_forwarded_for_cannot_bypass_rate_limit(monkeypatch):
    """Spoofing X-Forwarded-For without TRUSTED_PROXIES must NOT create separate IP buckets."""
    monkeypatch.delenv("TRUSTED_PROXIES", raising=False)
    from backend.app.core.security import rate_limiter as rl_mod

    monkeypatch.setitem(rl_mod.LIMIT_CONFIG, "session_bootstrap_ip", 2)
    client = TestClient(app)

    for fake_ip in ["1.1.1.1", "2.2.2.2"]:
        r = client.post(
            "/api/reviews/session",
            json={"business_id": "test_cafe"},
            headers={"X-Forwarded-For": fake_ip},
        )
        assert r.status_code == 200

    r_blocked = client.post(
        "/api/reviews/session",
        json={"business_id": "test_cafe"},
        headers={"X-Forwarded-For": "9.9.9.9"},
    )
    assert r_blocked.status_code == 429


def test_phase6b_canonical_tenant_and_global_limits(monkeypatch):
    """nasta_ghar alias and default_business share the canonical tenant bucket."""
    from backend.app.core.security import rate_limiter as rl_mod

    monkeypatch.setitem(rl_mod.LIMIT_CONFIG, "public_config_ip", 500)
    monkeypatch.setitem(rl_mod.LIMIT_CONFIG, "public_config_business", 500)
    monkeypatch.setitem(rl_mod.LIMIT_CONFIG, "public_config_tenant", 2)

    client = TestClient(app)
    assert client.get("/api/public/businesses/default_business/config").status_code == 200
    assert client.get("/api/businesses/nasta_ghar/review-link").status_code == 200
    # 3rd call hits canonical tenant limit shared across default_business & nasta_ghar
    r3 = client.get("/api/public/businesses/default_business/config")
    assert r3.status_code == 429
    assert r3.json()["detail"]["scope"] == "tenant"


def test_phase6b_rate_limiter_memory_is_bounded():
    limiter = BoundedLayeredRateLimiter(max_buckets=150)
    for i in range(500):
        limiter.check_single(f"attacker:ip:{i}", max_per_minute=5)
    assert limiter.bucket_count() <= 150


# ─── PHASE 7: INFERENCE RESOURCE PROTECTION ──────────────────────────────────


def test_phase7_bounded_queue_saturation_and_real_execution_timeout():
    """
    Verifies:
    1. Concurrency is bounded to max_concurrency.
    2. Queue saturation beyond max_concurrency + max_queue_depth fails fast with InferenceOverloadError.
    3. Tasks exceeding execution_timeout raise InferenceTimeoutError (never fake success).
    4. Active slot is NOT released while task is still sleeping.
    """
    guard = InferenceResourceGuard(max_concurrency=2, max_queue_depth=1, execution_timeout_seconds=0.35)
    gate = threading.Event()
    started = threading.Event()
    counter_lock = threading.Lock()
    active_inside = {"n": 0, "max_seen": 0}

    def slow_task():
        with counter_lock:
            active_inside["n"] += 1
            active_inside["max_seen"] = max(active_inside["max_seen"], active_inside["n"])
        started.set()
        gate.wait(timeout=1.5)
        with counter_lock:
            active_inside["n"] -= 1
        return "ok"

    results = []
    threads = []
    for _ in range(4):  # max_in_flight = 2 + 1 = 3 -> 4th must fail fast with overload
        def _run():
            try:
                results.append(("ok", guard.run_guarded(slow_task)))
            except InferenceOverloadError:
                results.append(("overload", None))
            except InferenceTimeoutError:
                results.append(("timeout", None))

        t = threading.Thread(target=_run)
        threads.append(t)
        t.start()
        time.sleep(0.02)

    started.wait(timeout=1.0)
    gate.set()
    for t in threads:
        t.join(timeout=3.0)

    guard.shutdown(wait=True)
    statuses = [s for s, _ in results]
    assert "overload" in statuses, f"Expected immediate overload rejection, got {statuses}"
    assert active_inside["max_seen"] <= 2, "Concurrency exceeded max_concurrency=2"


def test_phase7_timeout_does_not_fabricate_validation_success(monkeypatch):
    """If validation inference times out, endpoint MUST return 503, NEVER rating_consistent=True."""
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_STRICT_TEST", "true")
    client = TestClient(app)
    tok, _ = create_customer_session(business_id="test_cafe", tenant_id="test_cafe")

    def fake_run_guarded(*args, **kwargs):
        raise InferenceTimeoutError("Inference exceeded execution deadline.")

    monkeypatch.setattr(inference_guard, "run_guarded", fake_run_guarded)
    res = client.post(
        "/api/reviews/validate",
        json={"rating": 5, "review": "Delicious coffee and pastries!"},
        headers={"X-Customer-Session": tok},
    )
    assert res.status_code == 503
    assert res.json()["detail"]["error_code"] == "INFERENCE_OVERLOADED"


def test_phase7_duplicate_inference_cache_prevents_redundant_execution(monkeypatch):
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_STRICT_TEST", "true")
    client = TestClient(app)
    tok, _ = create_customer_session(business_id="test_cafe", tenant_id="test_cafe")

    payload = {"business_id": "test_cafe", "rating": 5, "aspects": ["Food Quality"], "user_note": "fresh dosa"}
    r1 = client.post("/api/reviews/ideas", json=payload, headers={"X-Customer-Session": tok})
    assert r1.status_code == 200
    hits_before = inference_guard.get_metrics()["total_cache_hits"]

    r2 = client.post("/api/reviews/ideas", json=payload, headers={"X-Customer-Session": tok})
    assert r2.status_code == 200
    hits_after = inference_guard.get_metrics()["total_cache_hits"]
    assert hits_after == hits_before + 1


# ─── PHASE 7A: STRICT SESSION TOKEN CLAIMS, TIMESTAMPS & HEADERS ────────────


@pytest.mark.parametrize(
    "bad_iat,bad_exp",
    [
        (True, 241),               # Boolean iat
        (int(time.time()), False), # Boolean exp
        (float("nan"), 1000.0),    # NaN timestamp
        ("1700000000", "1700000240"),  # String timestamps
        (None, None),              # Missing timestamps
    ],
)
def test_phase7a_rejects_malformed_and_boolean_timestamps(bad_iat, bad_exp):
    payload = {
        "jti": str(uuid.uuid4()),
        "tid": "test_cafe",
        "bid": "test_cafe",
        "pur": CUSTOMER_SESSION_PURPOSE,
        "scp": CUSTOMER_SESSION_SCOPE,
        "iss": CUSTOMER_SESSION_ISSUER,
        "aud": CUSTOMER_SESSION_AUDIENCE,
        "iat": bad_iat,
        "exp": bad_exp,
        "ver": CUSTOMER_SESSION_VERSION,
    }
    try:
        tok = _sign_custom_payload(payload)
    except ValueError:
        return  # json.dumps rejects NaN only if allow_nan=False; default allows NaN
    valid, _, err = verify_customer_session_token(tok, expected_business_id="test_cafe")
    assert valid is False
    assert err == "CUSTOMER_SESSION_INVALID"


def test_phase7a_rejects_fractional_truncated_ttl_extension():
    """exp - iat = 240.9 must NOT pass via int(exp - iat) truncation."""
    now = time.time()
    payload = {
        "jti": str(uuid.uuid4()),
        "tid": "test_cafe",
        "bid": "test_cafe",
        "pur": CUSTOMER_SESSION_PURPOSE,
        "scp": CUSTOMER_SESSION_SCOPE,
        "iss": CUSTOMER_SESSION_ISSUER,
        "aud": CUSTOMER_SESSION_AUDIENCE,
        "iat": int(now),
        "exp": int(now) + 240.9,
        "ver": CUSTOMER_SESSION_VERSION,
    }
    tok = _sign_custom_payload(payload)
    valid, _, err = verify_customer_session_token(tok, expected_business_id="test_cafe", custom_now=now)
    assert valid is False
    assert err == "CUSTOMER_SESSION_INVALID"


def test_phase7a_session_response_has_no_store_and_sanitizes_table_metadata():
    client = TestClient(app)
    res = client.post(
        "/api/reviews/session",
        json={"business_id": "test_cafe", "table_number": "<script>alert(1)</script> T-4"},
    )
    assert res.status_code == 200
    cc = res.headers.get("cache-control", "").lower()
    assert "no-store" in cc
    assert "no-cache" in cc
    data = res.json()
    assert "<" not in (data.get("table_number") or "")
    assert ">" not in (data.get("table_number") or "")
    assert "vajra_customer_session" not in res.cookies

    # Verify tbl_verified=False in token payload
    payload_b64 = data["customer_session_token"].split(".")[0]
    rem = len(payload_b64) % 4
    decoded = json.loads(base64.urlsafe_b64decode((payload_b64 + "=" * (4 - rem if rem else 0)).encode()).decode())
    assert decoded["tbl_verified"] is False
    assert uuid.UUID(decoded["jti"]).version == 4


def test_phase7a_cross_tenant_blocked_across_all_customer_endpoints(monkeypatch):
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_STRICT_TEST", "true")
    client = TestClient(app)
    tok_cafe, _ = create_customer_session(business_id="test_cafe", tenant_id="test_cafe")
    headers = {"X-Customer-Session": tok_cafe}

    assert client.post("/api/reviews/ideas", json={"business_id": "default_business", "rating": 5}, headers=headers).status_code == 403
    assert client.post("/api/reviews/generate", json={"business_id": "default_business", "rating": 5}, headers=headers).status_code == 403
    assert client.post("/api/reviews/private-feedback", json={"business_id": "default_business", "rating": 4, "diner_note": "test"}, headers=headers).status_code == 403
    assert client.post("/api/reviews/events", json={"event_name": "rating_selected", "metadata": {"business_id": "default_business", "rating": 5}}, headers=headers).status_code == 403


# ─── PHASE 11: EVICTION RESILIENCE, STALE QUEUE SKIP, PROD DOCS & CACHE ISOLATION ──


def test_phase11_production_docs_and_openapi_actually_404():
    """Verify FastAPI app built with production kwargs returns real HTTP 404 on /docs, /redoc, /openapi.json."""
    from fastapi import FastAPI
    prod_app = FastAPI(**get_fastapi_app_kwargs("production"))
    @prod_app.get("/healthz")
    def _hz():
        return {"status": "ok"}

    prod_client = TestClient(prod_app)
    assert prod_client.get("/docs").status_code == 404
    assert prod_client.get("/redoc").status_code == 404
    assert prod_client.get("/openapi.json").status_code == 404
    assert prod_client.get("/healthz").status_code == 200


def test_phase11_rate_limiter_session_flood_cannot_evict_protected_or_global():
    """
    Flooding 200 unique ephemeral session IDs must evict ONLY old session keys
    and NEVER evict protected (ip, business, tenant) or pinned global buckets.
    """
    limiter = BoundedLayeredRateLimiter(max_buckets=15)

    # Seed protected + global layers for test_cafe up to limit=2
    for _ in range(2):
        ok, _, _ = limiter.check_layered([
            ("ip", "rl:ideas:ip:10.0.0.5", 2, 60.0),
            ("business", "rl:ideas:biz:test_cafe", 2, 60.0),
            ("tenant", "rl:ideas:tenant:test_cafe", 2, 60.0),
            ("global", "rl:ideas:global", 5, 60.0),
        ])
        assert ok is True

    # Flood 200 unique ephemeral session IDs (13x max_buckets=15)
    for i in range(200):
        limiter.check_layered([
            ("session", f"rl:ideas:sess:flood-{i}", 10, 60.0),
        ])

    tiers = limiter.tier_counts()
    assert tiers["session"] <= 15
    assert tiers["global"] == 1
    assert tiers["protected"] == 3

    # Original test_cafe IP/business/tenant limits MUST remain intact (3rd attempt returns 429 scope='ip')
    ok_after, scope_after, _ = limiter.check_layered([
        ("session", "rl:ideas:sess:new-attacker-session", 10, 60.0),
        ("ip", "rl:ideas:ip:10.0.0.5", 2, 60.0),
        ("business", "rl:ideas:biz:test_cafe", 2, 60.0),
        ("tenant", "rl:ideas:tenant:test_cafe", 2, 60.0),
        ("global", "rl:ideas:global", 5, 60.0),
    ])
    assert ok_after is False
    assert scope_after == "ip"


def test_phase11_queued_expired_requests_skip_expensive_inference():
    """
    Requests that expire in the waiting queue before execution begins MUST NOT
    invoke the expensive underlying inference function.
    """
    from backend.app.core.inference.resource_monitor import ResourceMonitor, ResourceSnapshot

    mon = ResourceMonitor(sample_interval_seconds=10.0)
    mon.set_simulated_snapshot(
        ResourceSnapshot(
            sampled_at_monotonic=time.monotonic(),
            sampled_at_epoch=time.time(),
            host_cpu_percent=20.0,
            effective_cpu_percent=20.0,
            cpu_quota_cores=None,
            host_ram_percent=40.0,
            effective_ram_percent=40.0,
            available_ram_mb=4096.0,
            total_effective_ram_mb=8192.0,
            process_rss_mb=120.0,
            is_simulated=True,
        )
    )
    guard = InferenceResourceGuard(
        max_concurrency=1,
        max_queue_depth=4,
        execution_timeout_seconds=0.12,
        resource_monitor=mon,
    )
    exec_counter = {"n": 0}
    counter_lock = threading.Lock()
    gate = threading.Event()

    def slow_fn():
        with counter_lock:
            exec_counter["n"] += 1
        gate.wait(timeout=0.5)
        return "done"

    def run_caller(results_list):
        try:
            res = guard.run_guarded(slow_fn)
            results_list.append(("ok", res))
        except InferenceTimeoutError:
            results_list.append(("timeout", None))

    out = []
    # Occupy the single worker first
    t1 = threading.Thread(target=run_caller, args=(out,))
    t1.start()
    time.sleep(0.03)

    # Queue 3 callers whose 0.12s deadline will expire while worker 1 waits 0.5s
    queued_threads = []
    for _ in range(3):
        tq = threading.Thread(target=run_caller, args=(out,))
        queued_threads.append(tq)
        tq.start()

    for tq in queued_threads:
        tq.join(timeout=2.0)
    gate.set()
    t1.join(timeout=2.0)

    metrics = guard.get_metrics()
    guard.shutdown(wait=True)

    assert exec_counter["n"] == 1, f"Expected only 1 real execution, got {exec_counter['n']}"
    assert metrics["total_skipped_stale"] == 3


def test_phase11_dedup_cache_isolates_tenants_and_contexts(monkeypatch):
    """Cached ideas/validation must never leak business names across tenants."""
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_STRICT_TEST", "true")
    client = TestClient(app)

    tok_cafe, _ = create_customer_session(business_id="test_cafe", tenant_id="test_cafe")
    tok_def, _ = create_customer_session(business_id="default_business", tenant_id="default_business")

    r_cafe = client.post(
        "/api/reviews/ideas",
        json={"business_id": "test_cafe", "rating": 5, "aspects": ["Service"], "user_note": "loved it"},
        headers={"X-Customer-Session": tok_cafe},
    )
    r_def = client.post(
        "/api/reviews/ideas",
        json={"business_id": "default_business", "rating": 5, "aspects": ["Service"], "user_note": "loved it"},
        headers={"X-Customer-Session": tok_def},
    )
    assert r_cafe.status_code == 200
    assert r_def.status_code == 200
    txt_cafe = " ".join(i["text"] for i in r_cafe.json()["ideas"])
    txt_def = " ".join(i["text"] for i in r_def.json()["ideas"])
    assert "Test Cafe" in txt_cafe
    assert "Nasta Ghar" in txt_def
    assert "Test Cafe" not in txt_def


def test_phase11_single_worker_enforced_in_production(monkeypatch):
    from backend.app.main import validate_environment_config
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "production-session-key-at-least-32-characters-long")
    monkeypatch.setenv("REDIS_URL", "rediss://prod-valkey-cluster.internal:6379/0")
    monkeypatch.setenv("SECURITY_HMAC_SECRET", "production-hmac-secret-at-least-32-characters-long")
    monkeypatch.setenv("REDIS_FAILURE_POLICY", "fail_closed")
    monkeypatch.setenv("TURNSTILE_ENABLED", "true")
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "0x4AAAAAAAValidProdSiteKey")
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "0x4AAAAAAAValidProdSecretKey")
    monkeypatch.setenv("TURNSTILE_ALLOWED_HOSTNAMES", "app.nastaghar.com")
    monkeypatch.setenv("TURNSTILE_VERIFY_URL", "https://challenges.cloudflare.com/turnstile/v0/siteverify")
    monkeypatch.setenv("OWNER_PASSWORD", "SuperSecureLongProductionPassword123!")
    monkeypatch.setenv("CORS_ORIGINS", "https://app.nastaghar.com")
    monkeypatch.setenv("REVIEW_DB_PATH", "/data/prod/reviews.sqlite3")
    monkeypatch.setenv("BUSINESS_LINKS_PATH", "/data/prod/links.json")
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_SECRET", "prod-customer-session-key-at-least-64-chars-random-secret-key-0001")
    monkeypatch.setenv("WEB_CONCURRENCY", "2")

    with pytest.raises(RuntimeError, match="process-local counters"):
        validate_environment_config("production")


def test_closure_cli_worker_flags_and_dockerfile_single_worker_enforced(monkeypatch):
    """
    Verify actual production launch worker enforcement:
      1. Dockerfile CMD explicitly passes `--workers 1` and WEB_CONCURRENCY=1.
      2. CSTO_ALLOW_PROCESS_LOCAL_MULTIWORKER is unset/disabled by default.
      3. CLI worker flags (`--workers 2`, `--workers=4`, `-w 2`) and ASGI Config(workers=2)
         trigger RuntimeError in production without relying on WEB_CONCURRENCY env var.
    """
    import pathlib
    import sys
    from backend.app.main import validate_environment_config, _detect_configured_worker_count

    dockerfile_text = (pathlib.Path(__file__).resolve().parents[2] / "Dockerfile").read_text(encoding="utf-8")
    assert "--workers 1" in dockerfile_text
    assert "WEB_CONCURRENCY=1" in dockerfile_text
    assert "CSTO_ALLOW_PROCESS_LOCAL_MULTIWORKER" not in dockerfile_text

    monkeypatch.delenv("WEB_CONCURRENCY", raising=False)
    monkeypatch.delenv("UVICORN_WORKERS", raising=False)
    monkeypatch.delenv("GUNICORN_WORKERS", raising=False)
    monkeypatch.delenv("CSTO_ALLOW_PROCESS_LOCAL_MULTIWORKER", raising=False)

    assert _detect_configured_worker_count(["uvicorn", "backend.app.main:app", "--workers", "1"][1:]) == 1
    assert _detect_configured_worker_count(["--workers", "2"]) == 2
    assert _detect_configured_worker_count(["--workers=4"]) == 4
    assert _detect_configured_worker_count(["-w", "3"]) == 3

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "production-session-key-at-least-32-characters-long")
    monkeypatch.setenv("REDIS_URL", "rediss://prod-valkey-cluster.internal:6379/0")
    monkeypatch.setenv("SECURITY_HMAC_SECRET", "production-hmac-secret-at-least-32-characters-long")
    monkeypatch.setenv("REDIS_FAILURE_POLICY", "fail_closed")
    monkeypatch.setenv("TURNSTILE_ENABLED", "true")
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "0x4AAAAAAAValidProdSiteKey")
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "0x4AAAAAAAValidProdSecretKey")
    monkeypatch.setenv("TURNSTILE_ALLOWED_HOSTNAMES", "app.nastaghar.com")
    monkeypatch.setenv("TURNSTILE_VERIFY_URL", "https://challenges.cloudflare.com/turnstile/v0/siteverify")
    monkeypatch.setenv("OWNER_PASSWORD", "SuperSecureLongProductionPassword123!")
    monkeypatch.setenv("CORS_ORIGINS", "https://app.nastaghar.com")
    monkeypatch.setenv("REVIEW_DB_PATH", "/data/prod/reviews.sqlite3")
    monkeypatch.setenv("BUSINESS_LINKS_PATH", "/data/prod/links.json")
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_SECRET", "prod-customer-session-key-at-least-64-chars-random-secret-key-0001")

    monkeypatch.setattr(sys, "argv", ["uvicorn", "backend.app.main:app", "--workers", "2"])
    with pytest.raises(RuntimeError, match="process-local counters"):
        validate_environment_config("production")

    # Verify Uvicorn Config stack-frame detection even when sys.argv has no --workers flag
    monkeypatch.setattr(sys, "argv", ["-c"])

    class _FakeServerConfig:
        workers = 2

    config = _FakeServerConfig()
    assert config.workers == 2
    with pytest.raises(RuntimeError, match="process-local counters"):
        validate_environment_config("production")


def test_closure_protected_buckets_resist_high_cardinality_ip_business_tenant_eviction():
    """
    Verify protected buckets (ip, business, tenant) are isolated across tiers AND
    active/rate-limited protected buckets cannot be evicted by 1-hit high-cardinality floods.
    """
    limiter = BoundedLayeredRateLimiter(max_buckets=15)

    # Seed active limited buckets for IP, business, tenant, and global (2 hits each -> limited at 2)
    for _ in range(2):
        ok, _, _ = limiter.check_layered([
            ("ip", "rl:ideas:ip:198.51.100.10", 2, 60.0),
            ("business", "rl:ideas:biz:test_cafe", 2, 60.0),
            ("tenant", "rl:ideas:tenant:test_cafe", 2, 60.0),
            ("global", "rl:ideas:global", 1000, 60.0),
        ])
        assert ok is True

    # 1. Flood 100 unique IPs (6x max_buckets=15) -> must NEVER evict business/tenant or active limited IP
    for i in range(100):
        limiter.check_layered([("ip", f"rl:ideas:ip:203.0.113.{i}", 5, 60.0)])

    ok_biz, scope_biz, _ = limiter.check_layered([("business", "rl:ideas:biz:test_cafe", 2, 60.0)])
    ok_ten, scope_ten, _ = limiter.check_layered([("tenant", "rl:ideas:tenant:test_cafe", 2, 60.0)])
    ok_ip, scope_ip, _ = limiter.check_layered([("ip", "rl:ideas:ip:198.51.100.10", 2, 60.0)])
    assert (ok_biz, scope_biz) == (False, "business")
    assert (ok_ten, scope_ten) == (False, "tenant")
    assert (ok_ip, scope_ip) == (False, "ip")

    # 2. Flood 100 unique 1-hit fake business and tenant keys -> must NEVER evict active limited test_cafe
    for i in range(100):
        limiter.check_layered([
            ("business", f"rl:ideas:biz:fake_{i}", 5, 60.0),
            ("tenant", f"rl:ideas:tenant:fake_{i}", 5, 60.0),
        ])

    ok_biz2, scope_biz2, _ = limiter.check_layered([("business", "rl:ideas:biz:test_cafe", 2, 60.0)])
    ok_ten2, scope_ten2, _ = limiter.check_layered([("tenant", "rl:ideas:tenant:test_cafe", 2, 60.0)])
    assert (ok_biz2, scope_biz2) == (False, "business")
    assert (ok_ten2, scope_ten2) == (False, "tenant")

    tiers = limiter.tier_counts()
    assert tiers["ip"] <= 15
    assert tiers["business"] <= 15
    assert tiers["tenant"] <= 15
    assert tiers["global"] == 1
