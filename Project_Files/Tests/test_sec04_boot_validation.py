"""
Tests for SEC-04 boot-time security environment validation.
Verifies strict startup validation for staging and production, and safe development fallback.
"""
import pytest
from backend.app.main import validate_environment_config


def test_dev_and_test_environments_bypass_strict_checks(monkeypatch):
    """Development and test environments should not fail even with minimal config."""
    monkeypatch.setenv("ENVIRONMENT", "development")
    validate_environment_config("development")

    monkeypatch.setenv("ENVIRONMENT", "test")
    validate_environment_config("test")


def test_valid_staging_configuration_passes(monkeypatch):
    """A fully configured staging environment passes startup validation."""
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "super-secret-session-key-at-least-32-chars-long")
    monkeypatch.setenv("REDIS_URL", "redis://staging-valkey.internal:6379/0")
    monkeypatch.setenv("SECURITY_HMAC_SECRET", "super-secret-hmac-key-at-least-32-chars-long")
    monkeypatch.setenv("REDIS_FAILURE_POLICY", "fail_closed")
    monkeypatch.setenv("TURNSTILE_ENABLED", "true")
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "0x4AAAAAAAValidStagingSiteKey")
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "0x4AAAAAAAValidStagingSecretKey")
    monkeypatch.setenv("TURNSTILE_ALLOWED_HOSTNAMES", "staging.nastaghar.com")
    monkeypatch.setenv("TURNSTILE_VERIFY_URL", "https://challenges.cloudflare.com/turnstile/v0/siteverify")

    validate_environment_config("staging")


def test_valid_production_configuration_passes(monkeypatch):
    """A fully configured production environment passes startup validation."""
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "production-session-key-at-least-32-characters-long")
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_SECRET", "production-customer-session-secret-32-chars!!")
    monkeypatch.setenv("REDIS_URL", "rediss://prod-valkey-cluster.internal:6379/0")
    monkeypatch.setenv("SECURITY_HMAC_SECRET", "production-hmac-secret-at-least-32-characters-long")
    monkeypatch.setenv("REDIS_FAILURE_POLICY", "fail_closed")
    monkeypatch.setenv("TURNSTILE_ENABLED", "true")
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "0x4AAAAAAAValidProdSiteKey")
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "0x4AAAAAAAValidProdSecretKey")
    monkeypatch.setenv("TURNSTILE_ALLOWED_HOSTNAMES", "app.nastaghar.com")
    monkeypatch.setenv("TURNSTILE_VERIFY_URL", "https://challenges.cloudflare.com/turnstile/v0/siteverify")
    monkeypatch.setenv("OWNER_PASSWORD", "SuperSecureLongProductionPassword123!")
    monkeypatch.setenv("CORS_ORIGINS", "https://app.nastaghar.com")
    monkeypatch.setenv("REVIEW_DB_PATH", "/data/prod/reviews.sqlite3")
    monkeypatch.setenv("BUSINESS_LINKS_PATH", "/data/prod/links.json")
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_SECRET", "prod-customer-session-key-at-least-64-chars-random-secret-key-0001")

    validate_environment_config("production")


def test_production_missing_customer_session_secret_rejected(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "production-session-key-at-least-32-characters-long")
    monkeypatch.setenv("REDIS_URL", "rediss://prod-valkey-cluster.internal:6379/0")
    monkeypatch.setenv("SECURITY_HMAC_SECRET", "production-hmac-secret-at-least-32-characters-long")
    monkeypatch.setenv("REDIS_FAILURE_POLICY", "fail_closed")
    monkeypatch.setenv("TURNSTILE_ENABLED", "true")
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "0x4AAAAAAAValidProdSiteKey")
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "0x4AAAAAAAValidProdSecretKey")
    monkeypatch.setenv("TURNSTILE_ALLOWED_HOSTNAMES", "app.nastaghar.com")
    monkeypatch.setenv("TURNSTILE_VERIFY_URL", "https://challenges.cloudflare.com/turnstile/v0/siteverify")
    monkeypatch.setenv("OWNER_PASSWORD", "SuperSecureLongProductionPassword123!")
    monkeypatch.setenv("CORS_ORIGINS", "https://app.nastaghar.com")
    monkeypatch.setenv("REVIEW_DB_PATH", "/data/prod/reviews.sqlite3")
    monkeypatch.setenv("BUSINESS_LINKS_PATH", "/data/prod/links.json")
    monkeypatch.delenv("PRODUCT_A_CUSTOMER_SESSION_SECRET", raising=False)
    monkeypatch.delenv("CUSTOMER_SESSION_SECRET", raising=False)

    with pytest.raises(RuntimeError, match="PRODUCT_A_CUSTOMER_SESSION_SECRET"):
        validate_environment_config("production")


def test_staging_missing_session_secret(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "short")
    with pytest.raises(RuntimeError, match="OWNER_SESSION_SECRET must contain at least 32 characters"):
        validate_environment_config("staging")


def test_staging_missing_redis_url(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "super-secret-session-key-at-least-32-chars-long")
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.delenv("VALKEY_URL", raising=False)
    with pytest.raises(RuntimeError, match="REDIS_URL must be configured"):
        validate_environment_config("staging")


def test_staging_missing_hmac_secret(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "super-secret-session-key-at-least-32-chars-long")
    monkeypatch.setenv("REDIS_URL", "redis://staging-valkey.internal:6379/0")
    monkeypatch.delenv("SECURITY_HMAC_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="SECURITY_HMAC_SECRET must contain at least 32 characters"):
        validate_environment_config("staging")


def test_staging_rejects_fail_open_redis_policy(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "super-secret-session-key-at-least-32-chars-long")
    monkeypatch.setenv("REDIS_URL", "redis://staging-valkey.internal:6379/0")
    monkeypatch.setenv("SECURITY_HMAC_SECRET", "super-secret-hmac-key-at-least-32-chars-long")
    monkeypatch.setenv("REDIS_FAILURE_POLICY", "fail_open")
    with pytest.raises(RuntimeError, match="REDIS_FAILURE_POLICY must be set to 'fail_closed'"):
        validate_environment_config("staging")


def test_staging_rejects_disabled_turnstile(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "super-secret-session-key-at-least-32-chars-long")
    monkeypatch.setenv("REDIS_URL", "redis://staging-valkey.internal:6379/0")
    monkeypatch.setenv("SECURITY_HMAC_SECRET", "super-secret-hmac-key-at-least-32-chars-long")
    monkeypatch.setenv("REDIS_FAILURE_POLICY", "fail_closed")
    monkeypatch.setenv("TURNSTILE_ENABLED", "false")
    with pytest.raises(RuntimeError, match="TURNSTILE_ENABLED must be explicitly enabled"):
        validate_environment_config("staging")


def test_staging_missing_turnstile_site_key(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "super-secret-session-key-at-least-32-chars-long")
    monkeypatch.setenv("REDIS_URL", "redis://staging-valkey.internal:6379/0")
    monkeypatch.setenv("SECURITY_HMAC_SECRET", "super-secret-hmac-key-at-least-32-chars-long")
    monkeypatch.setenv("REDIS_FAILURE_POLICY", "fail_closed")
    monkeypatch.setenv("TURNSTILE_ENABLED", "true")
    monkeypatch.delenv("TURNSTILE_SITE_KEY", raising=False)
    with pytest.raises(RuntimeError, match="TURNSTILE_SITE_KEY must be configured"):
        validate_environment_config("staging")


def test_staging_missing_turnstile_secret_key(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "super-secret-session-key-at-least-32-chars-long")
    monkeypatch.setenv("REDIS_URL", "redis://staging-valkey.internal:6379/0")
    monkeypatch.setenv("SECURITY_HMAC_SECRET", "super-secret-hmac-key-at-least-32-chars-long")
    monkeypatch.setenv("REDIS_FAILURE_POLICY", "fail_closed")
    monkeypatch.setenv("TURNSTILE_ENABLED", "true")
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "valid-site-key")
    monkeypatch.delenv("TURNSTILE_SECRET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="TURNSTILE_SECRET_KEY must be configured"):
        validate_environment_config("staging")


def test_staging_missing_turnstile_hostnames(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "super-secret-session-key-at-least-32-chars-long")
    monkeypatch.setenv("REDIS_URL", "redis://staging-valkey.internal:6379/0")
    monkeypatch.setenv("SECURITY_HMAC_SECRET", "super-secret-hmac-key-at-least-32-chars-long")
    monkeypatch.setenv("REDIS_FAILURE_POLICY", "fail_closed")
    monkeypatch.setenv("TURNSTILE_ENABLED", "true")
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "valid-site-key")
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "valid-secret-key")
    monkeypatch.delenv("TURNSTILE_ALLOWED_HOSTNAMES", raising=False)
    with pytest.raises(RuntimeError, match="TURNSTILE_ALLOWED_HOSTNAMES must be configured"):
        validate_environment_config("staging")


def test_staging_insecure_turnstile_verify_url(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "super-secret-session-key-at-least-32-chars-long")
    monkeypatch.setenv("REDIS_URL", "redis://staging-valkey.internal:6379/0")
    monkeypatch.setenv("SECURITY_HMAC_SECRET", "super-secret-hmac-key-at-least-32-chars-long")
    monkeypatch.setenv("REDIS_FAILURE_POLICY", "fail_closed")
    monkeypatch.setenv("TURNSTILE_ENABLED", "true")
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "valid-site-key")
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "valid-secret-key")
    monkeypatch.setenv("TURNSTILE_ALLOWED_HOSTNAMES", "staging.nastaghar.com")
    monkeypatch.setenv("TURNSTILE_VERIFY_URL", "http://insecure-attacker.com/siteverify")
    with pytest.raises(RuntimeError, match="TURNSTILE_VERIFY_URL must use HTTPS"):
        validate_environment_config("staging")


def test_production_localhost_redis_rejected(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "production-session-key-at-least-32-characters-long")
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_SECRET", "production-customer-session-secret-32-chars!!")
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    monkeypatch.setenv("SECURITY_HMAC_SECRET", "production-hmac-secret-at-least-32-characters-long")
    monkeypatch.setenv("REDIS_FAILURE_POLICY", "fail_closed")
    monkeypatch.setenv("TURNSTILE_ENABLED", "true")
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "valid-site-key")
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "valid-secret-key")
    monkeypatch.setenv("TURNSTILE_ALLOWED_HOSTNAMES", "app.nastaghar.com")
    monkeypatch.delenv("ALLOW_LOCALHOST_REDIS_IN_PRODUCTION", raising=False)
    with pytest.raises(RuntimeError, match="Production REDIS_URL cannot point to localhost/127.0.0.1"):
        validate_environment_config("production")


def test_staging_login_rejects_dummy_turnstile_sitekeys_without_nameerror(tmp_path, monkeypatch):
    """
    Regression test for missing CF_DUMMY_FAIL_SITEKEY import in routes.py.
    Ensures POST /api/auth/login in staging fails closed with HTTP 503 when
    dummy site keys are configured instead of raising NameError.
    """
    from fastapi.testclient import TestClient
    from backend.app.main import app
    from backend.app.core.database.storage import ReviewStore
    from backend.app.core.auth.auth import _stores
    from backend.app.core.auth.security_store import (
        CF_DUMMY_PASS_SITEKEY,
        CF_DUMMY_FAIL_SITEKEY,
        reset_redis_client,
    )

    db_file = tmp_path / "staging_dummy_key_check.sqlite3"
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("REVIEW_DB_PATH", str(db_file))
    _stores.clear()
    _seed = ReviewStore(database_path=str(db_file))
    del _seed

    monkeypatch.setenv("ENVIRONMENT", "staging")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "staging-session-key-at-least-32-characters-long!!")
    monkeypatch.setenv("SECURITY_HMAC_SECRET", "staging-hmac-secret-at-least-32-characters-long!!")
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    monkeypatch.setenv("REDIS_FAILURE_POLICY", "fail_closed")
    monkeypatch.setenv("TURNSTILE_ENABLED", "true")
    monkeypatch.setenv("TRUSTED_PROXIES", "127.0.0.1")
    reset_redis_client()
    _stores.clear()

    client = TestClient(app, base_url="https://testserver")
    for bad_key in (CF_DUMMY_PASS_SITEKEY, CF_DUMMY_FAIL_SITEKEY):
        monkeypatch.setenv("TURNSTILE_SITE_KEY", bad_key)
        resp = client.post(
            "/api/auth/login",
            json={"email": "owner@example.com", "password": "Password123!"},
            headers={"Origin": "http://localhost:5173"},
        )
        assert resp.status_code == 503
        assert "unavailable" in resp.json()["detail"].lower()


def test_backend_alias_never_creates_duplicate_singletons():
    """Verify Backend.* and backend.* imports share identical module singletons in both orders."""
    import subprocess
    import sys

    # Even when Backend.app.core.security.security_shield submodule has been imported,
    # package-level re-exported singleton objects must retain exact identity.
    from Backend.app.core.security.security_shield import SecurityShield as B_ShieldCls
    from backend.app.core.security.security_shield import SecurityShield as b_ShieldCls
    assert B_ShieldCls is b_ShieldCls

    from backend.app.core.auth import auth as b_auth
    from Backend.app.core.auth import auth as B_auth
    from backend.app.api import service as b_svc
    from Backend.app.api import service as B_svc
    from backend.app.core.security import security_shield as b_shield
    from Backend.app.core.security import security_shield as B_shield
    from backend.app.core.security.security_shield import security_shield as b_mod_shield
    from Backend.app.core.security.security_shield import security_shield as B_mod_shield

    assert b_auth._stores is B_auth._stores
    assert b_svc.review_service is B_svc.review_service
    assert b_shield is B_shield
    assert b_shield is b_mod_shield
    assert b_mod_shield is B_mod_shield
    assert b_auth.__name__ == "backend.app.core.auth.auth"

    # Also verify reverse import order (Backend.* first) in fresh Python subprocesses
    script = (
        "from Backend.app.core.security.security_shield import SecurityShield as B_Cls\n"
        "from Backend.app.core.security import security_shield as B_sh\n"
        "from backend.app.core.security import security_shield as b_sh\n"
        "from Backend.app.core.auth import auth as B_auth\n"
        "from backend.app.core.auth import auth as b_auth\n"
        "from Backend.app.api import service as B_svc\n"
        "from backend.app.api import service as b_svc\n"
        "assert B_sh is b_sh\n"
        "assert B_auth._stores is b_auth._stores\n"
        "assert B_svc.review_service is b_svc.review_service\n"
        "assert b_auth.__name__ == 'backend.app.core.auth.auth'\n"
        "print('SUBPROCESS_SINGLETON_OK')\n"
    )
    res = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    assert "SUBPROCESS_SINGLETON_OK" in res.stdout
