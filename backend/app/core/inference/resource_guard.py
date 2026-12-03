"""
Product A — CSTO + AQRM Authoritative Inference Resource Guard & Adaptive Scheduler.

Integrates:
  1. Centralized ResourceMonitor (CPU/RAM/RSS/cgroup)
  2. AdaptivePressureController (6 states + hysteresis + headroom)
  3. TenantFairQueue (FIFO per tenant, round-robin across tenants, per-session limit)
  4. Direct worker-slot execution (ThreadPoolExecutor only receives immediately dispatched work)
  5. Strict CSTO session-expiry checks before admission, during wait, and before execution
  6. Cooperative cancellation on disconnect, timeout, overload, or shutdown
  7. Context-scoped short-TTL dedup cache & safe pending-operation coalescing
  8. Separate bounded external LLM concurrency semaphore (never occupies CPU inference slots)
"""

from __future__ import annotations

import hashlib
import os
import threading
import time
import uuid
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, Optional, Tuple, TypeVar

from backend.app.core.inference.ahre_config import AHREConfig, load_ahre_config
from backend.app.core.inference.aqrm_config import AQRMConfig, load_aqrm_config
from backend.app.core.inference.hybrid_controller import (
    GlobalHybridModeController,
    HybridDecision,
    HybridMode,
)
from backend.app.core.inference.pressure_controller import AdaptivePressureController, AdmissionDecision, PressureState
from backend.app.core.inference.resource_monitor import ResourceMonitor, ResourceSnapshot
from backend.app.core.inference.scheduler import (
    InferenceOperationRecord,
    InferenceOverloadError,
    InferenceTimeoutError,
    OperationState,
    SessionExpiredWhileQueuedError,
    TenantFairQueue,
    create_operation_record,
)

T = TypeVar("T")


class InferenceResourceGuard:
    """
    Single authoritative admission controller and bounded inference scheduler for Product A
    (preserving owner/admin `/api/predict` and `/api/debug` compatibility).
    """

    def __init__(
        self,
        max_concurrency: Optional[int] = None,
        max_queue_depth: Optional[int] = None,
        execution_timeout_seconds: Optional[float] = None,
        max_cache_entries: int = 512,
        aqrm_config: Optional[AQRMConfig] = None,
        resource_monitor: Optional[ResourceMonitor] = None,
        ahre_config: Optional[AHREConfig] = None,
    ):
        base_cfg = aqrm_config or load_aqrm_config()
        self.ahre_config = ahre_config or load_ahre_config()

        # Respect explicit constructor overrides cleanly (e.g. saturation tests)
        resolved_max = max_concurrency if max_concurrency is not None else base_cfg.max_concurrency
        resolved_normal = min(resolved_max, resolved_max if max_concurrency is not None else base_cfg.normal_concurrency)
        resolved_elevated = min(resolved_normal, base_cfg.elevated_concurrency)
        resolved_queue = max_queue_depth if max_queue_depth is not None else base_cfg.max_queue_depth
        resolved_tenant_queue = min(resolved_queue, base_cfg.max_tenant_queue_depth) if max_queue_depth is None else resolved_queue
        resolved_timeout = execution_timeout_seconds if execution_timeout_seconds is not None else base_cfg.execution_timeout_seconds

        self.config = AQRMConfig(
            enabled=base_cfg.enabled,
            cpu_queue_threshold=base_cfg.cpu_queue_threshold,
            ram_queue_threshold=base_cfg.ram_queue_threshold,
            recovery_threshold=base_cfg.recovery_threshold,
            elevated_threshold=base_cfg.elevated_threshold,
            high_pressure_threshold=base_cfg.high_pressure_threshold,
            critical_threshold=base_cfg.critical_threshold,
            resource_sample_interval_seconds=base_cfg.resource_sample_interval_seconds,
            cpu_smoothing_window_seconds=base_cfg.cpu_smoothing_window_seconds,
            cpu_pressure_duration_seconds=base_cfg.cpu_pressure_duration_seconds,
            recovery_duration_seconds=base_cfg.recovery_duration_seconds,
            metric_staleness_seconds=base_cfg.metric_staleness_seconds,
            normal_concurrency=resolved_normal,
            max_concurrency=resolved_max,
            elevated_concurrency=resolved_elevated,
            max_queue_depth=resolved_queue,
            max_tenant_queue_depth=resolved_tenant_queue,
            max_session_pending=base_cfg.max_session_pending,
            external_llm_max_concurrency=base_cfg.external_llm_max_concurrency,
            external_llm_max_queue_depth=base_cfg.external_llm_max_queue_depth,
            execution_timeout_seconds=resolved_timeout,
            queue_wait_timeout_seconds=min(base_cfg.queue_wait_timeout_seconds, resolved_timeout),
            min_available_mb=base_cfg.min_available_mb,
            critical_available_mb=base_cfg.critical_available_mb,
        )

        self.max_concurrency = self.config.max_concurrency
        self.max_queue_depth = self.config.max_queue_depth
        self.execution_timeout = self.config.execution_timeout_seconds
        self.max_in_flight = self.max_concurrency + self.max_queue_depth
        self._max_cache_entries = max(32, max_cache_entries)

        self.monitor = resource_monitor or ResourceMonitor(
            sample_interval_seconds=self.config.resource_sample_interval_seconds,
            smoothing_window_seconds=self.config.cpu_smoothing_window_seconds,
            staleness_threshold_seconds=self.config.metric_staleness_seconds,
        )
        self.pressure_controller = AdaptivePressureController(self.config)
        self.hybrid_controller = GlobalHybridModeController(self.ahre_config, self.config)
        self._queue = TenantFairQueue(
            max_total_depth=self.config.max_queue_depth,
            max_tenant_depth=self.config.max_tenant_queue_depth,
            max_session_pending=self.config.max_session_pending,
        )

        self._executor: Optional[ThreadPoolExecutor] = ThreadPoolExecutor(
            max_workers=self.max_concurrency,
            thread_name_prefix="aqrm-inference",
        )
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._ext_cond = threading.Condition(threading.Lock())
        self._dict_lock = threading.Lock()
        self._active_workers = 0
        self._active_dictionary = 0
        self._active_external_llm = 0
        self._queued_external_llm = 0
        self._external_llm_overloads = 0
        self._external_llm_timeouts = 0
        self._inflight_by_dedup: Dict[str, InferenceOperationRecord] = {}
        self._cache: "OrderedDict[str, Tuple[float, Any]]" = OrderedDict()

        # Telemetry aggregates
        self._total_admitted = 0
        self._total_queued = 0
        self._total_executed = 0
        self._total_overloads = 0
        self._total_timeouts = 0
        self._total_skipped_stale = 0
        self._total_expired = 0
        self._total_cancelled = 0
        self._total_cache_hits = 0
        self._wait_ms_sum = 0.0
        self._wait_samples = 0
        self._exec_ms_sum = 0.0
        self._exec_samples = 0

        # AHRE telemetry aggregates
        self._ai_mode_requests = 0
        self._dictionary_mode_requests = 0
        self._resource_triggered_fallbacks = 0
        self._queue_saturation_fallbacks = 0
        self._external_llm_fallbacks = 0
        self._migrated_waiting_ops = 0
        self._avoided_expensive_inferences = 0
        self._failed_fallbacks = 0
        self._expired_before_fallback = 0
        self._dict_ms_sum = 0.0
        self._dict_samples = 0

        self._shutting_down = False
        self._pump_thread: Optional[threading.Thread] = None

    def start(self) -> None:
        self._shutting_down = False
        self.monitor.start()
        self._ensure_pump_started()

    def _ensure_pump_started(self) -> None:
        with self._lock:
            if self._shutting_down:
                return
            if self._executor is None or getattr(self._executor, "_shutdown", False):
                self._executor = ThreadPoolExecutor(
                    max_workers=self.max_concurrency,
                    thread_name_prefix="aqrm-inference",
                )
            if self._pump_thread is None or not self._pump_thread.is_alive():
                self._pump_thread = threading.Thread(
                    target=self._scheduler_loop,
                    name="aqrm-scheduler-pump",
                    daemon=True,
                )
                self._pump_thread.start()

    def _get_executor_locked(self) -> ThreadPoolExecutor:
        if self._executor is None or getattr(self._executor, "_shutdown", False):
            self._executor = ThreadPoolExecutor(
                max_workers=self.max_concurrency,
                thread_name_prefix="aqrm-inference",
            )
        return self._executor

    def _evaluate_pressure(self) -> Tuple[ResourceSnapshot, AdmissionDecision]:
        snap = self.monitor.get_snapshot()
        decision = self.pressure_controller.evaluate(snap)
        return snap, decision

    def evaluate_hybrid_mode(self) -> Tuple[ResourceSnapshot, HybridDecision]:
        snap = self.monitor.get_snapshot()
        h_dec = self.hybrid_controller.evaluate(snap)
        return snap, h_dec

    def migrate_eligible_waiting_ops(self) -> int:
        """
        Atomically migrates queued operations with `fallback_fn` out of the expensive AI waiting
        queue into immediate lightweight dictionary execution, leaving running AI ops untouched
        and strictly enforcing CSTO expiration before delivering any result.
        """
        if not (self.ahre_config.enabled and self.ahre_config.fallback_for_eligible_waiting_requests):
            return 0

        with self._lock:
            now_mono = time.monotonic()
            now_epoch = time.time()
            swept = self._queue.sweep_stale(now_mono, now_epoch)
            for op, st, err in swept:
                self._finalize_swept_op_locked(op, st, err)

            eligible = self._queue.pop_eligible_fallback_ops()
            for op in eligible:
                op.migrated_to_fallback = True
                op.state = OperationState.RUNNING

        if not eligible:
            return 0

        migrated_count = 0
        for op in eligible:
            now_ep = time.time()
            now_mo = time.monotonic()
            if op.cancelled_event.is_set() or op.active_waiters <= 0 or op.are_all_waiters_disconnected():
                with self._lock:
                    self._finalize_swept_op_locked(
                        op,
                        OperationState.CANCELLED,
                        InferenceTimeoutError("Request cancelled prior to fallback migration.", error_code="CANCELLED"),
                    )
                continue
            if op.is_session_expired(now_ep):
                with self._lock:
                    self._expired_before_fallback += 1
                    self._finalize_swept_op_locked(op, OperationState.EXPIRED, SessionExpiredWhileQueuedError())
                continue
            if op.is_timed_out(now_mo):
                with self._lock:
                    self._finalize_swept_op_locked(
                        op,
                        OperationState.TIMED_OUT,
                        InferenceTimeoutError("Request timed out before fallback migration.", error_code="QUEUE_WAIT_TIMEOUT"),
                    )
                continue

            t0 = time.monotonic()
            try:
                res = op.fallback_fn() if op.fallback_fn is not None else None
                dt_ms = max(0.0, (time.monotonic() - t0) * 1000.0)
                with self._lock:
                    if op.cancelled_event.is_set() or op.active_waiters <= 0 or op.are_all_waiters_disconnected():
                        self._finalize_swept_op_locked(
                            op,
                            OperationState.CANCELLED,
                            InferenceTimeoutError("Request cancelled during fallback migration.", error_code="CANCELLED"),
                        )
                        continue
                    if op.is_session_expired(time.time()):
                        self._expired_before_fallback += 1
                        self._finalize_swept_op_locked(op, OperationState.EXPIRED, SessionExpiredWhileQueuedError())
                        continue
                    op.result = res
                    op.state = OperationState.COMPLETED
                    op.completed_at_monotonic = time.monotonic()
                    self._queue.decrement_session_pending(op.session_jti)
                    if op.dedup_key and self._inflight_by_dedup.get(op.dedup_key) is op:
                        self._inflight_by_dedup.pop(op.dedup_key, None)
                    self._migrated_waiting_ops += 1
                    self._dictionary_mode_requests += 1
                    self._resource_triggered_fallbacks += 1
                    self._avoided_expensive_inferences += 1
                    self._dict_ms_sum += dt_ms
                    self._dict_samples += 1
                    if op.queued_at_monotonic is not None:
                        self._wait_ms_sum += max(0.0, (op.completed_at_monotonic - op.queued_at_monotonic) * 1000.0)
                        self._wait_samples += 1
                    op.done_event.set()
                    self._cond.notify_all()
                migrated_count += 1
            except BaseException as exc:
                with self._lock:
                    self._failed_fallbacks += 1
                    op.error = exc
                    op.state = OperationState.FAILED
                    op.completed_at_monotonic = time.monotonic()
                    self._queue.decrement_session_pending(op.session_jti)
                    if op.dedup_key and self._inflight_by_dedup.get(op.dedup_key) is op:
                        self._inflight_by_dedup.pop(op.dedup_key, None)
                    op.done_event.set()
                    self._cond.notify_all()
        return migrated_count

    def run_dictionary_guarded(
        self,
        fn: Callable[..., T],
        *args: Any,
        cache_key: Optional[str] = None,
        cache_ttl_seconds: float = 0.0,
        session_expires_at: Optional[float] = None,
        is_disconnected: Optional[Callable[[], bool]] = None,
        trigger_reason: str = "resource",
        critical_pressure: bool = False,
        **kwargs: Any,
    ) -> T:
        """
        Bounded lightweight execution path for AHRE dictionary operations.
        Never submits to the local AI ThreadPoolExecutor or AQRM waiting queue,
        while enforcing CSTO expiration, disconnect checks, and critical concurrency bounds.
        """
        if session_expires_at is not None and time.time() >= session_expires_at:
            with self._lock:
                self._expired_before_fallback += 1
                self._total_expired += 1
            raise SessionExpiredWhileQueuedError()

        if is_disconnected is not None:
            try:
                if is_disconnected():
                    raise InferenceTimeoutError("Client disconnected.", error_code="CANCELLED")
            except InferenceTimeoutError:
                raise
            except Exception:
                pass

        if cache_key and cache_ttl_seconds > 0:
            hit, cached_val = self._cache_get(cache_key)
            if hit:
                with self._lock:
                    self._dictionary_mode_requests += 1
                    self._avoided_expensive_inferences += 1
                    if trigger_reason == "resource":
                        self._resource_triggered_fallbacks += 1
                    elif trigger_reason == "queue_saturation":
                        self._queue_saturation_fallbacks += 1
                    elif trigger_reason == "external_llm":
                        self._external_llm_fallbacks += 1
                return cached_val

        cap = (
            self.ahre_config.critical_dictionary_max_concurrency
            if critical_pressure
            else self.ahre_config.dictionary_max_concurrency
        )
        with self._dict_lock:
            if self._active_dictionary >= cap:
                with self._lock:
                    self._total_overloads += 1
                raise InferenceOverloadError(
                    "Service is busy. Please try again shortly.",
                    error_code="RESOURCE_PRESSURE_CRITICAL" if critical_pressure else "INFERENCE_OVERLOADED",
                )
            self._active_dictionary += 1

        t0 = time.monotonic()
        try:
            if session_expires_at is not None and time.time() >= session_expires_at:
                with self._lock:
                    self._expired_before_fallback += 1
                    self._total_expired += 1
                raise SessionExpiredWhileQueuedError()

            res = fn(*args, **kwargs)
            dt_ms = max(0.0, (time.monotonic() - t0) * 1000.0)
            if cache_key and cache_ttl_seconds > 0:
                self._cache_set(cache_key, res, cache_ttl_seconds)

            with self._lock:
                self._dictionary_mode_requests += 1
                self._avoided_expensive_inferences += 1
                self._dict_ms_sum += dt_ms
                self._dict_samples += 1
                if trigger_reason == "resource":
                    self._resource_triggered_fallbacks += 1
                elif trigger_reason == "queue_saturation":
                    self._queue_saturation_fallbacks += 1
                elif trigger_reason == "external_llm":
                    self._external_llm_fallbacks += 1
            return res
        except SessionExpiredWhileQueuedError:
            raise
        except InferenceTimeoutError:
            raise
        except Exception:
            with self._lock:
                self._failed_fallbacks += 1
            raise
        finally:
            with self._dict_lock:
                self._active_dictionary = max(0, self._active_dictionary - 1)

    def clear_cache(self) -> None:
        with self._lock:
            self._cache.clear()

    def _cache_get(self, cache_key: str) -> Tuple[bool, Any]:
        now = time.time()
        with self._lock:
            item = self._cache.get(cache_key)
            if not item:
                return False, None
            expires_at, val = item
            if now >= expires_at:
                self._cache.pop(cache_key, None)
                return False, None
            self._cache.move_to_end(cache_key)
            self._total_cache_hits += 1
            return True, val

    def _cache_set(self, cache_key: str, value: Any, ttl_seconds: float) -> None:
        if ttl_seconds <= 0:
            return
        now = time.time()
        with self._lock:
            self._cache[cache_key] = (now + ttl_seconds, value)
            self._cache.move_to_end(cache_key)
            while len(self._cache) > self._max_cache_entries:
                self._cache.popitem(last=False)

    @staticmethod
    def make_cache_key(prefix: str, *parts: Any) -> str:
        raw = "|".join(str(p) for p in parts)
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]
        return f"{prefix}:{digest}"

    def _finalize_swept_op_locked(
        self,
        op: InferenceOperationRecord,
        terminal_state: OperationState,
        err: BaseException,
    ) -> None:
        op.state = terminal_state
        op.error = err
        op.completed_at_monotonic = time.monotonic()
        self._queue.decrement_session_pending(op.session_jti)
        if op.dedup_key and self._inflight_by_dedup.get(op.dedup_key) is op:
            self._inflight_by_dedup.pop(op.dedup_key, None)
        if terminal_state == OperationState.EXPIRED:
            self._total_expired += 1
            self._total_skipped_stale += 1
        elif terminal_state == OperationState.CANCELLED:
            self._total_cancelled += 1
            self._total_skipped_stale += 1
        elif terminal_state == OperationState.TIMED_OUT:
            self._total_timeouts += 1
            self._total_skipped_stale += 1
        elif terminal_state == OperationState.REJECTED:
            self._total_overloads += 1
        op.done_event.set()

    def _dispatch_ready_work(self) -> None:
        """Evaluates pressure outside the scheduler lock, migrates eligible AHRE ops when >70%, sweeps stale ops, and dispatches up to allowance."""
        while True:
            snap, decision = self._evaluate_pressure()
            h_dec = self.hybrid_controller.evaluate(snap)
            if (
                not self._shutting_down
                and self.ahre_config.enabled
                and self.ahre_config.fallback_for_eligible_waiting_requests
                and h_dec.use_dictionary
            ):
                self.migrate_eligible_waiting_ops()

            dispatched_one = False
            with self._lock:
                now_mono = time.monotonic()
                now_epoch = time.time()

                cancel_reason = None
                if self._shutting_down:
                    cancel_reason = (
                        OperationState.CANCELLED,
                        InferenceOverloadError("Service is shutting down.", error_code="INFERENCE_OVERLOADED"),
                    )
                elif decision.reject_critical:
                    cancel_reason = (
                        OperationState.REJECTED,
                        InferenceOverloadError(
                            "AI service is under critical resource load. Please try again shortly.",
                            error_code="RESOURCE_PRESSURE_CRITICAL",
                        ),
                    )

                swept = self._queue.sweep_stale(now_mono, now_epoch, cancel_all_reason=cancel_reason)
                for op, st, err in swept:
                    self._finalize_swept_op_locked(op, st, err)

                effective_cap = min(self.max_concurrency, max(0, decision.effective_concurrency))
                if self._shutting_down or effective_cap <= 0 or self._queue.total_queued <= 0:
                    self._cond.notify_all()
                    break

                if self._active_workers >= effective_cap:
                    break

                op = self._queue.pop_next_round_robin()
                if op is None:
                    break

                # Final pre-execution check on popped op
                if op.cancelled_event.is_set() or op.active_waiters <= 0:
                    self._finalize_swept_op_locked(
                        op,
                        OperationState.CANCELLED,
                        InferenceTimeoutError("Request cancelled prior to execution.", error_code="CANCELLED"),
                    )
                    continue
                if op.is_session_expired(now_epoch):
                    self._finalize_swept_op_locked(op, OperationState.EXPIRED, SessionExpiredWhileQueuedError())
                    continue
                if op.is_timed_out(now_mono):
                    self._finalize_swept_op_locked(
                        op,
                        OperationState.TIMED_OUT,
                        InferenceTimeoutError("Inference request timed out waiting in queue.", error_code="QUEUE_WAIT_TIMEOUT"),
                    )
                    continue

                if op.queued_at_monotonic is not None:
                    wait_ms = max(0.0, (now_mono - op.queued_at_monotonic) * 1000.0)
                    self._wait_ms_sum += wait_ms
                    self._wait_samples += 1

                self._submit_to_executor_locked(op, now_mono)
                dispatched_one = True
                # Gradual resumption: during RECOVERY dispatch 1 op per pump iteration rather than slamming all waiting items
                if decision.state == PressureState.RECOVERY:
                    break

            if not dispatched_one:
                break

    def _scheduler_loop(self) -> None:
        while True:
            with self._lock:
                if self._shutting_down and self._queue.total_queued == 0:
                    return
                wait_s = 0.15 if self._queue.total_queued > 0 else 0.5
                self._cond.wait(timeout=wait_s)
            try:
                self._dispatch_ready_work()
            except Exception:
                # Never let transient monitor errors kill the scheduler pump
                pass

    def _submit_to_executor_locked(self, op: InferenceOperationRecord, now_mono: float) -> None:
        op.state = OperationState.RUNNING
        op.started_at_monotonic = now_mono
        self._active_workers += 1
        ex = self._get_executor_locked()

        def _worker() -> None:
            start_run = time.monotonic()
            now_ep = time.time()
            try:
                if op.cancelled_event.is_set() or op.active_waiters <= 0:
                    raise InferenceTimeoutError("Request cancelled before inference execution.", error_code="CANCELLED")
                if op.is_session_expired(now_ep):
                    raise SessionExpiredWhileQueuedError()
                if op.is_timed_out(start_run):
                    raise InferenceTimeoutError("Queued inference request expired before execution started.", error_code="QUEUE_WAIT_TIMEOUT")

                res = op.fn(*op.args, **op.kwargs)
                op.result = res
                op.state = OperationState.COMPLETED
                if op.dedup_key and op.cache_ttl_seconds > 0:
                    expires_at = time.time() + op.cache_ttl_seconds
                    with self._lock:
                        self._cache[op.dedup_key] = (expires_at, res)
                        self._cache.move_to_end(op.dedup_key)
                        while len(self._cache) > self._max_cache_entries:
                            self._cache.popitem(last=False)
                with self._lock:
                    self._total_executed += 1
                    self._ai_mode_requests += 1
                    self._exec_ms_sum += max(0.0, (time.monotonic() - start_run) * 1000.0)
                    self._exec_samples += 1
            except SessionExpiredWhileQueuedError as exc:
                op.error = exc
                op.state = OperationState.EXPIRED
                with self._lock:
                    self._total_expired += 1
                    self._total_skipped_stale += 1
            except InferenceTimeoutError as exc:
                op.error = exc
                if op.state != OperationState.TIMED_OUT:
                    op.state = OperationState.TIMED_OUT if exc.error_code != "CANCELLED" else OperationState.CANCELLED
                    with self._lock:
                        if op.state == OperationState.CANCELLED:
                            self._total_cancelled += 1
                        else:
                            self._total_timeouts += 1
                        self._total_skipped_stale += 1
            except BaseException as exc:
                op.error = exc
                op.state = OperationState.FAILED
            finally:
                with self._lock:
                    op.completed_at_monotonic = time.monotonic()
                    self._active_workers = max(0, self._active_workers - 1)
                    self._queue.decrement_session_pending(op.session_jti)
                    if op.dedup_key and self._inflight_by_dedup.get(op.dedup_key) is op:
                        self._inflight_by_dedup.pop(op.dedup_key, None)
                    op.done_event.set()
                    self._cond.notify_all()

        try:
            ex.submit(_worker)
        except Exception as exc:
            self._active_workers = max(0, self._active_workers - 1)
            self._queue.decrement_session_pending(op.session_jti)
            if op.dedup_key and self._inflight_by_dedup.get(op.dedup_key) is op:
                self._inflight_by_dedup.pop(op.dedup_key, None)
            op.state = OperationState.FAILED
            op.error = exc
            op.done_event.set()
            self._cond.notify_all()

    def run_external_llm_call(
        self,
        fn: Callable[..., T],
        *args: Any,
        overall_deadline_monotonic: Optional[float] = None,
        session_jti: Optional[str] = None,
        session_expires_at: Optional[float] = None,
        is_disconnected: Optional[Callable[[], bool]] = None,
        **kwargs: Any,
    ) -> T:
        """
        Executes a bounded external LLM HTTPS call without holding a local CPU PyTorch inference slot.
        Enforces bounded active concurrency + bounded pending queue depth, per-session limit,
        cooperative disconnect/expiry checks, and the overall request deadline.
        """
        if session_expires_at is not None and time.time() >= session_expires_at:
            raise SessionExpiredWhileQueuedError()

        max_active = self.config.external_llm_max_concurrency
        max_pending = self.config.external_llm_max_queue_depth
        deadline = (
            overall_deadline_monotonic
            if overall_deadline_monotonic is not None
            else (time.monotonic() + self.execution_timeout)
        )
        if session_expires_at is not None:
            deadline = min(deadline, time.monotonic() + max(0.01, session_expires_at - time.time()))

        session_reserved = False
        if session_jti:
            with self._lock:
                if not self._queue.can_admit_session(session_jti):
                    self._total_overloads += 1
                    raise InferenceOverloadError(
                        "Your previous request is still finishing. Please wait a moment.",
                        error_code="INFERENCE_OVERLOADED",
                        retry_after=2,
                    )
                self._queue.increment_session_pending(session_jti)
                session_reserved = True

        acquired_slot = False
        queued = False
        try:
            with self._ext_cond:
                if self._active_external_llm + self._queued_external_llm >= max_active + max_pending:
                    self._external_llm_overloads += 1
                    with self._lock:
                        self._total_overloads += 1
                    raise InferenceOverloadError(
                        "External AI generation queue is full. Please try again shortly.",
                        error_code="QUEUE_CAPACITY_REACHED",
                    )
                if self._active_external_llm < max_active and self._queued_external_llm == 0:
                    self._active_external_llm += 1
                    acquired_slot = True
                else:
                    self._queued_external_llm += 1
                    queued = True
                    while self._active_external_llm >= max_active:
                        rem = deadline - time.monotonic()
                        if rem <= 0:
                            break
                        self._ext_cond.wait(timeout=min(0.1, rem))
                        if session_expires_at is not None and time.time() >= session_expires_at:
                            raise SessionExpiredWhileQueuedError()
                        if is_disconnected is not None:
                            try:
                                if is_disconnected():
                                    raise InferenceTimeoutError("Client disconnected.", error_code="CANCELLED")
                            except InferenceTimeoutError:
                                raise
                            except Exception:
                                pass
                        if self._shutting_down:
                            raise InferenceOverloadError("Service shutting down.", error_code="INFERENCE_OVERLOADED")
                    if self._active_external_llm < max_active:
                        self._queued_external_llm = max(0, self._queued_external_llm - 1)
                        queued = False
                        self._active_external_llm += 1
                        acquired_slot = True
                    else:
                        self._queued_external_llm = max(0, self._queued_external_llm - 1)
                        queued = False
                        self._external_llm_timeouts += 1
                        if session_expires_at is not None and time.time() >= session_expires_at:
                            raise SessionExpiredWhileQueuedError()
                        raise InferenceTimeoutError(
                            "External AI generation timed out waiting for network capacity.",
                            error_code="QUEUE_WAIT_TIMEOUT",
                        )

            if session_expires_at is not None and time.time() >= session_expires_at:
                raise SessionExpiredWhileQueuedError()
            if time.monotonic() >= deadline:
                with self._ext_cond:
                    self._external_llm_timeouts += 1
                raise InferenceTimeoutError("Inference request deadline exceeded before LLM call.", error_code="QUEUE_WAIT_TIMEOUT")
            return fn(*args, **kwargs)
        finally:
            if queued or acquired_slot:
                with self._ext_cond:
                    if queued:
                        self._queued_external_llm = max(0, self._queued_external_llm - 1)
                    if acquired_slot:
                        self._active_external_llm = max(0, self._active_external_llm - 1)
                    self._ext_cond.notify_all()
            if session_reserved and session_jti:
                with self._lock:
                    self._queue.decrement_session_pending(session_jti)

    def run_guarded(
        self,
        fn: Callable[..., T],
        *args: Any,
        cache_key: Optional[str] = None,
        cache_ttl_seconds: float = 0.0,
        timeout_seconds: Optional[float] = None,
        tenant_id: str = "__default__",
        business_id: Optional[str] = None,
        session_jti: Optional[str] = None,
        session_expires_at: Optional[float] = None,
        operation_type: str = "inference",
        is_disconnected: Optional[Callable[[], bool]] = None,
        fallback_fn: Optional[Callable[[], Any]] = None,
        **kwargs: Any,
    ) -> T:
        """
        Authoritative synchronous admission -> queue -> fair dispatch -> bounded execution.
        Called directly by services or via `await run_guarded_async(...)` from FastAPI routes.
        """
        self._ensure_pump_started()

        if session_expires_at is not None and time.time() >= session_expires_at:
            raise SessionExpiredWhileQueuedError()

        if cache_key and cache_ttl_seconds > 0:
            hit, cached_val = self._cache_get(cache_key)
            if hit:
                return cached_val

        timeout = float(timeout_seconds if timeout_seconds is not None else self.execution_timeout)
        now_mono = time.monotonic()
        deadline = now_mono + timeout
        capped_by_session = False
        if session_expires_at is not None:
            session_rem = max(0.01, session_expires_at - time.time())
            if session_rem <= timeout:
                deadline = now_mono + session_rem
                capped_by_session = True

        snap, decision = self._evaluate_pressure()
        h_dec = self.hybrid_controller.evaluate(snap)
        if self.ahre_config.enabled and h_dec.critical_pressure and not h_dec.use_dictionary:
            with self._lock:
                self._total_overloads += 1
            raise InferenceOverloadError(
                "Service is temporarily under critical load. Please try again shortly.",
                error_code="RESOURCE_PRESSURE_CRITICAL",
            )
        if (
            self.ahre_config.enabled
            and h_dec.use_dictionary
            and fallback_fn is not None
        ):
            if self.ahre_config.fallback_for_eligible_waiting_requests:
                self.migrate_eligible_waiting_ops()
            return self.run_dictionary_guarded(
                fallback_fn,
                session_expires_at=session_expires_at,
                is_disconnected=is_disconnected,
                trigger_reason="resource",
                critical_pressure=h_dec.critical_pressure,
            )

        joined_existing = False
        waiter_id = uuid.uuid4().hex[:12]
        waiter_session_reserved = False
        op: Optional[InferenceOperationRecord] = None
        saturation_fallback = False

        with self._lock:
            if self._shutting_down:
                self._total_overloads += 1
                raise InferenceOverloadError("Service is restarting. Please retry shortly.", error_code="INFERENCE_OVERLOADED")

            # Enforce per-session pending ceiling BEFORE coalescing so sessions cannot bypass max_session_pending=1
            if not self._queue.can_admit_session(session_jti):
                self._total_overloads += 1
                raise InferenceOverloadError(
                    "Your previous request is still finishing. Please wait a moment.",
                    error_code="INFERENCE_OVERLOADED",
                    retry_after=2,
                )

            # Coalesce identical active/queued requests from another valid consumer if cache_key matches
            if cache_key and cache_key in self._inflight_by_dedup:
                existing = self._inflight_by_dedup[cache_key]
                if not existing.done_event.is_set() and not existing.cancelled_event.is_set():
                    existing.register_waiter(waiter_id, session_expires_at, is_disconnected=is_disconnected)
                    existing.deadline_monotonic = max(existing.deadline_monotonic, now_mono + timeout)
                    self._queue.increment_session_pending(session_jti)
                    waiter_session_reserved = bool(session_jti)
                    op = existing
                    joined_existing = True

            if op is None:
                if decision.reject_critical:
                    if (
                        self.ahre_config.enabled
                        and self.ahre_config.fallback_on_queue_saturation
                        and fallback_fn is not None
                    ):
                        saturation_fallback = True
                    else:
                        self._total_overloads += 1
                        raise InferenceOverloadError(
                            "AI service is temporarily under critical load. Please try again shortly.",
                            error_code="RESOURCE_PRESSURE_CRITICAL",
                        )

                if not saturation_fallback:
                    op = create_operation_record(
                        fn=fn,
                        args=args,
                        kwargs=kwargs,
                        tenant_id=tenant_id or "__default__",
                        business_id=business_id or tenant_id or "__default__",
                        session_jti=session_jti,
                        operation_type=operation_type,
                        deadline_monotonic=now_mono + timeout,
                        session_expires_at=session_expires_at,
                        dedup_key=cache_key,
                        cache_ttl_seconds=cache_ttl_seconds,
                        fallback_fn=fallback_fn,
                    )
                    op.register_waiter(waiter_id, session_expires_at, is_disconnected=is_disconnected)

                    effective_cap = min(self.max_concurrency, max(0, decision.effective_concurrency))
                    can_run_immediately = (
                        not decision.should_queue_on_arrival
                        and effective_cap > 0
                        and self._active_workers < effective_cap
                        and self._queue.total_queued == 0
                    )

                    if can_run_immediately:
                        self._total_admitted += 1
                        self._queue.increment_session_pending(session_jti)
                        if cache_key:
                            self._inflight_by_dedup[cache_key] = op
                        self._submit_to_executor_locked(op, now_mono)
                    else:
                        try:
                            self._queue.enqueue(op, now_mono)
                        except InferenceOverloadError:
                            if (
                                self.ahre_config.enabled
                                and self.ahre_config.fallback_on_queue_saturation
                                and fallback_fn is not None
                            ):
                                saturation_fallback = True
                            else:
                                self._total_overloads += 1
                                raise
                        if not saturation_fallback:
                            self._total_admitted += 1
                            self._total_queued += 1
                            self._queue.increment_session_pending(session_jti)
                            if cache_key:
                                self._inflight_by_dedup[cache_key] = op
                            self._cond.notify_all()

        if saturation_fallback:
            assert fallback_fn is not None
            return self.run_dictionary_guarded(
                fallback_fn,
                session_expires_at=session_expires_at,
                is_disconnected=is_disconnected,
                trigger_reason="queue_saturation",
                critical_pressure=decision.reject_critical,
            )

        assert op is not None
        # Wait for operation completion while respecting caller deadline, session expiry, and client disconnect
        try:
            while True:
                rem = deadline - time.monotonic()
                if rem <= 0 or op.done_event.wait(timeout=min(0.15, rem)):
                    break

                now_ep = time.time()
                if session_expires_at is not None and now_ep >= session_expires_at:
                    self._caller_abort_waiter(op, is_expiry=True, waiter_id=waiter_id)
                    raise SessionExpiredWhileQueuedError()

                if is_disconnected is not None:
                    try:
                        if is_disconnected():
                            self._caller_abort_waiter(op, is_expiry=False, waiter_id=waiter_id)
                            raise InferenceTimeoutError("Client disconnected.", error_code="CANCELLED")
                    except InferenceTimeoutError:
                        raise
                    except Exception:
                        pass

                if time.monotonic() >= deadline:
                    break

            if not op.done_event.is_set():
                is_exp = capped_by_session or (session_expires_at is not None and time.time() >= session_expires_at)
                self._caller_abort_waiter(op, is_expiry=is_exp, waiter_id=waiter_id)
                if is_exp:
                    raise SessionExpiredWhileQueuedError()
                raise InferenceTimeoutError(
                    f"Inference exceeded execution deadline of {timeout:.1f}s.",
                    error_code="QUEUE_WAIT_TIMEOUT",
                )

            if session_expires_at is not None and time.time() >= session_expires_at:
                self._caller_abort_waiter(op, is_expiry=True, waiter_id=waiter_id)
                raise SessionExpiredWhileQueuedError()

            if op.error is not None:
                if isinstance(op.error, SessionExpiredWhileQueuedError) and session_jti != op.session_jti:
                    return self.run_guarded(
                        fn,
                        *args,
                        cache_key=cache_key,
                        cache_ttl_seconds=cache_ttl_seconds,
                        timeout_seconds=max(0.2, deadline - time.monotonic()),
                        tenant_id=tenant_id,
                        business_id=business_id,
                        session_jti=session_jti,
                        session_expires_at=session_expires_at,
                        operation_type=operation_type,
                        is_disconnected=is_disconnected,
                        **kwargs,
                    )
                raise op.error

            if joined_existing:
                with self._lock:
                    self._total_cache_hits += 1
            return op.result
        finally:
            if waiter_session_reserved and session_jti:
                with self._lock:
                    self._queue.decrement_session_pending(session_jti)

    def _caller_abort_waiter(
        self,
        op: InferenceOperationRecord,
        is_expiry: bool,
        waiter_id: Optional[str] = None,
    ) -> None:
        with self._lock:
            if waiter_id is not None:
                remaining_waiters = op.remove_waiter(waiter_id)
            else:
                op.active_waiters = max(0, op.active_waiters - 1)
                remaining_waiters = op.active_waiters

            if remaining_waiters == 0 and op.state == OperationState.QUEUED:
                op.cancelled_event.set()
                removed = self._queue.remove(op)
                if removed:
                    if is_expiry:
                        self._finalize_swept_op_locked(op, OperationState.EXPIRED, SessionExpiredWhileQueuedError())
                    else:
                        self._finalize_swept_op_locked(
                            op,
                            OperationState.TIMED_OUT,
                            InferenceTimeoutError("Inference timed out or client disconnected while queued.", error_code="QUEUE_WAIT_TIMEOUT"),
                        )
            elif op.state == OperationState.RUNNING or remaining_waiters > 0:
                if is_expiry:
                    self._total_expired += 1
                else:
                    self._total_timeouts += 1

    def get_metrics(self) -> Dict[str, Any]:
        snap, decision = self._evaluate_pressure()
        h_dec = self.hybrid_controller.evaluate(snap)
        hm = self.hybrid_controller.get_metrics()
        pm = self.pressure_controller.get_metrics()
        with self._dict_lock:
            active_dict = self._active_dictionary
        with self._lock:
            now_mono = time.monotonic()
            queued = self._queue.total_queued
            active = self._active_workers
            avg_wait = round(self._wait_ms_sum / self._wait_samples, 2) if self._wait_samples else 0.0
            avg_exec = round(self._exec_ms_sum / self._exec_samples, 2) if self._exec_samples else 0.0
            avg_dict = round(self._dict_ms_sum / self._dict_samples, 2) if self._dict_samples else 0.0
            return {
                "aqrm_enabled": self.config.enabled,
                "max_concurrency": self.max_concurrency,
                "effective_concurrency": decision.effective_concurrency,
                "max_queue_depth": self.max_queue_depth,
                "max_tenant_queue_depth": self.config.max_tenant_queue_depth,
                "execution_timeout_seconds": self.execution_timeout,
                "pressure_state": decision.state.value,
                "pressure_reason": decision.reason,
                "state_transitions": pm["state_transitions"],
                "overload_recovery_duration_s": pm["last_overload_recovery_duration_s"],
                "in_flight": active + queued,
                "active_workers": active,
                "queued": queued,
                "oldest_queued_age_s": round(self._queue.oldest_queued_age_seconds(now_mono), 3),
                "total_admitted": self._total_admitted,
                "total_queued": self._total_queued,
                "total_executed": self._total_executed,
                "total_overloads": self._total_overloads,
                "total_timeouts": self._total_timeouts,
                "total_skipped_stale": self._total_skipped_stale,
                "total_expired": self._total_expired,
                "total_cancelled": self._total_cancelled,
                "total_cache_hits": self._total_cache_hits,
                "avg_queue_wait_ms": avg_wait,
                "avg_inference_ms": avg_exec,
                "cache_size": len(self._cache),
                "monitoring_failures": self.monitor.monitoring_failures,
                "active_external_llm": self._active_external_llm,
                "queued_external_llm": self._queued_external_llm,
                "max_external_llm_concurrency": self.config.external_llm_max_concurrency,
                "max_external_llm_queue_depth": self.config.external_llm_max_queue_depth,
                "external_llm_overloads": self._external_llm_overloads,
                "external_llm_timeouts": self._external_llm_timeouts,
                "ahre": {
                    "ahre_enabled": self.ahre_config.enabled,
                    "current_mode": h_dec.mode.value,
                    "mode_reason": h_dec.reason,
                    "cpu_dictionary_threshold": self.ahre_config.cpu_dictionary_threshold,
                    "ram_dictionary_threshold": self.ahre_config.ram_dictionary_threshold,
                    "cpu_ai_recovery_threshold": self.ahre_config.cpu_ai_recovery_threshold,
                    "ram_ai_recovery_threshold": self.ahre_config.ram_ai_recovery_threshold,
                    "recovery_duration_seconds": self.ahre_config.recovery_duration_seconds,
                    "cpu_utilization_percent": round(snap.effective_cpu_percent, 2),
                    "ram_utilization_percent": round(snap.effective_ram_percent, 2),
                    "ai_mode_requests": self._ai_mode_requests,
                    "dictionary_mode_requests": self._dictionary_mode_requests,
                    "resource_triggered_fallbacks": self._resource_triggered_fallbacks,
                    "queue_saturation_fallbacks": self._queue_saturation_fallbacks,
                    "external_llm_fallbacks": self._external_llm_fallbacks,
                    "migrated_waiting_ops": self._migrated_waiting_ops,
                    "mode_transition_count": hm["mode_transition_count"],
                    "ai_mode_duration_s": hm["ai_mode_duration_s"],
                    "dictionary_mode_duration_s": hm["dictionary_mode_duration_s"],
                    "dictionary_generation_latency_ms": avg_dict,
                    "ai_generation_latency_ms": avg_exec,
                    "failed_fallbacks": self._failed_fallbacks,
                    "expired_before_fallback": self._expired_before_fallback,
                    "avoided_expensive_inferences": self._avoided_expensive_inferences,
                    "active_dictionary_workers": active_dict,
                },
                "resource": snap.to_metrics_dict(),
            }

    def shutdown(self, wait: bool = False) -> None:
        with self._lock:
            self._shutting_down = True
            swept = self._queue.sweep_stale(
                time.monotonic(),
                time.time(),
                cancel_all_reason=(
                    OperationState.CANCELLED,
                    InferenceOverloadError("Service shutting down.", error_code="INFERENCE_OVERLOADED"),
                ),
            )
            for op, st, err in swept:
                self._finalize_swept_op_locked(op, st, err)
            self._cond.notify_all()
            ex = self._executor
            self._executor = None
            pump = self._pump_thread
            self._pump_thread = None

        self.monitor.stop(timeout=2.0)
        if pump is not None and pump.is_alive():
            pump.join(timeout=1.5)
        if ex is not None:
            ex.shutdown(wait=wait)


inference_guard = InferenceResourceGuard()
