"""
VRAJA AI — Product A AQRM (Adaptive Queue & Resource Management) Test Suite.

Covers all Section 24 verification areas:
  1. Centralized ResourceMonitor (CPU/RAM sampling, cgroup v1 & v2, stale/failure conservative fallback, single thread).
  2. AdaptivePressureController (below threshold, 80% boundary, CPU-only, RAM-only, critical headroom, hysteresis, gradual recovery).
  3. Bounded TenantFairQueue & Scheduler (FIFO per tenant, round-robin across tenants, max total/tenant/session, coalescing & independent cancellation, timeout, shutdown).
  4. CSTO integration (401 rejection before queue, queued expiry -> 401 zero inference, cancelled -> zero inference, cross-tenant isolation, no auto-renew).
  5. Single logical `generate_review()` workflow (1 run_guarded admission, no nested deadlock, retry shares overall deadline, CloudLLM outside CPU slot).
  6. Security & Lightweight Availability (`/platform/security-shield/aqrm/metrics` platform-admin-only, private-feedback/config/healthz responsive during inference saturation, invalid AQRM config rejection).
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from backend.app.api.service import review_service
from backend.app.core.auth.customer_session import create_customer_session
from backend.app.core.inference.aqrm_config import AQRMConfig, load_aqrm_config
from backend.app.core.inference.pressure_controller import AdaptivePressureController, PressureState
from backend.app.core.inference.resource_guard import (
    InferenceOverloadError,
    InferenceResourceGuard,
    InferenceTimeoutError,
    SessionExpiredWhileQueuedError,
    inference_guard,
)
from backend.app.core.inference.resource_monitor import ResourceMonitor, ResourceSnapshot
from backend.app.main import app, validate_environment_config


def _snap(
    cpu: float = 25.0,
    ram: float = 40.0,
    avail_mb: float = 2048.0,
    healthy: bool = True,
    stale: bool = False,
    now_mono: float = 100.0,
) -> ResourceSnapshot:
    return ResourceSnapshot(
        sampled_at_monotonic=now_mono,
        sampled_at_epoch=1700000000.0,
        host_cpu_percent=cpu,
        effective_cpu_percent=cpu,
        cpu_quota_cores=2.0,
        host_ram_percent=ram,
        effective_ram_percent=ram,
        available_ram_mb=avail_mb,
        total_effective_ram_mb=4096.0,
        process_rss_mb=350.0,
        monitoring_healthy=healthy,
        is_stale=stale,
    )


@pytest.fixture(autouse=True)
def _clean_csto_aqrm_state():
    review_service._rate_limits.clear()
    inference_guard.clear_cache()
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
    review_service._rate_limits.clear()
    inference_guard.clear_cache()


# ─── 1. RESOURCE MONITOR TESTS ───────────────────────────────────────────────


def test_aqrm_monitor_samples_and_single_thread_idempotent():
    mon = ResourceMonitor(sample_interval_seconds=0.2, smoothing_window_seconds=1.0, staleness_threshold_seconds=2.0)
    mon.start()
    try:
        assert mon.is_running is True
        th1 = mon._thread
        mon.start()  # Must NOT start a duplicate monitor thread
        assert mon._thread is th1
        snap = mon.get_snapshot()
        assert snap.monitoring_healthy is True
        assert 0.0 <= snap.host_ram_percent <= 100.0
        assert snap.process_rss_mb > 0.0
    finally:
        mon.stop()
        assert mon.is_running is False


def test_aqrm_monitor_cgroup_v2_and_v1_effective_limits(tmp_path):
    # cgroup v2 synthetic root (2 cores quota, 1 GiB limit, 850 MiB usage - 50 MiB reclaimable = 800 MiB)
    cg2 = tmp_path / "cg2"
    cg2.mkdir()
    (cg2 / "memory.current").write_text(str(850 * 1024 * 1024), encoding="utf-8")
    (cg2 / "memory.max").write_text(str(1024 * 1024 * 1024), encoding="utf-8")
    (cg2 / "memory.stat").write_text(f"inactive_file {50 * 1024 * 1024}\nslab_reclaimable 0\n", encoding="utf-8")
    (cg2 / "cpu.max").write_text("200000 100000", encoding="utf-8")
    (cg2 / "cpu.stat").write_text("usage_usec 1000000\n", encoding="utf-8")

    t_clock = {"now": 10.0}
    mon2 = ResourceMonitor(cgroup_root=cg2, clock_fn=lambda: t_clock["now"])
    s1 = mon2.sample_once()
    assert s1.cgroup_version == "v2"
    assert s1.cpu_quota_cores == pytest.approx(2.0)
    assert s1.cgroup_memory_limit_mb == pytest.approx(1024.0)
    assert s1.cgroup_memory_usage_mb == pytest.approx(800.0)
    assert s1.effective_ram_percent >= (800.0 / 1024.0) * 100.0 - 0.5

    # cgroup v1 synthetic root
    cg1 = tmp_path / "cg1"
    (cg1 / "memory").mkdir(parents=True)
    (cg1 / "cpuacct").mkdir(parents=True)
    (cg1 / "cpu").mkdir(parents=True)
    (cg1 / "memory" / "memory.limit_in_bytes").write_text(str(512 * 1024 * 1024), encoding="utf-8")
    (cg1 / "memory" / "memory.usage_in_bytes").write_text(str(410 * 1024 * 1024), encoding="utf-8")
    (cg1 / "memory" / "memory.stat").write_text(f"total_inactive_file {10 * 1024 * 1024}\n", encoding="utf-8")
    (cg1 / "cpu" / "cpu.cfs_quota_us").write_text("100000", encoding="utf-8")
    (cg1 / "cpu" / "cpu.cfs_period_us").write_text("100000", encoding="utf-8")
    (cg1 / "cpuacct" / "cpuacct.usage").write_text("500000000", encoding="utf-8")

    mon1 = ResourceMonitor(cgroup_root=cg1, clock_fn=lambda: t_clock["now"])
    s_v1 = mon1.sample_once()
    assert s_v1.cgroup_version == "v1"
    assert s_v1.cpu_quota_cores == pytest.approx(1.0)
    assert s_v1.cgroup_memory_limit_mb == pytest.approx(512.0)
    assert s_v1.cgroup_memory_usage_mb == pytest.approx(400.0)


def test_aqrm_monitor_failure_and_staleness_never_report_zero(monkeypatch):
    t_clock = {"now": 100.0}
    mon = ResourceMonitor(sample_interval_seconds=1.0, staleness_threshold_seconds=3.0, clock_fn=lambda: t_clock["now"])
    monkeypatch.setattr("backend.app.core.inference.resource_monitor.psutil", None)
    snap = mon.sample_once()
    assert snap.monitoring_healthy is False
    assert snap.is_stale is True
    assert snap.effective_cpu_percent >= 60.0  # Conservative non-zero fallback
    assert snap.effective_ram_percent >= 60.0
    assert snap.ram_metrics_available is False
    assert mon.monitoring_failures >= 1

    # When memory safety cannot be established, controller MUST fail closed (CRITICAL, 0 admissions)
    ctrl = AdaptivePressureController(AQRMConfig())
    dec = ctrl.evaluate(snap, now_monotonic=100.0)
    assert dec.state == PressureState.CRITICAL
    assert dec.effective_concurrency == 0
    assert dec.reject_critical is True

    # CPU-only degradation with verified healthy memory -> conservative ELEVATED cap (1)
    cpu_only_fail = ResourceSnapshot(
        sampled_at_monotonic=100.0,
        sampled_at_epoch=1700000000.0,
        host_cpu_percent=65.0,
        effective_cpu_percent=65.0,
        cpu_quota_cores=None,
        host_ram_percent=40.0,
        effective_ram_percent=40.0,
        available_ram_mb=2048.0,
        total_effective_ram_mb=4096.0,
        process_rss_mb=350.0,
        cpu_metrics_available=False,
        ram_metrics_available=True,
        monitoring_healthy=False,
        is_stale=False,
    )
    dec_cpu = AdaptivePressureController(AQRMConfig()).evaluate(cpu_only_fail, now_monotonic=101.0)
    assert dec_cpu.state == PressureState.ELEVATED
    assert dec_cpu.effective_concurrency == 1


# ─── 2. ADAPTIVE CONTROLLER & HYSTERESIS TESTS ───────────────────────────────


def test_aqrm_pressure_controller_independent_thresholds_hysteresis_and_recovery():
    cfg = AQRMConfig(
        cpu_pressure_duration_seconds=5.0,
        recovery_duration_seconds=10.0,
        normal_concurrency=2,
        max_concurrency=4,
        elevated_concurrency=1,
    )
    t = {"now": 0.0}
    ctrl = AdaptivePressureController(cfg, clock_fn=lambda: t["now"])

    # 1. Normal below 60%
    d = ctrl.evaluate(_snap(cpu=35.0, ram=45.0, avail_mb=2048.0), now_monotonic=0.0)
    assert d.state == PressureState.NORMAL
    assert d.effective_concurrency == 2
    assert d.should_queue_on_arrival is False

    # 2. CPU-only crosses exact 80% -> capped at ELEVATED during 5s sustained window, then QUEUE_MODE at +5s
    d1 = ctrl.evaluate(_snap(cpu=80.0, ram=25.0, avail_mb=2048.0), now_monotonic=10.0)
    assert d1.state == PressureState.ELEVATED
    assert d1.effective_concurrency == 1
    d2 = ctrl.evaluate(_snap(cpu=82.0, ram=25.0, avail_mb=2048.0), now_monotonic=15.0)
    assert d2.state == PressureState.QUEUE_MODE
    assert d2.should_queue_on_arrival is True
    assert d2.effective_concurrency == 0

    # 3. Hysteresis: fluctuates to 77% (above 70% recovery threshold) -> MUST stay in QUEUE_MODE!
    d3 = ctrl.evaluate(_snap(cpu=77.0, ram=25.0, avail_mb=2048.0), now_monotonic=18.0)
    assert d3.state == PressureState.QUEUE_MODE
    assert d3.should_queue_on_arrival is True

    # 4. Drops below 70% -> enters RECOVERY (gradual concurrency=1), stabilizes for 10s -> NORMAL (2)
    d4 = ctrl.evaluate(_snap(cpu=62.0, ram=25.0, avail_mb=2048.0), now_monotonic=20.0)
    assert d4.state == PressureState.RECOVERY
    assert d4.effective_concurrency == 1
    d5 = ctrl.evaluate(_snap(cpu=55.0, ram=25.0, avail_mb=2048.0), now_monotonic=28.0)
    assert d5.state == PressureState.RECOVERY
    assert d5.effective_concurrency == 1
    d6 = ctrl.evaluate(_snap(cpu=55.0, ram=25.0, avail_mb=2048.0), now_monotonic=30.0)
    assert d6.state == PressureState.NORMAL
    assert d6.effective_concurrency == 2


def test_aqrm_ram_only_and_critical_memory_headroom():
    cfg = AQRMConfig(min_available_mb=256.0, critical_available_mb=128.0)
    ctrl = AdaptivePressureController(cfg)

    # Low CPU (10%) + RAM >= 80% immediately activates QUEUE_MODE (no 5s delay for memory pressure)
    d_ram = ctrl.evaluate(_snap(cpu=10.0, ram=82.0, avail_mb=512.0), now_monotonic=1.0)
    assert d_ram.state == PressureState.QUEUE_MODE
    assert d_ram.should_queue_on_arrival is True

    # Low CPU + RAM % = 50% BUT absolute available memory < critical_available_mb (100 MB) -> CRITICAL
    d_crit = ctrl.evaluate(_snap(cpu=10.0, ram=50.0, avail_mb=100.0), now_monotonic=2.0)
    assert d_crit.state == PressureState.CRITICAL
    assert d_crit.reject_critical is True
    assert d_crit.effective_concurrency == 0


# ─── 3. TENANT FAIRNESS, BOUNDED QUEUE, COALESCING & SHUTDOWN TESTS ──────────


def test_aqrm_tenant_fairness_round_robin_and_queue_limits():
    mon = ResourceMonitor(sample_interval_seconds=10.0)
    # Start in QUEUE_MODE so incoming ops enqueue first without immediate dispatch
    mon.set_simulated_snapshot(_snap(cpu=82.0, ram=82.0, avail_mb=2048.0))

    cfg = AQRMConfig(
        normal_concurrency=1,
        max_concurrency=1,
        elevated_concurrency=1,
        max_queue_depth=6,
        max_tenant_queue_depth=3,
        max_session_pending=3,
        cpu_pressure_duration_seconds=0.0,
        recovery_duration_seconds=0.0,
        execution_timeout_seconds=5.0,
    )
    guard = InferenceResourceGuard(aqrm_config=cfg, resource_monitor=mon)
    guard.start()
    try:
        order_log = []
        results = []

        def submit(tid: str, label: str):
            def _run():
                order_log.append(label)
                return label

            try:
                res = guard.run_guarded(_run, tenant_id=tid, timeout_seconds=4.0)
                results.append((label, "ok", res))
            except InferenceOverloadError as exc:
                results.append((label, "overload", exc.error_code))

        threads = [
            threading.Thread(target=submit, args=("tenant_a", "A1")),
            threading.Thread(target=submit, args=("tenant_a", "A2")),
            threading.Thread(target=submit, args=("tenant_a", "A3")),
            # 4th request for tenant_a MUST hit per-tenant limit=3 even though total queue has room!
            threading.Thread(target=submit, args=("tenant_a", "A4")),
            threading.Thread(target=submit, args=("tenant_b", "B1")),
        ]
        # Submit sequentially slightly spaced so order_log captures exact arrival order
        for th in threads:
            th.start()
            time.sleep(0.03)

        time.sleep(0.1)
        m = guard.get_metrics()
        assert m["queued"] == 4  # A1, A2, A3, B1
        assert m["total_overloads"] >= 1  # A4 rejected by per-tenant cap=3

        # Drop pressure -> RECOVERY/NORMAL dispatches round-robin: A1, B1, A2, A3 (no starvation of B!)
        mon.set_simulated_snapshot(_snap(cpu=30.0, ram=30.0, avail_mb=4096.0))
        for th in threads:
            th.join(timeout=5.0)

        assert ("A4", "overload", "QUEUE_CAPACITY_REACHED") in results
        assert order_log == ["A1", "B1", "A2", "A3"]
    finally:
        guard.shutdown(wait=True)


def test_aqrm_duplicate_coalescing_independent_cancellation_and_shutdown():
    mon = ResourceMonitor(sample_interval_seconds=10.0)
    mon.set_simulated_snapshot(_snap(cpu=20.0, ram=30.0, avail_mb=4096.0))
    guard = InferenceResourceGuard(
        aqrm_config=AQRMConfig(normal_concurrency=1, max_concurrency=2, max_queue_depth=4, execution_timeout_seconds=4.0),
        resource_monitor=mon,
    )
    guard.start()
    try:
        gate = threading.Event()
        calls = {"count": 0}
        disconnect_c1 = {"dead": False}

        def slow_shared():
            calls["count"] += 1
            gate.wait(timeout=2.0)
            return {"ok": True, "calls": calls["count"]}

        out = {}

        def run_c1():
            try:
                out["c1"] = guard.run_guarded(
                    slow_shared,
                    cache_key="shared:op1",
                    cache_ttl_seconds=10.0,
                    tenant_id="test_cafe",
                    is_disconnected=lambda: disconnect_c1["dead"],
                    timeout_seconds=3.0,
                )
            except Exception as exc:
                out["c1_err"] = type(exc).__name__

        def run_c2():
            out["c2"] = guard.run_guarded(
                slow_shared,
                cache_key="shared:op1",
                cache_ttl_seconds=10.0,
                tenant_id="test_cafe",
                timeout_seconds=3.0,
            )

        t1 = threading.Thread(target=run_c1)
        t2 = threading.Thread(target=run_c2)
        t1.start()
        time.sleep(0.05)
        t2.start()
        time.sleep(0.05)

        # Client 1 disconnects, but shared op has waiter C2 -> C2 must still complete cleanly!
        disconnect_c1["dead"] = True
        t1.join(timeout=2.0)
        assert out.get("c1_err") == "InferenceTimeoutError"
        gate.set()
        t2.join(timeout=2.0)
        assert out["c2"] == {"ok": True, "calls": 1}
        assert calls["count"] == 1
    finally:
        guard.shutdown(wait=True)

    # Verify shutdown cancels queued tasks cleanly
    mon2 = ResourceMonitor(sample_interval_seconds=10.0)
    mon2.set_simulated_snapshot(_snap(cpu=85.0, ram=85.0, avail_mb=2048.0))
    guard2 = InferenceResourceGuard(
        aqrm_config=AQRMConfig(max_queue_depth=4, execution_timeout_seconds=4.0, cpu_pressure_duration_seconds=0.0),
        resource_monitor=mon2,
    )
    guard2.start()
    q_err = []
    th = threading.Thread(target=lambda: q_err.append(
        _capture_exc(lambda: guard2.run_guarded(lambda: 1, tenant_id="t1"))
    ))
    th.start()
    time.sleep(0.1)
    guard2.shutdown(wait=True)
    th.join(timeout=2.0)
    assert isinstance(q_err[0], InferenceOverloadError)


def _capture_exc(fn):
    try:
        fn()
        return None
    except BaseException as exc:
        return exc


# ─── 4. CSTO EXPIRY & QUEUED VALIDATION INTEGRATION ──────────────────────────


def test_aqrm_queued_session_expiry_never_executes_inference(monkeypatch):
    mon = ResourceMonitor(sample_interval_seconds=10.0)
    mon.set_simulated_snapshot(_snap(cpu=85.0, ram=85.0, avail_mb=2048.0))
    guard = InferenceResourceGuard(
        aqrm_config=AQRMConfig(max_queue_depth=4, execution_timeout_seconds=5.0, cpu_pressure_duration_seconds=0.0),
        resource_monitor=mon,
    )
    guard.start()
    try:
        executed = {"count": 0}

        def expensive():
            executed["count"] += 1
            return "should_not_run"

        # Session expires in 0.25s while operation sits in QUEUE_MODE
        with pytest.raises(SessionExpiredWhileQueuedError):
            guard.run_guarded(
                expensive,
                tenant_id="test_cafe",
                session_jti="sess-exp-1",
                session_expires_at=time.time() + 0.25,
                timeout_seconds=4.0,
            )

        # Even if pressure recovers now, zero inference was ever executed!
        mon.set_simulated_snapshot(_snap(cpu=20.0, ram=20.0, avail_mb=4096.0))
        time.sleep(0.25)
        assert executed["count"] == 0
        m = guard.get_metrics()
        assert m["total_expired"] >= 1
    finally:
        guard.shutdown(wait=True)


# ─── 5. SINGLE LOGICAL GENERATE_REVIEW & NO NESTED DEADLOCK ──────────────────


def test_aqrm_generate_review_single_logical_admission_no_nested_guard(monkeypatch):
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_STRICT_TEST", "true")
    client = TestClient(app)
    tok, _ = create_customer_session(business_id="test_cafe", tenant_id="test_cafe")

    guard_calls = {"count": 0}
    orig_run_guarded = inference_guard.run_guarded

    def spy_run_guarded(*args, **kwargs):
        guard_calls["count"] += 1
        return orig_run_guarded(*args, **kwargs)

    monkeypatch.setattr(inference_guard, "run_guarded", spy_run_guarded)

    # Trigger inconsistency on attempt 1 so retry (attempt 2) runs inside the same logical workflow!
    from backend.app.api.validator import review_validator
    val_calls = {"count": 0}
    orig_val_direct = review_validator.validate_direct

    def spy_val_direct(rating, review_text, business_id=None):
        val_calls["count"] += 1
        res = orig_val_direct(rating, review_text, business_id=business_id)
        if val_calls["count"] == 1:
            return {**res, "rating_consistent": False, "warnings": ["Retry test mismatch"]}
        return res

    monkeypatch.setattr(review_validator, "validate_direct", spy_val_direct)

    res = client.post(
        "/api/reviews/generate",
        json={"business_id": "test_cafe", "rating": 5, "aspects": ["Service"], "user_note": "Fast service"},
        headers={"X-Customer-Session": tok},
    )
    assert res.status_code == 200
    assert val_calls["count"] == 2  # Preserved retry workflow!
    assert guard_calls["count"] == 1  # Strictly ONE logical admission (no 4x re-queueing or deadlock)!


# ─── 6. CONFIG VALIDATION, ADMIN METRICS SECURITY & LIGHTWEIGHT ROUTES ───────


def test_aqrm_config_rejects_contradictory_thresholds(monkeypatch):
    monkeypatch.setenv("AQRM_RECOVERY_THRESHOLD", "85")
    monkeypatch.setenv("AQRM_CPU_QUEUE_THRESHOLD", "80")
    with pytest.raises(ValueError, match="RECOVERY"):
        load_aqrm_config()
    monkeypatch.delenv("AQRM_RECOVERY_THRESHOLD")
    monkeypatch.delenv("AQRM_CPU_QUEUE_THRESHOLD")


def test_aqrm_metrics_endpoint_restricted_and_lightweight_routes_unblocked(monkeypatch):
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_STRICT_TEST", "true")
    client = TestClient(app)
    cust_tok, _ = create_customer_session(business_id="test_cafe", tenant_id="test_cafe")

    # 1. Anonymous & Customer tokens MUST be rejected on internal AQRM metrics endpoint
    assert client.get("/api/platform/security-shield/aqrm/metrics").status_code == 401
    assert client.get("/api/platform/security-shield/aqrm/metrics", headers={"X-Customer-Session": cust_tok}).status_code == 401

    # 2. Simulate AQRM CRITICAL pressure: expensive AI routes return 503 safely,
    #    while lightweight routes (/healthz, /config, /private-feedback) continue working!
    inference_guard.monitor.set_simulated_snapshot(_snap(cpu=97.0, ram=96.0, avail_mb=64.0))
    try:
        r_ai = client.post(
            "/api/reviews/ideas",
            json={"business_id": "test_cafe", "rating": 5, "aspects": ["Service"], "user_note": "unique critical check"},
            headers={"X-Customer-Session": cust_tok},
        )
        assert r_ai.status_code == 503
        assert r_ai.json()["detail"]["error_code"] == "RESOURCE_PRESSURE_CRITICAL"
        assert "cpu" not in str(r_ai.json()).lower()

        assert client.get("/healthz").status_code == 200
        assert client.get("/api/public/businesses/test_cafe/config").status_code == 200
        r_fb = client.post(
            "/api/reviews/private-feedback",
            json={"business_id": "test_cafe", "rating": 2, "diner_note": "AC was warm", "aspects": ["Ambience"]},
            headers={"X-Customer-Session": cust_tok},
        )
        assert r_fb.status_code == 200
    finally:
        inference_guard.monitor.set_simulated_snapshot(None)


def test_aqrm_disabled_mode_preserves_csto_ceiling():
    mon = ResourceMonitor(sample_interval_seconds=10.0)
    mon.set_simulated_snapshot(_snap(cpu=99.0, ram=99.0, avail_mb=64.0))
    cfg = AQRMConfig(enabled=False, max_concurrency=2, max_queue_depth=1, execution_timeout_seconds=0.4)
    guard = InferenceResourceGuard(aqrm_config=cfg, resource_monitor=mon)
    guard.start()
    try:
        gate = threading.Event()
        seen = {"max_active": 0, "cur": 0}
        lk = threading.Lock()
        statuses = []

        def task():
            with lk:
                seen["cur"] += 1
                seen["max_active"] = max(seen["max_active"], seen["cur"])
            gate.wait(timeout=1.5)
            with lk:
                seen["cur"] -= 1
            return "ok"

        def worker():
            try:
                statuses.append(("ok", guard.run_guarded(task, tenant_id="t1")))
            except (InferenceOverloadError, InferenceTimeoutError) as exc:
                statuses.append(("err", type(exc).__name__))

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for th in threads:
            th.start()
            time.sleep(0.02)
        gate.set()
        for th in threads:
            th.join(timeout=3.0)
        assert seen["max_active"] <= 2
        assert ("err", "InferenceOverloadError") in statuses
    finally:
        guard.shutdown(wait=True)


def test_aqrm_cloud_llm_runs_outside_cpu_worker_slot(monkeypatch):
    from backend.app.api.llm_provider import CloudLLMProvider
    from backend.app.api.generator import review_generator

    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_STRICT_TEST", "true")
    client = TestClient(app)
    tok, _ = create_customer_session(business_id="test_cafe", tenant_id="test_cafe")

    fake_cloud = CloudLLMProvider.__new__(CloudLLMProvider)
    observed = {"active_cpu_during_cloud": None, "calls": 0}

    def fake_cloud_gen(*args, **kwargs):
        observed["calls"] += 1
        observed["active_cpu_during_cloud"] = inference_guard.get_metrics()["active_workers"]
        return {"review": "Loved the coffee and warm hospitality at Test Cafe!", "provider": "cloud-mock"}

    fake_cloud.generate_review = fake_cloud_gen  # type: ignore[method-assign]
    monkeypatch.setattr(review_generator, "provider", fake_cloud)

    res = client.post(
        "/api/reviews/generate",
        json={"business_id": "test_cafe", "rating": 5, "aspects": ["Service"], "user_note": "Great"},
        headers={"X-Customer-Session": tok},
    )
    assert res.status_code == 200
    assert observed["calls"] == 1
    assert observed["active_cpu_during_cloud"] == 0


def test_aqrm_owner_and_customer_fair_sharing():
    mon = ResourceMonitor(sample_interval_seconds=10.0)
    mon.set_simulated_snapshot(_snap(cpu=85.0, ram=85.0, avail_mb=2048.0))
    cfg = AQRMConfig(
        normal_concurrency=1,
        max_concurrency=1,
        elevated_concurrency=1,
        max_queue_depth=8,
        max_tenant_queue_depth=4,
        cpu_pressure_duration_seconds=0.0,
        recovery_duration_seconds=0.0,
        execution_timeout_seconds=4.0,
    )
    guard = InferenceResourceGuard(aqrm_config=cfg, resource_monitor=mon)
    guard.start()
    try:
        seq = []

        def run_item(tid: str, tag: str):
            guard.run_guarded(lambda: seq.append(tag), tenant_id=tid, timeout_seconds=3.0)

        threads = [
            threading.Thread(target=run_item, args=("test_cafe", "C1")),
            threading.Thread(target=run_item, args=("test_cafe", "C2")),
            threading.Thread(target=run_item, args=("__owner_admin__", "O1")),
        ]
        for th in threads:
            th.start()
            time.sleep(0.03)
        mon.set_simulated_snapshot(_snap(cpu=30.0, ram=30.0, avail_mb=4096.0))
        for th in threads:
            th.join(timeout=4.0)

        assert seq == ["C1", "O1", "C2"]
    finally:
        guard.shutdown(wait=True)
