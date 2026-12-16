"""
AQRM Phase 11 — Final Acceptance Verification Suite (Tasks 1-8).
Deterministically verifies deadline/recovery timing compatibility, independent monitoring failures,
exact 79/80/81/90/95% admission boundaries, external LLM bounds, fairness, session-aware coalescing
isolation, disconnect watcher cleanup, and platform-admin AQRM telemetry authorization.
"""

from __future__ import annotations

import asyncio
import threading
import time

import psutil
import pytest
from fastapi.testclient import TestClient

from backend.app.api.service import review_service
from backend.app.core.auth.auth import (
    _stores,
    _login_attempts,
    _login_lock,
    hash_password,
)
from backend.app.core.auth.customer_session import create_customer_session
from backend.app.core.database.storage import ReviewStore
from backend.app.core.inference.aqrm_config import AQRMConfig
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
def _clean_phase11_state():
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


# ─── TASK 1: DEADLINE & RECOVERY COMPATIBILITY ────────────────────────────────


def test_task1_deadline_and_recovery_compatibility():
    """
    Verify queued operations with an 8s deadline recover via limited safe dispatch during
    RECOVERY (<70%) when pressure clears immediately, at 2s, or at 5s, while sustained
    overload at 8s+ cleanly triggers QUEUE_WAIT_TIMEOUT without executing expired work.
    """
    cfg = AQRMConfig(
        cpu_pressure_duration_seconds=5.0,
        recovery_duration_seconds=10.0,
        normal_concurrency=2,
        max_concurrency=4,
        elevated_concurrency=1,
        execution_timeout_seconds=8.0,
    )
    t = {"now": 0.0}
    ctrl = AdaptivePressureController(cfg, clock_fn=lambda: t["now"])

    # Sustained 84% CPU triggers QUEUE_MODE at t=5s
    ctrl.evaluate(_snap(cpu=84.0), now_monotonic=0.0)
    assert ctrl.evaluate(_snap(cpu=84.0), now_monotonic=5.0).state == PressureState.QUEUE_MODE

    # Immediately below 70% -> RECOVERY allows safe limited dispatch (concurrency=1, NOT paused=0)
    rec = ctrl.evaluate(_snap(cpu=62.0), now_monotonic=5.1)
    assert rec.state == PressureState.RECOVERY
    assert rec.effective_concurrency == 1
    assert rec.should_queue_on_arrival is False

    # End-to-end scheduler test: recover after delay < deadline vs sustained overload > deadline
    mon = ResourceMonitor(sample_interval_seconds=0.1)
    mon.set_simulated_snapshot(_snap(cpu=84.0, ram=40.0))
    guard = InferenceResourceGuard(
        aqrm_config=AQRMConfig(
            cpu_pressure_duration_seconds=0.0,
            recovery_duration_seconds=10.0,
            normal_concurrency=2,
            max_concurrency=4,
            elevated_concurrency=1,
            execution_timeout_seconds=1.2,
        ),
        resource_monitor=mon,
    )
    guard.start()
    try:
        # Case A: Queued at 84% CPU, recovers below 70% at +0.25s (<1.2s deadline) -> succeeds during RECOVERY!
        res_holder = []
        th = threading.Thread(target=lambda: res_holder.append(guard.run_guarded(lambda: "recovered_ok", tenant_id="t1")))
        th.start()
        time.sleep(0.1)
        assert guard.get_metrics()["queued"] == 1
        mon.set_simulated_snapshot(_snap(cpu=55.0, ram=40.0))
        th.join(timeout=2.0)
        assert res_holder == ["recovered_ok"]

        # Case B: Sustained 84% CPU beyond caller deadline -> clean timeout, zero execution
        mon.set_simulated_snapshot(_snap(cpu=84.0, ram=40.0))
        exec_cnt = {"n": 0}
        with pytest.raises(InferenceTimeoutError) as ei:
            guard.run_guarded(lambda: exec_cnt.__setitem__("n", exec_cnt["n"] + 1), tenant_id="t1", timeout_seconds=0.35)
        assert ei.value.error_code == "QUEUE_WAIT_TIMEOUT"
        assert exec_cnt["n"] == 0
    finally:
        guard.shutdown(wait=True)


# ─── TASK 2: RESOURCE MONITORING FAILURE BEHAVIOR ────────────────────────────


def test_task2_independent_cpu_ram_failures_invalid_cgroup_and_recovery(tmp_path, monkeypatch):
    cfg = AQRMConfig(recovery_duration_seconds=0.0)
    ctrl = AdaptivePressureController(cfg)

    # 1. Missing RAM / unknown available memory fails CLOSED (CRITICAL, 0 local inference)
    d_unknown_mem = ctrl.evaluate(
        _snap(cpu=10.0, ram=50.0, avail_mb=2048.0, cpu_ok=True, ram_ok=False, healthy=False),
        now_monotonic=1.0,
    )
    assert d_unknown_mem.state == PressureState.CRITICAL
    assert d_unknown_mem.effective_concurrency == 0
    assert d_unknown_mem.reject_critical is True

    # 2. Stale metrics also fail closed because memory safety cannot be confirmed
    d_stale = ctrl.evaluate(
        _snap(cpu=65.0, ram=95.0, avail_mb=-1.0, cpu_ok=False, ram_ok=False, healthy=False, stale=True),
        now_monotonic=2.0,
    )
    assert d_stale.state == PressureState.CRITICAL
    assert d_stale.reject_critical is True

    # 3. CPU-only missing while RAM is verified healthy -> ELEVATED (concurrency=1), not CRITICAL
    d_cpu_miss = AdaptivePressureController(cfg).evaluate(
        _snap(cpu=65.0, ram=35.0, avail_mb=2048.0, cpu_ok=False, ram_ok=True, healthy=False, stale=False),
        now_monotonic=3.0,
    )
    assert d_cpu_miss.state == PressureState.ELEVATED
    assert d_cpu_miss.effective_concurrency == 1

    # 4. Critical memory headroom (< 128 MB) despite low CPU (10%) -> CRITICAL
    d_low_mem = ctrl.evaluate(_snap(cpu=10.0, ram=50.0, avail_mb=96.0), now_monotonic=4.0)
    assert d_low_mem.state == PressureState.CRITICAL

    # 5. Recovery once monitoring becomes healthy again
    d_rec = ctrl.evaluate(_snap(cpu=25.0, ram=35.0, avail_mb=4096.0, healthy=True), now_monotonic=5.0)
    assert d_rec.state in (PressureState.RECOVERY, PressureState.NORMAL)
    assert d_rec.reject_critical is False

    # 6. Corrupt / invalid cgroup files must fail safe (ram_metrics_available=False, never crash or report 0%)
    cg_bad = tmp_path / "cg_bad"
    cg_bad.mkdir()
    (cg_bad / "memory.current").write_text("CORRUPT_NAN", encoding="utf-8")
    (cg_bad / "memory.max").write_text("-500", encoding="utf-8")
    (cg_bad / "cpu.stat").write_text("usage_usec 100\n", encoding="utf-8")
    mon_bad = ResourceMonitor(cgroup_root=cg_bad)
    s_bad = mon_bad.sample_once()
    assert s_bad.monitoring_healthy is False
    assert s_bad.ram_metrics_available is False
    assert s_bad.available_ram_mb < 0

    # 7. Partial failure in psutil.cpu_percent while virtual_memory succeeds -> isolated handling
    mon_cpu_err = ResourceMonitor()
    monkeypatch.setattr(psutil, "cpu_percent", lambda **kw: (_ for _ in ()).throw(OSError("cpu sysfs missing")))
    s_cpu_err = mon_cpu_err.sample_once()
    assert s_cpu_err.cpu_metrics_available is False
    assert s_cpu_err.ram_metrics_available is True
    assert s_cpu_err.effective_cpu_percent >= 65.0


# ─── TASK 3: EXACT 79 / 80 / 81 / 90 / 95% BOUNDARIES ─────────────────────────


@pytest.mark.parametrize("pct,expected_ram_state", [
    (79.0, PressureState.ELEVATED),
    (80.0, PressureState.QUEUE_MODE),
    (81.0, PressureState.QUEUE_MODE),
    (90.0, PressureState.HIGH_PRESSURE),
    (95.0, PressureState.CRITICAL),
])
def test_task3_exact_ram_threshold_boundaries_independent_of_cpu(pct, expected_ram_state):
    ctrl = AdaptivePressureController(AQRMConfig())
    dec = ctrl.evaluate(_snap(cpu=10.0, ram=pct, avail_mb=1024.0), now_monotonic=1.0)
    assert dec.state == expected_ram_state


def test_task3_cpu_boundaries_and_observation_period_caps_unsafe_concurrency():
    cfg = AQRMConfig(cpu_pressure_duration_seconds=5.0, elevated_concurrency=1, normal_concurrency=2)
    ctrl = AdaptivePressureController(cfg)

    # 79% CPU -> ELEVATED (max 1 concurrent)
    d79 = ctrl.evaluate(_snap(cpu=79.0, ram=20.0), now_monotonic=0.0)
    assert d79.state == PressureState.ELEVATED
    assert d79.effective_concurrency == 1

    # During 80%/81% observation period (<5s), unsafe extra admissions MUST be capped at elevated=1 (not 2 or 4!)
    d80_obs = ctrl.evaluate(_snap(cpu=80.0, ram=20.0), now_monotonic=1.0)
    assert d80_obs.state == PressureState.ELEVATED
    assert d80_obs.effective_concurrency == 1

    # At +5s sustained >=80%/81% -> QUEUE_MODE activates cleanly
    d81_q = ctrl.evaluate(_snap(cpu=81.0, ram=20.0), now_monotonic=6.0)
    assert d81_q.state == PressureState.QUEUE_MODE
    assert d81_q.should_queue_on_arrival is True
    assert d81_q.effective_concurrency == 0

    # 90% -> HIGH_PRESSURE, 95% -> CRITICAL (immediate)
    assert ctrl.evaluate(_snap(cpu=90.0, ram=20.0), now_monotonic=7.0).state == PressureState.HIGH_PRESSURE
    assert ctrl.evaluate(_snap(cpu=95.0, ram=20.0), now_monotonic=8.0).state == PressureState.CRITICAL


# ─── TASK 4: EXTERNAL LLM BOUNDED PROTECTION ──────────────────────────────────


def test_task4_external_llm_bounded_concurrency_and_pending_capacity():
    cfg = AQRMConfig(
        external_llm_max_concurrency=2,
        external_llm_max_queue_depth=2,
        execution_timeout_seconds=3.0,
    )
    guard = InferenceResourceGuard(aqrm_config=cfg)
    guard.start()
    try:
        gate = threading.Event()
        seen = {"max_ext": 0, "cur": 0}
        lk = threading.Lock()
        results = []

        def slow_ext():
            with lk:
                seen["cur"] += 1
                seen["max_ext"] = max(seen["max_ext"], seen["cur"])
            gate.wait(timeout=1.5)
            with lk:
                seen["cur"] -= 1
            return "ext_ok"

        # Capacity is 2 active + 2 queued = 4 total; 7 concurrent bursts -> 4 succeed, 3 rejected fail-fast!
        def call_ext():
            try:
                results.append(("ok", guard.run_external_llm_call(slow_ext)))
            except InferenceOverloadError as exc:
                results.append(("overload", exc.error_code))
            except Exception as exc:
                results.append(("err", type(exc).__name__))

        threads = [threading.Thread(target=call_ext) for _ in range(7)]
        for th in threads:
            th.start()
            time.sleep(0.015)

        m_mid = guard.get_metrics()
        assert m_mid["active_workers"] == 0  # External LLM NEVER consumes local CPU worker slots!
        assert m_mid["max_external_llm_concurrency"] == 2
        assert m_mid["max_external_llm_queue_depth"] == 2

        gate.set()
        for th in threads:
            th.join(timeout=4.0)

        assert seen["max_ext"] <= 2
        assert sum(1 for s, _ in results if s == "overload") == 3
        assert sum(1 for s, _ in results if s == "ok") == 4
    finally:
        guard.shutdown(wait=True)


# ─── TASK 5 & 6: SESSION COALESCING BYPASS CHECK & INDEPENDENT EXPIRY ──────────


def test_task5_6_same_session_cannot_bypass_via_coalescing_and_cross_session_expiry_isolated():
    mon = ResourceMonitor(sample_interval_seconds=10.0)
    mon.set_simulated_snapshot(_snap(cpu=84.0, ram=84.0))
    cfg = AQRMConfig(
        max_queue_depth=8,
        max_tenant_queue_depth=4,
        max_session_pending=1,
        cpu_pressure_duration_seconds=0.0,
        recovery_duration_seconds=0.0,
        execution_timeout_seconds=4.0,
    )
    guard = InferenceResourceGuard(aqrm_config=cfg, resource_monitor=mon)
    guard.start()
    try:
        calls = {"n": 0}

        def expensive():
            calls["n"] += 1
            return {"ok": True, "run": calls["n"]}

        now_ep = time.time()
        out = {}

        # Consumer 1 (sess_expiring, expires in 0.25s) enqueues dedup op
        t1 = threading.Thread(
            target=lambda: out.__setitem__(
                "c1",
                _try_run(
                    lambda: guard.run_guarded(
                        expensive,
                        cache_key="shared:k1",
                        cache_ttl_seconds=10.0,
                        tenant_id="test_cafe",
                        session_jti="sess_A",
                        session_expires_at=now_ep + 0.25,
                        timeout_seconds=3.0,
                    )
                ),
            )
        )
        t1.start()
        time.sleep(0.05)

        # Same session (sess_A) trying identical coalescing key MUST be rejected by max_session_pending=1!
        with pytest.raises(InferenceOverloadError):
            guard.run_guarded(
                expensive,
                cache_key="shared:k1",
                cache_ttl_seconds=10.0,
                tenant_id="test_cafe",
                session_jti="sess_A",
                session_expires_at=now_ep + 0.25,
                timeout_seconds=3.0,
            )

        # Consumer 2 (sess_B, valid for +20s) coalesces onto SAME queued op
        t2 = threading.Thread(
            target=lambda: out.__setitem__(
                "c2",
                _try_run(
                    lambda: guard.run_guarded(
                        expensive,
                        cache_key="shared:k1",
                        cache_ttl_seconds=10.0,
                        tenant_id="test_cafe",
                        session_jti="sess_B",
                        session_expires_at=now_ep + 20.0,
                        timeout_seconds=3.0,
                    )
                ),
            )
        )
        t2.start()
        t1.join(timeout=2.0)

        # Consumer 1 expired strictly -> rejected with SessionExpiredWhileQueuedError, NEVER saw protected result
        assert isinstance(out["c1"], SessionExpiredWhileQueuedError)
        # Pressure recovers for Consumer 2 -> op MUST still run ONCE and succeed for valid sess_B!
        mon.set_simulated_snapshot(_snap(cpu=30.0, ram=30.0, avail_mb=4096.0))
        t2.join(timeout=2.0)
        assert out["c2"] == {"ok": True, "run": 1}
        assert calls["n"] == 1
    finally:
        guard.shutdown(wait=True)


def test_task6_all_consumers_expire_executes_zero_inference():
    mon = ResourceMonitor(sample_interval_seconds=10.0)
    mon.set_simulated_snapshot(_snap(cpu=85.0, ram=85.0))
    guard = InferenceResourceGuard(
        aqrm_config=AQRMConfig(max_queue_depth=4, cpu_pressure_duration_seconds=0.0, recovery_duration_seconds=0.0),
        resource_monitor=mon,
    )
    guard.start()
    try:
        executed = {"n": 0}
        now_ep = time.time()
        errs = {}

        def _wait(tag: str, sid: str, exp: float):
            errs[tag] = _try_run(
                lambda: guard.run_guarded(
                    lambda: executed.__setitem__("n", executed["n"] + 1),
                    cache_key="shared:all_exp",
                    tenant_id="test_cafe",
                    session_jti=sid,
                    session_expires_at=exp,
                    timeout_seconds=3.0,
                )
            )

        t1 = threading.Thread(target=_wait, args=("a", "s_a", now_ep + 0.2))
        t2 = threading.Thread(target=_wait, args=("b", "s_b", now_ep + 0.3))
        t1.start()
        time.sleep(0.03)
        t2.start()
        t1.join(timeout=2.0)
        t2.join(timeout=2.0)
        mon.set_simulated_snapshot(_snap(cpu=25.0, ram=25.0, avail_mb=4096.0))
        time.sleep(0.25)

        assert isinstance(errs["a"], SessionExpiredWhileQueuedError)
        assert isinstance(errs["b"], SessionExpiredWhileQueuedError)
        assert executed["n"] == 0
    finally:
        guard.shutdown(wait=True)


def _try_run(fn):
    try:
        return fn()
    except BaseException as exc:
        return exc


# ─── TASK 7 & 8: DISCONNECT CLEANUP & ADMIN-ONLY AQRM METRICS AUTHORIZATION ───


def test_task7_disconnect_watcher_stops_cleanly_without_task_leak():
    from starlette.requests import Request
    from backend.app.api.routes import _run_inference_off_loop

    async def _run():
        before_tasks = len(asyncio.all_tasks())
        scope = {"type": "http", "method": "POST", "path": "/api/reviews/ideas", "headers": []}

        async def _recv():
            await asyncio.sleep(10)
            return {"type": "http.request", "body": b"", "more_body": False}

        req = Request(scope, _recv)
        res = await _run_inference_off_loop(req, lambda is_disc: "done")
        assert res == "done"
        await asyncio.sleep(0.02)
        after_tasks = len(asyncio.all_tasks())
        assert after_tasks <= before_tasks

    asyncio.run(_run())


def test_task8_aqrm_metrics_rejects_anon_customer_and_ordinary_owner_allows_platform_admin(tmp_path, monkeypatch):
    db_path = tmp_path / "phase11_metrics.sqlite3"
    monkeypatch.setenv("REVIEW_DB_PATH", str(db_path))
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_STRICT_TEST", "true")
    _stores.clear()
    with _login_lock:
        _login_attempts.clear()

    store = ReviewStore(database_path=str(db_path))
    store.upsert_tenant({"id": "test_cafe", "business_name": "Test Cafe", "status": "active"})
    adm = store.create_user(
        email="vajra.techworks@gmail.com",
        password_hash=hash_password("SuperAdminPass123!"),
        display_name="AQRM Admin",
        is_active=1,
        is_platform_admin=1,
    )
    own = store.create_user(
        email="owner@aqrm.test",
        password_hash=hash_password("OwnerPass123!"),
        display_name="Cafe Owner",
        is_active=1,
        is_platform_admin=0,
    )
    store.add_membership(own["id"], "test_cafe", role="owner")
    store.add_membership(adm["id"], "test_cafe", role="owner")

    client = TestClient(app)

    # 1. Anonymous rejected -> 401
    assert client.get("/api/platform/security-shield/aqrm/metrics").status_code == 401

    # 2. Customer token rejected -> 401
    cust_tok, _ = create_customer_session(business_id="test_cafe", tenant_id="test_cafe")
    assert client.get("/api/platform/security-shield/aqrm/metrics", headers={"X-Customer-Session": cust_tok}).status_code == 401

    # 3. Ordinary tenant owner (is_platform_admin=False) rejected -> 403
    r_own_login = client.post("/api/auth/login", json={"email": "owner@aqrm.test", "password": "OwnerPass123!"})
    assert r_own_login.status_code == 200
    assert client.get("/api/platform/security-shield/aqrm/metrics").status_code == 403

    # 4. Authorized Platform Admin permitted -> 200 sanitized telemetry (no raw tokens/review text)
    client.post("/api/auth/logout")
    r_adm_login = client.post("/api/auth/login", json={"email": "vajra.techworks@gmail.com", "password": "SuperAdminPass123!"})
    assert r_adm_login.status_code == 200
    r_ok = client.get("/api/platform/security-shield/aqrm/metrics")
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert "pressure_state" in body and "active_external_llm" in body and "resource" in body
    raw_s = str(body).lower()
    assert cust_tok.lower() not in raw_s
    assert "diner_note" not in raw_s
    _stores.clear()
