"""Authentication and session HTTP routes."""

from __future__ import annotations

import time
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from backend.app.core.auth.admin_policy import require_https
from backend.app.core.auth.admin_recovery import issue_code, reset_with_code

from backend.app.api.auth_service import (
    authenticate_owner_or_admin,
    build_auth_session_response,
    change_user_password,
    switch_active_tenant,
)
from backend.app.api.dependencies import get_client_ip, routes_override
from backend.app.core.auth.auth import (
    ADMIN_COOKIE,
    ADMIN_REFRESH_COOKIE,
    OWNER_COOKIE,
    OWNER_REFRESH_COOKIE,
    TenantContext,
    check_csrf_origin,
    get_optional_auth_context_async,
    get_store,
    is_cookie_secure,
    require_auth_context,
    require_platform_admin,
)
from backend.app.core.auth.security_audit import record_auth_audit_event
from backend.app.core.auth.session_policy import get_session_policy
from backend.app.core.auth.session_store import (
    ConcurrentRefreshInFlightError,
    RefreshReuseDetectedError,
    SessionStoreUnavailableError,
    revoke_all_user_sessions,
    revoke_session_by_token,
    rotate_refresh_token,
    touch_session_activity,
    validate_session,
)
from backend.app.schemas import (
    AuthSessionResponse,
    OwnerLoginRequest,
    SessionPolicyInfo,
    SwitchTenantRequest,
)


class AuthRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def protected(request: Request):
            require_https(request)
            try:
                response = await handle(request)
            except RequestValidationError:
                # Default validation responses can echo passwords and OTPs.
                raise HTTPException(422, "Invalid authentication request.") from None
            response.headers["Cache-Control"] = "no-store"
            return response

        return protected


router = APIRouter(route_class=AuthRoute)


class RecoveryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RecoveryReset(RecoveryRequest):
    challenge_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    otp: str = Field(pattern=r"^[0-9]{6}$", repr=False)
    new_password: SecretStr = Field(min_length=12, max_length=256)


@router.post("/auth/admin/recovery/request")
async def request_admin_code(req: RecoveryRequest, request: Request):
    check_csrf_origin(request)
    try:
        challenge = await issue_code(get_store(), get_client_ip(request))
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, "Recovery unavailable.") from None
    return {"challenge_id": challenge}


@router.post("/auth/admin/recovery/reset")
async def reset_admin_password(req: RecoveryReset, request: Request):
    check_csrf_origin(request)
    password = req.new_password.get_secret_value()
    if len(password.strip()) < 12:
        raise HTTPException(422, "Use at least 12 non-padding characters.")
    try:
        await reset_with_code(get_store(), get_client_ip(request), req.challenge_id, req.otp, password)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, "Recovery unavailable.") from None
    return {"status": "success"}


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class UpdateOwnProfileRequest(BaseModel):
    """Explicit allowlist for customer self-service owner profile updates."""

    model_config = ConfigDict(extra="forbid")
    display_name: str = Field(..., min_length=1, max_length=150)


@router.patch("/auth/me")
async def update_own_profile(
    req: UpdateOwnProfileRequest,
    ctx: TenantContext = Depends(require_auth_context),
):
    """Allow an authenticated user to update only their own display name (no role/email/tenant mutation)."""
    clean_name = req.display_name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="Display name cannot be empty.")
    store = routes_override("get_store", get_store)()
    with store._connect() as db:
        db.execute("UPDATE users SET display_name = ?, updated_at = ? WHERE id = ?", (clean_name, time.time(), ctx.user_id))
        db.commit()
    return {"status": "ok", "display_name": clean_name}


@router.post("/auth/login", response_model=AuthSessionResponse)
async def owner_login(req: OwnerLoginRequest, request: Request, response: Response):
    return await authenticate_owner_or_admin(req, request, response)


def _build_session_policy_info(ctx: TenantContext) -> SessionPolicyInfo:
    policy = get_session_policy(ctx.session_scope)
    now = time.time()
    return SessionPolicyInfo(
        scope=policy.scope,
        inactivity_timeout_seconds=policy.inactivity_timeout_seconds,
        absolute_lifetime_seconds=policy.absolute_lifetime_seconds,
        warning_seconds=policy.warning_seconds,
        last_activity_at=ctx.last_activity_at or now,
        inactivity_expires_at=ctx.inactivity_expires_at or (now + policy.inactivity_timeout_seconds),
        absolute_expires_at=ctx.absolute_expires_at or (now + policy.absolute_lifetime_seconds),
        server_time=now,
    )


@router.get("/auth/session", response_model=AuthSessionResponse)
async def owner_session(ctx: TenantContext = Depends(require_auth_context)):
    store = routes_override("get_store", get_store)()
    memberships = store.list_user_memberships(ctx.user_id)
    tenant_record = store.get_tenant(ctx.tenant_id)
    business_name = tenant_record.get("business_name", ctx.tenant_id) if tenant_record else ctx.tenant_id
    return build_auth_session_response(
        user_id=ctx.user_id,
        email=ctx.email,
        display_name=ctx.display_name,
        is_platform_admin=ctx.is_platform_admin,
        active_tenant_id=ctx.tenant_id,
        business_name=business_name,
        role=ctx.role,
        memberships=memberships,
        session=_build_session_policy_info(ctx),
    )


@router.get("/auth/session-status", response_model=AuthSessionResponse)
async def owner_session_status(
    request: Request,
    scope: Optional[str] = Query(None, description="Session cookie preference: 'owner' or 'admin'"),
):
    """Non-failing browser session probe returning 200 {authenticated: false} when signed out."""
    norm_scope = (scope or "").strip().lower()
    prefer_admin = norm_scope == "admin"
    strict_scope = norm_scope in ("owner", "admin")
    ctx = await get_optional_auth_context_async(request, prefer_admin=prefer_admin, strict_scope=strict_scope)
    if not ctx or (prefer_admin and not ctx.is_platform_admin):
        return AuthSessionResponse(
            authenticated=False,
            user=None,
            active_tenant=None,
            available_tenants=[],
            session=None,
        )

    store = routes_override("get_store", get_store)()
    memberships = store.list_user_memberships(ctx.user_id)
    tenant_record = store.get_tenant(ctx.tenant_id)
    business_name = tenant_record.get("business_name", ctx.tenant_id) if tenant_record else ctx.tenant_id
    return build_auth_session_response(
        user_id=ctx.user_id,
        email=ctx.email,
        display_name=ctx.display_name,
        is_platform_admin=ctx.is_platform_admin,
        active_tenant_id=ctx.tenant_id,
        business_name=business_name,
        role=ctx.role,
        memberships=memberships,
        session=_build_session_policy_info(ctx),
    )


@router.post("/auth/activity")
async def record_session_activity(
    request: Request,
    scope: Optional[str] = Query(None),
):
    """Explicit user-interaction heartbeat to extend inactivity deadline within absolute lifetime."""
    prefer_admin = (scope or "").strip().lower() == "admin"
    ctx = await require_auth_context(request, prefer_admin=prefer_admin)
    from backend.app.core.auth.auth import _extract_session_token
    token = _extract_session_token(request, prefer_admin=prefer_admin)
    store = routes_override("get_store", get_store)()
    now = time.time()
    try:
        sess, reason, policy = await validate_session(store, token, now=now)
        if not sess:
            raise HTTPException(401, "Your session has expired. Please sign in again.")
        updated = await touch_session_activity(store, sess, now=now)
        if not updated:
            raise HTTPException(401, "Your session has expired. Please sign in again.")
    except SessionStoreUnavailableError:
        raise HTTPException(503, "Session validation service temporarily unavailable.") from None

    return {
        "status": "ok",
        "session": SessionPolicyInfo(
            scope=policy.scope,
            inactivity_timeout_seconds=policy.inactivity_timeout_seconds,
            absolute_lifetime_seconds=policy.absolute_lifetime_seconds,
            warning_seconds=policy.warning_seconds,
            last_activity_at=float(updated["last_activity_at"]),
            inactivity_expires_at=float(updated["inactivity_expires_at"]),
            absolute_expires_at=float(updated["absolute_expires_at"]),
            server_time=now,
        ),
    }


@router.post("/auth/extend")
async def extend_active_session(
    request: Request,
    scope: Optional[str] = Query(None),
):
    """Stay Signed In action: extends inactivity deadline only if session and absolute lifetime remain valid."""
    prefer_admin = (scope or "").strip().lower() == "admin"
    ctx = await require_auth_context(request, prefer_admin=prefer_admin)
    from backend.app.core.auth.auth import _extract_session_token
    token = _extract_session_token(request, prefer_admin=prefer_admin)
    store = routes_override("get_store", get_store)()
    now = time.time()
    try:
        sess, _reason, policy = await validate_session(store, token, now=now)
        if not sess:
            raise HTTPException(401, "Your session has expired. Please sign in again.")
        updated = await touch_session_activity(store, sess, force=True, now=now)
        if not updated:
            raise HTTPException(401, "Your session has expired. Please sign in again.")
    except SessionStoreUnavailableError:
        raise HTTPException(503, "Session validation service temporarily unavailable.") from None

    return {
        "status": "ok",
        "session": SessionPolicyInfo(
            scope=policy.scope,
            inactivity_timeout_seconds=policy.inactivity_timeout_seconds,
            absolute_lifetime_seconds=policy.absolute_lifetime_seconds,
            warning_seconds=policy.warning_seconds,
            last_activity_at=float(updated["last_activity_at"]),
            inactivity_expires_at=float(updated["inactivity_expires_at"]),
            absolute_expires_at=float(updated["absolute_expires_at"]),
            server_time=now,
        ),
    }


@router.post("/auth/refresh")
async def refresh_auth_session(
    request: Request,
    response: Response,
    scope: Optional[str] = Query(None),
):
    """Rotate access and refresh tokens without extending inactivity or bypassing absolute lifetime."""
    check_csrf_origin(request)
    norm_scope = (scope or "").strip().lower()
    prefer_admin = norm_scope == "admin"
    refresh_cookie = ADMIN_REFRESH_COOKIE if prefer_admin else OWNER_REFRESH_COOKIE
    raw_refresh = request.cookies.get(refresh_cookie, "")
    if not raw_refresh and not norm_scope:
        raw_refresh = request.cookies.get(ADMIN_REFRESH_COOKIE, "")
        if raw_refresh:
            prefer_admin = True

    store = routes_override("get_store", get_store)()
    if not raw_refresh:
        raise HTTPException(401, "Refresh token missing.")

    try:
        new_access, new_refresh, updated, err = await rotate_refresh_token(store, raw_refresh)
    except ConcurrentRefreshInFlightError:
        raise HTTPException(409, "Session refresh already in progress.") from None
    except RefreshReuseDetectedError as reuse:
        record_auth_audit_event(
            store,
            event_type="refresh_token_reuse_detected",
            user_id=reuse.user_id,
            tenant_id=reuse.tenant_id,
            reason=f"Refresh token reuse detected for session {reuse.session_id}",
            request=request,
        )
        secure_flag = request.url.scheme == "https" or is_cookie_secure()
        for cname, cpath in (
            (OWNER_COOKIE, "/"),
            (ADMIN_COOKIE, "/"),
            (OWNER_REFRESH_COOKIE, "/api/auth"),
            (ADMIN_REFRESH_COOKIE, "/api/auth"),
        ):
            response.delete_cookie(cname, path=cpath, httponly=True, secure=secure_flag, samesite="lax")
        raise HTTPException(401, "Session compromised and revoked. Please sign in again.") from None
    except SessionStoreUnavailableError:
        raise HTTPException(503, "Session validation service temporarily unavailable.") from None

    if not new_access or not updated:
        raise HTTPException(401, "Your session has expired. Please sign in again.")

    eff_scope = updated.get("session_scope", "owner")
    access_cookie = ADMIN_COOKIE if eff_scope == "admin" else OWNER_COOKIE
    refresh_cookie_name = ADMIN_REFRESH_COOKIE if eff_scope == "admin" else OWNER_REFRESH_COOKIE
    secure_flag = request.url.scheme == "https" or is_cookie_secure()
    response.set_cookie(access_cookie, new_access, httponly=True, secure=secure_flag, samesite="lax", path="/")
    response.set_cookie(refresh_cookie_name, new_refresh, httponly=True, secure=secure_flag, samesite="lax", path="/api/auth")

    policy = get_session_policy(eff_scope)
    now = time.time()
    return {
        "status": "ok",
        "session": SessionPolicyInfo(
            scope=policy.scope,
            inactivity_timeout_seconds=policy.inactivity_timeout_seconds,
            absolute_lifetime_seconds=policy.absolute_lifetime_seconds,
            warning_seconds=policy.warning_seconds,
            last_activity_at=float(updated["last_activity_at"]),
            inactivity_expires_at=float(updated["inactivity_expires_at"]),
            absolute_expires_at=float(updated["absolute_expires_at"]),
            server_time=now,
        ),
    }


@router.post("/auth/logout")
async def owner_logout(
    request: Request,
    response: Response,
    scope: Optional[str] = Query(None, description="Optional logout scope: 'owner' or 'admin'"),
):
    check_csrf_origin(request)
    norm_scope = (scope or "").strip().lower()
    if norm_scope == "admin":
        cookie_targets = ((ADMIN_COOKIE, "/"), (ADMIN_REFRESH_COOKIE, "/api/auth"))
    elif norm_scope == "owner":
        cookie_targets = ((OWNER_COOKIE, "/"), (OWNER_REFRESH_COOKIE, "/api/auth"))
    else:
        cookie_targets = (
            (OWNER_COOKIE, "/"),
            (OWNER_REFRESH_COOKIE, "/api/auth"),
            (ADMIN_COOKIE, "/"),
            (ADMIN_REFRESH_COOKIE, "/api/auth"),
        )

    store = routes_override("get_store", get_store)()
    secure_flag = request.url.scheme == "https" or is_cookie_secure()
    revoked_any = False
    for cookie_name, cookie_path in cookie_targets:
        tok = request.cookies.get(cookie_name)
        if tok and cookie_name in (OWNER_COOKIE, ADMIN_COOKIE):
            revoked_any = await revoke_session_by_token(store, tok, reason="manual_logout") or revoked_any
        response.delete_cookie(
            cookie_name,
            path=cookie_path,
            httponly=True,
            secure=secure_flag,
            samesite="lax",
        )

    auth_header = request.headers.get("authorization", "")
    if auth_header.startswith("Bearer "):
        bearer_tok = auth_header[7:].strip()
        if bearer_tok:
            revoked_any = await revoke_session_by_token(store, bearer_tok, reason="manual_logout") or revoked_any

    if revoked_any:
        record_auth_audit_event(
            store,
            event_type="manual_logout",
            reason=f"Manual logout ({norm_scope or 'all'})",
            request=request,
        )
    return {"authenticated": False}


@router.get("/auth/tenants")
async def list_user_tenants(ctx: TenantContext = Depends(require_auth_context)):
    store = routes_override("get_store", get_store)()
    memberships = store.list_user_memberships(ctx.user_id)
    return {
        "tenants": [
            {
                "id": m["tenant_id"],
                "business_name": m.get("business_name", m["tenant_id"]),
                "role": m["role"],
                "category": m.get("category", ""),
                "primary_accent": m.get("primary_accent", "#f97316"),
            }
            for m in memberships
        ]
    }


@router.post("/auth/switch-tenant", response_model=AuthSessionResponse)
async def switch_tenant(
    req: SwitchTenantRequest,
    request: Request,
    ctx: TenantContext = Depends(require_auth_context),
):
    return switch_active_tenant(ctx, req.tenant_id, request)


@router.post("/auth/change-password")
async def change_password(
    req: ChangePasswordRequest,
    request: Request,
    ctx: TenantContext = Depends(require_auth_context),
):
    result = change_user_password(ctx, req.current_password, req.new_password)
    store = routes_override("get_store", get_store)()
    await revoke_all_user_sessions(store, ctx.user_id, reason="password_change")
    record_auth_audit_event(
        store,
        event_type="password_change",
        user_id=ctx.user_id,
        tenant_id=ctx.tenant_id,
        reason="Authenticated password change",
        request=request,
    )
    return result


class AdminRevokeUserSessionsRequest(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=128)
    reason: str = Field(default="admin_revocation", max_length=200)


@router.post("/auth/admin/sessions/revoke-user")
async def admin_revoke_user_sessions(
    req: AdminRevokeUserSessionsRequest,
    request: Request,
    ctx: TenantContext = Depends(require_platform_admin),
):
    """Administrator-initiated revocation of all active sessions for a target user."""
    store = routes_override("get_store", get_store)()
    count = await revoke_all_user_sessions(store, req.user_id, reason=req.reason)
    record_auth_audit_event(
        store,
        event_type="session_revocation",
        user_id=req.user_id,
        actor_user_id=ctx.user_id,
        tenant_id="platform",
        reason=req.reason,
        request=request,
    )
    return {"status": "ok", "revoked_count": count}


class ActivateAccountRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=256)
    new_password: str = Field(..., min_length=12, max_length=256)
    tenant_slug: Optional[str] = Field(default=None, max_length=100)


class TenantRecoveryRequest(BaseModel):
    tenant_slug: str = Field(..., min_length=1, max_length=100)
    email: str = Field(..., min_length=3, max_length=256)


class TenantRecoveryVerifyRequest(BaseModel):
    tenant_slug: str = Field(..., min_length=1, max_length=100)
    email: str = Field(..., min_length=3, max_length=256)
    otp: str = Field(..., pattern=r"^\d{6}$")


class TenantRecoveryResetRequest(BaseModel):
    tenant_slug: str = Field(..., min_length=1, max_length=100)
    email: str = Field(..., min_length=3, max_length=256)
    reset_token: str = Field(..., min_length=16, max_length=256)
    new_password: str = Field(..., min_length=12, max_length=256)


class ConfirmEmailChangeRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=256)


@router.get("/auth/tenant-branding/{slug}")
async def get_tenant_login_branding(slug: str):
    """Public non-sensitive branding for /b/{slug}/login and /b/{slug}/activate."""
    store = routes_override("get_store", get_store)()
    clean = (slug or "").strip().lower()
    with store._connect() as db:
        row = db.execute(
            """
            SELECT t.id, t.business_name, t.slug, t.primary_accent, t.status, p.logo_path
            FROM tenants t
            LEFT JOIN business_profiles p ON p.tenant_id = t.id
            WHERE (lower(t.slug) = ? OR lower(t.id) = ?) AND t.deleted_at IS NULL
            """,
            (clean, clean),
        ).fetchone()
    if not row:
        raise HTTPException(404, "Business not found.")
    return {
        "tenant_id": row[0],
        "business_name": row[1],
        "slug": row[2] or row[0],
        "primary_accent": row[3] or "#0ea5e9",
        "status": row[4],
        "logo_url": row[5] or "",
        "support_email": "vajra.techworks@gmail.com",
    }


@router.post("/auth/activate")
async def activate_client_account(req: ActivateAccountRequest, request: Request):
    require_https(request)
    from backend.app.core.auth.activation import consume_activation_token

    store = routes_override("get_store", get_store)()
    ip = request.client.host if request.client else ""
    return consume_activation_token(
        store,
        raw_token=req.token,
        new_password=req.new_password,
        expected_slug=req.tenant_slug,
        ip_address=ip,
    )


@router.post("/auth/tenant/recovery/request")
async def request_tenant_password_recovery(req: TenantRecoveryRequest, request: Request):
    require_https(request)
    check_csrf_origin(request)
    from backend.app.core.auth.tenant_recovery import request_tenant_recovery

    store = routes_override("get_store", get_store)()
    ip = get_client_ip(request)
    msg = await request_tenant_recovery(store, tenant_slug_or_id=req.tenant_slug, email=req.email, ip=ip)
    return {"status": "ok", "message": msg}


@router.post("/auth/tenant/recovery/verify")
async def verify_tenant_password_recovery_otp(req: TenantRecoveryVerifyRequest, request: Request):
    require_https(request)
    check_csrf_origin(request)
    from backend.app.core.auth.tenant_recovery import verify_tenant_recovery_otp

    store = routes_override("get_store", get_store)()
    ip = get_client_ip(request)
    reset_token = await verify_tenant_recovery_otp(
        store, tenant_slug_or_id=req.tenant_slug, email=req.email, otp=req.otp, ip=ip
    )
    return {"status": "ok", "reset_token": reset_token}


@router.post("/auth/tenant/recovery/reset")
async def reset_tenant_password(req: TenantRecoveryResetRequest, request: Request):
    require_https(request)
    check_csrf_origin(request)
    from backend.app.core.auth.tenant_recovery import reset_tenant_password_with_otp

    store = routes_override("get_store", get_store)()
    ip = get_client_ip(request)
    await reset_tenant_password_with_otp(
        store,
        tenant_slug_or_id=req.tenant_slug,
        email=req.email,
        reset_token=req.reset_token,
        new_password=req.new_password,
        ip=ip,
    )
    return {"status": "ok", "message": "Password reset successfully. Please sign in with your new password."}


class RequestEmailChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(..., min_length=1, max_length=256)
    new_email: str = Field(..., min_length=3, max_length=256)


@router.post("/auth/email-change/request")
async def request_registered_email_change(
    req: RequestEmailChangeRequest,
    request: Request,
    ctx: TenantContext = Depends(require_auth_context),
):
    """Customer self-service verified email change: requires current password & unique new email."""
    import re as _re
    import uuid as _uuid
    from backend.app.core.auth.activation import create_invitation_in_tx
    from backend.app.core.auth.auth import verify_password
    from backend.app.core.email_outbox import dispatch_outbox_item, enqueue_email
    from backend.app.core.email_templates import render_email_change_verification, render_security_confirmation_email
    from backend.app.core.email_urls import build_verify_email_url

    new_email = req.new_email.strip().lower()
    if not _re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", new_email):
        raise HTTPException(422, "Please provide a valid email address.")
    if new_email == (ctx.email or "").strip().lower():
        raise HTTPException(400, "New email must be different from your current email.")

    store = routes_override("get_store", get_store)()
    user = store.get_user_by_id(ctx.user_id)
    if not user or not verify_password(req.current_password, user["password_hash"]):
        raise HTTPException(403, "Current password is incorrect.")
    if store.get_user_by_email(new_email):
        raise HTTPException(409, "This email address is already associated with an account.")

    tenant = store.get_tenant(ctx.tenant_id) or {"id": ctx.tenant_id, "business_name": ctx.tenant_id}
    slug = tenant.get("slug") or ctx.tenant_id
    biz_name = tenant.get("business_name", ctx.tenant_id)
    now = time.time()
    outbox_ids = []

    with store._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        raw_tok = create_invitation_in_tx(
            db, user_id=ctx.user_id, tenant_id=ctx.tenant_id, purpose="email_change", target_email=new_email
        )
        db.execute(
            """
            INSERT INTO client_security_audit (id, tenant_id, user_id, actor_user_id, event_type, reason, created_at)
            VALUES (?, ?, ?, ?, 'email_change_requested', 'Customer requested verified email update', ?)
            """,
            (f"aud_{_uuid.uuid4().hex[:14]}", ctx.tenant_id, ctx.user_id, ctx.user_id, now),
        )
        subj_new, txt_new, htm_new = render_email_change_verification(
            business_name=biz_name,
            verify_url=build_verify_email_url(slug, raw_tok),
        )
        out_new = enqueue_email(
            db,
            idempotency_key=f"self_email_chg_new:{ctx.user_id}:{int(now * 1000)}",
            recipient_email=new_email,
            template_type="email_change_verification",
            subject=subj_new,
            body_text=txt_new,
            body_html=htm_new,
            tenant_id=ctx.tenant_id,
            user_id=ctx.user_id,
            sensitive_redacted=True,
        )
        outbox_ids.append(out_new["id"])

        subj_old, txt_old, htm_old = render_security_confirmation_email(
            title="Email Change Requested",
            business_name=biz_name,
            detail="A request was initiated to change your registered account email address. Your current email remains active until the new address is verified.",
        )
        out_old = enqueue_email(
            db,
            idempotency_key=f"self_email_chg_old:{ctx.user_id}:{int(now * 1000)}",
            recipient_email=user["email"],
            template_type="email_change_notice",
            subject=subj_old,
            body_text=txt_old,
            body_html=htm_old,
            tenant_id=ctx.tenant_id,
            user_id=ctx.user_id,
        )
        outbox_ids.append(out_old["id"])
        db.commit()

    for oid in outbox_ids:
        dispatch_outbox_item(store, oid)
    return {"status": "ok", "message": "Verification link sent to your new email address."}


@router.post("/auth/email-change/confirm")
async def confirm_registered_email_change(req: ConfirmEmailChangeRequest, request: Request):
    require_https(request)
    from backend.app.core.auth.activation import consume_email_change_token

    store = routes_override("get_store", get_store)()
    ip = request.client.host if request.client else ""
    return consume_email_change_token(store, raw_token=req.token, ip_address=ip)


@router.get("/auth/account-summary")
async def get_client_account_summary(ctx: TenantContext = Depends(require_auth_context)):
    """Read-only owner profile, subscription, and product summary for Client Settings."""
    from backend.app.core.subscriptions import get_latest_subscription

    store = routes_override("get_store", get_store)()
    user = store.get_user_by_id(ctx.user_id)
    tenant = store.get_tenant(ctx.tenant_id)
    sub = get_latest_subscription(store, ctx.tenant_id)
    return {
        "user": {
            "id": ctx.user_id,
            "email": ctx.email,
            "display_name": (user or {}).get("display_name", ""),
            "role": ctx.role,
            "activated": bool((user or {}).get("account_activated_at")),
        },
        "business": {
            "tenant_id": ctx.tenant_id,
            "business_name": (tenant or {}).get("business_name", ctx.tenant_id),
            "slug": (tenant or {}).get("slug") or ctx.tenant_id,
            "status": (tenant or {}).get("status", "active"),
            "entitlements": (tenant or {}).get("entitlements", []),
        },
        "subscription": sub,
        "support_email": "vajra.techworks@gmail.com",
    }
