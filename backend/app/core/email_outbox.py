"""Durable SQLite transactional email outbox with bounded retries and sanitized logging."""

from __future__ import annotations

import logging
import sqlite3
import time
import uuid
from typing import Any, Dict, List, Optional

from backend.app.core.email_delivery import send_email

logger = logging.getLogger("backend.app.email_outbox")

MAX_ATTEMPTS = 3
BASE_BACKOFF_SECONDS = 30
REDACTED_MARKER = "[REDACTED_SENSITIVE_CONTENT]"


def enqueue_email(
    db: sqlite3.Connection,
    *,
    idempotency_key: str,
    recipient_email: str,
    template_type: str,
    subject: str,
    body_text: str,
    body_html: str,
    tenant_id: Optional[str] = None,
    user_id: Optional[str] = None,
    sensitive_redacted: bool = False,
) -> Dict[str, Any]:
    """Idempotently inserts an email into email_outbox within the caller's transaction."""
    existing = db.execute(
        "SELECT id, status, attempts, created_at FROM email_outbox WHERE idempotency_key = ?",
        (idempotency_key,),
    ).fetchone()
    if existing:
        return {
            "id": existing[0],
            "status": existing[1],
            "attempts": existing[2],
            "created_at": existing[3],
            "deduplicated": True,
        }

    now = time.time()
    outbox_id = f"mail_{uuid.uuid4().hex[:16]}"
    db.execute(
        """
        INSERT INTO email_outbox (
            id, idempotency_key, tenant_id, user_id, recipient_email,
            template_type, subject, body_text, body_html, sensitive_redacted,
            status, attempts, last_error, next_retry_at, sent_at, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', 0, '', ?, NULL, ?, ?)
        """,
        (
            outbox_id,
            idempotency_key,
            tenant_id,
            user_id,
            recipient_email.strip().lower(),
            template_type,
            subject,
            body_text,
            body_html,
            1 if sensitive_redacted else 0,
            now,
            now,
            now,
        ),
    )
    return {
        "id": outbox_id,
        "status": "pending",
        "attempts": 0,
        "created_at": now,
        "deduplicated": False,
    }


def dispatch_outbox_item(store: Any, outbox_id: str) -> Dict[str, Any]:
    """Attempts SMTP/SES delivery for one outbox item with bounded retries and body redaction."""
    with store._connect() as db:
        row = db.execute(
            """
            SELECT id, recipient_email, subject, body_text, sensitive_redacted, status, attempts
            FROM email_outbox WHERE id = ?
            """,
            (outbox_id,),
        ).fetchone()
    if not row:
        raise ValueError(f"Outbox item '{outbox_id}' not found.")

    item_id, recipient, subject, body_text, sensitive_redacted, status, attempts = row
    if status == "sent":
        return {"id": item_id, "status": "sent", "attempts": attempts}
    if body_text == REDACTED_MARKER:
        return {"id": item_id, "status": "failed", "attempts": attempts, "error": "Sensitive content redacted"}

    now = time.time()
    try:
        send_email(recipient=recipient, subject=subject, body=body_text)
        with store._connect() as db:
            db.execute(
                """
                UPDATE email_outbox
                SET status = 'sent',
                    attempts = attempts + 1,
                    last_error = '',
                    sent_at = ?,
                    updated_at = ?,
                    body_text = CASE WHEN sensitive_redacted = 1 THEN ? ELSE body_text END,
                    body_html = CASE WHEN sensitive_redacted = 1 THEN ? ELSE body_html END
                WHERE id = ?
                """,
                (now, now, REDACTED_MARKER, REDACTED_MARKER, item_id),
            )
            db.commit()
        return {"id": item_id, "status": "sent", "attempts": attempts + 1}
    except Exception:
        new_attempts = attempts + 1
        final_status = "failed" if new_attempts >= MAX_ATTEMPTS else "pending"
        next_retry = now + (BASE_BACKOFF_SECONDS * (2 ** attempts))
        with store._connect() as db:
            db.execute(
                """
                UPDATE email_outbox
                SET status = ?,
                    attempts = ?,
                    last_error = 'SMTP/Email delivery unavailable',
                    next_retry_at = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (final_status, new_attempts, next_retry, now, item_id),
            )
            db.commit()
        logger.warning("Email outbox delivery failed for id=%s attempts=%s", item_id, new_attempts)
        return {"id": item_id, "status": final_status, "attempts": new_attempts}


def process_pending_outbox(store: Any, limit: int = 20) -> List[Dict[str, Any]]:
    """Processes due pending outbox items."""
    now = time.time()
    with store._connect() as db:
        rows = db.execute(
            """
            SELECT id FROM email_outbox
            WHERE status = 'pending' AND (next_retry_at IS NULL OR next_retry_at <= ?)
            ORDER BY created_at ASC LIMIT ?
            """,
            (now, limit),
        ).fetchall()
    return [dispatch_outbox_item(store, r[0]) for r in rows]


def list_tenant_outbox(store: Any, tenant_id: str, limit: int = 25) -> List[Dict[str, Any]]:
    """Returns sanitized email delivery history for a tenant (never returns sensitive bodies)."""
    with store._connect() as db:
        rows = db.execute(
            """
            SELECT id, template_type, recipient_email, subject, status, attempts, last_error, sent_at, created_at
            FROM email_outbox
            WHERE tenant_id = ?
            ORDER BY created_at DESC LIMIT ?
            """,
            (tenant_id, limit),
        ).fetchall()
    return [
        {
            "id": r[0],
            "template_type": r[1],
            "recipient_email": r[2],
            "subject": r[3],
            "status": r[4],
            "attempts": r[5],
            "last_error": r[6],
            "sent_at": r[7],
            "created_at": r[8],
        }
        for r in rows
    ]
