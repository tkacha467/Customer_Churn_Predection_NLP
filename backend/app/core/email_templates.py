"""Enterprise HTML + plain-text transactional email design system for VAJRA Techworks."""

from __future__ import annotations

import html
from datetime import datetime
from typing import Iterable, Optional, Sequence, Tuple

from backend.app.core.email_urls import is_test_environment
from backend.app.core.receipt_pdf import format_indian_amount

SENDER_NAME = "VAJRA Techworks"
SENDER_EMAIL = "vajra.techworks@gmail.com"
SUPPORT_EMAIL = "vajra.techworks@gmail.com"
OFFICIAL_WEBSITE = "https://vajra-tech.in"

# Official VAJRA brand palette (aligned with AdminDesignSystem / tokens.js & favicon.svg)
_EMERALD = "#174D3A"
_EMERALD_DARK = "#113B2C"
_GOLD = "#C6A66B"
_PURPLE = "#863BFF"
_IVORY = "#F5F3EC"
_CHARCOAL = "#26352D"
_MUTED = "#5A6B62"
_BORDER = "#E3E8E3"
_SOFT_SAGE = "#F1F5F2"

_TONES = {
    "success": {"bg": "#E8F5EE", "border": "#BFE4CE", "text": "#1D7A4D", "icon": "&#10003;"},
    "warning": {"bg": "#FEF7E6", "border": "#F9DF9C", "text": "#945B09", "icon": "&#9888;"},
    "critical": {"bg": "#FEECEB", "border": "#F7C6C3", "text": "#B42318", "icon": "&#9888;"},
    "info": {"bg": "#F1F5F2", "border": "#CBD6CD", "text": "#174D3A", "icon": "&#9432;"},
}


def _esc(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def _render_kv_table(rows: Sequence[Tuple[str, str]]) -> str:
    if not rows:
        return ""
    trs = []
    for idx, (label, val) in enumerate(rows):
        border_top = f"border-top:1px solid {_BORDER};" if idx > 0 else ""
        trs.append(
            f"""<tr>
              <td style="padding:10px 14px;{border_top}font-size:13px;color:{_MUTED};width:42%;vertical-align:top;">{_esc(label)}</td>
              <td style="padding:10px 14px;{border_top}font-size:13px;color:{_CHARCOAL};font-weight:600;word-break:break-word;vertical-align:top;">{val}</td>
            </tr>"""
        )
    return f"""<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#FAFBF9;border:1px solid {_BORDER};border-radius:10px;border-collapse:separate;overflow:hidden;margin:18px 0 22px;">
      {''.join(trs)}
    </table>"""


def _render_cta(label: str, url: str, color: str = _EMERALD) -> str:
    return f"""<table role="presentation" cellspacing="0" cellpadding="0" style="margin:22px 0 18px;">
      <tr>
        <td style="border-radius:8px;background:{color};">
          <a href="{_esc(url)}" target="_blank" style="display:inline-block;padding:13px 26px;font-size:14px;font-weight:600;color:#FFFFFF;text-decoration:none;border-radius:8px;letter-spacing:0.2px;">{_esc(label)}</a>
        </td>
      </tr>
    </table>"""


def _wrap_html(
    *,
    title: str,
    preheader: str,
    badge_label: str,
    tone: str,
    headline: str,
    body_html: str,
    logo_src: str = "cid:vajra-logo",
    is_test: Optional[bool] = None,
) -> str:
    t = _TONES.get(tone, _TONES["info"])
    show_test = is_test_environment() if is_test is None else bool(is_test)
    year = datetime.now().year
    test_banner = (
        f"""<tr>
          <td style="background:#FEF7E6;border-bottom:1px solid #F9DF9C;padding:9px 28px;text-align:center;font-size:11px;font-weight:700;letter-spacing:0.6px;color:#945B09;">
            TEST EMAIL &mdash; STAGING / QA ENVIRONMENT &mdash; NOT A REAL PAYMENT
          </td>
        </tr>"""
        if show_test
        else ""
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="color-scheme" content="light dark" />
  <meta name="supported-color-schemes" content="light dark" />
  <title>{_esc(title)}</title>
</head>
<body style="margin:0;padding:0;background:{_IVORY};font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:{_CHARCOAL};-webkit-font-smoothing:antialiased;">
  <div style="display:none;max-height:0;overflow:hidden;opacity:0;mso-hide:all;">{_esc(preheader)}</div>
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:{_IVORY};padding:28px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="620" cellspacing="0" cellpadding="0" style="max-width:620px;width:100%;background:#FFFFFF;border-radius:14px;border:1px solid {_BORDER};overflow:hidden;box-shadow:0 4px 16px rgba(23,77,58,0.06);">
          <!-- Top Purple Accent Hairline -->
          <tr><td style="background:{_PURPLE};height:3px;font-size:0;line-height:0;">&nbsp;</td></tr>
          <!-- Branded Emerald Header -->
          <tr>
            <td style="background:{_EMERALD};padding:22px 28px;border-bottom:2px solid {_GOLD};">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                <tr>
                  <td style="width:48px;vertical-align:middle;">
                    <img src="{_esc(logo_src)}" width="40" height="40" alt="VAJRA Techworks" style="display:block;border:0;border-radius:9px;outline:none;text-decoration:none;background:{_EMERALD_DARK};color:#FFFFFF;font-weight:700;font-size:16px;text-align:center;" />
                  </td>
                  <td style="vertical-align:middle;padding-left:10px;">
                    <div style="font-size:18px;font-weight:700;color:#FFFFFF;letter-spacing:0.3px;line-height:1.2;">VAJRA Techworks</div>
                    <div style="font-size:11.5px;color:#DCE5DD;margin-top:2px;line-height:1.3;">Enterprise Customer Experience &amp; Digital Presence</div>
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          {test_banner}
          <!-- Main Content -->
          <tr>
            <td style="padding:30px 28px 24px;">
              <div style="display:inline-block;padding:5px 12px;border-radius:999px;background:{t['bg']};border:1px solid {t['border']};color:{t['text']};font-size:11.5px;font-weight:700;letter-spacing:0.3px;margin-bottom:14px;">
                <span style="margin-right:4px;">{t['icon']}</span>{_esc(badge_label)}
              </div>
              <h1 style="margin:0 0 14px;font-size:22px;font-weight:700;color:{_CHARCOAL};line-height:1.25;">{_esc(headline)}</h1>
              {body_html}
            </td>
          </tr>
          <!-- Support Callout -->
          <tr>
            <td style="padding:0 28px 24px;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:{_SOFT_SAGE};border-radius:10px;border:1px solid {_BORDER};">
                <tr>
                  <td style="padding:14px 16px;font-size:12.5px;color:{_MUTED};line-height:1.55;">
                    Need assistance? Reply directly to this email or contact our team at
                    <a href="mailto:{SUPPORT_EMAIL}" style="color:{_EMERALD};font-weight:600;text-decoration:none;">{SUPPORT_EMAIL}</a>.
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          <!-- Branded Footer -->
          <tr>
            <td style="background:#FAFBF9;padding:18px 28px;border-top:1px solid {_BORDER};font-size:11.5px;color:#718078;line-height:1.6;">
              <div><strong style="color:{_CHARCOAL};">VAJRA Techworks</strong> &bull; <a href="{OFFICIAL_WEBSITE}" style="color:{_EMERALD};text-decoration:none;">{OFFICIAL_WEBSITE}</a></div>
              <div style="margin-top:4px;">&copy; {year} VAJRA Techworks. All rights reserved. This is an automated transactional notification.</div>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def render_welcome_email(
    *,
    owner_name: str,
    business_name: str,
    purchased_products: Iterable[str],
    plan_name: str,
    duration_label: str,
    activation_date: str,
    expiry_date: str,
    renewal_due_date: str,
    activation_status: str,
    activation_url: str,
    login_url: str,
    logo_src: str = "cid:vajra-logo",
    is_test: Optional[bool] = None,
) -> tuple[str, str, str]:
    subject = "Welcome to VAJRA — Your Business Subscription Is Ready"
    products_str = ", ".join(purchased_products) or "Review Management System"
    rows = [
        ("Business", _esc(business_name)),
        ("Assigned Products", _esc(products_str)),
        ("Subscription Plan", _esc(plan_name)),
        ("Duration", _esc(duration_label)),
        ("Start Date", _esc(activation_date)),
        ("Expiry Date", _esc(expiry_date)),
        ("Next Renewal Date", _esc(renewal_due_date)),
        ("Account Status", _esc(activation_status)),
    ]
    body_html = _wrap_html(
        title=subject,
        preheader=f"Activate your VAJRA account for {business_name} and access your dashboard.",
        badge_label="Account Ready",
        tone="success",
        headline=f"Welcome to VAJRA, {owner_name}",
        logo_src=logo_src,
        is_test=is_test,
        body_html=(
            f'<p style="margin:0 0 14px;font-size:14px;line-height:1.65;color:{_CHARCOAL};">'
            f'Your workspace for <strong>{_esc(business_name)}</strong> has been provisioned. '
            f'Activate your account below to set your password and sign in to your dashboard.</p>'
            + _render_kv_table(rows)
            + _render_cta("Activate Your Account", activation_url)
            + f'<p style="margin:0 0 10px;font-size:12.5px;color:{_MUTED};line-height:1.55;">'
              f'Permanent Client Login URL: <a href="{_esc(login_url)}" style="color:{_EMERALD};font-weight:600;word-break:break-all;">{_esc(login_url)}</a></p>'
              f'<p style="margin:0;font-size:12px;color:#718078;">For your security, this activation link is single-use and expires in 24 hours.</p>'
        ),
    )
    body_text = (
        f"Welcome to VAJRA, {owner_name}\n\n"
        f"Business: {business_name}\n"
        f"Assigned Products: {products_str}\n"
        f"Subscription Plan: {plan_name}\n"
        f"Duration: {duration_label}\n"
        f"Start Date: {activation_date}\n"
        f"Expiry Date: {expiry_date}\n"
        f"Next Renewal Date: {renewal_due_date}\n"
        f"Account Status: {activation_status}\n\n"
        f"Activate your account (valid 24 hours, single-use):\n{activation_url}\n\n"
        f"Permanent Client Login URL:\n{login_url}\n\n"
        f"Support: {SUPPORT_EMAIL} | {OFFICIAL_WEBSITE}\n"
    )
    return subject, body_text, body_html


def render_activation_email(
    *,
    owner_name: str,
    business_name: str,
    activation_url: str,
    login_url: str,
    logo_src: str = "cid:vajra-logo",
    is_test: Optional[bool] = None,
) -> tuple[str, str, str]:
    subject = "VAJRA — Activate Your Business Account"
    body_html = _wrap_html(
        title=subject,
        preheader=f"Your single-use activation link for {business_name} is ready.",
        badge_label="Action Required",
        tone="info",
        headline="Activate Your Business Account",
        logo_src=logo_src,
        is_test=is_test,
        body_html=(
            f'<p style="margin:0 0 14px;font-size:14px;line-height:1.65;color:{_CHARCOAL};">'
            f'Hello {_esc(owner_name)}, please use the secure button below to set your password and activate your '
            f'VAJRA account for <strong>{_esc(business_name)}</strong>.</p>'
            + _render_cta("Set Password & Activate", activation_url)
            + f'<p style="margin:0 0 8px;font-size:12.5px;color:{_MUTED};">Client Login URL: '
              f'<a href="{_esc(login_url)}" style="color:{_EMERALD};font-weight:600;word-break:break-all;">{_esc(login_url)}</a></p>'
              f'<p style="margin:0;font-size:12px;color:#718078;">This activation link expires in 24 hours and can only be used once.</p>'
        ),
    )
    body_text = (
        f"Hello {owner_name},\n\n"
        f"Activate your VAJRA account for {business_name}:\n{activation_url}\n\n"
        f"Client Login URL: {login_url}\n"
        f"This link expires in 24 hours and is single-use.\n"
        f"Support: {SUPPORT_EMAIL} | {OFFICIAL_WEBSITE}\n"
    )
    return subject, body_text, body_html


def render_payment_receipt_email(
    *,
    owner_name: str,
    business_name: str,
    receipt_number: str,
    payment_reference: str,
    payment_status: str,
    payment_date: str,
    purchased_products: Iterable[str],
    plan_name: str,
    duration_label: str,
    activation_date: str,
    expiry_date: str,
    currency: str,
    base_price: float,
    discount_amount: float,
    final_amount: float,
    login_url: str,
    current_expiry_date: Optional[str] = None,
    logo_src: str = "cid:vajra-logo",
    is_test: Optional[bool] = None,
) -> tuple[str, str, str]:
    subject = f"VAJRA — Payment Receipt {receipt_number} ({business_name})"
    products_str = ", ".join(purchased_products) or "Review Management System"
    ref_display = payment_reference or "Confirmed via Platform Admin"
    rows = [
        ("Receipt Number", f"<code>{_esc(receipt_number)}</code>"),
        ("Payment Date", _esc(payment_date)),
        ("Payment Status", _esc(payment_status.replace("_", " ").title())),
        ("Payment Reference", _esc(ref_display)),
        ("Purchased Products", _esc(products_str)),
        ("Subscription Plan", _esc(plan_name)),
        ("Duration", _esc(duration_label)),
    ]
    if current_expiry_date:
        rows.append(("Current Expiry Date", _esc(current_expiry_date)))
        rows.append(("Renewed Service Period", f"{_esc(activation_date)} &rarr; {_esc(expiry_date)}"))
    else:
        rows.append(("Service Period", f"{_esc(activation_date)} &rarr; {_esc(expiry_date)}"))
    rows.append(("Original Plan Price", _esc(format_indian_amount(base_price, currency))))
    if discount_amount and float(discount_amount) > 0:
        rows.append(("Discount", f"- {_esc(format_indian_amount(discount_amount, currency))}"))
    rows.append(
        ("Total Paid", f'<span style="color:{_EMERALD};font-size:15px;">{_esc(format_indian_amount(final_amount, currency))}</span>')
    )

    body_html = _wrap_html(
        title=subject,
        preheader=f"Payment receipt {receipt_number} for {format_indian_amount(final_amount, currency)} — PDF attached.",
        badge_label="Payment Confirmed",
        tone="success",
        headline=f"Payment Receipt — {receipt_number}",
        logo_src=logo_src,
        is_test=is_test,
        body_html=(
            f'<p style="margin:0 0 14px;font-size:14px;line-height:1.65;color:{_CHARCOAL};">'
            f'Hello {_esc(owner_name)}, we have confirmed your subscription payment for '
            f'<strong>{_esc(business_name)}</strong>. A formatted A4 PDF copy is attached to this email.</p>'
            + _render_kv_table(rows)
            + _render_cta("Open Client Dashboard", login_url)
            + '<p style="margin:0;font-size:12px;color:#718078;"><strong>Note:</strong> This is a payment receipt, not a GST tax invoice.</p>'
        ),
    )
    body_text = (
        f"VAJRA Payment Receipt (Not a GST Tax Invoice)\n"
        f"Receipt Number: {receipt_number}\n"
        f"Business: {business_name}\n"
        f"Payment Date: {payment_date}\n"
        f"Payment Status: {payment_status}\n"
        f"Payment Reference: {ref_display}\n"
        f"Products: {products_str}\n"
        f"Plan: {plan_name} ({duration_label})\n"
        f"Service Period: {activation_date} to {expiry_date}\n"
        f"Original Price: {format_indian_amount(base_price, currency)}\n"
        f"Discount: {format_indian_amount(discount_amount, currency)}\n"
        f"Total Paid: {format_indian_amount(final_amount, currency)}\n\n"
        f"Client Dashboard: {login_url}\nSupport: {SUPPORT_EMAIL}\n"
    )
    return subject, body_text, body_html


def render_tenant_otp_email(
    *,
    business_name: str,
    otp: str,
    ttl_minutes: int = 5,
    logo_src: str = "cid:vajra-logo",
    is_test: Optional[bool] = None,
) -> tuple[str, str, str]:
    subject = "VAJRA — Secure Password Recovery Request"
    body_html = _wrap_html(
        title=subject,
        preheader=f"Your 6-digit password recovery code expires in {ttl_minutes} minutes.",
        badge_label="Security Code",
        tone="warning",
        headline="Password Recovery Verification Code",
        logo_src=logo_src,
        is_test=is_test,
        body_html=(
            f'<p style="margin:0 0 16px;font-size:14px;line-height:1.65;color:{_CHARCOAL};">'
            f'We received a password recovery request for your business account at <strong>{_esc(business_name)}</strong>. '
            f'Use the six-digit verification code below to complete your reset:</p>'
            f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="margin:18px 0;">'
            f'<tr><td align="center" style="background:{_IVORY};border:1.5px solid {_GOLD};border-radius:10px;padding:20px;">'
            f'<div style="font-size:11px;color:{_MUTED};text-transform:uppercase;letter-spacing:1.2px;font-weight:700;">Verification Code</div>'
            f'<div style="font-size:32px;font-weight:700;letter-spacing:8px;color:{_EMERALD};margin-top:6px;font-family:monospace;">{_esc(otp)}</div>'
            f'</td></tr></table>'
            f'<p style="margin:0 0 8px;font-size:13px;color:{_CHARCOAL};">This code expires in <strong>{ttl_minutes} minutes</strong>. Never share this code with anyone, including VAJRA staff.</p>'
            f'<p style="margin:0;font-size:12px;color:#718078;">If you did not request this recovery, you can safely ignore this email.</p>'
        ),
    )
    body_text = (
        f"Secure Password Recovery Request for {business_name}\n\n"
        f"Your six-digit verification code is: {otp}\n"
        f"This code expires in {ttl_minutes} minutes.\n"
        f"Never share this OTP with anyone.\n"
        f"Support: {SUPPORT_EMAIL}\n"
    )
    return subject, body_text, body_html


def render_security_confirmation_email(
    *,
    title: str,
    business_name: str,
    detail: str,
    logo_src: str = "cid:vajra-logo",
    is_test: Optional[bool] = None,
) -> tuple[str, str, str]:
    subject = f"VAJRA — {title}"
    body_html = _wrap_html(
        title=subject,
        preheader=detail[:120],
        badge_label="Security Alert",
        tone="info",
        headline=title,
        logo_src=logo_src,
        is_test=is_test,
        body_html=(
            _render_kv_table([("Business Account", _esc(business_name))])
            + f'<p style="margin:0 0 12px;font-size:14px;line-height:1.65;color:{_CHARCOAL};">{_esc(detail)}</p>'
              f'<p style="margin:0;font-size:12px;color:#718078;">If you did not authorize this action, please contact us immediately at '
              f'<a href="mailto:{SUPPORT_EMAIL}" style="color:{_EMERALD};font-weight:600;">{SUPPORT_EMAIL}</a>.</p>'
        ),
    )
    body_text = f"{title}\nBusiness: {business_name}\n\n{detail}\n\nSupport: {SUPPORT_EMAIL}\n"
    return subject, body_text, body_html


def render_email_change_verification(
    *,
    business_name: str,
    verify_url: str,
    logo_src: str = "cid:vajra-logo",
    is_test: Optional[bool] = None,
) -> tuple[str, str, str]:
    subject = "VAJRA — Verify Your New Registered Email Address"
    body_html = _wrap_html(
        title=subject,
        preheader=f"Confirm the new owner email address for {business_name}.",
        badge_label="Verify Email",
        tone="warning",
        headline="Verify Your New Email Address",
        logo_src=logo_src,
        is_test=is_test,
        body_html=(
            f'<p style="margin:0 0 14px;font-size:14px;line-height:1.65;color:{_CHARCOAL};">'
            f'A request was made to update the registered owner email for <strong>{_esc(business_name)}</strong> '
            f'to this address. Click below to confirm this change.</p>'
            + _render_cta("Verify Email Change", verify_url)
            + '<p style="margin:0;font-size:12px;color:#718078;">This verification link expires in 24 hours and is single-use.</p>'
        ),
    )
    body_text = f"Verify new registered email for {business_name}:\n{verify_url}\n\nExpires in 24 hours.\n"
    return subject, body_text, body_html


def render_subscription_lifecycle_email(
    *,
    notification_type: str,
    business_name: str,
    plan_name: str,
    activation_date: str,
    expiry_date: str,
    login_url: str,
    payment_date: Optional[str] = None,
    current_expiry_date: Optional[str] = None,
    logo_src: str = "cid:vajra-logo",
    is_test: Optional[bool] = None,
) -> tuple[str, str, str]:
    meta = {
        "activation": ("Subscription Activated", "Active", "success"),
        "reminder_30d": ("Subscription Renewal Reminder (30 Days Left)", "Renewal Soon", "warning"),
        "reminder_7d": ("Subscription Renewal Reminder (7 Days Left)", "Renewal Soon", "warning"),
        "reminder_1d": ("Subscription Renewal Reminder (1 Day Left)", "Urgent Renewal", "critical"),
        "expired": ("Subscription Expired", "Expired", "critical"),
        "renewed": ("Subscription Renewed", "Renewed", "success"),
        "upgraded": ("Subscription Plan Upgraded", "Upgraded", "success"),
        "downgraded": ("Subscription Plan Downgraded", "Plan Updated", "info"),
        "suspended": ("Business Account Suspended", "Suspended", "critical"),
        "restored": ("Business Account Restored", "Restored", "info"),
        "removed": ("Business Account Removed", "Removed", "critical"),
    }
    title, badge, tone = meta.get(notification_type, ("Subscription Update", "Update", "info"))
    subject = f"VAJRA — {title} ({business_name})"

    rows = [("Business Account", _esc(business_name)), ("Subscription Plan", _esc(plan_name))]
    if payment_date:
        rows.append(("Payment Date", _esc(payment_date)))
    if current_expiry_date and notification_type == "renewed":
        rows.append(("Current Subscription Expiry", _esc(current_expiry_date)))
        rows.append(("Renewed Service Period", f"{_esc(activation_date)} &rarr; {_esc(expiry_date)}"))
        rows.append(("Next Renewal Date", _esc(expiry_date)))
    else:
        rows.append(("Start Date", _esc(activation_date)))
        rows.append(("Expiry Date", _esc(expiry_date)))

    body_html = _wrap_html(
        title=subject,
        preheader=f"{title} for {business_name}.",
        badge_label=badge,
        tone=tone,
        headline=title,
        logo_src=logo_src,
        is_test=is_test,
        body_html=(
            f'<p style="margin:0 0 14px;font-size:14px;line-height:1.65;color:{_CHARCOAL};">'
            f'Here is the latest subscription summary for <strong>{_esc(business_name)}</strong>:</p>'
            + _render_kv_table(rows)
            + _render_cta("Manage Account", login_url)
        ),
    )
    body_text = (
        f"{title} — {business_name}\n"
        f"Plan: {plan_name}\n"
        f"Service Period: {activation_date} to {expiry_date}\n\n"
        f"Client Login: {login_url}\nSupport: {SUPPORT_EMAIL}\n"
    )
    return subject, body_text, body_html


def render_entitlement_change_email(
    *,
    business_name: str,
    previous_products: Iterable[str],
    new_products: Iterable[str],
    login_url: str,
    logo_src: str = "cid:vajra-logo",
    is_test: Optional[bool] = None,
) -> tuple[str, str, str]:
    prev_str = ", ".join(previous_products) or "None"
    new_str = ", ".join(new_products) or "None"
    subject = f"VAJRA — Product Access Updated ({business_name})"
    body_html = _wrap_html(
        title=subject,
        preheader=f"Authorized VAJRA modules updated for {business_name}.",
        badge_label="Access Updated",
        tone="info",
        headline="Product Access Updated",
        logo_src=logo_src,
        is_test=is_test,
        body_html=(
            f'<p style="margin:0 0 14px;font-size:14px;line-height:1.65;color:{_CHARCOAL};">'
            f'The authorized product modules for <strong>{_esc(business_name)}</strong> have been updated.</p>'
            + _render_kv_table([
                ("Previous Access", _esc(prev_str)),
                ("Current Access", _esc(new_str)),
            ])
            + _render_cta("Open Dashboard", login_url)
        ),
    )
    body_text = (
        f"Product Access Updated — {business_name}\n"
        f"Previous Access: {prev_str}\n"
        f"Current Access: {new_str}\n\n"
        f"Client Dashboard: {login_url}\nSupport: {SUPPORT_EMAIL}\n"
    )
    return subject, body_text, body_html


def render_account_status_email(
    *,
    business_name: str,
    event_status: str,
    login_url: str,
    logo_src: str = "cid:vajra-logo",
    is_test: Optional[bool] = None,
) -> tuple[str, str, str]:
    status_meta = {
        "suspended": (
            "Business Account Suspended",
            "Suspended",
            "critical",
            "Your VAJRA business account has been temporarily suspended. Owner logins and public links are paused until reactivated.",
        ),
        "restored": (
            "Business Account Restored",
            "Restored",
            "info",
            "Your VAJRA business account has been restored in suspended status. Contact VAJRA Support when you are ready for reactivation.",
        ),
        "reactivated": (
            "Business Account Reactivated",
            "Active Again",
            "success",
            "Your VAJRA business account is active again. Your Owner Portal and authorized public links are now accessible.",
        ),
        "removed": (
            "Business Account Removed",
            "Removed",
            "critical",
            "Your VAJRA business account has been removed from active operations. Historical records are preserved safely for audit and potential restoration.",
        ),
    }
    title, badge, tone, detail = status_meta.get(
        event_status,
        ("Account Status Updated", "Update", "info", f"Your VAJRA business account status is now '{event_status}'."),
    )
    subject = f"VAJRA — {title} ({business_name})"
    body_html = _wrap_html(
        title=subject,
        preheader=detail[:120],
        badge_label=badge,
        tone=tone,
        headline=title,
        logo_src=logo_src,
        is_test=is_test,
        body_html=(
            _render_kv_table([("Business Account", _esc(business_name))])
            + f'<p style="margin:0 0 14px;font-size:14px;line-height:1.65;color:{_CHARCOAL};">{_esc(detail)}</p>'
            + _render_cta("Open Client Portal", login_url, color=_EMERALD if tone != "critical" else "#B42318")
        ),
    )
    body_text = (
        f"{title} — {business_name}\n\n"
        f"{detail}\n\n"
        f"Client Portal: {login_url}\nSupport: {SUPPORT_EMAIL}\n"
    )
    return subject, body_text, body_html
