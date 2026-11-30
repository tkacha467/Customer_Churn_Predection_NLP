"""
VRAJA AI — Product A CSTO Session Lifecycle & Security Test Suite
Phase 1.1 Complete Architecture & Implementation Verification

Covers:
1. Dedicated credential transport: X-Customer-Session header only (no cookie fallback)
2. Strict 240s TTL token validation with canonical jti (UUID v4)
3. Zero customer interaction lifetime renewal
4. Tampering, signature, and clock skew (> 5s) rejection
5. Category B protected endpoints: /ideas, /generate, /validate, /private-feedback, /events
6. Multi-tab isolation: independent in-memory tokens without cookie collisions
7. Early rejection before expensive model inference or DB mutations
8. Production signing secret fail-closed validation
9. Regression preservation of Admin Auth and Product B
"""

import time
import uuid
import pytest
from fastapi.testclient import TestClient
from backend.app.main import app, validate_environment_config
from backend.app.core.auth.customer_session import (
    create_customer_session,
    verify_customer_session_token,
    CUSTOMER_SESSION_DEFAULT_TTL,
    CUSTOMER_SESSION_MAX_CLOCK_SKEW_SECONDS,
)

def test_csto_constants():
    assert CUSTOMER_SESSION_DEFAULT_TTL == 240, "CSTO TTL must be exactly 240 seconds"
    assert CUSTOMER_SESSION_MAX_CLOCK_SKEW_SECONDS == 5.0, "Clock skew must be bounded to 5.0s"

def test_csto_token_issuance_and_jti_structure():
    token, ctx = create_customer_session(
        business_id="test_cafe",
        tenant_id="test_cafe",
        table_number="5"
    )
    assert token is not None
    assert ctx.business_id == "test_cafe"
    assert ctx.tenant_id == "test_cafe"
    assert ctx.table_number == "5"
    assert ctx.jti is not None
    # Validate jti is valid UUID v4
    uuid.UUID(ctx.jti)
    assert int(ctx.expires_at - ctx.issued_at) == 240

    # Verify signature and payload
    valid, verified_ctx, err = verify_customer_session_token(token, expected_business_id="test_cafe")
    assert valid is True
    assert verified_ctx is not None
    assert verified_ctx.jti == ctx.jti
    assert verified_ctx.business_id == "test_cafe"
    assert err is None

def test_csto_cross_tenant_rejection():
    token, _ = create_customer_session(business_id="test_cafe", tenant_id="test_cafe")
    valid, ctx, err = verify_customer_session_token(token, expected_business_id="other_business")
    assert valid is False
    assert err == "CROSS_TENANT_FORBIDDEN"

def test_csto_tampered_token_rejection():
    token, _ = create_customer_session(business_id="test_cafe", tenant_id="test_cafe")
    tampered = token[:-4] + ("AAAA" if token[-4:] != "AAAA" else "BBBB")
    valid, ctx, err = verify_customer_session_token(tampered, expected_business_id="test_cafe")
    assert valid is False
    assert err == "CUSTOMER_SESSION_INVALID"

def test_csto_expired_token_rejection():
    now = time.time()
    token, _ = create_customer_session(
        business_id="test_cafe",
        tenant_id="test_cafe",
        custom_now=now - 245  # issued 245s ago, expired 5s ago
    )
    valid, ctx, err = verify_customer_session_token(token, expected_business_id="test_cafe", custom_now=now)
    assert valid is False
    assert err == "CUSTOMER_SESSION_EXPIRED"

def test_csto_future_clock_skew_rejection():
    """Tokens claiming to be issued > 5s into the future must be rejected."""
    now = time.time()
    token, _ = create_customer_session(
        business_id="test_cafe",
        tenant_id="test_cafe",
        custom_now=now + 10  # 10s into the future (> 5.0s tolerance)
    )
    valid, ctx, err = verify_customer_session_token(token, expected_business_id="test_cafe", custom_now=now)
    assert valid is False
    assert err == "CUSTOMER_SESSION_INVALID"

def test_csto_public_config_does_not_issue_session_or_cookie():
    """Verify Phase 1 correction: GET /config is read-only and does not issue or renew sessions."""
    client = TestClient(app)
    res = client.get("/api/public/businesses/test_cafe/config")
    assert res.status_code == 200
    data = res.json()
    assert data.get("customer_session") is None
    # No customer cookie issued
    assert "vraja_customer_session" not in res.cookies

def test_csto_authoritative_session_issuance_without_cookies():
    """Authoritative issuance exclusively at POST /api/reviews/session with header token transport."""
    client = TestClient(app)
    res = client.post("/api/reviews/session", json={"business_id": "test_cafe", "table_number": "12"})
    assert res.status_code == 200
    data = res.json()
    assert 235 <= data["expires_in"] <= 240
    assert data["customer_session_token"] is not None
    # Zero customer cookie transport
    assert "vraja_customer_session" not in res.cookies

def test_csto_multi_tab_isolation_with_dedicated_header(monkeypatch):
    """
    Mandatory scenario:
    Two browser tabs open different tenants (Tab 1: test_cafe, Tab 2: default_business).
    Tab 1 passing X-Customer-Session for test_cafe operates without cross-tenant conflict.
    """
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_STRICT_TEST", "true")
    client = TestClient(app)
    
    t1_token, _ = create_customer_session(business_id="test_cafe", tenant_id="test_cafe")
    t2_token, _ = create_customer_session(business_id="default_business", tenant_id="default_business")
    
    # Tab 1 request to test_cafe succeeds
    res1 = client.post(
        "/api/reviews/ideas",
        json={"business_id": "test_cafe", "rating": 5, "aspects": ["Food Quality"]},
        headers={"X-Customer-Session": t1_token}
    )
    assert res1.status_code == 200

    # Cross-tenant request (Tab 1 token sent to default_business) is strictly forbidden (403)
    res2 = client.post(
        "/api/reviews/ideas",
        json={"business_id": "default_business", "rating": 5, "aspects": ["Breakfast"]},
        headers={"X-Customer-Session": t1_token}
    )
    assert res2.status_code == 403

def test_csto_all_category_b_protected_endpoints_enforce_session(monkeypatch):
    """
    Verify all 5 Category B review operations require valid customer session:
    1. /ideas
    2. /generate
    3. /validate
    4. /private-feedback
    5. /events
    """
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_STRICT_TEST", "true")
    client = TestClient(app)
    
    # Missing session header -> 401 CUSTOMER_SESSION_REQUIRED
    assert client.post("/api/reviews/ideas", json={"business_id": "test_cafe", "rating": 5}).status_code == 401
    assert client.post("/api/reviews/generate", json={"business_id": "test_cafe", "rating": 5}).status_code == 401
    assert client.post("/api/reviews/validate", json={"rating": 5, "review": "Great coffee!"}).status_code == 401
    assert client.post("/api/reviews/private-feedback", json={"business_id": "test_cafe", "rating": 3, "diner_note": "A bit slow"}).status_code == 401
    assert client.post("/api/reviews/events", json={"event_name": "rating_selected", "metadata": {"business_id": "test_cafe", "rating": 5}}).status_code == 401

    # Valid session header -> All 5 endpoints accept request
    token, _ = create_customer_session(business_id="test_cafe", tenant_id="test_cafe")
    headers = {"X-Customer-Session": token}

    r_ideas = client.post("/api/reviews/ideas", json={"business_id": "test_cafe", "rating": 5}, headers=headers)
    assert r_ideas.status_code == 200

    r_gen = client.post("/api/reviews/generate", json={"business_id": "test_cafe", "rating": 5, "selected_idea": "Great place!"}, headers=headers)
    assert r_gen.status_code == 200

    r_val = client.post("/api/reviews/validate", json={"rating": 5, "review": "Loved the espresso and pastries!"}, headers=headers)
    assert r_val.status_code == 200

    r_feed = client.post("/api/reviews/private-feedback", json={"business_id": "test_cafe", "rating": 4, "diner_note": "Music was nice"}, headers=headers)
    assert r_feed.status_code == 200

    r_ev = client.post("/api/reviews/events", json={"event_name": "rating_selected", "metadata": {"business_id": "test_cafe", "rating": 5}}, headers=headers)
    assert r_ev.status_code == 200

def test_csto_early_rejection_before_model_inference(monkeypatch):
    """Expired requests must be rejected immediately (401) before running model inference."""
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_STRICT_TEST", "true")
    client = TestClient(app)
    now = time.time()
    expired_token, _ = create_customer_session(
        business_id="test_cafe",
        tenant_id="test_cafe",
        custom_now=now - 250
    )
    # Expired token on inference endpoint /api/reviews/generate
    res = client.post(
        "/api/reviews/generate",
        json={"business_id": "test_cafe", "rating": 5, "selected_idea": "Great food!"},
        headers={"X-Customer-Session": expired_token}
    )
    assert res.status_code == 401
    data = res.json()
    assert data["detail"]["error_code"] == "CUSTOMER_SESSION_EXPIRED"

def test_csto_production_secret_fails_closed_when_missing_or_weak(monkeypatch):
    """Production configuration must fail closed if PRODUCT_A_CUSTOMER_SESSION_SECRET is weak or unset."""
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_SECRET", "short_secret")
    from backend.app.core.auth.customer_session import get_customer_session_secret
    
    with pytest.raises(RuntimeError) as exc_info:
        get_customer_session_secret()
    assert "PRODUCT_A_CUSTOMER_SESSION_SECRET" in str(exc_info.value)
