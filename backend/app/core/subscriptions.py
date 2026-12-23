"""Commercial subscription lifecycle, calendar-aware expiry, and reminder scheduler."""

from __future__ import annotations

import calendar
import json
import time
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from backend.app.core.email_outbox import enqueue_email
from backend.app.core.email_templates import render_subscription_lifecycle_email

IST = ZoneInfo("Asia/Kolkata")

COMMERCIAL_PLANS: Dict[str, Dict[str, Any]] = {
    "starter": {
        "code": "starter",
        "name": "Starter Plan",
        "price_inr": 999,
        "period": "/year",
    },
    "growth": {
        "code": "growth",
        "name": "Growth Plan",
        "price_inr": 1699,
        "period": "/year",
    },
    "business-pro": {
        "code": "business-pro",
        "name": "Business Pro Plan",
        "price_inr": 2199,
        "period": "/year",
    },
}


def add_calendar_months(dt: datetime, months: int) -> datetime:
    month_idx = dt.month - 1 + months
    year = dt.year + month_idx // 12
    month = month_idx % 12 + 1
    day = min(dt.day, calendar.monthrange(year, month)[1])
    return dt.replace(year=year, month=month, day=day)


def calculate_subscription_dates(
    *,
    activated_at: Optional[float] = None,
    billing_cycle: str = "12_months",
    duration_days: Optional[int] = None,
) -> Dict[str, Any]:
    start_ts = activated_at if activated_at is not None else time.time()
    start_dt = datetime.fromtimestamp(start_ts, tz=IST)
    if billing_cycle == "6_months":
        end_dt = add_calendar_months(start_dt, 6)
        label = "6 Months"
    elif billing_cycle == "12_months":
        end_dt = add_calendar_months(start_dt, 12)
        label = "12 Months (Annual)"
    elif billing_cycle == "custom":
        days = int(duration_days or 0)
        if days < 1 or days > 3650:
            raise ValueError("Custom subscription duration_days must be between 1 and 3650.")
        end_dt = start_dt + timedelta(days=days)
        label = f"{days} Days (Custom)"
    else:
        raise ValueError(f"Unsupported billing_cycle '{billing_cycle}'.")

    expires_ts = end_dt.timestamp()
    return {
        "activated_at": start_ts,
        "expires_at": expires_ts,
        "renewal_due_at": expires_ts,
        "activation_date_str": start_dt.strftime("%d %b %Y (%Z)"),
        "expiry_date_str": end_dt.strftime("%d %b %Y (%Z)"),
        "duration_label": label,
    }


def format_ist_date(ts: Optional[float]) -> str:
    if not ts:
        return "N/A"
    return datetime.fromtimestamp(float(ts), tz=IST).strftime("%d %b %Y (%Z)")


def create_subscription_in_tx(
    db,
    *,
    tenant_id: str,
    plan_code: str = "starter",
    billing_cycle: str = "12_months",
    entitlements: List[str],
    payment_status: str = "paid",
    activated_at: Optional[float] = None,
    duration_days: Optional[int] = None,
    currency: str = "INR",
    discount_amount: float = 0.0,
    payment_reference: str = "",
    payment_provider: str = "manual",
    payment_mode: str = "live",
    razorpay_order_id: str = "",
    razorpay_payment_id: str = "",
) -> Dict[str, Any]:
    norm_plan = (plan_code or "starter").strip().lower()
    if norm_plan not in COMMERCIAL_PLANS:
        raise ValueError(f"Unsupported commercial plan '{plan_code}'.")
    if payment_status not in ("paid", "pending", "manual_confirmed"):
        raise ValueError(f"Invalid payment_status '{payment_status}'.")

    plan_price = float(COMMERCIAL_PLANS[norm_plan]["price_inr"])
    norm_currency = (currency or "INR").strip().upper() or "INR"
    disc = round(float(discount_amount or 0.0), 2)
    if disc < 0 or disc > plan_price:
        raise ValueError(f"Discount must be between 0 and {plan_price:.2f} {norm_currency}.")
    final_amount = round(plan_price - disc, 2)
    clean_ref = (payment_reference or "").strip()

    dates = calculate_subscription_dates(
        activated_at=activated_at,
        billing_cycle=billing_cycle,
        duration_days=duration_days,
    )
    is_confirmed = payment_status in ("paid", "manual_confirmed")
    sub_status = "active" if is_confirmed else "pending_payment"
    now = time.time()
    sub_id = f"sub_{uuid.uuid4().hex[:16]}"
    receipt_number = f"RCP-{datetime.fromtimestamp(now, tz=IST).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}" if is_confirmed else ""
    payment_date = now if is_confirmed else None

    sub_cols = {r[1] for r in db.execute("PRAGMA table_info(subscriptions)").fetchall()}
    has_pricing_cols = {"currency", "base_price", "discount_amount", "final_amount", "payment_reference", "receipt_number", "payment_date"}.issubset(sub_cols)
    has_provider_cols = {"payment_provider", "payment_mode", "razorpay_order_id", "razorpay_payment_id"}.issubset(sub_cols)

    if has_pricing_cols and has_provider_cols:
        db.execute(
            """
            INSERT INTO subscriptions (
                id, tenant_id, plan_code, billing_cycle, entitlements_json,
                status, payment_status, activated_at, expires_at, renewal_due_at,
                duration_days, currency, base_price, discount_amount, final_amount,
                payment_reference, receipt_number, payment_date,
                payment_provider, payment_mode, razorpay_order_id, razorpay_payment_id,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sub_id,
                tenant_id,
                norm_plan,
                billing_cycle,
                json.dumps(list(entitlements)),
                sub_status,
                payment_status,
                dates["activated_at"],
                dates["expires_at"],
                dates["renewal_due_at"],
                duration_days,
                norm_currency,
                plan_price,
                disc,
                final_amount,
                clean_ref,
                receipt_number,
                payment_date,
                (payment_provider or "manual").strip().lower(),
                (payment_mode or "live").strip().lower(),
                (razorpay_order_id or "").strip(),
                (razorpay_payment_id or "").strip(),
                now,
                now,
            ),
        )
    elif has_pricing_cols:
        db.execute(
            """
            INSERT INTO subscriptions (
                id, tenant_id, plan_code, billing_cycle, entitlements_json,
                status, payment_status, activated_at, expires_at, renewal_due_at,
                duration_days, currency, base_price, discount_amount, final_amount,
                payment_reference, receipt_number, payment_date, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sub_id,
                tenant_id,
                norm_plan,
                billing_cycle,
                json.dumps(list(entitlements)),
                sub_status,
                payment_status,
                dates["activated_at"],
                dates["expires_at"],
                dates["renewal_due_at"],
                duration_days,
                norm_currency,
                plan_price,
                disc,
                final_amount,
                clean_ref,
                receipt_number,
                payment_date,
                now,
                now,
            ),
        )
    else:
        db.execute(
            """
            INSERT INTO subscriptions (
                id, tenant_id, plan_code, billing_cycle, entitlements_json,
                status, payment_status, activated_at, expires_at, renewal_due_at,
                duration_days, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sub_id,
                tenant_id,
                norm_plan,
                billing_cycle,
                json.dumps(list(entitlements)),
                sub_status,
                payment_status,
                dates["activated_at"],
                dates["expires_at"],
                dates["renewal_due_at"],
                duration_days,
                now,
                now,
            ),
        )
    return {
        "id": sub_id,
        "tenant_id": tenant_id,
        "plan_code": norm_plan,
        "plan_name": COMMERCIAL_PLANS[norm_plan]["name"],
        "billing_cycle": billing_cycle,
        "duration_label": dates["duration_label"],
        "entitlements": list(entitlements),
        "status": sub_status,
        "payment_status": payment_status,
        "currency": norm_currency,
        "base_price": plan_price,
        "discount_amount": disc,
        "final_amount": final_amount,
        "payment_reference": clean_ref,
        "payment_provider": (payment_provider or "manual").strip().lower(),
        "payment_mode": (payment_mode or "live").strip().lower(),
        "razorpay_order_id": (razorpay_order_id or "").strip(),
        "razorpay_payment_id": (razorpay_payment_id or "").strip(),
        "receipt_number": receipt_number,
        "payment_date": payment_date,
        "payment_date_str": format_ist_date(payment_date) if payment_date else None,
        "activated_at": dates["activated_at"],
        "expires_at": dates["expires_at"],
        "renewal_due_at": dates["renewal_due_at"],
        "activation_date_str": dates["activation_date_str"],
        "expiry_date_str": dates["expiry_date_str"],
    }


def get_latest_subscription(store: Any, tenant_id: str) -> Optional[Dict[str, Any]]:
    with store._connect() as db:
        sub_cols = {r[1] for r in db.execute("PRAGMA table_info(subscriptions)").fetchall()}
        has_pricing_cols = {"currency", "base_price", "discount_amount", "final_amount", "payment_reference", "receipt_number", "payment_date"}.issubset(sub_cols)
        if has_pricing_cols:
            row = db.execute(
                """
                SELECT id, tenant_id, plan_code, billing_cycle, entitlements_json,
                       status, payment_status, activated_at, expires_at, renewal_due_at, duration_days,
                       currency, base_price, discount_amount, final_amount, payment_reference, receipt_number, payment_date
                FROM subscriptions
                WHERE tenant_id = ?
                ORDER BY created_at DESC LIMIT 1
                """,
                (tenant_id,),
            ).fetchone()
        else:
            row = db.execute(
                """
                SELECT id, tenant_id, plan_code, billing_cycle, entitlements_json,
                       status, payment_status, activated_at, expires_at, renewal_due_at, duration_days
                FROM subscriptions
                WHERE tenant_id = ?
                ORDER BY created_at DESC LIMIT 1
                """,
                (tenant_id,),
            ).fetchone()
    if not row:
        return None
    now = time.time()
    status = row[5]
    if status == "active" and row[8] <= now:
        status = "expired"
    plan_info = COMMERCIAL_PLANS.get(row[2], {"name": row[2], "price_inr": 0})
    remaining_days = max(0, int((row[8] - now) // 86400))
    currency = row[11] if len(row) > 11 and row[11] else "INR"
    base_price = float(row[12]) if len(row) > 12 and row[12] is not None else float(plan_info.get("price_inr", 0))
    discount_amount = float(row[13]) if len(row) > 13 and row[13] is not None else 0.0
    final_amount = float(row[14]) if len(row) > 14 and row[14] is not None else round(base_price - discount_amount, 2)
    payment_reference = row[15] if len(row) > 15 and row[15] else ""
    receipt_number = row[16] if len(row) > 16 and row[16] else ""
    payment_date = row[17] if len(row) > 17 else None
    return {
        "id": row[0],
        "tenant_id": row[1],
        "plan_code": row[2],
        "plan_name": plan_info["name"],
        "billing_cycle": row[3],
        "entitlements": json.loads(row[4] or "[]"),
        "status": status,
        "payment_status": row[6],
        "currency": currency,
        "base_price": base_price,
        "discount_amount": discount_amount,
        "final_amount": final_amount,
        "payment_reference": payment_reference,
        "receipt_number": receipt_number,
        "payment_date": payment_date,
        "payment_date_str": format_ist_date(payment_date) if payment_date else None,
        "activated_at": row[7],
        "expires_at": row[8],
        "renewal_due_at": row[9],
        "duration_days": row[10],
        "remaining_days": remaining_days,
        "activation_date_str": format_ist_date(row[7]),
        "expiry_date_str": format_ist_date(row[8]),
    }


def renew_or_upgrade_subscription(
    store: Any,
    *,
    tenant_id: str,
    plan_code: Optional[str] = None,
    billing_cycle: str = "12_months",
    entitlements: Optional[List[str]] = None,
    duration_days: Optional[int] = None,
    payment_status: str = "paid",
    action: str = "renewed",
    currency: str = "INR",
    discount_amount: float = 0.0,
    payment_reference: str = "",
    payment_provider: str = "manual",
    payment_mode: str = "live",
    razorpay_order_id: str = "",
    razorpay_payment_id: str = "",
) -> Dict[str, Any]:
    from backend.app.core.email_templates import render_payment_receipt_email

    current = get_latest_subscription(store, tenant_id)
    target_plan = (plan_code or (current["plan_code"] if current else "starter")).strip().lower()
    target_entitlements = entitlements or (current["entitlements"] if current else ["review_manager"])
    now = time.time()
    base_start = max(now, current["expires_at"]) if (current and current["status"] == "active" and action == "renewed") else now

    with store._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if current and current["status"] in ("active", "pending_payment"):
            db.execute(
                "UPDATE subscriptions SET status = 'superseded', updated_at = ? WHERE id = ?",
                (now, current["id"]),
            )
        sub = create_subscription_in_tx(
            db,
            tenant_id=tenant_id,
            plan_code=target_plan,
            billing_cycle=billing_cycle,
            entitlements=target_entitlements,
            payment_status=payment_status,
            activated_at=base_start,
            duration_days=duration_days,
            currency=currency,
            discount_amount=discount_amount,
            payment_reference=payment_reference,
            payment_provider=payment_provider,
            payment_mode=payment_mode,
            razorpay_order_id=razorpay_order_id,
            razorpay_payment_id=razorpay_payment_id,
        )
        db.execute(
            "UPDATE tenants SET entitlements_json = ?, updated_at = ? WHERE id = ?",
            (json.dumps(target_entitlements), now, tenant_id),
        )
        owner_row = db.execute(
            """
            SELECT u.id, u.email, u.display_name, t.business_name, t.slug
            FROM tenant_memberships m
            JOIN users u ON u.id = m.user_id
            JOIN tenants t ON t.id = m.tenant_id
            WHERE m.tenant_id = ? AND m.role = 'owner' AND u.is_active = 1
            LIMIT 1
            """,
            (tenant_id,),
        ).fetchone()
        if owner_row and sub["status"] == "active":
            from backend.app.core.email_urls import build_login_url

            owner_id, owner_email, owner_name, biz_name, slug_val = owner_row
            slug = slug_val or tenant_id
            login_url = build_login_url(slug)
            curr_exp_str = current["expiry_date_str"] if (current and action == "renewed") else None
            subj, txt, htm = render_subscription_lifecycle_email(
                notification_type=action,
                business_name=biz_name,
                plan_name=sub["plan_name"],
                activation_date=sub["activation_date_str"],
                expiry_date=sub["expiry_date_str"],
                login_url=login_url,
                payment_date=sub.get("payment_date_str"),
                current_expiry_date=curr_exp_str,
            )
            enqueue_email(
                db,
                idempotency_key=f"sub:{sub['id']}:{action}",
                recipient_email=owner_email,
                template_type=f"subscription_{action}",
                subject=subj,
                body_text=txt,
                body_html=htm,
                tenant_id=tenant_id,
                user_id=owner_id,
            )
            if sub.get("receipt_number"):
                label_map = {"review_manager": "Review Management System", "digital_card": "Digital Business Card"}
                r_subj, r_txt, r_htm = render_payment_receipt_email(
                    owner_name=owner_name or owner_email.split("@")[0].title(),
                    business_name=biz_name,
                    receipt_number=sub["receipt_number"],
                    payment_reference=sub.get("payment_reference", ""),
                    payment_status=sub["payment_status"],
                    payment_date=sub.get("payment_date_str") or sub["activation_date_str"],
                    purchased_products=[label_map.get(e, e) for e in target_entitlements],
                    plan_name=sub["plan_name"],
                    duration_label=sub["duration_label"],
                    activation_date=sub["activation_date_str"],
                    expiry_date=sub["expiry_date_str"],
                    currency=sub.get("currency", "INR"),
                    base_price=float(sub.get("base_price", 0.0)),
                    discount_amount=float(sub.get("discount_amount", 0.0)),
                    final_amount=float(sub.get("final_amount", 0.0)),
                    login_url=login_url,
                )
                enqueue_email(
                    db,
                    idempotency_key=f"receipt:{tenant_id}:{sub['id']}",
                    recipient_email=owner_email,
                    template_type="payment_receipt",
                    subject=r_subj,
                    body_text=r_txt,
                    body_html=r_htm,
                    tenant_id=tenant_id,
                    user_id=owner_id,
                    sensitive_redacted=False,
                )
        db.commit()
    return sub


def process_subscription_reminders(store: Any, now: Optional[float] = None) -> List[Dict[str, Any]]:
    """Checks active subscriptions for 30d/7d/1d reminders and expiry transitions idempotently."""
    cur_ts = now if now is not None else time.time()
    processed: List[Dict[str, Any]] = []
    with store._connect() as db:
        rows = db.execute(
            """
            SELECT s.id, s.tenant_id, s.plan_code, s.activated_at, s.expires_at, s.status,
                   t.business_name, t.slug, u.id, u.email
            FROM subscriptions s
            JOIN tenants t ON t.id = s.tenant_id
            LEFT JOIN tenant_memberships m ON m.tenant_id = s.tenant_id AND m.role = 'owner'
            LEFT JOIN users u ON u.id = m.user_id AND u.is_active = 1
            WHERE s.status = 'active' AND t.deleted_at IS NULL
            """
        ).fetchall()

        for sub_id, tenant_id, plan_code, act_ts, exp_ts, status, biz_name, slug, uid, email in rows:
            days_left = (exp_ts - cur_ts) / 86400.0
            notif_type: Optional[str] = None
            if days_left <= 0:
                notif_type = "expired"
                db.execute("UPDATE subscriptions SET status = 'expired', updated_at = ? WHERE id = ?", (cur_ts, sub_id))
            elif days_left <= 1:
                notif_type = "reminder_1d"
            elif days_left <= 7:
                notif_type = "reminder_7d"
            elif days_left <= 30:
                notif_type = "reminder_30d"

            if not notif_type or not email:
                continue

            idem_key = f"sub:{sub_id}:{notif_type}"
            exists = db.execute(
                "SELECT id FROM subscription_notifications WHERE idempotency_key = ?",
                (idem_key,),
            ).fetchone()
            if exists:
                continue

            from backend.app.core.email_urls import build_login_url

            plan_name = COMMERCIAL_PLANS.get(plan_code, {"name": plan_code})["name"]
            subj, txt, htm = render_subscription_lifecycle_email(
                notification_type=notif_type,
                business_name=biz_name,
                plan_name=plan_name,
                activation_date=format_ist_date(act_ts),
                expiry_date=format_ist_date(exp_ts),
                login_url=build_login_url(slug or tenant_id),
            )
            enqueue_email(
                db,
                idempotency_key=idem_key,
                recipient_email=email,
                template_type=f"subscription_{notif_type}",
                subject=subj,
                body_text=txt,
                body_html=htm,
                tenant_id=tenant_id,
                user_id=uid,
            )
            db.execute(
                """
                INSERT INTO subscription_notifications (id, subscription_id, tenant_id, notification_type, idempotency_key, sent_at, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (f"subn_{uuid.uuid4().hex[:14]}", sub_id, tenant_id, notif_type, idem_key, cur_ts, cur_ts),
            )
            processed.append({"subscription_id": sub_id, "tenant_id": tenant_id, "notification_type": notif_type})
        db.commit()
    return processed
