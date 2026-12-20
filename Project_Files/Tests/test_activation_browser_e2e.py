"""Playwright browser E2E regression test for email activation link -> password setup -> login."""

from __future__ import annotations

import os
import re
import socket
import threading
import time
from pathlib import Path
from unittest.mock import patch

import pytest
import uvicorn
from fastapi.responses import FileResponse

from backend.app.api.tenant_service import onboard_new_tenant
from backend.app.core.database.storage import ReviewStore
from backend.app.core.email_outbox import process_pending_outbox
from backend.app.core.tenants.google_reviews import GoogleReviewManager
from backend.app.main import app
from backend.app.schemas import TenantOnboardingRequest


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.mark.skipif(
    not Path("NastaGhar/frontend/dist/index.html").exists(),
    reason="NastaGhar/frontend/dist/index.html not built",
)
def test_email_activation_link_browser_password_setup_and_login(tmp_path: Path, monkeypatch):
    playwright = pytest.importorskip("playwright.sync_api")

    db_path = tmp_path / "e2e_act.sqlite3"
    links_path = tmp_path / "links.json"
    links_path.write_text('{"businesses": {}}', encoding="utf-8")

    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"

    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("REVIEW_DB_PATH", str(db_path))
    monkeypatch.setenv("PUBLIC_BASE_URL", base_url)
    monkeypatch.setenv("PRIMARY_PLATFORM_DOMAIN", f"127.0.0.1:{port}")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("VAJRA_OUTBOX_ENCRYPTION_KEY", "b" * 64)
    monkeypatch.setattr("backend.app.core.tenants.google_reviews.CONFIG_FILE", links_path)

    store = ReviewStore(str(db_path))
    monkeypatch.setattr("backend.app.core.auth.auth.get_store", lambda: store)
    monkeypatch.setattr("backend.app.api.tenant_service.get_store", lambda: store)
    monkeypatch.setattr("backend.app.api.tenant_service.google_review_manager", GoogleReviewManager())

    captured_emails: list[dict] = []

    def _capture_mail(recipient: str, subject: str, body: str = "", html_body: str = "", **kwargs):
        captured_emails.append({"recipient": recipient, "subject": subject, "body": body, "html": html_body})

    with patch("backend.app.core.email_outbox.send_email", new=_capture_mail):
        onboard_new_tenant(
            TenantOnboardingRequest(
                tenant_id="e2e-act-cafe",
                business_name="E2E Act Cafe",
                slug="e2e-act-cafe",
                owner_name="E2E Owner",
                owner_email="e2eact@biz.test",
                category="Cafe",
                entitlements=["review_manager"],
                plan_code="starter",
                billing_cycle="12_months",
                payment_status="paid",
                payment_reference="pay_e2e_act_1",
            )
        )
        process_pending_outbox(store, limit=10)

    welcome = [m for m in captured_emails if "/b/e2e-act-cafe/activate#token=" in m["html"]]
    assert len(welcome) == 1
    match = re.search(rf"{re.escape(base_url)}/b/e2e-act-cafe/activate#token=([^\"<\s]+)", welcome[0]["html"])
    assert match, "Tokenized activation URL not found in email HTML"
    activation_url = match.group(0)

    dist_dir = Path("NastaGhar/frontend/dist").resolve()

    @app.get("/b/{slug}/activate")
    @app.get("/b/{slug}/login")
    async def _serve_spa_e2e(slug: str):
        return FileResponse(dist_dir / "index.html")

    @app.get("/assets/{asset_path:path}")
    async def _serve_assets_e2e(asset_path: str):
        return FileResponse(dist_dir / "assets" / asset_path)

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    deadline = time.time() + 10
    while not server.started and time.time() < deadline:
        time.sleep(0.1)
    assert server.started

    try:
        with playwright.sync_playwright() as p:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception:
                try:
                    browser = p.chromium.launch(headless=True, channel="chrome")
                except Exception as exc:
                    pytest.skip(f"Playwright browser binary unavailable: {exc}")
            page = browser.new_page()
            page.goto(activation_url, wait_until="networkidle")

            # Must render password creation page (not Business Sign In) and strip fragment
            page.get_by_role("heading", name="Activate Your Business Account").wait_for(timeout=10000)
            assert "#token=" not in page.url

            submit_btn = page.get_by_role("button", name="Activate Account & Set Password")
            assert submit_btn.is_enabled()

            page.get_by_label("Create Password (min 12 characters)").fill("StrongBrowserPass!2026")
            page.get_by_label("Confirm Password").fill("StrongBrowserPass!2026")
            submit_btn.click()

            page.wait_for_url(f"{base_url}/b/e2e-act-cafe/login", timeout=10000)
            browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=5)
