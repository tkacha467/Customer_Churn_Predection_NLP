"""
Product A — Adaptive Hybrid Review Engine (AHRE) Configuration.
Defines validated thresholds, hysteresis recovery settings, and configurable
fallback conditions while preserving all AQRM and CSTO invariants.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from backend.app.core.inference.aqrm_config import _env_bool, _env_float, _env_int


@dataclass(frozen=True)
class AHREConfig:
    enabled: bool = True

    # Strict greater-than (> 70.0%) mandatory dictionary activation thresholds
    cpu_dictionary_threshold: float = 70.0
    ram_dictionary_threshold: float = 70.0

    # Recovery thresholds (strictly below 60.0% for 10.0s restores AI_MODE)
    cpu_ai_recovery_threshold: float = 60.0
    ram_ai_recovery_threshold: float = 60.0
    recovery_duration_seconds: float = 10.0

    # Secondary trigger flags (configurable alongside >70% resource switching)
    fallback_on_queue_saturation: bool = True
    fallback_on_external_llm_overload: bool = True
    fallback_for_eligible_waiting_requests: bool = True
    fallback_on_model_unavailable: bool = True

    # Bounded resource limits for lightweight dictionary execution
    dictionary_max_concurrency: int = 32
    critical_dictionary_max_concurrency: int = 8

    def validate(self) -> None:
        if not (0.0 < self.cpu_ai_recovery_threshold < self.cpu_dictionary_threshold <= 100.0):
            raise ValueError(
                "Invalid AHRE CPU threshold ordering: require 0 < cpu_ai_recovery < cpu_dictionary <= 100."
            )
        if not (0.0 < self.ram_ai_recovery_threshold < self.ram_dictionary_threshold <= 100.0):
            raise ValueError(
                "Invalid AHRE RAM threshold ordering: require 0 < ram_ai_recovery < ram_dictionary <= 100."
            )
        if self.recovery_duration_seconds < 0.0:
            raise ValueError("AHRE_RECOVERY_DURATION_SECONDS must be >= 0.")
        if self.dictionary_max_concurrency < 1 or self.critical_dictionary_max_concurrency < 1:
            raise ValueError("AHRE concurrency limits must be >= 1.")
        if self.critical_dictionary_max_concurrency > self.dictionary_max_concurrency:
            raise ValueError(
                "AHRE_CRITICAL_DICTIONARY_MAX_CONCURRENCY cannot exceed AHRE_DICTIONARY_MAX_CONCURRENCY."
            )


def load_ahre_config() -> AHREConfig:
    cfg = AHREConfig(
        enabled=_env_bool("AHRE_ENABLED", True),
        cpu_dictionary_threshold=_env_float("AHRE_CPU_DICTIONARY_THRESHOLD", 70.0, minimum=0.1),
        ram_dictionary_threshold=_env_float("AHRE_RAM_DICTIONARY_THRESHOLD", 70.0, minimum=0.1),
        cpu_ai_recovery_threshold=_env_float("AHRE_CPU_AI_RECOVERY_THRESHOLD", 60.0, minimum=0.1),
        ram_ai_recovery_threshold=_env_float("AHRE_RAM_AI_RECOVERY_THRESHOLD", 60.0, minimum=0.1),
        recovery_duration_seconds=_env_float("AHRE_RECOVERY_DURATION_SECONDS", 10.0, minimum=0.0),
        fallback_on_queue_saturation=_env_bool("AHRE_FALLBACK_ON_QUEUE_SATURATION", True),
        fallback_on_external_llm_overload=_env_bool("AHRE_FALLBACK_ON_EXTERNAL_LLM_OVERLOAD", True),
        fallback_for_eligible_waiting_requests=_env_bool("AHRE_FALLBACK_FOR_ELIGIBLE_WAITING_REQUESTS", True),
        fallback_on_model_unavailable=_env_bool("AHRE_FALLBACK_ON_MODEL_UNAVAILABLE", True),
        dictionary_max_concurrency=_env_int("AHRE_DICTIONARY_MAX_CONCURRENCY", 32, minimum=1),
        critical_dictionary_max_concurrency=_env_int("AHRE_CRITICAL_DICTIONARY_MAX_CONCURRENCY", 8, minimum=1),
    )
    cfg.validate()
    return cfg
