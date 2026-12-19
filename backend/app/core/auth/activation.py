"""Single-use cryptographic activation and email-change invitations."""

from __future__ import annotations

import hashlib
import os
import secrets
import time
import uuid
from typing import Any, Dict, Optional

from fastapi import HTTPException

from backend.app.core.auth.auth import hash_password
from backend.app.core.email_outbox import enqueue_email
from backend.app.core.email_templates import render_security_confirmation_email

ACTIVATION_TTL_SECONDS = int(os.getenv("CLIENT_ACTIVATION_TTL_SECONDS", "86400"))

BREACHED_PASSWORDS = {
    "password1234",
    "123456789012",
    "qwertyuiopas",
    "vajra1234567",
    "admin1234567",
    "welcome12345",
}


def validate_client_password(password: str) -> str:
    if not isinstance(password, str):
        raise HTTPException(422, "Password must be a string.")
    trimmed = password.strip()
    if len(trimmed) < 12 or len(password) > 256:
        raise HTTPException(422, "Password must be 12 to 256 characters.")
    if trimmed.lower() in BREACHED_PASSWORDS or len(set(trimmed)) < 4:
        raise HTTPException(422, "Choose a stronger password that is not commonly used.")
    return password


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_invitation_in_tx(
    db,
    *,
    user_id: str,
    tenant_id: str,
    purpose: str = "activation",
    target_email: str = "",
    ttl_seconds: Optional[int] = None,
) -> str:
    """Revokes prior unconsumed invitations for (user_id, tenant_id, purpose) and creates a new single-use token."""
    now = time.time()
    ttl = ttl_seconds or ACTIVATION_TTL_SECONDS
    db.execute(
        """
        UPDATE account_invitations
        SET revoked_at = ?
        WHERE user_id = ? AND tenant_id = ? AND purpose = ?
          AND consumed_at IS NULL AND revoked_at IS NULL
        """,
        (now, user_id, tenant_id, purpose),
    )
    raw_token = secrets.token_urlsafe(32)
    inv_id = f"inv_{uuid.uuid4().hex[:16]}"
    db.execute(
        """
        INSERT INTO account_invitations (
            id, user_id, tenant_id, purpose, token_hash, target_email, expires_at, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (inv_id, user_id, tenant_id, purpose, _hash_token(raw_token), target_email.strip().lower(), now + ttl, now),
    )
    return raw_token


def consume_activation_token(
    store: Any,
    *,
    raw_token: str,
    new_password: str,
    expected_slug: Optional[str] = None,
    ip_address: str = "",
) -> Dict[str, Any]:
    """Atomically consumes a single-use activation token, sets password, and revokes old sessions."""
    validate_client_password(new_password)
    tok_hash = _hash_token((raw_token or "").strip())
    now = time.time()

    with store._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            """
            SELECT i.id, i.user_id, i.tenant_id, i.purpose, i.expires_at, i.consumed_at, i.revoked_at,
                   u.email, u.is_active, u.is_platform_admin, t.slug, t.business_name
            FROM account_invitations i
            JOIN users u ON u.id = i.user_id
            JOIN tenants t ON t.id = i.tenant_id
            WHERE i.token_hash = ?
            """,
            (tok_hash,),
        ).fetchone()
        if not row:
            raise HTTPException(400, "Invalid or expired activation link.")

        inv_id, user_id, tenant_id, purpose, expires_at, consumed_at, revoked_at, email, is_active, is_padmin, slug, biz_name = row
        if purpose != "activation" or consumed_at is not None or revoked_at is not None or expires_at <= now:
            raise HTTPException(400, "Invalid or expired activation link.")
        if is_active != 1 or is_padmin == 1:
            raise HTTPException(403, "Account is not eligible for client activation.")
        if expected_slug and expected_slug.strip().lower() not in ((slug or "").lower(), tenant_id.lower()):
            raise HTTPException(403, "Activation link does not match this business.")

        res = db.execute(
            """
            UPDATE account_invitations
            SET consumed_at = ?
            WHERE id = ? AND consumed_at IS NULL AND revoked_at IS NULL AND expires_at > ?
            """,
            (now, inv_id, now),
        )
        if res.rowcount != 1:
            raise HTTPException(400, "Invalid or expired activation link.")

        new_hash = hash_password(new_password, admin=False)
        db.execute(
            "UPDATE users SET password_hash = ?, account_activated_at = ?, password_changed_at = ?, updated_at = ? WHERE id = ?",
            (new_hash, now, now, now, user_id),
        )
        db.execute("UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL", (now, user_id))
        db.execute(
            """
            INSERT INTO client_security_audit (id, tenant_id, user_id, actor_user_id, event_type, reason, ip_address, created_at)
            VALUES (?, ?, ?, ?, 'account_activated', 'Single-use activation completed', ?, ?)
            """,
            (f"aud_{uuid.uuid4().hex[:14]}", tenant_id, user_id, user_id, ip_address, now),
        )
        subj, txt, htm = render_security_confirmation_email(
            title="Account Activated",
            business_name=biz_name,
            detail="Your VAJRA business owner account has been activated and your password has been set.",
        )
        enqueue_email(
            db,
            idempotency_key=f"act_conf:{inv_id}",
            recipient_email=email,
            template_type="account_activated_confirmation",
            subject=subj,
            body_text=txt,
            body_html=htm,
            tenant_id=tenant_id,
            user_id=user_id,
        )
        db.commit()

    return {"activated": True, "tenant_id": tenant_id, "slug": slug or tenant_id, "email": email}


def consume_email_change_token(store: Any, *, raw_token: str, ip_address: str = "") -> Dict[str, Any]:
    """Atomically verifies and applies a replacement registered email address."""
    tok_hash = _hash_token((raw_token or "").strip())
    now = time.time()
    with store._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            """
            SELECT i.id, i.user_id, i.tenant_id, i.purpose, i.target_email, i.expires_at, i.consumed_at, i.revoked_at,
                   u.email, t.business_name
            FROM account_invitations i
            JOIN users u ON u.id = i.user_id
            JOIN tenants t ON t.id = i.tenant_id
            WHERE i.token_hash = ?
            """,
            (tok_hash,),
        ).fetchone()
        if not row:
            raise HTTPException(400, "Invalid or expired email verification link.")

        inv_id, user_id, tenant_id, purpose, target_email, expires_at, consumed_at, revoked_at, old_email, biz_name = row
        if purpose != "email_change" or not target_email or consumed_at is not None or revoked_at is not None or expires_at <= now:
            raise HTTPException(400, "Invalid or expired email verification link.")

        conflict = db.execute("SELECT id FROM users WHERE lower(email) = ? AND id != ?", (target_email, user_id)).fetchone()
        if conflict:
            raise HTTPException(409, "Target email address is already registered.")

        res = db.execute(
            "UPDATE account_invitations SET consumed_at = ? WHERE id = ? AND consumed_at IS NULL AND revoked_at IS NULL AND expires_at > ?",
            (now, inv_id, now),
        )
        if res.rowcount != 1:
            raise HTTPException(400, "Invalid or expired email verification link.")

        db.execute("UPDATE users SET email = ?, updated_at = ? WHERE id = ?", (target_email, now, user_id))
        db.execute("UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL", (now, user_id))
        db.execute(
            """
            INSERT INTO client_security_audit (id, tenant_id, user_id, actor_user_id, event_type, reason, ip_address, created_at)
            VALUES (?, ?, ?, ?, 'registered_email_changed', 'Verified replacement email applied', ?, ?)
            """,
            (f"aud_{uuid.uuid4().hex[:14]}", tenant_id, user_id, user_id, ip_address, now),
        )
        subj, txt, htm = render_security_confirmation_email(
            title="Registered Email Address Updated",
            business_name=biz_name,
            detail=f"The registered business owner email was updated to {target_email}. All active sessions were revoked.",
        )
        enqueue_email(
            db,
            idempotency_key=f"email_chg_old:{inv_id}",
            recipient_email=old_email,
            template_type="email_changed_notice",
            subject=subj,
            body_text=txt,
            body_html=htm,
            tenant_id=tenant_id,
            user_id=user_id,
        )
        db.commit()
    return {"updated": True, "tenant_id": tenant_id, "new_email": target_email}
