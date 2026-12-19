"""Server-side transactional mail. No HTTP relay, outbox, mock or provider fallback."""

import logging
import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr


def _setting(*names: str) -> str:
    return next((v for name in names if (v := os.getenv(name, "").strip())), "")


def _smtp(recipient: str, subject: str, body: str) -> None:
    # Same aliases and precedence as vajra_ai/server/contactHandler.js.
    user = _setting("SMTP_USERNAME", "SMTP_USER", "GMAIL_USER")
    password = _setting("SMTP_PASSWORD", "SMTP_PASS", "GMAIL_APP_PASSWORD")
    host = _setting("SMTP_HOST") or "smtp.gmail.com"
    port = int(_setting("SMTP_PORT") or "587")
    sender = _setting("SMTP_FROM_EMAIL", "EMAIL_FROM", "SMTP_FROM") or user
    sender_name = _setting("SMTP_FROM_NAME", "EMAIL_FROM_NAME") or "VAJRA Techworks"
    reply_to = _setting("SMTP_REPLY_TO", "EMAIL_REPLY_TO") or sender
    if not user or not password:
        raise ValueError("SMTP credentials required")
    msg = EmailMessage()
    msg["From"] = formataddr((sender_name, sender))
    msg["Reply-To"] = reply_to
    msg["To"], msg["Subject"] = recipient, subject
    msg.set_content(body)
    context = ssl.create_default_context()
    implicit = port == 465 or _setting("SMTP_SECURE").lower() == "true"
    connection = (smtplib.SMTP_SSL(host, port, timeout=10, context=context)
                  if implicit else smtplib.SMTP(host, port, timeout=10))
    with connection as smtp:
        if not implicit:
            smtp.starttls(context=context)
        smtp.login(user, password)
        if smtp.send_message(msg, from_addr=sender, to_addrs=[recipient]):
            raise RuntimeError("SMTP recipient refused")


def _ses(recipient: str, subject: str, body: str) -> None:
    import boto3
    from botocore.config import Config

    region = _setting("AWS_REGION", "AWS_DEFAULT_REGION")
    sender = _setting("SES_FROM_EMAIL")
    if not region or not sender:
        raise ValueError("SES region and sender required")
    client = boto3.client("ses", region_name=region, config=Config(
        connect_timeout=3, read_timeout=10, retries={"total_max_attempts": 1},
        ignore_configured_endpoint_urls=True,
    ))
    # Botocore can include complete request parameters in wire diagnostics.
    for name in ("botocore", "botocore.endpoint", "botocore.auth", "botocore.hooks"):
        if logging.getLogger(name).isEnabledFor(logging.DEBUG):
            raise RuntimeError("Unsafe SDK logging configuration")
    result = client.send_email(
        Source=sender, Destination={"ToAddresses": [recipient]},
        Message={"Subject": {"Data": subject}, "Body": {"Text": {"Data": body}}},
    )
    if not result.get("MessageId"):
        raise RuntimeError("SES did not accept message")


def send_email(*, recipient: str, subject: str, body: str) -> None:
    """Return only on provider acceptance. Never propagate transport details."""
    provider = _setting("VAJRA_EMAIL_PROVIDER").lower()
    try:
        transport = {"smtp": _smtp, "ses": _ses}[provider]
        transport(recipient, subject, body)
        return
    except Exception:
        # Protocol exceptions may include credentials, addresses or message text.
        pass
    raise RuntimeError("Email delivery unavailable")
