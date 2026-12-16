"""
AHRE — Adaptive Hybrid Review Engine Comprehensive Automated Test Suite.

Covers all Section 26 verification areas:
  1. Strict >70% CPU & RAM independent thresholds, critical/unknown/stale telemetry, global cross-tenant effect.
  2. Recovery & hysteresis (85->72->65-> <60 for 10s -> AI_MODE, oscillation prevention).
  3. Structured dictionary coverage across industries/subcategories/1-5 ratings/EN-HI-GU + unsupported fallback,
     missing inputs, conflicting feedback preservation, regeneration variations, zero fabrication.
  4. Spy/mock proof of ZERO local ML / external LLM / AI queue invocations in DICTIONARY_MODE,
     and honest validation metadata (never falsely claiming NLP validation ran), while non-eligible
     `/api/reviews/validate` remains AQRM-protected.
  5. Atomic waiting-request queue migration, running-AI isolation, coalescing & CSTO 240s expiry isolation.
  6. Security (auth, expiry, cross-tenant, rate limits cannot be bypassed via dictionary fallback),
     AHRE_ENABLED=false restoration, and admin-only telemetry metrics.
"""

from __future__ import annotations

import re
import threading
import time

import pytest
from fastapi.testclient import TestClient

from backend.app.api.service import review_service
from backend.app.api.validator import review_validator
from backend.app.core.auth.auth import _login_attempts, _login_lock, _stores, hash_password
from backend.app.core.auth.customer_session import create_customer_session
from backend.app.core.database.storage import ReviewStore
from backend.app.core.dictionary.engine import (
    compose_dictionary_ideas,
    compose_dictionary_review,
    validate_dictionary_composition,
)
from backend.app.core.inference.ahre_config import AHREConfig, load_ahre_config
from backend.app.core.inference.aqrm_config import AQRMConfig
from backend.app.core.inference.hybrid_controller import GlobalHybridModeController, HybridMode
from backend.app.core.inference.resource_guard import (
    InferenceOverloadError,
    InferenceResourceGuard,
    SessionExpiredWhileQueuedError,
    inference_guard,
)
from backend.app.core.inference.resource_monitor import ResourceMonitor, ResourceSnapshot
from backend.app.main import app


def _snap(
    cpu: float = 25.0,
    ram: float = 40.0,
    avail_mb: float = 2048.0,
    cpu_ok: bool = True,
    ram_ok: bool = True,
    healthy: bool = True,
    stale: bool = False,
) -> ResourceSnapshot:
    return ResourceSnapshot(
        sampled_at_monotonic=time.monotonic(),
        sampled_at_epoch=time.time(),
        host_cpu_percent=cpu,
        effective_cpu_percent=cpu,
        cpu_quota_cores=2.0,
        host_ram_percent=ram,
        effective_ram_percent=ram,
        available_ram_mb=avail_mb,
        total_effective_ram_mb=4096.0,
        process_rss_mb=350.0,
        cpu_metrics_available=cpu_ok,
        ram_metrics_available=ram_ok,
        monitoring_healthy=healthy,
        is_stale=stale,
    )


@pytest.fixture(autouse=True)
def _clean_ahre_state():
    review_service._rate_limits.clear()
    inference_guard.clear_cache()
    inference_guard.monitor.set_simulated_snapshot(None)
    inference_guard.hybrid_controller.reset_for_tests()
    yield
    inference_guard.monitor.set_simulated_snapshot(None)
    inference_guard.hybrid_controller.reset_for_tests()
    inference_guard.clear_cache()
    review_service._rate_limits.clear()


# ─── 1. RESOURCE THRESHOLDS, INDEPENDENT CPU/RAM & RECOVERY HYSTERESIS ─────────


@pytest.mark.parametrize("cpu,ram,avail,cpu_ok,ram_ok,healthy,stale,expected_mode", [
    (40.0, 50.0, 2048.0, True, True, True, False, HybridMode.AI_MODE),
    (69.0, 69.0, 2048.0, True, True, True, False, HybridMode.AI_MODE),
    (70.0, 70.0, 2048.0, True, True, True, False, HybridMode.AI_MODE),
    (70.01, 50.0, 2048.0, True, True, True, False, HybridMode.DICTIONARY_MODE),
    (71.0, 50.0, 2048.0, True, True, True, False, HybridMode.DICTIONARY_MODE),
    (50.0, 70.01, 2048.0, True, True, True, False, HybridMode.DICTIONARY_MODE),
    (50.0, 71.0, 2048.0, True, True, True, False, HybridMode.DICTIONARY_MODE),
    (80.0, 60.0, 2048.0, True, True, True, False, HybridMode.DICTIONARY_MODE),
    (90.0, 40.0, 2048.0, True, True, True, False, HybridMode.DICTIONARY_MODE),
    (95.0, 40.0, 2048.0, True, True, True, False, HybridMode.CRITICAL_MODE),
    (40.0, 95.0, 2048.0, True, True, True, False, HybridMode.CRITICAL_MODE),
    (30.0, 40.0, -1.0, True, False, False, False, HybridMode.DICTIONARY_MODE),  # Unknown RAM -> no AI
    (65.0, 40.0, 2048.0, False, True, False, False, HybridMode.DICTIONARY_MODE),  # Unknown CPU -> conservative dict
    (30.0, 40.0, 2048.0, True, True, True, True, HybridMode.DICTIONARY_MODE),     # Stale -> conservative dict
])
def test_ahre_resource_thresholds_independent_cpu_and_ram(cpu, ram, avail, cpu_ok, ram_ok, healthy, stale, expected_mode):
    ctrl = GlobalHybridModeController(AHREConfig(), AQRMConfig())
    dec = ctrl.evaluate(_snap(cpu=cpu, ram=ram, avail_mb=avail, cpu_ok=cpu_ok, ram_ok=ram_ok, healthy=healthy, stale=stale), now_monotonic=1.0)
    assert dec.mode == expected_mode
    if expected_mode == HybridMode.AI_MODE:
        assert dec.use_dictionary is False and dec.allow_ai is True
    elif expected_mode == HybridMode.CRITICAL_MODE:
        assert dec.use_dictionary is False and dec.allow_ai is False and dec.critical_pressure is True
    else:
        assert dec.use_dictionary is True and dec.allow_ai is False


def test_ahre_recovery_and_hysteresis_prevent_oscillation():
    t = {"now": 0.0}
    ctrl = GlobalHybridModeController(
        AHREConfig(recovery_duration_seconds=10.0),
        AQRMConfig(),
        clock_fn=lambda: t["now"],
    )
    # 85% triggers DICTIONARY_MODE immediately
    assert ctrl.evaluate(_snap(cpu=85.0, ram=40.0), now_monotonic=0.0).mode == HybridMode.DICTIONARY_MODE
    # 72% stays DICTIONARY_MODE
    assert ctrl.evaluate(_snap(cpu=72.0, ram=40.0), now_monotonic=2.0).mode == HybridMode.DICTIONARY_MODE
    # 70% boundary during active fallback MUST stay DICTIONARY_MODE (hysteresis)
    assert ctrl.evaluate(_snap(cpu=70.0, ram=40.0), now_monotonic=3.0).mode == HybridMode.DICTIONARY_MODE
    # 65% (<70% but >=60%) holds DICTIONARY_MODE
    assert ctrl.evaluate(_snap(cpu=65.0, ram=40.0), now_monotonic=4.0).mode == HybridMode.DICTIONARY_MODE
    # Below 60% enters RECOVERY_MODE (still protects AI)
    assert ctrl.evaluate(_snap(cpu=52.0, ram=45.0), now_monotonic=10.0).mode == HybridMode.RECOVERY_MODE
    # Bounce up to 64% during recovery -> resets stabilization timer cleanly
    assert ctrl.evaluate(_snap(cpu=64.0, ram=45.0), now_monotonic=15.0).mode == HybridMode.DICTIONARY_MODE
    # Drop below 60% again at t=20s -> RECOVERY_MODE until t=30s
    assert ctrl.evaluate(_snap(cpu=48.0, ram=42.0), now_monotonic=20.0).mode == HybridMode.RECOVERY_MODE
    assert ctrl.evaluate(_snap(cpu=48.0, ram=42.0), now_monotonic=29.9).mode == HybridMode.RECOVERY_MODE
    assert ctrl.evaluate(_snap(cpu=48.0, ram=42.0), now_monotonic=30.0).mode == HybridMode.AI_MODE


def test_ahre_config_validation():
    with pytest.raises(ValueError):
        AHREConfig(cpu_ai_recovery_threshold=75.0, cpu_dictionary_threshold=70.0).validate()
    with pytest.raises(ValueError):
        AHREConfig(ram_ai_recovery_threshold=70.0, ram_dictionary_threshold=70.0).validate()


# ─── 2. STRUCTURED DICTIONARY COVERAGE, RATING PRESERVATION & ZERO FABRICATION ─


@pytest.mark.parametrize("ind,cat,aspects,biz", [
    ("restaurant", "Cafe & Coffee House", ["Coffee", "Ambience"], "Bean Spot"),
    ("hotel", "Boutique Hotel", ["Room Cleanliness", "Bed Comfort"], "Aura Inn"),
    ("fitness", "Yoga & Pilates Studio", ["Trainer Guidance"], "Zen Studio"),
    ("salon", "Barber Shop & Grooming", ["Stylist Skill", "Hygiene"], "Sharp Cuts"),
    ("retail", "Fashion & Apparel", ["Product Selection", "Checkout"], "Urban Wear"),
    ("automotive", "Automotive Service Workshop", ["Repair Quality", "Turnaround Time"], "Apex Motors"),
    ("education", "Competitive Exam Coaching", ["Faculty Expertise", "Study Material"], "Scholars Hub"),
    ("events", "Banquet & Wedding Hall", ["Venue Ambience", "Coordination"], "Royal Banquet"),
    ("travel", "Holiday Tour Operator", ["Itinerary Planning", "Communication"], "Skyway Tours"),
    ("unclassified", "General Service", ["Service Quality"], "Metro Office"),
])
def test_ahre_dictionary_industry_and_subcategory_isolation(ind, cat, aspects, biz):
    ideas = compose_dictionary_ideas(rating=5, aspects=aspects, business_name=biz, language="en", category=cat, industry_id=ind)
    assert len(ideas) == 3
    for it in ideas:
        assert biz in it["text"]
        if ind != "restaurant":
            low = it["text"].lower()
            assert "breakfast" not in low and "chai" not in low and "meal" not in low


def test_ahre_dictionary_ratings_regeneration_conflicts_and_languages():
    # Rating 1 & 2 preserve dissatisfaction with zero positive emojis
    d1 = compose_dictionary_review(rating=1, aspects=["Service"], business_name="Demo Biz", language="en")
    assert any(w in d1["review"].lower() for w in ["disappointing", "unsatisfied", "improvements"])
    assert "😊" not in d1["review"] and "❤️" not in d1["review"]

    # Conflict warning when 5-star selected with explicitly negative note (preserves note text faithfully!)
    d_conf = compose_dictionary_review(rating=5, aspects=["Service"], user_note="Staff was rude and very slow", business_name="Demo Biz", language="en")
    assert "Staff was rude and very slow" in d_conf["review"]
    assert d_conf["conflict_warning"] is not None
    v_conf = validate_dictionary_composition(rating=5, review_text=d_conf["review"], user_note="Staff was rude and very slow", conflict_warning=d_conf["conflict_warning"])
    assert v_conf["validation_mode"] == "deterministic_dictionary"
    assert v_conf["confidence"] == 0.0
    assert v_conf["rating_consistent"] is False
    assert len(v_conf["warnings"]) >= 1

    # Regeneration variation selects distinct phrasing
    d_regen = compose_dictionary_review(rating=5, aspects=["Coffee"], selected_idea=d_conf["review"], business_name="Demo Biz", language="en")
    assert d_regen["review"] != d_conf["review"]

    # Missing aspects & empty note -> neutral editable prompt without inventing claims
    ideas_empty = compose_dictionary_ideas(rating=3, aspects=[], user_note="", business_name="Bright Academy", language="en", industry_id="education")
    assert "Bright Academy" in ideas_empty[0]["text"]
    assert "ordered" not in ideas_empty[0]["text"].lower() and "discount" not in ideas_empty[0]["text"].lower()

    # HI / GU native Unicode scripts + Unicode/emoji input + unsupported fallback to English
    hi_d = compose_dictionary_review(rating=4, aspects=["सेवा"], user_note="बढ़िया 👍", business_name="टेस्ट", language="hi-IN")
    gu_d = compose_dictionary_review(rating=4, aspects=["સર્વિસ"], user_note="સરસ 🙏", business_name="ટેસ્ટ", language="gu-IN")
    fr_d = compose_dictionary_review(rating=4, aspects=["Service"], business_name="Cafe Lumiere", language="fr-FR")
    assert re.search(r"[\u0900-\u097F]", hi_d["review"])
    assert re.search(r"[\u0A80-\u0AFF]", gu_d["review"])
    assert fr_d["language"] == "english" and fr_d["language_fallback"] is True


# ─── 3. ZERO AI INFERENCE BYPASS PROOF & HONEST VALIDATION ────────────────────


def test_ahre_dictionary_mode_bypasses_all_ai_models_and_queue_globally(monkeypatch):
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_STRICT_TEST", "true")
    client = TestClient(app)

    # Simulate CPU > 70% (73%), RAM below 70% (55%) -> global DICTIONARY_MODE across tenants
    inference_guard.monitor.set_simulated_snapshot(_snap(cpu=73.0, ram=55.0))

    spy = {"nlp_validate": 0, "run_guarded": 0}
    orig_val_direct = review_validator.validate_direct
    orig_run_guarded = inference_guard.run_guarded

    def spy_val_direct(*args, **kwargs):
        spy["nlp_validate"] += 1
        return orig_val_direct(*args, **kwargs)

    def spy_run_guarded(*args, **kwargs):
        spy["run_guarded"] += 1
        return orig_run_guarded(*args, **kwargs)

    monkeypatch.setattr(review_validator, "validate_direct", spy_val_direct)
    monkeypatch.setattr(inference_guard, "run_guarded", spy_run_guarded)

    tok_a, _ = create_customer_session(business_id="default_business", tenant_id="default_business")
    tok_b, _ = create_customer_session(business_id="test_cafe", tenant_id="test_cafe")

    for tok, biz in ((tok_a, "default_business"), (tok_b, "test_cafe")):
        r_ideas = client.post(
            "/api/reviews/ideas",
            json={"business_id": biz, "rating": 5, "aspects": ["Service"], "user_note": "Quick visit", "language": "english"},
            headers={"X-Customer-Session": tok},
        )
        assert r_ideas.status_code == 200
        j_ideas = r_ideas.json()
        assert j_ideas["generation_mode"] == "dictionary"
        assert j_ideas["generation_provider"] == "ahre-dictionary-engine"

        r_gen = client.post(
            "/api/reviews/generate",
            json={"business_id": biz, "rating": 5, "aspects": ["Service"], "user_note": "Quick visit", "language": "english"},
            headers={"X-Customer-Session": tok},
        )
        assert r_gen.status_code == 200
        j_gen = r_gen.json()
        assert j_gen["generation_mode"] == "dictionary"
        assert j_gen["validation_mode"] == "deterministic_dictionary"
        assert j_gen["sentiment_confidence"] == 0.0  # Never spoofs AI NLP confidence

    # Strict proof: ZERO calls to ML validation & ZERO AI queue admissions!
    assert spy["nlp_validate"] == 0
    assert spy["run_guarded"] == 0

    # Non-eligible `/api/reviews/validate` STILL enters AQRM (`run_guarded`) & runs NLP model validation!
    r_val = client.post(
        "/api/reviews/validate",
        json={"rating": 5, "review": "Loved the friendly service today."},
        headers={"X-Customer-Session": tok_a},
    )
    assert r_val.status_code == 200
    assert spy["run_guarded"] == 1


# ─── 4. ATOMIC WAITING QUEUE MIGRATION & RUNNING AI SAFETY ────────────────────


def test_ahre_migrates_waiting_eligible_ops_without_touching_running_or_ineligible():
    mon = ResourceMonitor(sample_interval_seconds=10.0)
    # Start in AI_MODE at 65% (<70%) but simulate full active worker slot so next eligible op queues
    mon.set_simulated_snapshot(_snap(cpu=65.0, ram=40.0))
    guard = InferenceResourceGuard(
        aqrm_config=AQRMConfig(max_concurrency=1, normal_concurrency=1, elevated_concurrency=1, max_queue_depth=8),
        resource_monitor=mon,
        ahre_config=AHREConfig(),
    )
    guard.start()
    try:
        gate = threading.Event()
        running_calls = {"n": 0}
        res_holder = {}

        def running_ai():
            running_calls["n"] += 1
            gate.wait(timeout=1.5)
            return "running_ai_finished"

        def queued_ai_never_runs():
            raise AssertionError("Queued eligible AI op should have migrated to dictionary!")

        def dict_fallback():
            return "migrated_dict_result"

        def ineligible_ai():
            return "ineligible_ai_ok"

        t_run = threading.Thread(target=lambda: res_holder.__setitem__("run", guard.run_guarded(running_ai, tenant_id="t1")))
        t_run.start()
        time.sleep(0.05)

        t_elig = threading.Thread(
            target=lambda: res_holder.__setitem__(
                "elig",
                guard.run_guarded(queued_ai_never_runs, tenant_id="t2", session_jti="s_elig", fallback_fn=dict_fallback),
            )
        )
        t_inelig = threading.Thread(
            target=lambda: res_holder.__setitem__(
                "inelig",
                guard.run_guarded(ineligible_ai, tenant_id="t3", session_jti="s_inelig"),
            )
        )
        t_elig.start()
        time.sleep(0.03)
        t_inelig.start()
        time.sleep(0.05)

        # CPU crosses >70% (75%): migrate eligible queued op atomically while keeping running & ineligible intact
        mon.set_simulated_snapshot(_snap(cpu=75.0, ram=40.0))
        migrated = guard.migrate_eligible_waiting_ops()
        assert migrated == 1

        t_elig.join(timeout=2.0)
        assert res_holder["elig"] == "migrated_dict_result"

        # Running op is still accounted (active_workers==1) until released; release now and verify ineligible runs cleanly
        assert guard.get_metrics()["active_workers"] == 1
        mon.set_simulated_snapshot(_snap(cpu=40.0, ram=40.0))
        gate.set()
        t_run.join(timeout=2.0)
        t_inelig.join(timeout=2.0)
        assert res_holder["run"] == "running_ai_finished"
        assert res_holder["inelig"] == "ineligible_ai_ok"
        assert guard.get_metrics()["ahre"]["migrated_waiting_ops"] == 1
    finally:
        guard.shutdown(wait=True)


# ─── 5. SECURITY, CSTO EXPIRY & ADMIN TELEMETRY ──────────────────────────────


def test_ahre_security_expiry_disabled_mode_and_admin_metrics(tmp_path, monkeypatch):
    db_path = tmp_path / "ahre_sec.sqlite3"
    monkeypatch.setenv("REVIEW_DB_PATH", str(db_path))
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_STRICT_TEST", "true")
    _stores.clear()
    with _login_lock:
        _login_attempts.clear()

    store = ReviewStore(database_path=str(db_path))
    store.upsert_tenant({"id": "test_cafe", "business_name": "Test Cafe", "status": "active"})
    adm = store.create_user("vajra.techworks@gmail.com", hash_password("AdminPass123!"), "Admin", is_active=1, is_platform_admin=1)
    own = store.create_user("own@ahre.test", hash_password("OwnerPass123!"), "Owner", is_active=1, is_platform_admin=0)
    store.add_membership(own["id"], "test_cafe", role="owner")
    store.add_membership(adm["id"], "test_cafe", role="owner")

    client = TestClient(app)
    inference_guard.monitor.set_simulated_snapshot(_snap(cpu=78.0, ram=78.0))

    # 1. Missing/invalid/cross-tenant CSTO token CANNOT use dictionary fallback!
    assert client.post("/api/reviews/generate", json={"business_id": "test_cafe", "rating": 5}).status_code == 401
    tok_other, _ = create_customer_session(business_id="default_business", tenant_id="default_business")
    assert client.post("/api/reviews/generate", json={"business_id": "test_cafe", "rating": 5}, headers={"X-Customer-Session": tok_other}).status_code == 403

    # 2. Expired session directly into run_dictionary_guarded -> 401 expiry without executing fallback
    called = {"n": 0}
    with pytest.raises(SessionExpiredWhileQueuedError):
        inference_guard.run_dictionary_guarded(lambda: called.__setitem__("n", 1), session_expires_at=time.time() - 5.0)
    assert called["n"] == 0

    # 3. Admin-only metrics exposes `ahre` telemetry strictly to platform admin
    assert client.get("/api/platform/security-shield/aqrm/metrics").status_code == 401
    client.post("/api/auth/login", json={"email": "own@ahre.test", "password": "OwnerPass123!"})
    assert client.get("/api/platform/security-shield/aqrm/metrics").status_code == 403
    client.post("/api/auth/logout")
    client.post("/api/auth/login", json={"email": "vajra.techworks@gmail.com", "password": "AdminPass123!"})
    r_m = client.get("/api/platform/security-shield/aqrm/metrics")
    assert r_m.status_code == 200
    ahre_m = r_m.json()["ahre"]
    assert ahre_m["current_mode"] == "DICTIONARY_MODE"
    assert ahre_m["expired_before_fallback"] >= 1
    assert "ai_mode_requests" in ahre_m and "dictionary_mode_requests" in ahre_m
    _stores.clear()


def test_ahre_disabled_restores_aqrm_behavior():
    mon = ResourceMonitor(sample_interval_seconds=10.0)
    mon.set_simulated_snapshot(_snap(cpu=76.0, ram=50.0))
    guard = InferenceResourceGuard(
        aqrm_config=AQRMConfig(max_concurrency=2, normal_concurrency=2),
        resource_monitor=mon,
        ahre_config=AHREConfig(enabled=False),
    )
    guard.start()
    try:
        h_dec = guard.evaluate_hybrid_mode()[1]
        assert h_dec.mode == HybridMode.AI_MODE
        out = guard.run_guarded(lambda: "ai_ran", tenant_id="t1", fallback_fn=lambda: "dict_ran")
        assert out == "ai_ran"
    finally:
        guard.shutdown(wait=True)


def test_ahre_queue_saturation_cloud_llm_fallback_rate_limit_and_coalesced_expiry(monkeypatch):
    from backend.app.api.generator import review_generator
    from backend.app.api.llm_provider import CloudLLMProvider

    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_STRICT_TEST", "true")
    client = TestClient(app)
    tok, _ = create_customer_session(business_id="test_cafe", tenant_id="test_cafe")

    # 1. Rate-limit violations MUST remain 429 even in DICTIONARY_MODE
    inference_guard.monitor.set_simulated_snapshot(_snap(cpu=74.0, ram=40.0))
    orig_check = review_service.check_layered_rate_limit
    monkeypatch.setattr(review_service, "check_layered_rate_limit", lambda *a, **k: (False, "session", 15))
    r_rl = client.post("/api/reviews/ideas", json={"business_id": "test_cafe", "rating": 5}, headers={"X-Customer-Session": tok})
    assert r_rl.status_code == 429
    monkeypatch.setattr(review_service, "check_layered_rate_limit", orig_check)

    # 2. CloudLLM overload triggers dictionary fallback cleanly without crashing (AI_MODE utilization <=70%)
    inference_guard.monitor.set_simulated_snapshot(_snap(cpu=45.0, ram=40.0))
    inference_guard.hybrid_controller.reset_for_tests()
    fake_cloud = CloudLLMProvider.__new__(CloudLLMProvider)
    fake_cloud.generate_review_ideas = lambda **kw: []
    fake_cloud.generate_review = lambda **kw: {"review": "x", "provider": "cloud"}
    monkeypatch.setattr(review_generator, "provider", fake_cloud)

    def overload_ext(*args, **kwargs):
        raise InferenceOverloadError("External LLM saturated", error_code="QUEUE_CAPACITY_REACHED")

    monkeypatch.setattr(inference_guard, "run_external_llm_call", overload_ext)
    r_ext_fb = client.post(
        "/api/reviews/generate",
        json={"business_id": "test_cafe", "rating": 4, "aspects": ["Service"], "user_note": "Helpful staff"},
        headers={"X-Customer-Session": tok},
    )
    assert r_ext_fb.status_code == 200
    assert r_ext_fb.json()["generation_mode"] == "dictionary"
    assert r_ext_fb.json()["generation_provider"] == "ahre-dictionary-engine"
    assert inference_guard.get_metrics()["ahre"]["external_llm_fallbacks"] >= 1

    # 3. Critical pressure STILL bounds concurrent dictionary execution (not unlimited)
    guard = InferenceResourceGuard(
        aqrm_config=AQRMConfig(max_concurrency=1),
        ahre_config=AHREConfig(critical_dictionary_max_concurrency=1, dictionary_max_concurrency=4),
    )
    gate = threading.Event()
    results = []

    def slow_dict():
        gate.wait(timeout=1.0)
        return "ok"

    t1 = threading.Thread(target=lambda: results.append(guard.run_dictionary_guarded(slow_dict, critical_pressure=True)))
    t1.start()
    time.sleep(0.05)
    with pytest.raises(InferenceOverloadError) as ei:
        guard.run_dictionary_guarded(slow_dict, critical_pressure=True)
    assert ei.value.error_code == "RESOURCE_PRESSURE_CRITICAL"
    gate.set()
    t1.join(timeout=2.0)
    assert results == ["ok"]
    guard.shutdown(wait=True)

    # 4. Coalesced op migration: expiring consumer gets expiry error while valid consumer gets migrated result ONCE;
    #    all expired executes zero fallback!
    mon = ResourceMonitor(sample_interval_seconds=10.0)
    mon.set_simulated_snapshot(_snap(cpu=65.0, ram=40.0))
    g2 = InferenceResourceGuard(
        aqrm_config=AQRMConfig(max_concurrency=1, normal_concurrency=1, elevated_concurrency=1, max_queue_depth=8),
        resource_monitor=mon,
        ahre_config=AHREConfig(),
    )
    g2.start()
    try:
        blocker_ev = threading.Event()
        tb = threading.Thread(target=lambda: g2.run_guarded(lambda: blocker_ev.wait(timeout=1.5), tenant_id="t0"))
        tb.start()
        time.sleep(0.04)

        fb_calls = {"n": 0}
        now_ep = time.time()
        out = {}

        def mig_fb():
            fb_calls["n"] += 1
            return f"mig_{fb_calls['n']}"

        def _try(tag, s_id, exp):
            try:
                out[tag] = g2.run_guarded(
                    lambda: "never_ai",
                    cache_key="ahre:shared_coal",
                    tenant_id="test_cafe",
                    session_jti=s_id,
                    session_expires_at=exp,
                    fallback_fn=mig_fb,
                )
            except BaseException as exc:
                out[tag] = exc

        t_exp = threading.Thread(target=_try, args=("exp", "s_exp", now_ep + 0.15))
        t_val = threading.Thread(target=_try, args=("val", "s_val", now_ep + 20.0))
        t_exp.start()
        time.sleep(0.03)
        t_val.start()
        t_exp.join(timeout=2.0)  # First consumer expires strictly while waiting

        # Now CPU crosses 70% -> remaining valid consumer migrates cleanly ONCE
        mon.set_simulated_snapshot(_snap(cpu=74.0, ram=40.0))
        g2.migrate_eligible_waiting_ops()
        t_val.join(timeout=2.0)
        assert isinstance(out["exp"], SessionExpiredWhileQueuedError)
        assert out["val"] == "mig_1"
        assert fb_calls["n"] == 1
        blocker_ev.set()
        tb.join(timeout=2.0)
    finally:
        g2.shutdown(wait=True)
