"""Razorpay Standard Checkout, Webhook, and Super Admin Order Audit HTTP routes."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from backend.app.core.auth.auth import (
    TenantContext,
    get_optional_auth_context,
    get_store,
    require_platform_admin,
)
from backend.app.core.database.storage import ReviewStore
from backend.app.core.razorpay_billing import (
    authorize_order_access,
    create_private_checkout_grant,
    create_razorpay_order,
    finalize_paid_order,
    get_public_checkout_config,
    list_private_checkout_grants,
    load_order_by_any_id,
    process_razorpay_webhook,
    request_checkout_email_otp,
    revoke_private_checkout_grant,
    verify_and_finalize_payment,
    verify_checkout_email_otp,
)

razorpay_router = APIRouter(tags=["razorpay_billing"])


class PrivateCheckoutGrantCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    allowed_email: str = Field(min_length=3, max_length=254)
    allowed_slug: str = Field(min_length=3, max_length=60)
    allowed_plan_code: str = Field(min_length=2, max_length=40)
    allowed_billing_cycle: str = Field(default="12_months", min_length=4, max_length=24)
    ttl_seconds: int = Field(default=900, ge=60, le=1800)
    max_orders: int = Field(default=1, ge=1, le=3)


class CheckoutEmailOtpRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=256)


class CheckoutEmailOtpVerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=256)
    otp: str = Field(min_length=4, max_length=12)


class RazorpayCreateOrderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan_code: str = Field(min_length=2, max_length=40)
    billing_cycle: str = Field(default="12_months", max_length=20)
    entitlements: Optional[List[str]] = None
    owner_email: str = Field(min_length=3, max_length=256)
    owner_name: str = Field(default="", max_length=120)
    business_name: str = Field(default="", max_length=160)
    requested_slug: str = Field(default="", max_length=80)
    category: str = Field(default="Business", max_length=80)
    idempotency_key: str = Field(min_length=8, max_length=120)
    tenant_id: Optional[str] = Field(default=None, max_length=80)
    onboarding_verification_token: Optional[str] = Field(default=None, max_length=256)


class RazorpayVerifyPaymentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    razorpay_order_id: str = Field(min_length=4, max_length=80)
    razorpay_payment_id: str = Field(min_length=4, max_length=80)
    razorpay_signature: str = Field(min_length=16, max_length=256)


@razorpay_router.get("/billing/razorpay/config")
async def get_razorpay_checkout_config(
    request: Request,
    store: ReviewStore = Depends(get_store),
):
    private_grant_token = request.headers.get("X-Private-Checkout-Grant")
    return get_public_checkout_config(store=store, private_grant_token=private_grant_token)


@razorpay_router.post("/billing/razorpay/email/request-otp")
async def request_checkout_email_otp_route(
    req: CheckoutEmailOtpRequest,
    request: Request,
    store: ReviewStore = Depends(get_store),
):
    from backend.app.api.routes import _enforce_customer_rate_limit

    _enforce_customer_rate_limit("razorpay_email_otp", request, business_id="checkout")
    private_grant_token = request.headers.get("X-Private-Checkout-Grant")
    return request_checkout_email_otp(store, email=req.email, private_grant_token=private_grant_token)


@razorpay_router.post("/billing/razorpay/email/verify-otp")
async def verify_checkout_email_otp_route(
    req: CheckoutEmailOtpVerifyRequest,
    request: Request,
    store: ReviewStore = Depends(get_store),
):
    from backend.app.api.routes import _enforce_customer_rate_limit

    _enforce_customer_rate_limit("razorpay_email_verify", request, business_id="checkout")
    private_grant_token = request.headers.get("X-Private-Checkout-Grant")
    return verify_checkout_email_otp(store, email=req.email, otp=req.otp, private_grant_token=private_grant_token)


@razorpay_router.post("/billing/razorpay/create-order")
async def create_razorpay_order_route(
    req: RazorpayCreateOrderRequest,
    request: Request,
    ctx: Optional[TenantContext] = Depends(get_optional_auth_context),
    store: ReviewStore = Depends(get_store),
):
    from backend.app.api.routes import _enforce_customer_rate_limit

    _enforce_customer_rate_limit("razorpay_create_order", request, business_id=req.tenant_id or "checkout")
    private_grant_token = request.headers.get("X-Private-Checkout-Grant")
    return create_razorpay_order(
        store,
        plan_code=req.plan_code,
        billing_cycle=req.billing_cycle,
        entitlements=req.entitlements,
        owner_email=req.owner_email,
        owner_name=req.owner_name,
        business_name=req.business_name,
        requested_slug=req.requested_slug,
        category=req.category,
        idempotency_key=req.idempotency_key,
        tenant_id=req.tenant_id,
        onboarding_verification_token=req.onboarding_verification_token,
        actor_ctx=ctx,
        private_grant_token=private_grant_token,
    )


@razorpay_router.post("/billing/razorpay/verify-payment")
async def verify_razorpay_payment_route(
    req: RazorpayVerifyPaymentRequest,
    request: Request,
    ctx: Optional[TenantContext] = Depends(get_optional_auth_context),
    store: ReviewStore = Depends(get_store),
):
    from backend.app.api.routes import _enforce_customer_rate_limit

    _enforce_customer_rate_limit("razorpay_verify", request, business_id="checkout")
    checkout_token = request.headers.get("X-Checkout-Token")
    return verify_and_finalize_payment(
        store,
        razorpay_order_id=req.razorpay_order_id,
        razorpay_payment_id=req.razorpay_payment_id,
        razorpay_signature=req.razorpay_signature,
        actor_ctx=ctx,
        checkout_token=checkout_token,
    )


@razorpay_router.post("/billing/razorpay/webhook")
async def razorpay_webhook_route(
    request: Request,
    store: ReviewStore = Depends(get_store),
):
    raw_body = await request.body()
    signature = request.headers.get("X-Razorpay-Signature", "")
    event_id = request.headers.get("X-Razorpay-Event-Id", "")
    return process_razorpay_webhook(store, raw_body, signature, event_id_header=event_id)


@razorpay_router.get("/billing/razorpay/orders/{order_id}")
async def get_razorpay_order_status_route(
    order_id: str,
    request: Request,
    ctx: Optional[TenantContext] = Depends(get_optional_auth_context),
    store: ReviewStore = Depends(get_store),
):
    order_row = load_order_by_any_id(store, order_id)
    if not order_row:
        raise HTTPException(404, "Payment order not found.")
    checkout_token = request.headers.get("X-Checkout-Token")
    authorize_order_access(order_row, actor_ctx=ctx, checkout_token=checkout_token)
    return {
        "order_id": order_row["id"],
        "tenant_id": order_row["tenant_id"],
        "plan_code": order_row["plan_code"],
        "billing_cycle": order_row["billing_cycle"],
        "entitlements": order_row["entitlements"],
        "amount_paise": order_row["expected_amount_paise"],
        "currency": order_row["currency"],
        "razorpay_order_id": order_row["razorpay_order_id"],
        "razorpay_payment_id": order_row["razorpay_payment_id"],
        "payment_mode": order_row["payment_mode"],
        "status": order_row["status"],
        "refunded_amount_paise": order_row["refunded_amount_paise"],
        "provisioning_status": order_row["provisioning_status"],
        "provisioning_error": order_row["provisioning_error"],
        "subscription_id": order_row["subscription_id"],
        "paid_at": order_row["paid_at"],
    }


@razorpay_router.post("/billing/razorpay/orders/{order_id}/retry-provisioning")
async def retry_razorpay_order_provisioning(
    order_id: str,
    _: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    order_row = load_order_by_any_id(store, order_id)
    if not order_row:
        raise HTTPException(404, "Payment order not found.")
    if order_row["status"] != "paid":
        raise HTTPException(409, f"Order status is '{order_row['status']}'; only captured paid orders can retry provisioning.")
    return finalize_paid_order(store, order_row, order_row["razorpay_payment_id"])


@razorpay_router.get("/platform/billing/razorpay/orders")
async def list_platform_razorpay_orders(
    tenant_id: Optional[str] = None,
    _: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    with store._connect() as db:
        if tenant_id:
            rows = db.execute(
                """
                SELECT id, tenant_id, owner_email, business_name, plan_code, expected_amount_paise,
                       currency, razorpay_order_id, razorpay_payment_id, payment_mode, status,
                       provisioning_status, subscription_id, paid_at, created_at
                FROM payment_orders WHERE tenant_id = ? ORDER BY created_at DESC LIMIT 100
                """,
                (tenant_id,),
            ).fetchall()
        else:
            rows = db.execute(
                """
                SELECT id, tenant_id, owner_email, business_name, plan_code, expected_amount_paise,
                       currency, razorpay_order_id, razorpay_payment_id, payment_mode, status,
                       provisioning_status, subscription_id, paid_at, created_at
                FROM payment_orders ORDER BY created_at DESC LIMIT 100
                """
            ).fetchall()
    return [
        {
            "order_id": r[0],
            "tenant_id": r[1],
            "owner_email": r[2],
            "business_name": r[3],
            "plan_code": r[4],
            "amount_paise": int(r[5]),
            "currency": r[6],
            "razorpay_order_id": r[7],
            "razorpay_payment_id": r[8] or "",
            "payment_mode": r[9],
            "status": r[10],
            "provisioning_status": r[11],
            "subscription_id": r[12] or "",
            "paid_at": r[13],
            "created_at": r[14],
        }
        for r in rows
    ]


@razorpay_router.post("/platform/billing/razorpay/private-grants")
async def create_platform_private_checkout_grant(
    req: PrivateCheckoutGrantCreateRequest,
    admin_ctx: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    return create_private_checkout_grant(
        store,
        issued_by_user_id=admin_ctx.user_id,
        allowed_email=req.allowed_email,
        allowed_slug=req.allowed_slug,
        allowed_plan_code=req.allowed_plan_code,
        allowed_billing_cycle=req.allowed_billing_cycle,
        ttl_seconds=req.ttl_seconds,
        max_orders=req.max_orders,
    )


@razorpay_router.post("/platform/billing/razorpay/private-grants/{grant_id}/revoke")
async def revoke_platform_private_checkout_grant(
    grant_id: str,
    _: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    return revoke_private_checkout_grant(store, grant_id=grant_id)


@razorpay_router.get("/platform/billing/razorpay/private-grants")
async def list_platform_private_checkout_grants(
    _: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    return list_private_checkout_grants(store)
