"""Durable SQLite transactional email outbox with authenticated encryption at rest and async worker."""

from __future__ import annotations

import asyncio
import base64
import logging
import os
import secrets
import sqlite3
import time
import uuid
from typing import Any, Dict, List, Optional

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from starlette.concurrency import run_in_threadpool

from backend.app.core.email_delivery import send_email

logger = logging.getLogger("backend.app.email_outbox")

MAX_ATTEMPTS = 3
BASE_BACKOFF_SECONDS = 30
STALE_PROCESSING_SECONDS = 120
REDACTED_MARKER = "[REDACTED_SENSITIVE_CONTENT]"
ENC_PREFIX = "ENC:v2:"

_worker_task: Optional[asyncio.Task] = None
_worker_stop_event: Optional[asyncio.Event] = None
_EPHEMERAL_TEST_KEY: Optional[bytes] = None


def _outbox_aes_key() -> bytes:
    """Derives an independent 256-bit AES-GCM key from VAJRA_OUTBOX_ENCRYPTION_KEY."""
    global _EPHEMERAL_TEST_KEY
    raw_secret = os.getenv("VAJRA_OUTBOX_ENCRYPTION_KEY", "").strip()
    env_mode = os.getenv("ENVIRONMENT", "development").strip().lower()
    if not raw_secret:
        if env_mode in ("production", "staging"):
            raise RuntimeError(
                f"VAJRA_OUTBOX_ENCRYPTION_KEY must be configured independently in '{env_mode}'."
            )
        if _EPHEMERAL_TEST_KEY is None:
            _EPHEMERAL_TEST_KEY = secrets.token_bytes(32)
        ikm = _EPHEMERAL_TEST_KEY
    else:
        if env_mode in ("production", "staging") and len(raw_secret) < 32:
            raise RuntimeError("VAJRA_OUTBOX_ENCRYPTION_KEY must be at least 32 characters.")
        ikm = raw_secret.encode("utf-8")

    return HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b"vajra-email-outbox-salt-v2",
        info=b"vajra:outbox:aesgcm:v2",
    ).derive(ikm)


def encrypt_sensitive_body(plaintext: str) -> str:
    key = _outbox_aes_key()
    nonce = secrets.token_bytes(12)
    ct = AESGCM(key).encrypt(nonce, (plaintext or "").encode("utf-8"), b"vajra:outbox:v2")
    return ENC_PREFIX + base64.urlsafe_b64encode(nonce + ct).decode("ascii")


def decrypt_sensitive_body(stored: str) -> str:
    if not stored.startswith(ENC_PREFIX):
        return stored
    key = _outbox_aes_key()
    blob = base64.urlsafe_b64decode(stored[len(ENC_PREFIX):].encode("ascii"))
    if len(blob) < 28:
        raise ValueError("Corrupted encrypted outbox payload")
    nonce, ct = blob[:12], blob[12:]
    return AESGCM(key).decrypt(nonce, ct, b"vajra:outbox:v2").decode("utf-8")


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
    expires_at: Optional[float] = None,
    invitation_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Idempotently inserts an email into email_outbox (encrypting sensitive bodies at rest)."""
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
    stored_text = encrypt_sensitive_body(body_text) if sensitive_redacted else body_text
    stored_html = encrypt_sensitive_body(body_html) if sensitive_redacted else body_html
    db.execute(
        """
        INSERT INTO email_outbox (
            id, idempotency_key, tenant_id, user_id, recipient_email,
            template_type, subject, body_text, body_html, sensitive_redacted,
            status, attempts, last_error, next_retry_at, expires_at, invitation_id,
            sent_at, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', 0, '', ?, ?, ?, NULL, ?, ?)
        """,
        (
            outbox_id,
            idempotency_key,
            tenant_id,
            user_id,
            recipient_email.strip().lower(),
            template_type,
            subject,
            stored_text,
            stored_html,
            1 if sensitive_redacted else 0,
            now,
            expires_at,
            invitation_id,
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


def _scrub_item(db: sqlite3.Connection, item_id: str, status: str, error: str, now: float) -> None:
    db.execute(
        """
        UPDATE email_outbox
        SET status = ?, last_error = ?, updated_at = ?,
            body_text = CASE WHEN sensitive_redacted = 1 THEN ? ELSE body_text END,
            body_html = CASE WHEN sensitive_redacted = 1 THEN ? ELSE body_html END
        WHERE id = ?
        """,
        (status, error, now, REDACTED_MARKER, REDACTED_MARKER, item_id),
    )


def dispatch_outbox_item(store: Any, outbox_id: str) -> Dict[str, Any]:
    """Atomically claims, validates expiry/revocation, decrypts, and dispatches one outbox item."""
    now = time.time()
    with store._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        claim = db.execute(
            """
            UPDATE email_outbox
            SET status = 'processing', updated_at = ?
            WHERE id = ? AND status = 'pending'
            """,
            (now, outbox_id),
        )
        if claim.rowcount != 1:
            row = db.execute("SELECT status, attempts FROM email_outbox WHERE id = ?", (outbox_id,)).fetchone()
            db.commit()
            if not row:
                raise ValueError(f"Outbox item '{outbox_id}' not found.")
            return {"id": outbox_id, "status": row[0], "attempts": row[1]}

        row = db.execute(
            """
            SELECT recipient_email, subject, body_text, sensitive_redacted, attempts, expires_at, invitation_id
            FROM email_outbox WHERE id = ?
            """,
            (outbox_id,),
        ).fetchone()
        recipient, subject, stored_text, sensitive_redacted, attempts, expires_at, invitation_id = row

        if expires_at is not None and expires_at <= now:
            _scrub_item(db, outbox_id, "failed", "Expired before delivery", now)
            db.commit()
            return {"id": outbox_id, "status": "failed", "attempts": attempts}

        if invitation_id:
            inv = db.execute(
                "SELECT expires_at, consumed_at, revoked_at FROM account_invitations WHERE id = ?",
                (invitation_id,),
            ).fetchone()
            if not inv or inv[1] is not None or inv[2] is not None or inv[0] <= now:
                _scrub_item(db, outbox_id, "failed", "Invitation expired or revoked", now)
                db.commit()
                return {"id": outbox_id, "status": "failed", "attempts": attempts}

        if stored_text == REDACTED_MARKER:
            _scrub_item(db, outbox_id, "failed", "Sensitive content redacted", now)
            db.commit()
            return {"id": outbox_id, "status": "failed", "attempts": attempts}

        db.commit()

    try:
        plain_text = decrypt_sensitive_body(stored_text) if sensitive_redacted else stored_text
        send_email(recipient=recipient, subject=subject, body=plain_text)
        sent_ts = time.time()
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
                (sent_ts, sent_ts, REDACTED_MARKER, REDACTED_MARKER, outbox_id),
            )
            db.commit()
        return {"id": outbox_id, "status": "sent", "attempts": attempts + 1}
    except Exception:
        fail_ts = time.time()
        new_attempts = attempts + 1
        final_status = "failed" if new_attempts >= MAX_ATTEMPTS else "pending"
        next_retry = fail_ts + (BASE_BACKOFF_SECONDS * (2 ** attempts))
        with store._connect() as db:
            if final_status == "failed":
                db.execute(
                    """
                    UPDATE email_outbox
                    SET status = 'failed', attempts = ?, last_error = 'SMTP/Email delivery unavailable',
                        next_retry_at = ?, updated_at = ?,
                        body_text = CASE WHEN sensitive_redacted = 1 THEN ? ELSE body_text END,
                        body_html = CASE WHEN sensitive_redacted = 1 THEN ? ELSE body_html END
                    WHERE id = ?
                    """,
                    (new_attempts, next_retry, fail_ts, REDACTED_MARKER, REDACTED_MARKER, outbox_id),
                )
            else:
                db.execute(
                    """
                    UPDATE email_outbox
                    SET status = 'pending', attempts = ?, last_error = 'SMTP/Email delivery unavailable',
                        next_retry_at = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (new_attempts, next_retry, fail_ts, outbox_id),
                )
            db.commit()
        logger.warning("Email outbox delivery failed for id=%s attempts=%s", outbox_id, new_attempts)
        return {"id": outbox_id, "status": final_status, "attempts": new_attempts}


def cancel_pending_by_type(
    db: sqlite3.Connection,
    *,
    recipient_email: str,
    template_type: str,
    tenant_id: Optional[str] = None,
) -> int:
    """Cancels and scrubs any pending/processing outbox rows of a given type (e.g. superseded OTPs)."""
    now = time.time()
    norm_email = recipient_email.strip().lower()
    if tenant_id is not None:
        cur = db.execute(
            """
            UPDATE email_outbox
            SET status = 'failed',
                last_error = 'Superseded or revoked before delivery',
                updated_at = ?,
                body_text = CASE WHEN sensitive_redacted = 1 THEN ? ELSE body_text END,
                body_html = CASE WHEN sensitive_redacted = 1 THEN ? ELSE body_html END
            WHERE recipient_email = ? AND template_type = ? AND tenant_id = ?
              AND status IN ('pending', 'processing')
            """,
            (now, REDACTED_MARKER, REDACTED_MARKER, norm_email, template_type, tenant_id),
        )
    else:
        cur = db.execute(
            """
            UPDATE email_outbox
            SET status = 'failed',
                last_error = 'Superseded or revoked before delivery',
                updated_at = ?,
                body_text = CASE WHEN sensitive_redacted = 1 THEN ? ELSE body_text END,
                body_html = CASE WHEN sensitive_redacted = 1 THEN ? ELSE body_html END
            WHERE recipient_email = ? AND template_type = ?
              AND status IN ('pending', 'processing')
            """,
            (now, REDACTED_MARKER, REDACTED_MARKER, norm_email, template_type),
        )
    return cur.rowcount


def process_pending_outbox(store: Any, limit: int = 20) -> List[Dict[str, Any]]:
    """Reclaims interrupted processing rows, processes due pending items, and scrubs expired items."""
    now = time.time()
    stale_cutoff = now - STALE_PROCESSING_SECONDS
    with store._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            """
            UPDATE email_outbox
            SET status = 'failed',
                last_error = 'Interrupted worker; expired before recovery',
                updated_at = ?,
                body_text = CASE WHEN sensitive_redacted = 1 THEN ? ELSE body_text END,
                body_html = CASE WHEN sensitive_redacted = 1 THEN ? ELSE body_html END
            WHERE status = 'processing' AND updated_at < ?
              AND expires_at IS NOT NULL AND expires_at <= ?
            """,
            (now, REDACTED_MARKER, REDACTED_MARKER, stale_cutoff, now),
        )
        db.execute(
            """
            UPDATE email_outbox
            SET status = 'pending',
                last_error = 'Recovered after worker interruption',
                updated_at = ?
            WHERE status = 'processing' AND updated_at < ?
            """,
            (now, stale_cutoff),
        )
        db.commit()
        rows = db.execute(
            """
            SELECT id FROM email_outbox
            WHERE status = 'pending' AND (next_retry_at IS NULL OR next_retry_at <= ?)
            ORDER BY created_at ASC LIMIT ?
            """,
            (now, limit),
        ).fetchall()
    return [dispatch_outbox_item(store, r[0]) for r in rows]


def resend_non_sensitive_outbox_item(store: Any, tenant_id: str, outbox_id: str) -> Dict[str, Any]:
    """Re-queues a non-sensitive email for delivery (rejects redacted OTP/activation emails)."""
    now = time.time()
    with store._connect() as db:
        row = db.execute(
            "SELECT sensitive_redacted, body_text FROM email_outbox WHERE id = ? AND tenant_id = ?",
            (outbox_id, tenant_id),
        ).fetchone()
        if not row:
            raise ValueError("Email record not found.")
        if row[0] == 1 or row[1] == REDACTED_MARKER:
            raise PermissionError("Sensitive OTP/activation emails cannot be replayed; issue a new invitation or OTP.")
        db.execute(
            "UPDATE email_outbox SET status = 'pending', attempts = 0, next_retry_at = ?, updated_at = ? WHERE id = ?",
            (now, now, outbox_id),
        )
        db.commit()
    return dispatch_outbox_item(store, outbox_id)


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


async def _outbox_worker_loop(get_store_fn, stop_event: asyncio.Event) -> None:
    last_reminder_run = 0.0
    while not stop_event.is_set():
        try:
            store = get_store_fn()
            await run_in_threadpool(process_pending_outbox, store, 10)
            now = time.time()
            if now - last_reminder_run >= 3600:
                from backend.app.core.subscriptions import process_subscription_reminders
                await run_in_threadpool(process_subscription_reminders, store)
                await run_in_threadpool(process_pending_outbox, store, 20)
                last_reminder_run = now
        except Exception as exc:
            logger.warning("Email outbox worker cycle error: %s", exc)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=15.0)
        except asyncio.TimeoutError:
            pass


def start_outbox_worker(get_store_fn) -> None:
    global _worker_task, _worker_stop_event
    if _worker_task is not None and not _worker_task.done():
        return
    _worker_stop_event = asyncio.Event()
    _worker_task = asyncio.create_task(_outbox_worker_loop(get_store_fn, _worker_stop_event))
    logger.info("Transactional email outbox & subscription reminder worker started.")


async def stop_outbox_worker() -> None:
    global _worker_task, _worker_stop_event
    if _worker_stop_event is not None:
        _worker_stop_event.set()
    if _worker_task is not None:
        try:
            await asyncio.wait_for(_worker_task, timeout=3.0)
        except Exception:
            _worker_task.cancel()
        _worker_task = None
        _worker_stop_event = None
