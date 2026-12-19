"""Centralized, environment-aware, validated URL builder for all VAJRA transactional emails."""

from __future__ import annotations

import ipaddress
import os
from urllib.parse import urlsplit

DEFAULT_PRODUCTION_ORIGIN = "https://vajra-tech.in"
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def get_environment() -> str:
    return (os.getenv("ENVIRONMENT") or "development").strip().lower()


def is_test_environment() -> bool:
    return get_environment() in ("staging", "development", "dev", "test", "testing")


def _is_private_or_local_host(hostname: str) -> bool:
    low = (hostname or "").strip().lower().strip("[]")
    if low in _LOCAL_HOSTS or low.endswith(".local") or low.endswith(".localhost"):
        return True
    try:
        addr = ipaddress.ip_address(low)
        return addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved
    except ValueError:
        return False


def get_platform_base_url() -> str:
    """
    Resolve and validate the canonical public origin for email links.

    - Never reads untrusted HTTP Host headers.
    - Production strictly enforces HTTPS, rejects localhost/private IPs/staging ports,
      and fails safely with ValueError on invalid configuration.
    - Staging and dev/test consistently use PUBLIC_BASE_URL or PRIMARY_PLATFORM_DOMAIN.
    """
    env = get_environment()
    raw = (os.getenv("PUBLIC_BASE_URL") or os.getenv("PRIMARY_PLATFORM_DOMAIN") or "").strip()

    if not raw:
        if env == "production":
            return DEFAULT_PRODUCTION_ORIGIN
        if env == "staging":
            raise ValueError("PUBLIC_BASE_URL or PRIMARY_PLATFORM_DOMAIN must be configured in staging.")
        return DEFAULT_PRODUCTION_ORIGIN

    candidate = raw if "://" in raw else f"https://{raw}"
    parsed = urlsplit(candidate)
    scheme = (parsed.scheme or "").lower()
    hostname = (parsed.hostname or "").lower()
    port = parsed.port

    if scheme not in ("http", "https") or not hostname:
        raise ValueError(f"Invalid platform base URL configuration: '{raw}'.")

    if env == "production":
        if scheme != "https":
            raise ValueError("Production email base URL must use HTTPS.")
        if _is_private_or_local_host(hostname):
            raise ValueError("Production email base URL must not point to localhost or a private IP.")
        if port is not None and port != 443:
            raise ValueError("Production email base URL must not use a non-standard port.")

    netloc = hostname
    if port is not None and not ((scheme == "https" and port == 443) or (scheme == "http" and port == 80)):
        netloc = f"{hostname}:{port}"
    return f"{scheme}://{netloc}"


def _clean_slug(slug: str) -> str:
    cleaned = (slug or "").strip().strip("/").lower()
    if not cleaned:
        raise ValueError("Tenant slug is required to build tenant URL.")
    return cleaned


def build_login_url(slug: str) -> str:
    return f"{get_platform_base_url()}/b/{_clean_slug(slug)}/login"


def build_activation_url(slug: str, raw_token: str) -> str:
    return f"{get_platform_base_url()}/b/{_clean_slug(slug)}/activate#token={raw_token}"


def build_verify_email_url(slug: str, raw_token: str) -> str:
    return f"{get_platform_base_url()}/b/{_clean_slug(slug)}/verify-email#token={raw_token}"


def build_review_url(slug: str) -> str:
    return f"{get_platform_base_url()}/b/{_clean_slug(slug)}/review"


def build_card_url(slug: str) -> str:
    return f"{get_platform_base_url()}/b/{_clean_slug(slug)}/card"


def build_receipt_download_url(subscription_id: str) -> str:
    return f"{get_platform_base_url()}/api/subscriptions/{subscription_id}/receipt"
