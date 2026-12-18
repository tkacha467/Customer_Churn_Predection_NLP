"""Isolated Valkey integration tests for VAJRA auth, session policy, refresh rotation, recovery, and audit."""

from __future__ import annotations

import shutil
import socket
import subprocess
import time
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.app.core.auth import login_rate_limit_store as rls
from backend.app.core.auth.admin_policy import SUPER_ADMIN_EMAIL
from backend.app.core.auth.auth import (
    ADMIN_COOKIE,
    ADMIN_REFRESH_COOKIE,
    OWNER_COOKIE,
    OWNER_REFRESH_COOKIE,
    hash_password,
)
from backend.app.core.auth.session_policy import get_session_policy
from backend.app.core.database.storage import ReviewStore
from backend.app.main import app


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def isolated_valkey():
    """Start an isolated ephemeral valkey-server instance for integration tests (never touches prod Valkey)."""
    valkey_bin = shutil.which("valkey-server") or shutil.which("redis-server")
    if not valkey_bin:
        pytest.skip("valkey-server / redis-server binary not available")

    port = _find_free_port()
    proc = subprocess.Popen(
        [
            valkey_bin,
            "--bind", "127.0.0.1",
            "--port", str(port),
            "--save", "",
            "--appendonly", "no",
            "--daemonize", "no",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.time() + 5.0
    ready = False
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                ready = True
                break
        except OSError:
            time.sleep(0.05)
    if not ready:
        proc.terminate()
        proc.wait(timeout=3)
        pytest.fail("Isolated valkey-server failed to start")

    try:
        yield f"redis://127.0.0.1:{port}/0"
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()


@pytest.fixture
def auth_env(tmp_path, monkeypatch, isolated_valkey):
    import asyncio

    db_path = tmp_path / "auth_upgrade.sqlite3"
    sec_db = tmp_path / "sec_upgrade.sqlite3"
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("ENABLE_NLP_MODELS", "false")
    monkeypatch.setenv("ENABLE_STARTUP_MODEL_PRIMING", "false")
    monkeypatch.setenv("TURNSTILE_ENABLED", "false")
    monkeypatch.setenv("REVIEW_DB_PATH", str(db_path))
    monkeypatch.setenv("SECURITY_DB_PATH", str(sec_db))
    monkeypatch.setenv("OWNER_SESSION_SECRET", "test-owner-session-secret-32-chars-min")
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_SECRET", "test-cust-session-secret-32-chars-min")
    monkeypatch.setenv("SECURITY_HMAC_SECRET", "test-security-hmac-secret-32-chars-min")
    monkeypatch.setenv("VAJRA_OTP_HMAC_SECRET", "test-otp-hmac-secret-32-chars-min-1234")
    monkeypatch.setenv("VAJRA_TENANT_OTP_HMAC_SECRET", "test-tenant-otp-hmac-secret-32-chars-min")
    monkeypatch.setenv("REDIS_URL", isolated_valkey)
    monkeypatch.setenv("REDIS_FAILURE_POLICY", "fail_closed")
    monkeypatch.setenv("VAJRA_EMAIL_PROVIDER", "smtp")

    rls.reset_redis_client()
    client = rls.get_redis_client()
    if client is not None:
        asyncio.run(client.flushdb())
        rls.reset_redis_client()

    store = ReviewStore(db_path)
    store.upsert_tenant({"id": "default_business", "business_name": "Default Cafe", "slug": "default-cafe", "status": "active"})
    store.upsert_tenant({"id": "cafe_alpha", "business_name": "Cafe Alpha", "slug": "cafe-alpha", "status": "active"})
    store.upsert_tenant({"id": "cafe_beta", "business_name": "Cafe Beta", "slug": "cafe-beta", "status": "active"})

    admin_user = store.create_user(
        email=SUPER_ADMIN_EMAIL,
        password_hash=hash_password("SuperAdminPass#2026!", admin=True),
        display_name="VAJRA Admin",
        is_active=1,
        is_platform_admin=1,
    )
    owner_a = store.create_user(
        email="owner-a@cafealpha.com",
        password_hash=hash_password("ClientAlphaPass#2026!", admin=False),
        display_name="Owner Alpha",
        is_active=1,
        is_platform_admin=0,
    )
    store.add_membership(owner_a["id"], "cafe_alpha", role="owner")

    disabled_owner = store.create_user(
        email="disabled@cafealpha.com",
        password_hash=hash_password("DisabledPass#2026!", admin=False),
        display_name="Disabled Owner",
        is_active=0,
        is_platform_admin=0,
    )
    store.add_membership(disabled_owner["id"], "cafe_alpha", role="owner")

    try:
        yield {
            "store": store,
            "admin": admin_user,
            "owner_a": owner_a,
            "disabled_owner": disabled_owner,
            "valkey_url": isolated_valkey,
        }
    finally:
        rls.reset_redis_client()


def _extract_otp_from_body(body: str) -> str:
    import re
    m = re.search(r"\b(\d{6})\b", body)
    assert m, f"No 6-digit OTP found in email body: {body}"
    return m.group(1)


def test_session_policy_defaults():
    admin_p = get_session_policy("admin")
    owner_p = get_session_policy("owner")
    assert admin_p.inactivity_timeout_seconds == 300
    assert admin_p.absolute_lifetime_seconds == 3600
    assert admin_p.warning_seconds == 60
    assert admin_p.persistent_login is False
    assert admin_p.remember_me is False

    assert owner_p.inactivity_timeout_seconds == 900
    assert owner_p.absolute_lifetime_seconds == 28800
    assert owner_p.warning_seconds == 60
    assert owner_p.persistent_login is False
    assert owner_p.remember_me is False


def test_client_login_cookies_are_non_persistent_and_cache_protected(auth_env):
    with TestClient(app) as client:
        res = client.post(
            "/api/auth/login",
            json={"email": "owner-a@cafealpha.com", "password": "ClientAlphaPass#2026!", "tenant_id": "cafe_alpha"},
        )
        assert res.status_code == 200
        data = res.json()
        assert data["authenticated"] is True
        assert data["session"]["scope"] == "owner"
        assert data["session"]["inactivity_timeout_seconds"] == 900
        assert data["session"]["absolute_lifetime_seconds"] == 28800

        # Non-persistent session cookies: no Max-Age or Expires
        set_cookies = res.headers.get_list("set-cookie")
        owner_hdr = next(h for h in set_cookies if h.startswith(f"{OWNER_COOKIE}="))
        refresh_hdr = next(h for h in set_cookies if h.startswith(f"{OWNER_REFRESH_COOKIE}="))
        assert "httponly" in owner_hdr.lower()
        assert "max-age=" not in owner_hdr.lower()
        assert "expires=" not in owner_hdr.lower()
        assert "httponly" in refresh_hdr.lower()
        assert "max-age=" not in refresh_hdr.lower()
        assert "expires=" not in refresh_hdr.lower()

        # Protected dashboard cache headers
        sess_res = client.get("/api/auth/session")
        assert sess_res.status_code == 200
        cc = sess_res.headers.get("cache-control", "").lower()
        assert "no-store" in cc
        assert "no-cache" in cc
        assert sess_res.headers.get("pragma", "").lower() == "no-cache"


def test_invalid_credentials_and_disabled_account_rejected_and_audited(auth_env):
    store = auth_env["store"]
    with TestClient(app) as client:
        r_bad = client.post(
            "/api/auth/login",
            json={"email": "owner-a@cafealpha.com", "password": "WrongPassword123!", "tenant_id": "cafe_alpha"},
        )
        assert r_bad.status_code == 401

        r_dis = client.post(
            "/api/auth/login",
            json={"email": "disabled@cafealpha.com", "password": "DisabledPass#2026!", "tenant_id": "cafe_alpha"},
        )
        assert r_dis.status_code == 401

    with store._connect() as db:
        rows = db.execute("SELECT event_type FROM client_security_audit WHERE event_type = 'login_failed'").fetchall()
        assert len(rows) >= 2


def test_three_step_client_recovery_isolation_cooldown_and_session_revocation(auth_env):
    sent = []
    def fake_send(*, recipient, subject, body):
        sent.append({"to": recipient, "subject": subject, "body": body})

    with patch("backend.app.core.email_outbox.send_email", side_effect=fake_send):
        with TestClient(app) as client:
            # 1. Login first to create an active session that must be revoked on reset
            login_res = client.post(
                "/api/auth/login",
                json={"email": "owner-a@cafealpha.com", "password": "ClientAlphaPass#2026!", "tenant_id": "cafe_alpha"},
            )
            assert login_res.status_code == 200

            # 2. Unregistered email returns generic message (anti-enumeration)
            r_unk = client.post(
                "/api/auth/tenant/recovery/request",
                json={"tenant_slug": "cafe-alpha", "email": "nobody@cafealpha.com"},
            )
            assert r_unk.status_code == 200
            assert "If the email address is registered" in r_unk.json()["message"]

            # 3. Client recovery cannot target Super Admin
            r_admin = client.post(
                "/api/auth/tenant/recovery/request",
                json={"tenant_slug": "cafe-alpha", "email": SUPER_ADMIN_EMAIL},
            )
            assert r_admin.status_code == 200
            assert len(sent) == 0

            # 4. Disabled account cannot recover
            r_dis = client.post(
                "/api/auth/tenant/recovery/request",
                json={"tenant_slug": "cafe-alpha", "email": "disabled@cafealpha.com"},
            )
            assert r_dis.status_code == 200
            assert len(sent) == 0

            # 5. Valid owner recovery request
            r_req = client.post(
                "/api/auth/tenant/recovery/request",
                json={"tenant_slug": "cafe-alpha", "email": "owner-a@cafealpha.com"},
            )
            assert r_req.status_code == 200
            assert len(sent) == 1
            otp = _extract_otp_from_body(sent[0]["body"])

            # 6. Resend cooldown (60s) enforced
            r_resend = client.post(
                "/api/auth/tenant/recovery/request",
                json={"tenant_slug": "cafe-alpha", "email": "owner-a@cafealpha.com"},
            )
            assert r_resend.status_code == 429

            # 7. Invalid OTP fails
            r_bad_otp = client.post(
                "/api/auth/tenant/recovery/verify",
                json={"tenant_slug": "cafe-alpha", "email": "owner-a@cafealpha.com", "otp": "000000"},
            )
            assert r_bad_otp.status_code == 400

            # 8. Valid OTP returns single-use reset_token
            r_ver = client.post(
                "/api/auth/tenant/recovery/verify",
                json={"tenant_slug": "cafe-alpha", "email": "owner-a@cafealpha.com", "otp": otp},
            )
            assert r_ver.status_code == 200
            reset_token = r_ver.json()["reset_token"]
            assert len(reset_token) >= 16

            # 9. OTP cannot be reused
            r_reuse_otp = client.post(
                "/api/auth/tenant/recovery/verify",
                json={"tenant_slug": "cafe-alpha", "email": "owner-a@cafealpha.com", "otp": otp},
            )
            assert r_reuse_otp.status_code == 400

            # 10. Reset password with reset_token
            r_rst = client.post(
                "/api/auth/tenant/recovery/reset",
                json={
                    "tenant_slug": "cafe-alpha",
                    "email": "owner-a@cafealpha.com",
                    "reset_token": reset_token,
                    "new_password": "NewAlphaPassword#2026!",
                },
            )
            assert r_rst.status_code == 200
            assert len(sent) == 2  # Confirmation email sent

            # 11. reset_token cannot be reused
            r_reuse_rt = client.post(
                "/api/auth/tenant/recovery/reset",
                json={
                    "tenant_slug": "cafe-alpha",
                    "email": "owner-a@cafealpha.com",
                    "reset_token": reset_token,
                    "new_password": "AnotherAlphaPass#2026!",
                },
            )
            assert r_reuse_rt.status_code == 400

            # 12. Previous session was revoked
            assert client.get("/api/auth/session").status_code == 401

            # 13. Can login with new password
            r_new_login = client.post(
                "/api/auth/login",
                json={"email": "owner-a@cafealpha.com", "password": "NewAlphaPassword#2026!", "tenant_id": "cafe_alpha"},
            )
            assert r_new_login.status_code == 200


def test_inactivity_absolute_lifetime_polling_and_extend(auth_env, monkeypatch):
    # Configure short deterministic policy for test: 60s inactivity, 120s absolute
    monkeypatch.setenv("VAJRA_CLIENT_INACTIVITY_TIMEOUT_SECONDS", "60")
    monkeypatch.setenv("VAJRA_CLIENT_ABSOLUTE_LIFETIME_SECONDS", "120")

    base_time = time.time()
    fake_now = [base_time]

    with patch("backend.app.core.auth.session_store.time.time", side_effect=lambda: fake_now[0]), \
         patch("backend.app.core.auth.auth.time.time", side_effect=lambda: fake_now[0]), \
         patch("backend.app.api.auth_routes.time.time", side_effect=lambda: fake_now[0]), \
         patch("backend.app.api.auth_service.time.time", side_effect=lambda: fake_now[0]):
        with TestClient(app) as client:
            res = client.post(
                "/api/auth/login",
                json={"email": "owner-a@cafealpha.com", "password": "ClientAlphaPass#2026!", "tenant_id": "cafe_alpha"},
            )
            assert res.status_code == 200
            initial_inact = res.json()["session"]["inactivity_expires_at"]

            # Background polling (/session-status and GET /session) at +20s MUST NOT extend inactivity
            fake_now[0] = base_time + 20
            st = client.get("/api/auth/session-status?scope=owner")
            assert st.status_code == 200
            assert st.json()["authenticated"] is True
            assert st.json()["session"]["inactivity_expires_at"] == pytest.approx(initial_inact, abs=1.0)

            # Explicit Stay Signed In (/auth/extend) at +45s extends inactivity (clamped to absolute 120s)
            fake_now[0] = base_time + 45
            ext = client.post("/api/auth/extend?scope=owner")
            assert ext.status_code == 200
            assert ext.json()["session"]["inactivity_expires_at"] == pytest.approx(base_time + 105, abs=1.0)

            # At +121s (past absolute 120s), session is expired even if we try /auth/extend or /auth/refresh
            fake_now[0] = base_time + 121
            assert client.get("/api/auth/session").status_code == 401
            assert client.post("/api/auth/extend?scope=owner").status_code == 401
            assert client.post("/api/auth/refresh?scope=owner").status_code == 401


def test_refresh_token_rotation_and_reuse_detection_revokes_family(auth_env):
    with TestClient(app) as client:
        res = client.post(
            "/api/auth/login",
            json={"email": "owner-a@cafealpha.com", "password": "ClientAlphaPass#2026!", "tenant_id": "cafe_alpha"},
        )
        assert res.status_code == 200
        old_refresh = client.cookies.get(OWNER_REFRESH_COOKIE)
        assert old_refresh

        # Valid refresh rotates tokens
        r1 = client.post("/api/auth/refresh?scope=owner")
        assert r1.status_code == 200
        new_refresh = client.cookies.get(OWNER_REFRESH_COOKIE)
        assert new_refresh and new_refresh != old_refresh

        # Session still works with rotated access cookie
        assert client.get("/api/auth/session").status_code == 200

        # Replay old refresh token: 1st within 1.5s grace returns 409; subsequent replay revokes family (401)
        client.cookies.set(OWNER_REFRESH_COOKIE, old_refresh)
        r_grace = client.post("/api/auth/refresh?scope=owner")
        assert r_grace.status_code == 409
        r_reuse = client.post("/api/auth/refresh?scope=owner")
        assert r_reuse.status_code == 401

        # Even the previously valid rotated session is now revoked
        assert client.get("/api/auth/session").status_code == 401


def test_manual_logout_and_cross_tenant_isolation_and_valkey_outage(auth_env, monkeypatch):
    with TestClient(app) as client:
        res = client.post(
            "/api/auth/login",
            json={"email": "owner-a@cafealpha.com", "password": "ClientAlphaPass#2026!", "tenant_id": "cafe_alpha"},
        )
        assert res.status_code == 200
        saved_cookie = client.cookies.get(OWNER_COOKIE)

        # Cross-tenant access denied
        assert client.get("/api/businesses/cafe_beta/shared-profile").status_code == 403
        # Super Admin endpoint denied for client session
        assert client.get("/api/platform/tenants").status_code == 403

        # Valkey outage fails closed (503) — never bypasses auth
        monkeypatch.setattr(rls, "get_redis_client", lambda: None)
        assert client.get("/api/auth/session").status_code == 503
        monkeypatch.undo()

        # Manual logout revokes session
        r_out = client.post("/api/auth/logout?scope=owner")
        assert r_out.status_code == 200
        assert r_out.json()["authenticated"] is False

        # Old token cannot access protected APIs
        client.cookies.set(OWNER_COOKIE, saved_cookie)
        assert client.get("/api/auth/session").status_code == 401


def test_concurrent_refresh_grace_and_legacy_session_migration(auth_env):
    import hashlib
    import os
    from pathlib import Path
    from scripts.migrate_auth_sessions import migrate_database

    store = auth_env["store"]
    owner_a = auth_env["owner_a"]

    # 1. Legacy session without session_id / last_activity_at / absolute_expires_at is rejected
    legacy_raw = "legacy_pre_upgrade_token_123456"
    legacy_hash = hashlib.sha256(legacy_raw.encode("ascii")).hexdigest()
    now = time.time()
    with store._connect() as db:
        db.execute(
            """
            INSERT INTO sessions (token_hash, user_id, active_tenant_id, created_at, expires_at, revoked_at, session_id, last_activity_at, absolute_expires_at)
            VALUES (?, ?, 'cafe_alpha', ?, ?, NULL, '', NULL, NULL)
            """,
            (legacy_hash, owner_a["id"], now, now + 28800),
        )
        db.commit()

    with TestClient(app, base_url="https://testserver") as https_client:
        # In production/staging, unmigrated legacy sessions are rejected immediately
        with patch.dict(os.environ, {"ENVIRONMENT": "production"}):
            https_client.cookies.set(OWNER_COOKIE, legacy_raw)
            assert https_client.get("/api/auth/session").status_code == 401

    with TestClient(app) as client:
        # Migration script is idempotent and revokes unvisited legacy rows
        legacy_raw_2 = "legacy_pre_upgrade_token_abcdef"
        legacy_hash_2 = hashlib.sha256(legacy_raw_2.encode("ascii")).hexdigest()
        with store._connect() as db:
            db.execute(
                """
                INSERT INTO sessions (token_hash, user_id, active_tenant_id, created_at, expires_at, revoked_at, session_id, last_activity_at, absolute_expires_at)
                VALUES (?, ?, 'cafe_alpha', ?, ?, NULL, '', NULL, NULL)
                """,
                (legacy_hash_2, owner_a["id"], now, now + 28800),
            )
            db.commit()
        db_file = Path(os.environ["REVIEW_DB_PATH"])
        res1 = migrate_database(db_file)
        assert res1["legacy_sessions_revoked"] >= 1
        res2 = migrate_database(db_file)
        assert res2["added_columns"] == []
        assert res2["legacy_sessions_found"] == 0

    # 2. Simultaneous refresh within 1.5s grace returns 409 without revoking active rotated family
    with TestClient(app) as client:
        login_res = client.post(
            "/api/auth/login",
            json={"email": "owner-a@cafealpha.com", "password": "ClientAlphaPass#2026!", "tenant_id": "cafe_alpha"},
        )
        assert login_res.status_code == 200
        old_refresh = client.cookies.get(OWNER_REFRESH_COOKIE)

        r1 = client.post("/api/auth/refresh?scope=owner")
        assert r1.status_code == 200
        new_refresh = client.cookies.get(OWNER_REFRESH_COOKIE)

        # Simultaneous second tab with old_refresh within 1.5s gets 409, does NOT revoke new_refresh
        client.cookies.set(OWNER_REFRESH_COOKIE, old_refresh)
        r_conc = client.post("/api/auth/refresh?scope=owner")
        assert r_conc.status_code == 409

        # Active rotated session still works!
        assert client.get("/api/auth/session").status_code == 200

        # A third replay with old_refresh immediately revokes the family (401)
        client.cookies.set(OWNER_REFRESH_COOKIE, old_refresh)
        r_replay = client.post("/api/auth/refresh?scope=owner")
        assert r_replay.status_code == 401
        assert client.get("/api/auth/session").status_code == 401

