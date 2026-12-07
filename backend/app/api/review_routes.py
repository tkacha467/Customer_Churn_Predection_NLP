"""Customer review generation, validation, session bootstrap, and Product A config HTTP routes."""

from __future__ import annotations

import logging
import os
import time
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel

from backend.app.api.dependencies import (
    canonical_tenant_id,
    enforce_customer_rate_limit,
    get_client_ip,
    resolve_request_language,
    resolve_tenant_review_context,
    routes_override,
    run_inference_off_loop,
    session_ctx_meta,
    validate_business_id,
)
from backend.app.api.service import review_service
from backend.app.core.auth.auth import (
    TenantContext,
    create_preview_token,
    get_optional_auth_context,
    get_store,
    require_auth_context,
    require_tenant_access,
    verify_preview_token,
)
from backend.app.core.auth.customer_session import (
    CustomerSessionContext,
    create_customer_session,
    is_customer_session_enforced,
    require_customer_session,
    sanitize_table_metadata,
)
from backend.app.core.database.storage import ReviewStore
from backend.app.core.entitlements.entitlements import (
    ENTITLEMENT_REVIEW_MANAGER,
    check_tenant_entitlement,
)
from backend.app.core.inference.resource_guard import (
    InferenceOverloadError,
    InferenceTimeoutError,
    SessionExpiredWhileQueuedError,
)
from backend.app.core.security.security_shield import security_shield
from backend.app.core.tenants.google_reviews import google_review_manager
from backend.app.schemas import (
    AvailableIndustriesResponse,
    BusinessConfigUpdateRequest,
    BusinessReviewLinkResponse,
    IndustryConfigResponse,
    IndustrySummaryItem,
    ManagerReplyRequest,
    ManagerReplyResponse,
    PreviewTokenRequest,
    PreviewTokenResponse,
    ReviewGenerateRequest,
    ReviewGenerateResponse,
    ReviewIdeasRequest,
    ReviewIdeasResponse,
    ReviewSessionCreateRequest,
    ReviewSessionResponse,
    ReviewValidateRequest,
    ReviewValidateResponse,
    TerminologySchema,
)

logger = logging.getLogger(__name__)
router = APIRouter()


class PreviewSessionRegistrationRequest(BaseModel):
    business_id: str
    session_id: str


def _assert_session_business_match(session_ctx: Optional[CustomerSessionContext], business_id: str) -> None:
    if is_customer_session_enforced() and session_ctx and getattr(session_ctx, "token", "") != "legacy_test_bypass_token":
        alias_matches = (
            session_ctx.business_id == business_id
            or (
                session_ctx.business_id in ("default_business", "nasta_ghar", "nasta-ghar")
                and business_id in ("default_business", "nasta_ghar", "nasta-ghar")
            )
        )
        if not alias_matches:
            raise HTTPException(status_code=403, detail="Customer session does not match requested business.")


@router.post("/reviews/ideas", response_model=ReviewIdeasResponse)
async def get_review_ideas(
    req: ReviewIdeasRequest,
    request: Request,
    session_ctx: Optional[CustomerSessionContext] = Depends(require_customer_session),
):
    _assert_session_business_match(session_ctx, req.business_id)
    resolve_request_language(req, request)
    enforce_customer_rate_limit("ideas", request, business_id=req.business_id, session_ctx=session_ctx)
    info = resolve_tenant_review_context(req.business_id, endpoint="ideas")
    sess_jti, sess_exp = session_ctx_meta(session_ctx)
    canonical_tenant = getattr(session_ctx, "tenant_id", None) or canonical_tenant_id(req.business_id)
    svc = routes_override("review_service", review_service)
    try:
        return await run_inference_off_loop(
            request,
            lambda is_disc: svc.generate_ideas(
                req,
                resolved_industry=info.get("industry_id"),
                resolved_business_name=info.get("business_name"),
                effective_topics=info.get("topics"),
                tenant_id=canonical_tenant,
                session_jti=sess_jti,
                session_expires_at=sess_exp,
                is_disconnected=is_disc,
                request_host=request.headers.get("host") or request.url.hostname,
            ),
        )
    except HTTPException:
        raise
    except SessionExpiredWhileQueuedError as e:
        raise HTTPException(
            status_code=401,
            detail={"error_code": e.error_code, "message": str(e)},
            headers={"Cache-Control": "no-store"},
        )
    except (InferenceOverloadError, InferenceTimeoutError) as e:
        raise HTTPException(
            status_code=503,
            detail={"error_code": getattr(e, "error_code", "INFERENCE_OVERLOADED"), "message": str(e)},
            headers={"Retry-After": str(getattr(e, "retry_after", 5))},
        )
    except Exception as e:
        print(f"[ReviewAssistant] Ideas error: {e}")
        raise HTTPException(status_code=500, detail="Could not generate review ideas right now. Please try again.")


@router.post("/reviews/generate", response_model=ReviewGenerateResponse)
async def generate_review(
    req: ReviewGenerateRequest,
    request: Request,
    session_ctx: Optional[CustomerSessionContext] = Depends(require_customer_session),
):
    _assert_session_business_match(session_ctx, req.business_id)
    resolve_request_language(req, request)
    client_ip = get_client_ip(request)
    enforce_customer_rate_limit("generate", request, business_id=req.business_id, session_ctx=session_ctx)
    info = resolve_tenant_review_context(req.business_id, endpoint="generate")
    sess_jti, sess_exp = session_ctx_meta(session_ctx)
    canonical_tenant = getattr(session_ctx, "tenant_id", None) or canonical_tenant_id(req.business_id)
    svc = routes_override("review_service", review_service)
    try:
        return await run_inference_off_loop(
            request,
            lambda is_disc: svc.generate_review(
                req,
                client_key=client_ip,
                resolved_industry=info.get("industry_id"),
                resolved_business_name=info.get("business_name"),
                effective_topics=info.get("topics"),
                tenant_id=canonical_tenant,
                session_jti=sess_jti,
                session_expires_at=sess_exp,
                is_disconnected=is_disc,
                request_host=request.headers.get("host") or request.url.hostname,
            ),
        )
    except HTTPException:
        raise
    except SessionExpiredWhileQueuedError as e:
        raise HTTPException(
            status_code=401,
            detail={"error_code": e.error_code, "message": str(e)},
            headers={"Cache-Control": "no-store"},
        )
    except (InferenceOverloadError, InferenceTimeoutError) as e:
        raise HTTPException(
            status_code=503,
            detail={"error_code": getattr(e, "error_code", "INFERENCE_OVERLOADED"), "message": str(e)},
            headers={"Retry-After": str(getattr(e, "retry_after", 5))},
        )
    except Exception as e:
        print(f"[ReviewAssistant] Error: {e}")
        raise HTTPException(status_code=500, detail="Review drafting is momentarily busy. Please try again shortly.")


@router.post("/reviews/validate", response_model=ReviewValidateResponse)
async def validate_review(
    req: ReviewValidateRequest,
    request: Request,
    session_ctx: Optional[CustomerSessionContext] = Depends(require_customer_session),
):
    biz_id = getattr(session_ctx, "business_id", None) if session_ctx else None
    sess_jti, sess_exp = session_ctx_meta(session_ctx)
    canonical_tenant = getattr(session_ctx, "tenant_id", None) or (canonical_tenant_id(biz_id) if biz_id else biz_id)
    enforce_customer_rate_limit("validate", request, business_id=biz_id, session_ctx=session_ctx)
    svc = routes_override("review_service", review_service)
    try:
        return await run_inference_off_loop(
            request,
            lambda is_disc: svc.validate_review(
                req,
                business_id=biz_id,
                tenant_id=canonical_tenant,
                session_jti=sess_jti,
                session_expires_at=sess_exp,
                is_disconnected=is_disc,
            ),
        )
    except SessionExpiredWhileQueuedError as e:
        raise HTTPException(
            status_code=401,
            detail={"error_code": e.error_code, "message": str(e)},
            headers={"Cache-Control": "no-store"},
        )
    except (InferenceOverloadError, InferenceTimeoutError) as e:
        raise HTTPException(
            status_code=503,
            detail={"error_code": getattr(e, "error_code", "INFERENCE_OVERLOADED"), "message": str(e)},
            headers={"Retry-After": str(getattr(e, "retry_after", 5))},
        )
    except Exception as e:
        print(f"[ReviewAssistant] Validation error: {e}")
        raise HTTPException(status_code=500, detail="Validation failed. Please verify the review text.")


@router.post("/reviews/preview-token", response_model=PreviewTokenResponse)
@router.get("/reviews/preview-token", response_model=PreviewTokenResponse)
async def issue_preview_token(
    business_id: Optional[str] = None,
    req: Optional[PreviewTokenRequest] = None,
    ctx: TenantContext = Depends(require_tenant_access("staff", required_entitlement=ENTITLEMENT_REVIEW_MANAGER)),
):
    raw_id = (req.business_id if req and req.business_id else None) or business_id or ctx.tenant_id
    valid_id = validate_business_id(raw_id)
    target_id = canonical_tenant_id(valid_id)

    if not ctx.is_platform_admin and ctx.tenant_id != target_id:
        raise HTTPException(status_code=403, detail="Cannot issue preview token for an unrelated tenant.")

    try:
        token = create_preview_token(
            tenant_id=target_id,
            user_id=ctx.user_id,
            role=ctx.role,
            is_admin=ctx.is_platform_admin,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Preview signing key is not configured for this environment.") from exc

    traffic_src = "internal_admin" if ctx.is_platform_admin else "preview"
    return PreviewTokenResponse(
        preview_token=token,
        traffic_source=traffic_src,
        tenant_id=target_id,
        expires_at=time.time() + 7200,
    )


@router.get("/reviews/preview-events")
async def list_preview_events_endpoint(
    business_id: Optional[str] = None,
    ctx: TenantContext = Depends(require_tenant_access("staff", required_entitlement=ENTITLEMENT_REVIEW_MANAGER)),
    store: ReviewStore = Depends(get_store),
):
    target = business_id or ctx.tenant_id
    valid_id = validate_business_id(target)
    target_id = canonical_tenant_id(valid_id)
    return {"events": store.list_preview_events(target_id)}


@router.post("/reviews/preview-session")
async def register_preview_session(
    payload: PreviewSessionRegistrationRequest,
    request: Request,
    ctx: TenantContext = Depends(require_auth_context),
):
    valid_id = validate_business_id(payload.business_id)
    if not ctx.is_platform_admin and ctx.tenant_id != valid_id:
        raise HTTPException(status_code=403, detail="Cross-tenant preview session registration forbidden.")

    security_shield.register_preview_session(
        session_id=payload.session_id,
        tenant_id=valid_id,
        user_id=ctx.user_id,
    )
    svc = routes_override("review_service", review_service)
    svc.record_session(
        session_id=payload.session_id,
        business_id=valid_id,
        traffic_source="preview",
    )
    return {
        "status": "registered",
        "is_preview": True,
        "session_id": payload.session_id,
        "business_id": valid_id,
    }


@router.post("/reviews/session", response_model=ReviewSessionResponse)
async def create_review_session(req: ReviewSessionCreateRequest, request: Request, response: Response):
    valid_id = validate_business_id(req.business_id)
    enforce_customer_rate_limit("session_bootstrap", request, business_id=valid_id)
    resolve_tenant_review_context(valid_id)
    store = routes_override("get_store", get_store)()
    if not store.tenant_exists(valid_id):
        raise HTTPException(status_code=404, detail=f"Business '{valid_id}' not found.")
    tenant = store.get_tenant(valid_id)
    if tenant and tenant.get("status") != "active":
        raise HTTPException(status_code=403, detail=f"Business '{valid_id}' is inactive or suspended.")
    if not check_tenant_entitlement(valid_id, ENTITLEMENT_REVIEW_MANAGER):
        raise HTTPException(
            status_code=403,
            detail=f"Module '{ENTITLEMENT_REVIEW_MANAGER}' is not enabled for business '{valid_id}'.",
        )

    target_id = canonical_tenant_id(valid_id)
    traffic_source = "customer"
    verified_token = None

    raw_token = (
        req.preview_token
        or request.headers.get("x-preview-token")
        or request.query_params.get("preview_token")
    )
    if raw_token:
        verified_payload = verify_preview_token(raw_token)
        if verified_payload:
            token_tenant = verified_payload.get("tenant_id")
            if verified_payload.get("is_admin") or token_tenant == target_id:
                traffic_source = verified_payload.get("traffic_source", "preview")
                verified_token = raw_token

    if traffic_source == "customer":
        auth_ctx = get_optional_auth_context(request)
        if auth_ctx:
            is_admin_ctx = bool(auth_ctx.is_platform_admin)
            if is_admin_ctx or auth_ctx.tenant_id == target_id:
                traffic_source = "internal_admin" if is_admin_ctx else "preview"
                try:
                    verified_token = create_preview_token(
                        target_id, auth_ctx.user_id, auth_ctx.role, is_admin=is_admin_ctx
                    )
                except RuntimeError as exc:
                    env_name = os.getenv("ENVIRONMENT", "").strip().lower()
                    if env_name in ("production", "staging"):
                        raise HTTPException(
                            status_code=503,
                            detail="Preview signing key is not configured for this environment.",
                        ) from exc
                    logger.warning(
                        f"Optional preview_token signing skipped in '{env_name or 'unconfigured'}' "
                        f"environment (session traffic_source='{traffic_source}' remains enforced server-side): {exc}"
                    )

    session_id = str(uuid.uuid4())
    is_preview_session = traffic_source in ("preview", "internal_admin")
    safe_table = sanitize_table_metadata(req.table_number)
    svc = routes_override("review_service", review_service)

    svc.record_session(
        session_id=session_id,
        business_id=valid_id,
        traffic_source=traffic_source,
        table_number=safe_table,
        dining_type=req.dining_type,
        ttl_seconds=240.0,
    )
    svc.record_event(
        "session_created",
        session_id=session_id,
        metadata={
            "business_id": valid_id,
            "table_number": safe_table,
            "table_verified": False,
            "dining_type": req.dining_type,
            "traffic_source": traffic_source,
            "is_preview": is_preview_session,
        },
        tenant_id=valid_id,
        traffic_source=traffic_source,
        request_host=request.headers.get("host") or request.url.hostname,
    )

    c_token, c_ctx = create_customer_session(
        business_id=valid_id,
        tenant_id=valid_id,
        table_number=safe_table,
    )

    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
    response.headers["Pragma"] = "no-cache"

    return ReviewSessionResponse(
        session_id=session_id,
        business_id=valid_id,
        table_number=safe_table,
        created_at=str(time.time()),
        traffic_source=traffic_source,
        is_preview=is_preview_session,
        preview_token=verified_token,
        expires_at=float(c_ctx.expires_at),
        expires_in=int(c_ctx.ttl_seconds),
        customer_session_token=c_token,
    )


@router.get("/businesses/{business_id}/review-link", response_model=BusinessReviewLinkResponse)
async def get_business_review_link(business_id: str, request: Request):
    valid_id = validate_business_id(business_id)
    enforce_customer_rate_limit("public_config", request, business_id=valid_id)
    info = resolve_tenant_review_context(valid_id, endpoint="review-link")
    raw_term = info.get("terminology")
    term_dict = None
    if raw_term is not None:
        if hasattr(raw_term, "__dataclass_fields__"):
            from dataclasses import asdict
            term_dict = asdict(raw_term)
        elif isinstance(raw_term, dict):
            term_dict = raw_term

    from backend.app.core.tenants.google_reviews import is_safe_google_review_url
    raw_review_url = info.get("review_url", "")
    safe_review_url = raw_review_url if is_safe_google_review_url(raw_review_url) else "https://maps.google.com"
    is_conf = info.get("is_configured", False) if safe_review_url == raw_review_url else False

    ind_id = info.get("industry_id", "restaurant")
    if ind_id == "restaurant":
        tp_label = "Table Number"
        tp_placeholder = "e.g. Table 4"
    elif ind_id == "hotel":
        tp_label = "Room / Suite Number"
        tp_placeholder = "e.g. Room 302"
    else:
        tp_label = (term_dict or {}).get("touchpoint_noun", "Location")
        raw_ph = (term_dict or {}).get("touchpoint_placeholder", "Counter")
        tp_placeholder = raw_ph if raw_ph.lower().startswith("e.g.") else f"e.g. {raw_ph}"

    return BusinessReviewLinkResponse(
        business_id=valid_id,
        platform=info.get("platform", "google"),
        review_url=safe_review_url,
        is_configured=is_conf,
        business_name=info.get("business_name", "Nasta Ghar"),
        branch=info.get("branch", ""),
        category=info.get("category", "Breakfast & Snacks"),
        industry_id=ind_id,
        description=info.get("description", "Authentic homestyle breakfast, chai, and snacks in Rajkot."),
        topics=info.get("topics", []),
        primary_accent=info.get("primary_accent", "#f97316"),
        domain=info.get("domain", ""),
        entitlements=info.get("entitlements", ["review_manager", "digital_card"]),
        logo_path=info.get("logo_path", ""),
        terminology=term_dict,
        touchpoint_label=tp_label,
        touchpoint_placeholder=tp_placeholder,
        allow_ai_ideas=not bool(info.get("is_restricted", False)),
    )


@router.get("/businesses/{business_id}/entitlements")
async def get_business_entitlements(business_id: str):
    valid_id = validate_business_id(business_id)
    info = google_review_manager.get_review_url(valid_id)
    if not info:
        raise HTTPException(status_code=404, detail=f"Business '{valid_id}' not found.")
    return {
        "business_id": valid_id,
        "entitlements": info.get("entitlements", ["review_manager", "digital_card"]),
        "status": info.get("status", "active"),
    }


@router.get("/businesses/by-domain/{domain}", response_model=BusinessReviewLinkResponse)
async def get_business_by_domain(domain: str):
    store = routes_override("get_store", get_store)()
    clean_domain = domain.strip().lower()
    tenant = store.get_tenant_by_domain(clean_domain)
    if not tenant:
        raise HTTPException(status_code=404, detail=f"No active business mapped to domain '{clean_domain}'.")
    info = google_review_manager.get_review_url(tenant["id"])
    if not info:
        raise HTTPException(status_code=404, detail=f"Business configuration for '{tenant['id']}' not found.")
    if info.get("status") != "active":
        raise HTTPException(status_code=403, detail=f"Business '{tenant['id']}' is inactive or suspended.")
    if not check_tenant_entitlement(tenant["id"], ENTITLEMENT_REVIEW_MANAGER):
        raise HTTPException(
            status_code=403,
            detail=f"Module '{ENTITLEMENT_REVIEW_MANAGER}' is not enabled for business '{tenant['id']}'.",
        )
    return BusinessReviewLinkResponse(
        business_id=tenant["id"],
        platform=info.get("platform", "google"),
        review_url=info.get("review_url", ""),
        is_configured=info.get("is_configured", False),
        business_name=info.get("business_name", tenant.get("business_name", "")),
        branch=info.get("branch", ""),
        category=info.get("category", "Cafe"),
        description=info.get("description", ""),
        topics=info.get("topics", []),
        primary_accent=info.get("primary_accent", "#f97316"),
        domain=tenant.get("domain", ""),
        entitlements=info.get("entitlements", ["review_manager", "digital_card"]),
        logo_path=info.get("logo_path", "") or tenant.get("logo_path", ""),
    )


@router.post("/reviews/manager-reply", response_model=ManagerReplyResponse)
async def generate_manager_reply(
    req: ManagerReplyRequest,
    _: TenantContext = Depends(require_tenant_access("manager", required_entitlement="review_manager")),
):
    try:
        svc = routes_override("review_service", review_service)
        return svc.generate_manager_reply(req)
    except Exception as e:
        print(f"[ReviewAssistant] GM reply error: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate manager response.")


@router.post("/businesses/{business_id}/config", response_model=BusinessReviewLinkResponse)
async def update_business_config(
    business_id: str,
    cfg: BusinessConfigUpdateRequest,
    ctx: TenantContext = Depends(require_tenant_access("owner", required_entitlement=ENTITLEMENT_REVIEW_MANAGER)),
):
    valid_id = validate_business_id(business_id)
    if "primary_accent" in cfg.model_fields_set and not ctx.is_platform_admin:
        raise HTTPException(
            status_code=403,
            detail="Theme and appearance settings are managed exclusively by VAJRA AI Platform Admin.",
        )
    effective_entitlements = cfg.entitlements if ctx.is_platform_admin else None

    effective_industry = None
    if cfg.industry_id is not None and cfg.industry_id.strip():
        norm_ind = cfg.industry_id.strip().lower()
        if norm_ind == "healthcare":
            raise HTTPException(
                status_code=400,
                detail="Healthcare onboarding is disabled in production pending regulatory compliance and privacy review.",
            )
        from backend.app.core.industry_registry import CANONICAL_INDUSTRIES
        if norm_ind not in CANONICAL_INDUSTRIES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid industry_id '{cfg.industry_id}'. Must be a registered industry.",
            )
        effective_industry = norm_ind

    info = google_review_manager.update_business_config(
        business_id=valid_id,
        google_review_url=cfg.google_review_url,
        business_name=cfg.business_name,
        branch=cfg.branch,
        category=cfg.category,
        description=cfg.description,
        topics=cfg.topics,
        primary_accent=cfg.primary_accent,
        domain=cfg.domain,
        entitlements=effective_entitlements,
        industry_id=effective_industry,
    )
    if ctx.is_platform_admin and "primary_accent" in cfg.model_fields_set and cfg.primary_accent is not None:
        routes_override("get_store", get_store)().template_repo.update_business_config(
            business_id=valid_id,
            primary_accent=cfg.primary_accent,
        )
    from backend.app.core.tenants.google_reviews import is_safe_google_review_url
    raw_review_url = info.get("review_url", "")
    safe_review_url = raw_review_url if is_safe_google_review_url(raw_review_url) else "https://maps.google.com"
    is_conf = info.get("is_configured", False) if safe_review_url == raw_review_url else False

    return BusinessReviewLinkResponse(
        business_id=valid_id,
        platform=info.get("platform", "google"),
        review_url=safe_review_url,
        is_configured=is_conf,
        business_name=info.get("business_name", "Nasta Ghar"),
        branch=info.get("branch", ""),
        category=info.get("category", "Breakfast & Snacks"),
        industry_id=info.get("industry_id", "restaurant"),
        description=info.get("description", "Authentic homestyle breakfast, chai, and snacks in Rajkot."),
        topics=info.get("topics", []),
        primary_accent=info.get("primary_accent", "#f97316"),
        domain=info.get("domain", ""),
        entitlements=info.get("entitlements", ["review_manager", "digital_card"]),
        logo_path=info.get("logo_path", ""),
    )


@router.get("/businesses/{business_id}/industry-config", response_model=IndustryConfigResponse)
async def get_business_industry_config(
    business_id: str,
    ctx: TenantContext = Depends(require_tenant_access("staff", required_entitlement=ENTITLEMENT_REVIEW_MANAGER)),
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    target_id = ctx.tenant_id

    tenant = store.get_tenant(target_id)
    if not tenant:
        raise HTTPException(status_code=404, detail=f"Business '{valid_id}' not found.")
    if tenant.get("status") != "active":
        raise HTTPException(status_code=403, detail=f"Business '{valid_id}' is inactive or suspended.")

    from backend.app.core.industry_registry import resolve_effective_topics, resolve_industry

    explicit_ind = tenant.get("industry_id")
    category = tenant.get("category", "")
    ind_def = resolve_industry(category=category, explicit_industry_id=explicit_ind)

    tenant_topics = tenant.get("topics")
    has_custom = bool(tenant_topics and len(tenant_topics) > 0)
    effective_topics = resolve_effective_topics(tenant_topics, ind_def.industry_id)

    return IndustryConfigResponse(
        business_id=valid_id,
        industry_id=ind_def.industry_id,
        industry_name=ind_def.display_name,
        description=ind_def.description,
        subcategory=category if category else ind_def.default_subcategory,
        subcategories=ind_def.subcategories,
        terminology=TerminologySchema(
            customer_noun_singular=ind_def.terminology.customer_noun_singular,
            customer_noun_plural=ind_def.terminology.customer_noun_plural,
            touchpoint_noun=ind_def.terminology.touchpoint_noun,
            touchpoint_placeholder=ind_def.terminology.touchpoint_placeholder,
            disclaimer_noun=ind_def.terminology.disclaimer_noun,
            private_feedback_title=ind_def.terminology.private_feedback_title,
        ),
        default_topics=ind_def.default_topics,
        effective_topics=effective_topics,
        has_custom_topics=has_custom,
        configuration_version=ind_def.configuration_version,
        available_features=ind_def.available_features,
        analytics_labels=ind_def.analytics_labels,
        is_unclassified=bool(ind_def.industry_id == "unclassified"),
    )


@router.get("/industries", response_model=AvailableIndustriesResponse)
async def list_available_industries(_: TenantContext = Depends(require_auth_context)):
    from backend.app.core.industry_registry import get_available_industries
    items = get_available_industries()
    return AvailableIndustriesResponse(
        industries=[IndustrySummaryItem(**item) for item in items],
        count=len(items),
    )
