"""
FastAPI Routes for Product A Dynamic Restaurant Template Configuration Foundation.
Provides administrative template versioning, assignment, explicit upgrades,
and sanitized public configuration resolution.
"""
import logging
import os
import re
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse

logger = logging.getLogger("backend.app.template_routes")

from backend.app.core.auth.auth import (
    TenantContext,
    get_store,
    require_auth_context,
    require_platform_admin,
    require_tenant_access,
)
from backend.app.core.database.template_storage import TemplateNotDeployableError, get_frontend_template_manifest
from backend.app.api.document_storage import get_document_storage
from backend.app.core.entitlements.entitlements import ENTITLEMENT_REVIEW_MANAGER
from backend.app.api.template_schemas import (
    AssignTemplateRequest,
    BusinessTemplateStudioDraftRequest,
    CreateDraftVersionRequest,
    IndustryResponse,
    PublicBusinessConfigResponse,
    TemplateResponse,
    TemplateVersionResponse,
    UpdateBusinessConfigRequest,
    UpdateDraftVersionRequest,
    UpgradeAssignmentRequest,
)

template_router = APIRouter()


# ─── 1. PUBLIC ENDPOINTS (Fast, Sanitized, Version-Aware) ───────────────────
@template_router.get("/public/businesses/{business_id}/config", response_model=PublicBusinessConfigResponse)
async def get_public_business_config(business_id: str, request: Request, response: Response):
    """
    Returns the complete, version-aware sanitized customer review configuration.
    Includes exact pinned template version, theme colors, layout presets, and review topics.
    Zero-fabrication and Google anti-gating compliant (equal Google Review access across all ratings).
    Never exposes internal draft versions, audit logs, or other tenants' data.
    Read-only configuration endpoint: Does NOT issue or silently renew customer sessions.
    Customer sessions are authoritatively issued via POST /api/reviews/session.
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
    except Exception as e:
        logger.error(f"Failed to load business configuration for '{business_id}': {e}")
        raise HTTPException(status_code=500, detail="Failed to load business configuration.")


# ─── 1A. TENANT-OWNED TEMPLATE STUDIO (Product A) ───────────────────────────
@template_router.get("/businesses/{business_id}/template-studio")
async def get_business_template_studio(
    business_id: str,
    ctx: TenantContext = Depends(require_tenant_access("owner", required_entitlement=ENTITLEMENT_REVIEW_MANAGER)),
):
    """Return the template catalog plus this tenant's own draft/published design only."""
    store = get_store()
    templates = store.template_repo.list_templates()
    manifest = get_frontend_template_manifest() or {}
    manifest_templates = manifest.get("templates", {})
    enriched = []
    for item in templates:
        # This editor only exposes templates rendered by the new shared industry experience engine.
        if not str(item.get("slug") or "").startswith("business_"):
            continue
        config = item.get("configuration") or {}
        meta = manifest_templates.get(item.get("slug")) or manifest_templates.get(item.get("id")) or {}
        item["business_type"] = config.get("business_type") or item.get("industry_slug")
        item["business_type_name"] = config.get("business_type_name") or item.get("industry_name")
        item["business_type_icon"] = config.get("business_type_icon") or item.get("industry_icon")
        item["deployable"] = meta.get("deployable", not bool(config.get("preview_only")))
        item["preview_only"] = bool(meta.get("preview_only") or not item["deployable"])
        enriched.append(item)
    return {
        "business_id": ctx.tenant_id,
        "templates": enriched,
        "assignment": store.template_repo.get_active_business_assignment(ctx.tenant_id),
        "business_config": store.template_repo.get_or_create_business_config(ctx.tenant_id),
        "studio": store.template_repo.get_business_template_studio(ctx.tenant_id),
    }


@template_router.put("/businesses/{business_id}/template-studio/draft")
async def save_business_template_studio_draft(
    business_id: str,
    req: BusinessTemplateStudioDraftRequest,
    ctx: TenantContext = Depends(require_tenant_access("owner", required_entitlement=ENTITLEMENT_REVIEW_MANAGER)),
):
    """Save an unpublished owner design. The public review page continues using its previous publish."""
    store = get_store()
    try:
        payload = req.model_dump()
        allowed_asset_prefix = f"/api/public/businesses/{ctx.tenant_id}/template-studio/assets/"
        for asset_key in ("logo_url", "cover_image_url"):
            asset_url = (payload.get("branding") or {}).get(asset_key) or ""
            if asset_url and not asset_url.startswith(allowed_asset_prefix):
                raise HTTPException(status_code=422, detail=f"{asset_key} must belong to the active business.")
        result = store.template_repo.save_business_template_draft(ctx.tenant_id, payload)
        return {"status": "success", "data": result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Failed to save Product A template draft for tenant '%s'", ctx.tenant_id)
        raise HTTPException(status_code=500, detail="Failed to save template draft.") from e


@template_router.post("/businesses/{business_id}/template-studio/publish")
async def publish_business_template_studio(
    business_id: str,
    ctx: TenantContext = Depends(require_tenant_access("owner", required_entitlement=ENTITLEMENT_REVIEW_MANAGER)),
):
    """Publish the saved owner design and atomically pin the selected immutable template version."""
    store = get_store()
    try:
        result = store.template_repo.publish_business_template_draft(ctx.tenant_id, ctx.email)
        return {"status": "success", "data": result}
    except TemplateNotDeployableError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.exception("Failed to publish Product A template for tenant '%s'", ctx.tenant_id)
        raise HTTPException(status_code=500, detail="Failed to publish template.") from e


MAX_PRODUCT_A_ASSET_BYTES = 5 * 1024 * 1024
_PRODUCT_A_ASSET_NAME = re.compile(r"^(?:logo|cover)_[0-9a-f]{32}\.(?:png|jpg|webp)$")


@template_router.post("/businesses/{business_id}/template-studio/assets")
async def upload_business_template_asset(
    business_id: str,
    file: UploadFile = File(...),
    asset_type: str = Form("cover"),
    ctx: TenantContext = Depends(require_tenant_access("owner", required_entitlement=ENTITLEMENT_REVIEW_MANAGER)),
    doc_service=Depends(get_document_storage),
):
    """Store tenant-isolated Product A logo/background assets; this does not touch Product B profile media."""
    if asset_type not in {"logo", "cover"}:
        raise HTTPException(status_code=422, detail="asset_type must be 'logo' or 'cover'.")
    content = await file.read(MAX_PRODUCT_A_ASSET_BYTES + 1)
    if not content:
        raise HTTPException(status_code=422, detail="The selected image is empty.")
    if len(content) > MAX_PRODUCT_A_ASSET_BYTES:
        raise HTTPException(status_code=413, detail="Image exceeds the 5 MiB upload limit.")

    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        ext, media_type = ".png", "image/png"
    elif content.startswith(b"\xff\xd8\xff"):
        ext, media_type = ".jpg", "image/jpeg"
    elif len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        ext, media_type = ".webp", "image/webp"
    else:
        raise HTTPException(status_code=422, detail="Only valid PNG, JPEG, or WebP image files are accepted.")

    try:
        tenant_dir = doc_service._resolve_tenant_dir(ctx.tenant_id)
        assets_dir = (tenant_dir / "product_a_template_assets").resolve()
        assets_dir.mkdir(parents=True, exist_ok=True)
        if not assets_dir.is_relative_to(doc_service.storage_root):
            raise PermissionError("Tenant asset path escapes the configured storage root.")
        filename = f"{asset_type}_{uuid.uuid4().hex}{ext}"
        final_path = assets_dir / filename
        temp_path = assets_dir / f".{uuid.uuid4().hex}.tmp"
        temp_path.write_bytes(content)
        if temp_path.stat().st_size != len(content):
            raise IOError("Image write size mismatch.")
        os.replace(temp_path, final_path)
    except Exception as e:
        logger.exception("Failed to store Product A asset for tenant '%s'", ctx.tenant_id)
        raise HTTPException(status_code=500, detail="Could not store the uploaded image.") from e

    return {
        "success": True,
        "asset_type": asset_type,
        "filename": filename,
        "media_type": media_type,
        "size_bytes": len(content),
        "url": f"/api/public/businesses/{ctx.tenant_id}/template-studio/assets/{filename}",
    }


@template_router.get("/public/businesses/{business_id}/template-studio/assets/{filename}")
async def serve_business_template_asset(
    business_id: str,
    filename: str,
    doc_service=Depends(get_document_storage),
):
    """Serve only validated static image filenames from the requested tenant's Product A asset directory."""
    if not _PRODUCT_A_ASSET_NAME.fullmatch(filename):
        raise HTTPException(status_code=404, detail="Asset not found.")
    store = get_store()
    if not store.get_tenant(business_id):
        raise HTTPException(status_code=404, detail="Business not found.")
    try:
        tenant_dir = doc_service._resolve_tenant_dir(business_id)
        assets_dir = (tenant_dir / "product_a_template_assets").resolve()
        target = (assets_dir / filename).resolve()
        if not assets_dir.is_relative_to(doc_service.storage_root) or not target.is_relative_to(assets_dir):
            raise PermissionError("Invalid asset path.")
        if not target.is_file() or target.is_symlink():
            raise FileNotFoundError(filename)
    except (PermissionError, ValueError, FileNotFoundError):
        raise HTTPException(status_code=404, detail="Asset not found.")
    media_type = {"png": "image/png", "jpg": "image/jpeg", "webp": "image/webp"}[filename.rsplit(".", 1)[-1]]
    return FileResponse(
        target,
        media_type=media_type,
        headers={"Cache-Control": "public, max-age=31536000, immutable", "X-Content-Type-Options": "nosniff"},
    )


# ─── 2. PLATFORM ADMIN TEMPLATE CATALOG ENDPOINTS ────────────────────────────
@template_router.get("/platform/industries", response_model=List[IndustryResponse])
async def list_industries(admin: TenantContext = Depends(require_platform_admin)):
    """List all available platform industries (Platform Admin only)."""
    store = get_store()
    return store.template_repo.list_industries()


@template_router.get("/platform/templates", response_model=List[TemplateResponse])
async def list_templates(
    industry: Optional[str] = Query(None, description="Optional industry slug filter (e.g. restaurant)"),
    admin: TenantContext = Depends(require_platform_admin),
):
    """List active templates with their active published configurations (Platform Admin only)."""
    store = get_store()
    return store.template_repo.list_templates(industry_slug=industry)


@template_router.get("/platform/templates/{template_id}", response_model=TemplateResponse)
async def get_template(template_id: str, admin: TenantContext = Depends(require_platform_admin)):
    """Get single template definition by its ID (Platform Admin only)."""
    store = get_store()
    tpl = store.template_repo.get_template_by_id(template_id)
    if not tpl:
        raise HTTPException(status_code=404, detail=f"Template '{template_id}' not found")
    return tpl


@template_router.post("/platform/templates/{template_id}/archive")
async def archive_template(
    template_id: str,
    admin: TenantContext = Depends(require_platform_admin)
):
    """Archive a template. Archived templates cannot receive new assignments."""
    store = get_store()
    try:
        res = store.template_repo.archive_template(template_id)
        return {"status": "success", "message": f"Template '{template_id}' archived successfully", "data": res}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to archive template '{template_id}': {e}")
        raise HTTPException(status_code=500, detail="Failed to archive template.")


# ─── 3. TEMPLATE VERSION MANAGEMENT ENDPOINTS ───────────────────────────────
@template_router.get("/platform/templates/{template_id}/versions", response_model=List[TemplateVersionResponse])
async def list_template_versions(
    template_id: str,
    admin: TenantContext = Depends(require_platform_admin)
):
    """List all versions (draft, published, archived) for a specific template."""
    store = get_store()
    tpl = store.template_repo.get_template_by_id(template_id)
    if not tpl:
        raise HTTPException(status_code=404, detail=f"Template '{template_id}' not found")
    return store.template_repo.list_template_versions(template_id)


@template_router.post("/platform/templates/{template_id}/versions", response_model=Dict[str, Any])
async def create_template_draft_version(
    template_id: str,
    req: CreateDraftVersionRequest,
    admin: TenantContext = Depends(require_platform_admin)
):
    """
    Creates a new editable draft version for a template.
    Strictly validates configuration payload using Pydantic schema.
    """
    store = get_store()
    try:
        config_json = req.configuration.model_dump_json()
        res = store.template_repo.create_draft_version(
            template_id=template_id,
            version=req.version,
            configuration_json=config_json,
            created_by=admin.email
        )
        return {"status": "success", "message": f"Draft version '{req.version}' created", "data": res}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to create draft version for template '{template_id}': {e}")
        raise HTTPException(status_code=500, detail="Failed to create draft version.")


@template_router.put("/platform/templates/{template_id}/versions/{version_id}")
async def update_template_draft_version(
    template_id: str,
    version_id: str,
    req: UpdateDraftVersionRequest,
    admin: TenantContext = Depends(require_platform_admin)
):
    """
    Updates an existing draft version.
    Throws 400 Bad Request if the version is published (enforcing immutability).
    """
    store = get_store()
    try:
        config_json = req.configuration.model_dump_json()
        res = store.template_repo.update_draft_version(
            version_id=version_id,
            configuration_json=config_json
        )
        return {"status": "success", "message": f"Draft version '{version_id}' updated", "data": res}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to update draft version '{version_id}': {e}")
        raise HTTPException(status_code=500, detail="Failed to update draft version.")


@template_router.post("/platform/templates/{template_id}/versions/{version_id}/publish")
async def publish_template_version(
    template_id: str,
    version_id: str,
    admin: TenantContext = Depends(require_platform_admin)
):
    """
    Publishes a draft version, making it immutable and available for assignment.
    Requires platform administrator privileges.
    """
    store = get_store()
    try:
        res = store.template_repo.publish_version(
            version_id=version_id,
            published_by=admin.email
        )
        return {"status": "success", "message": f"Version '{version_id}' published successfully", "data": res}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to publish version '{version_id}': {e}")
        raise HTTPException(status_code=500, detail="Failed to publish version.")


# ─── 4. BUSINESS ASSIGNMENT & VERSION PINNING ENDPOINTS ──────────────────────
@template_router.get("/platform/businesses/{business_id}/assignment")
async def get_business_assignment(
    business_id: str,
    admin: TenantContext = Depends(require_platform_admin)
):
    """Get the active template assignment for a specific business."""
    store = get_store()
    assignment = store.template_repo.get_active_business_assignment(business_id)
    if not assignment:
        raise HTTPException(status_code=404, detail=f"No active template assignment found for business '{business_id}'")
    return assignment


@template_router.post("/platform/businesses/{business_id}/assign-template")
async def assign_template_to_business(
    business_id: str,
    req: AssignTemplateRequest,
    admin: TenantContext = Depends(require_platform_admin)
):
    """
    Assign a specific template (and exact published version) to a business.
    Exclusive to VRAJA Platform Administrators. Rejects draft or archived assignments.
    """
    store = get_store()
    try:
        result = store.template_repo.assign_template_to_business(
            business_id=business_id,
            template_id=req.template_id,
            version_id=req.version_id,
            assigned_by=admin.email
        )
        return {"status": "success", "message": f"Template assigned successfully to '{business_id}'", "data": result}
    except TemplateNotDeployableError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to assign template '{req.template_id}' to business '{business_id}': {e}")
        raise HTTPException(status_code=500, detail="Failed to assign template.")


@template_router.post("/platform/businesses/{business_id}/upgrade-assignment")
async def upgrade_business_assignment(
    business_id: str,
    req: UpgradeAssignmentRequest,
    admin: TenantContext = Depends(require_platform_admin)
):
    """
    Explicit administrator operation to upgrade a business's pinned version.
    Guarantees businesses never silently auto-upgrade when templates are modified.
    """
    store = get_store()
    try:
        result = store.template_repo.upgrade_business_assignment(
            business_id=business_id,
            target_version_id=req.target_version_id,
            upgraded_by=admin.email
        )
        return {"status": "success", "message": f"Assignment upgraded for '{business_id}'", "data": result}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Failed to upgrade assignment for business '{business_id}': {e}")
        raise HTTPException(status_code=500, detail="Failed to upgrade assignment.")


@template_router.put("/platform/businesses/{business_id}/template-config")
async def update_business_template_config(
    business_id: str,
    req: UpdateBusinessConfigRequest,
    admin: TenantContext = Depends(require_platform_admin)
):
    """
    Update tenant-specific styling, branding overrides, custom topics, or review link.
    """
    store = get_store()
    try:
        updated = store.template_repo.update_business_config(
            business_id=business_id,
            logo_url=req.logo_url,
            cover_image_url=req.cover_image_url,
            primary_accent=req.primary_accent,
            custom_topics=req.custom_topics,
            localized_content=req.localized_content,
            google_review_url=req.google_review_url
        )
        return {"status": "success", "data": updated}
    except Exception as e:
        logger.error(f"Failed to update template configuration for business '{business_id}': {e}")
        raise HTTPException(status_code=500, detail="Failed to update template configuration.")
