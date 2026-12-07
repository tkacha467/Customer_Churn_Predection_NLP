"""Platform Admin tenant management, onboarding, slug lookup, and appearance HTTP routes."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile

from backend.app.api.dependencies import (
    canonical_tenant_id,
    cleanup_tenant_brand_image,
    routes_override,
    save_tenant_brand_image,
    validate_business_id,
)
from backend.app.api.document_storage import DocumentStorageService, get_document_storage
from backend.app.api.tenant_service import (
    build_tenant_appearance_response,
    change_tenant_entitlements,
    change_tenant_status,
    onboard_new_tenant,
    remove_tenant_account,
    resolve_tenant_by_slug,
    restore_tenant_account,
    update_tenant_appearance,
)
from backend.app.core.auth.auth import TenantContext, get_store, require_platform_admin
from backend.app.core.database.storage import ReviewStore
from backend.app.schemas import (
    TenantAppearanceResponse,
    TenantAppearanceUpdateRequest,
    TenantEntitlementsUpdateRequest,
    TenantOnboardingRequest,
    TenantOnboardingResponse,
    TenantRemoveRequest,
    TenantStatusUpdateRequest,
)

router = APIRouter()


@router.post("/platform/tenants", response_model=TenantOnboardingResponse, status_code=201)
async def onboard_tenant(
    req: TenantOnboardingRequest,
    _: TenantContext = Depends(require_platform_admin),
):
    return onboard_new_tenant(req)


@router.get("/tenants/by-slug/{slug}")
async def get_tenant_by_slug_route(
    slug: str,
    product: Optional[str] = Query(None, description="Product type to validate ('review' or 'card')"),
    store: ReviewStore = Depends(get_store),
):
    return resolve_tenant_by_slug(slug, product, store)


@router.get("/platform/tenants")
async def list_tenants_admin(_: TenantContext = Depends(require_platform_admin)):
    store = routes_override("get_store", get_store)()
    return store.list_tenants(include_removed=False)


@router.get("/platform/tenants/removed")
async def list_removed_tenants_admin(_: TenantContext = Depends(require_platform_admin)):
    store = routes_override("get_store", get_store)()
    return store.list_removed_tenants()


@router.post("/platform/tenants/{business_id}/remove")
async def remove_tenant_admin(
    business_id: str,
    req: TenantRemoveRequest,
    ctx: TenantContext = Depends(require_platform_admin),
):
    return remove_tenant_account(business_id, req, ctx)


@router.post("/platform/tenants/{business_id}/restore")
async def restore_tenant_admin(
    business_id: str,
    ctx: TenantContext = Depends(require_platform_admin),
):
    return restore_tenant_account(business_id, ctx)


@router.patch("/platform/tenants/{business_id}/status")
async def update_tenant_status(
    business_id: str,
    req: TenantStatusUpdateRequest,
    _: TenantContext = Depends(require_platform_admin),
):
    return change_tenant_status(business_id, req)


@router.get("/platform/tenants/{business_id}")
async def get_tenant_admin(
    business_id: str,
    _: TenantContext = Depends(require_platform_admin),
):
    valid_id = validate_business_id(business_id)
    store = routes_override("get_store", get_store)()
    tenant = store.get_tenant_admin_details(valid_id)
    if not tenant:
        raise HTTPException(status_code=404, detail=f"Tenant '{valid_id}' not found.")
    tenant["profile"] = store.get_business_profile(valid_id)
    return tenant


@router.patch("/platform/tenants/{business_id}/entitlements")
async def update_tenant_entitlements(
    business_id: str,
    req: TenantEntitlementsUpdateRequest,
    _: TenantContext = Depends(require_platform_admin),
):
    return change_tenant_entitlements(business_id, req)


@router.get("/platform/tenants/{business_id}/appearance", response_model=TenantAppearanceResponse)
async def get_tenant_appearance_admin(
    business_id: str,
    _: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)
    tenant = store.get_tenant(target_id)
    if not tenant:
        raise HTTPException(status_code=404, detail=f"Tenant '{valid_id}' not found.")
    profile = store.get_business_profile(target_id)
    return build_tenant_appearance_response(target_id, tenant, profile)


@router.put("/platform/tenants/{business_id}/appearance", response_model=TenantAppearanceResponse)
async def update_tenant_appearance_admin(
    business_id: str,
    req: TenantAppearanceUpdateRequest,
    _: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    return update_tenant_appearance(business_id, req, store)


@router.post("/platform/tenants/{business_id}/card-cover")
async def upload_platform_card_cover(
    business_id: str,
    file: UploadFile = File(...),
    _: TenantContext = Depends(require_platform_admin),
    doc_service: DocumentStorageService = Depends(get_document_storage),
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)
    if not store.get_tenant(target_id):
        raise HTTPException(status_code=404, detail=f"Tenant '{valid_id}' not found.")
    return await save_tenant_brand_image(
        valid_id=target_id,
        target_id=target_id,
        file=file,
        norm_type="cover",
        doc_service=doc_service,
        store=store,
    )


@router.delete("/platform/tenants/{business_id}/card-cover")
async def delete_platform_card_cover(
    business_id: str,
    _: TenantContext = Depends(require_platform_admin),
    doc_service: DocumentStorageService = Depends(get_document_storage),
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)
    if not store.get_tenant(target_id):
        raise HTTPException(status_code=404, detail=f"Tenant '{valid_id}' not found.")
    profile = store.get_business_profile(target_id) or {}
    old_path = profile.get("cover_image_path", "")
    cleanup_tenant_brand_image(old_path, target_id, doc_service)
    updated = store.upsert_business_profile(target_id, {"cover_image_path": ""})
    return {"tenant_id": target_id, "cover_image_path": updated.get("cover_image_path", "")}
