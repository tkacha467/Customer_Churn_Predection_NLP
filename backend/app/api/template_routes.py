"""
FastAPI Routes for Public Sanitized Business Configuration (Product A).
Resolves published Template Studio branding, styling, topics, and Google Anti-Gating compliance.
"""
import logging
from fastapi import APIRouter, HTTPException, Request, Response

from backend.app.api.template_schemas import PublicBusinessConfigResponse
from backend.app.core.auth.auth import get_store

logger = logging.getLogger("backend.app.template_routes")

template_router = APIRouter()


@template_router.get("/public/businesses/{business_id}/config", response_model=PublicBusinessConfigResponse)
async def get_public_business_config(business_id: str, request: Request, response: Response):
    """
    Returns the complete, version-aware sanitized customer review configuration.
    Resolves active published Template Studio settings, theme colors, layout presets,
    review topics, and default language with Google anti-gating compliance.
    Read-only configuration endpoint: Does NOT issue or silently renew customer sessions.
    """
    from backend.app.api.routes import _enforce_customer_rate_limit
    _enforce_customer_rate_limit("public_config", request, business_id=business_id)
    store = get_store()
    try:
        config = store.template_repo.get_public_business_config(business_id)
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        return config
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to load business configuration for '{business_id}': {e}")
        raise HTTPException(status_code=500, detail="Failed to load business configuration.")
