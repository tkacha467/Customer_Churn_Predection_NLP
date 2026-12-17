"""
VAJRA AI — Product C (QR System) M2M Integration Client.
Provides secure Machine-to-Machine communication with the standalone QR Management System.

Architectural Invariants:
1. Product C is the sole authority for QR inventory, lifecycle, tokens, scanning gateway (/q/{token}), and telemetry.
2. VAJRA AI is the tenant-policy, entitlement, and integration layer.
3. VAJRA AI MUST pass the canonical registered `tenants.slug` as the `{tenant_id}` path parameter for all calls.
   Never use display names, unvalidated user input, or arbitrary IDs.
4. Destination URLs must strictly conform to RFC 1123 tenant subdomains and product paths:
   - Review Manager: https://{tenant_slug}.{platform_domain}/review (with optional ?table=...)
   - Digital Card:   https://{tenant_slug}.{platform_domain}/card
5. All requests are authenticated via the `X-Internal-Service-Key` header.
"""

import asyncio
import os
import re
import time
import logging
from typing import Optional, Dict, Any, List
from urllib.parse import urlencode, urlparse
import httpx

logger = logging.getLogger("backend.app.qr_client")

# RFC 1123 Hostname Label Regex
SLUG_REGEX = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")

DEFAULT_QR_INTERNAL_URL = "http://localhost:8001"
DEFAULT_INTERNAL_KEY = "vajra-m2m-internal-test-key-32chars!!"
DEFAULT_TIMEOUT = 5.0


class QRClientError(Exception):
    """Base exception for Product C QR integration errors."""
    def __init__(self, message: str, status_code: int = 500, details: Optional[Any] = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.details = details or {}


class QRServiceUnavailableError(QRClientError):
    """Raised when Product C is unreachable, timed out, or returned 502/503/504."""
    def __init__(self, message: str = "QR Management Service is currently unavailable.", details: Optional[Any] = None):
        super().__init__(message=message, status_code=503, details=details)


class QRAuthenticationError(QRClientError):
    """Raised when M2M authentication fails (401/403)."""
    def __init__(self, message: str = "Failed M2M authentication with QR service.", details: Optional[Any] = None):
        super().__init__(message=message, status_code=401, details=details)


class QRValidationError(QRClientError):
    """Raised when payload or destination URL fails validation (422)."""
    def __init__(self, message: str = "Invalid request payload for QR service.", details: Optional[Any] = None):
        super().__init__(message=message, status_code=422, details=details)


class QRNotFoundError(QRClientError):
    """Raised when a requested QR asset or tenant assignment is not found (404)."""
    def __init__(self, message: str = "QR code or tenant assignment not found.", details: Optional[Any] = None):
        super().__init__(message=message, status_code=404, details=details)


class QRInventoryExhaustedError(QRClientError):
    """Raised when no unassigned QR codes are available in inventory."""
    def __init__(self, message: str = "No unassigned QR codes available in inventory.", details: Optional[Any] = None):
        super().__init__(message=message, status_code=503, details=details)


class QRServiceClient:
    """Client for Machine-to-Machine communication with Product C (QR System)."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        internal_key: Optional[str] = None,
        timeout: Optional[float] = None,
    ):
        env = os.getenv("ENVIRONMENT", "development").strip().lower()
        self.base_url = (base_url or os.getenv("QR_SERVICE_INTERNAL_URL", DEFAULT_QR_INTERNAL_URL)).rstrip("/")
        raw_key = (internal_key if internal_key is not None else os.getenv("QR_SERVICE_INTERNAL_KEY", "")).strip()
        if env in ("production", "staging"):
            if not raw_key or len(raw_key) < 32 or raw_key == DEFAULT_INTERNAL_KEY:
                raise QRAuthenticationError(
                    "QR_SERVICE_INTERNAL_KEY must be configured (>=32 chars, non-default) in production/staging."
                )
            self.internal_key = raw_key
        else:
            self.internal_key = raw_key or DEFAULT_INTERNAL_KEY
        self.timeout = float(timeout or os.getenv("QR_SERVICE_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT)))
        self.max_retries = 2

    @property
    def headers(self) -> Dict[str, str]:
        return {
            "X-Internal-Service-Key": self.internal_key,
            "Accept": "application/json",
            "User-Agent": "VajraAI-Platform/2.0",
        }

    @staticmethod
    def resolve_canonical_slug(identifier: str, store: Optional[Any] = None) -> str:
        """
        Authoritatively resolves any tenant identifier (UUID, alias, or slug)
        to the tenant's canonical registered DNS slug.
        
        Raises ValueError or QRValidationError if the tenant has no assigned slug or does not exist.
        """
        if not identifier or not isinstance(identifier, str):
            raise QRValidationError("Tenant identifier must be a non-empty string.")

        clean = identifier.strip().lower()

        if store is None:
            from backend.app.core.database.storage import ReviewStore
            store = ReviewStore()

        tenant = store.get_tenant(clean)
        if not tenant:
            tenant = store.get_tenant_by_slug(clean)

        if not tenant:
            raise QRNotFoundError(f"Tenant '{identifier}' does not exist in VAJRA AI.")

        canonical_slug = tenant.get("slug")
        if not canonical_slug:
            raise QRValidationError(
                f"Tenant '{tenant.get('id', identifier)}' has no assigned DNS slug. "
                "All Product C M2M operations require a registered canonical slug."
            )

        canonical_slug = canonical_slug.strip().lower()
        if not SLUG_REGEX.match(canonical_slug):
            raise QRValidationError(
                f"Tenant slug '{canonical_slug}' does not conform to RFC 1123 standards."
            )

        return canonical_slug

    @staticmethod
    def build_destination_url(
        tenant_slug: str,
        product_type: str,
        table_number: Optional[str] = None,
        platform_domain: Optional[str] = None,
        force_https: Optional[bool] = None,
    ) -> str:
        """
        Constructs a strictly valid, canonical path-based destination URL for Product C allocation:
        https://{domain}/b/{slug}/review (with optional ?table=...) or https://{domain}/b/{slug}/card.
        """
        clean_slug = tenant_slug.strip().lower()
        if not SLUG_REGEX.match(clean_slug):
            raise QRValidationError(f"Invalid tenant slug '{clean_slug}' for destination URL.")

        if product_type not in ("review_manager", "digital_card"):
            raise QRValidationError(f"Unsupported product type '{product_type}'. Must be 'review_manager' or 'digital_card'.")

        raw_domain = (platform_domain or os.getenv("PRIMARY_PLATFORM_DOMAIN") or "").strip().lower()
        if not raw_domain:
            env = os.getenv("ENVIRONMENT", "").strip().lower()
            raw_domain = "lvh.me" if env in ("test", "testing", "dev", "development") else "vajra-tech.in"

        parsed_dom = urlparse(raw_domain if "://" in raw_domain else f"https://{raw_domain}")
        domain = (parsed_dom.hostname or "").lower()
        if not domain or parsed_dom.port is not None:
            raise QRValidationError(f"Invalid platform domain '{raw_domain}' for destination URL.")

        if force_https is not None:
            scheme = "https" if force_https else "http"
        else:
            is_dev = domain in ("lvh.me", "localhost") or domain.endswith(".lvh.me") or domain.endswith(".localhost")
            scheme = "http" if is_dev else "https"

        product_path = "/review" if product_type == "review_manager" else "/card"
        url = f"{scheme}://{domain}/b/{clean_slug}{product_path}"

        if product_type == "review_manager" and table_number:
            clean_table = str(table_number).strip()
            if clean_table:
                url += f"?{urlencode({'table': clean_table})}"

        return url

    def _handle_response_error(self, response: httpx.Response, action_description: str):
        """Maps HTTP errors to typed QRClientError exceptions."""
        status_code = response.status_code
        try:
            body = response.json()
            detail = body.get("detail", response.text)
        except Exception:
            detail = response.text or f"HTTP {status_code}"

        if status_code in (401, 403):
            raise QRAuthenticationError(f"{action_description} forbidden: {detail}", details=detail)
        elif status_code == 404:
            raise QRNotFoundError(f"{action_description} not found: {detail}", details=detail)
        elif status_code == 422:
            raise QRValidationError(f"{action_description} validation error: {detail}", details=detail)
        elif status_code == 503 and "inventory" in str(detail).lower():
            raise QRInventoryExhaustedError(f"Product C QR inventory exhausted: {detail}", details=detail)
        elif status_code >= 500:
            raise QRServiceUnavailableError(f"{action_description} server error ({status_code}): {detail}", details=detail)
        else:
            raise QRClientError(f"{action_description} failed with status {status_code}: {detail}", status_code=status_code, details=detail)

    # --------------------------------------------------------------------------
    # ASYNC API METHODS
    # --------------------------------------------------------------------------

    async def allocate_qr_async(
        self,
        tenant_slug: str,
        business_name: str,
        destination_url: str,
        product_type: str,
        table_number: Optional[str] = None,
        notes: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Allocates an unassigned QR code to a tenant for a specific product."""
        clean_slug = tenant_slug.strip().lower()
        url = f"{self.base_url}/api/internal/tenants/{clean_slug}/allocate"
        payload = {
            "business_name": business_name,
            "destination_url": destination_url,
            "product_type": product_type,
            "table_number": table_number,
            "notes": notes,
            "idempotency_key": idempotency_key,
        }

        attempts = self.max_retries if idempotency_key else 1
        last_exc: Optional[Exception] = None
        for attempt in range(attempts):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    res = await client.post(url, json=payload, headers=self.headers)
                    if res.status_code in (502, 504) and attempt + 1 < attempts:
                        await asyncio.sleep(0.15)
                        continue
                    if res.is_error:
                        self._handle_response_error(res, f"QR Allocation for '{clean_slug}'")
                    return res.json()
            except httpx.RequestError as exc:
                last_exc = exc
                if attempt + 1 < attempts:
                    await asyncio.sleep(0.15)
                    continue
                logger.error(f"Failed to connect to QR service at {url}: {exc}")
                raise QRServiceUnavailableError(f"Cannot connect to QR Management service: {exc}")
        raise QRServiceUnavailableError(f"Cannot connect to QR Management service: {last_exc}")

    async def list_tenant_qrs_async(
        self,
        tenant_slug: str,
        product_type: Optional[str] = None,
        status: Optional[str] = None,
        table_number: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Lists assigned QR codes for a tenant."""
        clean_slug = tenant_slug.strip().lower()
        url = f"{self.base_url}/api/internal/tenants/{clean_slug}/qrs"
        params: Dict[str, Any] = {}
        if product_type:
            params["product_type"] = product_type
        if status:
            params["status"] = status
        if table_number:
            params["table_number"] = table_number

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                res = await client.get(url, params=params, headers=self.headers)
                if res.is_error:
                    self._handle_response_error(res, f"List QRs for '{clean_slug}'")
                data = res.json()
                return data.get("items", [])
        except httpx.RequestError as exc:
            logger.error(f"Failed to list QRs from QR service at {url}: {exc}")
            raise QRServiceUnavailableError(f"Cannot connect to QR Management service: {exc}")

    async def deactivate_qrs_async(
        self,
        tenant_slug: str,
        qr_id: Optional[str] = None,
        product_type: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Deactivates assigned QR codes when a tenant is suspended or unentitled."""
        clean_slug = tenant_slug.strip().lower()
        url = f"{self.base_url}/api/internal/tenants/{clean_slug}/deactivate"
        payload = {
            "qr_id": qr_id,
            "product_type": product_type,
            "reason": reason or "Administrative deactivation",
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                res = await client.post(url, json=payload, headers=self.headers)
                if res.is_error:
                    self._handle_response_error(res, f"Deactivate QRs for '{clean_slug}'")
                return res.json()
        except httpx.RequestError as exc:
            logger.error(f"Failed to deactivate QRs at {url}: {exc}")
            raise QRServiceUnavailableError(f"Cannot connect to QR Management service: {exc}")

    async def reassign_qr_async(
        self,
        tenant_slug: str,
        qr_id: str,
        new_destination_url: str,
        business_name: Optional[str] = None,
        product_type: Optional[str] = None,
        table_number: Optional[str] = None,
        notes: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Reassigns an existing active QR code to a new destination."""
        clean_slug = tenant_slug.strip().lower()
        url = f"{self.base_url}/api/internal/tenants/{clean_slug}/reassign"
        payload = {
            "qr_id": qr_id,
            "new_destination_url": new_destination_url,
            "business_name": business_name,
            "product_type": product_type,
            "table_number": table_number,
            "notes": notes,
            "idempotency_key": idempotency_key,
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                res = await client.post(url, json=payload, headers=self.headers)
                if res.is_error:
                    self._handle_response_error(res, f"Reassign QR '{qr_id}' for '{clean_slug}'")
                return res.json()
        except httpx.RequestError as exc:
            logger.error(f"Failed to reassign QR at {url}: {exc}")
            raise QRServiceUnavailableError(f"Cannot connect to QR Management service: {exc}")

    async def get_card_qr_asset_async(
        self,
        tenant_slug: str,
        size: int = 400,
    ) -> bytes:
        """Retrieves high-resolution PNG QR asset for Digital Card from Product C."""
        clean_slug = tenant_slug.strip().lower()
        url = f"{self.base_url}/api/internal/tenants/{clean_slug}/card-qr-asset"
        params = {"size": size}

        headers = dict(self.headers)
        headers["Accept"] = "image/png"

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                res = await client.get(url, params=params, headers=headers)
                if res.is_error:
                    self._handle_response_error(res, f"Fetch Digital Card QR for '{clean_slug}'")
                return res.content
        except httpx.RequestError as exc:
            logger.error(f"Failed to fetch Card QR asset at {url}: {exc}")
            raise QRServiceUnavailableError(f"Cannot connect to QR Management service: {exc}")

    async def get_qr_asset_async(
        self,
        tenant_slug: str,
        qr_id: str,
        size: int = 400,
    ) -> bytes:
        """Retrieves high-resolution PNG QR asset by QR code ID from Product C."""
        clean_slug = tenant_slug.strip().lower()
        url = f"{self.base_url}/api/internal/tenants/{clean_slug}/qrs/{qr_id}/asset"
        params = {"size": size}

        headers = dict(self.headers)
        headers["Accept"] = "image/png"

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                res = await client.get(url, params=params, headers=headers)
                if res.is_error:
                    self._handle_response_error(res, f"Fetch QR asset '{qr_id}' for '{clean_slug}'")
                return res.content
        except httpx.RequestError as exc:
            logger.error(f"Failed to fetch QR asset at {url}: {exc}")
            raise QRServiceUnavailableError(f"Cannot connect to QR Management service: {exc}")

    # --------------------------------------------------------------------------
    # SYNCHRONOUS CONVENIENCE METHODS
    # --------------------------------------------------------------------------

    def allocate_qr(
        self,
        tenant_slug: str,
        business_name: str,
        destination_url: str,
        product_type: str,
        table_number: Optional[str] = None,
        notes: Optional[str] = None,
        idempotency_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        clean_slug = tenant_slug.strip().lower()
        url = f"{self.base_url}/api/internal/tenants/{clean_slug}/allocate"
        payload = {
            "business_name": business_name,
            "destination_url": destination_url,
            "product_type": product_type,
            "table_number": table_number,
            "notes": notes,
            "idempotency_key": idempotency_key,
        }
        try:
            with httpx.Client(timeout=self.timeout) as client:
                res = client.post(url, json=payload, headers=self.headers)
                if res.is_error:
                    self._handle_response_error(res, f"QR Allocation for '{clean_slug}'")
                return res.json()
        except httpx.RequestError as exc:
            logger.error(f"Failed to connect to QR service at {url}: {exc}")
            raise QRServiceUnavailableError(f"Cannot connect to QR Management service: {exc}")

    def list_tenant_qrs(
        self,
        tenant_slug: str,
        product_type: Optional[str] = None,
        status: Optional[str] = None,
        table_number: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        clean_slug = tenant_slug.strip().lower()
        url = f"{self.base_url}/api/internal/tenants/{clean_slug}/qrs"
        params: Dict[str, Any] = {}
        if product_type:
            params["product_type"] = product_type
        if status:
            params["status"] = status
        if table_number:
            params["table_number"] = table_number
        try:
            with httpx.Client(timeout=self.timeout) as client:
                res = client.get(url, params=params, headers=self.headers)
                if res.is_error:
                    self._handle_response_error(res, f"List QRs for '{clean_slug}'")
                data = res.json()
                return data.get("items", [])
        except httpx.RequestError as exc:
            logger.error(f"Failed to list QRs at {url}: {exc}")
            raise QRServiceUnavailableError(f"Cannot connect to QR Management service: {exc}")

    def deactivate_qrs(
        self,
        tenant_slug: str,
        qr_id: Optional[str] = None,
        product_type: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> Dict[str, Any]:
        clean_slug = tenant_slug.strip().lower()
        url = f"{self.base_url}/api/internal/tenants/{clean_slug}/deactivate"
        payload = {
            "qr_id": qr_id,
            "product_type": product_type,
            "reason": reason or "Administrative deactivation",
        }
        try:
            with httpx.Client(timeout=self.timeout) as client:
                res = client.post(url, json=payload, headers=self.headers)
                if res.is_error:
                    self._handle_response_error(res, f"Deactivate QRs for '{clean_slug}'")
                return res.json()
        except httpx.RequestError as exc:
            logger.error(f"Failed to deactivate QRs at {url}: {exc}")
            raise QRServiceUnavailableError(f"Cannot connect to QR Management service: {exc}")

    def get_card_qr_asset(
        self,
        tenant_slug: str,
        size: int = 400,
    ) -> bytes:
        clean_slug = tenant_slug.strip().lower()
        url = f"{self.base_url}/api/internal/tenants/{clean_slug}/card-qr-asset"
        params = {"size": size}
        headers = dict(self.headers)
        headers["Accept"] = "image/png"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                res = client.get(url, params=params, headers=headers)
                if res.is_error:
                    self._handle_response_error(res, f"Fetch Digital Card QR for '{clean_slug}'")
                return res.content
        except httpx.RequestError as exc:
            logger.error(f"Failed to fetch Card QR asset at {url}: {exc}")
            raise QRServiceUnavailableError(f"Cannot connect to QR Management service: {exc}")

    def get_qr_asset(
        self,
        tenant_slug: str,
        qr_id: str,
        size: int = 400,
    ) -> bytes:
        clean_slug = tenant_slug.strip().lower()
        url = f"{self.base_url}/api/internal/tenants/{clean_slug}/qrs/{qr_id}/asset"
        params = {"size": size}
        headers = dict(self.headers)
        headers["Accept"] = "image/png"
        try:
            with httpx.Client(timeout=self.timeout) as client:
                res = client.get(url, params=params, headers=headers)
                if res.is_error:
                    self._handle_response_error(res, f"Fetch QR asset '{qr_id}' for '{clean_slug}'")
                return res.content
        except httpx.RequestError as exc:
            logger.error(f"Failed to fetch QR asset at {url}: {exc}")
            raise QRServiceUnavailableError(f"Cannot connect to QR Management service: {exc}")


_qr_client_instance: Optional[QRServiceClient] = None


def get_qr_client() -> QRServiceClient:
    global _qr_client_instance
    if _qr_client_instance is None:
        _qr_client_instance = QRServiceClient()
    return _qr_client_instance
