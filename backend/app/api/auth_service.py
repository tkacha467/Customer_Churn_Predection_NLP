"""Authentication, session building, tenant switching, and password management business service."""

from __future__ import annotations

import hmac
import logging
import os
import time
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, Request, Response

from backend.app.api.dependencies import canonical_tenant_id, get_client_ip, routes_override
from backend.app.core.auth.auth import (
    ADMIN_COOKIE,
    DUMMY_SCRYPT_HASH,
    OWNER_COOKIE,
    SESSION_TTL_SECONDS,
    TenantContext,
    generate_session_token,
    get_store,
    hash_password,
    hash_token,
    is_cookie_secure,
    verify_password,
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
    )


async def authenticate_owner_or_admin(
    req: OwnerLoginRequest,
    request: Request,
    response: Response,
) -> AuthSessionResponse:
    """Execute pre-auth rate limits, Turnstile challenge gate, credential verification, and session issuance."""
    client_ip = get_client_ip(request)
    normalized_email = req.email.strip().lower() if req.email else "__legacy_owner__"

    is_allowed, status_code, wait_seconds, challenge_required = await SecurityStore.evaluate_pre_auth(
        client_ip, normalized_email
    )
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

    if req.email:
        user = store.get_user_by_email(req.email)
        user_active = user is not None and user.get("is_active") == 1
        password_hash = user["password_hash"] if user_active else DUMMY_SCRYPT_HASH
        password_valid = verify_password(req.password, password_hash)

        if not user_active or not password_valid:
            cooldown, _ = await SecurityStore.record_login_failure(client_ip, normalized_email)
            headers = {"Retry-After": str(cooldown)} if cooldown > 0 else None
            raise HTTPException(status_code=401, detail="Invalid email or password", headers=headers)

        await SecurityStore.record_login_success(client_ip, normalized_email)

        memberships = store.list_user_memberships(user["id"])
        is_admin = bool(user.get("is_platform_admin", 0))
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
    else:
        expected = os.getenv("OWNER_PASSWORD", "")
        if not expected:
            raise HTTPException(status_code=503, detail="Owner sign-in is not configured on this server.")
        if not hmac.compare_digest(req.password, expected):
            cooldown, _ = await SecurityStore.record_login_failure(client_ip, normalized_email)
            headers = {"Retry-After": str(cooldown)} if cooldown > 0 else None
            raise HTTPException(status_code=401, detail="Invalid credentials", headers=headers)

        await SecurityStore.record_login_success(client_ip, normalized_email)

        user = store.get_or_create_legacy_owner()
        is_admin = bool(user.get("is_platform_admin", 0))
        active_tenant_id = "default_business"
        current_role = "owner"
        memberships = store.list_user_memberships(user["id"])
        tenant_record = store.get_tenant("default_business")
        business_name = tenant_record.get("business_name", "Nasta Ghar") if tenant_record else "Nasta Ghar"

    raw_token = generate_session_token()
    token_hash = hash_token(raw_token)
    expires_at = time.time() + SESSION_TTL_SECONDS
    store.create_session(
        token_hash=token_hash,
        user_id=user["id"],
        active_tenant_id=active_tenant_id,
        expires_at=expires_at,
        ip_address=client_ip,
        user_agent=request.headers.get("user-agent", ""),
    )

    target_cookie = ADMIN_COOKIE if (req.session_scope == "admin" and is_admin) else OWNER_COOKIE
    response.set_cookie(
        target_cookie,
        raw_token,
        max_age=SESSION_TTL_SECONDS,
        httponly=True,
        secure=is_cookie_secure(),
        samesite="lax",
        path="/",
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

    token = request.cookies.get(OWNER_COOKIE)
    if not token:
        auth_header = request.headers.get("authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:].strip()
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
    """Verify current password and update password hash via UserRepository."""
    if len(new_password) < 8:
        raise HTTPException(status_code=400, detail="New password must be at least 8 characters long.")

    store = routes_override("get_store", get_store)()
    user = store.get_user_by_id(ctx.user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User account not found.")

    if not verify_password(current_password, user["password_hash"]):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")

    new_hash = hash_password(new_password)
    if not store.update_user_password(ctx.user_id, new_hash):
        raise HTTPException(status_code=404, detail="User account not found.")
    return {"status": "success", "message": "Password updated successfully."}
