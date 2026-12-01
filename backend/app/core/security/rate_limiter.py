"""
Product A — CSTO Layered Traffic Protection & Rate Limiter
Process-local, thread-safe, partitioned bounded-memory sliding-window rate limiter.

Partitioning Guarantee:
  1. `_global_buckets`: Pinned global service protection keys (exempt from LRU eviction).
  2. `_protected_buckets`: Low-cardinality persistent keys (`ip`, `business`, `tenant`),
     capped at `max_buckets`. High-cardinality `session` floods CANNOT evict these.
  3. `_session_buckets`: High-cardinality ephemeral `session` (`jti`) keys, capped at
     `max_buckets`. Eviction here never impacts IP, business, tenant, or global limits.

Deployment Note:
  Counters are maintained in-process (process_local). Supported ONLY for single-worker
  deployments (`--workers 1`) unless backed by Redis/Valkey.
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
    Partitioned bounded-memory sliding window rate limiter supporting multi-layer checks:
      - session (ephemeral tier, capped at max_buckets)
      - ip / business / tenant (protected tiers, individually isolated & capped at max_buckets)
      - global (pinned tier, exempt from LRU eviction)
    """

    def __init__(self, max_buckets: int = 10000, default_window_seconds: float = 60.0):
        self._max_buckets = max(10, max_buckets)
        self._default_window = default_window_seconds
        self._lock = threading.Lock()
        self._global_buckets: Dict[str, Tuple[Deque[float], float]] = {}
        self._tenant_buckets: "OrderedDict[str, Tuple[Deque[float], float]]" = OrderedDict()
        self._business_buckets: "OrderedDict[str, Tuple[Deque[float], float]]" = OrderedDict()
        self._ip_buckets: "OrderedDict[str, Tuple[Deque[float], float]]" = OrderedDict()
        self._session_buckets: "OrderedDict[str, Tuple[Deque[float], float]]" = OrderedDict()
        self._ops_since_cleanup = 0

    @property
    def worker_scope(self) -> str:
        return "process_local"

    def _protected_stores(self) -> Tuple["OrderedDict[str, Tuple[Deque[float], float]]", ...]:
        return (self._tenant_buckets, self._business_buckets, self._ip_buckets)

    def bucket_count(self) -> int:
        with self._lock:
            return (
                len(self._global_buckets)
                + len(self._tenant_buckets)
                + len(self._business_buckets)
                + len(self._ip_buckets)
                + len(self._session_buckets)
            )

    def tier_counts(self) -> Dict[str, int]:
        with self._lock:
            protected_total = (
                len(self._tenant_buckets)
                + len(self._business_buckets)
                + len(self._ip_buckets)
            )
            return {
                "global": len(self._global_buckets),
                "tenant": len(self._tenant_buckets),
                "business": len(self._business_buckets),
                "ip": len(self._ip_buckets),
                "protected": protected_total,
                "session": len(self._session_buckets),
            }

    def clear(self) -> None:
        with self._lock:
            self._global_buckets.clear()
            for st in self._protected_stores():
                st.clear()
            self._session_buckets.clear()
            self._ops_since_cleanup = 0

    def _select_store(self, scope_name: str, key: str) -> Dict[str, Tuple[Deque[float], float]]:
        if scope_name == "global" or key.endswith(":global"):
            return self._global_buckets
        if scope_name == "session" or ":sess:" in key:
            return self._session_buckets
        if scope_name == "tenant" or ":tenant:" in key:
            return self._tenant_buckets
        if scope_name == "business" or ":biz:" in key:
            return self._business_buckets
        return self._ip_buckets

    def _cleanup_store_unlocked(
        self,
        store: Dict[str, Tuple[Deque[float], float]],
        now: float,
        max_len: Optional[int] = None,
    ) -> None:
        to_delete: List[str] = []
        for k, (dq, window) in store.items():
            cutoff = now - window
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if not dq:
                to_delete.append(k)
        for k in to_delete:
            store.pop(k, None)

        if max_len is not None and isinstance(store, OrderedDict) and len(store) > max_len:
            # Prefer evicting oldest 1-hit entries before evicting actively contested/rate-limited buckets.
            single_hit_keys = [k for k, (dq, _) in store.items() if len(dq) <= 1]
            for k in single_hit_keys:
                if len(store) <= max_len:
                    break
                store.pop(k, None)
            while len(store) > max_len:
                store.popitem(last=False)

    def _cleanup_expired_unlocked(self, now: float) -> None:
        self._cleanup_store_unlocked(self._global_buckets, now, max_len=None)
        for st in self._protected_stores():
            self._cleanup_store_unlocked(st, now, max_len=self._max_buckets)
        self._cleanup_store_unlocked(self._session_buckets, now, max_len=self._max_buckets)

    def check_layered(
        self,
        layers: List[Tuple[str, str, int, float]],
        custom_now: Optional[float] = None,
    ) -> Tuple[bool, Optional[str], int]:
        """
        Evaluates all configured layers atomically.
        Each item in `layers` is `(scope_name, bucket_key, max_requests, window_seconds)`.
        Returns `(allowed, tripped_scope, retry_after_seconds)`.
        """
        now = float(custom_now if custom_now is not None else time.time())
        with self._lock:
            self._ops_since_cleanup += 1
            if (
                self._ops_since_cleanup >= 64
                or len(self._session_buckets) >= self._max_buckets
                or any(len(st) >= self._max_buckets for st in self._protected_stores())
            ):
                self._cleanup_expired_unlocked(now)
                self._ops_since_cleanup = 0

            # Phase 1: Prune and check all layers
            for scope_name, key, limit, window in layers:
                if not key or limit <= 0:
                    continue
                store = self._select_store(scope_name, key)
                entry = store.get(key)
                if entry is not None:
                    dq, _ = entry
                    cutoff = now - window
                    while dq and dq[0] <= cutoff:
                        dq.popleft()
                    if isinstance(store, OrderedDict):
                        store.move_to_end(key)
                    if len(dq) >= limit:
                        oldest = dq[0]
                        retry_after = max(1, int((oldest + window) - now) + 1)
                        return False, scope_name, retry_after

            # Phase 2: All layers passed — record timestamp in every layer
            for scope_name, key, limit, window in layers:
                if not key or limit <= 0:
                    continue
                store = self._select_store(scope_name, key)
                entry = store.get(key)
                if entry is None:
                    dq = deque()
                    store[key] = (dq, window)
                else:
                    dq, _ = entry
                    store[key] = (dq, window)
                    if isinstance(store, OrderedDict):
                        store.move_to_end(key)
                dq.append(now)

            if len(self._session_buckets) > self._max_buckets:
                self._cleanup_store_unlocked(self._session_buckets, now, max_len=self._max_buckets)
            for st in self._protected_stores():
                if len(st) > self._max_buckets:
                    self._cleanup_store_unlocked(st, now, max_len=self._max_buckets)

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
