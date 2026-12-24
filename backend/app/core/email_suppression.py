"""Application-level email suppression store and operational counters for SES bounce/complaint protection."""

from __future__ import annotations

import logging
import sqlite3
import threading
import time
from typing import Any, Dict, List, Optional

logger = logging.getLogger("backend.app.email_protection")

VALID_SUPPRESSION_REASONS = {"permanent_bounce", "complaint", "explicit_suppression"}
_SIMULATOR_DOMAIN = "simulator.amazonses.com"

_metrics_lock = threading.Lock()
_metrics: Dict[str, int] = {
    "suppressed_recipients": 0,
    "permanent_failures": 0,
    "transient_failures": 0,
    "configuration_failures": 0,
    "duplicate_sns_events": 0,
    "invalid_sns_signatures": 0,
    "processed_feedback_events": 0,
}


def increment_metric(name: str, delta: int = 1) -> None:
    """Thread-safe increment for sanitized operational counters."""
    with _metrics_lock:
        _metrics[name] = int(_metrics.get(name, 0)) + int(delta)


def get_email_protection_metrics() -> Dict[str, int]:
    """Return a snapshot of email protection operational counters."""
    with _metrics_lock:
        return dict(_metrics)


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def is_simulator_address(email: str) -> bool:
    """Exclude official AWS SES mailbox simulator addresses from persistent customer suppression."""
    norm = normalize_email(email)
    return norm.endswith(f"@{_SIMULATOR_DOMAIN}")


def is_email_suppressed(db: sqlite3.Connection, email: str) -> Optional[Dict[str, Any]]:
    """Return active suppression record if recipient is currently suppressed, else None."""
    norm = normalize_email(email)
    if not norm or is_simulator_address(norm):
        return None
    row = db.execute(
        """
        SELECT email, reason, provider, event_reference, suppressed_at
        FROM email_suppressions
        WHERE email = ? AND removed_at IS NULL
        """,
        (norm,),
    ).fetchone()
    if not row:
        return None
    return {
        "email": row[0],
        "reason": row[1],
        "provider": row[2],
        "event_reference": row[3],
        "suppressed_at": row[4],
    }


def record_email_suppression(
    db: sqlite3.Connection,
    *,
    email: str,
    reason: str,
    provider: str = "ses",
    event_reference: str = "",
) -> Dict[str, Any]:
    """Idempotently suppress a recipient for permanent bounce or complaint (skipping simulator addresses)."""
    norm = normalize_email(email)
    if not norm or "@" not in norm:
        return {"suppressed": False, "skipped": "invalid_email"}
    if is_simulator_address(norm):
        logger.info("Skipping persistent suppression for SES simulator address")
        return {"suppressed": False, "skipped": "simulator_address"}

    norm_reason = reason if reason in VALID_SUPPRESSION_REASONS else "permanent_bounce"
    now = time.time()
    existing = db.execute(
        "SELECT removed_at FROM email_suppressions WHERE email = ?",
        (norm,),
    ).fetchone()
    if existing is None:
        db.execute(
            """
            INSERT INTO email_suppressions (
                email, reason, provider, event_reference, suppressed_at,
                removed_at, removed_by, removal_reason, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, NULL, NULL, '', ?, ?)
            """,
            (norm, norm_reason, provider, str(event_reference or "")[:128], now, now, now),
        )
    else:
        db.execute(
            """
            UPDATE email_suppressions
            SET reason = ?, provider = ?, event_reference = ?,
                suppressed_at = ?, removed_at = NULL, removed_by = NULL, removal_reason = '', updated_at = ?
            WHERE email = ?
            """,
            (norm_reason, provider, str(event_reference or "")[:128], now, now, norm),
        )
    increment_metric("suppressed_recipients")
    logger.warning("Recipient suppressed reason=%s provider=%s ref=%s", norm_reason, provider, str(event_reference or "")[:64])
    return {"suppressed": True, "reason": norm_reason}


def remove_email_suppression(
    db: sqlite3.Connection,
    *,
    email: str,
    admin_user_id: str,
    removal_reason: str = "",
) -> bool:
    """Soft-remove an active suppression with operator audit metadata."""
    norm = normalize_email(email)
    if not norm:
        return False
    now = time.time()
    cur = db.execute(
        """
        UPDATE email_suppressions
        SET removed_at = ?, removed_by = ?, removal_reason = ?, updated_at = ?
        WHERE email = ? AND removed_at IS NULL
        """,
        (now, admin_user_id, str(removal_reason or "")[:256], now, norm),
    )
    return cur.rowcount > 0


def list_email_suppressions(
    db: sqlite3.Connection,
    *,
    active_only: bool = True,
    limit: int = 100,
) -> List[Dict[str, Any]]:
    """List suppression records for authorized platform administrators."""
    lim = max(1, min(int(limit), 500))
    where = "WHERE removed_at IS NULL" if active_only else ""
    rows = db.execute(
        f"""
        SELECT email, reason, provider, event_reference, suppressed_at, removed_at, removed_by, removal_reason
        FROM email_suppressions
        {where}
        ORDER BY suppressed_at DESC
        LIMIT ?
        """,
        (lim,),
    ).fetchall()
    return [
        {
            "email": r[0],
            "reason": r[1],
            "provider": r[2],
            "event_reference": r[3],
            "suppressed_at": r[4],
            "removed_at": r[5],
            "removed_by": r[6],
            "removal_reason": r[7],
        }
        for r in rows
    ]
