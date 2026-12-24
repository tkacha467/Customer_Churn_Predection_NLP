"""VAJRA Techworks — Minimalist SaaS Transactional Email Design System (V2).

Design principles:
- Predominantly pure white (#FFFFFF) on a soft neutral canvas (#F6F6F4).
- Clean typographic hierarchy, hairline rules (#E8E8E4), generous whitespace.
- Restrained Deep Emerald (#174D3A) primary CTA with subtle gold/purple brand nods.
- Zero emojis, zero heavy dark header slabs, zero colored card clutter.
- Email-client safe HTML tables + inline CSS + progressive dark-mode & mobile media queries.
"""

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

_CANVAS = "#F6F6F4"
_SURFACE = "#FFFFFF"
_INK = "#181A18"
_BODY = "#4A4F4A"
_MUTED = "#737873"
_RULE = "#E8E8E4"
_EMERALD = "#174D3A"
_GOLD = "#B89758"

_EYEBROW_COLOR = {
    "success": "#174D3A",
    "warning": "#8A5A14",
    "critical": "#A1261E",
    "info": "#5C635C",
}


def _esc(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def _ledger(rows: Sequence[Tuple[str, str]]) -> str:
    if not rows:
        return ""
    trs = []
    for idx, (label, val) in enumerate(rows):
        top = f"border-top:1px solid {_RULE};" if idx > 0 else f"border-top:1px solid {_INK};"
        bottom = f"border-bottom:1px solid {_RULE};" if idx == len(rows) - 1 else ""
        trs.append(
            f'<tr>'
            f'<td style="padding:11px 0;{top}{bottom}font-size:13px;color:{_MUTED};vertical-align:top;width:44%;padding-right:12px;">{_esc(label)}</td>'
            f'<td align="right" style="padding:11px 0;{top}{bottom}font-size:13px;color:{_INK};font-weight:500;vertical-align:top;word-break:break-word;font-variant-numeric:tabular-nums;">{val}</td>'
            f'</tr>'
        )
    return (
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" '
        'style="border-collapse:collapse;margin:22px 0 26px;">'
        + "".join(trs)
        + "</table>"
    )


def _cta(label: str, url: str, color: str = _EMERALD, fallback_url: Optional[str] = None) -> str:
    fallback = ""
    if fallback_url:
        fallback = (
            f'<p style="margin:12px 0 0;font-size:12px;line-height:1.5;color:{_MUTED};word-break:break-all;">'
            f'Or open this link directly: <a href="{_esc(fallback_url)}" style="color:{_EMERALD};text-decoration:underline;">{_esc(fallback_url)}</a></p>'
        )
    return (
        '<table role="presentation" cellspacing="0" cellpadding="0" style="margin:24px 0 8px;">'
        '<tr><td style="border-radius:6px;background:' + color + ';">'
        f'<a href="{_esc(url)}" target="_blank" style="display:inline-block;padding:12px 24px;font-size:14px;'
        f'font-weight:600;color:#FFFFFF;text-decoration:none;border-radius:6px;letter-spacing:0.1px;">{_esc(label)}</a>'
        '</td></tr></table>'
        + fallback
    )


def _wrap_html(
    *,
    title: str,
    preheader: str,
    eyebrow: str,
    tone: str,
    headline: str,
    body_html: str,
    logo_src: str = "cid:vajra-logo",
    is_test: Optional[bool] = None,
) -> str:
    eyebrow_ink = _EYEBROW_COLOR.get(tone, _EYEBROW_COLOR["info"])
    show_test = is_test_environment() if is_test is None else bool(is_test)
    year = datetime.now().year
    test_strip = (
        '<tr><td style="padding:8px 36px;background:#FDF8EE;border-bottom:1px solid #EFE0BE;'
        'font-size:10.5px;font-weight:600;letter-spacing:0.08em;text-transform:uppercase;'
        'color:#8A5A14;text-align:center;">'
        'Staging Test &mdash; Not a Real Payment'
        '</td></tr>'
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
  <style>
    @media only screen and (max-width: 600px) {{
      .vj-outer {{ padding: 16px 8px !important; }}
      .vj-pad {{ padding-left: 22px !important; padding-right: 22px !important; }}
      .vj-h1 {{ font-size: 21px !important; }}
    }}
    @media (prefers-color-scheme: dark) {{
      body, .vj-bg {{ background: #121413 !important; }}
      .vj-card {{ background: #1A1D1B !important; border-color: #2B302C !important; }}
      .vj-ink {{ color: #F1F2F0 !important; }}
      .vj-body {{ color: #C2C7C2 !important; }}
      .vj-muted {{ color: #8E958F !important; }}
    }}
  </style>
</head>
<body class="vj-bg" style="margin:0;padding:0;background:{_CANVAS};font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:{_INK};-webkit-font-smoothing:antialiased;">
  <div style="display:none;max-height:0;overflow:hidden;opacity:0;mso-hide:all;">{_esc(preheader)}</div>
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" class="vj-outer vj-bg" style="background:{_CANVAS};padding:36px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="600" cellspacing="0" cellpadding="0" class="vj-card" style="max-width:600px;width:100%;background:{_SURFACE};border:1px solid {_RULE};border-radius:10px;overflow:hidden;">
          {test_strip}
          <!-- Minimal Header -->
          <tr>
            <td class="vj-pad" style="padding:26px 36px 20px;border-bottom:1px solid {_RULE};">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0">
                <tr>
                  <td style="width:34px;vertical-align:middle;">
                    <img src="{_esc(logo_src)}" width="30" height="30" alt="VAJRA Techworks" style="display:block;border:0;border-radius:7px;outline:none;text-decoration:none;" />
                  </td>
                  <td style="vertical-align:middle;padding-left:10px;">
                    <span class="vj-ink" style="font-size:15px;font-weight:700;letter-spacing:-0.01em;color:{_INK};">VAJRA Techworks</span>
                  </td>
                  <td align="right" style="vertical-align:middle;">
                    <span style="display:inline-block;width:28px;height:2px;background:{_GOLD};vertical-align:middle;"></span>
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          <!-- Body -->
          <tr>
            <td class="vj-pad" style="padding:32px 36px 28px;">
              <div style="font-size:11px;font-weight:600;letter-spacing:0.08em;text-transform:uppercase;color:{eyebrow_ink};margin-bottom:10px;">{_esc(eyebrow)}</div>
              <h1 class="vj-h1 vj-ink" style="margin:0 0 16px;font-size:24px;font-weight:650;letter-spacing:-0.02em;line-height:1.25;color:{_INK};">{_esc(headline)}</h1>
              {body_html}
            </td>
          </tr>
          <!-- Footer -->
          <tr>
            <td class="vj-pad" style="padding:20px 36px 26px;border-top:1px solid {_RULE};">
              <p class="vj-muted" style="margin:0 0 6px;font-size:12px;line-height:1.55;color:{_MUTED};">
                Questions? Contact <a href="mailto:{SUPPORT_EMAIL}" style="color:{_EMERALD};text-decoration:none;font-weight:500;">{SUPPORT_EMAIL}</a>
                &nbsp;&middot;&nbsp;
                <a href="{OFFICIAL_WEBSITE}" style="color:{_EMERALD};text-decoration:none;font-weight:500;">vajra-tech.in</a>
              </p>
              <p class="vj-muted" style="margin:0;font-size:11.5px;line-height:1.5;color:{_MUTED};">
                &copy; {year} VAJRA Techworks &middot; Automated transactional email
              </p>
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
        ("Products", _esc(products_str)),
        ("Plan", _esc(plan_name)),
        ("Duration", _esc(duration_label)),
        ("Start Date", _esc(activation_date)),
        ("Expiry Date", _esc(expiry_date)),
        ("Next Renewal", _esc(renewal_due_date)),
        ("Status", _esc(activation_status)),
    ]
    body_html = _wrap_html(
        title=subject,
        preheader=f"Activate your account for {business_name}.",
        eyebrow="Account Ready",
        tone="success",
        headline=f"Welcome, {owner_name}",
        logo_src=logo_src,
        is_test=is_test,
        body_html=(
            f'<p class="vj-body" style="margin:0 0 6px;font-size:15px;line-height:1.65;color:{_BODY};">'
            f'Your workspace for <strong class="vj-ink" style="color:{_INK};">{_esc(business_name)}</strong> is ready. '
            f'Set your password below to activate your account and access your dashboard.</p>'
            + _ledger(rows)
            + _cta("Activate account", activation_url, fallback_url=activation_url)
            + f'<p class="vj-muted" style="margin:14px 0 0;font-size:12px;line-height:1.55;color:{_MUTED};">'
              f'After activating your account, sign in anytime at <a href="{_esc(login_url)}" style="color:{_EMERALD};text-decoration:underline;">{_esc(login_url)}</a>.</p>'
            + f'<p class="vj-muted" style="margin:8px 0 0;font-size:12px;line-height:1.55;color:{_MUTED};">'
              f'This activation link is single-use and expires in 24 hours.</p>'
        ),
    )
    body_text = (
        f"Welcome to VAJRA, {owner_name}\n\n"
        f"Business: {business_name}\n"
        f"Products: {products_str}\n"
        f"Plan: {plan_name}\n"
        f"Duration: {duration_label}\n"
        f"Start Date: {activation_date}\n"
        f"Expiry Date: {expiry_date}\n"
        f"Next Renewal: {renewal_due_date}\n"
        f"Status: {activation_status}\n\n"
        f"Activate account (single-use, expires in 24h):\n{activation_url}\n\n"
        f"Client Login URL:\n{login_url}\n\n"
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
        preheader=f"Set your password to activate {business_name}.",
        eyebrow="Action Required",
        tone="info",
        headline="Activate your account",
        logo_src=logo_src,
        is_test=is_test,
        body_html=(
            f'<p class="vj-body" style="margin:0 0 8px;font-size:15px;line-height:1.65;color:{_BODY};">'
            f'Hello {_esc(owner_name)}, use the link below to set your password and activate your account for '
            f'<strong class="vj-ink" style="color:{_INK};">{_esc(business_name)}</strong>.</p>'
            + _cta("Set password & activate", activation_url, fallback_url=activation_url)
            + f'<p class="vj-muted" style="margin:14px 0 0;font-size:12px;color:{_MUTED};">'
              f'After activation, sign in at <a href="{_esc(login_url)}" style="color:{_EMERALD};text-decoration:underline;">{_esc(login_url)}</a>. '
              f'This link expires in 24 hours and can only be used once.</p>'
        ),
    )
    body_text = (
        f"Hello {owner_name},\n\n"
        f"Activate your account for {business_name}:\n{activation_url}\n\n"
        f"Client Login URL: {login_url}\n"
        f"Expires in 24 hours (single-use).\nSupport: {SUPPORT_EMAIL}\n"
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
    rows: list[Tuple[str, str]] = [
        ("Receipt Number", _esc(receipt_number)),
        ("Payment Date", _esc(payment_date)),
        ("Payment Reference", _esc(ref_display)),
        ("Products", _esc(products_str)),
        ("Plan", _esc(f"{plan_name} · {duration_label}")),
    ]
    if current_expiry_date:
        rows.append(("Current Expiry", _esc(current_expiry_date)))
        rows.append(("Renewed Period", f"{_esc(activation_date)} &rarr; {_esc(expiry_date)}"))
    else:
        rows.append(("Service Period", f"{_esc(activation_date)} &rarr; {_esc(expiry_date)}"))
    rows.append(("Plan Price", _esc(format_indian_amount(base_price, currency))))
    if discount_amount and float(discount_amount) > 0:
        rows.append(("Discount", f"- {_esc(format_indian_amount(discount_amount, currency))}"))
    rows.append((
        "Total Paid",
        f'<strong style="font-size:15px;color:{_EMERALD};">{_esc(format_indian_amount(final_amount, currency))}</strong>',
    ))

    body_html = _wrap_html(
        title=subject,
        preheader=f"Payment of {format_indian_amount(final_amount, currency)} confirmed. PDF receipt attached.",
        eyebrow="Payment Confirmed",
        tone="success",
        headline=f"Receipt {receipt_number}",
        logo_src=logo_src,
        is_test=is_test,
        body_html=(
            f'<p class="vj-body" style="margin:0 0 6px;font-size:15px;line-height:1.65;color:{_BODY};">'
            f'Thank you, {_esc(owner_name)}. Your payment for <strong class="vj-ink" style="color:{_INK};">{_esc(business_name)}</strong> '
            f'has been confirmed. A PDF copy is attached for your records.</p>'
            + _ledger(rows)
            + _cta("Open dashboard", login_url)
            + f'<p class="vj-muted" style="margin:18px 0 0;font-size:12px;color:{_MUTED};">'
              f'This is a payment receipt, not a GST tax invoice.</p>'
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
        f"Plan Price: {format_indian_amount(base_price, currency)}\n"
        f"Discount: {format_indian_amount(discount_amount, currency)}\n"
        f"Total Paid: {format_indian_amount(final_amount, currency)}\n\n"
        f"Dashboard: {login_url}\nSupport: {SUPPORT_EMAIL}\n"
    )
    return subject, body_text, body_html


def render_checkout_otp_email(
    *,
    otp: str,
    ttl_minutes: int = 10,
    recipient_email: str = "",
    logo_src: str = "cid:vajra-logo",
    is_test: Optional[bool] = None,
) -> tuple[str, str, str]:
    """Render branded checkout email-verification OTP message with plain-text fallback."""
    subject = "VAJRA Techworks — Verify your email to continue checkout"
    recipient_note = (
        f' for <strong class="vj-ink" style="color:{_INK};">{_esc(recipient_email)}</strong>'
        if recipient_email
        else ""
    )
    body_html = _wrap_html(
        title=subject,
        preheader=f"Your VAJRA Techworks checkout verification code expires in {ttl_minutes} minutes.",
        eyebrow="Checkout Verification",
        tone="success",
        headline="Verify your email to continue checkout",
        logo_src=logo_src,
        is_test=is_test,
        body_html=(
            f'<p class="vj-body" style="margin:0 0 18px;font-size:15px;line-height:1.65;color:{_BODY};">'
            f'Enter the six-digit verification code below{recipient_note} to confirm your email address and continue your VAJRA AI subscription checkout:</p>'
            f'<div role="region" aria-label="Checkout verification code" '
            f'style="background:{_CANVAS};border:1px solid {_RULE};border-top:2px solid {_EMERALD};border-radius:8px;padding:22px 16px;text-align:center;margin:10px 0 22px;">'
            f'<div style="font-size:11px;font-weight:600;letter-spacing:0.08em;text-transform:uppercase;color:{_MUTED};margin-bottom:8px;">One-Time Verification Code</div>'
            f'<span class="vj-ink" style="font-size:34px;font-weight:700;letter-spacing:0.28em;font-family:\'SFMono-Regular\',Consolas,monospace;color:{_EMERALD};font-variant-numeric:tabular-nums;">{_esc(otp)}</span>'
            f'</div>'
            f'<p class="vj-body" style="margin:0 0 10px;font-size:13.5px;line-height:1.6;color:{_BODY};">'
            f'This code expires in <strong>{int(ttl_minutes)} minutes</strong>. For your security, never share this code with anyone — VAJRA Techworks staff will never ask for your verification code.</p>'
            f'<p class="vj-muted" style="margin:0;font-size:12px;line-height:1.55;color:{_MUTED};">'
            f'If you did not initiate checkout on vajra-tech.in, you can safely ignore this email.</p>'
        ),
    )
    body_text = (
        f"VAJRA Techworks — Checkout Email Verification\n\n"
        f"Your six-digit verification code is: {otp}\n\n"
        f"This code expires in {int(ttl_minutes)} minutes.\n"
        f"For your security, never share this code with anyone.\n"
        f"If you did not initiate checkout, you can safely ignore this email.\n\n"
        f"Support: {SUPPORT_EMAIL}\n"
        f"Website: {OFFICIAL_WEBSITE}\n"
    )
    return subject, body_text, body_html


def render_refund_confirmation_email(
    *,
    customer_name: str,
    business_name: str,
    payment_reference: str,
    refund_reference: str,
    refund_amount_inr: float,
    original_amount_inr: float,
    currency: str = "INR",
    refund_date: str,
    is_full_refund: bool,
    refund_status_label: str,
    subscription_status_label: str,
    logo_src: str = "cid:vajra-logo",
    is_test: Optional[bool] = None,
) -> tuple[str, str, str]:
    """Render branded refund confirmation email without claiming bank credit is already complete."""
    refund_type = "Full Refund" if is_full_refund else "Partial Refund"
    subject = f"VAJRA Techworks — {refund_type} Processed ({business_name})"
    refund_amt_str = f"{_esc(currency)} {format_indian_amount(refund_amount_inr)}"
    orig_amt_str = f"{_esc(currency)} {format_indian_amount(original_amount_inr)}"
    rows = [
        ("Customer", _esc(customer_name)),
        ("Business", _esc(business_name)),
        ("Refund Type", _esc(refund_type)),
        ("Refund Status", _esc(refund_status_label)),
        ("Refund Reference", _esc(refund_reference)),
        ("Original Payment Ref", _esc(payment_reference)),
        ("Refund Amount", f"<strong>{refund_amt_str}</strong>"),
        ("Original Payment Amount", orig_amt_str),
        ("Refund Processed Date", _esc(refund_date)),
        ("Subscription Status", _esc(subscription_status_label)),
    ]
    body_html = _wrap_html(
        title=subject,
        preheader=f"{refund_type} of {currency} {format_indian_amount(refund_amount_inr)} processed for {business_name}.",
        eyebrow=f"Billing & Refund Notice · {refund_type}",
        tone="info" if not is_full_refund else "warning",
        headline=f"{refund_type} processed",
        logo_src=logo_src,
        is_test=is_test,
        body_html=(
            f'<p class="vj-body" style="margin:0 0 8px;font-size:15px;line-height:1.65;color:{_BODY};">'
            f'Hello <strong class="vj-ink" style="color:{_INK};">{_esc(customer_name)}</strong>, a {refund_type.lower()} for '
            f'<strong class="vj-ink" style="color:{_INK};">{_esc(business_name)}</strong> has been processed via Razorpay.</p>'
            + _ledger(rows)
            + f'<p class="vj-body" style="margin:0 0 10px;font-size:13.5px;line-height:1.6;color:{_BODY};">'
              f'Please note that bank and payment network settlement timelines vary; it typically takes '
              f'<strong>5 to 10 business days</strong> for the refunded amount to reflect in your bank account or original payment method.</p>'
              f'<p class="vj-muted" style="margin:0;font-size:12px;line-height:1.55;color:{_MUTED};">'
              f'Your historical payment records remain preserved. For billing questions, contact {SUPPORT_EMAIL}.</p>'
        ),
    )
    body_text = (
        f"VAJRA Techworks — {refund_type} Processed\n\n"
        f"Customer: {customer_name}\n"
        f"Business: {business_name}\n"
        f"Refund Type: {refund_type}\n"
        f"Refund Status: {refund_status_label}\n"
        f"Refund Reference: {refund_reference}\n"
        f"Original Payment Reference: {payment_reference}\n"
        f"Refund Amount: {currency} {format_indian_amount(refund_amount_inr)}\n"
        f"Original Payment Amount: {currency} {format_indian_amount(original_amount_inr)}\n"
        f"Refund Processed Date: {refund_date}\n"
        f"Subscription Status: {subscription_status_label}\n\n"
        f"Note: It typically takes 5 to 10 business days for the refunded amount to reflect in your bank account or original payment method.\n"
        f"Support: {SUPPORT_EMAIL}\nWebsite: {OFFICIAL_WEBSITE}\n"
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
        preheader=f"Your verification code expires in {ttl_minutes} minutes.",
        eyebrow="Security Verification",
        tone="warning",
        headline="Your verification code",
        logo_src=logo_src,
        is_test=is_test,
        body_html=(
            f'<p class="vj-body" style="margin:0 0 20px;font-size:15px;line-height:1.65;color:{_BODY};">'
            f'Enter this code to reset the password for <strong class="vj-ink" style="color:{_INK};">{_esc(business_name)}</strong>:</p>'
            f'<div style="border-top:1px solid {_INK};border-bottom:1px solid {_RULE};padding:22px 0;text-align:center;margin:8px 0 22px;">'
            f'<span class="vj-ink" style="font-size:34px;font-weight:700;letter-spacing:0.28em;font-family:\'SFMono-Regular\',Consolas,monospace;color:{_INK};">{_esc(otp)}</span>'
            f'</div>'
            f'<p class="vj-body" style="margin:0 0 8px;font-size:13.5px;line-height:1.6;color:{_BODY};">'
            f'Expires in <strong>{ttl_minutes} minutes</strong>. Do not share this code with anyone.</p>'
            f'<p class="vj-muted" style="margin:0;font-size:12px;color:{_MUTED};">'
            f'If you did not request a password reset, no action is required.</p>'
        ),
    )
    body_text = (
        f"Password Recovery Verification Code for {business_name}\n\n"
        f"Your six-digit verification code is: {otp}\n"
        f"Expires in {ttl_minutes} minutes. Do not share this code.\n"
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
        eyebrow="Security Notice",
        tone="info",
        headline=title,
        logo_src=logo_src,
        is_test=is_test,
        body_html=(
            _ledger([("Account", _esc(business_name))])
            + f'<p class="vj-body" style="margin:0 0 12px;font-size:15px;line-height:1.65;color:{_BODY};">{_esc(detail)}</p>'
              f'<p class="vj-muted" style="margin:0;font-size:12px;color:{_MUTED};">'
              f'If you did not authorize this change, contact {SUPPORT_EMAIL} immediately.</p>'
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
        preheader=f"Confirm the updated email address for {business_name}.",
        eyebrow="Email Verification",
        tone="warning",
        headline="Confirm your new email",
        logo_src=logo_src,
        is_test=is_test,
        body_html=(
            f'<p class="vj-body" style="margin:0 0 8px;font-size:15px;line-height:1.65;color:{_BODY};">'
            f'A request was made to update the registered email address for '
            f'<strong class="vj-ink" style="color:{_INK};">{_esc(business_name)}</strong> to this address.</p>'
            + _cta("Verify email address", verify_url, fallback_url=verify_url)
            + f'<p class="vj-muted" style="margin:18px 0 0;font-size:12px;color:{_MUTED};">'
              f'This link expires in 24 hours and is single-use.</p>'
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
        "reminder_30d": ("Renewal due in 30 days", "Renewal Reminder", "warning"),
        "reminder_7d": ("Renewal due in 7 days", "Renewal Reminder", "warning"),
        "reminder_1d": ("Renewal due tomorrow", "Urgent Reminder", "critical"),
        "expired": ("Subscription expired", "Expired", "critical"),
        "renewed": ("Subscription renewed", "Renewed", "success"),
        "upgraded": ("Plan upgraded", "Plan Updated", "success"),
        "downgraded": ("Plan downgraded", "Plan Updated", "info"),
        "suspended": ("Account suspended", "Suspended", "critical"),
        "restored": ("Account restored", "Restored", "info"),
        "removed": ("Account removed", "Removed", "critical"),
    }
    headline, eyebrow, tone = meta.get(notification_type, ("Subscription update", "Update", "info"))
    subject = f"VAJRA — {headline} ({business_name})"

    rows: list[Tuple[str, str]] = [("Business", _esc(business_name)), ("Plan", _esc(plan_name))]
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
        preheader=f"{headline} for {business_name}.",
        eyebrow=eyebrow,
        tone=tone,
        headline=headline,
        logo_src=logo_src,
        is_test=is_test,
        body_html=(
            f'<p class="vj-body" style="margin:0 0 6px;font-size:15px;line-height:1.65;color:{_BODY};">'
            f'Here is the updated subscription summary for <strong class="vj-ink" style="color:{_INK};">{_esc(business_name)}</strong>.</p>'
            + _ledger(rows)
            + _cta("Manage subscription", login_url)
        ),
    )
    body_text = (
        f"{headline} — {business_name}\n"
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
        preheader=f"Authorized modules updated for {business_name}.",
        eyebrow="Access Updated",
        tone="info",
        headline="Product access updated",
        logo_src=logo_src,
        is_test=is_test,
        body_html=(
            f'<p class="vj-body" style="margin:0 0 6px;font-size:15px;line-height:1.65;color:{_BODY};">'
            f'Authorized product access for <strong class="vj-ink" style="color:{_INK};">{_esc(business_name)}</strong> has been updated.</p>'
            + _ledger([
                ("Previous Access", _esc(prev_str)),
                ("Current Access", _esc(new_str)),
            ])
            + _cta("Open dashboard", login_url)
        ),
    )
    body_text = (
        f"Product Access Updated — {business_name}\n"
        f"Previous Access: {prev_str}\n"
        f"Current Access: {new_str}\n\n"
        f"Dashboard: {login_url}\nSupport: {SUPPORT_EMAIL}\n"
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
            "Account suspended",
            "Account Status",
            "critical",
            "Your business account has been temporarily suspended. Dashboard logins and public links are paused until reactivated.",
        ),
        "restored": (
            "Account restored",
            "Account Status",
            "info",
            "Your business account has been restored in suspended status. Contact our team when you are ready to reactivate.",
        ),
        "reactivated": (
            "Account reactivated",
            "Account Status",
            "success",
            "Your business account is active again. Your dashboard and authorized public links are now accessible.",
        ),
        "removed": (
            "Account removed",
            "Account Status",
            "critical",
            "Your business account has been removed from active operations. Historical records are retained safely for audit and restoration.",
        ),
    }
    headline, eyebrow, tone, detail = status_meta.get(
        event_status,
        ("Account status updated", "Account Status", "info", f"Your business account status is now '{event_status}'."),
    )
    subject = f"VAJRA — {headline} ({business_name})"
    btn_color = "#A1261E" if tone == "critical" else _EMERALD
    body_html = _wrap_html(
        title=subject,
        preheader=detail[:120],
        eyebrow=eyebrow,
        tone=tone,
        headline=headline,
        logo_src=logo_src,
        is_test=is_test,
        body_html=(
            _ledger([("Business", _esc(business_name))])
            + f'<p class="vj-body" style="margin:0 0 8px;font-size:15px;line-height:1.65;color:{_BODY};">{_esc(detail)}</p>'
            + _cta("Open client portal", login_url, color=btn_color)
        ),
    )
    body_text = (
        f"{headline} — {business_name}\n\n"
        f"{detail}\n\n"
        f"Client Portal: {login_url}\nSupport: {SUPPORT_EMAIL}\n"
    )
    return subject, body_text, body_html
