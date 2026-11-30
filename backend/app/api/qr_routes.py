"""
VRAJA AI — QR Integration API Routes.
Exposes tenant QR asset streaming, allocation, inventory query, and lifecycle integration
by delegating to the standalone Product C (QR System) M2M endpoints.

Invariants:
- All Product C calls strictly use the canonical registered tenant slug (tenants.slug).
- Product A Owner Portal maintains the AGENTS.md invariant: no client-facing raw QR generator controls.
- Automatic zero-touch provisioning: if a tenant's dynamic QR is not yet allocated in Product C,
  it is safely allocated on first demand from Product C inventory.
"""

import logging
from typing import Optional, Dict, Any, List
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field

from backend.app.core.auth.auth import (
    TenantContext,
    get_store,
    require_tenant_access,
    get_optional_auth_context,
)
from backend.app.core.database.storage import ReviewStore
from backend.app.core.qr.qr_client import (
    QRServiceClient,
    get_qr_client,
    QRClientError,
    QRNotFoundError,
    QRServiceUnavailableError,
    QRValidationError,
    QRAuthenticationError,
    QRInventoryExhaustedError,
)

logger = logging.getLogger("backend.app.qr_routes")

qr_router = APIRouter(tags=["qr_integration"])


class QRAllocatePayload(BaseModel):
    product_type: str = Field(..., description="'review_manager' or 'digital_card'")
    table_number: Optional[str] = Field(None, description="Optional table number for dining standees")
    notes: Optional[str] = Field(None, description="Optional notes for assignment")


class QRDeactivatePayload(BaseModel):
    qr_id: Optional[str] = Field(None, description="Optional specific QR ID to deactivate")
    product_type: Optional[str] = Field(None, description="Optional product type filter")
    reason: Optional[str] = Field("Manager requested deactivation", description="Reason for deactivation")


def _get_active_tenant_or_404(tenant_id: str, store: ReviewStore) -> Dict[str, Any]:
    """Retrieves tenant record and verifies active status."""
    clean_id = store.resolve_tenant_id(tenant_id) or tenant_id.strip().lower()
    tenant = store.get_tenant(clean_id)
    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Business '{tenant_id}' not found.",
        )
    if tenant.get("status") == "inactive" or tenant.get("is_active") is False:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Business account '{tenant.get('business_name', tenant_id)}' is inactive or suspended.",
        )
    return tenant


# ==============================================================================
# 1. DIGITAL CARD QR ASSET (STREAMING PNG)
# ==============================================================================
@qr_router.get("/tenants/{tenant_id}/qr/card-asset")
async def get_digital_card_qr_asset(
    tenant_id: str,
    size: int = Query(400, ge=100, le=1000, description="QR image size in pixels"),
    store: ReviewStore = Depends(get_store),
    client: QRServiceClient = Depends(get_qr_client),
):
    """
    Streams high-resolution PNG QR asset for the tenant's Digital Card.
    Decodes directly to Product C gateway /q/{token} redirecting to {slug}.{domain}/card.
    Auto-allocates from Product C inventory if not yet allocated.
    """
    tenant = _get_active_tenant_or_404(tenant_id, store)
    canonical_slug = client.resolve_canonical_slug(tenant["id"], store)
    biz_name = tenant.get("business_name") or canonical_slug

    try:
        # Try fetching existing asset
        png_bytes = await client.get_card_qr_asset_async(canonical_slug, size=size)
    except QRNotFoundError:
        # Auto-provision from Product C inventory on first demand
        logger.info(f"Digital Card QR not found for '{canonical_slug}'. Auto-allocating from inventory...")
        dest_url = client.build_destination_url(canonical_slug, product_type="digital_card")
        try:
            await client.allocate_qr_async(
                tenant_slug=canonical_slug,
                business_name=biz_name,
                destination_url=dest_url,
                product_type="digital_card",
                idempotency_key=f"auto_card_{canonical_slug}",
                notes="Auto-allocated via VRAJA AI Digital Card asset request",
            )
            png_bytes = await client.get_card_qr_asset_async(canonical_slug, size=size)
        except QRInventoryExhaustedError:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="QR inventory exhausted in QR System. Please contact support.",
            )
        except QRClientError as e:
            logger.error(f"Failed auto-allocating Card QR for '{canonical_slug}': {e}")
            raise HTTPException(status_code=e.status_code, detail=e.message)
    except QRServiceUnavailableError as e:
        logger.warning(f"QR Service unavailable when fetching card QR asset: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="QR Generation Service is temporarily unreachable. Please try again later.",
        )
    except QRClientError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)

    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Cache-Control": "public, max-age=86400",
            "Content-Disposition": f'inline; filename="{canonical_slug}_card_qr.png"',
        },
    )


# ==============================================================================
# 2. DIGITAL CARD QR INFO (METADATA)
# ==============================================================================
@qr_router.get("/tenants/{tenant_id}/qr/card-info")
async def get_digital_card_qr_info(
    tenant_id: str,
    store: ReviewStore = Depends(get_store),
    client: QRServiceClient = Depends(get_qr_client),
):
    """
    Returns metadata for tenant's Digital Card QR (redirect URL, token, destination).
    Auto-allocates if not yet provisioned.
    """
    tenant = _get_active_tenant_or_404(tenant_id, store)
    canonical_slug = client.resolve_canonical_slug(tenant["id"], store)
    biz_name = tenant.get("business_name") or canonical_slug

    try:
        qrs = await client.list_tenant_qrs_async(
            tenant_slug=canonical_slug,
            product_type="digital_card",
            status="active",
        )
        if not qrs:
            # Auto-allocate
            dest_url = client.build_destination_url(canonical_slug, product_type="digital_card")
            alloc_res = await client.allocate_qr_async(
                tenant_slug=canonical_slug,
                business_name=biz_name,
                destination_url=dest_url,
                product_type="digital_card",
                idempotency_key=f"auto_card_{canonical_slug}",
                notes="Auto-allocated via VRAJA AI Digital Card info request",
            )
            return {
                "tenant_id": tenant["id"],
                "canonical_slug": canonical_slug,
                "qr_id": alloc_res.get("qr_id"),
                "token": alloc_res.get("token"),
                "redirect_url": alloc_res.get("redirect_url"),
                "destination_url": alloc_res.get("destination_url"),
                "product_type": "digital_card",
                "status": alloc_res.get("status", "active"),
                "is_dynamic": True,
            }

        card_qr = qrs[0]
        return {
            "tenant_id": tenant["id"],
            "canonical_slug": canonical_slug,
            "qr_id": card_qr.get("qr_id"),
            "token": card_qr.get("token"),
            "redirect_url": card_qr.get("redirect_url"),
            "destination_url": card_qr.get("destination_url"),
            "product_type": "digital_card",
            "status": card_qr.get("status", "active"),
            "is_dynamic": True,
        }
    except QRClientError as e:
        logger.error(f"Error fetching Card QR info for '{canonical_slug}': {e}")
        raise HTTPException(status_code=e.status_code, detail=e.message)


# ==============================================================================
# 3. REVIEW MANAGER QR ASSET (STREAMING PNG)
# ==============================================================================
@qr_router.get("/tenants/{tenant_id}/qr/review-asset")
async def get_review_qr_asset(
    tenant_id: str,
    table_number: Optional[str] = Query(None, description="Optional table number"),
    size: int = Query(400, ge=100, le=1000, description="QR image size in pixels"),
    store: ReviewStore = Depends(get_store),
    client: QRServiceClient = Depends(get_qr_client),
):
    """
    Streams high-resolution PNG QR asset for Review Assistant.
    Retrieves existing active assignment from Product C.
    Does NOT auto-allocate: unassigned table numbers return 404.
    """
    tenant = _get_active_tenant_or_404(tenant_id, store)
    canonical_slug = client.resolve_canonical_slug(tenant["id"], store)

    try:
        # Find active assignment for this table
        qrs = await client.list_tenant_qrs_async(
            tenant_slug=canonical_slug,
            product_type="review_manager",
            status="active",
            table_number=table_number,
        )
        if not qrs:
            tbl_desc = f" for table '{table_number}'" if table_number else ""
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No active Review QR assigned to tenant '{canonical_slug}'{tbl_desc}. Please allocate via manager portal.",
            )

        qr_id = qrs[0]["qr_id"]
        png_bytes = await client.get_qr_asset_async(canonical_slug, qr_id=qr_id, size=size)

    except HTTPException:
        raise
    except QRClientError as e:
        logger.error(f"Error fetching Review QR asset for '{canonical_slug}': {e}")
        raise HTTPException(status_code=e.status_code, detail=e.message)

    suffix = f"_{table_number}" if table_number else ""
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Cache-Control": "public, max-age=86400",
            "Content-Disposition": f'inline; filename="{canonical_slug}_review_qr{suffix}.png"',
        },
    )


# ==============================================================================
# 4. REVIEW MANAGER QR INFO (METADATA)
# ==============================================================================
@qr_router.get("/tenants/{tenant_id}/qr/review-info")
async def get_review_qr_info(
    tenant_id: str,
    table_number: Optional[str] = Query(None, description="Optional table number"),
    store: ReviewStore = Depends(get_store),
    client: QRServiceClient = Depends(get_qr_client),
):
    """
    Returns metadata for tenant's Review Assistant QR (redirect URL, token, destination).
    Does NOT auto-allocate: unassigned table numbers return 404.
    """
    tenant = _get_active_tenant_or_404(tenant_id, store)
    canonical_slug = client.resolve_canonical_slug(tenant["id"], store)

    try:
        qrs = await client.list_tenant_qrs_async(
            tenant_slug=canonical_slug,
            product_type="review_manager",
            status="active",
            table_number=table_number,
        )
        if not qrs:
            tbl_desc = f" for table '{table_number}'" if table_number else ""
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No active Review QR found for tenant '{canonical_slug}'{tbl_desc}.",
            )

        item = qrs[0]
        return {
            "tenant_id": tenant["id"],
            "canonical_slug": canonical_slug,
            "qr_id": item.get("qr_id"),
            "token": item.get("token"),
            "redirect_url": item.get("redirect_url"),
            "destination_url": item.get("destination_url"),
            "product_type": "review_manager",
            "table_number": item.get("table_number"),
            "status": item.get("status", "active"),
            "is_dynamic": True,
        }
    except HTTPException:
        raise
    except QRClientError as e:
        logger.error(f"Error fetching Review QR info for '{canonical_slug}': {e}")
        raise HTTPException(status_code=e.status_code, detail=e.message)


# ==============================================================================
# 5. LIST TENANT QR ASSIGNMENTS (MANAGER ONLY)
# ==============================================================================
@qr_router.get("/tenants/{tenant_id}/qr/list")
async def list_tenant_qrs(
    tenant_id: str,
    product_type: Optional[str] = Query(None, description="Optional product filter"),
    qr_status: Optional[str] = Query(None, alias="status", description="Optional status filter"),
    auth_ctx: TenantContext = Depends(require_tenant_access(required_role="manager")),
    store: ReviewStore = Depends(get_store),
    client: QRServiceClient = Depends(get_qr_client),
):
    """Lists all assigned QR codes for the authenticated tenant."""
    # Tenant boundary enforcement: ensure user has access to this tenant
    resolved_id = store.resolve_tenant_id(tenant_id)
    if auth_ctx.tenant_id != resolved_id and not auth_ctx.is_platform_admin and auth_ctx.role != "platform_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Cannot view QR codes for another tenant.",
        )

    tenant = _get_active_tenant_or_404(tenant_id, store)
    canonical_slug = client.resolve_canonical_slug(tenant["id"], store)

    try:
        items = await client.list_tenant_qrs_async(
            tenant_slug=canonical_slug,
            product_type=product_type,
            status=qr_status,
        )
        return {
            "tenant_id": tenant["id"],
            "canonical_slug": canonical_slug,
            "total": len(items),
            "items": items,
        }
    except QRClientError as e:
        logger.error(f"Error listing QRs for '{canonical_slug}': {e}")
        raise HTTPException(status_code=e.status_code, detail=e.message)


# ==============================================================================
# 6. ALLOCATE QR CODE (MANAGER ONLY)
# ==============================================================================
@qr_router.post("/tenants/{tenant_id}/qr/allocate")
async def allocate_qr_code(
    tenant_id: str,
    payload: QRAllocatePayload,
    auth_ctx: TenantContext = Depends(require_tenant_access(required_role="manager")),
    store: ReviewStore = Depends(get_store),
    client: QRServiceClient = Depends(get_qr_client),
):
    """Allocates a QR code for a specific product and optional table."""
    resolved_id = store.resolve_tenant_id(tenant_id)
    if auth_ctx.tenant_id != resolved_id and not auth_ctx.is_platform_admin and auth_ctx.role != "platform_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Cannot allocate QR codes for another tenant.",
        )

    tenant = _get_active_tenant_or_404(tenant_id, store)
    canonical_slug = client.resolve_canonical_slug(tenant["id"], store)
    biz_name = tenant.get("business_name") or canonical_slug

    dest_url = client.build_destination_url(
        canonical_slug,
        product_type=payload.product_type,
        table_number=payload.table_number,
    )

    try:
        res = await client.allocate_qr_async(
            tenant_slug=canonical_slug,
            business_name=biz_name,
            destination_url=dest_url,
            product_type=payload.product_type,
            table_number=payload.table_number,
            notes=payload.notes,
        )
        return res
    except QRClientError as e:
        logger.error(f"Error allocating QR for '{canonical_slug}': {e}")
        raise HTTPException(status_code=e.status_code, detail=e.message)


# ==============================================================================
# 7. DEACTIVATE QR CODES (MANAGER ONLY)
# ==============================================================================
@qr_router.post("/tenants/{tenant_id}/qr/deactivate")
async def deactivate_qr_codes(
    tenant_id: str,
    payload: QRDeactivatePayload,
    auth_ctx: TenantContext = Depends(require_tenant_access(required_role="manager")),
    store: ReviewStore = Depends(get_store),
    client: QRServiceClient = Depends(get_qr_client),
):
    """Deactivates assigned QR codes for the authenticated tenant."""
    resolved_id = store.resolve_tenant_id(tenant_id)
    if auth_ctx.tenant_id != resolved_id and not auth_ctx.is_platform_admin and auth_ctx.role != "platform_admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Cannot deactivate QR codes for another tenant.",
        )

    tenant = _get_active_tenant_or_404(tenant_id, store)
    canonical_slug = client.resolve_canonical_slug(tenant["id"], store)

    try:
        res = await client.deactivate_qrs_async(
            tenant_slug=canonical_slug,
            qr_id=payload.qr_id,
            product_type=payload.product_type,
            reason=payload.reason,
        )
        return res
    except QRClientError as e:
        logger.error(f"Error deactivating QRs for '{canonical_slug}': {e}")
        raise HTTPException(status_code=e.status_code, detail=e.message)
