"""Valkey-backed + SQLite-synchronized server-side session lifecycle and refresh token rotation."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import secrets
import time
from typing import Any, Dict, Optional, Tuple

from backend.app.core.auth import login_rate_limit_store as _rls
from backend.app.core.auth.session_policy import SessionPolicy, get_session_policy

logger = logging.getLogger("vajra.auth.session_store")

SESSION_PREFIX = "vajra:session:v1:"


class SessionStoreUnavailableError(RuntimeError):
    """Raised when Valkey is required (fail-closed) and unavailable."""


class RefreshReuseDetectedError(RuntimeError):
    """Raised when a previously rotated refresh token is replayed."""

    def __init__(self, session_id: str, user_id: str, tenant_id: str) -> None:
        super().__init__("Refresh token reuse detected")
        self.session_id = session_id
        self.user_id = user_id
        self.tenant_id = tenant_id


class ConcurrentRefreshInFlightError(RuntimeError):
    """Raised when a simultaneous refresh from another tab hits within the 1.5s in-flight window."""


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("ascii")).hexdigest()


def is_valkey_session_required() -> bool:
    env = os.getenv("ENVIRONMENT", "development").strip().lower()
    redis_url = os.getenv("REDIS_URL", "").strip() or os.getenv("VALKEY_URL", "").strip()
    if not redis_url:
        return False
    if env in ("production", "staging"):
        return True
    policy = os.getenv("REDIS_FAILURE_POLICY", "fail_closed").strip().lower()
    return policy == "fail_closed"


def _get_valkey_or_fail():
    redis_url = os.getenv("REDIS_URL", "").strip() or os.getenv("VALKEY_URL", "").strip()
    if not redis_url and not is_valkey_session_required():
        return None
    try:
        client = _rls.get_redis_client()
    except Exception as exc:
        if is_valkey_session_required():
            raise SessionStoreUnavailableError("Session store unavailable") from exc
        return None
    if client is None:
        if is_valkey_session_required():
            raise SessionStoreUnavailableError("Session store unavailable")
        return None
    return client


async def create_managed_session(
    store,
    *,
    user_id: str,
    active_tenant_id: str,
    scope: str,
    ip_address: str = "",
    user_agent: str = "",
    expected_password_hash: str | None = None,
) -> Tuple[str, str, Dict[str, Any], SessionPolicy]:
    """Create a new server-side session with access + refresh tokens in Valkey and SQLite."""
    policy = get_session_policy(scope)
    now = time.time()
    session_id = f"sess_{secrets.token_hex(16)}"
    raw_access_token = secrets.token_urlsafe(32)
    raw_refresh_token = secrets.token_urlsafe(32)
    access_hash = _hash_token(raw_access_token)
    refresh_hash = _hash_token(raw_refresh_token)

    absolute_expires_at = now + policy.absolute_lifetime_seconds
    inactivity_expires_at = policy.clamp_inactivity_deadline(now, absolute_expires_at)

    client = _get_valkey_or_fail()

    session_row = store.create_session(
        token_hash=access_hash,
        user_id=user_id,
        active_tenant_id=active_tenant_id,
        expires_at=inactivity_expires_at,
        ip_address=ip_address,
        user_agent=user_agent,
        expected_password_hash=expected_password_hash,
        session_id=session_id,
        session_scope=policy.scope,
        last_activity_at=now,
        absolute_expires_at=absolute_expires_at,
        refresh_token_hash=refresh_hash,
    )
    if not session_row or session_row.get("revoked_at") is not None:
        return "", "", {}, policy

    ttl = max(60, int(absolute_expires_at - now) + 60)
    payload = {
        "session_id": session_id,
        "user_id": user_id,
        "active_tenant_id": session_row["active_tenant_id"],
        "session_scope": policy.scope,
        "token_hash": access_hash,
        "refresh_token_hash": refresh_hash,
        "created_at": now,
        "last_activity_at": now,
        "expires_at": inactivity_expires_at,
        "absolute_expires_at": absolute_expires_at,
        "revoked_at": None,
        "revocation_reason": "",
    }

    if client is not None:
        try:
            async with client.pipeline(transaction=True) as pipe:
                pipe.set(f"{SESSION_PREFIX}sess:{session_id}", json.dumps(payload), ex=ttl)
                pipe.set(f"{SESSION_PREFIX}tok:{access_hash}", session_id, ex=ttl)
                pipe.set(
                    f"{SESSION_PREFIX}rtok:{refresh_hash}",
                    json.dumps({"session_id": session_id, "status": "active", "user_id": user_id, "tenant_id": session_row["active_tenant_id"]}),
                    ex=ttl,
                )
                if hasattr(client, "sadd"):
                    pipe.sadd(f"{SESSION_PREFIX}user:{user_id}", session_id)
                    pipe.expire(f"{SESSION_PREFIX}user:{user_id}", max(ttl, 86400))
                await pipe.execute()
        except Exception as exc:
            # Roll back SQLite session if Valkey write failed in fail-closed mode
            if is_valkey_session_required():
                store.revoke_session(access_hash, reason="valkey_write_failure")
                raise SessionStoreUnavailableError("Session store unavailable") from exc
            logger.warning("Valkey session write failed in non-strict mode: %s", type(exc).__name__)

    return raw_access_token, raw_refresh_token, payload, policy


def _evaluate_deadlines(session: Dict[str, Any], now: float) -> Tuple[bool, str, SessionPolicy]:
    scope = session.get("session_scope") or "owner"
    policy = get_session_policy(scope)
    if session.get("revoked_at") is not None:
        return False, session.get("revocation_reason") or "session_revoked", policy

    # In staging/production, reject legacy pre-upgrade sessions that lack lifecycle metadata.
    env = os.getenv("ENVIRONMENT", "development").strip().lower()
    if env in ("production", "staging") and (
        not session.get("session_id")
        or session.get("last_activity_at") is None
        or session.get("absolute_expires_at") is None
    ):
        return False, "legacy_session_migration", policy

    created_at = float(session.get("created_at") or now)
    absolute_expires_at = float(session.get("absolute_expires_at") or session.get("expires_at") or (created_at + policy.absolute_lifetime_seconds))
    if now >= absolute_expires_at:
        return False, "absolute_session_expiration", policy

    last_activity = float(session.get("last_activity_at") or created_at)
    inactivity_deadline = min(last_activity + policy.inactivity_timeout_seconds, absolute_expires_at)

    if now >= inactivity_deadline:
        return False, "inactivity_expiration", policy

    return True, "", policy


async def validate_session(
    store,
    raw_access_token: str,
    *,
    now: Optional[float] = None,
) -> Tuple[Optional[Dict[str, Any]], str, Optional[SessionPolicy]]:
    """
    Validate an access token against Valkey (authoritative when configured) and SQLite.
    Returns (session_dict, failure_reason, policy). Never extends activity deadlines.
    """
    if not raw_access_token:
        return None, "missing_token", None

    now_ts = now if now is not None else time.time()
    token_hash = _hash_token(raw_access_token)
    client = _get_valkey_or_fail()

    session_data: Optional[Dict[str, Any]] = None
    if client is not None:
        try:
            revoked_tombstone = await client.get(f"{SESSION_PREFIX}revoked_tok:{token_hash}")
            if revoked_tombstone:
                return None, str(revoked_tombstone) or "session_revoked", None
            sess_id = await client.get(f"{SESSION_PREFIX}tok:{token_hash}")
            if sess_id:
                raw_sess = await client.get(f"{SESSION_PREFIX}sess:{sess_id}")
                if not raw_sess:
                    return None, "session_expired", None
                session_data = json.loads(raw_sess)
        except SessionStoreUnavailableError:
            raise
        except Exception as exc:
            if is_valkey_session_required():
                raise SessionStoreUnavailableError("Session store unavailable") from exc
            logger.warning("Valkey session read failed: %s", type(exc).__name__)

    if session_data is None:
        session_data = store.get_session(token_hash)
        if not session_data:
            return None, "session_not_found", None

    ok, reason, policy = _evaluate_deadlines(session_data, now_ts)
    if not ok:
        await revoke_session_by_token(store, raw_access_token, reason=reason)
        return None, reason, policy

    # Ensure computed inactivity_expires_at is always present
    created_at = float(session_data.get("created_at") or now_ts)
    abs_exp = float(session_data.get("absolute_expires_at") or session_data.get("expires_at") or (created_at + policy.absolute_lifetime_seconds))
    last_act = float(session_data.get("last_activity_at") or created_at)
    session_data["absolute_expires_at"] = abs_exp
    session_data["last_activity_at"] = last_act
    session_data["inactivity_expires_at"] = min(last_act + policy.inactivity_timeout_seconds, abs_exp)
    session_data["session_scope"] = policy.scope
    return session_data, "", policy


async def touch_session_activity(
    store,
    session_data: Dict[str, Any],
    *,
    force: bool = False,
    now: Optional[float] = None,
) -> Optional[Dict[str, Any]]:
    """
    Extend inactivity deadline on genuine user activity or Stay Signed In.
    Never extends past absolute_expires_at or revives an expired/revoked session.
    """
    now_ts = now if now is not None else time.time()
    ok, reason, policy = _evaluate_deadlines(session_data, now_ts)
    if not ok:
        return None

    last_act = float(session_data.get("last_activity_at") or 0)
    abs_exp = float(session_data["absolute_expires_at"])
    if not force and (now_ts - last_act) < 5.0:
        return session_data

    new_inactivity_exp = policy.clamp_inactivity_deadline(now_ts, abs_exp)
    updated = dict(session_data)
    updated["last_activity_at"] = now_ts
    updated["expires_at"] = new_inactivity_exp
    updated["inactivity_expires_at"] = new_inactivity_exp

    token_hash = updated.get("token_hash", "")
    if token_hash:
        store.touch_session_activity(token_hash, now_ts, new_inactivity_exp)

    client = _get_valkey_or_fail()
    sess_id = updated.get("session_id")
    if client is not None and sess_id:
        ttl = max(60, int(abs_exp - now_ts) + 60)
        try:
            await client.set(f"{SESSION_PREFIX}sess:{sess_id}", json.dumps(updated), ex=ttl)
        except Exception as exc:
            if is_valkey_session_required():
                raise SessionStoreUnavailableError("Session store unavailable") from exc
            logger.warning("Valkey touch_activity failed: %s", type(exc).__name__)

    return updated


async def rotate_refresh_token(
    store,
    raw_refresh_token: str,
    *,
    now: Optional[float] = None,
) -> Tuple[Optional[str], Optional[str], Optional[Dict[str, Any]], str]:
    """
    Rotate access + refresh tokens atomically.
    Detects refresh token reuse and revokes the entire session family.
    Never bypasses inactivity or absolute session deadlines.
    """
    if not raw_refresh_token:
        return None, None, None, "missing_refresh_token"

    now_ts = now if now is not None else time.time()
    refresh_hash = _hash_token(raw_refresh_token)
    client = _get_valkey_or_fail()

    session_data: Optional[Dict[str, Any]] = None
    sess_id = ""
    if client is not None:
        from redis.exceptions import WatchError

        rtok_key = f"{SESSION_PREFIX}rtok:{refresh_hash}"
        try:
            for _ in range(5):
                try:
                    async with client.pipeline(transaction=True) as pipe:
                        await pipe.watch(rtok_key)
                        raw_rtok = await pipe.get(rtok_key)
                        if not raw_rtok:
                            break
                        rtok_info = json.loads(raw_rtok)
                        sess_id = rtok_info.get("session_id", "")
                        status = rtok_info.get("status")
                        if status == "rotating":
                            raise ConcurrentRefreshInFlightError("Refresh already in progress")
                        if status == "used":
                            rotated_at = float(rtok_info.get("rotated_at") or 0)
                            grace_used = int(rtok_info.get("grace_used") or 0)
                            if (now_ts - rotated_at) <= 1.5 and grace_used == 0:
                                pipe.multi()
                                rtok_info["grace_used"] = 1
                                pipe.set(rtok_key, json.dumps(rtok_info), keepttl=True, xx=True)
                                await pipe.execute()
                                raise ConcurrentRefreshInFlightError("Refresh already in progress")
                            await revoke_session_family(store, sess_id, reason="refresh_token_reuse_detected")
                            raise RefreshReuseDetectedError(
                                sess_id,
                                rtok_info.get("user_id", ""),
                                rtok_info.get("tenant_id", ""),
                            )
                        if status != "active":
                            return None, None, None, "session_revoked"
                        raw_sess = await client.get(f"{SESSION_PREFIX}sess:{sess_id}")
                        if not raw_sess:
                            return None, None, None, "session_expired"
                        session_data = json.loads(raw_sess)
                        pipe.multi()
                        rtok_info["status"] = "rotating"
                        pipe.set(rtok_key, json.dumps(rtok_info), keepttl=True, xx=True)
                        await pipe.execute()
                        break
                except WatchError:
                    continue
        except (RefreshReuseDetectedError, ConcurrentRefreshInFlightError, SessionStoreUnavailableError):
            raise
        except Exception as exc:
            if is_valkey_session_required():
                raise SessionStoreUnavailableError("Session store unavailable") from exc

    if session_data is None:
        session_data = store.get_session_by_refresh_token(refresh_hash)
        if not session_data:
            return None, None, None, "invalid_refresh_token"
        sess_id = session_data.get("session_id", "")

    ok, reason, policy = _evaluate_deadlines(session_data, now_ts)
    if not ok:
        if sess_id:
            await revoke_session_family(store, sess_id, reason=reason)
        else:
            store.revoke_session(session_data["token_hash"], reason=reason)
        return None, None, None, reason

    # Rotate tokens (do NOT extend last_activity_at on automated refresh!)
    new_raw_access = secrets.token_urlsafe(32)
    new_raw_refresh = secrets.token_urlsafe(32)
    old_access_hash = session_data["token_hash"]
    new_access_hash = _hash_token(new_raw_access)
    new_refresh_hash = _hash_token(new_raw_refresh)

    abs_exp = float(session_data.get("absolute_expires_at") or session_data.get("expires_at"))
    last_act = float(session_data.get("last_activity_at") or session_data.get("created_at") or now_ts)
    inactivity_exp = min(last_act + policy.inactivity_timeout_seconds, abs_exp)

    rotated_db = store.rotate_session_tokens(
        old_access_hash, new_access_hash, new_refresh_hash, inactivity_exp, last_act
    )
    if not rotated_db:
        return None, None, None, "session_revoked"

    updated = dict(session_data)
    updated["token_hash"] = new_access_hash
    updated["refresh_token_hash"] = new_refresh_hash
    updated["expires_at"] = inactivity_exp
    updated["inactivity_expires_at"] = inactivity_exp
    updated["absolute_expires_at"] = abs_exp

    if client is not None and sess_id:
        ttl = max(60, int(abs_exp - now_ts) + 60)
        try:
            async with client.pipeline(transaction=True) as pipe:
                pipe.set(
                    f"{SESSION_PREFIX}rtok:{refresh_hash}",
                    json.dumps({
                        "session_id": sess_id,
                        "status": "used",
                        "rotated_at": now_ts,
                        "grace_used": 0,
                        "user_id": updated["user_id"],
                        "tenant_id": updated["active_tenant_id"],
                    }),
                    ex=ttl,
                )
                pipe.set(f"{SESSION_PREFIX}revoked_tok:{old_access_hash}", "rotated", ex=ttl)
                pipe.delete(f"{SESSION_PREFIX}tok:{old_access_hash}")
                pipe.set(f"{SESSION_PREFIX}sess:{sess_id}", json.dumps(updated), ex=ttl)
                pipe.set(f"{SESSION_PREFIX}tok:{new_access_hash}", sess_id, ex=ttl)
                pipe.set(
                    f"{SESSION_PREFIX}rtok:{new_refresh_hash}",
                    json.dumps({
                        "session_id": sess_id,
                        "status": "active",
                        "user_id": updated["user_id"],
                        "tenant_id": updated["active_tenant_id"],
                    }),
                    ex=ttl,
                )
                await pipe.execute()
        except Exception as exc:
            if is_valkey_session_required():
                raise SessionStoreUnavailableError("Session store unavailable") from exc

    return new_raw_access, new_raw_refresh, updated, ""


async def revoke_session_by_token(store, raw_token: str, *, reason: str = "manual_logout") -> bool:
    if not raw_token:
        return False
    token_hash = _hash_token(raw_token)
    sess = store.get_session(token_hash)
    store.revoke_session(token_hash, reason=reason)
    client = None
    try:
        client = _get_valkey_or_fail()
    except SessionStoreUnavailableError:
        client = None

    if client is not None:
        try:
            sess_id = (sess or {}).get("session_id") or await client.get(f"{SESSION_PREFIX}tok:{token_hash}")
            await client.set(f"{SESSION_PREFIX}revoked_tok:{token_hash}", reason, ex=3600)
            await client.delete(f"{SESSION_PREFIX}tok:{token_hash}")
            if sess_id:
                await _revoke_valkey_family(client, sess_id, reason=reason)
        except Exception:
            pass
    return True


async def _revoke_valkey_family(client, sess_id: str, *, reason: str) -> None:
    raw = await client.get(f"{SESSION_PREFIX}sess:{sess_id}")
    if raw:
        data = json.loads(raw)
        tok_h = data.get("token_hash")
        rtok_h = data.get("refresh_token_hash")
        if tok_h:
            await client.set(f"{SESSION_PREFIX}revoked_tok:{tok_h}", reason, ex=3600)
            await client.delete(f"{SESSION_PREFIX}tok:{tok_h}")
        if rtok_h:
            await client.set(
                f"{SESSION_PREFIX}rtok:{rtok_h}",
                json.dumps({"session_id": sess_id, "status": "revoked", "user_id": data.get("user_id", ""), "tenant_id": data.get("active_tenant_id", "")}),
                ex=3600,
            )
        await client.delete(f"{SESSION_PREFIX}sess:{sess_id}")


async def revoke_session_family(store, session_id: str, *, reason: str = "session_revoked") -> int:
    count = store.revoke_session_family(session_id, reason=reason)
    try:
        client = _get_valkey_or_fail()
    except SessionStoreUnavailableError:
        client = None
    if client is not None and session_id:
        try:
            await _revoke_valkey_family(client, session_id, reason=reason)
        except Exception:
            pass
    return count


async def revoke_all_user_sessions(store, user_id: str, *, reason: str = "user_sessions_revoked") -> int:
    count = store.revoke_all_user_sessions(user_id, reason=reason)
    try:
        client = _get_valkey_or_fail()
    except SessionStoreUnavailableError:
        client = None
    if client is not None and user_id:
        try:
            user_key = f"{SESSION_PREFIX}user:{user_id}"
            sess_ids = await client.smembers(user_key)
            for sid in sess_ids or ():
                await _revoke_valkey_family(client, sid, reason=reason)
            await client.delete(user_key)
        except Exception:
            pass
    return count
