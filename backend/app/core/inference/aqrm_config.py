"""
Product A — Adaptive Queue & Resource Management (AQRM) Configuration.
Validates environment thresholds, hysteresis windows, bounded queue limits,
and safe memory headroom invariants.
"""

from __future__ import annotations

import os
from dataclasses import dataclass


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name, "").strip().lower()
    if not raw:
        return default
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    raise ValueError(f"Invalid boolean for {name}: {raw!r}")


def _env_int(name: str, default: int, minimum: int = 0) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    val = int(raw)
    if val < minimum:
        raise ValueError(f"{name}={val} must be >= {minimum}")
    return val


def _env_float(name: str, default: float, minimum: float = 0.0) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    val = float(raw)
    if val < minimum:
        raise ValueError(f"{name}={val} must be >= {minimum}")
    return val


@dataclass(frozen=True)
class AQRMConfig:
    enabled: bool = True
    cpu_queue_threshold: float = 80.0
    ram_queue_threshold: float = 80.0
    recovery_threshold: float = 70.0
    elevated_threshold: float = 60.0
    high_pressure_threshold: float = 90.0
    critical_threshold: float = 95.0

    resource_sample_interval_seconds: float = 1.0
    cpu_smoothing_window_seconds: float = 5.0
    cpu_pressure_duration_seconds: float = 5.0
    recovery_duration_seconds: float = 10.0
    metric_staleness_seconds: float = 5.0

    normal_concurrency: int = 2
    max_concurrency: int = 4
    elevated_concurrency: int = 1

    max_queue_depth: int = 16
    max_tenant_queue_depth: int = 4
    max_session_pending: int = 1
    external_llm_max_concurrency: int = 8
    external_llm_max_queue_depth: int = 16

    execution_timeout_seconds: float = 8.0
    queue_wait_timeout_seconds: float = 6.0

    min_available_mb: float = 256.0
    critical_available_mb: float = 128.0

    def validate(self) -> None:
        if not (0 < self.elevated_threshold < self.cpu_queue_threshold <= self.high_pressure_threshold < self.critical_threshold <= 100.0):
            raise ValueError(
                "Invalid CPU threshold ordering: require 0 < elevated < cpu_queue <= high_pressure < critical <= 100"
            )
        if not (0 < self.elevated_threshold < self.ram_queue_threshold <= self.high_pressure_threshold < self.critical_threshold <= 100.0):
            raise ValueError(
                "Invalid RAM threshold ordering: require 0 < elevated < ram_queue <= high_pressure < critical <= 100"
            )
        if not (0 < self.recovery_threshold < self.cpu_queue_threshold and self.recovery_threshold < self.ram_queue_threshold):
            raise ValueError(
                "AQRM_RECOVERY_THRESHOLD must be strictly below both CPU and RAM queue activation thresholds."
            )
        if self.max_concurrency < 1 or self.normal_concurrency < 1 or self.elevated_concurrency < 1:
            raise ValueError("AQRM concurrency settings must be >= 1.")
        if self.normal_concurrency > self.max_concurrency:
            raise ValueError(
                f"AQRM_NORMAL_CONCURRENCY ({self.normal_concurrency}) cannot exceed AQRM_MAX_CONCURRENCY ({self.max_concurrency})."
            )
        if self.elevated_concurrency > self.normal_concurrency:
            raise ValueError(
                f"AQRM_ELEVATED_CONCURRENCY ({self.elevated_concurrency}) cannot exceed AQRM_NORMAL_CONCURRENCY ({self.normal_concurrency})."
            )
        if self.max_queue_depth < 1 or self.max_tenant_queue_depth < 1 or self.max_session_pending < 1:
            raise ValueError("AQRM queue depth bounds must be >= 1.")
        if self.max_tenant_queue_depth > self.max_queue_depth:
            raise ValueError(
                f"AQRM_MAX_TENANT_QUEUE_DEPTH ({self.max_tenant_queue_depth}) cannot exceed AQRM_MAX_QUEUE_DEPTH ({self.max_queue_depth})."
            )
        if self.critical_available_mb < 32.0 or self.min_available_mb < self.critical_available_mb:
            raise ValueError("AQRM memory headroom requires critical_available_mb >= 32 and min_available_mb >= critical_available_mb.")
        if self.resource_sample_interval_seconds <= 0 or self.metric_staleness_seconds <= self.resource_sample_interval_seconds:
            raise ValueError("AQRM metric_staleness_seconds must exceed resource_sample_interval_seconds.")
        if self.execution_timeout_seconds < 0.5 or self.queue_wait_timeout_seconds < 0.2:
            raise ValueError("AQRM timeout budgets are too small.")


def load_aqrm_config() -> AQRMConfig:
    """Loads AQRMConfig from environment, inheriting CSTO defaults when specific AQRM overrides are unset."""
    max_conc = _env_int(
        "AQRM_MAX_CONCURRENCY",
        _env_int("CSTO_INFERENCE_MAX_CONCURRENCY", 4, minimum=1),
        minimum=1,
    )
    normal_default = min(2, max_conc)
    normal_conc = _env_int("AQRM_NORMAL_CONCURRENCY", normal_default, minimum=1)
    max_q = _env_int(
        "AQRM_MAX_QUEUE_DEPTH",
        _env_int("CSTO_INFERENCE_MAX_QUEUE_DEPTH", 16, minimum=1),
        minimum=1,
    )
    timeout_s = _env_float(
        "AQRM_EXECUTION_TIMEOUT_SECONDS",
        _env_float("CSTO_INFERENCE_TIMEOUT_SECONDS", 8.0, minimum=0.5),
        minimum=0.5,
    )

    cfg = AQRMConfig(
        enabled=_env_bool("AQRM_ENABLED", True),
        cpu_queue_threshold=_env_float("AQRM_CPU_QUEUE_THRESHOLD", 80.0, minimum=1.0),
        ram_queue_threshold=_env_float("AQRM_RAM_QUEUE_THRESHOLD", 80.0, minimum=1.0),
        recovery_threshold=_env_float("AQRM_RECOVERY_THRESHOLD", 70.0, minimum=1.0),
        elevated_threshold=_env_float("AQRM_ELEVATED_THRESHOLD", 60.0, minimum=1.0),
        high_pressure_threshold=_env_float("AQRM_HIGH_PRESSURE_THRESHOLD", 90.0, minimum=1.0),
        critical_threshold=_env_float("AQRM_CRITICAL_THRESHOLD", 95.0, minimum=1.0),
        resource_sample_interval_seconds=_env_float("AQRM_RESOURCE_SAMPLE_INTERVAL_SECONDS", 1.0, minimum=0.1),
        cpu_smoothing_window_seconds=_env_float("AQRM_CPU_SMOOTHING_WINDOW_SECONDS", 5.0, minimum=0.5),
        cpu_pressure_duration_seconds=_env_float("AQRM_CPU_PRESSURE_DURATION_SECONDS", 5.0, minimum=0.0),
        recovery_duration_seconds=_env_float("AQRM_RECOVERY_DURATION_SECONDS", 10.0, minimum=0.0),
        metric_staleness_seconds=_env_float("AQRM_METRIC_STALENESS_SECONDS", 5.0, minimum=0.5),
        normal_concurrency=normal_conc,
        max_concurrency=max_conc,
        elevated_concurrency=_env_int("AQRM_ELEVATED_CONCURRENCY", 1, minimum=1),
        max_queue_depth=max_q,
        max_tenant_queue_depth=min(max_q, _env_int("AQRM_MAX_TENANT_QUEUE_DEPTH", 4, minimum=1)),
        max_session_pending=_env_int("AQRM_MAX_SESSION_PENDING", 1, minimum=1),
        external_llm_max_concurrency=_env_int("AQRM_EXTERNAL_LLM_MAX_CONCURRENCY", 8, minimum=1),
        external_llm_max_queue_depth=_env_int("AQRM_EXTERNAL_LLM_MAX_QUEUE_DEPTH", 16, minimum=1),
        execution_timeout_seconds=timeout_s,
        queue_wait_timeout_seconds=_env_float("AQRM_QUEUE_WAIT_TIMEOUT_SECONDS", min(6.0, timeout_s), minimum=0.2),
        min_available_mb=_env_float("AQRM_MIN_AVAILABLE_MB", 256.0, minimum=64.0),
        critical_available_mb=_env_float("AQRM_CRITICAL_AVAILABLE_MB", 128.0, minimum=32.0),
    )
    cfg.validate()
    return cfg
