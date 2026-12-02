"""
Product A — Global Adaptive Hybrid Mode Controller (AHRE).

Reuses the centralized AQRM ResourceSnapshot to switch globally across all tenants:
  - AI_MODE: Normal resource utilization (CPU <= 70% and RAM <= 70%, healthy memory headroom).
  - DICTIONARY_MODE: Strict CPU > 70% OR RAM > 70% (or low/unknown safety headroom / degraded CPU telemetry).
  - RECOVERY_MODE: Both CPU < 60% AND RAM < 60% stabilizing over recovery_duration_seconds (10s default).
  - CRITICAL_MODE: Critical utilization (>= 95% CPU/RAM or < critical_available_mb), bounding dictionary
    capacity and rejecting expensive AI admissions immediately.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Dict, Optional

from backend.app.core.inference.ahre_config import AHREConfig
from backend.app.core.inference.aqrm_config import AQRMConfig
from backend.app.core.inference.resource_monitor import ResourceSnapshot


class HybridMode(str, Enum):
    AI_MODE = "AI_MODE"
    DICTIONARY_MODE = "DICTIONARY_MODE"
    RECOVERY_MODE = "RECOVERY_MODE"
    CRITICAL_MODE = "CRITICAL_MODE"


@dataclass(frozen=True)
class HybridDecision:
    mode: HybridMode
    use_dictionary: bool
    allow_ai: bool
    critical_pressure: bool
    reason: str
    effective_cpu_percent: float
    effective_ram_percent: float
    available_ram_mb: float


class GlobalHybridModeController:
    """
    Deterministic hysteresis-stabilized global mode controller shared across all Product A tenants.
    Evaluates CPU and RAM strictly independently (never averaged).
    """

    def __init__(
        self,
        ahre_config: AHREConfig,
        aqrm_config: Optional[AQRMConfig] = None,
        clock_fn: Optional[Callable[[], float]] = None,
    ):
        self._cfg = ahre_config
        self._aqrm_cfg = aqrm_config or AQRMConfig()
        self._clock = clock_fn or time.monotonic
        self._lock = threading.Lock()

        now = self._clock()
        self._mode: HybridMode = HybridMode.AI_MODE
        self._recovery_since: Optional[float] = None
        self._mode_entered_at: float = now
        self._ai_mode_duration_s: float = 0.0
        self._dictionary_mode_duration_s: float = 0.0
        self._transition_count: int = 0

    @property
    def mode(self) -> HybridMode:
        with self._lock:
            return self._mode

    def reset_for_tests(self, now_monotonic: Optional[float] = None) -> None:
        with self._lock:
            now = float(now_monotonic if now_monotonic is not None else self._clock())
            self._mode = HybridMode.AI_MODE
            self._recovery_since = None
            self._mode_entered_at = now
            self._ai_mode_duration_s = 0.0
            self._dictionary_mode_duration_s = 0.0
            self._transition_count = 0

    def _accumulate_duration_unlocked(self, now: float) -> None:
        elapsed = max(0.0, now - self._mode_entered_at)
        if self._mode == HybridMode.AI_MODE:
            self._ai_mode_duration_s += elapsed
        else:
            self._dictionary_mode_duration_s += elapsed
        self._mode_entered_at = now

    def _set_mode_unlocked(self, new_mode: HybridMode, now: float) -> None:
        self._accumulate_duration_unlocked(now)
        if new_mode != self._mode:
            self._mode = new_mode
            self._transition_count += 1

    def evaluate(self, snapshot: ResourceSnapshot, now_monotonic: Optional[float] = None) -> HybridDecision:
        now = float(now_monotonic if now_monotonic is not None else self._clock())
        cpu = snapshot.effective_cpu_percent
        ram = snapshot.effective_ram_percent
        avail_mb = snapshot.available_ram_mb

        if not self._cfg.enabled:
            with self._lock:
                self._recovery_since = None
                self._set_mode_unlocked(HybridMode.AI_MODE, now)
            return HybridDecision(
                mode=HybridMode.AI_MODE,
                use_dictionary=False,
                allow_ai=True,
                critical_pressure=False,
                reason="ahre_disabled",
                effective_cpu_percent=cpu,
                effective_ram_percent=ram,
                available_ram_mb=avail_mb,
            )

        with self._lock:
            # 1. Hard CRITICAL resource protection (>=95% CPU/RAM or critically low verified RAM headroom).
            # Emergency resource protection rejects new AI and generation admissions with controlled overload responses.
            is_critical_util = (
                cpu >= self._aqrm_cfg.critical_threshold
                or ram >= self._aqrm_cfg.critical_threshold
                or (snapshot.ram_metrics_available and 0.0 <= avail_mb < self._aqrm_cfg.critical_available_mb)
            )
            if is_critical_util:
                self._recovery_since = None
                self._set_mode_unlocked(HybridMode.CRITICAL_MODE, now)
                return HybridDecision(
                    mode=HybridMode.CRITICAL_MODE,
                    use_dictionary=False,
                    allow_ai=False,
                    critical_pressure=True,
                    reason="critical_resource_or_memory_headroom",
                    effective_cpu_percent=cpu,
                    effective_ram_percent=ram,
                    available_ram_mb=avail_mb,
                )

            # 2. Unknown/missing RAM or stale/unhealthy monitoring: never start unverified AI inference;
            # prefer lightweight dictionary policy while preserving memory fail-closed on AI.
            if (
                not snapshot.ram_metrics_available
                or avail_mb < 0.0
                or not snapshot.cpu_metrics_available
                or not snapshot.monitoring_healthy
                or snapshot.is_stale
            ):
                self._recovery_since = None
                self._set_mode_unlocked(HybridMode.DICTIONARY_MODE, now)
                reason = (
                    "memory_safety_unknown_dictionary_fallback"
                    if (not snapshot.ram_metrics_available or avail_mb < 0.0)
                    else "degraded_or_stale_monitoring_conservative_dictionary"
                )
                return HybridDecision(
                    mode=HybridMode.DICTIONARY_MODE,
                    use_dictionary=True,
                    allow_ai=False,
                    critical_pressure=False,
                    reason=reason,
                    effective_cpu_percent=cpu,
                    effective_ram_percent=ram,
                    available_ram_mb=avail_mb,
                )

            # 3. Mandatory >70% independent switching rule (no 5-second delay on eligible reviews).
            cpu_above = cpu > self._cfg.cpu_dictionary_threshold
            ram_above = ram > self._cfg.ram_dictionary_threshold
            low_headroom = avail_mb < self._aqrm_cfg.min_available_mb

            if cpu_above or ram_above or low_headroom:
                self._recovery_since = None
                self._set_mode_unlocked(HybridMode.DICTIONARY_MODE, now)
                if cpu_above and ram_above:
                    reason = "cpu_and_ram_above_70"
                elif ram_above or low_headroom:
                    reason = "ram_above_70" if ram_above else "low_available_ram_headroom"
                else:
                    reason = "cpu_above_70"
                return HybridDecision(
                    mode=HybridMode.DICTIONARY_MODE,
                    use_dictionary=True,
                    allow_ai=False,
                    critical_pressure=False,
                    reason=reason,
                    effective_cpu_percent=cpu,
                    effective_ram_percent=ram,
                    available_ram_mb=avail_mb,
                )

            # 4. Recovery & hysteresis check if currently non-AI (DICTIONARY_MODE, RECOVERY_MODE, CRITICAL_MODE).
            both_below_recovery = (
                cpu < self._cfg.cpu_ai_recovery_threshold
                and ram < self._cfg.ram_ai_recovery_threshold
                and avail_mb >= self._aqrm_cfg.min_available_mb
            )
            if self._mode != HybridMode.AI_MODE:
                if not both_below_recovery:
                    # Inside [60%, 70%] hysteresis band -> keep dictionary mode active without oscillation.
                    self._recovery_since = None
                    self._set_mode_unlocked(HybridMode.DICTIONARY_MODE, now)
                    return HybridDecision(
                        mode=HybridMode.DICTIONARY_MODE,
                        use_dictionary=True,
                        allow_ai=False,
                        critical_pressure=False,
                        reason="hysteresis_hold_between_60_and_70",
                        effective_cpu_percent=cpu,
                        effective_ram_percent=ram,
                        available_ram_mb=avail_mb,
                    )

                if self._recovery_since is None:
                    self._recovery_since = now
                    if self._cfg.recovery_duration_seconds <= 0.0:
                        self._set_mode_unlocked(HybridMode.AI_MODE, now)
                        return HybridDecision(
                            mode=HybridMode.AI_MODE,
                            use_dictionary=False,
                            allow_ai=True,
                            critical_pressure=False,
                            reason="ai_mode_restored",
                            effective_cpu_percent=cpu,
                            effective_ram_percent=ram,
                            available_ram_mb=avail_mb,
                        )

                elapsed = now - self._recovery_since
                if elapsed < self._cfg.recovery_duration_seconds:
                    self._set_mode_unlocked(HybridMode.RECOVERY_MODE, now)
                    return HybridDecision(
                        mode=HybridMode.RECOVERY_MODE,
                        use_dictionary=True,
                        allow_ai=False,
                        critical_pressure=False,
                        reason="recovery_stabilizing",
                        effective_cpu_percent=cpu,
                        effective_ram_percent=ram,
                        available_ram_mb=avail_mb,
                    )

                # Safe stable recovery completed -> restore AI_MODE cleanly.
                self._recovery_since = None
                self._set_mode_unlocked(HybridMode.AI_MODE, now)
                return HybridDecision(
                    mode=HybridMode.AI_MODE,
                    use_dictionary=False,
                    allow_ai=True,
                    critical_pressure=False,
                    reason="ai_mode_restored_after_stable_recovery",
                    effective_cpu_percent=cpu,
                    effective_ram_percent=ram,
                    available_ram_mb=avail_mb,
                )

            # 5. Normal AI_MODE (<= 70% CPU and <= 70% RAM)
            self._set_mode_unlocked(HybridMode.AI_MODE, now)
            return HybridDecision(
                mode=HybridMode.AI_MODE,
                use_dictionary=False,
                allow_ai=True,
                critical_pressure=False,
                reason="normal_utilization",
                effective_cpu_percent=cpu,
                effective_ram_percent=ram,
                available_ram_mb=avail_mb,
            )

    def get_metrics(self, now_monotonic: Optional[float] = None) -> Dict[str, Any]:
        with self._lock:
            now = float(now_monotonic if now_monotonic is not None else self._clock())
            self._accumulate_duration_unlocked(now)
            return {
                "current_mode": self._mode.value,
                "mode_transition_count": self._transition_count,
                "ai_mode_duration_s": round(self._ai_mode_duration_s, 3),
                "dictionary_mode_duration_s": round(self._dictionary_mode_duration_s, 3),
                "recovery_elapsed_s": round(max(0.0, now - self._recovery_since), 3) if self._recovery_since is not None else 0.0,
            }
