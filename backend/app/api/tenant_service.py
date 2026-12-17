"""Platform Admin tenant lifecycle, onboarding, entitlements, and appearance service."""

from __future__ import annotations

import logging
import os
import re
import secrets
import time
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from backend.app.api.dependencies import canonical_tenant_id, routes_override, validate_business_id
from backend.app.core.auth.auth import TenantContext, get_store, hash_password
from backend.app.core.database.storage import ReviewStore
from backend.app.core.security.security_shield import SecuritySeverity, emit_security_event
from backend.app.core.tenants.google_reviews import google_review_manager
from backend.app.core.tenants.subdomain import (
    RESERVED_SUBDOMAINS,
    validate_product_readiness,
    validate_tenant_slug,
)
from backend.app.schemas import (
    TenantAppearanceResponse,
    TenantAppearanceUpdateRequest,
    TenantEntitlementsUpdateRequest,
    TenantOnboardingRequest,
    TenantOnboardingResponse,
    TenantRemoveRequest,
    TenantStatusUpdateRequest,
)

logger = logging.getLogger(__name__)


def _deactivate_tenant_qrs(slug: Optional[str], reason: str, product_type: Optional[str] = None) -> None:
    if not slug:
        return
    try:
        from backend.app.core.qr.qr_client import get_qr_client

        kwargs: Dict[str, Any] = {"tenant_slug": slug, "reason": reason}
        if product_type is not None:
            kwargs["product_type"] = product_type
        get_qr_client().deactivate_qrs(**kwargs)
    except Exception as e:
        logger.warning(f"Failed deactivating QRs for slug '{slug}': {e}")


def onboard_new_tenant(req: TenantOnboardingRequest) -> TenantOnboardingResponse:
    valid_id = validate_business_id(req.tenant_id)
    store = routes_override("get_store", get_store)()

    if store.tenant_exists(valid_id):
        raise HTTPException(
            status_code=409,
            detail=f"Tenant '{valid_id}' already exists. Platform onboarding cannot overwrite existing tenants.",
        )

    clean_slug = req.slug.strip().lower() if req.slug else None
    if not clean_slug:
        base = re.sub(r"[^a-z0-9]+", "-", (req.business_name or valid_id).strip().lower()).strip("-")[:50] or "business"
        candidate = base
        suffix = 1
        while candidate in RESERVED_SUBDOMAINS or not validate_tenant_slug(candidate) or store.slug_exists(candidate):
            suffix += 1
            candidate = f"{base[:45]}-{suffix}"
        clean_slug = candidate
    else:
        if clean_slug in RESERVED_SUBDOMAINS:
            raise HTTPException(
                status_code=400,
                detail=f"Subdomain '{clean_slug}' is reserved for platform infrastructure.",
            )
        if not validate_tenant_slug(clean_slug):
            raise HTTPException(
                status_code=400,
                detail=f"Subdomain '{clean_slug}' does not conform to RFC 1123 standards.",
            )
        if store.slug_exists(clean_slug):
            raise HTTPException(
                status_code=409,
                detail=f"Tenant slug '{clean_slug}' is already registered.",
            )

    norm_email = req.owner_email.strip().lower()
    existing_user = store.get_user_by_email(norm_email)
    has_explicit_password = bool(req.owner_password and req.owner_password.strip())
    if existing_user:
        owner_id = existing_user["id"]
        activation_status = "activated" if existing_user.get("account_activated_at") or has_explicit_password else "pending_activation"
    else:
        raw_pw = req.owner_password if has_explicit_password else secrets.token_urlsafe(32)
        new_user = store.create_user(
            email=norm_email,
            password_hash=hash_password(raw_pw),
            display_name=req.owner_name or norm_email.split("@")[0].title(),
            is_active=1,
            is_platform_admin=0,
        )
        owner_id = new_user["id"]
        activation_status = "activated" if has_explicit_password else "pending_activation"
        if has_explicit_password:
            with store._connect() as db:
                db.execute("UPDATE users SET account_activated_at = ? WHERE id = ?", (time.time(), owner_id))
                db.commit()

    tenant_payload = {
        "id": valid_id,
        "business_name": req.business_name,
        "status": req.status or "active",
        "platform": "google",
        "review_url": req.review_url or "",
        "branch": req.branch or "",
        "category": req.category or "Cafe",
        "description": req.description or "",
        "topics": req.topics or [],
        "primary_accent": req.primary_accent or "#0ea5e9",
        "domain": req.domain or "",
        "entitlements": req.entitlements or ["review_manager", "digital_card"],
    }
    if clean_slug:
        tenant_payload["slug"] = clean_slug

    tenant_record = store.upsert_tenant(tenant_payload)
    store.upsert_business_profile(
        valid_id,
        {
            "display_name": req.business_name,
            "category": req.category or "Cafe",
            "branch_name": req.branch or "",
            "description": req.description or "",
        },
    )
    store.add_membership(owner_id, valid_id, role="owner")

    google_review_manager.update_business_config(
        business_id=valid_id,
        google_review_url=req.review_url or "",
        business_name=req.business_name,
        branch=req.branch or "",
        category=req.category or "Cafe",
        description=req.description or "",
        topics=req.topics or [],
        primary_accent=req.primary_accent or "#0ea5e9",
        domain=req.domain or "",
        entitlements=req.entitlements or ["review_manager", "digital_card"],
    )

    from backend.app.core.subscriptions import COMMERCIAL_PLANS, create_subscription_in_tx
    from backend.app.core.auth.activation import create_invitation_in_tx
    from backend.app.core.email_outbox import dispatch_outbox_item, enqueue_email
    from backend.app.core.email_templates import render_welcome_email

    chosen_entitlements = req.entitlements or ["review_manager", "digital_card"]
    domain = (os.getenv("PRIMARY_PLATFORM_DOMAIN") or "vajra-tech.in").strip().lower()
    login_url = f"https://{domain}/b/{clean_slug}/login"
    review_url = f"https://{domain}/b/{clean_slug}/review"
    card_url = f"https://{domain}/b/{clean_slug}/card"

    outbox_id: Optional[str] = None
    welcome_status = "not_sent"
    with store._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if req.contact_phone or req.contact_email:
            db.execute(
                "UPDATE tenants SET contact_phone = ?, contact_email = ? WHERE id = ?",
                ((req.contact_phone or "").strip(), (req.contact_email or "").strip(), valid_id),
            )
        sub = create_subscription_in_tx(
            db,
            tenant_id=valid_id,
            plan_code=req.plan_code or "starter",
            billing_cycle=req.billing_cycle or "12_months",
            entitlements=chosen_entitlements,
            payment_status=req.payment_status or "paid",
            activated_at=req.activated_at,
            duration_days=req.duration_days,
        )
        if req.send_welcome_email:
            raw_token = create_invitation_in_tx(db, user_id=owner_id, tenant_id=valid_id, purpose="activation")
            act_url = f"https://{domain.replace('https://', '').replace('http://', '').rstrip('/')}/b/{clean_slug}/activate#token={raw_token}"
            prod_labels = [
                "Review Management System" if e == "review_manager" else "Digital Business Card"
                for e in chosen_entitlements
            ]
            subj, txt, htm = render_welcome_email(
                owner_name=req.owner_name or norm_email.split("@")[0].title(),
                business_name=req.business_name,
                purchased_products=prod_labels,
                plan_name=COMMERCIAL_PLANS.get(sub["plan_code"], {"name": sub["plan_code"]})["name"],
                duration_label=sub["duration_label"],
                activation_date=sub["activation_date_str"],
                expiry_date=sub["expiry_date_str"],
                renewal_due_date=sub["expiry_date_str"],
                activation_status="Pending Activation" if activation_status == "pending_activation" else "Active",
                activation_url=act_url,
                login_url=login_url,
            )
            out = enqueue_email(
                db,
                idempotency_key=f"welcome:{valid_id}:{owner_id}",
                recipient_email=norm_email,
                template_type="welcome_onboarding",
                subject=subj,
                body_text=txt,
                body_html=htm,
                tenant_id=valid_id,
                user_id=owner_id,
                sensitive_redacted=True,
            )
            outbox_id = out["id"]
            welcome_status = out["status"]
        db.commit()

    if outbox_id:
        res = dispatch_outbox_item(store, outbox_id)
        welcome_status = res.get("status", welcome_status)

    return TenantOnboardingResponse(
        tenant_id=valid_id,
        business_name=tenant_record.get("business_name", req.business_name),
        owner_email=norm_email,
        owner_user_id=owner_id,
        status=tenant_record.get("status", "active"),
        entitlements=tenant_record.get("entitlements", []),
        created=True,
        slug=tenant_record.get("slug"),
        login_url=login_url,
        review_url=review_url,
        card_url=card_url,
        activation_status=activation_status,
        welcome_email_status=welcome_status,
        subscription=sub,
    )


def resolve_tenant_by_slug(slug: str, product: Optional[str], store: ReviewStore) -> Dict[str, Any]:
    clean_slug = slug.strip().lower()
    if clean_slug in RESERVED_SUBDOMAINS:
        raise HTTPException(
            status_code=400,
            detail=f"Reserved subdomain '{clean_slug}' cannot be used as a tenant slug.",
        )
    if not validate_tenant_slug(clean_slug):
        raise HTTPException(
            status_code=400,
            detail=f"Subdomain '{clean_slug}' does not conform to RFC 1123 hostname standards.",
        )

    tenant = store.get_tenant_by_slug(clean_slug, active_only=False)
    if not tenant:
        raise HTTPException(status_code=404, detail=f"Business with subdomain '{clean_slug}' not found.")

    if tenant.get("status") != "active":
        raise HTTPException(
            status_code=403,
            detail=f"Business account '{tenant.get('business_name', clean_slug)}' is currently inactive or suspended.",
        )

    response_data: Dict[str, Any] = {
        "tenant_id": tenant["id"],
        "slug": tenant.get("slug"),
        "business_name": tenant.get("business_name", ""),
        "category": tenant.get("category", ""),
        "branch": tenant.get("branch", ""),
        "description": tenant.get("description", ""),
        "logo_path": tenant.get("logo_path", ""),
        "brand_accent": tenant.get("brand_accent") or tenant.get("primary_accent", "#078BFF"),
        "status": tenant.get("status", "active"),
        "entitlements": tenant.get("entitlements", ["review_manager"]),
    }
    if product:
        response_data["product_readiness"] = validate_product_readiness(tenant, product, store)
    return response_data


def remove_tenant_account(business_id: str, req: TenantRemoveRequest, ctx: TenantContext) -> Dict[str, Any]:
    valid_id = validate_business_id(business_id)
    if req.confirm_tenant_id.strip().lower() != valid_id.lower():
        raise HTTPException(
            status_code=400,
            detail="Confirmation tenant ID does not match the target tenant ID.",
        )

    store = routes_override("get_store", get_store)()
    emit_fn = routes_override("emit_security_event", emit_security_event)
    existing_tenant = store.get_tenant(valid_id)

    def _emit_removal_audit(res: Dict[str, Any]) -> None:
        emit_fn(
            event_type="TENANT_ACCOUNT_REMOVED",
            severity=SecuritySeverity.HIGH,
            actor_id=ctx.user_id,
            tenant_id=valid_id,
            action_taken="SOFT_DELETED",
            outcome="ACCOUNT_REMOVED",
            details={
                "tenant_id": valid_id,
                "business_name": res.get("business_name"),
                "previous_status": res.get("previous_status"),
                "new_status": "removed",
                "removed_by": ctx.email,
                "removed_at": res.get("deleted_at"),
            },
        )

    try:
        result = store.remove_tenant(
            tenant_id=valid_id,
            admin_email=ctx.email,
            admin_user_id=ctx.user_id,
            on_before_commit=_emit_removal_audit,
        )
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except Exception:
        logger.exception(f"Unexpected error removing tenant '{valid_id}'")
        raise HTTPException(
            status_code=500,
            detail="Tenant removal failed due to an internal error. No changes were applied.",
        )

    google_review_manager.update_business_config(
        business_id=valid_id,
        google_review_url=(existing_tenant or {}).get("review_url", ""),
        status="removed",
    )
    _deactivate_tenant_qrs(result.get("slug"), f"Platform admin '{ctx.email}' removed tenant account")
    return result


def restore_tenant_account(business_id: str, ctx: TenantContext) -> Dict[str, Any]:
    valid_id = validate_business_id(business_id)
    store = routes_override("get_store", get_store)()
    emit_fn = routes_override("emit_security_event", emit_security_event)

    def _emit_restore_audit(res: Dict[str, Any]) -> None:
        emit_fn(
            event_type="TENANT_ACCOUNT_RESTORED",
            severity=SecuritySeverity.MEDIUM,
            actor_id=ctx.user_id,
            tenant_id=valid_id,
            action_taken="RESTORED_SUSPENDED",
            outcome="ACCOUNT_RESTORED",
            details={
                "tenant_id": valid_id,
                "business_name": res.get("business_name"),
                "new_status": "suspended",
                "restored_by": ctx.email,
                "restored_at": res.get("restored_at"),
            },
        )

    try:
        result = store.restore_tenant(
            tenant_id=valid_id,
            admin_email=ctx.email,
            admin_user_id=ctx.user_id,
            on_before_commit=_emit_restore_audit,
        )
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except Exception:
        logger.exception(f"Unexpected error restoring tenant '{valid_id}'")
        raise HTTPException(
            status_code=500,
            detail="Tenant restoration failed due to an internal error. No changes were applied.",
        )

    tenant_after = store.get_tenant(valid_id)
    google_review_manager.update_business_config(
        business_id=valid_id,
        google_review_url=(tenant_after or {}).get("review_url", ""),
        status="suspended",
    )
    return result


def change_tenant_status(business_id: str, req: TenantStatusUpdateRequest) -> Dict[str, Any]:
    valid_id = validate_business_id(business_id)
    store = routes_override("get_store", get_store)()
    tenant = store.get_tenant(valid_id)
    if not tenant:
        raise HTTPException(status_code=404, detail=f"Tenant '{valid_id}' not found.")
    if tenant.get("status") == "removed" or tenant.get("deleted_at") is not None:
        raise HTTPException(
            status_code=409,
            detail="Removed tenants must be restored via the Removed Accounts workflow before changing status.",
        )

    tenant["status"] = req.status
    store.upsert_tenant(tenant)
    google_review_manager.update_business_config(
        business_id=valid_id,
        google_review_url=tenant.get("review_url", ""),
        status=req.status,
    )
    if req.status in ("inactive", "suspended"):
        _deactivate_tenant_qrs(tenant.get("slug"), f"Platform admin updated tenant status to '{req.status}'")
    return {"tenant_id": valid_id, "status": req.status}


def change_tenant_entitlements(business_id: str, req: TenantEntitlementsUpdateRequest) -> Dict[str, Any]:
    valid_id = validate_business_id(business_id)
    store = routes_override("get_store", get_store)()
    tenant = store.get_tenant(valid_id)
    if not tenant:
        raise HTTPException(status_code=404, detail=f"Tenant '{valid_id}' not found.")

    old_entitlements = set(tenant.get("entitlements") or [])
    new_entitlements = set(req.entitlements)
    removed_products = old_entitlements - new_entitlements

    tenant["entitlements"] = req.entitlements
    store.upsert_tenant(tenant)
    google_review_manager.update_business_config(
        business_id=valid_id,
        google_review_url=tenant.get("review_url", ""),
        entitlements=req.entitlements,
    )

    for prod in removed_products:
        if prod in ("review_manager", "digital_card"):
            _deactivate_tenant_qrs(
                tenant.get("slug"),
                f"Tenant entitlement '{prod}' was revoked",
                product_type=prod,
            )

    return {
        "tenant_id": valid_id,
        "entitlements": req.entitlements,
        "status": tenant.get("status", "active"),
    }


def build_tenant_appearance_response(
    valid_id: str,
    tenant: Dict[str, Any],
    profile: Optional[Dict[str, Any]],
) -> TenantAppearanceResponse:
    prof = profile or {}
    return TenantAppearanceResponse(
        tenant_id=valid_id,
        business_name=tenant.get("business_name", valid_id),
        entitlements=list(tenant.get("entitlements") or []),
        review_primary_accent=tenant.get("primary_accent") or "#f97316",
        card_primary_accent=prof.get("primary_accent") or tenant.get("primary_accent") or "#078BFF",
        brand_accent=prof.get("brand_accent"),
        background_preset=prof.get("background_preset") or "default_navy",
        overlay_opacity=float(prof.get("overlay_opacity") if prof.get("overlay_opacity") is not None else 0.75),
        cover_image_path=prof.get("cover_image_path") or "",
        logo_path=prof.get("logo_path") or "",
        is_published=bool(prof.get("is_published", False)),
        updated_at=float(prof.get("updated_at") or tenant.get("updated_at") or 0.0),
    )


def update_tenant_appearance(
    business_id: str,
    req: TenantAppearanceUpdateRequest,
    store: ReviewStore,
) -> TenantAppearanceResponse:
    valid_id = validate_business_id(business_id)
    target_id = canonical_tenant_id(valid_id)
    tenant = store.get_tenant(target_id)
    if not tenant:
        raise HTTPException(status_code=404, detail=f"Tenant '{valid_id}' not found.")

    fields_set = req.model_fields_set
    if "review_primary_accent" in fields_set and req.review_primary_accent is not None:
        accent_val = req.review_primary_accent or "#f97316"
        google_review_manager.update_business_config(
            business_id=target_id,
            google_review_url=tenant.get("review_url", ""),
            primary_accent=accent_val,
        )
        store.template_repo.update_business_config(business_id=target_id, primary_accent=accent_val)
        store.template_repo.sync_review_studio_accent(target_id, accent_val)

    profile_updates: Dict[str, Any] = {}
    if "card_primary_accent" in fields_set and req.card_primary_accent is not None:
        profile_updates["primary_accent"] = req.card_primary_accent or "#078BFF"
    if "background_preset" in fields_set and req.background_preset is not None:
        profile_updates["background_preset"] = req.background_preset
    if "overlay_opacity" in fields_set and req.overlay_opacity is not None:
        profile_updates["overlay_opacity"] = float(req.overlay_opacity)
    if "cover_image_path" in fields_set and req.cover_image_path is not None:
        profile_updates["cover_image_path"] = req.cover_image_path

    if profile_updates or not store.get_business_profile(target_id):
        store.upsert_business_profile(target_id, profile_updates)

    # Keep Card Studio JSON accent/preset aligned with Business Appearance updates
    if ("card_primary_accent" in fields_set or "background_preset" in fields_set) and hasattr(store, "_connect"):
        import json as _json
        import time as _time
        with store._connect() as db:
            row = db.execute(
                "SELECT card_studio_draft_json, card_studio_published_json FROM business_profiles WHERE tenant_id = ?",
                (target_id,),
            ).fetchone()
            if row:
                new_vals = {}
                for col_idx, col_name in enumerate(("card_studio_draft_json", "card_studio_published_json")):
                    raw_col = row[col_idx]
                    if raw_col:
                        try:
                            cfg = _json.loads(raw_col)
                            t_cfg = cfg.setdefault("theme", {})
                            if "card_primary_accent" in fields_set and req.card_primary_accent:
                                t_cfg["button_color"] = req.card_primary_accent
                            if "background_preset" in fields_set and req.background_preset:
                                t_cfg["primary_color"] = "#0B1F43"
                                t_cfg["secondary_color"] = "#153359"
                            new_vals[col_name] = _json.dumps(cfg)
                        except Exception:
                            pass
                if new_vals:
                    set_clauses = [f"{k} = ?" for k in new_vals.keys()]
                    db.execute(
                        f"UPDATE business_profiles SET {', '.join(set_clauses)}, updated_at = ? WHERE tenant_id = ?",
                        list(new_vals.values()) + [_time.time(), target_id],
                    )

    if "brand_accent" in fields_set:
        store.update_shared_business_profile(target_id, {"brand_accent": req.brand_accent})

    fresh_tenant = store.get_tenant(target_id) or tenant
    fresh_profile = store.get_business_profile(target_id)
    return build_tenant_appearance_response(target_id, fresh_tenant, fresh_profile)
