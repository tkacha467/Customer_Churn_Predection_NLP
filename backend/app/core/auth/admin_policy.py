"""The DB role and approved address are both required, including for old sessions."""

import ipaddress
import os

from fastapi import HTTPException, Request

VAJRA_AUTH = "vajra:auth:v1"
QR_AUTH = "qr:auth:v1"  # Reserved for the independent Product C service.
SUPER_ADMIN_EMAIL = "vajra.techworks@gmail.com"


def is_super_admin(user: dict) -> bool:
    return (user.get("is_active") == 1 and user.get("is_platform_admin") == 1
            and user.get("email") == SUPER_ADMIN_EMAIL)


def require_https(request: Request) -> None:
    # Only the ASGI server may interpret headers from an explicitly trusted proxy.
    if request.scope["scheme"] == "https":
        return
    env = os.getenv("ENVIRONMENT", "development").strip().lower()
    if env in {"test", "testing", "development", "dev"} and request.client:
        peer = request.client.host
        if peer == "testclient" and env in {"test", "testing"}:
            return
        try:
            if ipaddress.ip_address(peer).is_loopback and request.url.hostname in {"localhost", "127.0.0.1", "::1"}:
                return
        except ValueError:
            pass
    raise HTTPException(403, "HTTPS required")
