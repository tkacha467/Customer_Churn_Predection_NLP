"""Tenant-owner Forgot Password OTP recovery isolated in Valkey namespace vajra:tenant-auth:v1."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
import uuid
from typing import Optional

from fastapi import HTTPException
from redis.exceptions import WatchError

from backend.app.core.auth.activation import validate_client_password
from backend.app.core.auth.auth import hash_password
from backend.app.core.auth.login_rate_limit_store import get_redis_client, normalize_ip_address
from backend.app.core.auth.security_audit import record_auth_audit_event
from backend.app.core.auth.session_store import revoke_all_user_sessions
from backend.app.core.email_outbox import cancel_pending_by_type, dispatch_outbox_item, enqueue_email
from backend.app.core.email_templates import render_security_confirmation_email, render_tenant_otp_email

TENANT_AUTH_PREFIX = "vajra:tenant-auth:v1:password-reset:"
TTL_SECONDS = int(os.getenv("TENANT_OTP_TTL_SECONDS", "300"))
COOLDOWN_SECONDS = int(os.getenv("TENANT_OTP_COOLDOWN_SECONDS", "60"))
MAX_ATTEMPTS = 5
INVALID_MSG = "Invalid or expired recovery code."
GENERIC_REQUEST_MESSAGE = (
    "If the email address is registered with your business account, a password recovery code will be sent to your inbox. "
    "Please verify your registered email address or contact vajra.techworks@gmail.com for assistance."
)


def _otp_secret() -> bytes:
    raw = (os.getenv("VAJRA_TENANT_OTP_HMAC_SECRET", "").strip() or os.getenv("VAJRA_OTP_HMAC_SECRET", "").strip())
    return raw.encode("utf-8")


def _digest(secret: bytes, *fields: str) -> str:
    msg = json.dumps([TENANT_AUTH_PREFIX, *fields], separators=(",", ":")).encode("utf-8")
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()


async def _budget(client, key: str, limit: int, seconds: int) -> None:
    async with client.pipeline(transaction=True) as pipe:
        pipe.incr(key)
        pipe.expire(key, seconds, nx=True)
        pipe.ttl(key)
        count, _, remaining = await pipe.execute()
    if count > limit:
        raise HTTPException(429, "Too many requests. Try again later.", headers={"Retry-After": str(max(1, remaining))})


async def request_tenant_recovery(store, *, tenant_slug_or_id: str, email: str, ip: str) -> str:
    """
    Requests a tenant-scoped 6-digit OTP for an eligible registered account.
    Always returns the generic enumeration-safe message (or 429/503 on throttling/Valkey outage).
    """
    secret = _otp_secret()
    client = get_redis_client()
    if client is None or len(secret) < 32:
        raise HTTPException(503, "Password recovery is temporarily unavailable.")

    norm_email = (email or "").strip().lower()
    norm_tenant = (tenant_slug_or_id or "").strip().lower()
    ip_key = _digest(secret, "ip", normalize_ip_address(ip))
    tenant_key = _digest(secret, "tenant", norm_tenant)
    email_key = _digest(secret, "email", norm_tenant, norm_email)

    await _budget(client, TENANT_AUTH_PREFIX + "global", 200, 900)
    await _budget(client, TENANT_AUTH_PREFIX + "send:ip:" + ip_key, 10, 900)
    await _budget(client, TENANT_AUTH_PREFIX + "send:tenant:" + tenant_key, 20, 900)

    # Resolve tenant + eligible user without leaking existence
    with store._connect() as db:
        tenant_row = db.execute(
            "SELECT id, business_name, deleted_at FROM tenants WHERE lower(slug) = ? OR lower(id) = ?",
            (norm_tenant, norm_tenant),
        ).fetchone()
        user_row = None
        if tenant_row and tenant_row[2] is None:
            user_row = db.execute(
                """
                SELECT u.id, u.email, u.password_hash, u.is_active, u.is_platform_admin
                FROM users u
                JOIN tenant_memberships m ON m.user_id = u.id
                WHERE lower(u.email) = ? AND m.tenant_id = ?
                """,
                (norm_email, tenant_row[0]),
            ).fetchone()

    if not tenant_row or not user_row or user_row[3] != 1 or user_row[4] == 1:
        record_auth_audit_event(
            store,
            event_type="password_recovery_request",
            tenant_id=tenant_row[0] if tenant_row else norm_tenant,
            reason="recovery_request_ineligible_or_unknown",
            ip_address=ip,
        )
        return GENERIC_REQUEST_MESSAGE

    tenant_id, biz_name, _ = tenant_row
    user_id, reg_email, pw_hash, _, _ = user_row
    account_key = TENANT_AUTH_PREFIX + _digest(secret, "acct", tenant_id, user_id)
    lock_key = account_key + ":cooldown"

    if not await client.set(lock_key, "1", nx=True, ex=COOLDOWN_SECONDS):
        # Preserve anti-enumeration: still return generic message or 429 on rapid resend
        ttl = await client.ttl(lock_key)
        raise HTTPException(429, "Too many requests. Try again later.", headers={"Retry-After": str(max(1, ttl))})

    await _budget(client, account_key + ":send", 5, 3600)
    await _budget(client, TENANT_AUTH_PREFIX + "send:email:" + email_key, 5, 3600)
    await client.delete(account_key)

    otp = f"{secrets.randbelow(1_000_000):06d}"
    digest = _digest(secret, user_id, tenant_id, "tenant_password_reset", pw_hash, otp)

    subj, txt, htm = render_tenant_otp_email(business_name=biz_name, otp=otp, ttl_minutes=max(1, TTL_SECONDS // 60))
    with store._connect() as db:
        cancel_pending_by_type(
            db,
            recipient_email=reg_email,
            template_type="tenant_password_recovery_otp",
            tenant_id=tenant_id,
        )
        out = enqueue_email(
            db,
            idempotency_key=f"totp:{tenant_id}:{user_id}:{secrets.token_hex(8)}",
            recipient_email=reg_email,
            template_type="tenant_password_recovery_otp",
            subject=subj,
            body_text=txt,
            body_html=htm,
            tenant_id=tenant_id,
            user_id=user_id,
            sensitive_redacted=True,
            expires_at=time.time() + TTL_SECONDS,
        )
        db.commit()

    res = dispatch_outbox_item(store, out["id"])
    challenge_id = secrets.token_hex(16)
    if res.get("status") == "sent":
        await client.set(account_key, json.dumps([digest, MAX_ATTEMPTS, challenge_id]), ex=TTL_SECONDS)

    record_auth_audit_event(
        store,
        event_type="password_recovery_request",
        user_id=user_id,
        tenant_id=tenant_id,
        reason=f"otp_dispatched:{res.get('status', 'unknown')}",
        ip_address=ip,
    )
    return GENERIC_REQUEST_MESSAGE


async def _resolve_eligible_tenant_user(store, norm_tenant: str, norm_email: str):
    with store._connect() as db:
        tenant_row = db.execute(
            "SELECT id, business_name, deleted_at FROM tenants WHERE lower(slug) = ? OR lower(id) = ?",
            (norm_tenant, norm_tenant),
        ).fetchone()
        if not tenant_row or tenant_row[2] is not None:
            return None, None
        user_row = db.execute(
            """
            SELECT u.id, u.email, u.password_hash, u.is_active, u.is_platform_admin
            FROM users u
            JOIN tenant_memberships m ON m.user_id = u.id
            WHERE lower(u.email) = ? AND m.tenant_id = ?
            """,
            (norm_email, tenant_row[0]),
        ).fetchone()
        if not user_row or user_row[3] != 1 or user_row[4] == 1:
            return tenant_row, None
        return tenant_row, user_row


async def _consume_otp_challenge(client, store, *, tenant_id: str, user_id: str, pw_hash: str, otp: str, ip: str, secret: bytes) -> str:
    account_key = TENANT_AUTH_PREFIX + _digest(secret, "acct", tenant_id, user_id)
    await _budget(client, account_key + ":verify", 20, 900)
    candidate = _digest(secret, user_id, tenant_id, "tenant_password_reset", pw_hash, otp)

    for _ in range(MAX_ATTEMPTS + 1):
        try:
            async with client.pipeline(transaction=True) as pipe:
                await pipe.watch(account_key)
                raw = await pipe.get(account_key)
                if not raw:
                    record_auth_audit_event(
                        store,
                        event_type="otp_verification_failure",
                        user_id=user_id,
                        tenant_id=tenant_id,
                        reason="otp_missing_or_expired",
                        ip_address=ip,
                    )
                    raise HTTPException(400, INVALID_MSG)
                parsed = json.loads(raw)
                digest, remaining = parsed[0], parsed[1]
                challenge_id = parsed[2] if len(parsed) > 2 else ""
                if remaining <= 0:
                    record_auth_audit_event(
                        store,
                        event_type="otp_verification_failure",
                        user_id=user_id,
                        tenant_id=tenant_id,
                        reason="otp_attempts_exhausted",
                        ip_address=ip,
                    )
                    raise HTTPException(400, INVALID_MSG)
                valid = hmac.compare_digest(candidate, digest)
                pipe.multi()
                if valid or remaining == 1:
                    pipe.delete(account_key)
                else:
                    pipe.set(account_key, json.dumps([digest, remaining - 1, challenge_id]), keepttl=True, xx=True)
                committed = await pipe.execute()
                if not committed or not valid:
                    record_auth_audit_event(
                        store,
                        event_type="otp_verification_failure",
                        user_id=user_id,
                        tenant_id=tenant_id,
                        reason="otp_mismatch",
                        ip_address=ip,
                    )
                    raise HTTPException(400, INVALID_MSG)
                record_auth_audit_event(
                    store,
                    event_type="otp_verification_success",
                    user_id=user_id,
                    tenant_id=tenant_id,
                    reason="otp_verified",
                    ip_address=ip,
                )
                return challenge_id
        except WatchError:
            continue
    raise HTTPException(503, "Password recovery is temporarily unavailable.")


async def verify_tenant_recovery_otp(
    store,
    *,
    tenant_slug_or_id: str,
    email: str,
    otp: str,
    ip: str,
) -> str:
    """Verify 6-digit OTP and issue a short-lived, single-use reset authorization token."""
    if not otp or not otp.isdigit() or len(otp) != 6:
        raise HTTPException(422, "Enter a valid six-digit verification code.")

    secret = _otp_secret()
    client = get_redis_client()
    if client is None or len(secret) < 32:
        raise HTTPException(503, "Password recovery is temporarily unavailable.")

    norm_email = (email or "").strip().lower()
    norm_tenant = (tenant_slug_or_id or "").strip().lower()
    ip_key = _digest(secret, "ip", normalize_ip_address(ip))
    await _budget(client, TENANT_AUTH_PREFIX + "verify:ip:" + ip_key, 15, 900)

    tenant_row, user_row = await _resolve_eligible_tenant_user(store, norm_tenant, norm_email)
    if not tenant_row or not user_row:
        raise HTTPException(400, INVALID_MSG)

    tenant_id = tenant_row[0]
    user_id, _reg_email, pw_hash, _, _ = user_row
    challenge_id = await _consume_otp_challenge(
        client, store, tenant_id=tenant_id, user_id=user_id, pw_hash=pw_hash, otp=otp, ip=ip, secret=secret
    )

    raw_reset_token = secrets.token_urlsafe(32)
    reset_hash = _digest(secret, "reset_tok", raw_reset_token)
    reset_key = TENANT_AUTH_PREFIX + "rtok:" + reset_hash
    await client.set(
        reset_key,
        json.dumps({
            "scope": "tenant_password_reset",
            "tenant_id": tenant_id,
            "user_id": user_id,
            "pw_hash": pw_hash,
            "challenge_id": challenge_id,
        }),
        ex=TTL_SECONDS,
    )
    return raw_reset_token


async def reset_tenant_password_with_otp(
    store,
    *,
    tenant_slug_or_id: str,
    email: str,
    reset_token: str,
    new_password: str,
    ip: str,
) -> None:
    """Verifies single-use reset_token atomically, updates password, revokes sessions, and emails confirmation."""
    validate_client_password(new_password)
    if not reset_token or len(reset_token.strip()) < 16:
        raise HTTPException(422, "Valid reset authorization is required.")

    secret = _otp_secret()
    client = get_redis_client()
    if client is None or len(secret) < 32:
        raise HTTPException(503, "Password recovery is temporarily unavailable.")

    norm_email = (email or "").strip().lower()
    norm_tenant = (tenant_slug_or_id or "").strip().lower()
    ip_key = _digest(secret, "ip", normalize_ip_address(ip))
    await _budget(client, TENANT_AUTH_PREFIX + "verify:ip:" + ip_key, 15, 900)

    tenant_row, user_row = await _resolve_eligible_tenant_user(store, norm_tenant, norm_email)
    if not tenant_row or not user_row:
        raise HTTPException(400, INVALID_MSG)

    tenant_id, biz_name, _ = tenant_row
    user_id, reg_email, pw_hash, _, _ = user_row

    reset_hash = _digest(secret, "reset_tok", reset_token.strip())
    reset_key = TENANT_AUTH_PREFIX + "rtok:" + reset_hash
    raw_auth = await client.getdel(reset_key)
    if not raw_auth:
        raise HTTPException(400, INVALID_MSG)
    auth_data = json.loads(raw_auth)
    if (
        auth_data.get("scope") != "tenant_password_reset"
        or auth_data.get("tenant_id") != tenant_id
        or auth_data.get("user_id") != user_id
        or not hmac.compare_digest(auth_data.get("pw_hash", ""), pw_hash)
    ):
        raise HTTPException(400, INVALID_MSG)

    new_hash = hash_password(new_password, admin=False)
    now = time.time()
    outbox_id = None
    with store._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        cancel_pending_by_type(
            db,
            recipient_email=reg_email,
            template_type="tenant_password_recovery_otp",
            tenant_id=tenant_id,
        )
        db.execute(
            "UPDATE users SET password_hash = ?, account_activated_at = COALESCE(account_activated_at, ?), password_changed_at = ?, updated_at = ? WHERE id = ?",
            (new_hash, now, now, now, user_id),
        )
        db.execute(
            "UPDATE sessions SET revoked_at = ?, revocation_reason = 'password_reset' WHERE user_id = ? AND revoked_at IS NULL",
            (now, user_id),
        )
        db.execute(
            """
            INSERT INTO client_security_audit (id, tenant_id, user_id, actor_user_id, event_type, reason, ip_address, created_at)
            VALUES (?, ?, ?, ?, 'tenant_password_reset_otp', 'OTP password recovery completed', ?, ?)
            """,
            (f"aud_{uuid.uuid4().hex[:14]}", tenant_id, user_id, user_id, ip, now),
        )
        subj, txt, htm = render_security_confirmation_email(
            title="Password Successfully Reset",
            business_name=biz_name,
            detail="Your VAJRA business account password was reset and all previous sessions were signed out.",
        )
        out = enqueue_email(
            db,
            idempotency_key=f"trst_conf:{tenant_id}:{user_id}:{int(now * 1000)}",
            recipient_email=reg_email,
            template_type="tenant_password_reset_confirmation",
            subject=subj,
            body_text=txt,
            body_html=htm,
            tenant_id=tenant_id,
            user_id=user_id,
        )
        outbox_id = out["id"]
        db.commit()

    await revoke_all_user_sessions(store, user_id, reason="password_reset")
    record_auth_audit_event(
        store,
        event_type="password_reset",
        user_id=user_id,
        tenant_id=tenant_id,
        reason="tenant_password_reset_completed",
        ip_address=ip,
    )
    if outbox_id:
        dispatch_outbox_item(store, outbox_id)
