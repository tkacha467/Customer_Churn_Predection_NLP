"""Authentication and session HTTP routes."""

from __future__ import annotations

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
    OWNER_COOKIE,
    TenantContext,
    check_csrf_origin,
    get_optional_auth_context,
    get_store,
    hash_token,
    is_cookie_secure,
    require_auth_context,
)
from backend.app.schemas import (
    AuthSessionResponse,
    OwnerLoginRequest,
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


@router.post("/auth/login", response_model=AuthSessionResponse)
async def owner_login(req: OwnerLoginRequest, request: Request, response: Response):
    return await authenticate_owner_or_admin(req, request, response)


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
    ctx = get_optional_auth_context(request, prefer_admin=prefer_admin, strict_scope=strict_scope)
    if not ctx or (prefer_admin and not ctx.is_platform_admin):
        return AuthSessionResponse(
            authenticated=False,
            user=None,
            active_tenant=None,
            available_tenants=[],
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
    )


@router.post("/auth/logout")
async def owner_logout(
    request: Request,
    response: Response,
    scope: Optional[str] = Query(None, description="Optional logout scope: 'owner' or 'admin'"),
):
    norm_scope = (scope or "").strip().lower()
    if norm_scope == "admin":
        cookie_targets = (ADMIN_COOKIE,)
    elif norm_scope == "owner":
        cookie_targets = (OWNER_COOKIE,)
    else:
        cookie_targets = (OWNER_COOKIE, ADMIN_COOKIE)

    store = routes_override("get_store", get_store)()
    for cookie_name in cookie_targets:
        tok = request.cookies.get(cookie_name)
        if tok:
            store.revoke_session(hash_token(tok))
        response.delete_cookie(
            cookie_name,
            path="/",
            httponly=True,
            secure=is_cookie_secure(),
            samesite="lax",
        )

    auth_header = request.headers.get("authorization", "")
    if auth_header.startswith("Bearer "):
        bearer_tok = auth_header[7:].strip()
        if bearer_tok:
            store.revoke_session(hash_token(bearer_tok))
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
    ctx: TenantContext = Depends(require_auth_context),
):
    return change_user_password(ctx, req.current_password, req.new_password)
