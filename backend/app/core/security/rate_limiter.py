"""
Product A — CSTO Layered Traffic Protection & Rate Limiter
Process-local, thread-safe, bounded-memory sliding-window rate limiter.

Deployment Note:
  Counters are maintained in-process using bounded OrderedDict + deque structures.
  Suitable for single-worker lightweight deployments. Multi-worker deployments
  require external shared backing (e.g., Redis/Valkey) to aggregate counters across workers.
"""

from __future__ import annotations

import os
import threading
import time
from collections import OrderedDict, deque
from typing import Deque, Dict, List, Optional, Tuple


def _env_int(name: str, default: int) -> int:
    try:
        val = int(os.getenv(name, str(default)).strip())
        return max(1, val)
    except Exception:
        return default


# Configurable Layered Limits (requests per 60s window unless noted)
LIMIT_CONFIG = {
    # Session bootstrap (POST /api/reviews/session)
    "session_bootstrap_ip": _env_int("CSTO_RL_BOOTSTRAP_IP_PER_MIN", 60),
    "session_bootstrap_business": _env_int("CSTO_RL_BOOTSTRAP_BIZ_PER_MIN", 200),
    "session_bootstrap_tenant": _env_int("CSTO_RL_BOOTSTRAP_TENANT_PER_MIN", 200),
    "session_bootstrap_global": _env_int("CSTO_RL_BOOTSTRAP_GLOBAL_PER_MIN", 600),
    # Public config & review-link retrieval
    "public_config_ip": _env_int("CSTO_RL_CONFIG_IP_PER_MIN", 120),
    "public_config_business": _env_int("CSTO_RL_CONFIG_BIZ_PER_MIN", 300),
    "public_config_tenant": _env_int("CSTO_RL_CONFIG_TENANT_PER_MIN", 300),
    "public_config_global": _env_int("CSTO_RL_CONFIG_GLOBAL_PER_MIN", 1000),
    # AI review ideas (POST /api/reviews/ideas)
    "ideas_session": _env_int("CSTO_RL_IDEAS_SESSION_PER_MIN", 15),
    "ideas_ip": _env_int("CSTO_RL_IDEAS_IP_PER_MIN", 90),
    "ideas_business": _env_int("CSTO_RL_IDEAS_BIZ_PER_MIN", 240),
    "ideas_tenant": _env_int("CSTO_RL_IDEAS_TENANT_PER_MIN", 240),
    "ideas_global": _env_int("CSTO_RL_IDEAS_GLOBAL_PER_MIN", 600),
    # AI review generation (POST /api/reviews/generate)
    "generate_session": _env_int("CSTO_RL_GENERATE_SESSION_PER_MIN", 10),
    "generate_ip": _env_int("CSTO_RL_GENERATE_IP_PER_MIN", 60),
    "generate_business": _env_int("CSTO_RL_GENERATE_BIZ_PER_MIN", 180),
    "generate_tenant": _env_int("CSTO_RL_GENERATE_TENANT_PER_MIN", 180),
    "generate_global": _env_int("CSTO_RL_GENERATE_GLOBAL_PER_MIN", 400),
    # Review validation (POST /api/reviews/validate)
    "validate_session": _env_int("CSTO_RL_VALIDATE_SESSION_PER_MIN", 15),
    "validate_ip": _env_int("CSTO_RL_VALIDATE_IP_PER_MIN", 60),
    "validate_tenant": _env_int("CSTO_RL_VALIDATE_TENANT_PER_MIN", 180),
    "validate_global": _env_int("CSTO_RL_VALIDATE_GLOBAL_PER_MIN", 400),
    # Private feedback (POST /api/reviews/private-feedback)
    "feedback_session": _env_int("CSTO_RL_FEEDBACK_SESSION_PER_MIN", 3),
    "feedback_ip": _env_int("CSTO_RL_FEEDBACK_IP_PER_MIN", 15),
    "feedback_business": _env_int("CSTO_RL_FEEDBACK_BIZ_PER_MIN", 40),
    "feedback_tenant": _env_int("CSTO_RL_FEEDBACK_TENANT_PER_MIN", 40),
    "feedback_global": _env_int("CSTO_RL_FEEDBACK_GLOBAL_PER_MIN", 150),
    # Customer telemetry events (POST /api/reviews/events)
    "events_session": _env_int("CSTO_RL_EVENTS_SESSION_PER_MIN", 40),
    "events_ip": _env_int("CSTO_RL_EVENTS_IP_PER_MIN", 180),
    "events_business": _env_int("CSTO_RL_EVENTS_BIZ_PER_MIN", 400),
    "events_tenant": _env_int("CSTO_RL_EVENTS_TENANT_PER_MIN", 400),
    "events_global": _env_int("CSTO_RL_EVENTS_GLOBAL_PER_MIN", 1200),
}


class BoundedLayeredRateLimiter:
    """
    Bounded-memory sliding window rate limiter supporting multi-layer checks:
      - session (per jti)
      - business (per business_id)
      - tenant (per canonical tenant_id)
      - ip (per trusted client IP)
      - global (service-wide protection)
    """

    def __init__(self, max_buckets: int = 10000, default_window_seconds: float = 60.0):
        self._max_buckets = max(100, max_buckets)
        self._default_window = default_window_seconds
        self._lock = threading.Lock()
        self._buckets: "OrderedDict[str, Tuple[Deque[float], float]]" = OrderedDict()
        self._ops_since_cleanup = 0

    @property
    def worker_scope(self) -> str:
        return "process_local"

    def bucket_count(self) -> int:
        with self._lock:
            return len(self._buckets)

    def clear(self) -> None:
        with self._lock:
            self._buckets.clear()
            self._ops_since_cleanup = 0

    def _cleanup_expired_unlocked(self, now: float) -> None:
        to_delete: List[str] = []
        for k, (dq, window) in self._buckets.items():
            cutoff = now - window
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if not dq:
                to_delete.append(k)
        for k in to_delete:
            self._buckets.pop(k, None)

        # Enforce hard max_buckets cap via LRU eviction
        while len(self._buckets) > self._max_buckets:
            self._buckets.popitem(last=False)

    def check_layered(
        self,
        layers: List[Tuple[str, str, int, float]],
        custom_now: Optional[float] = None,
    ) -> Tuple[bool, Optional[str], int]:
        """
        Evaluates all configured layers atomically.
        Each item in `layers` is `(scope_name, bucket_key, max_requests, window_seconds)`.
        Returns `(allowed, tripped_scope, retry_after_seconds)`.
        Only records timestamps if all layers allow the request (or if only IP/global triggered,
        we do not append to unaffected lower scopes).
        """
        now = float(custom_now if custom_now is not None else time.time())
        with self._lock:
            self._ops_since_cleanup += 1
            if self._ops_since_cleanup >= 64 or len(self._buckets) >= self._max_buckets:
                self._cleanup_expired_unlocked(now)
                self._ops_since_cleanup = 0

            # Phase 1: Prune and check all layers
            for scope_name, key, limit, window in layers:
                if not key or limit <= 0:
                    continue
                entry = self._buckets.get(key)
                if entry is not None:
                    dq, _ = entry
                    cutoff = now - window
                    while dq and dq[0] <= cutoff:
                        dq.popleft()
                    self._buckets.move_to_end(key)
                    if len(dq) >= limit:
                        oldest = dq[0]
                        retry_after = max(1, int((oldest + window) - now) + 1)
                        return False, scope_name, retry_after

            # Phase 2: All layers passed — record timestamp in every layer
            for scope_name, key, limit, window in layers:
                if not key or limit <= 0:
                    continue
                entry = self._buckets.get(key)
                if entry is None:
                    dq = deque()
                    self._buckets[key] = (dq, window)
                else:
                    dq, _ = entry
                    self._buckets[key] = (dq, window)
                    self._buckets.move_to_end(key)
                dq.append(now)

            if len(self._buckets) > self._max_buckets:
                self._cleanup_expired_unlocked(now)

            return True, None, 0

    def check_single(
        self,
        bucket_key: str,
        max_per_minute: int = 30,
        window_seconds: Optional[float] = None,
        custom_now: Optional[float] = None,
    ) -> bool:
        win = window_seconds if window_seconds is not None else self._default_window
        allowed, _, _ = self.check_layered(
            [("single", bucket_key, max_per_minute, win)],
            custom_now=custom_now,
        )
        return allowed


layered_rate_limiter = BoundedLayeredRateLimiter()


def build_customer_rate_layers(
    operation: str,
    client_ip: str,
    business_id: Optional[str] = None,
    tenant_id: Optional[str] = None,
    session_jti: Optional[str] = None,
) -> List[Tuple[str, str, int, float]]:
    """
    Constructs layered rate-limit checks for a Product A customer operation.
    Order: session -> ip -> business -> tenant -> global.
    Note: Refreshing a page changes `session_jti`, but NEVER resets `ip`, `business`, `tenant`, or `global`.
    """
    layers: List[Tuple[str, str, int, float]] = []
    if session_jti and f"{operation}_session" in LIMIT_CONFIG:
        layers.append(("session", f"rl:{operation}:sess:{session_jti}", LIMIT_CONFIG[f"{operation}_session"], 60.0))
    if client_ip and f"{operation}_ip" in LIMIT_CONFIG:
        layers.append(("ip", f"rl:{operation}:ip:{client_ip}", LIMIT_CONFIG[f"{operation}_ip"], 60.0))
    if business_id and f"{operation}_business" in LIMIT_CONFIG:
        layers.append(("business", f"rl:{operation}:biz:{business_id}", LIMIT_CONFIG[f"{operation}_business"], 60.0))
    if tenant_id and f"{operation}_tenant" in LIMIT_CONFIG:
        layers.append(("tenant", f"rl:{operation}:tenant:{tenant_id}", LIMIT_CONFIG[f"{operation}_tenant"], 60.0))
    if f"{operation}_global" in LIMIT_CONFIG:
        layers.append(("global", f"rl:{operation}:global", LIMIT_CONFIG[f"{operation}_global"], 60.0))
    return layers
