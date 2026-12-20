"""Platform Admin tenant management, onboarding, slug lookup, and appearance HTTP routes."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse

from backend.app.api.dependencies import (
    canonical_tenant_id,
    cleanup_tenant_brand_image,
    routes_override,
    save_tenant_brand_image,
    validate_business_id,
)
from backend.app.api.document_storage import DocumentStorageService, get_document_storage
from backend.app.api.tenant_service import (
    TenantProvisioningError,
    build_tenant_appearance_response,
    change_tenant_entitlements,
    change_tenant_status,
    onboard_new_tenant,
    remove_tenant_account,
    resolve_tenant_by_slug,
    restore_tenant_account,
    update_tenant_appearance,
)
from backend.app.core.auth.auth import TenantContext, get_store, require_auth_context, require_platform_admin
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
    try:
        return onboard_new_tenant(req)
    except TenantProvisioningError as exc:
        return JSONResponse(status_code=exc.status_code, content=exc.to_dict())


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


@router.get("/platform/tenants/{business_id}/lifecycle")
async def get_tenant_lifecycle_details(
    business_id: str,
    _: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    """Returns client access URLs, subscription status, activation state, outbox history, and security audit."""
    import os
    from backend.app.core.email_outbox import list_tenant_outbox
    from backend.app.core.subscriptions import get_latest_subscription

    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)
    tenant = store.get_tenant(target_id)
    if not tenant:
        raise HTTPException(status_code=404, detail=f"Tenant '{valid_id}' not found.")

    from backend.app.core.email_urls import build_card_url, build_login_url, build_review_url

    slug = tenant.get("slug") or target_id
    sub = get_latest_subscription(store, target_id)
    outbox = list_tenant_outbox(store, target_id)

    with store._connect() as db:
        owners = db.execute(
            """
            SELECT u.id, u.email, u.display_name, u.is_active, u.account_activated_at, m.role
            FROM tenant_memberships m
            JOIN users u ON u.id = m.user_id
            WHERE m.tenant_id = ?
            ORDER BY m.created_at ASC
            """,
            (target_id,),
        ).fetchall()
        audit = db.execute(
            """
            SELECT id, event_type, reason, ip_address, created_at
            FROM client_security_audit
            WHERE tenant_id = ?
            ORDER BY created_at DESC LIMIT 20
            """,
            (target_id,),
        ).fetchall()

    entitlements = tenant.get("entitlements") or []
    return {
        "tenant_id": target_id,
        "business_name": tenant.get("business_name", target_id),
        "slug": slug,
        "status": tenant.get("status", "active"),
        "entitlements": entitlements,
        "urls": {
            "login_url": build_login_url(slug),
            "review_url": build_review_url(slug) if "review_manager" in entitlements else None,
            "card_url": build_card_url(slug) if "digital_card" in entitlements else None,
        },
        "owners": [
            {
                "id": o[0],
                "email": o[1],
                "display_name": o[2],
                "is_active": bool(o[3]),
                "activated": bool(o[4]),
                "role": o[5],
            }
            for o in owners
        ],
        "subscription": sub,
        "email_history": outbox,
        "security_audit": [
            {"id": a[0], "event_type": a[1], "reason": a[2], "ip_address": a[3], "created_at": a[4]}
            for a in audit
        ],
    }


@router.post("/platform/tenants/{business_id}/resend-activation")
async def resend_tenant_activation(
    business_id: str,
    _: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    """Issues a fresh 24h activation invitation (revoking prior ones) and dispatches email."""
    import os
    import time
    from backend.app.core.auth.activation import create_invitation_in_tx
    from backend.app.core.email_outbox import dispatch_outbox_item, enqueue_email
    from backend.app.core.email_templates import render_activation_email

    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)
    tenant = store.get_tenant(target_id)
    if not tenant:
        raise HTTPException(status_code=404, detail=f"Tenant '{valid_id}' not found.")

    slug = tenant.get("slug") or target_id
    domain = (os.getenv("PRIMARY_PLATFORM_DOMAIN") or "vajra-tech.in").strip().lower()
    with store._connect() as db:
        owner = db.execute(
            """
            SELECT u.id, u.email, u.display_name
            FROM tenant_memberships m JOIN users u ON u.id = m.user_id
            WHERE m.tenant_id = ? AND m.role = 'owner' AND u.is_active = 1
            LIMIT 1
            """,
            (target_id,),
        ).fetchone()
        if not owner:
            raise HTTPException(status_code=404, detail="No active tenant owner found.")
        from backend.app.core.email_urls import build_activation_url, build_login_url

        raw_tok = create_invitation_in_tx(db, user_id=owner[0], tenant_id=target_id, purpose="activation")
        subj, txt, htm = render_activation_email(
            owner_name=owner[2] or owner[1],
            business_name=tenant.get("business_name", target_id),
            activation_url=build_activation_url(slug, raw_tok),
            login_url=build_login_url(slug),
        )
        out = enqueue_email(
            db,
            idempotency_key=f"act_resend:{target_id}:{owner[0]}:{int(time.time() * 1000)}",
            recipient_email=owner[1],
            template_type="activation_invitation",
            subject=subj,
            body_text=txt,
            body_html=htm,
            tenant_id=target_id,
            user_id=owner[0],
            sensitive_redacted=True,
            expires_at=time.time() + 86400,
        )
        db.commit()
    res = dispatch_outbox_item(store, out["id"])
    return {"status": res.get("status", "pending"), "outbox_id": out["id"]}


@router.post("/platform/tenants/{business_id}/subscription/renew")
async def renew_tenant_subscription_route(
    business_id: str,
    payload: dict,
    _: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    from backend.app.core.email_outbox import process_pending_outbox
    from backend.app.core.subscriptions import renew_or_upgrade_subscription

    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)
    if not store.get_tenant(target_id):
        raise HTTPException(status_code=404, detail=f"Tenant '{valid_id}' not found.")

    sub = renew_or_upgrade_subscription(
        store,
        tenant_id=target_id,
        plan_code=payload.get("plan_code"),
        billing_cycle=payload.get("billing_cycle", "12_months"),
        entitlements=payload.get("entitlements"),
        duration_days=payload.get("duration_days"),
        payment_status=payload.get("payment_status", "paid"),
        action=payload.get("action", "renewed"),
        currency=payload.get("currency", "INR"),
        discount_amount=float(payload.get("discount_amount") or 0.0),
        payment_reference=payload.get("payment_reference") or "",
    )
    process_pending_outbox(store, limit=5)
    return {"status": "ok", "subscription": sub}


@router.post("/platform/tenants/{business_id}/manual-recovery")
async def manual_support_account_recovery(
    business_id: str,
    payload: dict,
    ctx: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    """VAJRA Support verified manual recovery: requires Super Admin reauthentication and audit reason."""
    import os
    import time
    import uuid
    from backend.app.core.auth.activation import create_invitation_in_tx
    from backend.app.core.auth.auth import verify_password
    from backend.app.core.email_outbox import dispatch_outbox_item, enqueue_email
    from backend.app.core.email_templates import render_email_change_verification, render_security_confirmation_email

    admin_pw = str(payload.get("admin_password") or "")
    reason = str(payload.get("reason") or "").strip()
    replacement_email = str(payload.get("replacement_email") or "").strip().lower()
    if not admin_pw or len(reason) < 5 or "@" not in replacement_email:
        raise HTTPException(422, "Super Admin password, recovery reason, and valid replacement_email are required.")

    admin_user = store.get_user_by_id(ctx.user_id)
    if not admin_user or not verify_password(admin_pw, admin_user["password_hash"]):
        raise HTTPException(403, "Super Admin reauthentication failed.")

    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)
    tenant = store.get_tenant(target_id)
    if not tenant:
        raise HTTPException(status_code=404, detail=f"Tenant '{valid_id}' not found.")

    slug = tenant.get("slug") or target_id
    domain = (os.getenv("PRIMARY_PLATFORM_DOMAIN") or "vajra-tech.in").strip().lower()
    now = time.time()
    outbox_ids = []

    with store._connect() as db:
        owner = db.execute(
            """
            SELECT u.id, u.email FROM tenant_memberships m
            JOIN users u ON u.id = m.user_id
            WHERE m.tenant_id = ? AND m.role = 'owner' AND u.is_active = 1
            LIMIT 1
            """,
            (target_id,),
        ).fetchone()
        if not owner:
            raise HTTPException(404, "No active tenant owner found.")

        owner_id, old_email = owner
        db.execute("UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL", (now, owner_id))
        raw_tok = create_invitation_in_tx(
            db, user_id=owner_id, tenant_id=target_id, purpose="email_change", target_email=replacement_email
        )
        db.execute(
            """
            INSERT INTO client_security_audit (id, tenant_id, user_id, actor_user_id, event_type, reason, created_at)
            VALUES (?, ?, ?, ?, 'support_manual_recovery', ?, ?)
            """,
            (f"aud_{uuid.uuid4().hex[:14]}", target_id, owner_id, ctx.user_id, reason, now),
        )
        from backend.app.core.email_urls import build_verify_email_url

        subj_new, txt_new, htm_new = render_email_change_verification(
            business_name=tenant.get("business_name", target_id),
            verify_url=build_verify_email_url(slug, raw_tok),
        )
        out_new = enqueue_email(
            db,
            idempotency_key=f"sup_rec_new:{target_id}:{owner_id}:{int(now * 1000)}",
            recipient_email=replacement_email,
            template_type="email_change_verification",
            subject=subj_new,
            body_text=txt_new,
            body_html=htm_new,
            tenant_id=target_id,
            user_id=owner_id,
            sensitive_redacted=True,
        )
        outbox_ids.append(out_new["id"])

        subj_old, txt_old, htm_old = render_security_confirmation_email(
            title="Account Recovery Initiated by VAJRA Support",
            business_name=tenant.get("business_name", target_id),
            detail="VAJRA Support initiated a verified email change recovery for your business account. Active sessions have been revoked.",
        )
        out_old = enqueue_email(
            db,
            idempotency_key=f"sup_rec_old:{target_id}:{owner_id}:{int(now * 1000)}",
            recipient_email=old_email,
            template_type="support_recovery_notice",
            subject=subj_old,
            body_text=txt_old,
            body_html=htm_old,
            tenant_id=target_id,
            user_id=owner_id,
        )
        outbox_ids.append(out_old["id"])
        db.commit()

    for oid in outbox_ids:
        dispatch_outbox_item(store, oid)
    return {"status": "ok", "message": "Verification sent to replacement email and security notice sent to prior email."}


@router.post("/platform/subscriptions/process-reminders")
async def trigger_subscription_reminders(
    _: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    from backend.app.core.email_outbox import process_pending_outbox
    from backend.app.core.subscriptions import process_subscription_reminders

    reminders = process_subscription_reminders(store)
    dispatched = process_pending_outbox(store, limit=50)
    return {"reminders_queued": reminders, "outbox_dispatched": dispatched}


@router.post("/platform/tenants/{business_id}/outbox/{outbox_id}/resend")
async def resend_tenant_outbox_email(
    business_id: str,
    outbox_id: str,
    _: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    from backend.app.core.email_outbox import resend_non_sensitive_outbox_item

    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)
    try:
        return resend_non_sensitive_outbox_item(store, target_id, outbox_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(400, str(exc)) from exc


def _render_subscription_receipt_response(store: ReviewStore, tenant_id: str, subscription_id: str):
    import json as _json
    from fastapi.responses import Response
    from backend.app.core.email_urls import is_test_environment
    from backend.app.core.receipt_pdf import generate_payment_receipt_pdf
    from backend.app.core.subscriptions import COMMERCIAL_PLANS, format_ist_date

    with store._connect() as db:
        srow = db.execute(
            """
            SELECT s.id, s.tenant_id, s.plan_code, s.billing_cycle, s.entitlements_json, s.payment_status,
                   s.activated_at, s.expires_at, s.duration_days, s.currency,
                   s.base_price, s.discount_amount, s.final_amount, s.payment_reference,
                   s.receipt_number, s.payment_date, t.business_name,
                   (SELECT u.display_name FROM tenant_memberships tm JOIN users u ON u.id = tm.user_id WHERE tm.tenant_id = t.id AND tm.role = 'owner' LIMIT 1),
                   (SELECT u.email FROM tenant_memberships tm JOIN users u ON u.id = tm.user_id WHERE tm.tenant_id = t.id AND tm.role = 'owner' LIMIT 1)
            FROM subscriptions s
            JOIN tenants t ON t.id = s.tenant_id
            WHERE s.id = ? AND s.tenant_id = ?
            LIMIT 1
            """,
            (subscription_id, tenant_id),
        ).fetchone()
    if not srow:
        raise HTTPException(404, "Subscription receipt not found.")

    (
        _sid, _tid, plan_code, cycle, ent_json, pay_status, act_at, exp_at,
        dur_days, cur, base_p, disc_a, final_a, pay_ref, r_no, pay_dt,
        biz_name, owner_name, owner_email,
    ) = srow
    if pay_status not in ("paid", "manual_confirmed") or not r_no:
        raise HTTPException(409, "No confirmed payment receipt exists for this subscription.")

    plan_info = COMMERCIAL_PLANS.get(plan_code, {"name": plan_code, "price_inr": 0})
    dur_label = (
        f"{dur_days} Days (Custom)"
        if cycle == "custom" and dur_days
        else ("6 Months" if cycle == "6_months" else "12 Months (Annual)")
    )
    label_map = {"review_manager": "Review Management System", "digital_card": "Digital Business Card"}
    pdf_bytes = generate_payment_receipt_pdf(
        receipt_number=r_no,
        customer_name=owner_name or (owner_email or "Customer").split("@")[0].title(),
        business_name=biz_name or tenant_id,
        customer_email=owner_email or "",
        payment_date=format_ist_date(pay_dt or act_at),
        payment_reference=pay_ref or "",
        payment_status=pay_status,
        purchased_products=[label_map.get(e, e) for e in _json.loads(ent_json or "[]")],
        plan_name=plan_info["name"],
        duration_label=dur_label,
        start_date=format_ist_date(act_at),
        expiry_date=format_ist_date(exp_at),
        base_price=float(base_p if base_p is not None else plan_info.get("price_inr", 0)),
        discount_amount=float(disc_a or 0.0),
        final_amount=float(final_a if final_a is not None else 0.0),
        currency=cur or "INR",
        is_test=is_test_environment(),
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="VAJRA-Receipt-{r_no}.pdf"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/platform/tenants/{business_id}/subscriptions/{subscription_id}/receipt")
async def download_tenant_receipt_admin(
    business_id: str,
    subscription_id: str,
    _: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)
    return _render_subscription_receipt_response(store, target_id, subscription_id)


@router.get("/subscriptions/{subscription_id}/receipt")
async def download_own_subscription_receipt(
    subscription_id: str,
    ctx: TenantContext = Depends(require_auth_context),
    store: ReviewStore = Depends(get_store),
):
    return _render_subscription_receipt_response(store, ctx.tenant_id, subscription_id)


from pydantic import BaseModel as _BaseModel, ConfigDict as _ConfigDict, Field as _Field  # noqa: E402


class AdminTenantUpdateRequest(_BaseModel):
    """Explicit allowlist for Super Admin post-onboarding tenant edits. Never allows tenant_id or slug."""

    model_config = _ConfigDict(extra="forbid")

    business_name: Optional[str] = _Field(default=None, min_length=1, max_length=150)
    category: Optional[str] = _Field(default=None, max_length=100)
    branch: Optional[str] = _Field(default=None, max_length=100)
    description: Optional[str] = _Field(default=None, max_length=2000)
    tagline: Optional[str] = _Field(default=None, max_length=300)
    contact_phone: Optional[str] = _Field(default=None, max_length=40)
    contact_email: Optional[str] = _Field(default=None, max_length=256)
    address: Optional[str] = _Field(default=None, max_length=500)
    website_url: Optional[str] = _Field(default=None, max_length=500)
    opening_hours: Optional[str] = _Field(default=None, max_length=250)
    review_url: Optional[str] = _Field(default=None, max_length=2000)
    instagram_url: Optional[str] = _Field(default=None, max_length=500)
    facebook_url: Optional[str] = _Field(default=None, max_length=500)
    whatsapp_url: Optional[str] = _Field(default=None, max_length=500)
    owner_name: Optional[str] = _Field(default=None, max_length=150)


@router.patch("/platform/tenants/{business_id}")
async def update_tenant_admin(
    business_id: str,
    req: AdminTenantUpdateRequest,
    ctx: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    """Atomically update editable tenant, business profile, and owner display name fields with audit logging."""
    import time as _time
    import uuid as _uuid
    from backend.app.core.database.transaction import transaction as _tx
    from backend.app.core.tenants.google_reviews import google_review_manager, validate_google_review_url

    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)
    existing = store.get_tenant(target_id)
    if not existing:
        raise HTTPException(status_code=404, detail=f"Tenant '{valid_id}' not found.")

    fields = req.model_fields_set
    if not fields:
        return {"tenant_id": target_id, "updated_fields": [], "tenant": store.get_tenant_admin_details(target_id)}

    if "review_url" in fields and req.review_url is not None and req.review_url.strip():
        try:
            validated_review_url = validate_google_review_url(req.review_url, allow_empty=True)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    else:
        validated_review_url = req.review_url.strip() if ("review_url" in fields and req.review_url is not None) else None

    now = _time.time()
    changed_fields: list[str] = []

    with _tx(store._connect, immediate=True) as db:
        t_cols = {r[1] for r in db.execute("PRAGMA table_info(tenants)").fetchall()}
        t_updates: dict[str, object] = {}
        if "business_name" in fields and req.business_name is not None:
            t_updates["business_name"] = req.business_name.strip()
        if "category" in fields and req.category is not None:
            t_updates["category"] = req.category.strip()
        if "branch" in fields and req.branch is not None:
            t_updates["branch"] = req.branch.strip()
        if "description" in fields and req.description is not None:
            t_updates["description"] = req.description.strip()
        if "review_url" in fields and validated_review_url is not None:
            t_updates["review_url"] = validated_review_url
        if "contact_phone" in fields and req.contact_phone is not None and "contact_phone" in t_cols:
            t_updates["contact_phone"] = req.contact_phone.strip()
        if "contact_email" in fields and req.contact_email is not None and "contact_email" in t_cols:
            t_updates["contact_email"] = req.contact_email.strip().lower()

        if t_updates:
            set_sql = ", ".join(f"{k} = ?" for k in t_updates) + ", updated_at = ?"
            db.execute(f"UPDATE tenants SET {set_sql} WHERE id = ?", [*t_updates.values(), now, target_id])
            changed_fields.extend(t_updates.keys())

        bp_cols = {r[1] for r in db.execute("PRAGMA table_info(business_profiles)").fetchall()}
        bp_map = {
            "business_name": ("display_name", req.business_name.strip() if req.business_name is not None else None),
            "category": ("category", req.category.strip() if req.category is not None else None),
            "branch": ("branch_name", req.branch.strip() if req.branch is not None else None),
            "description": ("description", req.description.strip() if req.description is not None else None),
            "tagline": ("tagline", req.tagline.strip() if req.tagline is not None else None),
            "contact_phone": ("phone_number", req.contact_phone.strip() if req.contact_phone is not None else None),
            "contact_email": ("email", req.contact_email.strip().lower() if req.contact_email is not None else None),
            "address": ("address", req.address.strip() if req.address is not None else None),
            "website_url": ("website_url", req.website_url.strip() if req.website_url is not None else None),
            "opening_hours": ("opening_hours", req.opening_hours.strip() if req.opening_hours is not None else None),
            "instagram_url": ("instagram_url", req.instagram_url.strip() if req.instagram_url is not None else None),
            "facebook_url": ("facebook_url", req.facebook_url.strip() if req.facebook_url is not None else None),
            "whatsapp_url": ("whatsapp_url", req.whatsapp_url.strip() if req.whatsapp_url is not None else None),
        }
        bp_updates = {col: val for fkey, (col, val) in bp_map.items() if fkey in fields and val is not None and col in bp_cols}
        if bp_updates:
            has_bp = db.execute("SELECT 1 FROM business_profiles WHERE tenant_id = ?", (target_id,)).fetchone()
            if has_bp:
                set_sql = ", ".join(f"{k} = ?" for k in bp_updates) + ", updated_at = ?"
                db.execute(f"UPDATE business_profiles SET {set_sql} WHERE tenant_id = ?", [*bp_updates.values(), now, target_id])
            else:
                cols = ["tenant_id", *bp_updates.keys(), "created_at", "updated_at"]
                vals = [target_id, *bp_updates.values(), now, now]
                db.execute(
                    f"INSERT INTO business_profiles ({', '.join(cols)}) VALUES ({', '.join(['?'] * len(cols))})",
                    vals,
                )
            for fkey in bp_map:
                if fkey in fields and fkey not in changed_fields:
                    changed_fields.append(fkey)

        if "owner_name" in fields and req.owner_name is not None:
            owner_row = db.execute(
                """
                SELECT u.id FROM tenant_memberships m
                JOIN users u ON u.id = m.user_id
                WHERE m.tenant_id = ? AND m.role = 'owner'
                LIMIT 1
                """,
                (target_id,),
            ).fetchone()
            if owner_row:
                db.execute("UPDATE users SET display_name = ?, updated_at = ? WHERE id = ?", (req.owner_name.strip(), now, owner_row[0]))
                changed_fields.append("owner_name")

        audit_tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='client_security_audit'").fetchall()}
        if audit_tables and changed_fields:
            db.execute(
                """
                INSERT INTO client_security_audit (id, tenant_id, user_id, actor_user_id, event_type, reason, created_at)
                VALUES (?, ?, NULL, ?, 'tenant_profile_updated', ?, ?)
                """,
                (f"aud_{_uuid.uuid4().hex[:14]}", target_id, ctx.user_id, f"Updated fields: {', '.join(sorted(set(changed_fields)))}", now),
            )

    # Post-commit sync with google_review_manager (never pollutes config on rollback)
    try:
        fresh = store.get_tenant(target_id) or existing
        google_review_manager.update_business_config(
            business_id=target_id,
            google_review_url=fresh.get("review_url", ""),
            business_name=fresh.get("business_name", target_id),
            branch=fresh.get("branch", ""),
            category=fresh.get("category", "Cafe"),
            description=fresh.get("description", ""),
        )
    except Exception:
        pass

    return {
        "tenant_id": target_id,
        "updated_fields": sorted(set(changed_fields)),
        "tenant": store.get_tenant_admin_details(target_id),
    }


@router.get("/platform/tenants/{business_id}/subscriptions")
async def list_tenant_subscriptions_admin(
    business_id: str,
    _: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    """Return immutable subscription & payment history for a tenant (newest first)."""
    import json as _json
    from backend.app.core.subscriptions import COMMERCIAL_PLANS, format_ist_date

    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)
    if not store.get_tenant(target_id):
        raise HTTPException(status_code=404, detail=f"Tenant '{valid_id}' not found.")

    with store._connect() as db:
        cols = {r[1] for r in db.execute("PRAGMA table_info(subscriptions)").fetchall()}
        has_pricing = {"currency", "base_price", "discount_amount", "final_amount", "payment_reference", "receipt_number", "payment_date"}.issubset(cols)
        if has_pricing:
            sub_cols = {r[1] for r in db.execute("PRAGMA table_info(subscriptions)").fetchall()}
            has_prov = {"payment_provider", "payment_mode", "razorpay_order_id", "razorpay_payment_id"}.issubset(sub_cols)
            if has_prov:
                rows = db.execute(
                    """
                    SELECT id, plan_code, billing_cycle, entitlements_json, status, payment_status,
                           activated_at, expires_at, currency, base_price, discount_amount, final_amount,
                           payment_reference, receipt_number, payment_date, created_at,
                           payment_provider, payment_mode, razorpay_order_id, razorpay_payment_id
                    FROM subscriptions WHERE tenant_id = ? ORDER BY created_at DESC LIMIT 50
                    """,
                    (target_id,),
                ).fetchall()
            else:
                rows = db.execute(
                    """
                    SELECT id, plan_code, billing_cycle, entitlements_json, status, payment_status,
                           activated_at, expires_at, currency, base_price, discount_amount, final_amount,
                           payment_reference, receipt_number, payment_date, created_at
                    FROM subscriptions WHERE tenant_id = ? ORDER BY created_at DESC LIMIT 50
                    """,
                    (target_id,),
                ).fetchall()
        else:
            rows = []
    return [
        {
            "id": r[0],
            "plan_code": r[1],
            "plan_name": COMMERCIAL_PLANS.get(r[1], {"name": r[1]})["name"],
            "billing_cycle": r[2],
            "entitlements": _json.loads(r[3] or "[]"),
            "status": r[4],
            "payment_status": r[5],
            "activation_date_str": format_ist_date(r[6]),
            "expiry_date_str": format_ist_date(r[7]),
            "currency": r[8] or "INR",
            "base_price": r[9],
            "discount_amount": r[10] or 0.0,
            "final_amount": r[11],
            "payment_reference": r[12] or "",
            "receipt_number": r[13] or "",
            "payment_date_str": format_ist_date(r[14]) if r[14] else None,
            "payment_provider": r[16] if len(r) > 16 and r[16] else "manual",
            "payment_mode": r[17] if len(r) > 17 and r[17] else "live",
            "razorpay_order_id": r[18] if len(r) > 18 and r[18] else "",
            "razorpay_payment_id": r[19] if len(r) > 19 and r[19] else "",
        }
        for r in rows
    ]


@router.post("/platform/tenants/{business_id}/revoke-sessions")
async def revoke_tenant_sessions_admin(
    business_id: str,
    ctx: TenantContext = Depends(require_platform_admin),
    store: ReviewStore = Depends(get_store),
):
    """Revoke all active sessions for a tenant and record an audit event."""
    import time as _time
    import uuid as _uuid
    from backend.app.core.database.transaction import transaction as _tx

    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)
    if not store.get_tenant(target_id):
        raise HTTPException(status_code=404, detail=f"Tenant '{valid_id}' not found.")

    now = _time.time()
    with _tx(store._connect, immediate=True) as db:
        cur = db.execute(
            "UPDATE sessions SET revoked_at = ? WHERE active_tenant_id = ? AND revoked_at IS NULL",
            (now, target_id),
        )
        revoked = cur.rowcount
        audit_tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='client_security_audit'").fetchall()}
        if audit_tables:
            db.execute(
                """
                INSERT INTO client_security_audit (id, tenant_id, user_id, actor_user_id, event_type, reason, created_at)
                VALUES (?, ?, NULL, ?, 'admin_sessions_revoked', ?, ?)
                """,
                (f"aud_{_uuid.uuid4().hex[:14]}", target_id, ctx.user_id, f"Revoked {revoked} active session(s)", now),
            )
    return {"tenant_id": target_id, "revoked_sessions": revoked}
