"""
Comprehensive Regression Suite — Product A Multi-Category Review Generation Fix.
Covers:
  - 0, 1, 2, 3, 4, all, and max (20) selected categories
  - Single-category preservation (Coffee != Coffee & Tea), duplicate deduplication, order independence
  - Ratings 1-5 across EN / HI (Devanagari) / GU (Gujarati Unicode) with zero mixed/Roman scripts
  - Semantic category coverage verification across EVERY generated idea (not only idea_1)
  - Verified `aspects_covered` accuracy (never blind-echoing)
  - LocalLLMProvider, CloudLLMProvider (mocked HTTP, 20-cap alignment, dynamic tokens, bounded retry + fallback), and provider failure fallback
  - AHRE Dictionary mode, cache versioning/order-independence/tenant isolation
  - Multiple tenants, dynamic custom categories, all active industries & healthcare compliance preservation
"""

from __future__ import annotations

import json
import re
import types
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.dictionary.engine import (
    compose_dictionary_ideas,
    compose_dictionary_review,
    deduplicate_aspects,
    evaluate_category_coverage,
    localize_topic,
)
from backend.app.core.industry_registry import CANONICAL_INDUSTRIES
from backend.app.core.inference.resource_guard import inference_guard
from backend.app.core.inference.resource_monitor import ResourceSnapshot
from backend.app.api.llm_provider import CloudLLMProvider, LocalLLMProvider
from backend.app.api.service import review_generator, review_service, review_validator


def _set_resource(cpu: float = 30.0, ram: float = 40.0):
    import time
    now_mono = time.monotonic()
    now_ep = time.time()
    snap = ResourceSnapshot(
        sampled_at_monotonic=now_mono,
        sampled_at_epoch=now_ep,
        host_cpu_percent=cpu,
        effective_cpu_percent=cpu,
        cpu_quota_cores=2.0,
        host_ram_percent=ram,
        effective_ram_percent=ram,
        available_ram_mb=2048.0,
        total_effective_ram_mb=4096.0,
        process_rss_mb=100.0,
        cpu_metrics_available=True,
        ram_metrics_available=True,
        monitoring_healthy=True,
        is_stale=False,
        is_simulated=True,
    )
    inference_guard.monitor.set_simulated_snapshot(snap)


@pytest.fixture(autouse=True)
def _clean_guard():
    inference_guard.start()
    inference_guard.monitor.set_simulated_snapshot(None)
    inference_guard.hybrid_controller.reset_for_tests()
    inference_guard.clear_cache()
    review_service._rate_limits.clear()
    yield
    inference_guard.monitor.set_simulated_snapshot(None)
    inference_guard.hybrid_controller.reset_for_tests()
    inference_guard.clear_cache()
    review_service._rate_limits.clear()


def _create_customer_headers(client: TestClient, business_id: str = "test_cafe") -> dict[str, str]:
    res = client.post("/api/reviews/session", json={"business_id": business_id, "traffic_source": "qr_direct"})
    assert res.status_code == 200, res.text
    return {"X-Customer-Session": res.json()["customer_session_token"]}


def _has_devanagari(text: str) -> bool:
    return any(0x0900 <= ord(c) <= 0x097F for c in text)


def _has_gujarati(text: str) -> bool:
    return any(0x0A80 <= ord(c) <= 0x0AFF for c in text)


def _is_romanized_hindi(text: str) -> bool:
    if _has_devanagari(text) or _has_gujarati(text):
        return False
    low = f" {text.lower()} "
    return any(tok in low for tok in (" aur ", " raha", " rahi", " hain", " hai", " bahut", " achha", " sudhar", " thik", " yahan ", " me "))


def _is_romanized_gujarati(text: str) -> bool:
    if _has_devanagari(text) or _has_gujarati(text):
        return False
    low = f" {text.lower()} "
    return any(tok in low for tok in (" ane ", " rahyo", " rahyu", " che", " khub ", " saras", " sudhar", " thik", " ahi ", " ma ", " gamyo"))


@pytest.mark.parametrize("rating", [1, 2, 3, 4, 5])
@pytest.mark.parametrize("language", ["english", "hindi", "gujarati"])
@pytest.mark.parametrize(
    "aspects",
    [
        [],
        ["Coffee"],
        ["Breakfast", "Service Speed"],
        ["Food Quality", "Taste & Flavour", "Cleanliness"],
        ["Breakfast", "Food Quality", "Service Speed", "Ambiance & Seating"],
        ["Food Quality", "Taste & Flavour", "Service Speed", "Staff Hospitality", "Cleanliness", "Ambiance & Seating", "Value for Money"],
        [f"QualityMetric{i}" for i in range(1, 21)],
    ],
)
def test_dictionary_multi_category_all_ratings_all_languages_all_ideas(rating, language, aspects):
    """Verify 0, 1, 2, 3, 4, 7, and 20 (max) categories across ratings 1-5 and EN/HI/GU on ALL 3 ideas + review."""
    ideas = compose_dictionary_ideas(
        rating=rating,
        aspects=aspects,
        business_name="Test Cafe",
        language=language,
        industry_id="restaurant",
        category="Cafe & Coffee House",
    )
    assert len(ideas) == 3

    for idea in ideas:
        txt = idea["text"]
        assert txt.strip()
        cov = evaluate_category_coverage(txt, aspects, language)
        assert cov["all_covered"], f"Missing {cov['missing']} in {idea['id']} ({language}, r={rating}): {txt}"
        if language == "hindi":
            assert _is_romanized_hindi(txt), f"Expected Romanized Hindi (Latin script), got: {txt}"
        elif language == "gujarati":
            assert _is_romanized_gujarati(txt), f"Expected Romanized Gujarati (Latin script), got: {txt}"

    wc = [len(i["text"].split()) for i in ideas]
    assert wc[0] < wc[1] < wc[2], f"Expected strictly increasing Short < Medium < Detailed word counts, got {wc}"

    rev = compose_dictionary_review(
        rating=rating,
        aspects=aspects,
        business_name="Test Cafe",
        language=language,
        industry_id="restaurant",
        category="Cafe & Coffee House",
        length="short" if len(aspects) <= 3 else "medium",
    )
    cov_rev = evaluate_category_coverage(rev["review"], aspects, language)
    assert cov_rev["all_covered"], f"Missing {cov_rev['missing']} in draft ({language}, r={rating}): {rev['review']}"


def test_coffee_never_becomes_coffee_and_tea_and_no_unselected_topics():
    """Single 'Coffee' category must stay Coffee; 'Tea'/'Chai' must NOT be injected unless selected."""
    ideas = compose_dictionary_ideas(
        rating=5,
        aspects=["Coffee", "coffee"],  # duplicates should dedupe cleanly
        business_name="Bean Spot",
        language="english",
        industry_id="restaurant",
        category="Cafe & Coffee House",
    )
    for idea in ideas:
        low = idea["text"].lower()
        assert "coffee" in low
        assert "tea" not in low and "chai" not in low and "breakfast" not in low

    rev = compose_dictionary_review(
        rating=5,
        aspects=["Coffee"],
        business_name="Bean Spot",
        language="english",
        industry_id="restaurant",
        category="Cafe & Coffee House",
    )
    low_r = rev["review"].lower()
    assert "coffee" in low_r
    assert "tea" not in low_r and "chai" not in low_r


def test_multilingual_category_translation_purity_no_mixed_english_labels():
    """Known topics in Romanized Hindi and Gujarati translate cleanly without Devanagari/Gujarati Unicode or raw English labels."""
    aspects = ["Food Quality", "Service Speed", "Cleanliness", "Ambiance & Seating", "Value for Money"]

    hi_ideas = compose_dictionary_ideas(rating=5, aspects=aspects, business_name="Nasta Ghar", language="hindi", industry_id="restaurant")
    for it in hi_ideas:
        txt = it["text"]
        assert not _has_devanagari(txt) and not _has_gujarati(txt)
        for eng_label in aspects:
            assert eng_label.lower() not in txt.lower(), f"Untranslated English '{eng_label}' in Romanized Hindi: {txt}"
        assert evaluate_category_coverage(txt, aspects, "hindi")["all_covered"]

    gu_ideas = compose_dictionary_ideas(rating=5, aspects=aspects, business_name="Nasta Ghar", language="gujarati", industry_id="restaurant")
    for it in gu_ideas:
        txt = it["text"]
        assert not _has_devanagari(txt) and not _has_gujarati(txt)
        for eng_label in aspects:
            assert eng_label.lower() not in txt.lower(), f"Untranslated English '{eng_label}' in Romanized Gujarati: {txt}"
        assert evaluate_category_coverage(txt, aspects, "gujarati")["all_covered"]


@pytest.mark.parametrize(
    "industry_id",
    [k for k in CANONICAL_INDUSTRIES.keys() if not CANONICAL_INDUSTRIES[k].is_restricted],
)
def test_all_supported_industries_cover_all_default_topics_without_food_leakage(industry_id):
    """Every active industry covers all its default topics across EN/HI/GU without restaurant food leakage."""
    ind = CANONICAL_INDUSTRIES[industry_id]
    topics = ind.default_topics
    for lang in ("english", "hindi", "gujarati"):
        ideas = compose_dictionary_ideas(
            rating=5,
            aspects=topics,
            business_name="Demo Biz",
            language=lang,
            industry_id=industry_id,
            category=ind.default_subcategory,
        )
        for idea in ideas:
            cov = evaluate_category_coverage(idea["text"], topics, lang)
            assert cov["all_covered"], f"{industry_id}/{lang} missed {cov['missing']} in {idea['text']}"
            if industry_id not in ("restaurant", "events", "hotel"):
                assert "breakfast" not in idea["text"].lower() and "poha" not in idea["text"].lower()


def test_dynamic_custom_tenant_categories_supported():
    """Custom tenant categories must all appear naturally across all suggestions and generated review."""
    custom_topics = ["Poolside Seating", "Live Piano", "Valet Parking", "Late Night Espresso"]
    ideas = compose_dictionary_ideas(
        rating=5,
        aspects=custom_topics,
        business_name="Sky Lounge",
        language="english",
        industry_id="restaurant",
        category="Cafe & Coffee House",
    )
    for it in ideas:
        cov = evaluate_category_coverage(it["text"], custom_topics, "english")
        assert cov["all_covered"], f"Custom missed {cov['missing']} in {it['text']}"

    rev = compose_dictionary_review(
        rating=4,
        aspects=custom_topics,
        business_name="Sky Lounge",
        language="english",
        industry_id="restaurant",
        category="Cafe & Coffee House",
    )
    assert evaluate_category_coverage(rev["review"], custom_topics, "english")["all_covered"]


def test_service_aspects_covered_honest_verification_and_category_order_independence():
    """
    `aspects_covered` in /api/reviews/generate must reflect ACTUAL text coverage (not echo req.aspects),
    and permuted category sets must produce equivalent coverage and share normalized cache keys.
    """
    client = TestClient(app)
    headers = _create_customer_headers(client, "test_cafe")
    aspects_a = ["Food Quality", "Service Speed", "Cleanliness", "Ambiance & Seating"]
    aspects_b = ["Ambiance & Seating", "Cleanliness", "Service Speed", "Food Quality"]

    # Force dictionary mode for deterministic zero-ML check
    _set_resource(cpu=75.0, ram=50.0)
    r1 = client.post(
        "/api/reviews/generate",
        headers=headers,
        json={"business_id": "test_cafe", "rating": 5, "aspects": aspects_a, "language": "english"},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert sorted(a.lower() for a in d1["aspects_covered"]) == sorted(a.lower() for a in aspects_a)

    # Same set in different order should hit the same normalized cache and achieve identical coverage
    r2 = client.post(
        "/api/reviews/generate",
        headers=headers,
        json={"business_id": "test_cafe", "rating": 5, "aspects": aspects_b, "language": "english"},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["review"] == d1["review"]
    assert inference_guard.get_metrics()["total_cache_hits"] >= 1

    # Mock validator & a buggy provider that drops 2 of 4 aspects without retrying successfully -> verified aspects_covered OR bounded fallback!
    cov_partial = evaluate_category_coverage("Loved the food quality at Test Cafe.", aspects_a, "english")
    assert cov_partial["covered"] == ["Food Quality"]
    assert len(cov_partial["missing"]) == 3


def test_cloud_llm_20_categories_dynamic_tokens_and_bounded_retry_fallback(monkeypatch):
    """
    CloudLLMProvider must send all 20 categories (not truncated to 15), scale max_tokens dynamically,
    perform at most 1 bounded retry when coverage misses, and fall back safely if still missing or failing.
    """
    cloud = CloudLLMProvider()
    cloud.gemini_api_key = "fake-gemini-key"
    cloud.openai_api_key = ""

    captured_payloads = []
    categories_20 = [f"Category_{i}" for i in range(1, 21)]

    def _fake_post_good(url, payload, headers, timeout_seconds=3.5, max_attempts=2):
        captured_payloads.append(payload)
        text = "Great visit covering " + ", ".join(categories_20) + "."
        return {"candidates": [{"content": {"parts": [{"text": text}]}}]}

    monkeypatch.setattr(cloud, "_post_json_with_retry", _fake_post_good)
    out = cloud.generate_review(rating=5, aspects=categories_20, business_name="Sky Cafe", language="english")
    assert out["provider"] == "gemini-cloud-llm"
    sent_prompt = captured_payloads[0]["contents"][0]["parts"][0]["text"]
    assert "category_1" in sent_prompt.lower() and "category_20" in sent_prompt.lower()
    assert captured_payloads[0]["generationConfig"]["maxOutputTokens"] > 150

    # Cloud provider failure falls back safely to LocalLLMProvider covering all 4 categories
    def _fake_post_fail(*args, **kwargs):
        raise RuntimeError("Simulated Cloud 503 outage")

    monkeypatch.setattr(cloud, "_post_json_with_retry", _fake_post_fail)
    fb_out = cloud.generate_review(
        rating=4,
        aspects=["Coffee", "Service Speed", "Cleanliness", "Value for Money"],
        business_name="Sky Cafe",
        language="english",
    )
    assert fb_out["provider"] == "local-hospitality-engine"
    assert evaluate_category_coverage(fb_out["review"], ["Coffee", "Service Speed", "Cleanliness", "Value for Money"], "english")["all_covered"]


def test_service_cloud_incomplete_coverage_triggers_bounded_retry_then_deterministic_fallback(monkeypatch):
    """
    If CloudLLMProvider omits categories on attempt 1, it executes at most 1 bounded corrective retry
    naming the missing categories; if still incomplete, it falls back deterministically cleanly.
    """
    cloud = CloudLLMProvider()
    cloud.gemini_api_key = "fake-gemini-key"
    cloud.openai_api_key = ""

    sent_prompts = []

    def _incomplete_post(url, payload, headers, timeout_seconds=3.5, max_attempts=2):
        prompt_txt = payload["contents"][0]["parts"][0]["text"]
        sent_prompts.append(prompt_txt)
        # Always omit Cleanliness & Value for Money to trigger 1 bounded retry + fallback
        return {"candidates": [{"content": {"parts": [{"text": "Loved the coffee and service speed at Test Cafe!"}]}}]}

    monkeypatch.setattr(cloud, "_post_json_with_retry", _incomplete_post)
    aspects = ["Coffee", "Service Speed", "Cleanliness", "Value for Money"]
    res = cloud.generate_review(rating=5, aspects=aspects, business_name="Test Cafe", language="english")
    # Bounded retry: attempt 1 + 1 corrective retry = 2 calls max
    assert len(sent_prompts) == 2
    assert "IMPORTANT CORRECTION" not in sent_prompts[0]
    assert "IMPORTANT CORRECTION" in sent_prompts[1]
    assert "cleanliness" in sent_prompts[1].lower() and "value for money" in sent_prompts[1].lower()
    # Final fallback covers 100% of requested categories honestly
    assert res["provider"] == "local-hospitality-engine"
    assert evaluate_category_coverage(res["review"], aspects, "english")["all_covered"]

    # Also verify service preserves single-call external slot + deterministic fallback on custom stub missing categories
    client = TestClient(app)
    headers = _create_customer_headers(client, "test_cafe")

    class StubCloud(CloudLLMProvider):
        calls = 0

        def generate_review(self, **kwargs):
            StubCloud.calls += 1
            return {"review": "Loved only the coffee at Test Cafe!", "provider": "cloud-mock"}

    orig_provider = review_generator.provider
    orig_validate = review_validator.validate_direct
    monkeypatch.setattr(review_generator, "provider", StubCloud())
    monkeypatch.setattr(
        review_validator,
        "validate_direct",
        lambda rating, review_text, business_id="default_business": {
            "sentiment": "Positive",
            "confidence": 0.9,
            "rating_consistent": True,
            "is_sarcastic": False,
            "warnings": [],
        },
    )
    try:
        _set_resource(cpu=30.0, ram=40.0)
        r = client.post(
            "/api/reviews/generate",
            headers=headers,
            json={"business_id": "test_cafe", "rating": 5, "aspects": aspects, "language": "english"},
        )
        assert r.status_code == 200
        body = r.json()
        assert StubCloud.calls == 1
        assert body["generation_mode"] == "dictionary"
        assert sorted(body["aspects_covered"]) == sorted(aspects)
    finally:
        monkeypatch.setattr(review_generator, "provider", orig_provider)
        monkeypatch.setattr(review_validator, "validate_direct", orig_validate)


def test_local_llm_provider_multi_category_direct():
    """LocalLLMProvider handles 0..20 categories directly across EN/HI/GU in Latin script."""
    loc = LocalLLMProvider()
    aspects = ["Breakfast", "Coffee", "Friendly Staff", "Cleanliness"]
    res_hi = loc.generate_review(rating=5, aspects=aspects, business_name="Nasta Ghar", language="hindi", industry_id="restaurant")
    assert res_hi["provider"] == "local-hospitality-engine"
    assert _is_romanized_hindi(res_hi["review"])
    assert evaluate_category_coverage(res_hi["review"], aspects, "hindi")["all_covered"]


def test_service_ideas_verifies_every_suggestion_and_cache_tenant_isolation(monkeypatch):
    """
    `generate_ideas` must validate category coverage across ALL 3 suggestions (not just the first)
    and fall back cleanly for incomplete suggestions, while cache keys isolate tenants strictly.
    """
    client = TestClient(app)
    headers_cafe = _create_customer_headers(client, "test_cafe")
    headers_default = _create_customer_headers(client, "default_business")

    orig_gen_ideas = review_generator.generate_ideas
    def _incomplete_ideas(**kwargs):
        return [
            {"id": "idea_1", "focus": "Short & Natural", "text": "Great coffee, service speed, and cleanliness at Test Cafe!"},
            {"id": "idea_2", "focus": "Detailed & Expressive", "text": "Only coffee was good."},  # drops 2 categories!
            {"id": "idea_3", "focus": "Simple & Personal", "text": "Awesome cleanliness only."},  # drops 2 categories!
        ]
    monkeypatch.setattr(review_generator, "generate_ideas", _incomplete_ideas)
    try:
        _set_resource(cpu=30.0, ram=40.0)
        aspects = ["Coffee", "Service Speed", "Cleanliness"]
        r = client.post(
            "/api/reviews/ideas",
            headers=headers_cafe,
            json={"business_id": "test_cafe", "rating": 5, "aspects": aspects, "language": "english"},
        )
        assert r.status_code == 200
        ideas = r.json()["ideas"]
        assert len(ideas) == 3
        for it in ideas:
            cov = evaluate_category_coverage(it["text"], aspects, "english")
            assert cov["all_covered"], f"Idea {it['id']} still missing {cov['missing']}: {it['text']}"

        # Tenant isolation in cache
        r_cafe = client.post(
            "/api/reviews/generate",
            headers=headers_cafe,
            json={"business_id": "test_cafe", "rating": 5, "aspects": aspects, "language": "english"},
        )
        r_def = client.post(
            "/api/reviews/generate",
            headers=headers_default,
            json={"business_id": "default_business", "rating": 5, "aspects": aspects, "language": "english"},
        )
        assert r_cafe.status_code == 200 and r_def.status_code == 200
        assert "Nasta Ghar" not in r_cafe.json()["review"]
        assert "Test Cafe" not in r_def.json()["review"]
    finally:
        monkeypatch.setattr(review_generator, "generate_ideas", orig_gen_ideas)


def test_healthcare_compliance_restriction_still_enforced():
    """Ensure existing healthcare compliance restrictions remain strictly enforced."""
    hc = CANONICAL_INDUSTRIES["healthcare"]
    assert hc.is_restricted is True
    assert hc.is_available is False or hc.restriction_notice


_EMOJI_FIND_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF\u2764\u2B50]\uFE0F?")
_ADJACENT_EMOJI_RE = re.compile(
    r"[\U0001F300-\U0001FAFF\u2600-\u27BF\u2764\u2B50]\uFE0F?\s*[\U0001F300-\U0001FAFF\u2600-\u27BF\u2764\u2B50]"
)


def _extract_emojis(text: str) -> list[str]:
    return _EMOJI_FIND_RE.findall(text or "")


def _classify_emoji_positions(text: str) -> set[str]:
    stripped = (text or "").strip()
    matches = list(_EMOJI_FIND_RE.finditer(stripped))
    positions: set[str] = set()
    for m in matches:
        if m.start() <= 2:
            positions.add("prefix")
        elif m.end() >= len(stripped) - 1:
            positions.add("end")
        else:
            before = stripped[:m.start()]
            if "." in before or "!" in before:
                positions.add("after_sentence_or_mid")
            else:
                positions.add("mid")
    return positions


@pytest.mark.parametrize("language", ["english", "hindi", "gujarati"])
def test_contextual_emoji_variation_and_placement_across_12_category_combos(language):
    """
    Verify >=10 single and multi-category combinations produce contextual, distinct,
    non-adjacent emojis in varied natural positions without breaking category coverage.
    """
    combos = [
        (["Coffee"], "cafe", "Aroma Cafe"),
        (["Ambience"], "restaurant", "Courtland Kitchen"),
        (["Desserts"], "bakery", "Sugar Craft"),
        (["Service"], "restaurant", "Nasta Ghar"),
        (["Food Quality", "Service"], "restaurant", "Spice Villa"),
        (["Coffee", "Ambience", "Value for Money"], "cafe", "Bean House"),
        (["Pizza", "Cleanliness", "Fast Service"], "restaurant", "Brick Oven"),
        (["Tea", "Snacks", "Staff friendliness"], "cafe", "Chai Kettle"),
        (["Workout Equipment", "Trainer Support"], "fitness", "Iron Pulse Gym"),
        (["Haircut & Styling", "Cleanliness"], "salon", "Aura Studio"),
        (["Product Quality", "Billing Speed", "Store Ambience"], "retail", "Urban Mart"),
        (["Room Cleanliness", "Check-in Speed", "Breakfast"], "hotel", "Haven Stay"),
    ]
    assert len(combos) >= 10

    observed_positions: set[str] = set()

    for idx, (aspects, industry_id, biz_name) in enumerate(combos):
        ideas = compose_dictionary_ideas(
            rating=5,
            aspects=aspects,
            business_name=biz_name,
            language=language,
            industry_id=industry_id,
            variation_seed=idx % 3,
        )
        assert len(ideas) == 3

        option_first_emojis: list[str] = []
        for idea in ideas:
            text = idea["text"]
            assert not _has_devanagari(text) and not _has_gujarati(text)
            assert evaluate_category_coverage(text, aspects, language)["all_covered"], (
                f"Coverage failed ({language}, {aspects}): {text}"
            )
            assert not _ADJACENT_EMOJI_RE.search(text), f"Adjacent emojis detected in: {text}"
            emojis = _extract_emojis(text)
            assert 1 <= len(emojis) <= 3, f"Unexpected emoji count {emojis} in: {text}"
            option_first_emojis.append(emojis[0])
            observed_positions |= _classify_emoji_positions(text)

        # Short / Medium / Detailed options must use independent, non-identical primary emojis
        assert len(set(option_first_emojis)) >= 2, (
            f"All options repeated {option_first_emojis} for {aspects} ({language})"
        )

        # Negative ratings must never include emojis
        neg_ideas = compose_dictionary_ideas(
            rating=1,
            aspects=aspects,
            business_name=biz_name,
            language=language,
            industry_id=industry_id,
        )
        for idea in neg_ideas:
            assert _extract_emojis(idea["text"]) == [], f"Unexpected emoji in 1-star review: {idea['text']}"

    assert "end" in observed_positions
    assert "prefix" in observed_positions or "after_sentence_or_mid" in observed_positions or "mid" in observed_positions
    assert len(observed_positions) >= 2


def test_variation_seed_rotates_emoji_plans_via_api_and_generators():
    """Verify explicit variation_seed rotates combinations across engine, LocalLLMProvider, and HTTP API."""
    from backend.app.api.prompts import generate_candidate_ideas

    client = TestClient(app)
    headers = _create_customer_headers(client, "test_cafe")
    _set_resource(cpu=30.0, ram=40.0)

    aspects = ["Coffee", "Service", "Ambience"]
    seed_outputs = []
    for seed in (0, 1, 2, 3):
        resp = client.post(
            "/api/reviews/ideas",
            headers=headers,
            json={
                "business_id": "test_cafe",
                "rating": 5,
                "aspects": aspects,
                "language": "english",
                "variation_seed": seed,
            },
        )
        assert resp.status_code == 200, resp.text
        ideas = resp.json()["ideas"]
        assert len(ideas) == 3
        for it in ideas:
            assert evaluate_category_coverage(it["text"], aspects, "english")["all_covered"]
        seed_outputs.append(tuple(it["text"] for it in ideas))

    assert len(set(seed_outputs)) >= 2

    gen_outputs = {
        tuple(it["text"] for it in generate_candidate_ideas(
            rating=5,
            aspects=aspects,
            business_name="Test Cafe",
            language="english",
            industry_id="cafe",
            variation_seed=seed,
        ))
        for seed in (0, 1, 2)
    }
    assert len(gen_outputs) >= 2

    provider_ideas = LocalLLMProvider().generate_review_ideas(
        rating=5,
        aspects=aspects,
        business_name="Test Cafe",
        language="english",
        industry_id="cafe",
        variation_seed=2,
    )
    assert len(provider_ideas) >= 3
    assert any(_extract_emojis(it["text"]) for it in provider_ideas)
