"""Authentication, session building, tenant switching, and password management business service."""

from __future__ import annotations

import logging
import os
import time
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, Request, Response

from backend.app.api.dependencies import canonical_tenant_id, get_client_ip, routes_override
from backend.app.core.auth.admin_policy import SUPER_ADMIN_EMAIL, is_super_admin
from backend.app.core.auth.auth import (
    ADMIN_COOKIE,
    ADMIN_REFRESH_COOKIE,
    DUMMY_SCRYPT_HASH,
    OWNER_COOKIE,
    OWNER_REFRESH_COOKIE,
    TenantContext,
    _extract_session_token,
    get_store,
    hash_password,
    hash_token,
    is_cookie_secure,
    verify_password,
)
from backend.app.core.auth.security_audit import record_auth_audit_event
from backend.app.core.auth.session_store import (
    SessionStoreUnavailableError,
    create_managed_session,
)
from backend.app.core.auth.login_rate_limit_store import (
    CF_DUMMY_FAIL_SITEKEY,
    CF_DUMMY_PASS_SITEKEY,
    SecurityStore,
    verify_turnstile_token,
)
from backend.app.schemas import (
    AuthSessionResponse,
    OwnerLoginRequest,
    SessionPolicyInfo,
    TenantInfo,
    UserResponse,
)

logger = logging.getLogger(__name__)


def build_auth_session_response(
    *,
    user_id: str,
    email: str,
    display_name: str,
    is_platform_admin: bool,
    active_tenant_id: str,
    business_name: str,
    role: str,
    memberships: List[Dict[str, Any]],
    session: Optional[SessionPolicyInfo] = None,
) -> AuthSessionResponse:
    """Construct a standardized AuthSessionResponse from user, active tenant, and memberships."""
    available = [
        TenantInfo(
            id=m["tenant_id"],
            business_name=m.get("business_name", m["tenant_id"]),
            role=m["role"],
        )
        for m in memberships
    ]
    return AuthSessionResponse(
        authenticated=True,
        user=UserResponse(
            id=user_id,
            email=email,
            display_name=display_name,
            is_platform_admin=is_platform_admin,
        ),
        active_tenant=TenantInfo(
            id=active_tenant_id,
            business_name=business_name,
            role=role,
        ),
        available_tenants=available,
        session=session,
    )


async def authenticate_owner_or_admin(
    req: OwnerLoginRequest,
    request: Request,
    response: Response,
) -> AuthSessionResponse:
    """Execute pre-auth rate limits, Turnstile challenge gate, credential verification, and session issuance."""
    client_ip = get_client_ip(request)
    normalized_email = req.email.strip().lower() if req.email else "__legacy_owner__"

    try:
        is_allowed, status_code, wait_seconds, challenge_required = await SecurityStore.evaluate_pre_auth(
            client_ip, normalized_email
        )
    except (RuntimeError, ValueError):
        raise HTTPException(503, "Authentication service temporarily unavailable.") from None
    if not is_allowed:
        if status_code == "pair_cooldown_active":
            raise HTTPException(
                status_code=429,
                detail=f"Too many sign-in attempts for this account. Please wait {wait_seconds} seconds.",
                headers={"Retry-After": str(wait_seconds)},
            )
        if status_code == "ip_rate_limited":
            raise HTTPException(
                status_code=429,
                detail="Too many sign-in attempts. Please wait a minute.",
                headers={"Retry-After": str(wait_seconds or 60)},
            )
        if status_code == "valkey_unavailable":
            raise HTTPException(
                status_code=503,
                detail="Authentication service temporarily unavailable. Please retry in a few moments.",
                headers={"Retry-After": str(wait_seconds or 30)},
            )
        if status_code == "ip_capacity_exhausted":
            raise HTTPException(
                status_code=429,
                detail="Service capacity reached. Please wait before retrying.",
                headers={"Retry-After": str(wait_seconds or 60)},
            )
        raise HTTPException(
            status_code=429,
            detail=f"Too many sign-in attempts. Please wait {wait_seconds} seconds.",
            headers={"Retry-After": str(wait_seconds or 60)},
        )

    turnstile_enabled = os.getenv("TURNSTILE_ENABLED", "true").strip().lower() in ("true", "1", "yes")
    site_key = os.getenv("TURNSTILE_SITE_KEY", "").strip()
    env = os.getenv("ENVIRONMENT", "development").strip().lower()
    is_dev_test = env in ("development", "test")

    if not site_key:
        if not is_dev_test:
            logger.error(f"TURNSTILE_SITE_KEY is not configured in '{env}'. Challenge cannot be presented.")
            raise HTTPException(status_code=503, detail="Security challenge configuration is unavailable.")
        site_key = CF_DUMMY_PASS_SITEKEY
    elif not is_dev_test and site_key in (CF_DUMMY_PASS_SITEKEY, CF_DUMMY_FAIL_SITEKEY):
        logger.error(f"Dummy site key configured in '{env}'. Rejecting login challenge initiation.")
        raise HTTPException(status_code=503, detail="Security challenge configuration is unavailable.")

    if challenge_required and turnstile_enabled:
        if not req.turnstile_token:
            raise HTTPException(
                status_code=403,
                detail="Security verification required.",
                headers={
                    "X-Challenge-Required": "true",
                    "X-Challenge-Site-Key": site_key,
                },
            )
        verify_fn = routes_override("verify_turnstile_token", verify_turnstile_token)
        is_valid, reason = await verify_fn(req.turnstile_token, client_ip)
        if not is_valid:
            if reason == "provider_timeout":
                raise HTTPException(
                    status_code=503,
                    detail="Security challenge provider unavailable. Please retry.",
                    headers={"Retry-After": "10"},
                )
            raise HTTPException(
                status_code=403,
                detail="Security verification failed or expired. Please complete the challenge again.",
                headers={
                    "X-Challenge-Required": "true",
                    "X-Challenge-Site-Key": site_key,
                    "X-Challenge-Error": reason,
                },
            )

    store = routes_override("get_store", get_store)()

    user = store.get_user_by_email(req.email) if req.email else None
    user_active = user is not None and user.get("is_active") == 1
    password_hash = user["password_hash"] if user_active else DUMMY_SCRYPT_HASH
    password_valid = verify_password(req.password, password_hash)

    is_admin = user_active and is_super_admin(user)
    if not user_active or not password_valid or (user.get("is_platform_admin") and not is_admin):
        record_auth_audit_event(
            store,
            event_type="login_failed",
            user_id=(user or {}).get("id"),
            tenant_id=req.tenant_id or "platform",
            reason="invalid_credentials_or_inactive",
            request=request,
            metadata={"scope": req.session_scope or "owner"},
        )
        cooldown, _ = await SecurityStore.record_login_failure(client_ip, normalized_email)
        headers = {"Retry-After": str(cooldown)} if cooldown > 0 else None
        raise HTTPException(status_code=401, detail="Invalid email or password", headers=headers)

    if not await SecurityStore.record_login_success(client_ip, normalized_email):
        raise HTTPException(503, "Authentication service temporarily unavailable.")

    memberships = store.list_user_memberships(user["id"])
    if not memberships and not is_admin:
        raise HTTPException(status_code=403, detail="No business access assigned to this account")

    if req.tenant_id and any(m["tenant_id"] == req.tenant_id for m in memberships):
        active_tenant_id = req.tenant_id
    elif is_admin:
        active_tenant_id = req.tenant_id or (memberships[0]["tenant_id"] if memberships else "default_business")
    else:
        active_tenant_id = memberships[0]["tenant_id"]

    if memberships and any(m["tenant_id"] == active_tenant_id for m in memberships):
        active_membership = next(m for m in memberships if m["tenant_id"] == active_tenant_id)
        current_role = active_membership["role"]
    else:
        current_role = "owner" if is_admin else "staff"

    tenant_record = store.get_tenant(active_tenant_id)
    if not is_admin and tenant_record and tenant_record.get("status") != "active":
        raise HTTPException(status_code=403, detail=f"Business '{active_tenant_id}' is inactive or suspended.")
    business_name = tenant_record.get("business_name", "Nasta Ghar") if tenant_record else "Nasta Ghar"

    scope = "admin" if (req.session_scope == "admin" and is_admin) else "owner"
    try:
        raw_token, raw_refresh, sess_data, policy = await create_managed_session(
            store,
            user_id=user["id"],
            active_tenant_id=active_tenant_id,
            scope=scope,
            ip_address=client_ip,
            user_agent=request.headers.get("user-agent", ""),
            expected_password_hash=user["password_hash"],
        )
    except SessionStoreUnavailableError:
        raise HTTPException(503, "Session service temporarily unavailable.") from None

    if not raw_token:
        raise HTTPException(401, "Credentials changed. Please sign in again.")

    target_cookie = ADMIN_COOKIE if scope == "admin" else OWNER_COOKIE
    target_refresh_cookie = ADMIN_REFRESH_COOKIE if scope == "admin" else OWNER_REFRESH_COOKIE
    secure_flag = request.url.scheme == "https" or is_cookie_secure()
    # Non-persistent session cookies (no max_age / expires) so browser closure drops the session.
    response.set_cookie(
        target_cookie,
        raw_token,
        httponly=True,
        secure=secure_flag,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        target_refresh_cookie,
        raw_refresh,
        httponly=True,
        secure=secure_flag,
        samesite="lax",
        path="/api/auth",
    )

    record_auth_audit_event(
        store,
        event_type="login_success",
        user_id=user["id"],
        tenant_id=active_tenant_id,
        reason=f"Authenticated ({scope})",
        request=request,
        metadata={"scope": scope, "session_id": sess_data.get("session_id", "")},
    )

    now_ts = time.time()
    session_info = SessionPolicyInfo(
        scope=policy.scope,
        inactivity_timeout_seconds=policy.inactivity_timeout_seconds,
        absolute_lifetime_seconds=policy.absolute_lifetime_seconds,
        warning_seconds=policy.warning_seconds,
        last_activity_at=float(sess_data["last_activity_at"]),
        inactivity_expires_at=float(sess_data["expires_at"]),
        absolute_expires_at=float(sess_data["absolute_expires_at"]),
        server_time=now_ts,
    )

    return build_auth_session_response(
        user_id=user["id"],
        email=user["email"],
        display_name=user.get("display_name", ""),
        is_platform_admin=is_admin,
        active_tenant_id=active_tenant_id,
        business_name=business_name,
        role=current_role,
        memberships=memberships,
        session=session_info,
    )


def switch_active_tenant(
    ctx: TenantContext,
    tenant_id: str,
    request: Request,
) -> AuthSessionResponse:
    """Switch active tenant for an authenticated user after verifying active tenant status and membership."""
    target_tenant = canonical_tenant_id(tenant_id)
    store = routes_override("get_store", get_store)()

    tenant_record = store.get_tenant(target_tenant)
    if not tenant_record or tenant_record.get("status") != "active":
        raise HTTPException(
            status_code=403,
            detail=f"Business '{target_tenant}' is inactive or suspended.",
        )

    membership = store.get_membership(ctx.user_id, target_tenant)
    if not membership:
        raise HTTPException(status_code=403, detail="You do not have access to this business.")

    token = _extract_session_token(request)
    if token:
        store.update_session_active_tenant(hash_token(token), target_tenant)

    business_name = tenant_record.get("business_name", target_tenant)
    memberships = store.list_user_memberships(ctx.user_id)
    return build_auth_session_response(
        user_id=ctx.user_id,
        email=ctx.email,
        display_name=ctx.display_name,
        is_platform_admin=ctx.is_platform_admin,
        active_tenant_id=target_tenant,
        business_name=business_name,
        role=membership["role"],
        memberships=memberships,
    )


def change_user_password(ctx: TenantContext, current_password: str, new_password: str) -> Dict[str, str]:
    """Verify current password, enforce policy, revoke prior sessions, and notify registered email."""
    import time
    import uuid
    from backend.app.core.auth.activation import validate_client_password
    from backend.app.core.email_outbox import dispatch_outbox_item, enqueue_email
    from backend.app.core.email_templates import render_security_confirmation_email

    if new_password == current_password:
        raise HTTPException(status_code=400, detail="New password must be different from your current password.")

    store = routes_override("get_store", get_store)()
    user = store.get_user_by_id(ctx.user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User account not found.")

    if not verify_password(current_password, user["password_hash"]):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")

    if ctx.is_platform_admin:
        if len(new_password.strip()) < 12 or len(new_password) > 256:
            raise HTTPException(400, "Use a password of 12 to 256 characters.")
    else:
        try:
            validate_client_password(new_password)
        except HTTPException as exc:
            raise HTTPException(400, exc.detail) from exc

    new_hash = hash_password(new_password, admin=ctx.is_platform_admin)
    if ctx.is_platform_admin:
        updated = store.reset_admin_password(ctx.user_id, SUPER_ADMIN_EMAIL, user["password_hash"], new_hash)
    else:
        updated = store.update_user_password(ctx.user_id, new_hash)
    if not updated:
        raise HTTPException(status_code=404, detail="User account not found.")

    now = time.time()
    outbox_id = None
    with store._connect() as db:
        db.execute("UPDATE users SET password_changed_at = ?, updated_at = ? WHERE id = ?", (now, now, ctx.user_id))
        db.execute("UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL", (now, ctx.user_id))
        t_row = db.execute("SELECT business_name FROM tenants WHERE id = ?", (ctx.tenant_id,)).fetchone()
        biz_name = t_row[0] if t_row else ctx.tenant_id
        db.execute(
            """
            INSERT INTO client_security_audit (id, tenant_id, user_id, actor_user_id, event_type, reason, created_at)
            VALUES (?, ?, ?, ?, 'password_changed', 'Authenticated password change', ?)
            """,
            (f"aud_{uuid.uuid4().hex[:14]}", ctx.tenant_id, ctx.user_id, ctx.user_id, now),
        )
        subj, txt, htm = render_security_confirmation_email(
            title="Password Successfully Changed",
            business_name=biz_name,
            detail="Your VAJRA account password was changed and previous sessions were signed out.",
        )
        out = enqueue_email(
            db,
            idempotency_key=f"pw_chg:{ctx.user_id}:{int(now * 1000)}",
            recipient_email=user["email"],
            template_type="password_changed_confirmation",
            subject=subj,
            body_text=txt,
            body_html=htm,
            tenant_id=ctx.tenant_id,
            user_id=ctx.user_id,
        )
        outbox_id = out["id"]
        db.commit()

    if outbox_id:
        dispatch_outbox_item(store, outbox_id)
    return {"status": "success", "message": "Password updated successfully. Please sign in again."}
