"""
Backward-compatible API Router Aggregator for VAJRA AI.

Composes all domain routers (`auth_routes`, `review_routes`, `analytics_routes`,
`ticket_routes`, `admin_tenant_routes`, `card_routes`, `document_routes`) and
re-exports shared helpers/hooks for existing internal callers and tests.
"""

from __future__ import annotations

from fastapi import APIRouter

from backend.app.api.admin_tenant_routes import router as admin_tenant_router
from backend.app.api.analytics_routes import router as analytics_router
from backend.app.api.auth_routes import ChangePasswordRequest, router as auth_router
from backend.app.api.card_routes import router as card_router
from backend.app.api.dependencies import (
    BUSINESS_ID_REGEX,
    DATE_PARAM_REGEX,
    IMAGE_FILENAME_REGEX,
    MAX_IMAGE_SIZE_BYTES,
    MAX_LOGO_DIMENSION,
    MAX_SHARED_LOGO_SIZE_BYTES,
    MIN_LOGO_DIMENSION,
    SHARED_LOGO_FILENAME_REGEX,
    cleanup_tenant_brand_image as _cleanup_tenant_brand_image,
    detect_and_validate_raster_image as _detect_and_validate_raster_image,
    detect_image_format as _detect_image_format,
    enforce_customer_rate_limit as _enforce_customer_rate_limit,
    get_client_ip,
    resolve_request_language as _resolve_request_language,
    resolve_tenant_review_context as _resolve_tenant_review_context,
    run_inference_off_loop as _run_inference_off_loop,
    save_tenant_brand_image as _save_tenant_brand_image,
    session_ctx_meta as _session_ctx_meta,
    validate_business_id,
)
from backend.app.api.document_routes import router as document_router
from backend.app.api.review_routes import (
    PreviewSessionRegistrationRequest,
    router as review_domain_router,
)
from backend.app.api.service import review_service
from backend.app.api.ticket_routes import TicketStatusUpdateRequest, router as ticket_router
from backend.app.core.auth.auth import get_store
from backend.app.core.auth.login_rate_limit_store import (
    CF_DUMMY_FAIL_SITEKEY,
    CF_DUMMY_PASS_SITEKEY,
    SecurityStore,
    verify_turnstile_token,
)
from backend.app.core.security.security_shield import (
    SecurityEventType,
    SecuritySeverity,
    emit_security_event,
    security_shield,
)

router = APIRouter()
router.include_router(auth_router)
router.include_router(review_domain_router)
router.include_router(analytics_router)
router.include_router(ticket_router)
router.include_router(admin_tenant_router)
router.include_router(card_router)
router.include_router(document_router)

__all__ = [
    "router",
    "BUSINESS_ID_REGEX",
    "DATE_PARAM_REGEX",
    "MAX_SHARED_LOGO_SIZE_BYTES",
    "MIN_LOGO_DIMENSION",
    "MAX_LOGO_DIMENSION",
    "SHARED_LOGO_FILENAME_REGEX",
    "MAX_IMAGE_SIZE_BYTES",
    "IMAGE_FILENAME_REGEX",
    "ChangePasswordRequest",
    "PreviewSessionRegistrationRequest",
    "TicketStatusUpdateRequest",
    "validate_business_id",
    "get_client_ip",
    "review_service",
    "get_store",
    "SecurityStore",
    "verify_turnstile_token",
    "CF_DUMMY_PASS_SITEKEY",
    "CF_DUMMY_FAIL_SITEKEY",
    "security_shield",
    "emit_security_event",
    "SecurityEventType",
    "SecuritySeverity",
    "_resolve_tenant_review_context",
    "_resolve_request_language",
    "_enforce_customer_rate_limit",
    "_run_inference_off_loop",
    "_session_ctx_meta",
    "_detect_and_validate_raster_image",
    "_detect_image_format",
    "_cleanup_tenant_brand_image",
    "_save_tenant_brand_image",
]
