"""Razorpay Standard Checkout & Webhook billing engine (TEST/LIVE mode isolated)."""

from __future__ import annotations

import hashlib
import hmac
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

logger = logging.getLogger(__name__)

from backend.app.core.auth.auth import TenantContext
from backend.app.core.tenants.subdomain import (
    RESERVED_SUBDOMAINS,
    validate_tenant_slug,
)
from backend.app.core.subscriptions import (
    COMMERCIAL_PLANS,
    renew_or_upgrade_subscription,
)

PLAN_ENTITLEMENTS: Dict[str, List[str]] = {
    "starter": ["review_manager"],
    "growth": ["review_manager", "digital_card"],
    "business-pro": ["review_manager", "digital_card"],
}

CHECKOUT_OTP_TTL_SECONDS = 600
CHECKOUT_VERIFICATION_TTL_SECONDS = 1800
CHECKOUT_TOKEN_TTL_SECONDS = 3600
SLUG_RESERVATION_TTL_SECONDS = 1800
MAX_OTP_ATTEMPTS = 5


def _hash_secret(value: str) -> str:
    return hashlib.sha256((value or "").encode("utf-8")).hexdigest()


def is_razorpay_enabled() -> bool:
    return os.getenv("RAZORPAY_ENABLED", "false").strip().lower() in ("1", "true", "yes")


def is_private_checkout_enabled() -> bool:
    return os.getenv("RAZORPAY_PRIVATE_CHECKOUT_ENABLED", "false").strip().lower() in ("1", "true", "yes")


def _normalize_grant_slug(slug: str) -> str:
    return re.sub(r"-{2,}", "-", re.sub(r"[^a-z0-9-]+", "-", (slug or "").strip().lower())).strip("-")


def create_private_checkout_grant(
    store: Any,
    *,
    issued_by_user_id: str,
    allowed_email: str,
    allowed_slug: str,
    allowed_plan_code: str,
    allowed_billing_cycle: str = "12_months",
    ttl_seconds: int = 900,
    max_orders: int = 1,
) -> Dict[str, Any]:
    if not is_private_checkout_enabled():
        raise HTTPException(503, "Private checkout testing is disabled.")
    clean_email = (allowed_email or "").strip().lower()
    if not clean_email or "@" not in clean_email or len(clean_email) > 254:
        raise HTTPException(422, "Valid allowed_email is required.")
    clean_slug = _normalize_grant_slug(allowed_slug)
    if len(clean_slug) < 3 or len(clean_slug) > 60:
        raise HTTPException(422, "allowed_slug must be 3-60 lowercase alphanumeric/hyphen characters.")
    norm_plan, _ = compute_authoritative_amount_paise(allowed_plan_code, allowed_billing_cycle)
    ttl = max(60, min(int(ttl_seconds), 1800))
    limit = max(1, min(int(max_orders), 3))

    now = time.time()
    expires_at = now + ttl
    grant_id = f"grant_{uuid.uuid4().hex[:16]}"
    grant_token = secrets.token_urlsafe(32)
    token_hash = _hash_secret(grant_token)

    with store._connect() as db:
        db.execute(
            """
            INSERT INTO private_checkout_grants (
                id, token_hash, issued_by_user_id, allowed_email, allowed_slug,
                allowed_plan_code, allowed_billing_cycle, max_orders, orders_created,
                expires_at, revoked_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?, NULL, ?)
            """,
            (grant_id, token_hash, issued_by_user_id, clean_email, clean_slug, norm_plan, "12_months", limit, expires_at, now),
        )
        db.commit()

    logger.info(
        "Private checkout grant issued grant_id=%s slug=%s plan=%s max_orders=%s ttl=%ss",
        grant_id, clean_slug, norm_plan, limit, ttl,
    )
    return {
        "grant_id": grant_id,
        "grant_token": grant_token,
        "allowed_email": clean_email,
        "allowed_slug": clean_slug,
        "allowed_plan_code": norm_plan,
        "allowed_billing_cycle": "12_months",
        "max_orders": limit,
        "orders_created": 0,
        "expires_at": expires_at,
        "expires_in": ttl,
    }


def revoke_private_checkout_grant(store: Any, *, grant_id: str) -> Dict[str, Any]:
    now = time.time()
    with store._connect() as db:
        cur = db.execute(
            "UPDATE private_checkout_grants SET revoked_at = COALESCE(revoked_at, ?) WHERE id = ?",
            (now, (grant_id or "").strip()),
        )
        db.commit()
    if cur.rowcount != 1:
        raise HTTPException(404, "Private checkout grant not found.")
    logger.info("Private checkout grant revoked grant_id=%s", grant_id)
    return {"revoked": True, "grant_id": grant_id}


def list_private_checkout_grants(store: Any, *, limit: int = 50) -> List[Dict[str, Any]]:
    with store._connect() as db:
        rows = db.execute(
            """
            SELECT id, issued_by_user_id, allowed_email, allowed_slug, allowed_plan_code,
                   allowed_billing_cycle, max_orders, orders_created, expires_at, revoked_at, created_at
            FROM private_checkout_grants
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (max(1, min(int(limit), 100)),),
        ).fetchall()
    return [
        {
            "grant_id": r[0],
            "issued_by_user_id": r[1],
            "allowed_email": r[2],
            "allowed_slug": r[3],
            "allowed_plan_code": r[4],
            "allowed_billing_cycle": r[5],
            "max_orders": int(r[6]),
            "orders_created": int(r[7]),
            "expires_at": r[8],
            "revoked_at": r[9],
            "created_at": r[10],
        }
        for r in rows
    ]


def resolve_private_checkout_grant(
    store: Any,
    raw_grant_token: Optional[str],
    *,
    allow_limit_reached: bool = False,
) -> Dict[str, Any]:
    if not is_private_checkout_enabled():
        raise HTTPException(503, "Online Razorpay checkout is currently disabled.")
    token = (raw_grant_token or "").strip()
    if not token:
        raise HTTPException(503, "Online Razorpay checkout is currently disabled.")
    token_hash = _hash_secret(token)
    now = time.time()
    with store._connect() as db:
        row = db.execute(
            """
            SELECT id, allowed_email, allowed_slug, allowed_plan_code,
                   allowed_billing_cycle, max_orders, orders_created, expires_at, revoked_at
            FROM private_checkout_grants
            WHERE token_hash = ?
            LIMIT 1
            """,
            (token_hash,),
        ).fetchone()
    if not row:
        raise HTTPException(403, "Invalid private checkout authorization grant.")
    grant_id, allowed_email, allowed_slug, allowed_plan, allowed_cycle, max_orders, orders_created, expires_at, revoked_at = row
    if revoked_at is not None:
        raise HTTPException(403, "Private checkout authorization grant has been revoked.")
    if float(expires_at) < now:
        raise HTTPException(403, "Private checkout authorization grant has expired.")
    if not allow_limit_reached and int(orders_created) >= int(max_orders):
        raise HTTPException(403, "Private checkout authorization order limit reached.")
    return {
        "id": grant_id,
        "allowed_email": allowed_email,
        "allowed_slug": allowed_slug,
        "allowed_plan_code": allowed_plan,
        "allowed_billing_cycle": allowed_cycle,
        "max_orders": int(max_orders),
        "orders_created": int(orders_created),
        "expires_at": float(expires_at),
    }


def get_razorpay_mode() -> str:
    mode = os.getenv("RAZORPAY_MODE", "test").strip().lower()
    if mode not in ("test", "live"):
        return "test"
    return mode


def _get_razorpay_credentials() -> tuple[str, str, str]:
    mode = get_razorpay_mode()
    key_id = os.getenv("RAZORPAY_KEY_ID", "").strip()
    key_secret = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
    if not key_id or not key_secret:
        raise HTTPException(503, "Razorpay credentials are not configured.")
    if mode == "test" and key_id.startswith("rzp_live_"):
        raise HTTPException(500, "Live Razorpay key cannot be used while RAZORPAY_MODE=test.")
    if mode == "live" and key_id.startswith("rzp_test_"):
        raise HTTPException(500, "Test Razorpay key cannot be used while RAZORPAY_MODE=live.")
    return key_id, key_secret, mode


def get_razorpay_client():
    import razorpay

    key_id, key_secret, _ = _get_razorpay_credentials()
    return razorpay.Client(auth=(key_id, key_secret))


def get_public_checkout_config(store: Any = None, private_grant_token: Optional[str] = None) -> Dict[str, Any]:
    enabled = is_razorpay_enabled()
    private_grant: Optional[Dict[str, Any]] = None
    if not enabled and store is not None and (private_grant_token or "").strip():
        try:
            grant = resolve_private_checkout_grant(store, private_grant_token)
            enabled = True
            private_grant = {
                "grant_id": grant["id"],
                "allowed_email": grant["allowed_email"],
                "allowed_slug": grant["allowed_slug"],
                "allowed_plan_code": grant["allowed_plan_code"],
                "allowed_billing_cycle": grant["allowed_billing_cycle"],
                "expires_at": grant["expires_at"],
            }
        except HTTPException:
            enabled = False
            private_grant = None
    mode = get_razorpay_mode()
    key_id = os.getenv("RAZORPAY_KEY_ID", "").strip() if enabled else ""
    if enabled and ((mode == "test" and key_id.startswith("rzp_live_")) or (mode == "live" and key_id.startswith("rzp_test_"))):
        key_id = ""
        enabled = False
        private_grant = None
    plans = {
        code: {
            "code": info["code"],
            "name": info["name"],
            "price_inr": info["price_inr"],
            "amount_paise": int(info["price_inr"]) * 100,
            "currency": "INR",
            "billing_cycle": "12_months",
            "entitlements": list(PLAN_ENTITLEMENTS[code]),
        }
        for code, info in COMMERCIAL_PLANS.items()
    }
    resp: Dict[str, Any] = {
        "enabled": enabled,
        "mode": mode,
        "key_id": key_id if enabled else "",
        "currency": "INR",
        "supported_billing_cycles": ["12_months"],
        "plans": plans,
    }
    if private_grant is not None:
        resp["private_grant"] = private_grant
    return resp


def compute_authoritative_amount_paise(plan_code: str, billing_cycle: str = "12_months") -> tuple[str, int]:
    norm_plan = (plan_code or "").strip().lower()
    if norm_plan not in COMMERCIAL_PLANS:
        raise HTTPException(422, f"Unsupported plan_code '{plan_code}'.")
    if (billing_cycle or "").strip().lower() != "12_months":
        raise HTTPException(422, "Only '12_months' annual billing_cycle is supported for online checkout.")
    amount_paise = int(COMMERCIAL_PLANS[norm_plan]["price_inr"]) * 100
    if amount_paise < 100:
        raise HTTPException(422, "Order amount must be at least 100 paise.")
    return norm_plan, amount_paise


def resolve_authoritative_entitlements(
    plan_code: str,
    requested_entitlements: Optional[List[str]] = None,
) -> List[str]:
    norm_plan = (plan_code or "").strip().lower()
    if norm_plan not in PLAN_ENTITLEMENTS:
        raise HTTPException(422, f"Unsupported plan_code '{plan_code}'.")
    authoritative = list(PLAN_ENTITLEMENTS[norm_plan])
    if requested_entitlements is not None:
        allowed = {"review_manager", "digital_card"}
        cleaned = [str(e).strip() for e in requested_entitlements if str(e).strip()]
        if not cleaned or any(e not in allowed for e in cleaned):
            raise HTTPException(422, "Unsupported product combination requested.")
        if sorted(set(cleaned)) != sorted(authoritative):
            raise HTTPException(
                422,
                f"Product entitlements for plan '{norm_plan}' are fixed by server policy and cannot be modified.",
            )
    return authoritative


def _normalize_and_validate_slug(raw_slug: str, business_name: str = "") -> str:
    candidate = (raw_slug or "").strip().lower()
    if not candidate and business_name:
        candidate = re.sub(r"[^a-z0-9-]+", "-", business_name.strip().lower()).strip("-")
        candidate = re.sub(r"-{2,}", "-", candidate)
    if not candidate:
        raise HTTPException(422, "A valid business URL slug or business_name is required.")
    if candidate in RESERVED_SUBDOMAINS:
        raise HTTPException(422, f"Business URL slug '{candidate}' is reserved.")
    if not validate_tenant_slug(candidate):
        raise HTTPException(422, f"Business URL slug '{candidate}' does not conform to valid URL slug rules.")
    return candidate


def _ensure_new_onboarding_conflicts_clear(
    db: sqlite3.Connection,
    *,
    clean_email: str,
    clean_slug: str,
    now: float,
) -> None:
    existing_user = db.execute(
        "SELECT id FROM users WHERE LOWER(email) = ?",
        (clean_email,),
    ).fetchone()
    if existing_user:
        raise HTTPException(
            409,
            "An account with this email already exists. Please sign in to manage or renew your subscription.",
        )
    existing_tenant = db.execute(
        "SELECT id, status FROM tenants WHERE slug = ? OR id = ?",
        (clean_slug, clean_slug),
    ).fetchone()
    if existing_tenant:
        raise HTTPException(409, f"Business URL slug '{clean_slug}' is already registered.")
    reserved_order = db.execute(
        """
        SELECT owner_email, status, slug_reserved_until
        FROM payment_orders
        WHERE requested_slug = ?
          AND tenant_id IS NULL
          AND status IN ('created', 'authorized', 'paid')
          AND (status = 'paid' OR (slug_reserved_until IS NOT NULL AND slug_reserved_until > ?))
        ORDER BY created_at DESC
        LIMIT 1
        """,
        (clean_slug, now),
    ).fetchone()
    if reserved_order and (reserved_order[1] == "paid" or reserved_order[0].lower() != clean_email):
        raise HTTPException(409, f"Business URL slug '{clean_slug}' is currently reserved by another checkout.")


def request_checkout_email_otp(store: Any, *, email: str, private_grant_token: Optional[str] = None) -> Dict[str, Any]:
    from backend.app.core.email_outbox import enqueue_email, process_pending_outbox
    from backend.app.core.email_templates import render_checkout_otp_email

    clean_email = (email or "").strip().lower()
    if not clean_email or "@" not in clean_email or len(clean_email) > 254:
        raise HTTPException(422, "Valid owner_email is required.")
    if not is_razorpay_enabled():
        grant = resolve_private_checkout_grant(store, private_grant_token)
        if grant["allowed_email"] != clean_email:
            raise HTTPException(403, "Private checkout grant does not authorize this email address.")

    now = time.time()
    with store._connect() as db:
        existing_user = db.execute(
            "SELECT id FROM users WHERE LOWER(email) = ?",
            (clean_email,),
        ).fetchone()
        if existing_user:
            raise HTTPException(
                409,
                "An account with this email already exists. Please sign in to manage or renew your subscription.",
            )

        otp_code = f"{secrets.randbelow(900000) + 100000}"
        verif_id = f"chk_{uuid.uuid4().hex[:16]}"
        otp_hash = _hash_secret(f"{clean_email}:{otp_code}")
        expires_at = now + CHECKOUT_OTP_TTL_SECONDS

        db.execute(
            """
            INSERT INTO checkout_email_verifications (
                id, email, otp_hash, verification_token_hash, attempts,
                verified_at, expires_at, consumed_at, created_at
            ) VALUES (?, ?, ?, '', 0, NULL, ?, NULL, ?)
            """,
            (verif_id, clean_email, otp_hash, expires_at, now),
        )
        otp_subject, otp_text, otp_html = render_checkout_otp_email(
            otp=otp_code,
            ttl_minutes=max(1, CHECKOUT_OTP_TTL_SECONDS // 60),
            recipient_email=clean_email,
        )
        enqueue_email(
            db,
            idempotency_key=f"checkout-otp:{verif_id}",
            recipient_email=clean_email,
            template_type="checkout_email_verification",
            subject=otp_subject,
            body_text=otp_text,
            body_html=otp_html,
            sensitive_redacted=True,
            expires_at=expires_at,
        )
        db.commit()

    process_pending_outbox(store, limit=5)
    return {
        "sent": True,
        "email": clean_email,
        "expires_in": CHECKOUT_OTP_TTL_SECONDS,
    }


def verify_checkout_email_otp(store: Any, *, email: str, otp: str, private_grant_token: Optional[str] = None) -> Dict[str, Any]:
    clean_email = (email or "").strip().lower()
    clean_otp = (otp or "").strip()
    if not clean_email or "@" not in clean_email or not clean_otp:
        raise HTTPException(422, "Email and verification code are required.")
    if not is_razorpay_enabled():
        grant = resolve_private_checkout_grant(store, private_grant_token)
        if grant["allowed_email"] != clean_email:
            raise HTTPException(403, "Private checkout grant does not authorize this email address.")

    now = time.time()
    with store._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            """
            SELECT id, otp_hash, attempts, expires_at, consumed_at
            FROM checkout_email_verifications
            WHERE email = ? AND consumed_at IS NULL
            ORDER BY created_at DESC
            LIMIT 1
            """,
            (clean_email,),
        ).fetchone()
        if not row:
            db.commit()
            raise HTTPException(400, "No active verification code found for this email.")
        verif_id, expected_hash, attempts, expires_at, _ = row
        if float(expires_at) < now:
            db.commit()
            raise HTTPException(400, "Verification code has expired. Please request a new code.")
        if int(attempts) >= MAX_OTP_ATTEMPTS:
            db.commit()
            raise HTTPException(429, "Too many failed verification attempts. Please request a new code.")

        provided_hash = _hash_secret(f"{clean_email}:{clean_otp}")
        if not hmac.compare_digest(expected_hash, provided_hash):
            db.execute(
                "UPDATE checkout_email_verifications SET attempts = attempts + 1 WHERE id = ?",
                (verif_id,),
            )
            db.commit()
            raise HTTPException(400, "Invalid verification code.")

        verification_token = secrets.token_urlsafe(32)
        token_hash = _hash_secret(verification_token)
        token_expires_at = now + CHECKOUT_VERIFICATION_TTL_SECONDS
        db.execute(
            """
            UPDATE checkout_email_verifications
            SET verification_token_hash = ?, verified_at = ?, expires_at = ?
            WHERE id = ?
            """,
            (token_hash, now, token_expires_at, verif_id),
        )
        db.commit()

    return {
        "verified": True,
        "email": clean_email,
        "onboarding_verification_token": verification_token,
        "expires_in": CHECKOUT_VERIFICATION_TTL_SECONDS,
    }


def verify_razorpay_signature(server_order_id: str, payment_id: str, signature: str) -> bool:
    key_secret = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
    if not key_secret or not server_order_id or not payment_id or not signature:
        return False
    msg = f"{server_order_id}|{payment_id}".encode("utf-8")
    expected = hmac.new(key_secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


def verify_webhook_signature(raw_body: bytes, signature: str) -> bool:
    webhook_secret = os.getenv("RAZORPAY_WEBHOOK_SECRET", "").strip()
    if not webhook_secret or not raw_body or not signature:
        return False
    expected = hmac.new(webhook_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


def _is_checkout_token_valid(order_row: Dict[str, Any], checkout_token: Optional[str]) -> bool:
    token = (checkout_token or "").strip()
    stored_hash = order_row.get("checkout_token_hash") or ""
    expires_at = order_row.get("checkout_token_expires_at")
    if not token or not stored_hash:
        return False
    if expires_at is not None and float(expires_at) < time.time():
        return False
    return hmac.compare_digest(stored_hash, _hash_secret(token))


def authorize_order_access(
    order_row: Dict[str, Any],
    *,
    actor_ctx: Optional[TenantContext] = None,
    checkout_token: Optional[str] = None,
) -> None:
    if actor_ctx:
        if actor_ctx.is_platform_admin:
            return
        if order_row.get("tenant_id") and actor_ctx.tenant_id == order_row["tenant_id"]:
            return
        if actor_ctx.email and actor_ctx.email.strip().lower() == order_row["owner_email"].lower():
            return
    if _is_checkout_token_valid(order_row, checkout_token):
        return
    raise HTTPException(403, "Not authorized to access this payment order.")


def create_razorpay_order(
    store: Any,
    *,
    plan_code: str,
    billing_cycle: str = "12_months",
    entitlements: Optional[List[str]] = None,
    owner_email: str,
    owner_name: str = "",
    business_name: str = "",
    requested_slug: str = "",
    category: str = "",
    idempotency_key: str,
    tenant_id: Optional[str] = None,
    onboarding_verification_token: Optional[str] = None,
    actor_ctx: Optional[TenantContext] = None,
    private_grant_token: Optional[str] = None,
) -> Dict[str, Any]:
    public_enabled = is_razorpay_enabled()
    private_grant_id: Optional[str] = None
    prevalidated_grant: Optional[Dict[str, Any]] = None
    if not public_enabled:
        prevalidated_grant = resolve_private_checkout_grant(store, private_grant_token, allow_limit_reached=True)
    key_id, _, mode = _get_razorpay_credentials()
    norm_plan, amount_paise = compute_authoritative_amount_paise(plan_code, billing_cycle)
    norm_entitlements = resolve_authoritative_entitlements(norm_plan, entitlements)

    clean_email = (owner_email or "").strip().lower()
    if not clean_email or "@" not in clean_email:
        raise HTTPException(422, "Valid owner_email is required.")
    clean_idem = (idempotency_key or "").strip()
    if len(clean_idem) < 8:
        raise HTTPException(422, "idempotency_key must be at least 8 characters.")

    clean_tenant_id = (tenant_id or "").strip() or None
    clean_slug = ""
    if clean_tenant_id:
        tenant = store.get_tenant(clean_tenant_id)
        if not tenant:
            raise HTTPException(404, f"Tenant '{clean_tenant_id}' not found.")
        if not actor_ctx or (not actor_ctx.is_platform_admin and actor_ctx.tenant_id != clean_tenant_id):
            raise HTTPException(403, "Not authorized to create payment order for this tenant.")
        clean_slug = (tenant.get("slug") or clean_tenant_id).strip().lower()
    else:
        clean_slug = _normalize_and_validate_slug(requested_slug, business_name)

    if not public_enabled:
        assert prevalidated_grant is not None
        if (
            prevalidated_grant["allowed_email"] != clean_email
            or prevalidated_grant["allowed_slug"] != clean_slug
            or prevalidated_grant["allowed_plan_code"] != norm_plan
            or prevalidated_grant["allowed_billing_cycle"] != (billing_cycle or "").strip().lower()
        ):
            raise HTTPException(403, "Private checkout grant does not match requested checkout details.")

    now = time.time()
    verif_id_to_consume: Optional[str] = None
    with store._connect() as db:
        existing = db.execute(
            """
            SELECT id, owner_email, plan_code, expected_amount_paise, currency,
                   razorpay_order_id, payment_mode, status, business_name, requested_slug,
                   tenant_id, private_grant_id
            FROM payment_orders WHERE idempotency_key = ?
            """,
            (clean_idem,),
        ).fetchone()
        if existing:
            if (
                existing[1] != clean_email
                or existing[2] != norm_plan
                or int(existing[3]) != amount_paise
                or (not clean_tenant_id and existing[9] != clean_slug)
            ):
                raise HTTPException(409, "Idempotency key already used with different order parameters.")
            if not public_enabled:
                assert prevalidated_grant is not None
                if existing[11] != prevalidated_grant["id"]:
                    raise HTTPException(403, "Private checkout grant does not own this payment order.")

            # Secure checkout_token recovery on idempotent replay:
            # Never authorize recovery by idempotency_key alone.
            can_reissue_token = False
            existing_tid = existing[10]
            if existing_tid:
                if actor_ctx and (actor_ctx.is_platform_admin or actor_ctx.tenant_id == existing_tid):
                    can_reissue_token = True
            elif actor_ctx and actor_ctx.is_platform_admin:
                can_reissue_token = True
            else:
                raw_verif_token = (onboarding_verification_token or "").strip()
                if raw_verif_token:
                    verif_hash = _hash_secret(raw_verif_token)
                    verif_match = db.execute(
                        """
                        SELECT expires_at
                        FROM checkout_email_verifications
                        WHERE email = ?
                          AND verification_token_hash = ?
                          AND verified_at IS NOT NULL
                        LIMIT 1
                        """,
                        (clean_email, verif_hash),
                    ).fetchone()
                    if verif_match and float(verif_match[0]) >= now:
                        can_reissue_token = True

            replay_resp: Dict[str, Any] = {
                "order_id": existing[0],
                "razorpay_order_id": existing[5],
                "amount_paise": int(existing[3]),
                "currency": existing[4],
                "key_id": key_id,
                "mode": existing[6],
                "plan_code": existing[2],
                "billing_cycle": "12_months",
                "entitlements": norm_entitlements,
                "business_name": existing[8],
                "requested_slug": existing[9],
                "status": existing[7],
                "idempotent_replay": True,
            }
            if can_reissue_token:
                recovered_token = secrets.token_urlsafe(32)
                recovered_hash = _hash_secret(recovered_token)
                recovered_exp = now + CHECKOUT_TOKEN_TTL_SECONDS
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    "UPDATE payment_orders SET checkout_token_hash = ?, checkout_token_expires_at = ?, updated_at = ? WHERE id = ?",
                    (recovered_hash, recovered_exp, now, existing[0]),
                )
                db.commit()
                replay_resp["checkout_token"] = recovered_token
                replay_resp["checkout_token_expires_in"] = CHECKOUT_TOKEN_TTL_SECONDS
            return replay_resp

        if not clean_tenant_id:
            if not (actor_ctx and actor_ctx.is_platform_admin):
                raw_verif_token = (onboarding_verification_token or "").strip()
                if not raw_verif_token:
                    raise HTTPException(403, "Email ownership verification is required before checkout.")
                verif_hash = _hash_secret(raw_verif_token)
                verif_row = db.execute(
                    """
                    SELECT id, expires_at
                    FROM checkout_email_verifications
                    WHERE email = ?
                      AND verification_token_hash = ?
                      AND verified_at IS NOT NULL
                      AND consumed_at IS NULL
                    LIMIT 1
                    """,
                    (clean_email, verif_hash),
                ).fetchone()
                if not verif_row or float(verif_row[1]) < now:
                    raise HTTPException(403, "Email verification token is invalid or expired.")
                verif_id_to_consume = verif_row[0]

            _ensure_new_onboarding_conflicts_clear(
                db,
                clean_email=clean_email,
                clean_slug=clean_slug,
                now=now,
            )

        if not public_enabled:
            grant = prevalidated_grant or resolve_private_checkout_grant(store, private_grant_token)
            if (
                grant["allowed_email"] != clean_email
                or grant["allowed_slug"] != clean_slug
                or grant["allowed_plan_code"] != norm_plan
                or grant["allowed_billing_cycle"] != (billing_cycle or "").strip().lower()
            ):
                raise HTTPException(403, "Private checkout grant does not match requested checkout details.")
            db.execute("BEGIN IMMEDIATE")
            reserved = db.execute(
                """
                UPDATE private_checkout_grants
                SET orders_created = orders_created + 1
                WHERE id = ? AND revoked_at IS NULL AND expires_at >= ? AND orders_created < max_orders
                """,
                (grant["id"], now),
            )
            if reserved.rowcount != 1:
                db.rollback()
                raise HTTPException(403, "Private checkout authorization order limit reached, expired, or revoked.")
            db.commit()
            private_grant_id = grant["id"]

    order_id = f"ord_{uuid.uuid4().hex[:16]}"
    receipt_ref = f"vajra_{uuid.uuid4().hex[:16]}"[:40]
    checkout_token = secrets.token_urlsafe(32)
    checkout_token_hash = _hash_secret(checkout_token)
    checkout_token_expires_at = now + CHECKOUT_TOKEN_TTL_SECONDS
    slug_reserved_until = (now + SLUG_RESERVATION_TTL_SECONDS) if not clean_tenant_id else None

    def _release_private_grant_slot() -> None:
        if not private_grant_id:
            return
        try:
            with store._connect() as rdb:
                rdb.execute(
                    "UPDATE private_checkout_grants SET orders_created = MAX(0, orders_created - 1) WHERE id = ?",
                    (private_grant_id,),
                )
                rdb.commit()
        except Exception:
            pass

    client = get_razorpay_client()
    try:
        rzp_order = client.order.create(
            {
                "amount": amount_paise,
                "currency": "INR",
                "receipt": receipt_ref,
                "payment_capture": 1,
                "notes": {
                    "internal_order_id": order_id,
                    "plan_code": norm_plan,
                    "mode": mode,
                    "tenant_id": clean_tenant_id or "new_onboarding",
                    "requested_slug": clean_slug,
                },
            }
        )
    except HTTPException:
        _release_private_grant_slot()
        raise
    except Exception as exc:
        _release_private_grant_slot()
        raise HTTPException(502, f"Unable to create Razorpay order: {str(exc)[:180]}")

    rzp_order_id = (rzp_order or {}).get("id", "")
    if not rzp_order_id:
        _release_private_grant_slot()
        raise HTTPException(502, "Razorpay order creation returned no order id.")

    try:
        with store._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not clean_tenant_id:
                _ensure_new_onboarding_conflicts_clear(
                    db,
                    clean_email=clean_email,
                    clean_slug=clean_slug,
                    now=time.time(),
                )
                if verif_id_to_consume:
                    updated = db.execute(
                        """
                        UPDATE checkout_email_verifications
                        SET consumed_at = ?
                        WHERE id = ? AND consumed_at IS NULL
                        """,
                        (now, verif_id_to_consume),
                    )
                    if updated.rowcount != 1:
                        db.rollback()
                        raise HTTPException(409, "Email verification token has already been used.")

            db.execute(
                """
                INSERT INTO payment_orders (
                    id, idempotency_key, tenant_id, owner_email, owner_name,
                    business_name, requested_slug, category, plan_code, billing_cycle,
                    entitlements_json, expected_amount_paise, currency, receipt_ref,
                    razorpay_order_id, payment_mode, status, provisioning_status,
                    checkout_token_hash, checkout_token_expires_at, slug_reserved_until,
                    private_grant_id, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'INR', ?, ?, ?, 'created', 'pending', ?, ?, ?, ?, ?, ?)
                """,
                (
                    order_id,
                    clean_idem,
                    clean_tenant_id,
                    clean_email,
                    (owner_name or "").strip(),
                    (business_name or "").strip(),
                    clean_slug,
                    (category or "").strip(),
                    norm_plan,
                    "12_months",
                    json.dumps(norm_entitlements),
                    amount_paise,
                    receipt_ref,
                    rzp_order_id,
                    mode,
                    checkout_token_hash,
                    checkout_token_expires_at,
                    slug_reserved_until,
                    private_grant_id,
                    now,
                    now,
                ),
            )
            db.commit()
    except Exception:
        _release_private_grant_slot()
        raise

    if private_grant_id:
        logger.info("Private checkout order created order_id=%s grant_id=%s slug=%s", order_id, private_grant_id, clean_slug)

    return {
        "order_id": order_id,
        "razorpay_order_id": rzp_order_id,
        "amount_paise": amount_paise,
        "currency": "INR",
        "key_id": key_id,
        "mode": mode,
        "plan_code": norm_plan,
        "billing_cycle": "12_months",
        "entitlements": norm_entitlements,
        "business_name": (business_name or "").strip(),
        "requested_slug": clean_slug,
        "status": "created",
        "checkout_token": checkout_token,
        "checkout_token_expires_in": CHECKOUT_TOKEN_TTL_SECONDS,
        "idempotent_replay": False,
    }


def _load_order_by_rzp_id(store: Any, rzp_order_id: str) -> Optional[Dict[str, Any]]:
    with store._connect() as db:
        row = db.execute(
            """
            SELECT id, idempotency_key, tenant_id, owner_email, owner_name,
                   business_name, requested_slug, category, plan_code, billing_cycle,
                   entitlements_json, expected_amount_paise, currency, receipt_ref,
                   razorpay_order_id, razorpay_payment_id, payment_mode, status,
                   provisioning_status, provisioning_error, subscription_id, paid_at,
                   checkout_token_hash, checkout_token_expires_at, refunded_amount_paise,
                   private_grant_id
            FROM payment_orders WHERE razorpay_order_id = ?
            """,
            (rzp_order_id,),
        ).fetchone()
    if not row:
        return None
    return {
        "id": row[0],
        "idempotency_key": row[1],
        "tenant_id": row[2],
        "owner_email": row[3],
        "owner_name": row[4],
        "business_name": row[5],
        "requested_slug": row[6],
        "category": row[7],
        "plan_code": row[8],
        "billing_cycle": row[9],
        "entitlements": json.loads(row[10] or "[]"),
        "expected_amount_paise": int(row[11]),
        "currency": row[12],
        "receipt_ref": row[13],
        "razorpay_order_id": row[14],
        "razorpay_payment_id": row[15] or "",
        "payment_mode": row[16],
        "status": row[17],
        "provisioning_status": row[18],
        "provisioning_error": row[19] or "",
        "subscription_id": row[20] or "",
        "paid_at": row[21],
        "checkout_token_hash": row[22] or "",
        "checkout_token_expires_at": row[23],
        "refunded_amount_paise": int(row[24] or 0),
        "private_grant_id": row[25],
    }


def load_order_by_any_id(store: Any, order_id: str) -> Optional[Dict[str, Any]]:
    with store._connect() as db:
        row = db.execute(
            "SELECT razorpay_order_id FROM payment_orders WHERE id = ? OR razorpay_order_id = ?",
            (order_id, order_id),
        ).fetchone()
    if not row:
        return None
    return _load_order_by_rzp_id(store, row[0])


def finalize_paid_order(
    store: Any,
    order_row: Dict[str, Any],
    razorpay_payment_id: str,
    flush_outbox: bool = True,
) -> Dict[str, Any]:
    """Idempotently records captured payment and provisions/renews tenant & subscription."""
    from backend.app.api.tenant_service import onboard_new_tenant
    from backend.app.core.email_outbox import process_pending_outbox
    from backend.app.schemas import TenantOnboardingRequest

    clean_payment_id = (razorpay_payment_id or "").strip()
    if not clean_payment_id:
        raise HTTPException(400, "razorpay_payment_id is required to finalize payment.")

    now = time.time()
    order_id = order_row["id"]
    server_rzp_order_id = order_row["razorpay_order_id"]

    with store._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        cur = db.execute(
            "SELECT status, provisioning_status, tenant_id, subscription_id, razorpay_payment_id FROM payment_orders WHERE id = ?",
            (order_id,),
        ).fetchone()
        if not cur:
            db.commit()
            raise HTTPException(404, "Payment order not found.")
        if cur[4] and cur[4] != clean_payment_id:
            db.commit()
            raise HTTPException(409, "Order is already associated with a different Razorpay payment ID.")

        other_order = db.execute(
            "SELECT id FROM payment_orders WHERE razorpay_payment_id = ? AND id != ?",
            (clean_payment_id, order_id),
        ).fetchone()
        if other_order:
            db.commit()
            raise HTTPException(409, "This Razorpay payment ID has already been applied to another order.")

        if cur[1] == "completed" and cur[3]:
            db.commit()
            return {
                "status": cur[0],
                "provisioning_status": "completed",
                "already_processed": True,
                "order_id": order_id,
                "razorpay_order_id": server_rzp_order_id,
                "razorpay_payment_id": cur[4] or clean_payment_id,
                "tenant_id": cur[2],
                "subscription_id": cur[3],
                "payment_mode": order_row["payment_mode"],
            }

        try:
            db.execute(
                """
                UPDATE payment_orders
                SET status = CASE WHEN status IN ('refunded', 'partially_refunded') THEN status ELSE 'paid' END,
                    razorpay_payment_id = ?,
                    paid_at = COALESCE(paid_at, ?),
                    updated_at = ?
                WHERE id = ?
                """,
                (clean_payment_id, now, now, order_id),
            )
        except sqlite3.IntegrityError:
            db.rollback()
            raise HTTPException(409, "Duplicate Razorpay payment ID rejected.")
        db.commit()

    authoritative_entitlements = resolve_authoritative_entitlements(order_row["plan_code"])

    try:
        if order_row["tenant_id"]:
            sub = renew_or_upgrade_subscription(
                store,
                tenant_id=order_row["tenant_id"],
                plan_code=order_row["plan_code"],
                billing_cycle=order_row["billing_cycle"],
                entitlements=authoritative_entitlements,
                payment_status="paid",
                action="renewed",
                currency="INR",
                discount_amount=0.0,
                payment_reference=clean_payment_id,
                payment_provider="razorpay",
                payment_mode=order_row["payment_mode"],
                razorpay_order_id=server_rzp_order_id,
                razorpay_payment_id=clean_payment_id,
            )
            tenant_id = order_row["tenant_id"]
            sub_id = sub["id"]
        else:
            slug_base = (order_row["requested_slug"] or (order_row["business_name"] or "client").lower().replace(" ", "-")).strip("-") or f"client-{uuid.uuid4().hex[:6]}"
            tid_clean = "".join(c if (c.isalnum() or c in "_-") else "_" for c in slug_base).strip("_-") or f"ten_{uuid.uuid4().hex[:8]}"
            req = TenantOnboardingRequest(
                tenant_id=tid_clean,
                business_name=order_row["business_name"] or order_row["owner_email"].split("@")[0].title(),
                slug=slug_base,
                owner_name=order_row["owner_name"] or order_row["owner_email"].split("@")[0].title(),
                owner_email=order_row["owner_email"],
                category=order_row["category"] or "Business",
                entitlements=authoritative_entitlements,
                plan_code=order_row["plan_code"],
                billing_cycle=order_row["billing_cycle"],
                payment_status="paid",
                payment_reference=clean_payment_id,
            )
            onb = onboard_new_tenant(req, dispatch_emails=flush_outbox)
            tenant_id = onb.tenant_id
            sub_id = (onb.subscription or {}).get("id", "")
            if sub_id:
                with store._connect() as db:
                    db.execute(
                        """
                        UPDATE subscriptions
                        SET payment_provider = 'razorpay', payment_mode = ?,
                            razorpay_order_id = ?, razorpay_payment_id = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (order_row["payment_mode"], server_rzp_order_id, clean_payment_id, time.time(), sub_id),
                    )
                    db.commit()

        if flush_outbox:
            process_pending_outbox(store, limit=10)
        with store._connect() as db:
            db.execute(
                """
                UPDATE payment_orders
                SET tenant_id = ?, subscription_id = ?, provisioning_status = 'completed',
                    provisioning_error = '', updated_at = ?
                WHERE id = ?
                """,
                (tenant_id, sub_id, time.time(), order_id),
            )
            db.commit()

        return {
            "status": "paid",
            "provisioning_status": "completed",
            "already_processed": False,
            "order_id": order_id,
            "razorpay_order_id": server_rzp_order_id,
            "razorpay_payment_id": clean_payment_id,
            "tenant_id": tenant_id,
            "subscription_id": sub_id,
            "payment_mode": order_row["payment_mode"],
        }
    except Exception as exc:
        with store._connect() as db:
            db.execute(
                """
                UPDATE payment_orders
                SET provisioning_status = 'failed', provisioning_error = ?, updated_at = ?
                WHERE id = ?
                """,
                (str(exc)[:400], time.time(), order_id),
            )
            db.commit()
        return {
            "status": "paid",
            "provisioning_status": "failed",
            "already_processed": False,
            "order_id": order_id,
            "razorpay_order_id": server_rzp_order_id,
            "razorpay_payment_id": clean_payment_id,
            "provisioning_error": "Payment captured; provisioning pending retry.",
            "payment_mode": order_row["payment_mode"],
        }


def _verify_captured_payment_with_razorpay(
    store: Any,
    order_row: Dict[str, Any],
    razorpay_payment_id: str,
) -> Optional[Dict[str, Any]]:
    """Independently fetches payment & order from Razorpay API and enforces capture, order, amount, currency, and mode."""
    current_mode = get_razorpay_mode()
    if order_row["payment_mode"] != current_mode:
        raise HTTPException(
            409,
            f"Order payment_mode '{order_row['payment_mode']}' does not match active mode '{current_mode}'.",
        )
    server_order_id = order_row["razorpay_order_id"]
    clean_pid = (razorpay_payment_id or "").strip()
    if not clean_pid:
        raise HTTPException(400, "razorpay_payment_id is required for independent verification.")

    client = get_razorpay_client()
    try:
        payment = client.payment.fetch(clean_pid)
        rzp_order = client.order.fetch(server_order_id)
    except Exception as exc:
        raise HTTPException(502, f"Unable to verify payment with Razorpay: {str(exc)[:180]}")

    if (payment or {}).get("order_id") != server_order_id:
        raise HTTPException(400, "Payment does not belong to expected order.")
    if int((payment or {}).get("amount") or 0) != order_row["expected_amount_paise"]:
        raise HTTPException(400, "Payment amount mismatch.")
    if str((payment or {}).get("currency") or "").upper() != "INR":
        raise HTTPException(400, "Payment currency mismatch.")

    p_notes = (payment or {}).get("notes") or {}
    if isinstance(p_notes, dict) and p_notes.get("mode") and str(p_notes.get("mode")).lower() != order_row["payment_mode"]:
        raise HTTPException(400, "Payment mode mismatch.")

    p_status = str((payment or {}).get("status") or "").lower()
    if p_status == "authorized":
        with store._connect() as db:
            db.execute(
                "UPDATE payment_orders SET status = CASE WHEN status = 'paid' THEN 'paid' ELSE 'authorized' END, razorpay_payment_id = ?, updated_at = ? WHERE id = ?",
                (clean_pid, time.time(), order_row["id"]),
            )
            db.commit()
        return {
            "status": "pending_verification",
            "provisioning_status": "pending",
            "order_id": order_row["id"],
            "razorpay_order_id": server_order_id,
            "razorpay_payment_id": clean_pid,
            "payment_mode": order_row["payment_mode"],
        }
    if p_status == "failed":
        with store._connect() as db:
            db.execute(
                "UPDATE payment_orders SET status = CASE WHEN status IN ('paid', 'partially_refunded', 'refunded') THEN status ELSE 'failed' END, failure_reason = ?, updated_at = ? WHERE id = ?",
                (str(payment.get("error_description") or "Payment failed")[:240], time.time(), order_row["id"]),
            )
            db.commit()
        raise HTTPException(400, "Payment failed.")
    if p_status != "captured":
        raise HTTPException(400, f"Payment is not captured (status: {p_status}).")
    if int((rzp_order or {}).get("amount_paid") or 0) < order_row["expected_amount_paise"]:
        raise HTTPException(400, "Order is not fully paid.")
    return None


def verify_and_finalize_payment(
    store: Any,
    *,
    razorpay_order_id: str,
    razorpay_payment_id: str,
    razorpay_signature: str,
    actor_ctx: Optional[TenantContext] = None,
    checkout_token: Optional[str] = None,
) -> Dict[str, Any]:
    order_row = _load_order_by_rzp_id(store, (razorpay_order_id or "").strip())
    if not order_row:
        raise HTTPException(404, "Payment order not found.")
    if not is_razorpay_enabled() and not order_row.get("private_grant_id"):
        raise HTTPException(503, "Online Razorpay checkout is currently disabled.")
    authorize_order_access(order_row, actor_ctx=actor_ctx, checkout_token=checkout_token)

    server_order_id = order_row["razorpay_order_id"]
    if not verify_razorpay_signature(server_order_id, razorpay_payment_id, razorpay_signature):
        raise HTTPException(400, "Invalid Razorpay payment signature.")

    if order_row["provisioning_status"] == "completed" and order_row["subscription_id"]:
        if order_row["razorpay_payment_id"] and order_row["razorpay_payment_id"] != razorpay_payment_id:
            raise HTTPException(409, "Order is already finalized with a different payment ID.")
        return {
            "status": order_row["status"],
            "provisioning_status": "completed",
            "already_processed": True,
            "order_id": order_row["id"],
            "razorpay_order_id": server_order_id,
            "razorpay_payment_id": order_row["razorpay_payment_id"] or razorpay_payment_id,
            "tenant_id": order_row["tenant_id"],
            "subscription_id": order_row["subscription_id"],
            "payment_mode": order_row["payment_mode"],
        }

    pending_res = _verify_captured_payment_with_razorpay(store, order_row, razorpay_payment_id)
    if pending_res is not None:
        return pending_res

    return finalize_paid_order(store, order_row, razorpay_payment_id)


def process_razorpay_webhook(store: Any, raw_body: bytes, signature: str, event_id_header: str = "") -> Dict[str, Any]:
    if not verify_webhook_signature(raw_body, signature):
        raise HTTPException(401, "Invalid Razorpay webhook signature.")
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception:
        raise HTTPException(400, "Invalid JSON webhook payload.")

    event_type = str(payload.get("event") or "").strip()
    event_id = (event_id_header or payload.get("id") or hashlib.sha256(raw_body).hexdigest()).strip()

    p_entity = ((payload.get("payload") or {}).get("payment") or {}).get("entity") or {}
    o_entity = ((payload.get("payload") or {}).get("order") or {}).get("entity") or {}
    r_entity = ((payload.get("payload") or {}).get("refund") or {}).get("entity") or {}
    rzp_order_id = str(p_entity.get("order_id") or o_entity.get("id") or "").strip()
    rzp_payment_id = str(p_entity.get("id") or r_entity.get("payment_id") or "").strip()

    with store._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute("SELECT id, status FROM payment_webhook_events WHERE event_id = ?", (event_id,)).fetchone()
        if existing and existing[1] == "processed":
            db.commit()
            return {"status": "duplicate", "deduplicated": True, "event_id": event_id}
        if existing:
            db.execute(
                "UPDATE payment_webhook_events SET status = 'processing', processed_at = ? WHERE event_id = ?",
                (time.time(), event_id),
            )
        else:
            db.execute(
                """
                INSERT INTO payment_webhook_events (id, event_id, event_type, razorpay_order_id, razorpay_payment_id, payment_mode, status, processed_at)
                VALUES (?, ?, ?, ?, ?, ?, 'processing', ?)
                """,
                (f"wh_{uuid.uuid4().hex[:16]}", event_id, event_type, rzp_order_id, rzp_payment_id, get_razorpay_mode(), time.time()),
            )
        db.commit()

    def _mark_webhook_status(status: str) -> None:
        with store._connect() as db:
            db.execute(
                "UPDATE payment_webhook_events SET status = ?, processed_at = ? WHERE event_id = ?",
                (status, time.time(), event_id),
            )
            db.commit()

    try:
        order_row = _load_order_by_rzp_id(store, rzp_order_id) if rzp_order_id else None
        if not order_row and rzp_payment_id:
            with store._connect() as db:
                row = db.execute(
                    "SELECT razorpay_order_id FROM payment_orders WHERE razorpay_payment_id = ?",
                    (rzp_payment_id,),
                ).fetchone()
            if row:
                order_row = _load_order_by_rzp_id(store, row[0])
        if not order_row:
            _mark_webhook_status("processed")
            return {"status": "ignored", "reason": "unknown_order", "event_id": event_id}

        if event_type in ("payment.captured", "order.paid"):
            entity_currency = str(p_entity.get("currency") or o_entity.get("currency") or "INR").upper()
            entity_amount = int(p_entity.get("amount") or o_entity.get("amount_paid") or 0)
            if entity_currency != "INR" or entity_amount != order_row["expected_amount_paise"]:
                _mark_webhook_status("processed")
                return {"status": "rejected", "reason": "amount_or_currency_mismatch", "event_id": event_id}
            target_payment_id = rzp_payment_id or order_row["razorpay_payment_id"]
            if not is_razorpay_enabled() and not order_row.get("private_grant_id"):
                _mark_webhook_status("failed")
                raise HTTPException(503, "Online Razorpay checkout is currently disabled.")
            pending_res = _verify_captured_payment_with_razorpay(store, order_row, target_payment_id)
            if pending_res is not None:
                _mark_webhook_status("processed")
                return {"status": "pending_verification", "event_type": event_type, "result": pending_res}
            res = finalize_paid_order(store, order_row, target_payment_id, flush_outbox=False)
            _mark_webhook_status("processed")
            return {"status": "processed", "event_type": event_type, "result": res}

        if event_type == "payment.failed":
            with store._connect() as db:
                db.execute(
                    """
                    UPDATE payment_orders
                    SET status = CASE WHEN status IN ('paid', 'partially_refunded', 'refunded') THEN status ELSE 'failed' END,
                        failure_reason = CASE WHEN status IN ('paid', 'partially_refunded', 'refunded') THEN failure_reason ELSE ? END,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (str(p_entity.get("error_description") or "payment.failed")[:240], time.time(), order_row["id"]),
                )
                db.commit()
            _mark_webhook_status("processed")
            return {"status": "processed", "event_type": event_type}

        if event_type == "refund.created":
            with store._connect() as db:
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    """
                    UPDATE payment_orders
                    SET failure_reason = CASE WHEN status IN ('paid', 'partially_refunded') THEN 'refund_pending' ELSE failure_reason END,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (time.time(), order_row["id"]),
                )
                db.commit()
            _mark_webhook_status("processed")
            return {"status": "processed", "event_type": event_type, "refund_status": "pending"}

        if event_type == "refund.failed":
            with store._connect() as db:
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    """
                    UPDATE payment_orders
                    SET failure_reason = CASE WHEN failure_reason = 'refund_pending' THEN '' ELSE failure_reason END,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (time.time(), order_row["id"]),
                )
                db.commit()
            _mark_webhook_status("processed")
            return {"status": "processed", "event_type": event_type, "refund_status": "failed"}

        if event_type == "refund.processed":
            from backend.app.core.email_outbox import enqueue_email
            from backend.app.core.email_templates import render_refund_confirmation_email
            from backend.app.core.subscriptions import format_ist_date

            cumulative_refunded = int(p_entity.get("amount_refunded") or 0)
            single_refund = int(r_entity.get("amount") or 0)
            refund_id = str(r_entity.get("id") or "").strip()
            now_ts = time.time()
            with store._connect() as db:
                db.execute("BEGIN IMMEDIATE")
                cur = db.execute(
                    """
                    SELECT expected_amount_paise, refunded_amount_paise, tenant_id, subscription_id,
                           owner_email, owner_name, business_name, currency, razorpay_payment_id
                    FROM payment_orders WHERE id = ?
                    """,
                    (order_row["id"],),
                ).fetchone()
                expected_amt = int(cur[0])
                prev_refunded = int(cur[1] or 0)
                if cumulative_refunded > 0:
                    new_refunded = max(prev_refunded, cumulative_refunded)
                elif single_refund > 0:
                    new_refunded = min(expected_amt, prev_refunded + single_refund)
                else:
                    new_refunded = expected_amt
                clamped_total_refunded = min(new_refunded, expected_amt)
                new_status = "refunded" if new_refunded >= expected_amt else "partially_refunded"
                db.execute(
                    """
                    UPDATE payment_orders
                    SET status = ?, refunded_amount_paise = ?,
                        failure_reason = CASE WHEN failure_reason = 'refund_pending' THEN '' ELSE failure_reason END,
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (new_status, clamped_total_refunded, now_ts, order_row["id"]),
                )
                sub_status_label = "Active"
                if new_status == "refunded" and cur[3]:
                    db.execute(
                        "UPDATE subscriptions SET payment_status = 'refunded', status = 'suspended', updated_at = ? WHERE id = ?",
                        (now_ts, cur[3]),
                    )
                    sub_status_label = "Suspended (Full Refund Processed)"
                elif cur[3]:
                    sub_row = db.execute("SELECT status FROM subscriptions WHERE id = ?", (cur[3],)).fetchone()
                    if sub_row and sub_row[0]:
                        sub_status_label = str(sub_row[0]).title()

                owner_email = (cur[4] or "").strip().lower()
                if owner_email:
                    auth_refund_ref = refund_id or f"{order_row['id']}-{clamped_total_refunded}"
                    event_refund_paise = single_refund if single_refund > 0 else clamped_total_refunded
                    is_full_refund = new_status == "refunded"
                    rf_subject, rf_text, rf_html = render_refund_confirmation_email(
                        customer_name=cur[5] or owner_email.split("@")[0].title(),
                        business_name=cur[6] or (cur[2] or "VAJRA Customer"),
                        payment_reference=cur[8] or order_row["razorpay_payment_id"] or order_row["razorpay_order_id"],
                        refund_reference=auth_refund_ref,
                        refund_amount_inr=round(event_refund_paise / 100.0, 2),
                        original_amount_inr=round(expected_amt / 100.0, 2),
                        currency=cur[7] or "INR",
                        refund_date=format_ist_date(now_ts),
                        is_full_refund=is_full_refund,
                        refund_status_label="Processed (Full Refund)" if is_full_refund else "Processed (Partial Refund)",
                        subscription_status_label=sub_status_label,
                    )
                    enqueue_email(
                        db,
                        idempotency_key=f"refund-confirmation:{auth_refund_ref}",
                        recipient_email=owner_email,
                        template_type="refund_confirmation",
                        subject=rf_subject,
                        body_text=rf_text,
                        body_html=rf_html,
                        tenant_id=cur[2],
                    )
                db.commit()
            _mark_webhook_status("processed")
            return {"status": "processed", "event_type": event_type, "refund_status": new_status, "refunded_amount_paise": clamped_total_refunded}

        _mark_webhook_status("processed")
        return {"status": "ignored", "event_type": event_type}
    except Exception:
        _mark_webhook_status("failed")
        raise
