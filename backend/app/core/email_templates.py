"""Branded HTML and plain-text transactional email templates for VAJRA Techworks."""

from __future__ import annotations

import html
from typing import Iterable

SENDER_NAME = "VAJRA Techworks"
SENDER_EMAIL = "vajra.techworks@gmail.com"
SUPPORT_EMAIL = "vajra.techworks@gmail.com"
OFFICIAL_WEBSITE = "https://vajra-tech.in"


def _esc(value: object) -> str:
    return html.escape(str(value or ""), quote=True)


def _wrap_html(title: str, body_html: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{_esc(title)}</title>
</head>
<body style="margin:0;padding:0;background:#f4f6f9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;color:#1f2937;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="padding:24px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="600" cellspacing="0" cellpadding="0" style="max-width:600px;width:100%;background:#ffffff;border-radius:12px;border:1px solid #e5e7eb;overflow:hidden;">
          <tr>
            <td style="background:#0f172a;padding:20px 28px;color:#ffffff;">
              <div style="font-size:18px;font-weight:700;letter-spacing:0.4px;">VAJRA Techworks</div>
              <div style="font-size:12px;color:#94a3b8;margin-top:2px;">Enterprise Customer Experience &amp; Digital Presence</div>
            </td>
          </tr>
          <tr>
            <td style="padding:28px;">
              {body_html}
            </td>
          </tr>
          <tr>
            <td style="background:#f8fafc;padding:18px 28px;border-top:1px solid #e5e7eb;font-size:12px;color:#64748b;">
              <div>Support: <a href="mailto:{SUPPORT_EMAIL}" style="color:#0284c7;text-decoration:none;">{SUPPORT_EMAIL}</a> &bull; Website: <a href="{OFFICIAL_WEBSITE}" style="color:#0284c7;text-decoration:none;">{OFFICIAL_WEBSITE}</a></div>
              <div style="margin-top:6px;">&copy; 2026 VAJRA Techworks. All rights reserved.</div>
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
) -> tuple[str, str, str]:
    subject = "Welcome to VAJRA — Your Business Subscription Is Ready"
    products_str = ", ".join(purchased_products) or "Review Management System"
    body_html = _wrap_html(
        subject,
        f"""
        <h2 style="margin:0 0 12px;font-size:20px;color:#0f172a;">Welcome to VAJRA, {_esc(owner_name)}</h2>
        <p style="margin:0 0 16px;line-height:1.6;">Your business account for <strong>{_esc(business_name)}</strong> is ready. Activate your account below to choose your password and sign in to your dashboard.</p>
        <table role="presentation" width="100%" cellspacing="0" cellpadding="8" style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;margin-bottom:20px;font-size:14px;">
          <tr><td><strong>Business</strong></td><td>{_esc(business_name)}</td></tr>
          <tr><td><strong>Purchased Products</strong></td><td>{_esc(products_str)}</td></tr>
          <tr><td><strong>Subscription Plan</strong></td><td>{_esc(plan_name)}</td></tr>
          <tr><td><strong>Duration</strong></td><td>{_esc(duration_label)}</td></tr>
          <tr><td><strong>Activation Date</strong></td><td>{_esc(activation_date)}</td></tr>
          <tr><td><strong>Expiry Date</strong></td><td>{_esc(expiry_date)}</td></tr>
          <tr><td><strong>Renewal Due Date</strong></td><td>{_esc(renewal_due_date)}</td></tr>
          <tr><td><strong>Account Status</strong></td><td>{_esc(activation_status)}</td></tr>
        </table>
        <p style="margin:0 0 18px;">
          <a href="{_esc(activation_url)}" style="display:inline-block;background:#0284c7;color:#ffffff;padding:12px 22px;border-radius:8px;text-decoration:none;font-weight:600;">Activate Your Account</a>
        </p>
        <p style="margin:0 0 8px;font-size:13px;color:#475569;">Your permanent Client Administration Login URL:<br/><a href="{_esc(login_url)}" style="color:#0284c7;">{_esc(login_url)}</a></p>
        <p style="margin:0;font-size:12px;color:#64748b;">For security, this activation link expires in 24 hours and can only be used once.</p>
        """,
    )
    body_text = (
        f"Welcome to VAJRA, {owner_name}\n\n"
        f"Business: {business_name}\n"
        f"Purchased Products: {products_str}\n"
        f"Subscription Plan: {plan_name}\n"
        f"Duration: {duration_label}\n"
        f"Activation Date: {activation_date}\n"
        f"Expiry Date: {expiry_date}\n"
        f"Renewal Due Date: {renewal_due_date}\n"
        f"Account Status: {activation_status}\n\n"
        f"Activate your account (valid 24 hours, single-use):\n{activation_url}\n\n"
        f"Permanent Client Login URL:\n{login_url}\n\n"
        f"Support: {SUPPORT_EMAIL} | {OFFICIAL_WEBSITE}\n"
    )
    return subject, body_text, body_html


def render_activation_email(*, owner_name: str, business_name: str, activation_url: str, login_url: str) -> tuple[str, str, str]:
    subject = "VAJRA — Activate Your Business Account"
    body_html = _wrap_html(
        subject,
        f"""
        <h2 style="margin:0 0 12px;font-size:20px;color:#0f172a;">Activate Your Business Account</h2>
        <p style="margin:0 0 16px;line-height:1.6;">Hello {_esc(owner_name)}, please activate your VAJRA account for <strong>{_esc(business_name)}</strong> and set your password.</p>
        <p style="margin:0 0 18px;">
          <a href="{_esc(activation_url)}" style="display:inline-block;background:#0284c7;color:#ffffff;padding:12px 22px;border-radius:8px;text-decoration:none;font-weight:600;">Set Password &amp; Activate</a>
        </p>
        <p style="margin:0 0 8px;font-size:13px;color:#475569;">Client Login URL: <a href="{_esc(login_url)}" style="color:#0284c7;">{_esc(login_url)}</a></p>
        <p style="margin:0;font-size:12px;color:#64748b;">This link expires in 24 hours and is single-use.</p>
        """,
    )
    body_text = (
        f"Hello {owner_name},\n\n"
        f"Activate your VAJRA account for {business_name}:\n{activation_url}\n\n"
        f"Client Login URL: {login_url}\n"
        f"This link expires in 24 hours and is single-use.\n"
    )
    return subject, body_text, body_html


def render_tenant_otp_email(*, business_name: str, otp: str, ttl_minutes: int = 5) -> tuple[str, str, str]:
    subject = "VAJRA — Secure Password Recovery Request"
    body_html = _wrap_html(
        subject,
        f"""
        <h2 style="margin:0 0 12px;font-size:20px;color:#0f172a;">Secure Password Recovery Request</h2>
        <p style="margin:0 0 12px;line-height:1.6;">We received a password recovery request for your business account at <strong>{_esc(business_name)}</strong>.</p>
        <div style="background:#f8fafc;border:1px solid #cbd5e1;border-radius:8px;padding:16px;text-align:center;margin:16px 0;">
          <div style="font-size:12px;color:#64748b;text-transform:uppercase;letter-spacing:1px;">Six-Digit Verification Code</div>
          <div style="font-size:28px;font-weight:700;letter-spacing:6px;color:#0f172a;margin-top:6px;">{_esc(otp)}</div>
        </div>
        <p style="margin:0 0 10px;font-size:13px;color:#334155;">This code expires in <strong>{ttl_minutes} minutes</strong>. Never share this OTP with anyone, including VAJRA staff.</p>
        <p style="margin:0;font-size:12px;color:#64748b;">If you did not request this recovery, ignore this email and contact <a href="mailto:{SUPPORT_EMAIL}" style="color:#0284c7;">{SUPPORT_EMAIL}</a> immediately.</p>
        """,
    )
    body_text = (
        f"Secure Password Recovery Request for {business_name}\n\n"
        f"Your six-digit verification code is: {otp}\n"
        f"This code expires in {ttl_minutes} minutes.\n"
        f"Never share this OTP with anyone.\n"
        f"If you did not request this, contact {SUPPORT_EMAIL}.\n"
    )
    return subject, body_text, body_html


def render_security_confirmation_email(*, title: str, business_name: str, detail: str) -> tuple[str, str, str]:
    subject = f"VAJRA — {title}"
    body_html = _wrap_html(
        subject,
        f"""
        <h2 style="margin:0 0 12px;font-size:20px;color:#0f172a;">{_esc(title)}</h2>
        <p style="margin:0 0 12px;line-height:1.6;">Account: <strong>{_esc(business_name)}</strong></p>
        <p style="margin:0 0 14px;line-height:1.6;">{_esc(detail)}</p>
        <p style="margin:0;font-size:12px;color:#64748b;">If you did not authorize this change, contact <a href="mailto:{SUPPORT_EMAIL}" style="color:#0284c7;">{SUPPORT_EMAIL}</a> immediately.</p>
        """,
    )
    body_text = f"{title}\nBusiness: {business_name}\n\n{detail}\n\nSupport: {SUPPORT_EMAIL}\n"
    return subject, body_text, body_html


def render_email_change_verification(*, business_name: str, verify_url: str) -> tuple[str, str, str]:
    subject = "VAJRA — Verify Your New Registered Email Address"
    body_html = _wrap_html(
        subject,
        f"""
        <h2 style="margin:0 0 12px;font-size:20px;color:#0f172a;">Verify New Email Address</h2>
        <p style="margin:0 0 16px;line-height:1.6;">A request was made to update the registered owner email for <strong>{_esc(business_name)}</strong> to this address.</p>
        <p style="margin:0 0 18px;">
          <a href="{_esc(verify_url)}" style="display:inline-block;background:#0284c7;color:#ffffff;padding:12px 22px;border-radius:8px;text-decoration:none;font-weight:600;">Verify Email Change</a>
        </p>
        <p style="margin:0;font-size:12px;color:#64748b;">This link expires in 24 hours and is single-use.</p>
        """,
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
) -> tuple[str, str, str]:
    titles = {
        "activation": "Subscription Activated",
        "reminder_30d": "Subscription Renewal Reminder (30 Days Remaining)",
        "reminder_7d": "Subscription Renewal Reminder (7 Days Remaining)",
        "reminder_1d": "Subscription Renewal Reminder (1 Day Remaining)",
        "expired": "Subscription Expired",
        "renewed": "Subscription Renewed",
        "upgraded": "Subscription Plan Upgraded",
        "suspended": "Business Account Suspended",
    }
    title = titles.get(notification_type, "Subscription Update")
    subject = f"VAJRA — {title} ({business_name})"
    body_html = _wrap_html(
        subject,
        f"""
        <h2 style="margin:0 0 12px;font-size:20px;color:#0f172a;">{_esc(title)}</h2>
        <p style="margin:0 0 16px;line-height:1.6;">Subscription details for <strong>{_esc(business_name)}</strong>:</p>
        <table role="presentation" width="100%" cellspacing="0" cellpadding="8" style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:8px;margin-bottom:18px;font-size:14px;">
          <tr><td><strong>Plan</strong></td><td>{_esc(plan_name)}</td></tr>
          <tr><td><strong>Activation Date</strong></td><td>{_esc(activation_date)}</td></tr>
          <tr><td><strong>Expiry Date</strong></td><td>{_esc(expiry_date)}</td></tr>
        </table>
        <p style="margin:0 0 8px;font-size:13px;">Manage your account at <a href="{_esc(login_url)}" style="color:#0284c7;">{_esc(login_url)}</a></p>
        <p style="margin:0;font-size:12px;color:#64748b;">For renewals or plan changes, contact <a href="mailto:{SUPPORT_EMAIL}" style="color:#0284c7;">{SUPPORT_EMAIL}</a>.</p>
        """,
    )
    body_text = (
        f"{title} — {business_name}\n"
        f"Plan: {plan_name}\n"
        f"Activation Date: {activation_date}\n"
        f"Expiry Date: {expiry_date}\n\n"
        f"Client Login: {login_url}\nSupport: {SUPPORT_EMAIL}\n"
    )
    return subject, body_text, body_html
