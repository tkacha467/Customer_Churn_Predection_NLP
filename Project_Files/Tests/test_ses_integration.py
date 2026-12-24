"""Regression tests for Amazon SES integration, startup validation, and alert mailer routing."""

from __future__ import annotations

import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from backend.app.core import email_delivery
from backend.app.core.security.alert_mailer import AlertMailer


def test_ses_plain_text_passes_configuration_set_and_reply_to(monkeypatch):
    monkeypatch.setenv("VAJRA_EMAIL_PROVIDER", "ses")
    monkeypatch.setenv("AWS_REGION", "ap-south-1")
    monkeypatch.setenv("SES_FROM_EMAIL", "noreply@vajra-tech.in")
    monkeypatch.setenv("SES_REPLY_TO", "support@vajra-tech.in")
    monkeypatch.setenv("SES_CONFIGURATION_SET", "my-first-configuration-set")

    sdk = MagicMock()
    monkeypatch.setitem(sys.modules, "boto3", sdk)
    monkeypatch.setitem(sys.modules, "botocore.config", SimpleNamespace(Config=MagicMock()))

    send = sdk.client.return_value.send_email
    send.return_value = {"MessageId": "msg-plain-1"}

    email_delivery.send_email(recipient="owner@example.com", subject="OTP", body="Code 123456")

    kwargs = send.call_args.kwargs
    assert kwargs["Source"] == "noreply@vajra-tech.in"
    assert kwargs["Destination"] == {"ToAddresses": ["owner@example.com"]}
    assert kwargs["ReplyToAddresses"] == ["support@vajra-tech.in"]
    assert kwargs["ConfigurationSetName"] == "my-first-configuration-set"


def test_ses_raw_email_passes_configuration_set_and_attachments(monkeypatch):
    monkeypatch.setenv("VAJRA_EMAIL_PROVIDER", "ses")
    monkeypatch.setenv("AWS_REGION", "ap-south-1")
    monkeypatch.setenv("SES_FROM_EMAIL", "noreply@vajra-tech.in")
    monkeypatch.setenv("SES_CONFIGURATION_SET", "my-first-configuration-set")

    sdk = MagicMock()
    monkeypatch.setitem(sys.modules, "boto3", sdk)
    monkeypatch.setitem(sys.modules, "botocore.config", SimpleNamespace(Config=MagicMock()))

    send_raw = sdk.client.return_value.send_raw_email
    send_raw.return_value = {"MessageId": "msg-raw-1"}

    email_delivery.send_email(
        recipient="owner@example.com",
        subject="Receipt",
        body="Attached",
        html_body='<img src="cid:vajra-logo"><p>Receipt</p>',
        inline_images=[("vajra-logo", b"\x89PNG\r\n\x1a\n", "png")],
        attachments=[("VAJRA-Receipt.pdf", b"%PDF-1.4\n", "application/pdf")],
    )

    kwargs = send_raw.call_args.kwargs
    assert kwargs["Source"] == "noreply@vajra-tech.in"
    assert kwargs["Destinations"] == ["owner@example.com"]
    assert kwargs["ConfigurationSetName"] == "my-first-configuration-set"
    raw_bytes = kwargs["RawMessage"]["Data"]
    assert b"VAJRA-Receipt.pdf" in raw_bytes
    assert b"vajra-logo" in raw_bytes


def test_ses_failure_never_falls_back_to_smtp(monkeypatch):
    monkeypatch.setenv("VAJRA_EMAIL_PROVIDER", "ses")
    monkeypatch.setenv("AWS_REGION", "ap-south-1")
    monkeypatch.setenv("SES_FROM_EMAIL", "noreply@vajra-tech.in")
    monkeypatch.setenv("SES_CONFIGURATION_SET", "my-first-configuration-set")
    monkeypatch.setenv("SMTP_HOST", "smtp.gmail.com")
    monkeypatch.setenv("SMTP_USER", "fallback@gmail.com")
    monkeypatch.setenv("SMTP_PASSWORD", "unused-secret")

    smtp_mock = MagicMock()
    monkeypatch.setattr(email_delivery.smtplib, "SMTP", smtp_mock)

    sdk = MagicMock()
    sdk.client.return_value.send_email.side_effect = TimeoutError("Ambiguous SES timeout")
    monkeypatch.setitem(sys.modules, "boto3", sdk)
    monkeypatch.setitem(sys.modules, "botocore.config", SimpleNamespace(Config=MagicMock()))

    with pytest.raises(RuntimeError, match="Email delivery unavailable"):
        email_delivery.send_email(recipient="owner@example.com", subject="Test", body="Body")

    smtp_mock.assert_not_called()


def test_startup_validation_requires_ses_fields(monkeypatch):
    from backend.app.main import validate_environment_config

    monkeypatch.setenv("JWT_SECRET", "S" * 40)
    monkeypatch.setenv("ADMIN_JWT_SECRET", "A" * 40)
    monkeypatch.setenv("SECURITY_HMAC_SECRET", "H" * 40)
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "0x4AAAAAA_REAL_STAGING_SITE_KEY")
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "0x4AAAAAA_REAL_STAGING_SECRET_KEY")
    monkeypatch.setenv("TURNSTILE_ALLOWED_HOSTNAMES", "vajra-tech.in")
    monkeypatch.setenv("REDIS_URL", "redis://10.0.0.5:6379/0")
    monkeypatch.setenv("VAJRA_EMAIL_PROVIDER", "ses")
    monkeypatch.setenv("SES_FROM_EMAIL", "noreply@vajra-tech.in")
    monkeypatch.setenv("AWS_REGION", "ap-south-1")
    monkeypatch.delenv("SES_CONFIGURATION_SET", raising=False)

    with pytest.raises(RuntimeError, match="SES_CONFIGURATION_SET"):
        validate_environment_config("staging")

    monkeypatch.setenv("SES_CONFIGURATION_SET", "my-first-configuration-set")
    validate_environment_config("staging")


def test_alert_mailer_routes_through_ses_without_raising_on_failure(monkeypatch):
    monkeypatch.setenv("VAJRA_EMAIL_PROVIDER", "ses")
    monkeypatch.setenv("AWS_REGION", "ap-south-1")
    monkeypatch.setenv("SES_FROM_EMAIL", "noreply@vajra-tech.in")
    monkeypatch.setenv("MOCK_EMAIL_TRANSPORT", "false")

    mailer = AlertMailer()
    assert mailer.is_configured is True

    called = {}

    def fake_send_email(**kwargs):
        called.update(kwargs)

    monkeypatch.setattr(email_delivery, "send_email", fake_send_email)
    ok, err = mailer.send_email_sync("admin@example.com", "Alert", "text", "<p>html</p>")
    assert ok is True
    assert err is None
    assert called["recipient"] == "admin@example.com"

    def fail_send_email(**kwargs):
        raise RuntimeError("Email delivery unavailable")

    monkeypatch.setattr(email_delivery, "send_email", fail_send_email)
    ok2, err2 = mailer.send_email_sync("admin@example.com", "Alert", "text", "<p>html</p>")
    assert ok2 is False
    assert "RuntimeError" in (err2 or "")
