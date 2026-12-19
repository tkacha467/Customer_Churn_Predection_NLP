"""Super Admin password recovery. Valkey is the sole challenge and budget store."""

import hashlib
import hmac
import json
import os
import secrets

from fastapi import HTTPException
from redis.exceptions import WatchError
from starlette.concurrency import run_in_threadpool

from backend.app.core.auth.admin_policy import SUPER_ADMIN_EMAIL, VAJRA_AUTH, is_super_admin
from backend.app.core.auth.auth import hash_password
from backend.app.core.auth.login_rate_limit_store import get_redis_client, normalize_ip_address
from backend.app.core.email_delivery import send_email

TTL = 300
COOLDOWN = 60
MAX_ATTEMPTS = 5
# Product C is a separate service. A request can never select its namespace.
PREFIX = VAJRA_AUTH + ":password-reset:"
INVALID = "Invalid or expired recovery code."


def _digest(secret: bytes, *fields: str) -> str:
    msg = json.dumps([PREFIX, *fields], separators=(",", ":")).encode()
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()


def _limited(seconds: int):
    raise HTTPException(429, "Too many requests. Try again later.",
                        headers={"Retry-After": str(max(1, seconds))})


async def _budget(client, key: str, limit: int, seconds: int) -> None:
    # One transaction per fixed window. Denied requests never extend the window.
    async with client.pipeline(transaction=True) as pipe:
        pipe.incr(key)
        pipe.expire(key, seconds, nx=True)
        pipe.ttl(key)
        count, _, remaining = await pipe.execute()
    if count > limit:
        _limited(remaining)


async def _prepare(store, ip: str, action: str):
    secret = os.getenv("VAJRA_OTP_HMAC_SECRET", "").strip().encode()
    client = get_redis_client()
    if client is None or len(secret) < 32:
        raise RuntimeError("Recovery unavailable")
    ip_key = _digest(secret, "ip", normalize_ip_address(ip))
    account = PREFIX + _digest(secret, "account", SUPER_ADMIN_EMAIL)
    await _budget(client, PREFIX + action + ":ip:" + ip_key, 5 if action == "send" else 10, 900)
    user = store.get_user_by_email(SUPER_ADMIN_EMAIL)
    if not user or not is_super_admin(user):
        raise RuntimeError("Recovery unavailable")
    return client, account, user, secret


async def issue_code(store, ip: str) -> str:
    client, account, user, secret = await _prepare(store, ip, "send")
    challenge = secrets.token_hex(16)
    lock = account + ":cooldown"
    if not await client.set(lock, challenge, nx=True, ex=COOLDOWN):
        _limited(await client.ttl(lock))
    await _budget(client, account + ":send", 5, 3600)
    await client.delete(account)
    code = f"{secrets.randbelow(1_000_000):06d}"
    digest = _digest(secret, user["id"], user["password_hash"], challenge, code)
    await run_in_threadpool(
        send_email, recipient=SUPER_ADMIN_EMAIL,
        subject="VAJRA Super Admin password reset",
        body=f"Your VAJRA password reset code is {code}. It expires in five minutes. "
             "Never share this code. If you did not request it, ignore this email.",
    )
    # Failed or delayed deliveries must never activate or replace a newer code.
    async with client.pipeline(transaction=True) as pipe:
        await pipe.watch(lock)
        if await pipe.get(lock) != challenge:
            raise RuntimeError("Delivery expired")
        pipe.multi()
        pipe.set(account, json.dumps([challenge, digest, MAX_ATTEMPTS]), ex=TTL)
        activated, = await pipe.execute()
        if not activated:
            raise RuntimeError("Challenge unavailable")
    return challenge


async def reset_with_code(store, ip: str, challenge: str, code: str, password: str) -> None:
    client, account, user, secret = await _prepare(store, ip, "verify")
    await _budget(client, account + ":verify", 20, 900)
    candidate = _digest(secret, user["id"], user["password_hash"], challenge, code)
    # WATCH covers concurrent verification, expiry and replacement, across workers.
    for _ in range(MAX_ATTEMPTS + 1):
        try:
            async with client.pipeline(transaction=True) as pipe:
                await pipe.watch(account)
                raw = await pipe.get(account)
                if not raw:
                    raise HTTPException(400, INVALID)
                active, digest, remaining = json.loads(raw)
                if active != challenge or remaining <= 0:
                    raise HTTPException(400, INVALID)
                valid = hmac.compare_digest(candidate, digest)
                pipe.multi()
                if valid or remaining == 1:
                    pipe.delete(account)
                else:
                    pipe.set(account, json.dumps([active, digest, remaining - 1]), keepttl=True, xx=True)
                committed, = await pipe.execute()
                if not committed or not valid:
                    raise HTTPException(400, INVALID)
                break
        except WatchError:
            continue
    else:
        raise RuntimeError("Challenge unavailable")

    # Consume first. Database failure requires a fresh challenge.
    new_hash = await run_in_threadpool(hash_password, password, admin=True)
    if not store.reset_admin_password(user["id"], SUPER_ADMIN_EMAIL, user["password_hash"], new_hash):
        raise HTTPException(400, INVALID)
    from backend.app.core.auth.security_audit import record_auth_audit_event
    from backend.app.core.auth.session_store import revoke_all_user_sessions
    await revoke_all_user_sessions(store, user["id"], reason="password_reset")
    record_auth_audit_event(
        store,
        event_type="password_reset",
        user_id=user["id"],
        tenant_id="platform",
        reason="super_admin_password_reset_otp",
        ip_address=ip,
    )
