"""Server-side transactional mail. No HTTP relay, outbox, mock or provider fallback."""

import logging
import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr


class EmailDeliveryError(RuntimeError):
    """Base sanitized email delivery error with retry classification."""

    category = "transient"


class EmailPermanentFailure(EmailDeliveryError):
    """Non-retryable recipient or permanent delivery rejection."""

    category = "permanent"


class EmailTransientFailure(EmailDeliveryError):
    """Retryable network, throttling, or temporary upstream failure."""

    category = "transient"


class EmailConfigurationError(EmailDeliveryError):
    """Provider configuration or authorization error requiring operator action."""

    category = "configuration"


def _classify_exception(exc: Exception) -> EmailDeliveryError:
    """Map raw SMTP/SES/network exceptions to sanitized delivery categories."""
    if isinstance(exc, EmailDeliveryError):
        return exc
    if isinstance(exc, ValueError):
        return EmailConfigurationError("Email delivery unavailable (configuration)")
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return EmailConfigurationError("Email delivery unavailable (configuration)")
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        codes = [
            int(info[0])
            for info in (getattr(exc, "recipients", None) or {}).values()
            if isinstance(info, (tuple, list)) and info
        ]
        if codes and all(400 <= c < 500 for c in codes):
            return EmailTransientFailure("Email delivery unavailable (transient)")
        if any(500 <= c < 600 for c in codes):
            return EmailPermanentFailure("Email delivery unavailable (permanent)")
        return EmailTransientFailure("Email delivery unavailable (transient)")
    if isinstance(exc, smtplib.SMTPResponseException):
        code = int(getattr(exc, "smtp_code", 0) or 0)
        if 400 <= code < 500:
            return EmailTransientFailure("Email delivery unavailable (transient)")
        if code in (550, 551, 553, 554):
            return EmailPermanentFailure("Email delivery unavailable (permanent)")
        if code >= 500:
            return EmailConfigurationError("Email delivery unavailable (configuration)")
    if isinstance(exc, (smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError, TimeoutError, OSError)):
        return EmailTransientFailure("Email delivery unavailable (transient)")

    # Botocore / SES exceptions (imported lazily to avoid hard import requirement)
    exc_name = type(exc).__name__
    resp = getattr(exc, "response", None)
    if isinstance(resp, dict):
        err = resp.get("Error") or {}
        code = str(err.get("Code") or "")
        msg = str(err.get("Message") or "").lower()
        http_status = int((resp.get("ResponseMetadata") or {}).get("HTTPStatusCode") or 0)
        if code in (
            "AccessDeniedException",
            "UnrecognizedClientException",
            "InvalidClientTokenId",
            "ConfigurationSetDoesNotExistException",
            "MailFromDomainNotVerifiedException",
            "AccountSendingPausedException",
            "InvalidParameterValue",
        ):
            return EmailConfigurationError("Email delivery unavailable (configuration)")
        if code == "MessageRejected":
            if any(k in msg for k in ("address", "recipient", "suppressed", "blacklist", "invalid")):
                return EmailPermanentFailure("Email delivery unavailable (permanent)")
            return EmailConfigurationError("Email delivery unavailable (configuration)")
        if code in ("Throttling", "TooManyRequestsException", "LimitExceededException", "ServiceUnavailable", "InternalFailure") or http_status >= 500 or http_status == 429:
            return EmailTransientFailure("Email delivery unavailable (transient)")
    if exc_name in ("ConnectTimeoutError", "ReadTimeoutError", "EndpointConnectionError", "ConnectionClosedError"):
        return EmailTransientFailure("Email delivery unavailable (transient)")

    return EmailTransientFailure("Email delivery unavailable")


def _setting(*names: str) -> str:
    return next((v for name in names if (v := os.getenv(name, "").strip())), "")


def _smtp(
    recipient: str,
    subject: str,
    body: str,
    *,
    html_body: str | None = None,
    attachments: list[tuple[str, bytes, str]] | None = None,
    inline_images: list[tuple[str, bytes, str]] | None = None,
) -> None:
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
    if html_body:
        msg.add_alternative(html_body, subtype="html")
        if inline_images:
            html_part = msg.get_payload()[-1]
            for cid, data, subtype in inline_images:
                html_part.add_related(data, maintype="image", subtype=subtype, cid=f"<{cid}>", disposition="inline")
    if attachments:
        for filename, data, mime_type in attachments:
            maintype, subtype = (mime_type.split("/", 1) + ["octet-stream"])[:2]
            msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=filename)
    context = ssl.create_default_context()
    implicit = port == 465 or _setting("SMTP_SECURE").lower() == "true"
    connection = (smtplib.SMTP_SSL(host, port, timeout=10, context=context)
                  if implicit else smtplib.SMTP(host, port, timeout=10))
    with connection as smtp:
        if not implicit:
            smtp.starttls(context=context)
        smtp.login(user, password)
        if smtp.send_message(msg, from_addr=sender, to_addrs=[recipient]):
            raise EmailPermanentFailure("SMTP recipient refused")


def _ses(
    recipient: str,
    subject: str,
    body: str,
    *,
    html_body: str | None = None,
    attachments: list[tuple[str, bytes, str]] | None = None,
    inline_images: list[tuple[str, bytes, str]] | None = None,
) -> None:
    import boto3
    from botocore.config import Config

    region = _setting("AWS_REGION", "AWS_DEFAULT_REGION")
    sender = _setting("SES_FROM_EMAIL")
    config_set = _setting("SES_CONFIGURATION_SET")
    reply_to = _setting("SES_REPLY_TO", "SMTP_REPLY_TO", "EMAIL_REPLY_TO") or sender
    if not region or not sender:
        raise ValueError("SES region and sender required")
    client = boto3.client("ses", region_name=region, config=Config(
        connect_timeout=3, read_timeout=10, retries={"total_max_attempts": 1},
        ignore_configured_endpoint_urls=True,
    ))
    # Botocore can include complete request parameters in wire diagnostics.
    for name in ("botocore", "botocore.endpoint", "botocore.auth", "botocore.hooks"):
        if logging.getLogger(name).isEnabledFor(logging.DEBUG):
            raise EmailConfigurationError("Unsafe SDK logging configuration")
    if html_body or attachments or inline_images:
        msg = EmailMessage()
        sender_name = _setting("SMTP_FROM_NAME", "EMAIL_FROM_NAME") or "VAJRA Techworks"
        msg["From"] = formataddr((sender_name, sender))
        msg["Reply-To"] = reply_to
        msg["To"], msg["Subject"] = recipient, subject
        msg.set_content(body)
        if html_body:
            msg.add_alternative(html_body, subtype="html")
            if inline_images:
                html_part = msg.get_payload()[-1]
                for cid, data, subtype in inline_images:
                    html_part.add_related(data, maintype="image", subtype=subtype, cid=f"<{cid}>", disposition="inline")
        if attachments:
            for filename, data, mime_type in attachments:
                maintype, subtype = (mime_type.split("/", 1) + ["octet-stream"])[:2]
                msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=filename)
        raw_kwargs = {
            "Source": sender,
            "Destinations": [recipient],
            "RawMessage": {"Data": msg.as_bytes()},
        }
        if config_set:
            raw_kwargs["ConfigurationSetName"] = config_set
        result = client.send_raw_email(**raw_kwargs)
    else:
        ses_kwargs = {
            "Source": sender,
            "Destination": {"ToAddresses": [recipient]},
            "ReplyToAddresses": [reply_to],
            "Message": {"Subject": {"Data": subject}, "Body": {"Text": {"Data": body}}},
        }
        if config_set:
            ses_kwargs["ConfigurationSetName"] = config_set
        result = client.send_email(**ses_kwargs)
    if not result.get("MessageId"):
        raise RuntimeError("SES did not accept message")


def send_email(
    *,
    recipient: str,
    subject: str,
    body: str,
    html_body: str | None = None,
    attachments: list[tuple[str, bytes, str]] | None = None,
    inline_images: list[tuple[str, bytes, str]] | None = None,
) -> None:
    """Return only on provider acceptance. Never propagate transport details."""
    provider = _setting("VAJRA_EMAIL_PROVIDER").lower()
    if provider not in ("smtp", "ses"):
        raise EmailConfigurationError("Unsupported email provider configuration")
    try:
        transport = {"smtp": _smtp, "ses": _ses}[provider]
        transport(
            recipient,
            subject,
            body,
            html_body=html_body,
            attachments=attachments,
            inline_images=inline_images,
        )
        return
    except Exception as exc:
        # Protocol exceptions may include credentials, addresses or message text.
        raise _classify_exception(exc) from None
