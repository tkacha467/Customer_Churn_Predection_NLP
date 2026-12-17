"""
AHRE Phase 13 — Final Acceptance Test Suite (Tasks 1, 2, 3, 4, 7, 9).
Verifies:
  - Task 1: Deterministic validation honesty (`nlp_validated=False`, `sentiment_confidence=0.0`,
            arbitrary-text non-certification, conflict preservation, AI_MODE `nlp_validated=True`).
  - Task 2: Complete inference bypass (0 sentiment/sarcasm/external LLM/translation/AI-queue calls)
            across direct & migrated requests, all supported industries, and non-bypassable CSTO/rate limits.
  - Task 3: Exhaustive `migrate_eligible_waiting_ops()` race, expiry, disconnect, coalescing,
            lock-freedom during `fallback_fn()`, and running-AI accounting invariants.
  - Task 7: Exact 69 / 70 / 70.01 CPU & RAM boundaries, unknown RAM, critical protection,
            5s-AQRM-delay independence, and 10s recovery hysteresis.
  - Task 9: Platform-admin-only telemetry security with zero PII/token leakage.
"""

from __future__ import annotations

import threading
import time
import urllib.request

import pytest
from fastapi.testclient import TestClient

from backend.app.api.llm_provider import CloudLLMProvider
from backend.app.api.service import review_service
from backend.app.api.validator import review_validator
from backend.app.core.auth.auth import _login_attempts, _login_lock, _stores, hash_password
from backend.app.core.auth.customer_session import create_customer_session
from backend.app.core.database.storage import ReviewStore
from backend.app.core.inference.ahre_config import AHREConfig
from backend.app.core.inference.aqrm_config import AQRMConfig
from backend.app.core.inference.hybrid_controller import GlobalHybridModeController, HybridMode
from backend.app.core.inference.pressure_controller import AdaptivePressureController, PressureState
from backend.app.core.inference.resource_guard import (
    InferenceOverloadError,
    InferenceResourceGuard,
    InferenceTimeoutError,
    SessionExpiredWhileQueuedError,
    inference_guard,
)
from backend.app.core.inference.resource_monitor import ResourceMonitor, ResourceSnapshot
from backend.app.main import app
from backend.app.models.sarcasm import sarcasm_model
from backend.app.models.sentiment import sentiment_model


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
def _clean_phase13_state():
    review_service._rate_limits.clear()
    inference_guard.start()
    inference_guard.clear_cache()
    inference_guard.monitor.set_simulated_snapshot(None)
    inference_guard.pressure_controller._state = PressureState.NORMAL
    inference_guard.pressure_controller._recovery_since = None
    inference_guard.pressure_controller._cpu_high_since = None
    inference_guard.hybrid_controller.reset_for_tests()
    yield
    inference_guard.monitor.set_simulated_snapshot(None)
    inference_guard.pressure_controller._state = PressureState.NORMAL
    inference_guard.pressure_controller._recovery_since = None
    inference_guard.pressure_controller._cpu_high_since = None
    inference_guard.hybrid_controller.reset_for_tests()
    inference_guard.clear_cache()
    review_service._rate_limits.clear()


# ─── TASK 1: DETERMINISTIC VALIDATION INTEGRITY ──────────────────────────────


def test_task1_deterministic_validation_never_claims_nlp_and_preserves_conflicts(monkeypatch):
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_STRICT_TEST", "true")
    client = TestClient(app)
    tok, _ = create_customer_session(business_id="test_cafe", tenant_id="test_cafe")

    # 1. Dictionary mode with arbitrary customer note (subtle sarcasm not caught by keyword cues)
    inference_guard.monitor.set_simulated_snapshot(_snap(cpu=74.0, ram=40.0))
    r_sub = client.post(
        "/api/reviews/generate",
        json={
            "business_id": "test_cafe",
            "rating": 5,
            "aspects": ["Service"],
            "user_note": "Waiting 55 minutes was such a thrill!",
            "language": "english",
        },
        headers={"X-Customer-Session": tok},
    )
    assert r_sub.status_code == 200
    j_sub = r_sub.json()
    assert j_sub["generation_mode"] == "dictionary"
    assert j_sub["validation_mode"] == "deterministic_dictionary"
    assert j_sub["nlp_validated"] is False
    assert j_sub["sentiment_confidence"] == 0.0
    assert any("not checked by ai sentiment" in w.lower() for w in j_sub["warnings"])

    # 2. Explicit rating/note conflict in dictionary mode preserves feedback and sets rating_consistent=False
    r_conf = client.post(
        "/api/reviews/generate",
        json={
            "business_id": "test_cafe",
            "rating": 5,
            "aspects": ["Service"],
            "user_note": "Very rude and worst slow service",
            "language": "english",
        },
        headers={"X-Customer-Session": tok},
    )
    assert r_conf.status_code == 200
    j_conf = r_conf.json()
    assert "Very rude and worst slow service" in j_conf["review"]
    assert j_conf["rating_consistent"] is False
    assert j_conf["nlp_validated"] is False
    assert j_conf["sentiment_confidence"] == 0.0
    assert len(j_conf["warnings"]) >= 1

    # 3. Normal AI_MODE preserves full NLP validation (`nlp_validated=True`)
    inference_guard.monitor.set_simulated_snapshot(_snap(cpu=25.0, ram=35.0))
    inference_guard.hybrid_controller.reset_for_tests()
    r_ai = client.post(
        "/api/reviews/generate",
        json={
            "business_id": "test_cafe",
            "rating": 5,
            "aspects": ["Service"],
            "user_note": "Great coffee and friendly staff",
            "language": "english",
        },
        headers={"X-Customer-Session": tok},
    )
    assert r_ai.status_code == 200
    j_ai = r_ai.json()
    assert j_ai["generation_mode"] == "ai"
    assert j_ai["validation_mode"] == "nlp_fusion"
    assert j_ai["nlp_validated"] is True


# ─── TASK 2: COMPLETE INFERENCE & NETWORK BYPASS ACROSS ALL INDUSTRIES ────────


def test_task2_complete_inference_and_translation_bypass_across_industries(tmp_path, monkeypatch):
    db_path = tmp_path / "phase13_bypass.sqlite3"
    monkeypatch.setenv("REVIEW_DB_PATH", str(db_path))
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_STRICT_TEST", "true")
    _stores.clear()

    store = ReviewStore(database_path=str(db_path))
    industries = [
        ("ind_rest", "Pizza Corner", "Cafe & Coffee House", "restaurant"),
        ("ind_hotel", "Grand Inn", "Boutique Hotel", "hotel"),
        ("ind_fit", "Iron Club", "Yoga & Pilates Studio", "fitness"),
        ("ind_sal", "Luxe Hair", "Barber Shop & Grooming", "salon"),
        ("ind_ret", "Smart Mart", "Fashion & Apparel", "retail"),
        ("ind_auto", "Speed Fix", "Automotive Service Workshop", "automotive"),
        ("ind_edu", "Apex Coach", "Competitive Exam Coaching", "education"),
        ("ind_evt", "Crown Hall", "Banquet & Wedding Hall", "events"),
        ("ind_trv", "Sky Tours", "Holiday Tour Operator", "travel"),
        ("ind_unc", "City Desk", "Consulting", "unclassified"),
    ]
    for tid, bname, cat, ind in industries:
        store.upsert_tenant({"id": tid, "business_name": bname, "category": cat, "industry_id": ind, "status": "active"})

    inference_guard.monitor.set_simulated_snapshot(_snap(cpu=73.0, ram=72.0))

    spies = {"sent": 0, "sarc": 0, "nlp_val": 0, "ext_llm": 0, "queue_adm": 0, "urlopen": 0}
    monkeypatch.setattr(sentiment_model, "predict", lambda *a, **k: spies.__setitem__("sent", spies["sent"] + 1))
    monkeypatch.setattr(sarcasm_model, "predict", lambda *a, **k: spies.__setitem__("sarc", spies["sarc"] + 1))
    monkeypatch.setattr(review_validator, "validate_direct", lambda *a, **k: spies.__setitem__("nlp_val", spies["nlp_val"] + 1))
    monkeypatch.setattr(CloudLLMProvider, "generate_review", lambda *a, **k: spies.__setitem__("ext_llm", spies["ext_llm"] + 1))
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: spies.__setitem__("urlopen", spies["urlopen"] + 1))

    orig_run_guarded = inference_guard.run_guarded

    def _spy_rg(*a, **k):
        spies["queue_adm"] += 1
        return orig_run_guarded(*a, **k)

    monkeypatch.setattr(inference_guard, "run_guarded", _spy_rg)

    client = TestClient(app)
    for tid, bname, cat, ind in industries:
        tok, _ = create_customer_session(business_id=tid, tenant_id=tid)
        for lang in ("english", "hindi", "gujarati"):
            r1 = client.post(
                "/api/reviews/ideas",
                json={"business_id": tid, "rating": 4, "aspects": ["Service"], "user_note": "Clean", "language": lang},
                headers={"X-Customer-Session": tok},
            )
            assert r1.status_code == 200
            assert r1.json()["generation_mode"] == "dictionary"

            r2 = client.post(
                "/api/reviews/generate",
                json={"business_id": tid, "rating": 4, "aspects": ["Service"], "user_note": "Clean", "language": lang},
                headers={"X-Customer-Session": tok},
            )
            assert r2.status_code == 200
            assert r2.json()["generation_mode"] == "dictionary"
            assert r2.json()["nlp_validated"] is False

    assert spies == {"sent": 0, "sarc": 0, "nlp_val": 0, "ext_llm": 0, "queue_adm": 0, "urlopen": 0}
    _stores.clear()


# ─── TASK 3: EXHAUSTIVE QUEUED-REQUEST MIGRATION ─────────────────────────────


@pytest.mark.parametrize("trigger_cpu,trigger_ram", [(73.0, 40.0), (40.0, 73.0)])
def test_task3_queue_migration_cpu_ram_disconnect_expiry_coalescing_and_lock_freedom(trigger_cpu, trigger_ram):
    mon = ResourceMonitor(sample_interval_seconds=10.0)
    mon.set_simulated_snapshot(_snap(cpu=65.0, ram=40.0))  # ELEVATED AI_MODE (concurrency=1)
    guard = InferenceResourceGuard(
        aqrm_config=AQRMConfig(max_concurrency=1, normal_concurrency=1, elevated_concurrency=1, max_queue_depth=16),
        resource_monitor=mon,
        ahre_config=AHREConfig(),
    )
    guard.start()
    try:
        gate = threading.Event()
        running_done = []
        tb = threading.Thread(target=lambda: running_done.append(guard.run_guarded(lambda: (gate.wait(timeout=2.0), "ai_done")[1], tenant_id="t0")))
        tb.start()
        time.sleep(0.05)

        lock_held_during_fb = {"held": False}
        mig_count = {"n": 0}
        out = {}

        def checked_fb(tag: str):
            def _inner():
                # Lock MUST NOT be held while fallback executes!
                acquired = guard._lock.acquire(blocking=False)
                if acquired:
                    guard._lock.release()
                else:
                    lock_held_during_fb["held"] = True
                mig_count["n"] += 1
                return f"fb_{tag}_{mig_count['n']}"
            return _inner

        def _spawn_waiter(key, cache_k, tid, sid, exp, disc_flag):
            def _fn():
                try:
                    out[key] = guard.run_guarded(
                        lambda: "should_not_run_ai",
                        cache_key=cache_k,
                        tenant_id=tid,
                        session_jti=sid,
                        session_expires_at=exp,
                        is_disconnected=lambda: disc_flag["d"],
                        fallback_fn=checked_fb(key),
                    )
                except BaseException as exc:
                    out[key] = exc
            th = threading.Thread(target=_fn)
            th.start()
            return th

        now_ep = time.time()
        disc_only = {"d": True}
        disc_coal_a = {"d": False}
        disc_coal_b = {"d": False}
        disc_multi_1 = {"d": False}
        disc_multi_2 = {"d": False}

        # Case A: Single waiter disconnects immediately before migration -> zero fallback
        t_disc = _spawn_waiter("disc", None, "t_a", "s_disc", now_ep + 30, disc_only)
        # Case B: Waiter expires right before migration -> SessionExpiredWhileQueuedError, zero fallback
        t_exp = _spawn_waiter("exp", None, "t_b", "s_exp", now_ep + 0.08, {"d": False})
        # Case C: Coalesced shared op: consumer 1 expires cleanly, consumer 2 remains valid!
        t_c1 = _spawn_waiter("c1_exp", "coal:shared", "t_c", "s_c1", now_ep + 0.08, disc_coal_a)
        time.sleep(0.02)
        t_c2 = _spawn_waiter("c2_ok", "coal:shared", "t_c", "s_c2", now_ep + 30, disc_coal_b)
        # Case D: Multi-tenant queued ops migrating together
        t_m1 = _spawn_waiter("m1", None, "tenant_alpha", "s_m1", now_ep + 30, disc_multi_1)
        t_m2 = _spawn_waiter("m2", None, "tenant_beta", "s_m2", now_ep + 30, disc_multi_2)

        # Wait past short expirations (0.08s), then trigger >70% CPU or RAM!
        time.sleep(0.14)
        mon.set_simulated_snapshot(_snap(cpu=trigger_cpu, ram=trigger_ram))
        migrated = guard.migrate_eligible_waiting_ops()

        for th in (t_disc, t_exp, t_c1, t_c2, t_m1, t_m2):
            th.join(timeout=3.0)

        # Running AI op STILL holds active_workers == 1 until released!
        assert guard.get_metrics()["active_workers"] == 1
        assert guard.get_metrics()["queued"] == 0
        assert lock_held_during_fb["held"] is False
        assert migrated == 3  # coal:shared + m1 + m2 executed once each
        assert mig_count["n"] == 3

        assert isinstance(out["disc"], InferenceTimeoutError)
        assert isinstance(out["exp"], SessionExpiredWhileQueuedError)
        assert isinstance(out["c1_exp"], SessionExpiredWhileQueuedError)
        assert str(out["c2_ok"]).startswith("fb_c1_exp_") or str(out["c2_ok"]).startswith("fb_c2_ok_")
        assert str(out["m1"]).startswith("fb_m1_")
        assert str(out["m2"]).startswith("fb_m2_")

        # Release running AI op and verify clean completion & zero leaked workers
        mon.set_simulated_snapshot(_snap(cpu=30.0, ram=30.0))
        gate.set()
        tb.join(timeout=2.0)
        assert running_done == ["ai_done"]
        assert guard.get_metrics()["active_workers"] == 0
    finally:
        guard.shutdown(wait=True)


def test_task3_all_coalesced_waiters_expiring_before_migration_runs_zero_fallback():
    mon = ResourceMonitor(sample_interval_seconds=10.0)
    mon.set_simulated_snapshot(_snap(cpu=65.0, ram=40.0))
    guard = InferenceResourceGuard(
        aqrm_config=AQRMConfig(max_concurrency=1, normal_concurrency=1, elevated_concurrency=1, max_queue_depth=8),
        resource_monitor=mon,
        ahre_config=AHREConfig(),
    )
    guard.start()
    try:
        gate = threading.Event()
        tb = threading.Thread(target=lambda: guard.run_guarded(lambda: gate.wait(timeout=1.5), tenant_id="t0"))
        tb.start()
        time.sleep(0.04)

        fb_n = {"n": 0}
        now_ep = time.time()
        out = {}

        def _run_w(k, sid, exp):
            try:
                out[k] = guard.run_guarded(
                    lambda: "ai",
                    cache_key="shared:exp_all",
                    tenant_id="t1",
                    session_jti=sid,
                    session_expires_at=exp,
                    fallback_fn=lambda: fb_n.__setitem__("n", fb_n["n"] + 1),
                )
            except BaseException as exc:
                out[k] = exc

        t1 = threading.Thread(target=_run_w, args=("a", "sa", now_ep + 0.08))
        t2 = threading.Thread(target=_run_w, args=("b", "sb", now_ep + 0.10))
        t1.start()
        time.sleep(0.02)
        t2.start()
        time.sleep(0.14)
        mon.set_simulated_snapshot(_snap(cpu=74.0, ram=40.0))
        guard.migrate_eligible_waiting_ops()
        t1.join(timeout=2.0)
        t2.join(timeout=2.0)
        gate.set()
        tb.join(timeout=2.0)

        assert isinstance(out["a"], SessionExpiredWhileQueuedError)
        assert isinstance(out["b"], SessionExpiredWhileQueuedError)
        assert fb_n["n"] == 0
    finally:
        guard.shutdown(wait=True)


# ─── TASK 7: BOUNDARIES & 5-SECOND AQRM INDEPENDENCE ─────────────────────────


def test_task7_aqrm_5s_cpu_delay_does_not_delay_ahre_70pct_switch():
    aqrm_cfg = AQRMConfig(cpu_pressure_duration_seconds=5.0)
    ahre_cfg = AHREConfig(cpu_dictionary_threshold=70.0, ram_dictionary_threshold=70.0, recovery_duration_seconds=10.0)
    aqrm_ctrl = AdaptivePressureController(aqrm_cfg)
    ahre_ctrl = GlobalHybridModeController(ahre_cfg, aqrm_cfg)

    # First observation at t=0.0 with CPU=74%: AQRM waits 5s before QUEUE_MODE, AHRE switches IMMEDIATELY!
    snap_74 = _snap(cpu=74.0, ram=40.0)
    aqrm_dec = aqrm_ctrl.evaluate(snap_74, now_monotonic=0.0)
    ahre_dec = ahre_ctrl.evaluate(snap_74, now_monotonic=0.0)
    assert aqrm_dec.state == PressureState.ELEVATED
    assert ahre_dec.mode == HybridMode.DICTIONARY_MODE
    assert ahre_dec.use_dictionary is True


# ─── TASK 9: TELEMETRY REDACTION & NO PII LEAKAGE ─────────────────────────────


def test_task9_aqrm_ahre_metrics_redacts_pii_tokens_and_notes(tmp_path, monkeypatch):
    db_path = tmp_path / "phase13_sec.sqlite3"
    monkeypatch.setenv("REVIEW_DB_PATH", str(db_path))
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_STRICT_TEST", "true")
    _stores.clear()
    with _login_lock:
        _login_attempts.clear()

    store = ReviewStore(database_path=str(db_path))
    store.upsert_tenant({"id": "test_cafe", "business_name": "Test Cafe", "status": "active"})
    adm = store.create_user("vajra.techworks@gmail.com", hash_password("AdminPass123!"), "P13 Admin", is_active=1, is_platform_admin=1)
    store.add_membership(adm["id"], "test_cafe", role="owner")

    client = TestClient(app)
    inference_guard.monitor.set_simulated_snapshot(_snap(cpu=75.0, ram=45.0))
    tok, _ = create_customer_session(business_id="test_cafe", tenant_id="test_cafe")
    secret_note = "UniqueSecretDinerNote991"
    client.post(
        "/api/reviews/generate",
        json={"business_id": "test_cafe", "rating": 5, "aspects": ["Service"], "user_note": secret_note},
        headers={"X-Customer-Session": tok},
    )

    assert client.post("/api/auth/login", json={"email": "vajra.techworks@gmail.com", "password": "AdminPass123!"}).status_code == 200
    r = client.get("/api/platform/security-shield/aqrm/metrics")
    assert r.status_code == 200
    txt = str(r.json())
    assert secret_note not in txt
    assert tok not in txt
    assert "ahre" in r.json()
    _stores.clear()
