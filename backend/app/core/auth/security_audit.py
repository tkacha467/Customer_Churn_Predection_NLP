"""Structured security audit logging for authentication, session lifecycle, and recovery."""

from __future__ import annotations

import logging
import time
import uuid
from typing import Any, Dict, Optional

from fastapi import Request

logger = logging.getLogger("vajra.auth.audit")

ALLOWED_AUDIT_EVENTS = frozenset({
    "login_success",
    "login_failed",
    "manual_logout",
    "inactivity_expiration",
    "absolute_session_expiration",
    "session_revocation",
    "password_recovery_request",
    "otp_verification_success",
    "otp_verification_failure",
    "password_reset",
    "password_change",
    "refresh_token_reuse_detected",
    "unauthorized_access_attempt",
})

_SENSITIVE_KEYS = frozenset({
    "password", "new_password", "current_password", "otp", "code",
    "token", "access_token", "refresh_token", "reset_token", "cookie", "authorization",
})


def _sanitize_metadata(metadata: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not metadata:
        return {}
    clean: Dict[str, Any] = {}
    for k, v in metadata.items():
        if str(k).lower() in _SENSITIVE_KEYS:
            continue
        clean[str(k)] = v
    return clean


def record_auth_audit_event(
    store,
    *,
    event_type: str,
    user_id: Optional[str] = None,
    tenant_id: Optional[str] = None,
    actor_user_id: Optional[str] = None,
    reason: str = "",
    ip_address: str = "",
    user_agent: str = "",
    request: Optional[Request] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    """Persist a non-sensitive authentication/session audit event to SQLite and structured logger."""
    if event_type not in ALLOWED_AUDIT_EVENTS:
        event_type = "unauthorized_access_attempt"

    if request is not None:
        if not ip_address and request.client:
            ip_address = request.client.host or ""
        if not user_agent:
            user_agent = (request.headers.get("user-agent") or "")[:200]

    now = time.time()
    safe_meta = _sanitize_metadata(metadata)
    logger.info(
        "auth_audit event=%s user_id=%s tenant_id=%s ip=%s reason=%s meta=%s",
        event_type,
        user_id or "",
        tenant_id or "",
        ip_address or "",
        reason or "",
        safe_meta,
    )

    if store is None:
        return

    try:
        with store._connect() as db:
            db.execute(
                """
                INSERT INTO client_security_audit (
                    id, tenant_id, user_id, actor_user_id, event_type, reason, ip_address, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"aud_{uuid.uuid4().hex[:14]}",
                    tenant_id or "platform",
                    user_id,
                    actor_user_id or user_id,
                    event_type,
                    (reason or "")[:300],
                    (ip_address or "")[:100],
                    now,
                ),
            )
            db.commit()
    except Exception:
        # Never crash an auth flow on audit write error, but keep structured log above.
        pass
