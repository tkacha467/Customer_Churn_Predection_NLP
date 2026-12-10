"""Digital Business Card, Shared Business Profile, and Card Studio HTTP routes."""

from __future__ import annotations

import hashlib
import os
import time
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile

from backend.app.api.dependencies import (
    MAX_SHARED_LOGO_SIZE_BYTES,
    SHARED_LOGO_FILENAME_REGEX,
    canonical_tenant_id,
    detect_and_validate_raster_image,
    validate_business_id,
)
from backend.app.api.document_storage import DocumentStorageService, get_document_storage
from backend.app.core.auth.auth import (
    TenantContext,
    get_store,
    require_auth_context,
    require_platform_admin,
    require_tenant_access,
)
from backend.app.core.database.storage import ReviewStore
from backend.app.core.entitlements.entitlements import (
    ENTITLEMENT_DIGITAL_CARD,
    ENTITLEMENT_REVIEW_MANAGER,
    check_tenant_entitlement,
)
from backend.app.schemas import (
    BusinessProfileResponse,
    BusinessProfileUpdateRequest,
    CardStudioResetRequest,
    CardStudioSaveRequest,
    PublicDigitalCardResponse,
    PublicDocumentItem,
    SharedBusinessLogoUploadResponse,
    SharedBusinessProfileResponse,
    SharedBusinessProfileUpdateRequest,
)

router = APIRouter()

PROTECTED_PROFILE_APPEARANCE_FIELDS = frozenset({
    "cover_image_path",
    "background_preset",
    "overlay_opacity",
    "primary_accent",
})

_RASTER_MEDIA_MAP = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


def _cleanup_superseded_shared_logo_file(
    *,
    store: ReviewStore,
    doc_service: DocumentStorageService,
    target_id: str,
    old_logo_path: str,
    new_filename: str = "",
) -> None:
    """Unlinks a superseded shared logo unless it is still referenced by a studio config."""
    if not old_logo_path or "/shared-profile/logo/" not in old_logo_path:
        return
    old_filename = old_logo_path.split("/")[-1]
    if not SHARED_LOGO_FILENAME_REGEX.match(old_filename) or old_filename == new_filename:
        return
    if store.studio_repo.is_asset_url_referenced(target_id, old_logo_path):
        return
    clean_tenant = canonical_tenant_id(target_id)
    logos_dir = (doc_service._resolve_tenant_dir(clean_tenant) / "logos").resolve()
    old_file = (logos_dir / old_filename).resolve()
    if old_file.is_file() and not old_file.is_symlink() and old_file.is_relative_to(logos_dir):
        try:
            old_file.unlink()
        except OSError:
            pass


def _serve_logo_response(
    target_id: str,
    filename: str,
    doc_service: DocumentStorageService,
    cache_control: str,
) -> Response:
    if not SHARED_LOGO_FILENAME_REGEX.match(filename):
        raise HTTPException(status_code=404, detail="Shared logo file not found.")

    tenant_dir = doc_service._resolve_tenant_dir(target_id)
    logos_dir = (tenant_dir / "logos").resolve()
    file_path = (logos_dir / filename).resolve()

    if not file_path.is_relative_to(logos_dir) or not file_path.is_file() or file_path.is_symlink():
        raise HTTPException(status_code=404, detail="Shared logo file not found.")

    media_type = _RASTER_MEDIA_MAP.get(file_path.suffix.lower(), "application/octet-stream")
    return Response(
        content=file_path.read_bytes(),
        media_type=media_type,
        headers={
            "Content-Type": media_type,
            "Cache-Control": cache_control,
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/businesses/{business_id}/card", response_model=PublicDigitalCardResponse)
async def get_public_digital_card(
    business_id: str,
    response: Response,
    store: ReviewStore = Depends(get_store),
    doc_service: DocumentStorageService = Depends(get_document_storage),
):
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)

    tenant = store.get_tenant(target_id)
    if not tenant or tenant.get("status") != "active":
        raise HTTPException(status_code=404, detail="Business card not found or not published.")

    if not check_tenant_entitlement(target_id, ENTITLEMENT_DIGITAL_CARD):
        raise HTTPException(status_code=404, detail="Business card not found or not published.")

    profile = store.get_business_profile(target_id)
    if not profile or not profile.get("is_published"):
        raise HTTPException(status_code=404, detail="Business card not found or not published.")

    raw_docs = doc_service.list_documents(target_id, published_only=True)
    doc_items = [
        PublicDocumentItem(
            id=d["id"],
            document_type=d["document_type"],
            display_name=d["display_name"],
            file_size_bytes=d["file_size_bytes"],
            mime_type=d.get("mime_type", "application/pdf"),
            download_url=f"/api/businesses/{valid_id}/documents/{d['id']}/file",
        )
        for d in raw_docs
    ]

    display_name = (profile.get("display_name") or "").strip()
    business_name = display_name if display_name else tenant.get("business_name", valid_id)
    category = (profile.get("category") or tenant.get("category", "")).strip()

    show_review = bool(profile.get("show_review_button", True)) and check_tenant_entitlement(target_id, ENTITLEMENT_REVIEW_MANAGER)
    google_review_url = tenant.get("review_url", "") if show_review else ""
    primary_accent = profile.get("primary_accent") or tenant.get("primary_accent") or "#078BFF"

    return PublicDigitalCardResponse(
        tenant_id=valid_id,
        business_name=business_name,
        display_name=display_name,
        category=category,
        description=profile.get("description") or tenant.get("description", ""),
        primary_accent=primary_accent,
        tagline=profile.get("tagline", ""),
        opening_hours=profile.get("opening_hours", ""),
        welcome_message=profile.get("welcome_message", ""),
        email=profile.get("email", ""),
        phone_number=profile.get("phone_number", ""),
        website_url=profile.get("website_url", ""),
        address=profile.get("address", ""),
        map_url=profile.get("map_url", ""),
        whatsapp_url=profile.get("whatsapp_url", ""),
        whatsapp_group_url=profile.get("whatsapp_group_url", ""),
        instagram_url=profile.get("instagram_url", ""),
        facebook_url=profile.get("facebook_url", ""),
        youtube_url=profile.get("youtube_url", ""),
        linkedin_url=profile.get("linkedin_url", ""),
        logo_path=profile.get("logo_path", ""),
        cover_image_path=profile.get("cover_image_path", ""),
        background_preset=profile.get("background_preset", ""),
        overlay_opacity=float(profile.get("overlay_opacity") if profile.get("overlay_opacity") is not None else 0.75),
        custom_links=profile.get("custom_links", []),
        show_review_button=show_review,
        google_review_url=google_review_url,
        documents=doc_items,
        card_studio=profile.get("card_studio"),
    )


@router.get("/platform/businesses/{business_id}/card-studio")
async def get_card_studio_admin(
    business_id: str,
    _: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    try:
        return store.get_card_studio_state(valid_id)
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.put("/platform/businesses/{business_id}/card-studio/draft")
async def save_card_studio_draft_admin(
    business_id: str,
    req: CardStudioSaveRequest,
    _: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    profile_updates = req.profile.model_dump(exclude_unset=True) if req.profile else {}
    profile_updates.pop("is_published", None)
    try:
        return store.save_card_studio_draft(
            tenant_id=valid_id,
            profile_updates=profile_updates,
            studio_config=req.studio_config,
        )
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/platform/businesses/{business_id}/card-studio/publish")
async def publish_card_studio_admin(
    business_id: str,
    req: CardStudioSaveRequest,
    _: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    profile_updates = req.profile.model_dump(exclude_unset=True) if req.profile else {}
    try:
        return store.publish_card_studio(
            tenant_id=valid_id,
            profile_updates=profile_updates,
            studio_config=req.studio_config,
        )
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/platform/businesses/{business_id}/card-studio/reset-default")
async def reset_card_studio_default_admin(
    business_id: str,
    req: Optional[CardStudioResetRequest] = None,
    _: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    try:
        return store.reset_card_studio_default(
            tenant_id=valid_id,
            template_id=(req.template_id if req and req.template_id else "premium_minimal"),
        )
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/businesses/{business_id}/card/qr-info")
async def get_digital_card_qr_info(
    business_id: str,
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)

    tenant = store.get_tenant(target_id)
    if not tenant or tenant.get("status") != "active":
        raise HTTPException(status_code=404, detail="Business not found or inactive.")

    if not check_tenant_entitlement(target_id, ENTITLEMENT_DIGITAL_CARD):
        raise HTTPException(status_code=403, detail="Digital Business Card module is not enabled for this business.")

    profile = store.get_business_profile(target_id)
    is_pub = bool(profile.get("is_published", False)) if profile else False
    return {
        "business_id": valid_id,
        "card_path": f"/card/{valid_id}",
        "card_url": f"/card/{valid_id}",
        "is_published": is_pub,
    }


@router.get("/businesses/{business_id}/profile", response_model=BusinessProfileResponse)
async def get_business_profile(
    business_id: str,
    request: Request,
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)

    is_authorized = False
    try:
        ctx = await require_auth_context(request)
        if ctx.is_platform_admin or ctx.tenant_id == target_id:
            is_authorized = True
        elif store.get_membership(ctx.user_id, target_id):
            is_authorized = True
    except HTTPException:
        is_authorized = False

    tenant = store.get_tenant(target_id)
    if not tenant or tenant.get("status") != "active":
        raise HTTPException(status_code=404, detail="Business profile not found or not published.")

    if not check_tenant_entitlement(target_id, ENTITLEMENT_DIGITAL_CARD):
        if is_authorized:
            raise HTTPException(status_code=403, detail=f"Feature module '{ENTITLEMENT_DIGITAL_CARD}' is not enabled for business '{valid_id}'.")
        raise HTTPException(status_code=404, detail="Business profile not found or not published.")

    profile = store.get_business_profile(target_id)
    if not is_authorized and (not profile or not profile.get("is_published")):
        raise HTTPException(status_code=404, detail="Business profile not found or not published.")

    if not profile:
        now = time.time()
        return BusinessProfileResponse(
            tenant_id=valid_id,
            is_published=False,
            show_review_button=True,
            created_at=now,
            updated_at=now,
        )

    profile["tenant_id"] = valid_id
    return BusinessProfileResponse(**profile)


@router.put("/businesses/{business_id}/profile", response_model=BusinessProfileResponse)
@router.post("/businesses/{business_id}/profile", response_model=BusinessProfileResponse)
async def update_business_profile(
    business_id: str,
    req: BusinessProfileUpdateRequest,
    ctx: TenantContext = Depends(require_tenant_access("owner", required_entitlement=ENTITLEMENT_DIGITAL_CARD)),
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    target_id = ctx.tenant_id

    if not ctx.is_platform_admin and (req.model_fields_set & PROTECTED_PROFILE_APPEARANCE_FIELDS):
        raise HTTPException(
            status_code=403,
            detail="Card theme, background preset, cover photo, and accent colors are managed exclusively by VAJRA AI Platform Admin.",
        )

    update_payload = req.model_dump(exclude_unset=True)
    updated = store.upsert_business_profile(target_id, update_payload)
    updated["tenant_id"] = valid_id
    return BusinessProfileResponse(**updated)


@router.get("/businesses/{business_id}/shared-profile", response_model=SharedBusinessProfileResponse)
async def get_shared_business_profile_endpoint(
    business_id: str,
    ctx: TenantContext = Depends(require_tenant_access("staff")),
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    profile = store.get_shared_business_profile(ctx.tenant_id)
    if not profile:
        raise HTTPException(status_code=404, detail=f"Shared business profile for '{valid_id}' not found.")
    return SharedBusinessProfileResponse(**profile)


@router.put("/businesses/{business_id}/shared-profile", response_model=SharedBusinessProfileResponse)
async def update_shared_business_profile_endpoint(
    business_id: str,
    req: SharedBusinessProfileUpdateRequest,
    ctx: TenantContext = Depends(require_tenant_access("owner")),
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    target_id = ctx.tenant_id

    if "brand_accent" in req.model_fields_set and not ctx.is_platform_admin:
        raise HTTPException(
            status_code=403,
            detail="Brand accent and theme appearance are managed exclusively by VAJRA AI Platform Admin.",
        )

    if not store.get_shared_business_profile(target_id):
        raise HTTPException(status_code=404, detail=f"Shared business profile for '{valid_id}' not found.")

    update_data = {field_name: getattr(req, field_name) for field_name in req.model_fields_set}
    updated = store.update_shared_business_profile(target_id, update_data)
    if not updated:
        raise HTTPException(status_code=500, detail="Failed to update shared business profile.")
    return SharedBusinessProfileResponse(**updated)


async def _perform_shared_logo_upload(
    valid_id: str,
    target_id: str,
    file: UploadFile,
    doc_service: DocumentStorageService,
    store: ReviewStore,
) -> SharedBusinessLogoUploadResponse:
    content = await file.read(MAX_SHARED_LOGO_SIZE_BYTES + 1)
    if len(content) > MAX_SHARED_LOGO_SIZE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Logo file exceeds maximum allowed limit of 2 MiB ({MAX_SHARED_LOGO_SIZE_BYTES} bytes).",
        )

    try:
        ext, media_type, w, h = detect_and_validate_raster_image(content)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    content_hash = hashlib.sha256(content).hexdigest()
    clean_tenant = canonical_tenant_id(target_id)
    tenant_dir = doc_service._resolve_tenant_dir(clean_tenant)
    logos_dir = (tenant_dir / "logos").resolve()
    logos_dir.mkdir(parents=True, exist_ok=True)

    if not logos_dir.is_relative_to(doc_service.storage_root):
        raise HTTPException(status_code=403, detail="Storage path traversal violation.")

    current_profile = store.get_shared_business_profile(target_id)
    if not current_profile:
        tenant = store.get_tenant(target_id)
        if not tenant:
            raise HTTPException(status_code=404, detail=f"Shared business profile for '{valid_id}' not found.")
        store.upsert_business_profile(target_id, {"display_name": tenant.get("business_name") or valid_id})
        current_profile = store.get_shared_business_profile(target_id) or {}
    old_logo_path = current_profile.get("logo_path", "")

    unique_name = f"logo_{clean_tenant}_{uuid.uuid4().hex[:12]}_{int(time.time())}_{content_hash[:8]}{ext}"
    final_file = logos_dir / unique_name
    temp_file = logos_dir / f".tmp_{uuid.uuid4().hex}.tmp"

    try:
        temp_file.write_bytes(content)
        if temp_file.stat().st_size != len(content):
            raise IOError("Written file size mismatch.")
        os.replace(temp_file, final_file)
    except Exception as e:
        if temp_file.exists():
            try:
                temp_file.unlink()
            except OSError:
                pass
        print(f"[SharedProfile] Failed to write image file: {e}")
        raise HTTPException(status_code=500, detail="Failed to write image file.")

    canonical_logo_url = f"/api/businesses/{valid_id}/shared-profile/logo/{unique_name}"
    try:
        updated = store.update_shared_business_logo(target_id, canonical_logo_url)
        if not updated:
            raise RuntimeError("Database record update returned no modified rows.")
    except Exception as db_err:
        if final_file.exists():
            try:
                final_file.unlink()
            except OSError:
                pass
        print(f"[SharedProfile] Database update failed during logo upload: {db_err}")
        raise HTTPException(status_code=500, detail="Database update failed; logo upload aborted.")

    _cleanup_superseded_shared_logo_file(
        store=store,
        doc_service=doc_service,
        target_id=target_id,
        old_logo_path=old_logo_path,
        new_filename=unique_name,
    )

    return SharedBusinessLogoUploadResponse(
        success=True,
        logo_path=canonical_logo_url,
        filename=unique_name,
        media_type=media_type,
        size_bytes=len(content),
        dimensions={"width": w, "height": h},
        sha256=content_hash,
    )


async def _perform_shared_logo_delete(
    target_id: str,
    doc_service: DocumentStorageService,
    store: ReviewStore,
):
    current_profile = store.get_shared_business_profile(target_id)
    if not current_profile:
        raise HTTPException(status_code=404, detail="Shared business profile not found.")
    old_logo_path = (current_profile.get("logo_path") or "").strip()

    store.update_shared_business_logo(target_id, "")
    _cleanup_superseded_shared_logo_file(
        store=store,
        doc_service=doc_service,
        target_id=target_id,
        old_logo_path=old_logo_path,
    )
    return {"success": True, "logo_path": ""}


@router.post("/businesses/{business_id}/shared-profile/logo", response_model=SharedBusinessLogoUploadResponse)
async def upload_shared_business_logo(
    business_id: str,
    file: UploadFile = File(...),
    ctx: TenantContext = Depends(require_tenant_access("owner")),
    doc_service: DocumentStorageService = Depends(get_document_storage),
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    return await _perform_shared_logo_upload(valid_id, ctx.tenant_id, file, doc_service, store)


@router.post("/platform/businesses/{business_id}/shared-profile/logo", response_model=SharedBusinessLogoUploadResponse)
async def upload_shared_business_logo_admin(
    business_id: str,
    file: UploadFile = File(...),
    _: TenantContext = Depends(require_platform_admin),
    doc_service: DocumentStorageService = Depends(get_document_storage),
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)
    return await _perform_shared_logo_upload(valid_id, target_id, file, doc_service, store)


@router.get("/businesses/{business_id}/shared-profile/logo/{filename}")
async def serve_shared_business_logo_file(
    business_id: str,
    filename: str,
    doc_service: DocumentStorageService = Depends(get_document_storage),
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)
    if not SHARED_LOGO_FILENAME_REGEX.match(filename):
        raise HTTPException(status_code=404, detail="Logo not found.")
    tenant = store.get_tenant(target_id)
    if not tenant or tenant.get("status") != "active":
        raise HTTPException(status_code=404, detail="Logo not found.")
    return _serve_logo_response(target_id, filename, doc_service, "public, max-age=31536000, immutable")


@router.get("/businesses/{business_id}/shared-profile/logo")
async def serve_current_shared_business_logo(
    business_id: str,
    doc_service: DocumentStorageService = Depends(get_document_storage),
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)
    tenant = store.get_tenant(target_id)
    if not tenant or tenant.get("status") != "active":
        raise HTTPException(status_code=404, detail="Business not found.")

    profile = store.get_shared_business_profile(target_id)
    logo_path = (profile.get("logo_path") or "").strip() if profile else ""
    if not logo_path:
        raise HTTPException(status_code=404, detail="Shared logo not configured.")

    return _serve_logo_response(target_id, logo_path.split("/")[-1], doc_service, "no-cache, must-revalidate")


@router.delete("/businesses/{business_id}/shared-profile/logo")
async def delete_shared_business_logo(
    business_id: str,
    ctx: TenantContext = Depends(require_tenant_access("owner")),
    doc_service: DocumentStorageService = Depends(get_document_storage),
    store: ReviewStore = Depends(get_store),
):
    validate_business_id(business_id)
    return await _perform_shared_logo_delete(ctx.tenant_id, doc_service, store)


@router.delete("/platform/businesses/{business_id}/shared-profile/logo")
async def delete_shared_business_logo_admin(
    business_id: str,
    _: TenantContext = Depends(require_platform_admin),
    doc_service: DocumentStorageService = Depends(get_document_storage),
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)
    return await _perform_shared_logo_delete(target_id, doc_service, store)
