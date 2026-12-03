"""
Product A — AQRM Bounded Tenant-Aware Inference Scheduler.

Provides the single authoritative admission, fair round-robin tenant scheduling,
bounded queue waiting, cooperative cancellation, session-expiry enforcement,
and prompt terminal-record cleanup for heavy AI inference operations.
"""

from __future__ import annotations

import threading
import time
import uuid
from collections import OrderedDict, deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple


class OperationState(str, Enum):
    RECEIVED = "RECEIVED"
    VALIDATED = "VALIDATED"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"
    TIMED_OUT = "TIMED_OUT"
    REJECTED = "REJECTED"


class InferenceOverloadError(RuntimeError):
    """Raised when concurrency, queue capacity, or critical pressure rejects admission."""

    def __init__(self, message: str, error_code: str = "INFERENCE_OVERLOADED", retry_after: int = 5):
        super().__init__(message)
        self.error_code = error_code
        self.retry_after = retry_after


class InferenceTimeoutError(TimeoutError):
    """Raised when queue wait or execution exceeds the request deadline."""

    def __init__(self, message: str, error_code: str = "INFERENCE_OVERLOADED"):
        super().__init__(message)
        self.error_code = error_code


class SessionExpiredWhileQueuedError(RuntimeError):
    """Raised when a customer CSTO session expires prior to or during queue waiting."""

    def __init__(self, message: str = "Customer session has expired."):
        super().__init__(message)
        self.error_code = "CUSTOMER_SESSION_EXPIRED"


@dataclass
class InferenceOperationRecord:
    """
    Bounded internal operation metadata.
    Never stores raw customer tokens or unnecessary sensitive review payloads.
    """

    operation_id: str
    tenant_id: str
    business_id: str
    session_jti: Optional[str]
    operation_type: str
    created_at_epoch: float
    queued_at_monotonic: Optional[float]
    deadline_monotonic: float
    session_expires_at: Optional[float]
    dedup_key: Optional[str]
    fn: Callable[..., Any]
    args: Tuple[Any, ...]
    kwargs: Dict[str, Any]
    cache_ttl_seconds: float = 0.0
    fallback_fn: Optional[Callable[[], Any]] = None
    migrated_to_fallback: bool = False

    state: OperationState = OperationState.RECEIVED
    cancelled_event: threading.Event = field(default_factory=threading.Event)
    done_event: threading.Event = field(default_factory=threading.Event)
    active_waiters: int = 1
    waiter_expiries: Dict[str, Optional[float]] = field(default_factory=dict)
    waiter_disconnects: Dict[str, Optional[Callable[[], bool]]] = field(default_factory=dict)
    result: Any = None
    error: Optional[BaseException] = None
    started_at_monotonic: Optional[float] = None
    completed_at_monotonic: Optional[float] = None

    def register_waiter(
        self,
        waiter_id: str,
        session_expires_at: Optional[float],
        is_disconnected: Optional[Callable[[], bool]] = None,
    ) -> None:
        self.waiter_expiries[waiter_id] = session_expires_at
        if is_disconnected is not None:
            self.waiter_disconnects[waiter_id] = is_disconnected
        self.active_waiters = max(self.active_waiters, len(self.waiter_expiries))

    def remove_waiter(self, waiter_id: str) -> int:
        if waiter_id in self.waiter_expiries:
            self.waiter_expiries.pop(waiter_id, None)
            self.waiter_disconnects.pop(waiter_id, None)
            self.active_waiters = len(self.waiter_expiries)
        else:
            self.active_waiters = max(0, self.active_waiters - 1)
        return self.active_waiters

    def are_all_waiters_disconnected(self) -> bool:
        if not self.waiter_expiries or len(self.waiter_disconnects) < len(self.waiter_expiries):
            return False
        for wid in self.waiter_expiries:
            fn = self.waiter_disconnects.get(wid)
            if fn is None:
                return False
            try:
                if not fn():
                    return False
            except Exception:
                return False
        return True

    def is_session_expired(self, now_epoch: Optional[float] = None) -> bool:
        now_ep = now_epoch if now_epoch is not None else time.time()
        if self.waiter_expiries:
            # Stay alive as long as ANY active consumer remains valid (not expired).
            return all(exp is not None and now_ep >= exp for exp in self.waiter_expiries.values())
        if self.session_expires_at is None:
            return False
        return now_ep >= self.session_expires_at

    def is_timed_out(self, now_mono: Optional[float] = None) -> bool:
        return (now_mono if now_mono is not None else time.monotonic()) >= self.deadline_monotonic


class TenantFairQueue:
    """
    FIFO-per-tenant, round-robin-across-tenants bounded queue with atomic
    per-session pending limits and prompt terminal cleanup.
    All public methods assume caller holds the scheduler's lock.
    """

    def __init__(self, max_total_depth: int, max_tenant_depth: int, max_session_pending: int):
        self.max_total_depth = max(1, max_total_depth)
        self.max_tenant_depth = max(1, min(max_tenant_depth, max_total_depth))
        self.max_session_pending = max(1, max_session_pending)

        self._queues: "OrderedDict[str, Deque[InferenceOperationRecord]]" = OrderedDict()
        self._rr_order: Deque[str] = deque()
        self._total_queued = 0
        self._session_pending: Dict[str, int] = {}

    @property
    def total_queued(self) -> int:
        return self._total_queued

    def tenant_depths(self) -> Dict[str, int]:
        return {tid: len(q) for tid, q in self._queues.items() if q}

    def oldest_queued_age_seconds(self, now_mono: float) -> float:
        oldest: Optional[float] = None
        for q in self._queues.values():
            if q:
                ts = q[0].queued_at_monotonic or now_mono
                if oldest is None or ts < oldest:
                    oldest = ts
        return max(0.0, now_mono - oldest) if oldest is not None else 0.0

    def session_pending_count(self, session_jti: Optional[str]) -> int:
        if not session_jti:
            return 0
        return self._session_pending.get(session_jti, 0)

    def increment_session_pending(self, session_jti: Optional[str]) -> None:
        if session_jti:
            self._session_pending[session_jti] = self._session_pending.get(session_jti, 0) + 1

    def decrement_session_pending(self, session_jti: Optional[str]) -> None:
        if not session_jti:
            return
        cur = self._session_pending.get(session_jti, 0)
        if cur <= 1:
            self._session_pending.pop(session_jti, None)
        else:
            self._session_pending[session_jti] = cur - 1

    def can_admit_session(self, session_jti: Optional[str]) -> bool:
        if not session_jti:
            return True
        return self._session_pending.get(session_jti, 0) < self.max_session_pending

    def enqueue(self, op: InferenceOperationRecord, now_mono: float) -> None:
        if self._total_queued >= self.max_total_depth:
            op.state = OperationState.REJECTED
            raise InferenceOverloadError(
                "AI inference capacity is currently full. Please retry shortly.",
                error_code="QUEUE_CAPACITY_REACHED",
            )
        tq = self._queues.get(op.tenant_id)
        if tq is not None and len(tq) >= self.max_tenant_depth:
            op.state = OperationState.REJECTED
            raise InferenceOverloadError(
                "High review demand right now. Please try again in a moment.",
                error_code="QUEUE_CAPACITY_REACHED",
            )
        if tq is None:
            tq = deque()
            self._queues[op.tenant_id] = tq
            self._rr_order.append(op.tenant_id)
        op.state = OperationState.QUEUED
        op.queued_at_monotonic = now_mono
        tq.append(op)
        self._total_queued += 1

    def remove(self, op: InferenceOperationRecord) -> bool:
        tq = self._queues.get(op.tenant_id)
        if not tq:
            return False
        try:
            tq.remove(op)
        except ValueError:
            return False
        self._total_queued = max(0, self._total_queued - 1)
        if not tq:
            self._queues.pop(op.tenant_id, None)
        return True

    def sweep_stale(
        self,
        now_mono: float,
        now_epoch: float,
        cancel_all_reason: Optional[Tuple[OperationState, BaseException]] = None,
    ) -> List[Tuple[InferenceOperationRecord, OperationState, BaseException]]:
        """
        Removes expired, timed-out, or cancelled queued operations without running inference.
        """
        swept: List[Tuple[InferenceOperationRecord, OperationState, BaseException]] = []
        empty_tenants: List[str] = []

        for tid, tq in list(self._queues.items()):
            kept: Deque[InferenceOperationRecord] = deque()
            for op in tq:
                if cancel_all_reason is not None:
                    st, err = cancel_all_reason
                    swept.append((op, st, err))
                    self._total_queued = max(0, self._total_queued - 1)
                elif op.cancelled_event.is_set() or op.active_waiters <= 0:
                    swept.append((op, OperationState.CANCELLED, InferenceTimeoutError("Request cancelled while waiting.", error_code="CANCELLED")))
                    self._total_queued = max(0, self._total_queued - 1)
                elif op.is_session_expired(now_epoch):
                    swept.append((op, OperationState.EXPIRED, SessionExpiredWhileQueuedError()))
                    self._total_queued = max(0, self._total_queued - 1)
                elif op.is_timed_out(now_mono):
                    swept.append((op, OperationState.TIMED_OUT, InferenceTimeoutError("Inference request timed out waiting in queue.", error_code="QUEUE_WAIT_TIMEOUT")))
                    self._total_queued = max(0, self._total_queued - 1)
                else:
                    kept.append(op)
            if kept:
                self._queues[tid] = kept
            else:
                empty_tenants.append(tid)

        for tid in empty_tenants:
            self._queues.pop(tid, None)

        return swept

    def pop_next_round_robin(self) -> Optional[InferenceOperationRecord]:
        """Pops one operation using strict FIFO within each tenant and round-robin across tenants."""
        checked = 0
        total_tenants = len(self._rr_order)
        while self._rr_order and checked < total_tenants:
            tid = self._rr_order.popleft()
            checked += 1
            tq = self._queues.get(tid)
            if not tq:
                self._queues.pop(tid, None)
                continue
            op = tq.popleft()
            self._total_queued = max(0, self._total_queued - 1)
            if tq:
                self._rr_order.append(tid)
            else:
                self._queues.pop(tid, None)
            return op
        return None

    def pop_eligible_fallback_ops(self) -> List[InferenceOperationRecord]:
        """Atomically pops all queued operations that define a lightweight AHRE fallback function."""
        eligible: List[InferenceOperationRecord] = []
        for tid in list(self._queues.keys()):
            tq = self._queues.get(tid)
            if not tq:
                self._queues.pop(tid, None)
                continue
            kept: Deque[InferenceOperationRecord] = deque()
            while tq:
                op = tq.popleft()
                if op.fallback_fn is not None and op.state == OperationState.QUEUED:
                    self._total_queued = max(0, self._total_queued - 1)
                    eligible.append(op)
                else:
                    kept.append(op)
            if kept:
                self._queues[tid] = kept
            else:
                self._queues.pop(tid, None)
                try:
                    self._rr_order.remove(tid)
                except ValueError:
                    pass
        return eligible

    def clear(self) -> List[InferenceOperationRecord]:
        removed: List[InferenceOperationRecord] = []
        for tq in self._queues.values():
            removed.extend(tq)
        self._queues.clear()
        self._rr_order.clear()
        self._total_queued = 0
        self._session_pending.clear()
        return removed


def create_operation_record(
    *,
    fn: Callable[..., Any],
    args: Tuple[Any, ...],
    kwargs: Dict[str, Any],
    tenant_id: str,
    business_id: str,
    session_jti: Optional[str],
    operation_type: str,
    deadline_monotonic: float,
    session_expires_at: Optional[float],
    dedup_key: Optional[str],
    cache_ttl_seconds: float,
    fallback_fn: Optional[Callable[[], Any]] = None,
) -> InferenceOperationRecord:
    return InferenceOperationRecord(
        operation_id=uuid.uuid4().hex[:16],
        tenant_id=tenant_id or "__default__",
        business_id=business_id or tenant_id or "__default__",
        session_jti=session_jti,
        operation_type=operation_type or "inference",
        created_at_epoch=time.time(),
        queued_at_monotonic=None,
        deadline_monotonic=deadline_monotonic,
        session_expires_at=session_expires_at,
        dedup_key=dedup_key,
        fn=fn,
        args=args,
        kwargs=kwargs,
        cache_ttl_seconds=cache_ttl_seconds,
        fallback_fn=fallback_fn,
        state=OperationState.VALIDATED,
    )
