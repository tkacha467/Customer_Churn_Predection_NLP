"""
Product A — AQRM Adaptive Pressure Controller & Hysteresis State Machine.

Evaluates CPU and RAM independently (never averaged) plus absolute available memory
headroom to compute:
  - PressureState: NORMAL, ELEVATED, QUEUE_MODE, HIGH_PRESSURE, CRITICAL, RECOVERY
  - Effective inference concurrency budget
  - Whether incoming expensive operations should enter queue or fail fast
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Optional

from backend.app.core.inference.aqrm_config import AQRMConfig
from backend.app.core.inference.resource_monitor import ResourceSnapshot


class PressureState(str, Enum):
    NORMAL = "NORMAL"
    ELEVATED = "ELEVATED"
    QUEUE_MODE = "QUEUE_MODE"
    HIGH_PRESSURE = "HIGH_PRESSURE"
    CRITICAL = "CRITICAL"
    RECOVERY = "RECOVERY"


@dataclass(frozen=True)
class AdmissionDecision:
    state: PressureState
    effective_concurrency: int
    should_queue_on_arrival: bool
    reject_critical: bool
    reason: str


class AdaptivePressureController:
    """
    Deterministic hysteresis state machine preventing rapid oscillation around the 80%
    CPU/RAM queue boundary, enforcing immediate memory safety, and gradually restoring concurrency.
    """

    def __init__(
        self,
        config: AQRMConfig,
        clock_fn: Optional[Callable[[], float]] = None,
    ):
        self._cfg = config
        self._clock = clock_fn or time.monotonic
        self._lock = threading.Lock()

        self._state: PressureState = PressureState.NORMAL
        self._cpu_high_since: Optional[float] = None
        self._recovery_since: Optional[float] = None
        self._last_overload_ended_at: Optional[float] = None
        self._state_transitions: int = 0
        self._last_overload_duration_s: float = 0.0
        self._overload_entered_at: Optional[float] = None

    @property
    def state(self) -> PressureState:
        with self._lock:
            return self._state

    @property
    def transition_count(self) -> int:
        with self._lock:
            return self._state_transitions

    def _set_state_unlocked(self, new_state: PressureState, now: float) -> None:
        if new_state == self._state:
            return
        was_overloaded = self._state in (
            PressureState.QUEUE_MODE,
            PressureState.HIGH_PRESSURE,
            PressureState.CRITICAL,
        )
        now_overloaded = new_state in (
            PressureState.QUEUE_MODE,
            PressureState.HIGH_PRESSURE,
            PressureState.CRITICAL,
        )
        if not was_overloaded and now_overloaded:
            self._overload_entered_at = now
        elif self._state != PressureState.NORMAL and new_state == PressureState.NORMAL and self._overload_entered_at is not None:
            self._last_overload_duration_s = max(0.0, now - self._overload_entered_at)
            self._overload_entered_at = None

        self._state = new_state
        self._state_transitions += 1

    def evaluate(self, snapshot: ResourceSnapshot, now_monotonic: Optional[float] = None) -> AdmissionDecision:
        now = float(now_monotonic if now_monotonic is not None else self._clock())

        if not self._cfg.enabled:
            return AdmissionDecision(
                state=PressureState.NORMAL,
                effective_concurrency=self._cfg.max_concurrency,
                should_queue_on_arrival=False,
                reject_critical=False,
                reason="aqrm_disabled_csto_bounded",
            )

        cpu = snapshot.effective_cpu_percent
        ram = snapshot.effective_ram_percent
        avail_mb = snapshot.available_ram_mb

        with self._lock:
            # 1. CRITICAL safety checks (immediate, bypass sustained timers).
            # Fail closed on local inference if memory safety cannot be established.
            if (
                not snapshot.ram_metrics_available
                or avail_mb < 0
                or cpu >= self._cfg.critical_threshold
                or ram >= self._cfg.critical_threshold
                or avail_mb < self._cfg.critical_available_mb
            ):
                self._recovery_since = None
                self._cpu_high_since = self._cpu_high_since or now
                self._set_state_unlocked(PressureState.CRITICAL, now)
                return AdmissionDecision(
                    state=PressureState.CRITICAL,
                    effective_concurrency=0,
                    should_queue_on_arrival=False,
                    reject_critical=True,
                    reason=(
                        "memory_safety_unknown_fail_closed"
                        if (not snapshot.ram_metrics_available or avail_mb < 0)
                        else "critical_resource_or_memory_headroom"
                    ),
                )

            # 2. Conservative fallback when CPU monitoring or staleness degrades (with verified RAM headroom)
            if not snapshot.monitoring_healthy or not snapshot.cpu_metrics_available or snapshot.is_stale:
                self._recovery_since = None
                # Even during monitoring failure, honor hard RAM/CPU safety above; cap concurrency tightly.
                target = (
                    PressureState.HIGH_PRESSURE
                    if (ram >= self._cfg.high_pressure_threshold or cpu >= self._cfg.high_pressure_threshold)
                    else PressureState.ELEVATED
                )
                if self._state in (PressureState.QUEUE_MODE, PressureState.HIGH_PRESSURE, PressureState.CRITICAL):
                    target = self._state if self._state != PressureState.CRITICAL else PressureState.HIGH_PRESSURE
                self._set_state_unlocked(target, now)
                return AdmissionDecision(
                    state=target,
                    effective_concurrency=self._cfg.elevated_concurrency if target == PressureState.ELEVATED else 0,
                    should_queue_on_arrival=target in (PressureState.QUEUE_MODE, PressureState.HIGH_PRESSURE),
                    reject_critical=False,
                    reason="degraded_or_stale_monitoring_conservative_cap",
                )

            # 3. HIGH_PRESSURE (90% - <95%) or severe memory headroom loss (< min_available_mb): immediate protection
            if (
                cpu >= self._cfg.high_pressure_threshold
                or ram >= self._cfg.high_pressure_threshold
                or avail_mb < self._cfg.min_available_mb
            ):
                self._recovery_since = None
                self._cpu_high_since = self._cpu_high_since or now
                self._set_state_unlocked(PressureState.HIGH_PRESSURE, now)
                return AdmissionDecision(
                    state=PressureState.HIGH_PRESSURE,
                    effective_concurrency=0,
                    should_queue_on_arrival=True,
                    reject_critical=False,
                    reason="high_pressure_or_low_memory_headroom",
                )

            # 4. RAM >= 80%: immediate QUEUE_MODE (never wait 5s on memory pressure)
            ram_queue_triggered = ram >= self._cfg.ram_queue_threshold

            # 5. CPU >= 80%: requires sustained pressure window (5s default) unless already queued
            cpu_queue_triggered = False
            if cpu >= self._cfg.cpu_queue_threshold:
                if self._cpu_high_since is None:
                    self._cpu_high_since = now
                if (now - self._cpu_high_since) >= self._cfg.cpu_pressure_duration_seconds:
                    cpu_queue_triggered = True
            else:
                self._cpu_high_since = None

            if ram_queue_triggered or cpu_queue_triggered:
                self._recovery_since = None
                self._set_state_unlocked(PressureState.QUEUE_MODE, now)
                return AdmissionDecision(
                    state=PressureState.QUEUE_MODE,
                    effective_concurrency=0,
                    should_queue_on_arrival=True,
                    reject_critical=False,
                    reason="ram_queue_threshold" if ram_queue_triggered else "sustained_cpu_queue_threshold",
                )

            # 6. Hysteresis band while already in QUEUE_MODE / HIGH_PRESSURE / CRITICAL / RECOVERY
            both_below_recovery = (
                cpu < self._cfg.recovery_threshold
                and ram < self._cfg.recovery_threshold
                and avail_mb >= self._cfg.min_available_mb
            )

            if self._state in (
                PressureState.QUEUE_MODE,
                PressureState.HIGH_PRESSURE,
                PressureState.CRITICAL,
                PressureState.RECOVERY,
            ):
                if not both_below_recovery:
                    # Still in 70%..79.9% hysteresis band -> keep queue protection active without oscillating back!
                    self._recovery_since = None
                    if self._state == PressureState.CRITICAL:
                        self._set_state_unlocked(PressureState.HIGH_PRESSURE, now)
                    elif self._state == PressureState.RECOVERY:
                        # Dropped back into 70..79% during recovery -> hold at RECOVERY with elevated cap (1)
                        pass
                    active_state = self._state
                    return AdmissionDecision(
                        state=active_state,
                        effective_concurrency=0 if active_state in (PressureState.QUEUE_MODE, PressureState.HIGH_PRESSURE) else self._cfg.elevated_concurrency,
                        should_queue_on_arrival=active_state in (PressureState.QUEUE_MODE, PressureState.HIGH_PRESSURE),
                        reject_critical=False,
                        reason="hysteresis_hold_above_recovery_threshold",
                    )

                # Both CPU and RAM below recovery threshold (<70%) -> gradual recovery!
                if self._recovery_since is None:
                    self._recovery_since = now
                    self._set_state_unlocked(PressureState.RECOVERY, now)
                    return AdmissionDecision(
                        state=PressureState.RECOVERY,
                        effective_concurrency=self._cfg.elevated_concurrency,
                        should_queue_on_arrival=False,
                        reject_critical=False,
                        reason="recovery_started_gradual_concurrency",
                    )

                elapsed_recovery = now - self._recovery_since
                if elapsed_recovery < self._cfg.recovery_duration_seconds:
                    self._set_state_unlocked(PressureState.RECOVERY, now)
                    return AdmissionDecision(
                        state=PressureState.RECOVERY,
                        effective_concurrency=self._cfg.elevated_concurrency,
                        should_queue_on_arrival=False,
                        reject_critical=False,
                        reason="recovery_stabilizing",
                    )

                # Recovery window complete -> restore NORMAL
                self._recovery_since = None
                self._set_state_unlocked(PressureState.NORMAL, now)

            # 7. Outside overload hysteresis: check ELEVATED (60..79%) vs NORMAL (<60%)
            if cpu >= self._cfg.elevated_threshold or ram >= self._cfg.elevated_threshold:
                # Also constrain admission if CPU is in pre-queue sustained-observation window (>= 80% for < 5s)
                self._set_state_unlocked(PressureState.ELEVATED, now)
                return AdmissionDecision(
                    state=PressureState.ELEVATED,
                    effective_concurrency=self._cfg.elevated_concurrency,
                    should_queue_on_arrival=False,
                    reject_critical=False,
                    reason="elevated_pressure_capped_concurrency",
                )

            self._set_state_unlocked(PressureState.NORMAL, now)
            return AdmissionDecision(
                state=PressureState.NORMAL,
                effective_concurrency=min(self._cfg.normal_concurrency, self._cfg.max_concurrency),
                should_queue_on_arrival=False,
                reject_critical=False,
                reason="normal_operation",
            )

    def get_metrics(self) -> dict:
        with self._lock:
            return {
                "pressure_state": self._state.value,
                "state_transitions": self._state_transitions,
                "last_overload_recovery_duration_s": round(self._last_overload_duration_s, 3),
            }
