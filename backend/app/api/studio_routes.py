"""
FastAPI Routes for Product A Dynamic Multi-Industry Review UI Studio (INTERNAL PLATFORM ADMIN ONLY).
Exclusively accessible to authorized Vajra AI super administrators (`require_platform_admin`).
Allows internal administrators to browse the 15+ category / 45+ template catalog,
select a client business profile, upload/replace/remove logo & cover photographs (with crop/position),
customize branding & layout, preview live, save drafts, restore defaults, and publish.
Ordinary client/owner accounts are strictly rejected (HTTP 403).
Public customer read endpoints serve ONLY published assets referenced by the active config.
"""
import hashlib
import logging
import os
import re
import time
import uuid
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel, Field, field_validator, model_validator

from backend.app.api.document_storage import DocumentStorageService, get_document_storage
from backend.app.api.routes import _detect_and_validate_raster_image, validate_business_id
from backend.app.api.template_schemas import HEX_COLOR_REGEX, validate_no_injection
from backend.app.core.auth.admin_policy import is_super_admin, require_https
from backend.app.core.auth.auth import (
    ADMIN_COOKIE,
    OWNER_COOKIE,
    TenantContext,
    get_store,
    hash_token,
    require_platform_admin,
)
from backend.app.core.database.storage import ReviewStore
from backend.app.core.database.review_studio_storage import StudioSchemaNotMigratedError
from backend.app.core.templates.studio_catalog import (
    SUPPORTED_BUTTON_SHAPE_KEYS,
    SUPPORTED_BUTTON_STYLE_KEYS,
    SUPPORTED_FONT_KEYS,
    SUPPORTED_HEADER_STYLE_KEYS,
    SUPPORTED_LAYOUT_VARIANT_KEYS,
    SUPPORTED_RATING_STYLES,
    SUPPORTED_TOPIC_STYLES,
)
from backend.app.core.tenants.google_reviews import validate_google_review_url

logger = logging.getLogger("backend.app.studio_routes")

studio_router = APIRouter()

MAX_STUDIO_LOGO_BYTES = 5 * 1024 * 1024  # 5 MiB
MAX_STUDIO_COVER_BYTES = 20 * 1024 * 1024  # 20 MiB

STUDIO_ASSET_FILENAME_REGEX = re.compile(
    r"^(slogo|cover)_[a-zA-Z0-9_\-]+_[a-f0-9]{12}_\d+_[a-f0-9]{8}\.(png|jpg|jpeg|webp)$"
)
COVER_POSITION_REGEX = re.compile(
    r"^(?:center|top|bottom|left|right|\d{1,3}%)(?:\s+(?:center|top|bottom|left|right|\d{1,3}%))?$"
)


def _resolve_target_tenant_id(store: ReviewStore, business_id: str) -> str:
    """Validates business identifier, resolves aliases/slugs, and verifies existence."""
    valid_id = validate_business_id(business_id)
    if valid_id in ("default_business", "nasta_ghar", "nasta-ghar"):
        target_id = "default_business"
    else:
        resolved = store.resolve_tenant_id(valid_id)
        target_id = resolved or valid_id

    if not store.get_tenant(target_id):
        raise HTTPException(status_code=404, detail=f"Business '{business_id}' not found.")
    return target_id


def _is_request_from_platform_admin(request: Optional[Request], store: ReviewStore) -> bool:
    """Checks whether an incoming asset GET request carries a valid platform admin session."""
    if not request:
        return False
    try:
        require_https(request)
    except HTTPException:
        return False  # Only published customer assets are available without secure auth.
    candidate_tokens: List[str] = []
    for cookie_name in (ADMIN_COOKIE, OWNER_COOKIE):
        cookie_tok = request.cookies.get(cookie_name)
        if cookie_tok and cookie_tok not in candidate_tokens:
            candidate_tokens.append(cookie_tok)
    auth_header = request.headers.get("authorization", "")
    if auth_header.startswith("Bearer "):
        bearer_tok = auth_header[7:].strip()
        if bearer_tok and bearer_tok not in candidate_tokens:
            candidate_tokens.append(bearer_tok)

    now = time.time()
    for token in candidate_tokens:
        session = store.get_session(hash_token(token))
        if not session or session.get("revoked_at") is not None or session.get("expires_at", 0) < now:
            continue
        user = store.get_user_by_id(session["user_id"])
        if user and is_super_admin(user):
            return True
    return False


# ─── STRICT REQUEST SCHEMAS ──────────────────────────────────────────────────

class StudioThemePayload(BaseModel):
    primary_color: Optional[str] = None
    secondary_color: Optional[str] = None
    background_color: Optional[str] = None
    card_surface_color: Optional[str] = None
    text_color: Optional[str] = None
    button_color: Optional[str] = None
    border_color: Optional[str] = None
    heading_font_key: Optional[str] = None
    body_font_key: Optional[str] = None

    @field_validator(
        "primary_color", "secondary_color", "background_color",
        "card_surface_color", "text_color", "button_color", "border_color"
    )
    @classmethod
    def check_hex(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        cleaned = str(v).strip()
        if not HEX_COLOR_REGEX.match(cleaned):
            raise ValueError(f"Invalid HEX color '{v}'. Expected #RRGGBB or #RRGGBBAA.")
        return cleaned.lower()

    @field_validator("heading_font_key", "body_font_key")
    @classmethod
    def check_font(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        cleaned = str(v).strip().lower()
        if cleaned not in SUPPORTED_FONT_KEYS:
            raise ValueError(f"Unsupported font '{v}'. Allowed: {sorted(SUPPORTED_FONT_KEYS)}")
        return cleaned


class StudioLayoutPayload(BaseModel):
    layout_variant: Optional[str] = None
    header_style: Optional[str] = None
    rating_style: Optional[str] = None
    topic_style: Optional[str] = None
    button_style: Optional[str] = None
    button_shape: Optional[str] = None
    card_density: Optional[str] = None

    @field_validator("layout_variant")
    @classmethod
    def check_layout(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        c = str(v).strip().lower()
        if c not in SUPPORTED_LAYOUT_VARIANT_KEYS:
            raise ValueError(f"Unsupported layout_variant '{v}'.")
        return c

    @field_validator("header_style")
    @classmethod
    def check_header(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        c = str(v).strip().lower()
        if c not in SUPPORTED_HEADER_STYLE_KEYS:
            raise ValueError(f"Unsupported header_style '{v}'.")
        return c

    @field_validator("button_style")
    @classmethod
    def check_btn_style(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        c = str(v).strip().lower()
        if c not in SUPPORTED_BUTTON_STYLE_KEYS:
            raise ValueError(f"Unsupported button_style '{v}'.")
        return c

    @field_validator("button_shape")
    @classmethod
    def check_btn_shape(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        c = str(v).strip().lower()
        if c not in SUPPORTED_BUTTON_SHAPE_KEYS:
            raise ValueError(f"Unsupported button_shape '{v}'.")
        return c

    @field_validator("rating_style")
    @classmethod
    def check_rating_style(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        c = str(v).strip().lower()
        if c not in SUPPORTED_RATING_STYLES:
            raise ValueError(f"Unsupported rating_style '{v}'.")
        return c

    @field_validator("topic_style")
    @classmethod
    def check_topic_style(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        c = str(v).strip().lower()
        if c not in SUPPORTED_TOPIC_STYLES:
            raise ValueError(f"Unsupported topic_style '{v}'.")
        return c

    @field_validator("card_density")
    @classmethod
    def check_density(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        c = str(v).strip().lower()
        if c not in {"spacious", "normal", "compact"}:
            raise ValueError(f"Unsupported card_density '{v}'.")
        return c


class StudioBrandingPayload(BaseModel):
    tagline: Optional[str] = Field(default=None, max_length=160)
    logo_url: Optional[str] = Field(default=None, max_length=500)
    cover_image_url: Optional[str] = Field(default=None, max_length=500)
    cover_position: Optional[str] = Field(default=None, max_length=32)
    cover_zoom: Optional[float] = Field(default=None, ge=1.0, le=2.2)
    cover_height: Optional[str] = Field(default=None, max_length=16)
    show_logo: Optional[bool] = None
    show_cover_image: Optional[bool] = None
    badge_text: Optional[str] = Field(default=None, max_length=60)

    @field_validator("cover_position")
    @classmethod
    def check_cover_pos(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        cleaned = " ".join(str(v).strip().lower().split())
        if not COVER_POSITION_REGEX.match(cleaned):
            raise ValueError("Invalid cover_position. Use focal keywords or percentages (e.g. '50% 40%').")
        return cleaned

    @field_validator("cover_height")
    @classmethod
    def check_cover_height(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        c = str(v).strip().lower()
        if c not in {"compact", "standard", "tall"}:
            raise ValueError("Invalid cover_height. Expected compact, standard, or tall.")
        return c

    @model_validator(mode="after")
    def validate_safety(self) -> "StudioBrandingPayload":
        validate_no_injection(self.model_dump(exclude_none=True), "branding")
        return self


class StudioCustomizationPayload(BaseModel):
    business_name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    google_review_url: Optional[str] = Field(default=None, max_length=500)
    default_language: Optional[str] = Field(default=None, max_length=20)
    branding: Optional[StudioBrandingPayload] = None
    theme: Optional[StudioThemePayload] = None
    layout: Optional[StudioLayoutPayload] = None
    topics: Optional[List[Any]] = Field(default=None, max_length=20)

    @field_validator("default_language")
    @classmethod
    def check_default_language(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        cleaned = str(v).strip().lower()
        mapping = {
            "auto": "auto",
            "en": "english",
            "english": "english",
            "hi": "hindi",
            "hindi": "hindi",
            "gu": "gujarati",
            "gujarati": "gujarati",
        }
        if cleaned not in mapping:
            raise ValueError(f"Unsupported default_language '{v}'. Expected auto, english, hindi, or gujarati.")
        return mapping[cleaned]

    @field_validator("google_review_url")
    @classmethod
    def check_review_url(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return "" if v == "" else None
        return validate_google_review_url(str(v), allow_empty=True)

    @model_validator(mode="after")
    def validate_safety(self) -> "StudioCustomizationPayload":
        validate_no_injection(self.business_name, "business_name")
        validate_no_injection(self.topics, "topics")
        return self


class SaveStudioDraftRequest(BaseModel):
    category_slug: str = Field(..., min_length=1, max_length=64)
    template_id: str = Field(..., min_length=1, max_length=80)
    config: StudioCustomizationPayload = Field(default_factory=StudioCustomizationPayload)


class PublishStudioRequest(BaseModel):
    category_slug: Optional[str] = Field(default=None, max_length=64)
    template_id: Optional[str] = Field(default=None, max_length=80)
    config: Optional[StudioCustomizationPayload] = None


class ResetStudioDefaultRequest(BaseModel):
    category_slug: Optional[str] = Field(default=None, max_length=64)
    template_id: Optional[str] = Field(default=None, max_length=80)


def _normalize_override_dict(payload: Optional[StudioCustomizationPayload]) -> Dict[str, Any]:
    if not payload:
        return {}
    raw = payload.model_dump(exclude_none=True)
    if "topics" in raw and isinstance(raw["topics"], list):
        norm_topics = []
        for item in raw["topics"]:
            if isinstance(item, dict) and item.get("label"):
                norm_topics.append({"label": str(item["label"]).strip(), "icon": str(item.get("icon") or "✨").strip()})
            elif isinstance(item, str) and item.strip():
                norm_topics.append({"label": item.strip(), "icon": "✨"})
        raw["topics"] = norm_topics
    return raw


# ─── PLATFORM ADMIN STUDIO CATALOG ENDPOINTS ─────────────────────────────────

@studio_router.get("/platform/studio/catalog")
@studio_router.get("/studio/catalog")
async def get_studio_catalog(
    category: Optional[str] = Query(None, description="Optional category slug filter"),
    admin: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    """Returns all 15+ categories, 45+ templates, and design tokens (Platform Admin Only)."""
    return store.studio_repo.get_catalog_bundle(category_slug=category)


# ─── PLATFORM ADMIN TENANT-CONTEXT DRAFT / PUBLISH ENDPOINTS ──────────────────

@studio_router.get("/platform/businesses/{business_id}/studio")
@studio_router.get("/businesses/{business_id}/studio")
async def get_business_studio(
    business_id: str,
    admin: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    """Returns a client business's current draft, published state, and live review URLs (Platform Admin Only)."""
    target_id = _resolve_target_tenant_id(store, business_id)
    try:
        state = store.studio_repo.get_studio_state(target_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    state["live_review_url"] = (
        "/review" if target_id == "default_business" else f"/b/{target_id}/review"
    )
    return state


@studio_router.put("/platform/businesses/{business_id}/studio/draft")
@studio_router.put("/businesses/{business_id}/studio/draft")
async def save_business_studio_draft(
    business_id: str,
    req: SaveStudioDraftRequest,
    admin: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    """Saves template selection and customization into the selected client's draft (Platform Admin Only)."""
    target_id = _resolve_target_tenant_id(store, business_id)
    override_dict = _normalize_override_dict(req.config)
    try:
        updated = store.studio_repo.save_draft(
            business_id=target_id,
            category_slug=req.category_slug,
            template_id=req.template_id,
            config_override=override_dict,
            updated_by=admin.email,
        )
        updated["live_review_url"] = (
            "/review" if target_id == "default_business" else f"/b/{target_id}/review"
        )
        return {"status": "success", "studio": updated}
    except StudioSchemaNotMigratedError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@studio_router.post("/platform/businesses/{business_id}/studio/publish")
@studio_router.post("/businesses/{business_id}/studio/publish")
async def publish_business_studio(
    business_id: str,
    req: PublishStudioRequest = PublishStudioRequest(),
    admin: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    """Publishes the selected client's customized template live (Platform Admin Only)."""
    target_id = _resolve_target_tenant_id(store, business_id)
    override_dict = _normalize_override_dict(req.config) if req.config else None
    try:
        updated = store.studio_repo.publish_studio(
            business_id=target_id,
            category_slug=req.category_slug,
            template_id=req.template_id,
            config_override=override_dict,
            published_by=admin.email,
        )
        updated["live_review_url"] = (
            "/review" if target_id == "default_business" else f"/b/{target_id}/review"
        )
        return {"status": "success", "studio": updated}
    except StudioSchemaNotMigratedError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@studio_router.post("/platform/businesses/{business_id}/studio/reset-default")
@studio_router.post("/businesses/{business_id}/studio/reset-default")
async def reset_business_studio_default(
    business_id: str,
    req: ResetStudioDefaultRequest = ResetStudioDefaultRequest(),
    admin: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    """Restores default template colors, typography, layout, and topics for the client's draft (Platform Admin Only)."""
    target_id = _resolve_target_tenant_id(store, business_id)
    try:
        updated = store.studio_repo.reset_draft_to_default(
            business_id=target_id,
            template_id=req.template_id,
            category_slug=req.category_slug,
            updated_by=admin.email,
        )
        updated["live_review_url"] = (
            "/review" if target_id == "default_business" else f"/b/{target_id}/review"
        )
        return {"status": "success", "studio": updated}
    except StudioSchemaNotMigratedError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ─── SHARED STUDIO ASSET UPLOAD / SERVE / DELETE HELPERS ─────────────────────

async def _handle_studio_asset_upload(
    *,
    target_id: str,
    user_email: str,
    file: UploadFile,
    asset_kind: str,  # 'slogo' | 'cover'
    subdir: str,
    max_bytes: int,
    asset_field: str,  # 'logo_url' | 'cover_image_url'
    url_segment: str,  # 'logo' | 'cover-image'
    doc_service: DocumentStorageService,
    store: ReviewStore,
) -> Dict[str, Any]:
    content = await file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Image file exceeds maximum allowed size ({max_bytes // (1024 * 1024)} MiB).",
        )

    try:
        ext, media_type, w, h = _detect_and_validate_raster_image(content)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    content_hash = hashlib.sha256(content).hexdigest()
    clean_tenant = "default_business" if target_id in ("default_business", "nasta_ghar", "nasta-ghar") else target_id
    tenant_dir = doc_service._resolve_tenant_dir(clean_tenant)
    asset_dir = (tenant_dir / subdir).resolve()
    asset_dir.mkdir(parents=True, exist_ok=True)
    if not asset_dir.is_relative_to(doc_service.storage_root):
        raise HTTPException(status_code=403, detail="Storage path traversal violation.")

    current_state = store.studio_repo.get_studio_state(target_id)
    old_url = (current_state.get("draft_config", {}).get("branding", {}).get(asset_field) or "").strip()

    unique_name = f"{asset_kind}_{clean_tenant}_{uuid.uuid4().hex[:12]}_{int(time.time())}_{content_hash[:8]}{ext}"
    final_file = asset_dir / unique_name
    temp_file = asset_dir / f".tmp_{uuid.uuid4().hex}.tmp"

    try:
        temp_file.write_bytes(content)
        os.replace(temp_file, final_file)
    except Exception as e:
        if temp_file.exists():
            try:
                temp_file.unlink()
            except OSError:
                pass
        logger.error(f"[StudioAsset] Write failed: {e}")
        raise HTTPException(status_code=500, detail="Failed to store uploaded image.")

    asset_url = f"/api/businesses/{clean_tenant}/studio/{url_segment}/{unique_name}"
    try:
        updated_state = store.studio_repo.update_draft_asset(
            business_id=target_id,
            asset_field=asset_field,
            asset_url=asset_url,
            updated_by=user_email,
        )
    except StudioSchemaNotMigratedError as db_err:
        if final_file.exists():
            try:
                final_file.unlink()
            except OSError:
                pass
        raise HTTPException(status_code=503, detail=str(db_err))
    except Exception as db_err:
        if final_file.exists():
            try:
                final_file.unlink()
            except OSError:
                pass
        logger.error(f"[StudioAsset] DB update failed: {db_err}")
        raise HTTPException(status_code=500, detail="Database update failed during image upload.")

    # Cleanup superseded asset only if it isn't referenced by the published config
    pub_url = (updated_state.get("published_config") or {}).get("branding", {}).get(asset_field, "")
    if old_url and f"/studio/{url_segment}/" in old_url and old_url != pub_url:
        old_name = old_url.split("/")[-1]
        if STUDIO_ASSET_FILENAME_REGEX.match(old_name) and old_name != unique_name:
            old_file = (asset_dir / old_name).resolve()
            if old_file.is_file() and not old_file.is_symlink() and old_file.is_relative_to(asset_dir):
                try:
                    old_file.unlink()
                except OSError:
                    pass

    return {
        "success": True,
        "url": asset_url,
        "filename": unique_name,
        "media_type": media_type,
        "size_bytes": len(content),
        "dimensions": {"width": w, "height": h},
        "studio": updated_state,
    }


def _serve_studio_asset(
    *,
    business_id: str,
    filename: str,
    subdir: str,
    asset_field: str,  # 'logo_url' | 'cover_image_url'
    request: Optional[Request],
    doc_service: DocumentStorageService,
    store: ReviewStore,
) -> Response:
    valid_id = validate_business_id(business_id)
    target_id = "default_business" if valid_id in ("default_business", "nasta_ghar", "nasta-ghar") else (store.resolve_tenant_id(valid_id) or valid_id)
    if not STUDIO_ASSET_FILENAME_REGEX.match(filename):
        raise HTTPException(status_code=404, detail="Asset not found.")

    tenant = store.get_tenant(target_id)
    if not tenant or tenant.get("status") != "active":
        raise HTTPException(status_code=404, detail="Asset not found.")

    # Non-admin callers (customers / public) may ONLY read actively published assets for this exact tenant.
    is_admin = _is_request_from_platform_admin(request, store)
    if not is_admin:
        pub_studio = store.studio_repo.get_published_studio_for_public(target_id)
        pub_url = ""
        if pub_studio:
            pub_url = (pub_studio.get("config", {}).get("branding", {}).get(asset_field) or "").strip()
        allowed_names = {pub_url.split("/")[-1]} if pub_url else set()
        if asset_field == "logo_url":
            prof = store.get_shared_business_profile(target_id)
            if prof and prof.get("logo_path"):
                allowed_names.add(str(prof["logo_path"]).split("/")[-1])
        if filename not in allowed_names:
            raise HTTPException(status_code=404, detail="Asset not found.")

    tenant_dir = doc_service._resolve_tenant_dir(target_id)
    asset_dir = (tenant_dir / subdir).resolve()
    file_path = (asset_dir / filename).resolve()
    if not file_path.is_relative_to(asset_dir) or not file_path.is_file() or file_path.is_symlink():
        raise HTTPException(status_code=404, detail="Asset not found.")

    ext = file_path.suffix.lower()
    media_map = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
    }
    media_type = media_map.get(ext, "application/octet-stream")
    return Response(
        content=file_path.read_bytes(),
        media_type=media_type,
        headers={
            "Content-Type": media_type,
            "Cache-Control": "public, max-age=3600" if is_admin else "public, max-age=31536000, immutable",
            "X-Content-Type-Options": "nosniff",
        },
    )


def _delete_studio_asset(
    *,
    target_id: str,
    user_email: str,
    subdir: str,
    asset_field: str,
    url_segment: str,
    doc_service: DocumentStorageService,
    store: ReviewStore,
) -> Dict[str, Any]:
    clean_tenant = "default_business" if target_id in ("default_business", "nasta_ghar", "nasta-ghar") else target_id
    state = store.studio_repo.get_studio_state(target_id)
    old_url = (state.get("draft_config", {}).get("branding", {}).get(asset_field) or "").strip()
    pub_url = (state.get("published_config") or {}).get("branding", {}).get(asset_field, "")

    try:
        updated = store.studio_repo.update_draft_asset(
            business_id=target_id,
            asset_field=asset_field,
            asset_url="",
            updated_by=user_email,
        )
    except StudioSchemaNotMigratedError as db_err:
        raise HTTPException(status_code=503, detail=str(db_err))

    if old_url and f"/studio/{url_segment}/" in old_url and old_url != pub_url:
        old_name = old_url.split("/")[-1]
        if STUDIO_ASSET_FILENAME_REGEX.match(old_name):
            tenant_dir = doc_service._resolve_tenant_dir(clean_tenant)
            asset_dir = (tenant_dir / subdir).resolve()
            old_file = (asset_dir / old_name).resolve()
            if old_file.is_file() and not old_file.is_symlink() and old_file.is_relative_to(asset_dir):
                try:
                    old_file.unlink()
                except OSError:
                    pass

    return {"success": True, "studio": updated}


# ─── LOGO ENDPOINTS ──────────────────────────────────────────────────────────

@studio_router.post("/platform/businesses/{business_id}/studio/logo")
@studio_router.post("/businesses/{business_id}/studio/logo")
async def upload_studio_logo(
    business_id: str,
    file: UploadFile = File(...),
    admin: TenantContext = Depends(require_platform_admin),
    doc_service: DocumentStorageService = Depends(get_document_storage),
    store: ReviewStore = Depends(get_store),
):
    target_id = _resolve_target_tenant_id(store, business_id)
    return await _handle_studio_asset_upload(
        target_id=target_id,
        user_email=admin.email,
        file=file,
        asset_kind="slogo",
        subdir="studio_logos",
        max_bytes=MAX_STUDIO_LOGO_BYTES,
        asset_field="logo_url",
        url_segment="logo",
        doc_service=doc_service,
        store=store,
    )


@studio_router.get("/businesses/{business_id}/studio/logo/{filename}")
async def serve_studio_logo(
    business_id: str,
    filename: str,
    request: Request,
    doc_service: DocumentStorageService = Depends(get_document_storage),
    store: ReviewStore = Depends(get_store),
):
    return _serve_studio_asset(
        business_id=business_id,
        filename=filename,
        subdir="studio_logos",
        asset_field="logo_url",
        request=request,
        doc_service=doc_service,
        store=store,
    )


@studio_router.delete("/platform/businesses/{business_id}/studio/logo")
@studio_router.delete("/businesses/{business_id}/studio/logo")
async def delete_studio_logo(
    business_id: str,
    admin: TenantContext = Depends(require_platform_admin),
    doc_service: DocumentStorageService = Depends(get_document_storage),
    store: ReviewStore = Depends(get_store),
):
    target_id = _resolve_target_tenant_id(store, business_id)
    return _delete_studio_asset(
        target_id=target_id,
        user_email=admin.email,
        subdir="studio_logos",
        asset_field="logo_url",
        url_segment="logo",
        doc_service=doc_service,
        store=store,
    )


# ─── COVER / BANNER PHOTO ENDPOINTS ──────────────────────────────────────────

@studio_router.post("/platform/businesses/{business_id}/studio/cover-image")
@studio_router.post("/businesses/{business_id}/studio/cover-image")
async def upload_studio_cover_image(
    business_id: str,
    file: UploadFile = File(...),
    admin: TenantContext = Depends(require_platform_admin),
    doc_service: DocumentStorageService = Depends(get_document_storage),
    store: ReviewStore = Depends(get_store),
):
    target_id = _resolve_target_tenant_id(store, business_id)
    return await _handle_studio_asset_upload(
        target_id=target_id,
        user_email=admin.email,
        file=file,
        asset_kind="cover",
        subdir="studio_covers",
        max_bytes=MAX_STUDIO_COVER_BYTES,
        asset_field="cover_image_url",
        url_segment="cover-image",
        doc_service=doc_service,
        store=store,
    )


@studio_router.get("/businesses/{business_id}/studio/cover-image/{filename}")
async def serve_studio_cover_image(
    business_id: str,
    filename: str,
    request: Request,
    doc_service: DocumentStorageService = Depends(get_document_storage),
    store: ReviewStore = Depends(get_store),
):
    return _serve_studio_asset(
        business_id=business_id,
        filename=filename,
        subdir="studio_covers",
        asset_field="cover_image_url",
        request=request,
        doc_service=doc_service,
        store=store,
    )


@studio_router.delete("/platform/businesses/{business_id}/studio/cover-image")
@studio_router.delete("/businesses/{business_id}/studio/cover-image")
async def delete_studio_cover_image(
    business_id: str,
    admin: TenantContext = Depends(require_platform_admin),
    doc_service: DocumentStorageService = Depends(get_document_storage),
    store: ReviewStore = Depends(get_store),
):
    target_id = _resolve_target_tenant_id(store, business_id)
    return _delete_studio_asset(
        target_id=target_id,
        user_email=admin.email,
        subdir="studio_covers",
        asset_field="cover_image_url",
        url_segment="cover-image",
        doc_service=doc_service,
        store=store,
    )
