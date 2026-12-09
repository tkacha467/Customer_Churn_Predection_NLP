"""Shared FastAPI dependencies, validation helpers, rate limiting, and image/tenant utilities."""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import logging
import os
import re
import struct
import sys
import threading
import uuid
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, Request, UploadFile
from pydantic import BaseModel

from backend.app.api.document_storage import DocumentStorageService
from backend.app.api.service import review_service
from backend.app.api.svg_sanitizer import sanitize_svg
from backend.app.core.auth.auth import get_store
from backend.app.core.auth.customer_session import CustomerSessionContext
from backend.app.core.database.storage import ReviewStore
from backend.app.core.entitlements.entitlements import (
    ENTITLEMENT_REVIEW_MANAGER,
    check_tenant_entitlement,
)
from backend.app.core.security.security_shield import (
    SecurityEventType,
    SecuritySeverity,
    emit_security_event,
)
from backend.app.core.tenants.google_reviews import google_review_manager

logger = logging.getLogger(__name__)

BUSINESS_ID_REGEX = re.compile(r"^[a-zA-Z0-9_-]{1,100}$")
DATE_PARAM_REGEX = re.compile(r"^\d{4}-\d{2}-\d{2}$")

MAX_SHARED_LOGO_SIZE_BYTES = 2 * 1024 * 1024  # 2 MiB
MIN_LOGO_DIMENSION = 16
MAX_LOGO_DIMENSION = 4096
SHARED_LOGO_FILENAME_REGEX = re.compile(
    r"^logo_[a-zA-Z0-9_\-]+_[a-f0-9]{12}_\d+_[a-f0-9]{8}\.(png|jpg|jpeg|webp)$"
)

MAX_IMAGE_SIZE_BYTES = 5 * 1024 * 1024
IMAGE_FILENAME_REGEX = re.compile(r"^(logo|cover)_[a-f0-9]{12}\.(png|jpg|jpeg|webp|svg)$")


def routes_override(attr_name: str, default: Any) -> Any:
    """Resolve an attribute from `backend.app.api.routes` if loaded so test monkeypatches work transparently."""
    routes_mod = sys.modules.get("backend.app.api.routes")
    if routes_mod is not None and hasattr(routes_mod, attr_name):
        return getattr(routes_mod, attr_name)
    return default


def canonical_tenant_id(business_id: str) -> str:
    """Resolve legacy Nasta Ghar aliases to canonical `default_business`."""
    return "default_business" if business_id in ("default_business", "nasta_ghar", "nasta-ghar") else business_id


def validate_business_id(business_id: str) -> str:
    """Validate path/query business_id format (alphanumeric, underscores, hyphens, 1-100 chars)."""
    if not business_id or not BUSINESS_ID_REGEX.match(business_id):
        raise HTTPException(
            status_code=422,
            detail=f"Invalid business identifier: '{business_id}'. Must be alphanumeric, underscores, or hyphens (1-100 characters).",
        )
    return business_id


def _ip_in_trusted_entries(ip_str: str, trusted_entries: list) -> bool:
    try:
        ip_obj = ipaddress.ip_address(ip_str.strip())
    except ValueError:
        return False
    for item in trusted_entries:
        if isinstance(item, (ipaddress.IPv4Network, ipaddress.IPv6Network)):
            if ip_obj in item:
                return True
        elif ip_obj == item:
            return True
    return False


def get_client_ip(request: Request) -> str:
    """Safely determine client IP address respecting TRUSTED_PROXIES configuration."""
    peer_ip = request.client.host if request.client else "127.0.0.1"
    trusted_proxies_env = os.environ.get("TRUSTED_PROXIES", "").strip()
    if not trusted_proxies_env:
        return peer_ip

    raw_tokens = [p.strip() for p in trusted_proxies_env.split(",") if p.strip()]
    if not raw_tokens:
        return peer_ip

    env = os.getenv("ENVIRONMENT", "development").strip().lower()
    is_wildcard = "*" in raw_tokens

    if is_wildcard and env in ("staging", "production"):
        logger.error("Wildcard '*' in TRUSTED_PROXIES is prohibited in staging/production. Falling back to direct peer IP.")
        return peer_ip

    trusted_entries = []
    for token in raw_tokens:
        if token == "*":
            continue
        try:
            if "/" in token:
                trusted_entries.append(ipaddress.ip_network(token, strict=False))
            else:
                trusted_entries.append(ipaddress.ip_address(token))
        except ValueError:
            if env in ("staging", "production"):
                logger.error(f"Malformed TRUSTED_PROXIES entry '{token}' ignored in {env}.")

    peer_trusted = is_wildcard or _ip_in_trusted_entries(peer_ip, trusted_entries)
    if not peer_trusted:
        return peer_ip

    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        parts = [p.strip() for p in forwarded.split(",") if p.strip()]
        if parts:
            if is_wildcard:
                candidate = parts[0]
            else:
                candidate = parts[0]
                for p in reversed(parts):
                    if not _ip_in_trusted_entries(p, trusted_entries):
                        candidate = p
                        break
            try:
                ipaddress.ip_address(candidate)
                return candidate
            except ValueError:
                pass

    real_ip = request.headers.get("x-real-ip")
    if real_ip and real_ip.strip():
        clean_real = real_ip.strip()
        try:
            ipaddress.ip_address(clean_real)
            return clean_real
        except ValueError:
            pass

    return peer_ip


def resolve_tenant_review_context(business_id: str, endpoint: str = "reviews") -> Dict[str, Any]:
    """Resolve and validate tenant review context, enforcing active status, non-restricted industry, and Product A entitlement."""
    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)
    emit_fn = routes_override("emit_security_event", emit_security_event)
    store_fn = routes_override("get_store", get_store)

    info = google_review_manager.get_review_url(valid_id)
    if not info:
        store = store_fn()
        tenant = store.get_tenant(target_id)
        if tenant:
            from dataclasses import asdict, is_dataclass
            from backend.app.core.industry_registry import resolve_effective_topics, resolve_industry

            ind_def = resolve_industry(category=tenant.get("category"), explicit_industry_id=tenant.get("industry_id"))
            effective_topics = resolve_effective_topics(tenant.get("topics"), ind_def.industry_id)
            info = {
                "business_id": valid_id,
                "business_name": tenant.get("business_name") or valid_id,
                "category": tenant.get("category", "Breakfast & Snacks"),
                "industry_id": ind_def.industry_id,
                "topics": effective_topics,
                "is_restricted": ind_def.is_restricted,
                "restriction_notice": ind_def.restriction_notice,
                "status": tenant.get("status", "active"),
                "entitlements": tenant.get("entitlements", ["review_manager"]),
                "terminology": asdict(ind_def.terminology) if is_dataclass(ind_def.terminology) else ind_def.terminology,
            }
        else:
            emit_fn(
                event_type=SecurityEventType.ACCESS_UNKNOWN_TENANT,
                severity=SecuritySeverity.MEDIUM,
                actor_id="anonymous",
                tenant_id=valid_id,
                details={"requested_tenant": valid_id, "endpoint": endpoint},
            )
            raise HTTPException(status_code=404, detail=f"Business '{valid_id}' not found.")

    if info.get("status") != "active":
        emit_fn(
            event_type=SecurityEventType.ACCESS_SUSPENDED_TENANT,
            severity=SecuritySeverity.HIGH,
            actor_id="anonymous",
            tenant_id=valid_id,
            details={"requested_tenant": valid_id, "status": info.get("status"), "endpoint": endpoint},
        )
        raise HTTPException(status_code=403, detail=f"Business '{valid_id}' is inactive or suspended.")

    if info.get("is_restricted"):
        emit_fn(
            event_type=SecurityEventType.ACCESS_HEALTHCARE_RESTRICTION,
            severity=SecuritySeverity.HIGH,
            actor_id="anonymous",
            tenant_id=valid_id,
            details={"industry_id": info.get("industry_id"), "business_id": valid_id, "endpoint": endpoint},
        )
        raise HTTPException(
            status_code=403,
            detail=f"Customer review experience is restricted for healthcare ('{info.get('industry_id')}') due to regulatory and safety compliance.",
        )

    if not check_tenant_entitlement(valid_id, ENTITLEMENT_REVIEW_MANAGER):
        emit_fn(
            event_type=SecurityEventType.TENANT_ENTITLEMENT_VIOLATION,
            severity=SecuritySeverity.HIGH,
            actor_id="anonymous",
            tenant_id=valid_id,
            details={"entitlement": ENTITLEMENT_REVIEW_MANAGER, "business_id": valid_id, "endpoint": endpoint},
        )
        raise HTTPException(
            status_code=403,
            detail=f"Feature '{ENTITLEMENT_REVIEW_MANAGER}' is not enabled for business '{valid_id}'.",
        )

    from backend.app.core.tenants.google_reviews import is_safe_google_review_url

    if "review_url" in info:
        raw_u = info.get("review_url", "")
        if raw_u and not is_safe_google_review_url(raw_u):
            info["review_url"] = "https://maps.google.com"
            info["is_configured"] = False

    try:
        store = store_fn()
        content_repo = getattr(store, "content_repo", None)
        if content_repo is not None:
            enabled_content = content_repo.get_public_enabled_content(target_id)
            if enabled_content:
                merged_topics: List[str] = []
                for asp in enabled_content.get("aspects", []):
                    lbl = str(asp.get("label") or "").strip()
                    if lbl and lbl not in merged_topics:
                        merged_topics.append(lbl)
                for itm in enabled_content.get("items", []):
                    nm = str(itm.get("name") or "").strip()
                    if nm and nm not in merged_topics:
                        merged_topics.append(nm)
                if merged_topics:
                    info["topics"] = merged_topics
    except Exception:
        pass

    return info


def resolve_request_language(req: BaseModel, request: Request) -> None:
    """When language is omitted from request payload, infer from Accept-Language header."""
    try:
        if "language" in getattr(req, "model_fields_set", set()):
            return
        header_val = (request.headers.get("accept-language") or "").lower()
        for part in header_val.split(","):
            code = part.split(";")[0].strip()
            if code.startswith("gu"):
                req.language = "gujarati"
                return
            if code.startswith("hi"):
                req.language = "hindi"
                return
            if code.startswith("en"):
                req.language = "english"
                return
    except Exception:
        pass


def enforce_customer_rate_limit(
    operation: str,
    request: Request,
    business_id: Optional[str] = None,
    session_ctx: Optional[CustomerSessionContext] = None,
) -> None:
    """Enforce multi-layer rate limits (session, IP, business, tenant, global)."""
    client_ip = get_client_ip(request)
    canonical_tenant = canonical_tenant_id(business_id) if business_id else business_id
    session_jti = None
    if session_ctx and getattr(session_ctx, "token", "") != "legacy_test_bypass_token":
        session_jti = getattr(session_ctx, "session_id", None)
    svc = routes_override("review_service", review_service)
    allowed, scope, retry_after = svc.check_layered_rate_limit(
        operation=operation,
        client_ip=client_ip,
        business_id=business_id,
        tenant_id=canonical_tenant,
        session_jti=session_jti,
    )
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail={
                "error_code": "RATE_LIMIT_EXCEEDED",
                "scope": scope or "rate_limit",
                "message": "Too many requests. Please wait a moment.",
            },
            headers={"Retry-After": str(max(1, retry_after))},
        )


async def run_inference_off_loop(request: Request, sync_fn):
    """Run blocking inference/queue wait off FastAPI's asyncio event loop while watching client disconnect."""
    import anyio

    disconnect_event = threading.Event()
    done_flag = False

    async def _watch_disconnect():
        while not done_flag:
            try:
                if await request.is_disconnected():
                    disconnect_event.set()
                    return
            except Exception:
                pass
            await asyncio.sleep(0.15)

    watcher = asyncio.create_task(_watch_disconnect())
    try:
        return await anyio.to_thread.run_sync(
            lambda: sync_fn(disconnect_event.is_set),
            abandon_on_cancel=True,
        )
    finally:
        done_flag = True
        watcher.cancel()


def session_ctx_meta(session_ctx: Optional[CustomerSessionContext]) -> tuple[Optional[str], Optional[float]]:
    if not session_ctx or getattr(session_ctx, "token", "") == "legacy_test_bypass_token":
        return None, None
    return getattr(session_ctx, "session_id", None), getattr(session_ctx, "expires_at", None)


def detect_and_validate_raster_image(content: bytes) -> tuple[str, str, int, int]:
    """Validate that content is an authentic raster image (PNG, JPEG, WebP) within allowed dimensions."""
    if len(content) < 16:
        raise ValueError("Image file is empty or too small to be a valid image.")

    header_1024 = content[:1024].lower()
    if (
        b"<svg" in header_1024
        or b"<?xml" in header_1024
        or b"<html" in header_1024
        or b"<!doctype" in header_1024
        or b"<script" in header_1024
        or content.startswith(b"MZ")
        or content.startswith(b"\x7fELF")
    ):
        raise ValueError("Rejected: SVG, HTML, scripts, and executable files are strictly prohibited as shared logos.")

    ext: Optional[str] = None
    media_type: Optional[str] = None
    w: Optional[int] = None
    h: Optional[int] = None

    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        ext = ".png"
        media_type = "image/png"
        try:
            w, h = struct.unpack(">II", content[16:24])
        except Exception:
            raise ValueError("Malformed PNG header: unable to parse dimensions.")
    elif content.startswith(b"\xff\xd8\xff"):
        ext = ".jpg"
        media_type = "image/jpeg"
        idx = 2
        try:
            while idx < len(content) - 8:
                if content[idx] != 0xFF:
                    idx += 1
                    continue
                marker = content[idx + 1]
                if marker in (0x00, 0x01, 0xFF) or (0xD0 <= marker <= 0xD9):
                    idx += 2
                    continue
                length = struct.unpack(">H", content[idx + 2 : idx + 4])[0]
                if length < 2:
                    raise ValueError("Malformed JPEG: invalid marker segment length.")
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    h, w = struct.unpack(">HH", content[idx + 5 : idx + 9])
                    break
                idx += 2 + length
        except Exception:
            raise ValueError("Malformed JPEG: error parsing frame markers.")
        if w is None or h is None:
            raise ValueError("Malformed JPEG: Start of Frame (SOF) marker not found.")
    elif content.startswith(b"RIFF") and len(content) >= 30 and content[8:12] == b"WEBP":
        ext = ".webp"
        media_type = "image/webp"
        chunk = content[12:16]
        try:
            if chunk == b"VP8 " and len(content) >= 30:
                w = struct.unpack("<H", content[26:28])[0] & 0x3FFF
                h = struct.unpack("<H", content[28:30])[0] & 0x3FFF
            elif chunk == b"VP8L" and len(content) >= 25:
                b1, b2, b3, b4 = content[21:25]
                w = 1 + (((b2 & 0x3F) << 8) | b1)
                h = 1 + (((b4 & 0x0F) << 10) | (b3 << 2) | ((b2 & 0xC0) >> 6))
            elif chunk == b"VP8X" and len(content) >= 30:
                w = 1 + struct.unpack("<I", content[24:27] + b"\x00")[0]
                h = 1 + struct.unpack("<I", content[27:30] + b"\x00")[0]
            else:
                raise ValueError(f"Unsupported WebP chunk: {chunk}")
        except Exception as e:
            raise ValueError(f"Malformed WebP: unable to parse dimensions ({e}).")
    else:
        raise ValueError("Invalid image format. Allowed raster formats: PNG, JPEG, WebP.")

    if w < MIN_LOGO_DIMENSION or h < MIN_LOGO_DIMENSION or w > MAX_LOGO_DIMENSION or h > MAX_LOGO_DIMENSION:
        raise ValueError(
            f"Image dimensions ({w}x{h}) exceed allowed limits ({MIN_LOGO_DIMENSION}x{MIN_LOGO_DIMENSION} to {MAX_LOGO_DIMENSION}x{MAX_LOGO_DIMENSION} pixels)."
        )

    return ext, media_type, w, h


def detect_image_format(content: bytes) -> tuple[str, str]:
    """Detect valid image formats (PNG, JPEG, WebP, SVG) by header magic bytes."""
    if len(content) < 16:
        raise ValueError("Image file is empty or corrupted.")
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png", "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg", "image/jpeg"
    if content.startswith(b"RIFF") and len(content) >= 12 and content[8:12] == b"WEBP":
        return ".webp", "image/webp"
    trimmed = content[:256].strip().lower()
    if (trimmed.startswith(b"<?xml") or trimmed.startswith(b"<svg")) and b"<svg" in content[:1024]:
        return ".svg", "image/svg+xml"
    raise ValueError("Invalid image format. Allowed formats: PNG, JPEG, WebP, SVG.")


def cleanup_tenant_brand_image(old_path: str, target_id: str, doc_service: DocumentStorageService) -> None:
    if not old_path or "/images/" not in old_path:
        return
    old_filename = old_path.split("/")[-1]
    if not IMAGE_FILENAME_REGEX.match(old_filename):
        return
    tenant_dir = doc_service._resolve_tenant_dir(target_id)
    images_dir = (tenant_dir / "images").resolve()
    if not images_dir.is_relative_to(doc_service.storage_root):
        return
    old_file = images_dir / old_filename
    if old_file.is_file() and not old_file.is_symlink():
        try:
            old_file.unlink()
        except OSError:
            pass


async def save_tenant_brand_image(
    *,
    valid_id: str,
    target_id: str,
    file: UploadFile,
    norm_type: str,
    doc_service: DocumentStorageService,
    store: ReviewStore,
) -> Dict[str, Any]:
    content = await file.read(MAX_IMAGE_SIZE_BYTES + 1)
    if len(content) > MAX_IMAGE_SIZE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Image file exceeds maximum allowed limit of 5 MiB ({MAX_IMAGE_SIZE_BYTES} bytes).",
        )

    try:
        ext, media_type = detect_image_format(content)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))

    if ext == ".svg":
        try:
            content = sanitize_svg(content)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=f"SVG validation failed: {str(e)}")

    sha256_hash = hashlib.sha256(content).hexdigest()

    tenant_dir = doc_service._resolve_tenant_dir(target_id)
    images_dir = (tenant_dir / "images").resolve()
    images_dir.mkdir(parents=True, exist_ok=True)

    if not images_dir.is_relative_to(doc_service.storage_root):
        raise HTTPException(status_code=403, detail="Storage path traversal violation.")

    current_profile = store.get_business_profile(target_id) or {}
    old_path = current_profile.get("logo_path" if norm_type == "logo" else "cover_image_path", "")

    unique_name = f"{norm_type}_{uuid.uuid4().hex[:12]}{ext}"
    final_file = images_dir / unique_name
    temp_file = images_dir / f"{unique_name}.tmp"

    try:
        temp_file.write_bytes(content)
        os.replace(temp_file, final_file)
    except Exception as e:
        if temp_file.exists():
            try:
                temp_file.unlink()
            except OSError:
                pass
        print(f"[Images] Failed to save image: {e}")
        raise HTTPException(status_code=500, detail="Failed to save image.")

    image_url = f"/api/businesses/{valid_id}/images/{unique_name}"
    field_name = "logo_path" if norm_type == "logo" else "cover_image_path"
    try:
        store.upsert_business_profile(target_id, {field_name: image_url})
    except Exception as db_err:
        if final_file.exists():
            try:
                final_file.unlink()
            except OSError:
                pass
        print(f"[Images] Database update failed during image upload: {db_err}")
        raise HTTPException(status_code=500, detail="Database update failed; image upload aborted.")

    if old_path != image_url:
        cleanup_tenant_brand_image(old_path, target_id, doc_service)

    return {
        "image_url": image_url,
        "image_type": norm_type,
        "filename": unique_name,
        "size_bytes": len(content),
        "mime_type": media_type,
        "sha256": sha256_hash,
    }
