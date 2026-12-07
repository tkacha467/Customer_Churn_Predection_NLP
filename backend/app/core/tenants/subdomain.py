"""
Subdomain Resolution & Product Readiness Module for VAJRA AI.
Implements RFC 1123 compliant tenant slug extraction, host header security filtering,
trusted proxy handling, and multi-tenant product readiness verification.
"""

import os
import re
import ipaddress
import logging
from typing import Optional, Set, Dict, Any
from fastapi import Request, HTTPException

logger = logging.getLogger("backend.app.subdomain")

# RFC 1123 Hostname Label Regex: 1 to 63 lowercase alphanumeric characters or hyphens.
# Cannot start or end with a hyphen.
SLUG_REGEX = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")

# Reserved subdomains prohibited from tenant mapping
RESERVED_SUBDOMAINS: Set[str] = {
    "app",
    "admin",
    "api",
    "auth",
    "ops",
    "ops-qr",
    "qr",
    "www",
    "mail",
    "status",
    "cdn",
    "static",
    "staging",
    "dev",
    "test",
    "localhost",
    "internal",
    "dashboard",
    "portal",
}

DEFAULT_PLATFORM_DOMAINS: Set[str] = {
    "vajraai.com",
    "lvh.me",
    "localhost",
}

DEFAULT_TRUSTED_PROXIES: Set[str] = {
    "127.0.0.1",
    "::1",
}


class TenantResolutionError(Exception):
    """Base exception for tenant resolution failures."""
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class ReservedSubdomainError(TenantResolutionError):
    def __init__(self, message: str = "Reserved subdomain cannot be used as a tenant identifier."):
        super().__init__(message, status_code=400)


class InvalidSlugError(TenantResolutionError):
    def __init__(self, message: str = "Invalid tenant slug format. Must conform to RFC 1123."):
        super().__init__(message, status_code=400)


class TenantNotFoundError(TenantResolutionError):
    def __init__(self, message: str = "Business Not Found"):
        super().__init__(message, status_code=404)


class TenantInactiveError(TenantResolutionError):
    def __init__(self, message: str = "Business account is suspended or inactive."):
        super().__init__(message, status_code=403)


class ProductUnentitledError(TenantResolutionError):
    def __init__(self, message: str = "Feature module is not enabled for this business."):
        super().__init__(message, status_code=403)


class ProductNotReadyError(TenantResolutionError):
    def __init__(self, message: str = "Product setup in progress.", details: Optional[Dict[str, Any]] = None):
        super().__init__(message, status_code=422)
        self.details = details or {"setup_required": True}


def get_platform_domains() -> Set[str]:
    raw = os.getenv("PLATFORM_DOMAINS", "").strip()
    if not raw:
        return set(DEFAULT_PLATFORM_DOMAINS)
    return {d.strip().lower() for d in raw.split(",") if d.strip()}


def get_trusted_proxies() -> Set[str]:
    raw = os.getenv("TRUSTED_PROXIES", "").strip()
    if not raw:
        return set(DEFAULT_TRUSTED_PROXIES)
    return {p.strip().lower() for p in raw.split(",") if p.strip()}


def is_ip_address(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def validate_tenant_slug(slug: str) -> bool:
    """Validates that a slug strictly adheres to RFC 1123 and is not reserved."""
    if not slug or not isinstance(slug, str):
        return False
    if any(c.isupper() or c.isspace() for c in slug):
        return False
    clean = slug.strip().lower()
    if clean in RESERVED_SUBDOMAINS:
        return False
    if len(clean) < 1 or len(clean) > 63:
        return False
    return SLUG_REGEX.match(clean) is not None


def extract_tenant_slug_from_host(
    host: str,
    platform_domains: Optional[Set[str]] = None,
) -> Optional[str]:
    """
    Extracts candidate tenant slug from a host string.
    Normalizes hostname, strips port, ignores IP addresses and root platform domains.
    Returns None if the host does not match a known platform domain or is the root domain.
    """
    if not host or not isinstance(host, str):
        return None

    # Strip port
    hostname = host.split(":")[0].strip().lower()
    if not hostname:
        return None

    # Ignore direct IP address access
    if is_ip_address(hostname):
        return None

    domains = platform_domains or get_platform_domains()

    for pd in domains:
        pd = pd.lower()
        if hostname == pd:
            # Apex platform domain (e.g. vajraai.com or lvh.me) -> not a tenant subdomain
            return None
        if hostname.endswith("." + pd):
            prefix = hostname[: -len("." + pd)]
            parts = prefix.split(".")
            # Candidate slug is the immediate sub-label or first label
            candidate = parts[0].strip().lower()
            return candidate

    return None


def extract_host_from_request(
    request: Request,
    trusted_proxies: Optional[Set[str]] = None,
) -> str:
    """
    Extracts the sanitized host from the incoming request.
    Only trusts X-Forwarded-Host if the direct client IP is in trusted_proxies.
    Prevents Host Header Injection attacks.
    """
    client_ip = request.client.host if request.client else None
    proxies = trusted_proxies or get_trusted_proxies()

    if client_ip and client_ip in proxies:
        fwd_host = request.headers.get("x-forwarded-host", "").strip()
        if fwd_host:
            # In case of multiple forwarded hosts (comma separated), take the first
            return fwd_host.split(",")[0].strip()

    host_header = request.headers.get("host", "").strip()
    return host_header


def resolve_tenant_from_request(
    request: Request,
    store: Any,
    platform_domains: Optional[Set[str]] = None,
    trusted_proxies: Optional[Set[str]] = None,
) -> Optional[Dict[str, Any]]:
    """
    High-level resolution pipeline for incoming FastAPI requests:
    1. Extracts sanitized host header (with trusted proxy check).
    2. Extracts candidate slug.
    3. Blocks reserved subdomains (raises 400).
    4. Validates RFC 1123 format (raises 400).
    5. Queries store for tenant.
    6. If tenant missing -> raises 404 (NEVER falls back to default_business!).
    7. If tenant suspended or inactive -> raises 403.
    8. Returns tenant record.
    """
    raw_host = extract_host_from_request(request, trusted_proxies)
    slug = extract_tenant_slug_from_host(raw_host, platform_domains)
    if not slug:
        return None

    if slug in RESERVED_SUBDOMAINS:
        raise HTTPException(
            status_code=400,
            detail=f"Reserved subdomain '{slug}' cannot be used as a tenant slug."
        )

    if not validate_tenant_slug(slug):
        raise HTTPException(
            status_code=400,
            detail=f"Subdomain '{slug}' does not conform to RFC 1123 hostname standards."
        )

    tenant = store.get_tenant_by_slug(slug, active_only=False)
    if not tenant:
        raise HTTPException(
            status_code=404,
            detail=f"Business with subdomain '{slug}' not found."
        )

    if tenant.get("status") != "active":
        raise HTTPException(
            status_code=403,
            detail=f"Business account '{tenant.get('business_name', slug)}' is currently inactive or suspended."
        )

    return tenant


def validate_product_readiness(
    tenant: Dict[str, Any],
    product: str,
    store: Any,
) -> Dict[str, Any]:
    """
    Verifies tenant product entitlement and setup completeness.
    Supported products: 'review' ('review_manager') and 'card' ('digital_card').
    """
    norm_product = product.strip().lower()
    entitlements = tenant.get("entitlements", ["review_manager"])

    if norm_product in ("review", "review_manager"):
        if "review_manager" not in entitlements:
            raise HTTPException(
                status_code=403,
                detail=f"Review Manager module is not enabled for business '{tenant.get('id')}'."
            )
        review_url = (tenant.get("review_url") or tenant.get("google_review_url") or "").strip()
        is_ready = bool(review_url)
        return {
            "product": "review_manager",
            "ready": is_ready,
            "setup_required": not is_ready,
            "message": "Review setup completed." if is_ready else "Review setup in progress. Google Review link required.",
            "google_review_url": review_url if is_ready else None,
        }

    elif norm_product in ("card", "digital_card"):
        if "digital_card" not in entitlements:
            raise HTTPException(
                status_code=403,
                detail=f"Digital Business Card module is not enabled for business '{tenant.get('id')}'."
            )
        profile = store.get_business_profile(tenant.get("id"))
        is_published = bool(profile.get("is_published", False)) if profile else False
        return {
            "product": "digital_card",
            "ready": is_published,
            "setup_required": not is_published,
            "message": "Digital Card is published and active." if is_published else "Digital Card setup in progress or unpublished.",
            "is_published": is_published,
        }

    else:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown product type: '{product}'. Expected 'review' or 'card'."
        )
