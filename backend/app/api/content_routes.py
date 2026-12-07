"""
FastAPI Routes for Client Business Content Management (Phase 1 & Phase 6).
Strictly scoped to per-tenant products/dishes/services and customer review aspects/highlights.
Forbids all design/theme/template/logo/cover/draft-publish mutations (`extra='forbid'`).
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.app.api.routes import validate_business_id
from backend.app.api.template_schemas import validate_no_injection
from backend.app.core.auth.auth import (
    TenantContext,
    get_store,
    require_tenant_access,
)
from backend.app.core.database.storage import ReviewStore
from backend.app.core.entitlements.entitlements import ENTITLEMENT_REVIEW_MANAGER

content_router = APIRouter()


class ReviewContentItemPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Optional[str] = Field(default=None, max_length=64)
    name: str = Field(..., min_length=1, max_length=80)
    category_group: Optional[str] = Field(default="Featured", max_length=64)
    description: Optional[str] = Field(default="", max_length=200)
    enabled: bool = True
    sort_order: Optional[int] = Field(default=None, ge=0, le=500)

    @model_validator(mode="after")
    def sanitize(self) -> "ReviewContentItemPayload":
        validate_no_injection(self.model_dump(exclude_none=True), "review_content_item")
        return self


class ReviewContentAspectPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: Optional[str] = Field(default=None, max_length=64)
    label: str = Field(..., min_length=1, max_length=60)
    description: Optional[str] = Field(default="", max_length=160)
    icon: Optional[str] = Field(default="✨", max_length=12)
    enabled: bool = True
    sort_order: Optional[int] = Field(default=None, ge=0, le=500)

    @model_validator(mode="after")
    def sanitize(self) -> "ReviewContentAspectPayload":
        validate_no_injection(self.model_dump(exclude_none=True), "review_content_aspect")
        return self


class ReviewContentUpdateRequest(BaseModel):
    """Strict payload allowing ONLY business items/services & review highlights (zero design/theme fields)."""
    model_config = ConfigDict(extra="forbid")

    items: List[ReviewContentItemPayload] = Field(default_factory=list, max_length=60)
    aspects: List[ReviewContentAspectPayload] = Field(default_factory=list, max_length=30)


@content_router.get("/businesses/{business_id}/review-content")
async def get_business_review_content(
    business_id: str,
    ctx: TenantContext = Depends(require_tenant_access("staff", required_entitlement=ENTITLEMENT_REVIEW_MANAGER)),
    store: ReviewStore = Depends(get_store),
):
    """Returns client's category-adapted business offerings and review highlights."""
    validate_business_id(business_id)
    try:
        data = store.content_repo.get_content(ctx.tenant_id)
        data["read_only"] = (ctx.role == "staff" and not ctx.is_platform_admin)
        return data
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@content_router.put("/businesses/{business_id}/review-content")
async def update_business_review_content(
    business_id: str,
    req: ReviewContentUpdateRequest,
    ctx: TenantContext = Depends(require_tenant_access("owner", required_entitlement=ENTITLEMENT_REVIEW_MANAGER)),
    store: ReviewStore = Depends(get_store),
):
    """Saves client's items/services & review aspects without touching centralized Vajra templates/themes."""
    validate_business_id(business_id)
    try:
        updated = store.content_repo.save_content(
            business_id=ctx.tenant_id,
            items=[item.model_dump() for item in req.items],
            aspects=[asp.model_dump() for asp in req.aspects],
            updated_by=ctx.email,
        )
        updated["read_only"] = False
        return {"status": "success", "content": updated}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
