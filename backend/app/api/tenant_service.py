"""Platform Admin tenant lifecycle, onboarding, entitlements, and appearance service."""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import sqlite3
import time
import uuid
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from backend.app.api.dependencies import canonical_tenant_id, routes_override, validate_business_id
from backend.app.core.auth.auth import TenantContext, get_store, hash_password
from backend.app.core.database.storage import ReviewStore
from backend.app.core.database.transaction import transaction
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

_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class TenantProvisioningError(HTTPException):
    """Structured HTTP error for tenant provisioning conflicts and validation failures."""

    def __init__(
        self,
        status_code: int,
        detail: str,
        *,
        error_code: str,
        field: Optional[str] = None,
        existing_status: Optional[str] = None,
        existing_tenant_id: Optional[str] = None,
        restorable: bool = False,
        suggested_action: Optional[str] = None,
    ) -> None:
        super().__init__(status_code=status_code, detail=detail)
        self.error_code = error_code
        self.field = field
        self.existing_status = existing_status
        self.existing_tenant_id = existing_tenant_id
        self.restorable = restorable
        self.suggested_action = suggested_action

    def to_dict(self) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "detail": str(self.detail),
            "error_code": self.error_code,
        }
        if self.field:
            payload["field"] = self.field
        if self.existing_status:
            payload["existing_status"] = self.existing_status
        if self.existing_tenant_id:
            payload["existing_tenant_id"] = self.existing_tenant_id
        if self.restorable:
            payload["restorable"] = True
        if self.suggested_action:
            payload["suggested_action"] = self.suggested_action
        return payload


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


def onboard_new_tenant(req: TenantOnboardingRequest, dispatch_emails: bool = True) -> TenantOnboardingResponse:
    from backend.app.core.auth.activation import create_invitation_in_tx
    from backend.app.core.email_outbox import dispatch_outbox_item, enqueue_email
    from backend.app.core.email_templates import render_welcome_email
    from backend.app.core.subscriptions import COMMERCIAL_PLANS, create_subscription_in_tx

    valid_id = validate_business_id(req.tenant_id)
    target_id = canonical_tenant_id(valid_id)
    store = routes_override("get_store", get_store)()

    norm_email = (req.owner_email or "").strip().lower()
    if not norm_email or not _EMAIL_RE.match(norm_email):
        raise TenantProvisioningError(
            status_code=400,
            detail="Please provide a valid owner email address.",
            error_code="INVALID_OWNER_EMAIL",
            field="owner_email",
            suggested_action="Enter a valid email address such as owner@business.com.",
        )

    explicit_slug = req.slug.strip().lower() if req.slug else None
    if explicit_slug:
        if explicit_slug in RESERVED_SUBDOMAINS:
            raise TenantProvisioningError(
                status_code=400,
                detail=f"Subdomain '{explicit_slug}' is reserved for platform infrastructure.",
                error_code="RESERVED_TENANT_SLUG",
                field="slug",
                suggested_action="Choose a different public URL slug.",
            )
        if not validate_tenant_slug(explicit_slug):
            raise TenantProvisioningError(
                status_code=400,
                detail=f"Subdomain '{explicit_slug}' does not conform to RFC 1123 standards.",
                error_code="INVALID_TENANT_SLUG",
                field="slug",
                suggested_action="Use lowercase letters, numbers, and hyphens only (no leading/trailing hyphen).",
            )

    chosen_entitlements = list(dict.fromkeys(req.entitlements or ["review_manager", "digital_card"]))
    if not chosen_entitlements:
        raise TenantProvisioningError(
            status_code=400,
            detail="At least one product entitlement must be selected.",
            error_code="INVALID_ENTITLEMENTS",
            field="entitlements",
            suggested_action="Select Full Suite, Review System Only, or Digital Business Card Only.",
        )

    plan_code = (req.plan_code or "starter").strip().lower()
    if plan_code not in COMMERCIAL_PLANS:
        raise TenantProvisioningError(
            status_code=400,
            detail=f"Unsupported subscription plan '{plan_code}'.",
            error_code="INVALID_SUBSCRIPTION_CONFIG",
            field="plan_code",
        )
    billing_cycle = (req.billing_cycle or "12_months").strip().lower()
    if billing_cycle == "custom":
        days = int(req.duration_days or 0)
        if days < 1 or days > 3650:
            raise TenantProvisioningError(
                status_code=400,
                detail="Custom subscription duration must be between 1 and 3650 days.",
                error_code="INVALID_SUBSCRIPTION_CONFIG",
                field="duration_days",
            )

    business_name = (req.business_name or "").strip()
    if not business_name:
        raise TenantProvisioningError(
            status_code=400,
            detail="Business name is required.",
            error_code="INVALID_BUSINESS_NAME",
            field="business_name",
        )

    has_explicit_password = bool(req.owner_password and req.owner_password.strip())
    raw_pw = req.owner_password if has_explicit_password else secrets.token_urlsafe(32)
    pw_hash = hash_password(raw_pw)
    display_name = (req.owner_name or "").strip() or norm_email.split("@")[0].title()
    now = time.time()
    owner_id = str(uuid.uuid4())
    status_val = req.status or "active"
    domain_env = (os.getenv("PRIMARY_PLATFORM_DOMAIN") or "vajra-tech.in").strip().lower()
    clean_domain = domain_env.replace("https://", "").replace("http://", "").rstrip("/")

    outbox_id: Optional[str] = None
    receipt_outbox_id: Optional[str] = None
    welcome_status = "not_sent"
    activation_status = "activated" if has_explicit_password else "pending_activation"
    clean_slug = explicit_slug or ""
    sub: Dict[str, Any] = {}

    try:
        with transaction(store._connect, immediate=True) as db:
            tenant_cols = {r["name"] for r in db.execute("PRAGMA table_info(tenants)").fetchall()}
            user_cols = {r["name"] for r in db.execute("PRAGMA table_info(users)").fetchall()}
            has_deleted_col = "deleted_at" in tenant_cols
            has_slug_col = "slug" in tenant_cols
            has_contact_cols = "contact_phone" in tenant_cols and "contact_email" in tenant_cols
            has_activated_col = "account_activated_at" in user_cols

            # 1. Check existing tenant by ID (and canonical alias)
            select_existing_cols = "id, status, business_name, deleted_at" if has_deleted_col else "id, status, business_name, NULL AS deleted_at"
            existing_tenant = db.execute(
                f"SELECT {select_existing_cols} FROM tenants WHERE id = ?",
                (target_id,),
            ).fetchone()
            if existing_tenant:
                ex_id = existing_tenant["id"]
                ex_status = existing_tenant["status"]
                is_removed = ex_status == "removed" or existing_tenant["deleted_at"] is not None
                if is_removed:
                    raise TenantProvisioningError(
                        status_code=409,
                        detail=f"Tenant '{valid_id}' already exists in removed state. Restore it from Removed Accounts before reactivating.",
                        error_code="TENANT_REMOVED",
                        field="tenant_id",
                        existing_status="removed",
                        existing_tenant_id=ex_id,
                        restorable=True,
                        suggested_action="Open Removed Accounts to review and restore this tenant.",
                    )
                raise TenantProvisioningError(
                    status_code=409,
                    detail=f"Tenant '{valid_id}' already exists. Platform onboarding cannot overwrite existing tenants.",
                    error_code="TENANT_ALREADY_EXISTS",
                    field="tenant_id",
                    existing_status=ex_status,
                    existing_tenant_id=ex_id,
                    restorable=False,
                    suggested_action=f"Choose a different tenant identifier or manage '{ex_id}' in the Tenant Directory.",
                )

            # 2. Check/generate tenant slug inside transaction to prevent concurrent collisions
            if explicit_slug:
                if has_slug_col:
                    slug_row = db.execute(
                        f"SELECT {select_existing_cols} FROM tenants WHERE slug = ?",
                        (explicit_slug,),
                    ).fetchone()
                    if slug_row:
                        sr_id = slug_row["id"]
                        sr_status = slug_row["status"]
                        is_removed = sr_status == "removed" or slug_row["deleted_at"] is not None
                        if is_removed:
                            raise TenantProvisioningError(
                                status_code=409,
                                detail=f"Tenant slug '{explicit_slug}' belongs to a previously removed tenant ('{sr_id}').",
                                error_code="TENANT_REMOVED",
                                field="slug",
                                existing_status="removed",
                                existing_tenant_id=sr_id,
                                restorable=True,
                                suggested_action="Restore the removed tenant from Removed Accounts or choose a different slug.",
                            )
                        raise TenantProvisioningError(
                            status_code=409,
                            detail=f"Tenant slug '{explicit_slug}' is already registered.",
                            error_code="TENANT_SLUG_EXISTS",
                            field="slug",
                            existing_status=sr_status,
                            existing_tenant_id=sr_id,
                            restorable=False,
                            suggested_action="Choose a different public URL slug.",
                        )
                clean_slug = explicit_slug
            else:
                base = re.sub(r"[^a-z0-9]+", "-", (business_name or valid_id).lower()).strip("-")[:50] or "business"
                candidate = base
                suffix = 1
                while True:
                    slug_taken = False
                    if has_slug_col:
                        slug_taken = db.execute(
                            "SELECT 1 FROM tenants WHERE slug = ?", (candidate,)
                        ).fetchone() is not None
                    if candidate not in RESERVED_SUBDOMAINS and validate_tenant_slug(candidate) and not slug_taken:
                        break
                    suffix += 1
                    candidate = f"{base[:45]}-{suffix}"
                clean_slug = candidate

            # 3. Check existing owner email — never silently reuse/transfer an existing account
            existing_user = db.execute(
                "SELECT id, is_active, is_platform_admin FROM users WHERE lower(email) = ?",
                (norm_email,),
            ).fetchone()
            if existing_user:
                ex_uid = existing_user["id"]
                memberships = db.execute(
                    """
                    SELECT t.id, t.status
                    FROM tenant_memberships m
                    JOIN tenants t ON t.id = m.tenant_id
                    WHERE m.user_id = ?
                    """,
                    (ex_uid,),
                ).fetchall()
                if not memberships:
                    raise TenantProvisioningError(
                        status_code=409,
                        detail="This email address is already associated with an unassigned account. Resolve the existing account conflict before onboarding.",
                        error_code="OWNER_ACCOUNT_ORPHANED",
                        field="owner_email",
                        suggested_action="Use a different owner email address or review the orphaned user account.",
                    )
                if all(m["status"] == "removed" for m in memberships):
                    removed_tid = memberships[0]["id"]
                    raise TenantProvisioningError(
                        status_code=409,
                        detail=f"This email address is associated with previously removed tenant '{removed_tid}'. Review restoration options instead of creating a duplicate account.",
                        error_code="OWNER_ACCOUNT_REMOVED_TENANT",
                        field="owner_email",
                        existing_status="removed",
                        existing_tenant_id=removed_tid,
                        restorable=True,
                        suggested_action="Open Removed Accounts to restore the tenant or use a different owner email.",
                    )
                raise TenantProvisioningError(
                    status_code=409,
                    detail="This email address is already associated with an existing account.",
                    error_code="OWNER_EMAIL_EXISTS",
                    field="owner_email",
                    existing_tenant_id=memberships[0]["id"],
                    existing_status=memberships[0]["status"],
                    suggested_action="Use a unique owner email address for the new tenant.",
                )

            # 4. Insert owner user
            if has_activated_col and has_explicit_password:
                db.execute(
                    """
                    INSERT INTO users (id, email, password_hash, display_name, is_active, is_platform_admin, account_activated_at, created_at, updated_at)
                    VALUES (?, ?, ?, ?, 1, 0, ?, ?, ?)
                    """,
                    (owner_id, norm_email, pw_hash, display_name, now, now, now),
                )
            else:
                db.execute(
                    """
                    INSERT INTO users (id, email, password_hash, display_name, is_active, is_platform_admin, created_at, updated_at)
                    VALUES (?, ?, ?, ?, 1, 0, ?, ?)
                    """,
                    (owner_id, norm_email, pw_hash, display_name, now, now),
                )

            # 5. Insert tenant record
            t_cols = [
                "id", "business_name", "status", "platform", "review_url", "branch",
                "category", "description", "topics_json", "primary_accent", "domain",
                "entitlements_json", "created_at", "updated_at",
            ]
            t_vals: List[Any] = [
                target_id,
                business_name,
                status_val,
                "google",
                req.review_url or "",
                req.branch or "",
                req.category or "Cafe",
                req.description or "",
                json.dumps(req.topics or []),
                req.primary_accent or "#0ea5e9",
                (req.domain or "").strip().lower(),
                json.dumps(chosen_entitlements),
                now,
                now,
            ]
            if has_slug_col:
                t_cols.append("slug")
                t_vals.append(clean_slug)
            if has_contact_cols:
                t_cols.extend(["contact_phone", "contact_email"])
                t_vals.extend([(req.contact_phone or "").strip(), (req.contact_email or "").strip()])
            placeholders = ", ".join(["?"] * len(t_cols))
            db.execute(f"INSERT INTO tenants ({', '.join(t_cols)}) VALUES ({placeholders})", t_vals)

            # 6. Insert initial business profile
            bp_cols = {r["name"] for r in db.execute("PRAGMA table_info(business_profiles)").fetchall()}
            p_cols = ["tenant_id", "display_name", "category", "branch_name", "description", "created_at", "updated_at"]
            p_vals: List[Any] = [
                target_id,
                business_name,
                req.category or "Cafe",
                req.branch or "",
                req.description or "",
                now,
                now,
            ]
            p_cols = [c for c in p_cols if c in bp_cols]
            p_vals = [
                val for col_name, val in zip(
                    ["tenant_id", "display_name", "category", "branch_name", "description", "created_at", "updated_at"],
                    p_vals,
                )
                if col_name in bp_cols
            ]
            db.execute(
                f"INSERT INTO business_profiles ({', '.join(p_cols)}) VALUES ({', '.join(['?'] * len(p_cols))})",
                p_vals,
            )

            # 7. Link owner membership
            db.execute(
                """
                INSERT INTO tenant_memberships (id, user_id, tenant_id, role, created_at)
                VALUES (?, ?, ?, 'owner', ?)
                """,
                (str(uuid.uuid4()), owner_id, target_id, now),
            )

            # 8. Create subscription record
            sub = create_subscription_in_tx(
                db,
                tenant_id=target_id,
                plan_code=plan_code,
                billing_cycle=billing_cycle,
                entitlements=chosen_entitlements,
                payment_status=req.payment_status or "paid",
                activated_at=req.activated_at,
                duration_days=req.duration_days,
                currency=req.currency or "INR",
                discount_amount=float(req.discount_amount or 0.0),
                payment_reference=req.payment_reference or "",
            )

            # 9. Enqueue welcome & activation invitation email (+ payment receipt ONLY if confirmed)
            from backend.app.core.email_urls import build_activation_url, build_card_url, build_login_url, build_review_url

            login_url = build_login_url(clean_slug)
            review_url = build_review_url(clean_slug) if "review_manager" in chosen_entitlements else None
            card_url = build_card_url(clean_slug) if "digital_card" in chosen_entitlements else None

            if req.send_welcome_email:
                from backend.app.core.email_templates import render_payment_receipt_email

                raw_token = create_invitation_in_tx(db, user_id=owner_id, tenant_id=target_id, purpose="activation")
                act_url = build_activation_url(clean_slug, raw_token)
                prod_labels = [
                    "Review Management System" if e == "review_manager" else "Digital Business Card"
                    for e in chosen_entitlements
                ]
                plan_name = COMMERCIAL_PLANS.get(sub["plan_code"], {"name": sub["plan_code"]})["name"]
                subj, txt, htm = render_welcome_email(
                    owner_name=display_name,
                    business_name=business_name,
                    purchased_products=prod_labels,
                    plan_name=plan_name,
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
                    idempotency_key=f"welcome:{target_id}:{owner_id}",
                    recipient_email=norm_email,
                    template_type="welcome_onboarding",
                    subject=subj,
                    body_text=txt,
                    body_html=htm,
                    tenant_id=target_id,
                    user_id=owner_id,
                    sensitive_redacted=True,
                )
                outbox_id = out["id"]
                welcome_status = out["status"]

                if sub.get("status") == "active" and sub.get("receipt_number"):
                    r_subj, r_txt, r_htm = render_payment_receipt_email(
                        owner_name=display_name,
                        business_name=business_name,
                        receipt_number=sub["receipt_number"],
                        payment_reference=sub.get("payment_reference", ""),
                        payment_status=sub["payment_status"],
                        payment_date=sub.get("payment_date_str") or sub["activation_date_str"],
                        purchased_products=prod_labels,
                        plan_name=plan_name,
                        duration_label=sub["duration_label"],
                        activation_date=sub["activation_date_str"],
                        expiry_date=sub["expiry_date_str"],
                        currency=sub.get("currency", "INR"),
                        base_price=float(sub.get("base_price", 0.0)),
                        discount_amount=float(sub.get("discount_amount", 0.0)),
                        final_amount=float(sub.get("final_amount", 0.0)),
                        login_url=login_url,
                    )
                    r_out = enqueue_email(
                        db,
                        idempotency_key=f"receipt:{target_id}:{sub['id']}",
                        recipient_email=norm_email,
                        template_type="payment_receipt",
                        subject=r_subj,
                        body_text=r_txt,
                        body_html=r_htm,
                        tenant_id=target_id,
                        user_id=owner_id,
                        sensitive_redacted=False,
                    )
                    receipt_outbox_id = r_out["id"]
    except TenantProvisioningError:
        raise
    except sqlite3.IntegrityError:
        raise TenantProvisioningError(
            status_code=409,
            detail=f"A conflict prevented provisioning tenant '{valid_id}'. Please verify the tenant identifier, slug, and owner email are unique.",
            error_code="PROVISIONING_CONFLICT",
            suggested_action="Check that the tenant identifier, slug, and owner email are not already in use.",
        )
    except ValueError as exc:
        raise TenantProvisioningError(
            status_code=400,
            detail=str(exc),
            error_code="INVALID_PROVISIONING_DATA",
        )
    except Exception:
        logger.exception("Unexpected error during atomic tenant provisioning for '%s'", valid_id)
        raise TenantProvisioningError(
            status_code=500,
            detail="Tenant provisioning failed. All changes were rolled back.",
            error_code="PROVISIONING_FAILED",
        )

    # Post-commit side effects (never leave orphaned DB rows if these fail)
    try:
        google_review_manager.update_business_config(
            business_id=target_id,
            google_review_url=req.review_url or "",
            business_name=business_name,
            branch=req.branch or "",
            category=req.category or "Cafe",
            description=req.description or "",
            topics=req.topics or [],
            primary_accent=req.primary_accent or "#0ea5e9",
            domain=req.domain or "",
            entitlements=chosen_entitlements,
        )
    except Exception as exc:
        logger.warning("Post-commit google_review_manager sync failed for '%s': %s", target_id, exc)

    if dispatch_emails and outbox_id:
        try:
            res = dispatch_outbox_item(store, outbox_id)
            welcome_status = res.get("status", welcome_status)
        except Exception as exc:
            logger.warning("Post-commit welcome email dispatch failed for '%s': %s", target_id, exc)
            welcome_status = "pending"

    if dispatch_emails and receipt_outbox_id:
        try:
            dispatch_outbox_item(store, receipt_outbox_id)
        except Exception as exc:
            logger.warning("Post-commit payment receipt dispatch failed for '%s': %s", target_id, exc)

    from backend.app.core.email_urls import build_card_url, build_login_url, build_review_url

    login_url = build_login_url(clean_slug)
    review_url = build_review_url(clean_slug) if "review_manager" in chosen_entitlements else None
    card_url = build_card_url(clean_slug) if "digital_card" in chosen_entitlements else None

    return TenantOnboardingResponse(
        tenant_id=target_id,
        business_name=business_name,
        owner_email=norm_email,
        owner_user_id=owner_id,
        status=status_val,
        entitlements=chosen_entitlements,
        created=True,
        slug=clean_slug,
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


def _notify_tenant_owner_lifecycle(
    store: ReviewStore,
    tenant_id: str,
    *,
    event_type: str,
    subject: str,
    body_text: str,
    body_html: str,
    idempotency_key: str,
) -> None:
    """Best-effort durable enqueue + dispatch for tenant lifecycle emails (never fails the DB mutation)."""
    try:
        from backend.app.core.email_outbox import dispatch_outbox_item, enqueue_email

        outbox_id: Optional[str] = None
        with transaction(store._connect) as db:
            owner = db.execute(
                """
                SELECT u.id, u.email
                FROM tenant_memberships m
                JOIN users u ON u.id = m.user_id
                WHERE m.tenant_id = ? AND m.role = 'owner'
                LIMIT 1
                """,
                (tenant_id,),
            ).fetchone()
            if not owner:
                return
            out = enqueue_email(
                db,
                idempotency_key=idempotency_key,
                recipient_email=owner[1],
                template_type=event_type,
                subject=subject,
                body_text=body_text,
                body_html=body_html,
                tenant_id=tenant_id,
                user_id=owner[0],
            )
            outbox_id = out["id"]
        if outbox_id:
            dispatch_outbox_item(store, outbox_id)
    except Exception as exc:
        logger.warning("Lifecycle email notification '%s' failed for '%s': %s", event_type, tenant_id, exc)


def _tenant_login_url(slug_or_id: str) -> str:
    from backend.app.core.email_urls import build_login_url

    return build_login_url(slug_or_id)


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
    from backend.app.core.email_templates import render_account_status_email

    s_subj, s_txt, s_htm = render_account_status_email(
        business_name=result.get("business_name") or valid_id,
        event_status="removed",
        login_url=_tenant_login_url(result.get("slug") or valid_id),
    )
    _notify_tenant_owner_lifecycle(
        store,
        valid_id,
        event_type="account_removed",
        subject=s_subj,
        body_text=s_txt,
        body_html=s_htm,
        idempotency_key=f"acct_removed:{valid_id}:{int(result.get('deleted_at') or time.time())}",
    )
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
    from backend.app.core.email_templates import render_account_status_email

    s_subj, s_txt, s_htm = render_account_status_email(
        business_name=result.get("business_name") or valid_id,
        event_status="restored",
        login_url=_tenant_login_url((tenant_after or {}).get("slug") or valid_id),
    )
    _notify_tenant_owner_lifecycle(
        store,
        valid_id,
        event_type="account_restored",
        subject=s_subj,
        body_text=s_txt,
        body_html=s_htm,
        idempotency_key=f"acct_restored:{valid_id}:{int(result.get('restored_at') or time.time())}",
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

    prev_status = tenant.get("status", "active")
    tenant["status"] = req.status
    store.upsert_tenant(tenant)
    google_review_manager.update_business_config(
        business_id=valid_id,
        google_review_url=tenant.get("review_url", ""),
        status=req.status,
    )
    if req.status in ("inactive", "suspended"):
        _deactivate_tenant_qrs(tenant.get("slug"), f"Platform admin updated tenant status to '{req.status}'")
    if prev_status != req.status and req.status in ("suspended", "active"):
        from backend.app.core.email_templates import render_account_status_email

        ev_status = "suspended" if req.status == "suspended" else "reactivated"
        s_subj, s_txt, s_htm = render_account_status_email(
            business_name=tenant.get("business_name") or valid_id,
            event_status=ev_status,
            login_url=_tenant_login_url(tenant.get("slug") or valid_id),
        )
        _notify_tenant_owner_lifecycle(
            store,
            valid_id,
            event_type=f"account_{ev_status}",
            subject=s_subj,
            body_text=s_txt,
            body_html=s_htm,
            idempotency_key=f"acct_{ev_status}:{valid_id}:{int(time.time() * 1000)}",
        )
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

    if old_entitlements != new_entitlements:
        from backend.app.core.email_templates import render_entitlement_change_email

        label_map = {"review_manager": "Review Management System", "digital_card": "Digital Business Card"}
        e_subj, e_txt, e_htm = render_entitlement_change_email(
            business_name=tenant.get("business_name") or valid_id,
            previous_products=[label_map.get(p, p) for p in sorted(old_entitlements)],
            new_products=[label_map.get(p, p) for p in sorted(new_entitlements)],
            login_url=_tenant_login_url(tenant.get("slug") or valid_id),
        )
        _notify_tenant_owner_lifecycle(
            store,
            valid_id,
            event_type="entitlement_changed",
            subject=e_subj,
            body_text=e_txt,
            body_html=e_htm,
            idempotency_key=f"ent_chg:{valid_id}:{int(time.time() * 1000)}",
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
