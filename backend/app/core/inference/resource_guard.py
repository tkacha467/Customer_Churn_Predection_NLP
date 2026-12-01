"""
Product A — CSTO AI Inference Resource Guard
Provides:
1. Bounded inference concurrency via dedicated ThreadPoolExecutor (slot held until task actually ends).
2. Bounded waiting queue (fail-fast HTTP 503 on queue saturation).
3. Actual caller deadlines via Future.result(timeout=...) AND pre-execution queue expiry skip
   so queued tasks whose caller already timed out do NOT initiate expensive model inference.
   (Note: Already-running C/PyTorch calls cannot be forcibly killed on timeout; the worker slot
   remains occupied until the active task returns, strictly bounding background concurrency.)
4. Bounded short-TTL duplicate inference cache with context-scoped keys.
5. Runtime telemetry counters (active_workers, queued_tasks, overload_rejections, timeouts,
   skipped_stale, cache_hits).
"""

from __future__ import annotations

import hashlib
import os
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from typing import Any, Callable, Dict, Optional, Tuple, TypeVar

T = TypeVar("T")


def _env_int(name: str, default: int) -> int:
    try:
        return max(1, int(os.getenv(name, str(default)).strip()))
    except Exception:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return max(0.1, float(os.getenv(name, str(default)).strip()))
    except Exception:
        return default


class InferenceOverloadError(RuntimeError):
    """Raised when concurrency + waiting queue capacity is saturated."""


class InferenceTimeoutError(TimeoutError):
    """Raised when inference exceeds the real execution deadline."""


class InferenceResourceGuard:
    """
    Coordinates bounded concurrency, bounded queuing, caller deadlines,
    and context-scoped deduplication across DistilBERT/RoBERTa validation and LLM synthesis.
    """

    def __init__(
        self,
        max_concurrency: Optional[int] = None,
        max_queue_depth: Optional[int] = None,
        execution_timeout_seconds: Optional[float] = None,
        max_cache_entries: int = 512,
    ):
        self.max_concurrency = max_concurrency or _env_int("CSTO_INFERENCE_MAX_CONCURRENCY", 4)
        self.max_queue_depth = max_queue_depth or _env_int("CSTO_INFERENCE_MAX_QUEUE_DEPTH", 16)
        self.execution_timeout = execution_timeout_seconds or _env_float("CSTO_INFERENCE_TIMEOUT_SECONDS", 8.0)
        self.max_in_flight = self.max_concurrency + self.max_queue_depth
        self._max_cache_entries = max(32, max_cache_entries)

        self._executor: Optional[ThreadPoolExecutor] = ThreadPoolExecutor(
            max_workers=self.max_concurrency,
            thread_name_prefix="csto-inference",
        )
        self._state_lock = threading.Lock()
        self._in_flight_count = 0
        self._active_count = 0
        self._total_executed = 0
        self._total_overloads = 0
        self._total_timeouts = 0
        self._total_skipped_stale = 0
        self._total_cache_hits = 0
        self._cache: "OrderedDict[str, Tuple[float, Any]]" = OrderedDict()

    def _get_executor(self) -> ThreadPoolExecutor:
        """Returns active executor, lazily recreating after TestClient lifespan shutdowns."""
        with self._state_lock:
            if self._executor is None or getattr(self._executor, "_shutdown", False):
                self._executor = ThreadPoolExecutor(
                    max_workers=self.max_concurrency,
                    thread_name_prefix="csto-inference",
                )
            return self._executor

    def get_metrics(self) -> Dict[str, Any]:
        with self._state_lock:
            return {
                "max_concurrency": self.max_concurrency,
                "max_queue_depth": self.max_queue_depth,
                "execution_timeout_seconds": self.execution_timeout,
                "in_flight": self._in_flight_count,
                "active_workers": self._active_count,
                "queued": max(0, self._in_flight_count - self._active_count),
                "total_executed": self._total_executed,
                "total_overloads": self._total_overloads,
                "total_timeouts": self._total_timeouts,
                "total_skipped_stale": self._total_skipped_stale,
                "total_cache_hits": self._total_cache_hits,
                "cache_size": len(self._cache),
            }

    def clear_cache(self) -> None:
        with self._state_lock:
            self._cache.clear()

    def _cache_get(self, cache_key: str) -> Tuple[bool, Any]:
        now = time.time()
        with self._state_lock:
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
        with self._state_lock:
            self._cache[cache_key] = (now + ttl_seconds, value)
            self._cache.move_to_end(cache_key)
            while len(self._cache) > self._max_cache_entries:
                self._cache.popitem(last=False)

    @staticmethod
    def make_cache_key(prefix: str, *parts: Any) -> str:
        raw = "|".join(str(p) for p in parts)
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]
        return f"{prefix}:{digest}"

    def run_guarded(
        self,
        fn: Callable[..., T],
        *args: Any,
        cache_key: Optional[str] = None,
        cache_ttl_seconds: float = 0.0,
        timeout_seconds: Optional[float] = None,
        **kwargs: Any,
    ) -> T:
        """
        Executes `fn(*args, **kwargs)` inside the bounded inference executor.
        - Returns cached result immediately if `cache_key` hits within `cache_ttl_seconds`.
        - Fails fast with InferenceOverloadError if in-flight >= max_concurrency + max_queue_depth.
        - Skips starting `fn` if caller deadline expires while waiting in queue.
        - Slot remains occupied until the worker actually finishes executing.
        """
        if cache_key and cache_ttl_seconds > 0:
            hit, cached_val = self._cache_get(cache_key)
            if hit:
                return cached_val

        with self._state_lock:
            if self._in_flight_count >= self.max_in_flight:
                self._total_overloads += 1
                raise InferenceOverloadError(
                    "AI inference capacity is currently full. Please retry shortly."
                )
            self._in_flight_count += 1

        deadline = timeout_seconds if timeout_seconds is not None else self.execution_timeout
        monotonic_deadline = time.monotonic() + deadline
        aborted_event = threading.Event()

        def _worker() -> T:
            if aborted_event.is_set() or time.monotonic() >= monotonic_deadline:
                with self._state_lock:
                    self._total_skipped_stale += 1
                    self._in_flight_count = max(0, self._in_flight_count - 1)
                raise InferenceTimeoutError(
                    "Queued inference request expired before execution started."
                )

            with self._state_lock:
                self._active_count += 1
            try:
                result = fn(*args, **kwargs)
                with self._state_lock:
                    self._total_executed += 1
                return result
            finally:
                with self._state_lock:
                    self._active_count = max(0, self._active_count - 1)
                    self._in_flight_count = max(0, self._in_flight_count - 1)

        try:
            future = self._get_executor().submit(_worker)
        except Exception:
            with self._state_lock:
                self._in_flight_count = max(0, self._in_flight_count - 1)
            raise

        try:
            result = future.result(timeout=deadline)
        except FuturesTimeoutError as exc:
            aborted_event.set()
            with self._state_lock:
                self._total_timeouts += 1
            if future.cancel():
                # Future never started in executor; release its in-flight reservation safely
                with self._state_lock:
                    self._total_skipped_stale += 1
                    self._in_flight_count = max(0, self._in_flight_count - 1)
            raise InferenceTimeoutError(
                f"Inference exceeded execution deadline of {deadline:.1f}s."
            ) from exc

        if cache_key and cache_ttl_seconds > 0:
            self._cache_set(cache_key, result, cache_ttl_seconds)

        return result

    def shutdown(self, wait: bool = False) -> None:
        with self._state_lock:
            ex = self._executor
            self._executor = None
        if ex is not None:
            ex.shutdown(wait=wait)


inference_guard = InferenceResourceGuard()
