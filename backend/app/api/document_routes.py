"""Tenant PDF document and brand image upload/serving HTTP routes."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile

from backend.app.api.dependencies import (
    IMAGE_FILENAME_REGEX,
    canonical_tenant_id,
    save_tenant_brand_image,
    validate_business_id,
)
from backend.app.api.document_storage import (
    MAX_DOCUMENT_SIZE_BYTES,
    DocumentStorageService,
    get_document_storage,
    sanitize_filename,
)
from backend.app.core.auth.auth import (
    TenantContext,
    get_store,
    require_auth_context,
    require_tenant_access,
)
from backend.app.core.database.storage import ReviewStore
from backend.app.core.entitlements.entitlements import (
    ENTITLEMENT_DIGITAL_CARD,
    check_tenant_entitlement,
)
from backend.app.schemas import DocumentMetadataResponse, DocumentUpdateRequest

router = APIRouter()


def _build_pdf_response(file_bytes: bytes, original_filename: str, cache_control: str) -> Response:
    clean_filename = sanitize_filename(original_filename or "document.pdf")
    return Response(
        content=file_bytes,
        media_type="application/pdf",
        headers={
            "Content-Type": "application/pdf",
            "Content-Disposition": f'inline; filename="{clean_filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": cache_control,
        },
    )


@router.post("/businesses/{business_id}/documents", response_model=DocumentMetadataResponse, status_code=201)
async def upload_tenant_document(
    business_id: str,
    file: UploadFile = File(...),
    document_type: str = Form("food_menu"),
    display_name: Optional[str] = Form(None),
    is_published: Optional[str] = Form(None),
    ctx: TenantContext = Depends(require_tenant_access("owner", required_entitlement=ENTITLEMENT_DIGITAL_CARD)),
    doc_service: DocumentStorageService = Depends(get_document_storage),
):
    valid_id = validate_business_id(business_id)
    target_id = ctx.tenant_id
    explicit_published = str(is_published or "").strip().lower() in {"1", "true", "yes", "on"}

    content = await file.read(MAX_DOCUMENT_SIZE_BYTES + 1)
    if len(content) > MAX_DOCUMENT_SIZE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds maximum allowed size of 10 MiB ({MAX_DOCUMENT_SIZE_BYTES} bytes).",
        )
    if not content or len(content) < 10:
        raise HTTPException(status_code=422, detail="File is empty or corrupted.")
    if not content.startswith(b"%PDF-"):
        raise HTTPException(
            status_code=422,
            detail="Invalid document signature: File must be a valid PDF document starting with '%PDF-'.",
        )

    safe_original = sanitize_filename(file.filename or "document.pdf")
    try:
        record = doc_service.save_document(
            tenant_id=target_id,
            content=content,
            original_filename=safe_original,
            document_type=document_type,
            display_name=display_name,
            is_published=explicit_published,
        )
    except Exception as e:
        print(f"[Documents] Failed to persist document: {e}")
        raise HTTPException(status_code=500, detail="Failed to persist document.")

    record["download_url"] = f"/api/businesses/{valid_id}/documents/{record['id']}/file"
    return DocumentMetadataResponse(**record)


@router.get("/businesses/{business_id}/documents", response_model=List[DocumentMetadataResponse])
async def list_tenant_documents(
    business_id: str,
    ctx: TenantContext = Depends(require_tenant_access("manager", required_entitlement=ENTITLEMENT_DIGITAL_CARD)),
    doc_service: DocumentStorageService = Depends(get_document_storage),
):
    valid_id = validate_business_id(business_id)
    docs = doc_service.list_documents(ctx.tenant_id, published_only=False)
    results = []
    for d in docs:
        d["download_url"] = f"/api/businesses/{valid_id}/documents/{d['id']}/file"
        results.append(DocumentMetadataResponse(**d))
    return results


@router.patch("/businesses/{business_id}/documents/{document_id}", response_model=DocumentMetadataResponse)
async def update_tenant_document_metadata(
    business_id: str,
    document_id: str,
    req: DocumentUpdateRequest,
    ctx: TenantContext = Depends(require_tenant_access("owner", required_entitlement=ENTITLEMENT_DIGITAL_CARD)),
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    target_id = ctx.tenant_id

    if not store.get_tenant_document(target_id, document_id):
        raise HTTPException(status_code=404, detail="Document not found.")

    updated = store.update_tenant_document(target_id, document_id, req.model_dump(exclude_unset=True))
    if not updated:
        raise HTTPException(status_code=404, detail="Document not found.")

    updated["download_url"] = f"/api/businesses/{valid_id}/documents/{updated['id']}/file"
    return DocumentMetadataResponse(**updated)


@router.delete("/businesses/{business_id}/documents/{document_id}")
async def delete_tenant_document(
    business_id: str,
    document_id: str,
    ctx: TenantContext = Depends(require_tenant_access("owner", required_entitlement=ENTITLEMENT_DIGITAL_CARD)),
    doc_service: DocumentStorageService = Depends(get_document_storage),
):
    validate_business_id(business_id)
    target_id = ctx.tenant_id

    if not doc_service.store.get_tenant_document(target_id, document_id):
        raise HTTPException(status_code=404, detail="Document not found.")

    if not doc_service.delete_document(target_id, document_id):
        raise HTTPException(status_code=404, detail="Document not found.")

    return {"status": "deleted", "id": document_id}


@router.get("/businesses/{business_id}/documents/{document_id}/file")
async def serve_tenant_document(
    business_id: str,
    document_id: str,
    request: Request,
    store: ReviewStore = Depends(get_store),
    doc_service: DocumentStorageService = Depends(get_document_storage),
):
    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)

    tenant = store.get_tenant(target_id)
    if not tenant or tenant.get("status") != "active":
        raise HTTPException(status_code=404, detail="Document not found.")

    if not check_tenant_entitlement(target_id, ENTITLEMENT_DIGITAL_CARD):
        raise HTTPException(status_code=404, detail="Document not found.")

    doc = store.get_tenant_document(target_id, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    if not doc.get("is_published"):
        try:
            ctx = await require_auth_context(request)
            if not (ctx.is_platform_admin or ctx.tenant_id == target_id or store.get_membership(ctx.user_id, target_id)):
                raise HTTPException(status_code=404, detail="Document not found.")
        except HTTPException:
            raise HTTPException(status_code=404, detail="Document not found.")

    file_path = doc_service.get_document_path(target_id, document_id)
    if not file_path or not file_path.is_file():
        raise HTTPException(status_code=404, detail="Document file not found.")

    cache_ctl = "private, max-age=3600" if doc.get("is_published") else "no-store, no-cache"
    return _build_pdf_response(file_path.read_bytes(), doc.get("original_filename", "document.pdf"), cache_ctl)


@router.get("/documents/{document_id}")
async def serve_public_document_direct(
    document_id: str,
    store: ReviewStore = Depends(get_store),
    doc_service: DocumentStorageService = Depends(get_document_storage),
):
    doc = store.get_document_by_id(document_id)
    if not doc or not doc.get("is_published"):
        raise HTTPException(status_code=404, detail="Document not found.")

    target_id = doc["tenant_id"]
    tenant = store.get_tenant(target_id)
    if not tenant or tenant.get("status") != "active":
        raise HTTPException(status_code=404, detail="Document not found.")

    if not check_tenant_entitlement(target_id, ENTITLEMENT_DIGITAL_CARD):
        raise HTTPException(status_code=404, detail="Document not found.")

    file_path = doc_service.get_public_document_path(document_id)
    if not file_path or not file_path.is_file():
        raise HTTPException(status_code=404, detail="Document file not found.")

    return _build_pdf_response(file_path.read_bytes(), doc.get("original_filename", "document.pdf"), "private, max-age=3600")


@router.post("/businesses/{business_id}/images")
async def upload_tenant_image(
    business_id: str,
    file: UploadFile = File(...),
    image_type: str = Form("logo"),
    ctx: TenantContext = Depends(require_tenant_access("owner", required_entitlement=ENTITLEMENT_DIGITAL_CARD)),
    doc_service: DocumentStorageService = Depends(get_document_storage),
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    target_id = ctx.tenant_id

    norm_type = "logo" if str(image_type).strip().lower() == "logo" else "cover"
    if norm_type != "logo" and not ctx.is_platform_admin:
        raise HTTPException(
            status_code=403,
            detail="Card cover photography and appearance assets are managed exclusively by VAJRA AI Platform Admin.",
        )

    return await save_tenant_brand_image(
        valid_id=valid_id,
        target_id=target_id,
        file=file,
        norm_type=norm_type,
        doc_service=doc_service,
        store=store,
    )


@router.get("/businesses/{business_id}/images/{filename}")
async def serve_tenant_image(
    business_id: str,
    filename: str,
    store: ReviewStore = Depends(get_store),
    doc_service: DocumentStorageService = Depends(get_document_storage),
):
    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)

    if not IMAGE_FILENAME_REGEX.match(filename):
        raise HTTPException(status_code=404, detail="Image not found.")

    tenant = store.get_tenant(target_id)
    if not tenant or tenant.get("status") != "active":
        raise HTTPException(status_code=404, detail="Image not found.")

    if not check_tenant_entitlement(target_id, ENTITLEMENT_DIGITAL_CARD):
        raise HTTPException(status_code=404, detail="Image not found.")

    tenant_dir = doc_service._resolve_tenant_dir(target_id)
    images_dir = (tenant_dir / "images").resolve()
    file_path = (images_dir / filename).resolve()

    if not file_path.is_relative_to(images_dir) or not file_path.is_file() or file_path.is_symlink():
        raise HTTPException(status_code=404, detail="Image not found.")

    media_map = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
        ".svg": "image/svg+xml",
    }
    ext = file_path.suffix.lower()
    media_type = media_map.get(ext, "application/octet-stream")

    headers = {
        "Content-Type": media_type,
        "Cache-Control": "public, max-age=86400",
        "X-Content-Type-Options": "nosniff",
    }
    if ext == ".svg":
        headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; sandbox"

    return Response(
        content=file_path.read_bytes(),
        media_type=media_type,
        headers=headers,
    )
