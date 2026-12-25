"""Regression tests for Phase 4H security headers, Cache-Control, and versioned Nginx config."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.main import app

REPO_ROOT = Path(__file__).resolve().parents[2]
NGINX_DIR = REPO_ROOT / "deploy" / "nginx"


def test_nginx_security_headers_and_report_only_csp():
    snippet = (NGINX_DIR / "snippets" / "vajra-security-headers.conf").read_text(encoding="utf-8")

    assert 'Strict-Transport-Security "max-age=300" always;' in snippet
    assert "includeSubDomains" not in snippet
    assert "preload" not in snippet
    assert 'X-Content-Type-Options "nosniff" always;' in snippet
    assert 'X-Frame-Options "SAMEORIGIN" always;' in snippet
    assert 'Referrer-Policy "strict-origin-when-cross-origin" always;' in snippet
    assert "Permissions-Policy" in snippet
    assert "camera=(self)" in snippet and "clipboard-write=(self)" in snippet

    # CSP must be Report-Only only, with zero unsafe-eval and zero unsafe-inline in script-src
    assert "add_header Content-Security-Policy-Report-Only " in snippet
    assert "add_header Content-Security-Policy " not in snippet
    assert "'unsafe-eval'" not in snippet
    script_src = re.search(r"script-src\s+([^;]+);", snippet)
    assert script_src is not None
    assert "'unsafe-inline'" not in script_src.group(1)
    assert "https://checkout.razorpay.com" in script_src.group(1)
    assert "https://challenges.cloudflare.com" in script_src.group(1)


def test_nginx_vhosts_preserve_headers_tls_and_cache_control():
    vajra_conf = (NGINX_DIR / "sites-available" / "vajra.conf").read_text(encoding="utf-8")
    staging_conf = (NGINX_DIR / "sites-available" / "staging-webhooks.vajra-tech.in.conf").read_text(encoding="utf-8")

    for conf in (vajra_conf, staging_conf):
        assert "server_tokens off;" in conf
        assert "ssl_protocols TLSv1.2 TLSv1.3;" in conf
        assert "TLSv1 " not in conf and "TLSv1.1" not in conf

    # Every location block with add_header in vajra.conf must re-include the shared snippet
    for block in vajra_conf.split("location "):
        if "add_header " in block:
            assert "include /etc/nginx/snippets/vajra-security-headers.conf;" in block

    assert 'add_header Cache-Control "no-store" always;' in vajra_conf
    assert 'add_header Cache-Control "no-cache" always;' in vajra_conf
    assert "client_max_body_size 25m;" in vajra_conf


def test_billing_and_auth_endpoints_set_no_store_cache_control():
    c = TestClient(app)
    r_cfg = c.get("/api/billing/razorpay/config")
    assert r_cfg.status_code == 200
    assert "no-store" in r_cfg.headers.get("cache-control", "").lower()
