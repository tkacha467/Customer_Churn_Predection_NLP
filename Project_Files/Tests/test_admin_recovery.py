"""FastAPI + SQLite recovery tests with deterministic time and no outbound mail."""

import asyncio
import json
import os
import re
import secrets
import sys
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from redis.exceptions import WatchError

from backend.app.core import email_delivery
from backend.app.core.auth import admin_recovery as recovery
from backend.app.core.auth.admin_policy import SUPER_ADMIN_EMAIL, QR_AUTH
from backend.app.core.auth.auth import get_store, hash_password, hash_token, verify_password
from backend.app.main import app

REQUEST = "/api/auth/admin/recovery/request"
RESET = "/api/auth/admin/recovery/reset"


class ValkeyDouble:
    """Tiny transactional test double for the exact commands used by recovery."""

    def __init__(self):
        self.values = {}
        self.expires = {}
        self.now = 0
        self.conflict = False

    def pipeline(self, transaction):
        assert transaction
        return Pipeline(self)

    async def set(self, key, value, nx=False, ex=None, xx=False, keepttl=False):
        old = await self.get(key)
        if (nx and old is not None) or (xx and old is None):
            return False
        self.values[key] = value
        if not keepttl:
            self.expires[key] = self.now + ex
        return True

    async def ttl(self, key):
        return self.expires[key] - self.now

    async def get(self, key):
        if self.expires.get(key, self.now + 1) <= self.now:
            await self.delete(key)
        return self.values.get(key)

    async def delete(self, key):
        self.expires.pop(key, None)
        return int(self.values.pop(key, None) is not None)

    async def incr(self, key):
        self.values[key] = (await self.get(key) or 0) + 1
        return self.values[key]

    async def expire(self, key, seconds, nx):
        assert nx
        self.expires.setdefault(key, self.now + seconds)
        return True


class Pipeline:
    def __init__(self, db):
        self.db = db
        self.commands = []
        self.watched = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        pass

    async def watch(self, key):
        self.watched = key

    def multi(self):
        assert self.watched

    async def get(self, key):
        return await self.db.get(key)

    def __getattr__(self, command):
        return lambda *a, **kw: self.commands.append((getattr(self.db, command), a, kw))

    async def execute(self):
        if self.watched and self.db.conflict:
            self.db.conflict = False
            await self.db.delete(self.watched)
            raise WatchError()
        return [await fn(*a, **kw) for fn, a, kw in self.commands]


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("REVIEW_DB_PATH", str(tmp_path / "recovery.sqlite3"))
    monkeypatch.setenv("VAJRA_OTP_HMAC_SECRET", secrets.token_hex(32))
    monkeypatch.setenv("ALERT_RECIPIENT_EMAIL", "unapproved@example.org")
    monkeypatch.delenv("TRUSTED_PROXIES", raising=False)
    store = get_store()
    old = secrets.token_urlsafe(24)
    user = store.create_user(SUPER_ADMIN_EMAIL, hash_password(old), is_platform_admin=1)
    db = ValkeyDouble()
    messages = []
    monkeypatch.setattr(recovery, "get_redis_client", lambda: db)
    monkeypatch.setattr(recovery, "send_email", lambda **msg: messages.append(msg))
    return SimpleNamespace(db=db, store=store, user=user, old=old, new=secrets.token_urlsafe(24),
                           client=TestClient(app, base_url="https://testserver"), messages=messages)


def issue(env):
    res = env.client.post(REQUEST, json={})
    assert res.status_code == 200, res.text
    assert res.headers["cache-control"] == "no-store"
    message = env.messages[-1]
    assert message["recipient"] == SUPER_ADMIN_EMAIL
    otp = re.search(r"\b[0-9]{6}\b", message["body"])[0]
    assert set(res.json()) == {"challenge_id"}
    return {**res.json(), "otp": otp, "new_password": env.new}


def session(store, user_id):
    token = secrets.token_hex(32)
    store.create_session(hash_token(token), user_id, "default_business", time.time() + 1200)
    return token


def test_otp_is_bound_hashed_consumed_and_revokes_only_admin(env, monkeypatch, caplog):
    old_sessions = [session(env.store, env.user["id"]) for _ in range(2)]
    owner = env.store.create_user("other@example.org", hash_password(env.old))
    other = session(env.store, owner["id"])
    monkeypatch.setattr(recovery.secrets, "randbelow", lambda n: 42)
    data = issue(env)
    assert data["otp"] == "000042"
    assert all(key.startswith("vajra:auth:v1:") for key in env.db.values)
    assert not any(key.startswith(QR_AUTH) for key in env.db.values)
    for sensitive in (env.old, env.new, env.user["password_hash"], SUPER_ADMIN_EMAIL, '"000042"'):
        assert sensitive not in json.dumps(env.db.values)
    res = env.client.post(RESET, json=data)
    assert res.status_code == 200 and "set-cookie" not in res.headers
    assert "000042" not in res.text + caplog.text
    updated = env.store.get_user_by_id(env.user["id"])
    assert updated["password_hash"].startswith("scrypt$")
    assert verify_password(env.new, updated["password_hash"])
    assert not verify_password(env.old, updated["password_hash"])
    for token in old_sessions:
        assert env.store.get_session(hash_token(token))["revoked_at"]
        assert env.client.get("/api/auth/session", headers={"Authorization": "Bearer " + token}).status_code == 401
    assert env.store.get_session(hash_token(other))["revoked_at"] is None
    assert env.client.post(RESET, json=data).status_code == 400
    assert env.store.create_session(hash_token("stale"), env.user["id"], "default_business",
                                    time.time() + 60, expected_password_hash=env.user["password_hash"]) is None


def test_attempt_limit_cannot_be_extended(env):
    data = issue(env)
    wrong = {**data, "otp": f"{(int(data['otp']) + 1) % 1000000:06}"}
    for _ in range(5):
        assert env.client.post(RESET, json=wrong).status_code == 400
    assert env.client.post(RESET, json=data).status_code == 400
    assert env.store.get_user_by_id(env.user["id"])["password_hash"] == env.user["password_hash"]


def test_resend_replaces_and_ttl_does_not_slide(env):
    original = issue(env)
    env.db.now = 59
    res = env.client.post(REQUEST, json={})
    assert res.status_code == 429 and res.headers["retry-after"] == "1"
    assert len(env.messages) == 1
    env.db.now = 60
    data = issue(env)
    assert env.client.post(RESET, json=original).status_code == 400
    env.db.now = 359
    wrong = {**data, "otp": "999999" if data["otp"] != "999999" else "888888"}
    assert env.client.post(RESET, json=wrong).status_code == 400
    env.db.now = 360
    assert env.client.post(RESET, json=data).status_code == 400


def test_ip_and_account_limits_are_independent(env, monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXIES", "*")
    for i in range(5):
        issue(env)
        env.db.now += 60
    assert env.client.post(REQUEST, json={}).headers["retry-after"] == "600"
    res = env.client.post(REQUEST, json={}, headers={"X-Forwarded-For": "192.0.2.1"})
    assert res.status_code == 429 and res.headers["retry-after"] == "3300"
    assert len(env.messages) == 5
    data = {"challenge_id": "0" * 32, "otp": "000001", "new_password": env.new}
    for i in range(11):
        assert env.client.post(RESET, json=data).status_code == (400 if i < 10 else 429)
    for i in range(11):
        res = env.client.post(RESET, json=data, headers={"X-Forwarded-For": f"192.0.2.{i+1}"})
        assert res.status_code == (400 if i < 10 else 429)


def test_invalid_inputs_no_registration_or_arbitrary_mail(env):
    for payload in ({"email": "owner@example.org"}, {"recipient": SUPER_ADMIN_EMAIL},
                    {"namespace": "qr"}, {"subject": "spam", "body": "message"}):
        assert env.client.post(REQUEST, json=payload).status_code == 422
    assert not env.messages
    assert env.client.post("/api/auth/register", json={}).status_code in (404, 405)
    data = issue(env)
    for key, value in (("new_password", "short"), ("otp", "12345"), ("otp", "１２３４５６")):
        res = env.client.post(RESET, json={**data, key: value})
        assert res.status_code == 422
        assert data["otp"] not in res.text and env.new not in res.text


@pytest.mark.parametrize("change", ["disabled", "role", "deleted", "password", "race"])
def test_identity_changes_and_concurrent_consumption_fail_closed(env, change):
    data = issue(env)
    if change == "race":
        env.db.conflict = True
    elif change == "disabled":
        env.store.set_user_active(env.user["id"], False)
    elif change == "password":
        env.store.update_user_password(env.user["id"], hash_password(secrets.token_urlsafe(20)))
    else:
        with env.store._connect() as conn:
            conn.execute("DELETE FROM users" if change == "deleted" else "UPDATE users SET is_platform_admin=0")
    assert env.client.post(RESET, json=data).status_code in (400, 503)
    if change in ("disabled", "role", "deleted"):
        assert env.client.post(REQUEST, json={}).status_code == 503
        assert len(env.messages) == 1
    user = env.store.get_user_by_id(env.user["id"])
    assert not user or not verify_password(env.new, user["password_hash"])


def test_unavailable_store_secret_and_provider_fail_closed(env, monkeypatch, caplog):
    with monkeypatch.context() as m:
        m.delenv("VAJRA_OTP_HMAC_SECRET")
        assert env.client.post(REQUEST, json={}).status_code == 503
    data = issue(env)
    with monkeypatch.context() as m:
        m.setattr(recovery, "get_redis_client", lambda: None)
        assert env.client.post(REQUEST, json={}).status_code == 503
        assert env.client.post(RESET, json=data).status_code == 503
    env.db.now = 61
    def failed(**msg):
        raise RuntimeError("private-provider-detail " + msg["body"])
    monkeypatch.setattr(recovery, "send_email", failed)
    res = env.client.post(REQUEST, json={})
    assert res.status_code == 503 and "private-provider-detail" not in res.text + caplog.text
    assert env.client.post(RESET, json=data).status_code == 400
    assert not any(isinstance(v, str) and v.startswith("[") for v in env.db.values.values())


def test_session_revocation_failure_rolls_back_password(env):
    token = session(env.store, env.user["id"])
    with env.store._connect() as conn:
        conn.execute("""CREATE TRIGGER reject_revoke BEFORE UPDATE ON sessions
                     BEGIN SELECT RAISE(ABORT, 'rollback test'); END""")
    data = issue(env)
    assert env.client.post(RESET, json=data).status_code == 503
    assert env.store.get_user_by_id(env.user["id"])["password_hash"] == env.user["password_hash"]
    assert env.store.get_session(hash_token(token))["revoked_at"] is None
    assert env.client.post(RESET, json=data).status_code == 400


def test_public_http_rejected_and_other_admin_denied(env, monkeypatch):
    unapproved = env.store.create_user("other@example.org", hash_password(env.old), is_platform_admin=1)
    token = session(env.store, unapproved["id"])
    headers = {"Authorization": "Bearer " + token}
    assert env.client.get("/api/platform/tenants", headers=headers).status_code in (401, 403)
    assert not env.client.get("/api/auth/session-status?scope=admin", headers=headers).json()["authenticated"]
    assert env.client.post("/api/auth/login", json={"email": unapproved["email"], "password": env.old}).status_code == 401
    monkeypatch.setenv("OWNER_PASSWORD", env.old)
    assert env.client.post("/api/auth/login", json={"password": env.old}).status_code == 401
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.delenv("VALKEY_URL", raising=False)
    http = TestClient(app)
    for path in (REQUEST, RESET, "/api/auth/login"):
        assert http.post(path, json={}, headers={"X-Forwarded-Proto": "https"}).status_code == 403
    assert not env.messages


@pytest.mark.parametrize("port", [465, 587])
def test_smtp_aliases_tls_and_failure_redaction(monkeypatch, port):
    for name in ("SMTP_USERNAME", "SMTP_USER", "SMTP_PASSWORD", "SMTP_PASS", "SMTP_SECURE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("VAJRA_EMAIL_PROVIDER", "smtp")
    monkeypatch.setenv("SMTP_PORT", str(port))
    monkeypatch.setenv("GMAIL_USER", "sender@example.org")
    secret = secrets.token_urlsafe()
    monkeypatch.setenv("GMAIL_APP_PASSWORD", secret)
    conn = MagicMock()
    smtp = conn.return_value.__enter__.return_value
    smtp.send_message.return_value = {}
    monkeypatch.setattr(email_delivery.smtplib, "SMTP_SSL" if port == 465 else "SMTP", conn)
    email_delivery.send_email(recipient=SUPER_ADMIN_EMAIL, subject="Test", body="private")
    if port == 587:
        smtp.starttls.assert_called_once()
        assert smtp.method_calls[0][0] == "starttls"
    else:
        assert conn.call_args.kwargs["context"].check_hostname
    smtp.login.assert_called_once_with("sender@example.org", secret)
    assert smtp.send_message.call_args.kwargs["to_addrs"] == [SUPER_ADMIN_EMAIL]
    smtp.send_message.side_effect = ValueError(secret)
    with pytest.raises(RuntimeError) as error:
        email_delivery.send_email(recipient=SUPER_ADMIN_EMAIL, subject="Test", body="private")
    assert secret not in str(error.value)


def test_ses_acceptance_required_and_no_mock_fallback(monkeypatch):
    monkeypatch.setenv("MOCK_EMAIL_TRANSPORT", "true")
    monkeypatch.setenv("VAJRA_EMAIL_PROVIDER", "ses")
    monkeypatch.setenv("AWS_REGION", "ap-south-1")
    monkeypatch.setenv("SES_FROM_EMAIL", "verified@example.org")
    sdk = MagicMock()
    monkeypatch.setitem(sys.modules, "boto3", sdk)
    monkeypatch.setitem(sys.modules, "botocore.config", SimpleNamespace(Config=MagicMock()))
    send = sdk.client.return_value.send_email
    send.return_value = {"MessageId": "accepted"}
    email_delivery.send_email(recipient=SUPER_ADMIN_EMAIL, subject="Test", body="private")
    assert send.call_args.kwargs["Destination"] == {"ToAddresses": [SUPER_ADMIN_EMAIL]}
    send.return_value = {}
    with pytest.raises(RuntimeError):
        email_delivery.send_email(recipient=SUPER_ADMIN_EMAIL, subject="Test", body="private")
    monkeypatch.setenv("VAJRA_EMAIL_PROVIDER", "mock")
    with pytest.raises(RuntimeError):
        email_delivery.send_email(recipient=SUPER_ADMIN_EMAIL, subject="Test", body="private")


@pytest.mark.skipif(not os.getenv("REDIS_URL"), reason="Requires isolated Valkey (configured in CI)")
def test_live_valkey_only_one_concurrent_reset_can_commit(env, monkeypatch):
    from backend.app.core.auth.login_rate_limit_store import get_redis_client
    monkeypatch.setattr(recovery, "get_redis_client", get_redis_client)

    async def run():
        ip = "192.0.2.10"
        sends = await asyncio.gather(*(
            recovery.issue_code(env.store, f"192.0.2.{i}") for i in range(1, 7)
        ), return_exceptions=True)
        assert len(env.messages) == 1
        assert sum(isinstance(e, HTTPException) and e.status_code == 429 for e in sends) == 5
        challenge, = (item for item in sends if isinstance(item, str))
        otp = re.search(r"\b[0-9]{6}\b", env.messages[0]["body"])[0]
        results = await asyncio.gather(*(
            recovery.reset_with_code(env.store, ip, challenge, otp, env.new) for _ in range(5)
        ), return_exceptions=True)
        assert results.count(None) == 1
        assert sum(isinstance(e, HTTPException) and e.status_code == 400 for e in results) == 4

        # Separate account HMAC in the isolated test store, no time manipulation.
        monkeypatch.setenv("VAJRA_OTP_HMAC_SECRET", secrets.token_hex(32))
        challenge = await recovery.issue_code(env.store, ip)
        otp = re.search(r"\b[0-9]{6}\b", env.messages[-1]["body"])[0]
        wrong = f"{(int(otp) + 1) % 1000000:06d}"
        failed = await asyncio.gather(*(
            recovery.reset_with_code(env.store, f"192.0.2.{i}", challenge, wrong, env.old)
            for i in range(1, 6)
        ), return_exceptions=True)
        assert all(isinstance(e, HTTPException) and e.status_code == 400 for e in failed)
        with pytest.raises(HTTPException) as denied:
            await recovery.reset_with_code(env.store, ip, challenge, otp, env.old)
        assert denied.value.status_code == 400
        assert verify_password(env.new, env.store.get_user_by_id(env.user["id"])["password_hash"])

    asyncio.run(run())


def test_correct_fifth_attempt_and_sign_in_with_new_password(env, monkeypatch):
    from backend.app.core.auth import login_rate_limit_store as limiter
    from unittest.mock import AsyncMock

    # Exercise actual credential verification and session issuance with a healthy gate.
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.delenv("VALKEY_URL", raising=False)
    client = SimpleNamespace(eval=AsyncMock(side_effect=[
        [1, "admitted", 0, 0], [0, 0], [1, "admitted", 0, 0], 1,
    ]))
    monkeypatch.setattr(limiter, "get_redis_client", lambda: client)
    data = issue(env)
    wrong = {**data, "otp": "999999" if data["otp"] != "999999" else "888888"}
    for _ in range(4):
        assert env.client.post(RESET, json=wrong).status_code == 400
    assert env.client.post(RESET, json=data).status_code == 200
    login = {"email": SUPER_ADMIN_EMAIL, "password": env.old, "session_scope": "admin"}
    assert env.client.post("/api/auth/login", json=login).status_code == 401
    res = env.client.post("/api/auth/login", json={**login, "password": env.new})
    assert res.status_code == 200 and res.json()["user"]["is_platform_admin"]
    assert "Secure" in res.headers["set-cookie"] and "HttpOnly" in res.headers["set-cookie"]
    assert env.client.get("/api/auth/session-status?scope=admin").json()["authenticated"]
    assert all(key.startswith("vajra:auth:v1:login:") for key in client.eval.call_args_list[0].args[2:7])


def test_login_outage_and_spoofed_origin_fail_closed(env, monkeypatch):
    from backend.app.core.auth import login_rate_limit_store as limiter
    from unittest.mock import AsyncMock

    res = env.client.post(REQUEST, json={}, headers={"Origin": "https://wrong.invalid"})
    assert res.status_code == 403 and not env.messages
    monkeypatch.setenv("REDIS_FAILURE_POLICY", "fail_open")
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.delenv("VALKEY_URL", raising=False)
    monkeypatch.setenv("SECURITY_HMAC_SECRET", secrets.token_hex(32))
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "valid-site-key")
    login = {"email": SUPER_ADMIN_EMAIL, "password": env.old, "session_scope": "admin"}
    for effects in [None, [ConnectionError()], [[1, "admitted", 0, 0], ConnectionError()]]:
        client = SimpleNamespace(eval=AsyncMock(side_effect=effects)) if effects else None
        monkeypatch.setattr(limiter, "get_redis_client", lambda: client)
        res = env.client.post("/api/auth/login", json=login)
        assert res.status_code == 503 and "set-cookie" not in res.headers

def test_production_login_requires_approved_role_and_real_credentials(env, monkeypatch):
    from backend.app.core.auth import login_rate_limit_store as limiter
    from unittest.mock import AsyncMock

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.delenv("VALKEY_URL", raising=False)
    monkeypatch.setenv("SECURITY_HMAC_SECRET", secrets.token_hex(32))
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "valid-site-key")
    monkeypatch.setenv("OWNER_PASSWORD", env.old)
    async def healthy(script, *args):
        if script == limiter.LUA_PRE_VERIFICATION_GATE:
            return [1, "admitted", 0, 0]
        return [0, 0] if script == limiter.LUA_RECORD_FAILURE else 1
    stub = SimpleNamespace(eval=AsyncMock(side_effect=healthy))
    monkeypatch.setattr(limiter, "get_redis_client", lambda: stub)
    other = env.store.create_user("developer@example.org", hash_password(env.old), is_platform_admin=1)
    for payload in ({"password": env.old}, {"email": other["email"], "password": env.old},
                    {"email": "owner@nastaghar.com", "password": env.old}):
        res = env.client.post("/api/auth/login", json={**payload, "session_scope": "admin"})
        assert res.status_code == 401 and "set-cookie" not in res.headers
    approved = {"email": SUPER_ADMIN_EMAIL, "password": env.old, "session_scope": "admin"}
    assert env.client.post("/api/auth/login", json=approved).status_code == 200
    assert env.client.get("/api/platform/tenants").status_code == 200
    with env.store._connect() as conn:
        conn.execute("UPDATE users SET is_platform_admin=0 WHERE id=?", (env.user["id"],))
    assert env.client.get("/api/platform/tenants").status_code == 403
    assert env.client.post("/api/auth/login", json=approved).status_code == 403
