"""
Automated Tests for Task 2 & Task 3:
- Configurable RoBERTa Startup Priming (ENABLE_STARTUP_MODEL_PRIMING)
- Safe dictionary review idea generation when startup priming is disabled
- Preservation of AHRE resource-pressure fallback & strict Redis/Valkey production boot validation
"""

import sys
import threading
import time
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from backend.app.main import (
    app,
    is_startup_model_priming_enabled,
    startup_event,
    validate_environment_config,
)


def test_startup_model_priming_flag_parsing(monkeypatch):
    monkeypatch.delenv("ENABLE_STARTUP_MODEL_PRIMING", raising=False)
    assert is_startup_model_priming_enabled() is True

    for val in ("true", "TRUE", "1", "yes", "on"):
        monkeypatch.setenv("ENABLE_STARTUP_MODEL_PRIMING", val)
        assert is_startup_model_priming_enabled() is True

    for val in ("false", "FALSE", "0", "no", "off"):
        monkeypatch.setenv("ENABLE_STARTUP_MODEL_PRIMING", val)
        assert is_startup_model_priming_enabled() is False


def test_startup_event_skips_roberta_priming_when_disabled(monkeypatch):
    from backend.app.core.security.alert_mailer import alert_dispatcher

    monkeypatch.setenv("ENABLE_STARTUP_MODEL_PRIMING", "false")

    sent_mock = MagicMock()
    sarc_mock = MagicMock()
    monkeypatch.setattr("backend.app.main.sentiment_model.predict", sent_mock)
    monkeypatch.setattr("backend.app.main.sarcasm_model.predict", sarc_mock)
    monkeypatch.setattr("backend.app.main.inference_guard.start", lambda: None)
    monkeypatch.setattr(alert_dispatcher, "start", lambda: None)

    # Confirm no background priming thread is spawned when disabled
    spawned_targets = []
    real_thread = threading.Thread

    def tracking_thread(*args, **kwargs):
        spawned_targets.append(kwargs.get("target") or (args[0] if args else None))
        return real_thread(*args, **kwargs)

    monkeypatch.setattr("backend.app.main.threading.Thread", tracking_thread)

    startup_event()
    time.sleep(0.05)

    assert len(spawned_targets) == 0
    sent_mock.assert_not_called()
    sarc_mock.assert_not_called()


def test_startup_event_primes_roberta_when_enabled(monkeypatch):
    from backend.app.core.security.alert_mailer import alert_dispatcher

    monkeypatch.setenv("ENABLE_STARTUP_MODEL_PRIMING", "true")

    done_event = threading.Event()
    calls = []

    def fake_sent(text):
        calls.append(("sentiment", text))
        return {"positive": 0.9, "neutral": 0.05, "negative": 0.05, "inference_time_ms": 1}

    def fake_sarc(text):
        calls.append(("sarcasm", text))
        done_event.set()
        return {"sarcasm_probability": 0.01, "inference_time_ms": 1}

    monkeypatch.setattr("backend.app.main.sentiment_model.predict", fake_sent)
    monkeypatch.setattr("backend.app.main.sarcasm_model.predict", fake_sarc)
    monkeypatch.setattr("backend.app.main.inference_guard.start", lambda: None)
    monkeypatch.setattr(alert_dispatcher, "start", lambda: None)

    startup_event()
    assert done_event.wait(timeout=2.0)
    assert ("sentiment", "test") in calls
    assert ("sarcasm", "test") in calls


def test_dictionary_suggestions_work_when_priming_disabled_without_torch(monkeypatch, tmp_path):
    monkeypatch.setenv("ENABLE_STARTUP_MODEL_PRIMING", "false")
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("REVIEW_DB_PATH", str(tmp_path / "priming_off.sqlite3"))

    from backend.app.core.auth.auth import _stores
    from backend.app.core.database.storage import ReviewStore

    _stores.clear()
    store = ReviewStore(database_path=str(tmp_path / "priming_off.sqlite3"))
    store.upsert_tenant({
        "id": "default_business",
        "business_name": "Nasta Ghar",
        "category": "Cafe",
        "status": "active",
        "entitlements": ["review_manager", "digital_card"],
    })

    had_torch_before = "torch" in sys.modules
    client = TestClient(app)
    res = client.post(
        "/api/reviews/ideas",
        json={
            "business_id": "default_business",
            "rating": 5,
            "aspects": ["food", "service"],
            "language": "english",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert len(body["ideas"]) > 0
    if not had_torch_before:
        assert "torch" not in sys.modules


def test_ahre_resource_pressure_intact_and_redis_prod_checks_preserved(monkeypatch):
    from backend.app.core.inference.resource_guard import inference_guard
    from backend.app.core.inference.resource_monitor import ResourceSnapshot

    # AHRE still routes to dictionary mode under configured RAM pressure
    high_ram_snapshot = ResourceSnapshot(
        sampled_at_monotonic=time.monotonic(),
        sampled_at_epoch=time.time(),
        host_cpu_percent=35.0,
        effective_cpu_percent=35.0,
        cpu_quota_cores=1.0,
        host_ram_percent=82.0,
        effective_ram_percent=82.0,
        available_ram_mb=180.0,
        total_effective_ram_mb=1024.0,
        process_rss_mb=240.0,
    )
    monkeypatch.setattr(inference_guard.monitor, "get_snapshot", lambda: high_ram_snapshot)
    _, decision = inference_guard.evaluate_hybrid_mode()
    if inference_guard.ahre_config.enabled:
        assert decision.use_dictionary is True

    # Production Redis fail-closed + localhost guard remain strictly enforced even when priming is disabled
    monkeypatch.setenv("ENABLE_STARTUP_MODEL_PRIMING", "false")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "prod-session-secret-with-more-than-32-chars")
    monkeypatch.setenv("SECURITY_HMAC_SECRET", "prod-hmac-secret-with-more-than-32-characters")
    monkeypatch.setenv("REDIS_FAILURE_POLICY", "fail_closed")
    monkeypatch.setenv("TURNSTILE_ENABLED", "true")
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "0x4AAAAAAA_REAL_SITE_KEY")
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "0x4AAAAAAA_REAL_SECRET_KEY")
    monkeypatch.setenv("TURNSTILE_ALLOWED_HOSTNAMES", "app.vajratech.example")
    monkeypatch.setenv("OWNER_PASSWORD", "super-strong-owner-password-2026")
    monkeypatch.setenv("CORS_ORIGINS", "https://app.vajratech.example")
    monkeypatch.setenv("REVIEW_DB_PATH", "/tmp/reviews.sqlite3")
    monkeypatch.setenv("BUSINESS_LINKS_PATH", "/tmp/business_links.json")
    monkeypatch.setenv("PRODUCT_A_CUSTOMER_SESSION_SECRET", "prod-csto-customer-secret-over-32-chars")
    monkeypatch.setenv("WEB_CONCURRENCY", "1")
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    monkeypatch.delenv("ALLOW_LOCALHOST_REDIS_IN_PRODUCTION", raising=False)

    with pytest.raises(RuntimeError, match="ALLOW_LOCALHOST_REDIS_IN_PRODUCTION"):
        validate_environment_config("production")

    monkeypatch.setenv("ALLOW_LOCALHOST_REDIS_IN_PRODUCTION", "true")
    validate_environment_config("production")


def test_enable_nlp_models_flag_and_central_loader_guard(monkeypatch):
    from backend.app.config.settings import is_nlp_models_enabled
    from backend.app.models.model_loader import (
        NLPModelsDisabledError,
        _ensure_ml_imports,
        loader,
    )

    monkeypatch.delenv("ENABLE_NLP_MODELS", raising=False)
    assert is_nlp_models_enabled() is True

    monkeypatch.setenv("ENABLE_NLP_MODELS", "false")
    assert is_nlp_models_enabled() is False
    # ENABLE_NLP_MODELS=false also forces startup priming off automatically
    monkeypatch.setenv("ENABLE_STARTUP_MODEL_PRIMING", "true")
    assert is_startup_model_priming_enabled() is False

    with pytest.raises(NLPModelsDisabledError):
        _ensure_ml_imports()
    with pytest.raises(NLPModelsDisabledError):
        loader.get_sentiment()
    with pytest.raises(NLPModelsDisabledError):
        loader.get_sarcasm()


def test_all_product_a_endpoints_work_without_torch_when_nlp_disabled(monkeypatch, tmp_path):
    monkeypatch.setenv("ENABLE_STARTUP_MODEL_PRIMING", "false")
    monkeypatch.setenv("ENABLE_NLP_MODELS", "false")
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("REVIEW_DB_PATH", str(tmp_path / "nlp_off.sqlite3"))

    from backend.app.core.auth.auth import (
        OWNER_COOKIE,
        SESSION_TTL_SECONDS,
        _stores,
        generate_session_token,
        hash_password,
        hash_token,
    )
    from backend.app.core.database.storage import ReviewStore

    _stores.clear()
    store = ReviewStore(database_path=str(tmp_path / "nlp_off.sqlite3"))
    store.upsert_tenant({
        "id": "default_business",
        "business_name": "Nasta Ghar",
        "category": "Cafe",
        "status": "active",
        "entitlements": ["review_manager", "digital_card"],
    })
    owner = store.create_user(
        email="owner@nlpdisabled.test",
        password_hash=hash_password("OwnerPass123!"),
        display_name="Owner",
        is_active=1,
    )
    store.add_membership(owner["id"], "default_business", role="owner")
    raw_tok = generate_session_token()
    store.create_session(
        token_hash=hash_token(raw_tok),
        user_id=owner["id"],
        active_tenant_id="default_business",
        expires_at=time.time() + SESSION_TTL_SECONDS,
    )

    had_torch_before = "torch" in sys.modules
    client = TestClient(app)
    client.cookies.set(OWNER_COOKIE, raw_tok)

    # 1. /api/reviews/ideas
    r_ideas = client.post(
        "/api/reviews/ideas",
        json={
            "business_id": "default_business",
            "rating": 5,
            "aspects": ["Breakfast", "Chai & Tea"],
            "language": "english",
            "user_note": "Crisp poha and masala chai",
        },
    )
    assert r_ideas.status_code == 200
    assert r_ideas.json()["generation_mode"] == "dictionary"
    assert len(r_ideas.json()["ideas"]) == 3

    # 2. /api/reviews/generate across all 3 styles & multiple categories + user_note
    for tone, length in [("concise", "short"), ("natural", "medium"), ("expressive", "detailed")]:
        r_gen = client.post(
            "/api/reviews/generate",
            json={
                "business_id": "default_business",
                "rating": 5,
                "aspects": ["Breakfast", "Chai & Tea", "Service"],
                "language": "english",
                "tone": tone,
                "length": length,
                "user_note": "Loved the bun maska",
            },
        )
        assert r_gen.status_code == 200
        body = r_gen.json()
        assert body["generation_mode"] == "dictionary"
        assert body["validation_mode"] == "deterministic_dictionary"
        assert body["nlp_validated"] is False
        assert "Loved the bun maska" in body["review"] or "bun maska" in body["review"].lower()

    # 3. /api/reviews/validate -> deterministic validation
    r_val = client.post(
        "/api/reviews/validate",
        json={"rating": 5, "review": "Great breakfast and quick service!"},
    )
    assert r_val.status_code == 200
    assert r_val.json()["validation_mode"] == "deterministic_dictionary"
    assert r_val.json()["nlp_validated"] is False
    assert r_val.json()["rating_consistent"] is True

    # 4. /api/reviews/manager-reply -> works cleanly without ML
    r_mgr = client.post(
        "/api/reviews/manager-reply",
        json={"rating": 5, "guest_review": "Great masala chai!", "guest_name": "Aarav"},
    )
    assert r_mgr.status_code == 200
    assert "Aarav" in r_mgr.json()["reply"]
    assert r_mgr.json()["detected_sentiment"] == "Positive"

    # 5. /api/predict and /api/debug fail safely with 503 NLP_MODELS_DISABLED (never load ML)
    r_pred = client.post("/api/predict", json={"review": "Great food!", "rating": 5})
    assert r_pred.status_code == 503
    assert r_pred.json()["detail"]["error_code"] == "NLP_MODELS_DISABLED"

    r_dbg = client.post("/api/debug", json={"review": "Great food!", "rating": 5})
    assert r_dbg.status_code == 503
    assert r_dbg.json()["detail"]["error_code"] == "NLP_MODELS_DISABLED"

    if not had_torch_before:
        assert "torch" not in sys.modules
        assert "transformers" not in sys.modules

    # 6. Critical resource pressure returns HTTP 503 across ideas, generate, and validate even when ENABLE_NLP_MODELS=false
    from backend.app.core.inference.resource_guard import inference_guard
    from backend.app.core.inference.resource_monitor import ResourceSnapshot

    crit_snap = ResourceSnapshot(
        sampled_at_monotonic=time.monotonic(),
        sampled_at_epoch=time.time(),
        host_cpu_percent=97.0,
        effective_cpu_percent=97.0,
        cpu_quota_cores=1.0,
        host_ram_percent=97.0,
        effective_ram_percent=97.0,
        available_ram_mb=64.0,
        total_effective_ram_mb=1024.0,
        process_rss_mb=120.0,
    )
    monkeypatch.setattr(inference_guard.monitor, "get_snapshot", lambda: crit_snap)
    for ep, payload in [
        ("/api/reviews/ideas", {"business_id": "default_business", "rating": 5, "aspects": ["Breakfast"]}),
        ("/api/reviews/generate", {"business_id": "default_business", "rating": 5, "aspects": ["Breakfast"]}),
        ("/api/reviews/validate", {"rating": 5, "review": "Great food!"}),
    ]:
        crit_res = client.post(ep, json=payload)
        assert crit_res.status_code == 503
        assert crit_res.json()["detail"]["error_code"] == "RESOURCE_PRESSURE_CRITICAL"
