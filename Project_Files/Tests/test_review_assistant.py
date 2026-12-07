import pytest
from fastapi.testclient import TestClient
from backend.app.main import app


@pytest.fixture
def client():
    """Per-test authenticated owner TestClient (zero module-level auth during collection)."""
    from backend.app.core.tenants.google_reviews import google_review_manager
    google_review_manager.update_business_config(
        business_id="artisan_coffee",
        google_review_url="https://g.page/r/artisan-coffee/review",
        business_name="Artisan Coffee Roasters",
        category="Cafe",
        status="active",
        entitlements=["review_manager", "digital_card"],
    )
    c = TestClient(app)
    res = c.post("/api/auth/login", json={"password": "test-only-owner-password"})
    assert res.status_code == 200
    c.login_response = res
    return c


def test_owner_data_and_mutations_require_authentication():
    anonymous = TestClient(app)
    assert anonymous.get("/api/reviews/analytics").status_code == 401
    assert anonymous.get("/api/reviews/private-tickets").status_code == 401
    assert anonymous.post("/api/businesses/test_cafe/config", json={
        "google_review_url": "https://g.page/r/test/review"
    }).status_code == 401


def test_owner_session_is_signed_http_only_and_logout_works(client):
    login = client.login_response
    cookie = login.cookies.get("nasta_owner_session")
    assert cookie
    assert "httponly" in login.headers.get("set-cookie", "").lower()
    assert client.get("/api/auth/session").status_code == 200
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/session").status_code == 401
    assert client.post("/api/auth/login", json={"password": "test-only-owner-password"}).status_code == 200


def test_health_and_cors_allowlist(client):
    assert client.get("/healthz").json() == {"status": "ok"}
    response = client.options(
        "/api/auth/session",
        headers={"Origin": "https://attacker.invalid", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in response.headers

def test_review_store_persists_events_and_private_tickets(tmp_path):
    from backend.app.core.database.storage import ReviewStore

    path = tmp_path / "reviews.sqlite3"
    first = ReviewStore(str(path))
    first.add_event({"event_id": "event-1", "timestamp": 1, "event_name": "review_selected"})
    first.add_ticket({"ticket_id": "ticket-1", "timestamp": 1, "diner_note": "private note"})

    restarted = ReviewStore(str(path))
    assert restarted.list_events()[0]["event_id"] == "event-1"
    assert restarted.list_tickets()[0]["diner_note"] == "private note"

def test_business_configuration_persists_atomically():
    from backend.app.core.tenants.google_reviews import GoogleReviewManager

    manager = GoogleReviewManager()
    manager.update_business_config(
        "persistence-check",
        "https://g.page/r/persistence-check/review",
        business_name="Persistence Check",
    )
    reloaded = GoogleReviewManager().get_review_url("persistence-check")
    assert reloaded["business_name"] == "Persistence Check"
    assert reloaded["review_url"] == "https://g.page/r/persistence-check/review"

def test_get_business_review_link(client):
    res = client.get("/api/businesses/test_cafe/review-link")
    assert res.status_code == 200
    data = res.json()
    assert data["business_id"] == "test_cafe"
    assert "review_url" in data

def test_update_business_config(client):
    payload = {
        "business_name": "Artisan Coffee Roasters",
        "google_review_url": "https://g.page/r/artisan-coffee/review"
    }
    res = client.post("/api/businesses/artisan_coffee/config", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["review_url"] == "https://g.page/r/artisan-coffee/review"
    assert data["is_configured"] is True

def test_generate_review_5_star(client):
    payload = {
        "business_id": "artisan_coffee",
        "rating": 5,
        "aspects": ["food", "service"],
        "user_note": "The espresso and pastry were wonderful, staff was super friendly.",
        "tone": "natural",
        "length": "medium"
    }
    res = client.post("/api/reviews/generate", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert "review" in data
    assert len(data["review"]) > 10
    assert "espresso" in data["review"].lower() or "pastry" in data["review"].lower()
    assert data["rating_consistent"] is True
    assert data["sentiment"] in ["Positive", "Neutral"]

def test_generate_review_3_star(client):
    payload = {
        "business_id": "artisan_coffee",
        "rating": 3,
        "aspects": ["service"],
        "user_note": "Service took longer than expected but coffee was okay.",
        "tone": "professional",
        "length": "short"
    }
    res = client.post("/api/reviews/generate", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert "review" in data
    assert data["rating_consistent"] is True

def test_validate_review_consistency(client):
    # Valid positive review for 5 stars
    res = client.post("/api/reviews/validate", json={
        "rating": 5,
        "review": "Absolutely wonderful atmosphere, fantastic coffee, and welcoming staff!"
    })
    assert res.status_code == 200
    data = res.json()
    assert data["rating_consistent"] is True
    assert data["sentiment"] == "Positive"

    # Inconsistent negative review for 5 stars
    res_inconsistent = client.post("/api/reviews/validate", json={
        "rating": 5,
        "review": "Horrible experience, rude staff, cold coffee, never returning!"
    })
    assert res_inconsistent.status_code == 200
    data_inc = res_inconsistent.json()
    assert data_inc["rating_consistent"] is False
    assert len(data_inc["warnings"]) > 0

def test_analytics_and_session(client):
    # Create session
    sess_res = client.post("/api/reviews/session", json={"business_id": "test_cafe"})
    assert sess_res.status_code == 200
    sess_id = sess_res.json()["session_id"]

    # Log event
    ev_res = client.post("/api/reviews/events", json={
        "session_id": sess_id,
        "event_name": "google_review_link_clicked",
        "metadata": {"source": "continue_button"}
    })
    assert ev_res.status_code == 200

    # Get analytics summary
    analytics_res = client.get("/api/reviews/analytics")
    assert analytics_res.status_code == 200
    analytics_data = analytics_res.json()
    assert "total_generations" in analytics_data
    assert "google_clicks" in analytics_data

def test_manager_reply_generation(client):
    payload = {
        "guest_review": "The iced matcha latte was incredible and staff was so welcoming!",
        "rating": 5,
        "guest_name": "Samantha",
        "manager_name": "Chef Marco",
        "tone": "gracious"
    }
    res = client.post("/api/reviews/manager-reply", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert "reply" in data
    assert "Samantha" in data["reply"]
    assert "Chef Marco" in data["reply"]

def test_private_feedback_escalation(client):
    payload = {
        "business_id": "test_cafe",
        "table_number": "Table 7",
        "rating": 1,
        "diner_note": "Waited 40 minutes for coffee and it was cold.",
        "aspects": ["Wait Time", "Coffee"],
        "guest_contact": "guest@example.com"
    }
    res = client.post("/api/reviews/private-feedback", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "escalated"
    assert "ticket_id" in data

def test_frontend_analytics_events_accepted(client):
    """Regression: all event names emitted by CustomerReview.jsx must be accepted.

    Previously these returned 422 because ALLOWED_ANALYTICS_EVENTS only
    contained server-side event names.
    """
    sess = client.post("/api/reviews/session", json={"business_id": "test_cafe"})
    sess_id = sess.json()["session_id"]

    frontend_events = [
        ("rating_selected", {"rating": 5}),
        ("aspects_selected", {"aspects": ["Breakfast", "Chai & Tea"]}),
        ("review_selected", {"review_id": "opt1"}),
        ("idea_selected", {"idea_id": "opt1"}),
        ("review_approved", {"length": 120, "direct_post": True}),
        ("google_review_handoff_started", {"review_id": "opt1"}),
        ("review_clipboard_success", {"review_id": "opt1"}),
        ("review_clipboard_failed", {"review_id": "opt1"}),
        ("google_maps_redirect", {"destination": "https://maps.google.com"}),
        ("google_review_link_opened", {}),
        ("private_feedback_sent", {}),
        ("language_selected", {"language": "gujarati"}),
    ]

    for event_name, metadata in frontend_events:
        res = client.post("/api/reviews/events", json={
            "session_id": sess_id,
            "event_name": event_name,
            "metadata": metadata,
        })
        assert res.status_code == 200, (
            f"Event '{event_name}' returned {res.status_code}: {res.text}"
        )
        assert res.json()["status"] == "recorded"

def test_unknown_analytics_event_rejected(client):
    """Unknown event names must still be rejected with 422."""
    res = client.post("/api/reviews/events", json={
        "event_name": "totally_made_up_event",
        "metadata": {},
    })
    assert res.status_code == 422

def _has_indic_unicode(text: str) -> bool:
    return any(0x0900 <= ord(c) <= 0x097F or 0x0A80 <= ord(c) <= 0x0AFF for c in text)


def test_generate_review_hindi_devanagari(client):
    """Romanized Hindi review generation (Latin script only) with zero fabrication."""
    payload = {
        "business_id": "default_business",
        "rating": 5,
        "aspects": ["Breakfast", "Chai & Tea"],
        "user_note": "Poha was fresh and tasty",
        "language": "hindi",
    }
    res = client.post("/api/reviews/generate", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert "review" in data
    review = data["review"]
    assert not _has_indic_unicode(review), "Romanized Hindi must NOT contain Devanagari/Gujarati Unicode"
    assert any(w in review.lower() for w in ["bahut", "achha", "aur", "raha", "pasand", "shandar"])
    # Never expose internal placeholder 'default_business'
    assert "default_business" not in review
    # User note should be incorporated
    assert "poha" in review.lower()
    # Consistent with 5 stars
    assert data["rating_consistent"] is True

def test_generate_review_gujarati_native_script(client):
    """Romanized Gujarati review generation (Latin script only) with zero fabrication and resolved business name."""
    payload = {
        "business_id": "default_business",
        "rating": 5,
        "aspects": ["Breakfast", "Chai & Tea"],
        "user_note": "Fafda jalebi was very good",
        "language": "gujarati",
    }
    res = client.post("/api/reviews/generate", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert "review" in data
    review = data["review"]
    assert not _has_indic_unicode(review), "Romanized Gujarati must NOT contain Gujarati/Devanagari Unicode"
    assert any(w in review.lower() for w in ["saras", "khub", "ane", "rahyo", "gamyo", "lagyu"])
    # Must never expose 'default_business' placeholder
    assert "default_business" not in review
    # User note incorporated
    assert "fafda" in review.lower()
    # Rating consistency
    assert data["rating_consistent"] is True

def test_multilingual_candidate_ideas(client):
    """Review candidate ideas generated in natural Latin-script Romanized Hindi, Romanized Gujarati, and English."""
    # 1. Romanized Hindi candidate ideas
    res_hi = client.post("/api/reviews/ideas", json={
        "rating": 5,
        "aspects": ["Taste", "Staff"],
        "user_note": "Special chai",
        "language": "hindi",
    })
    assert res_hi.status_code == 200
    ideas_hi = res_hi.json()["ideas"]
    assert len(ideas_hi) >= 3
    hi_text = " ".join([i["text"] for i in ideas_hi])
    assert not _has_indic_unicode(hi_text), "Hindi ideas must use Romanized Latin script"
    assert any(w in hi_text.lower() for w in ["bahut", "achha", "aur", "raha", "shandar"])
    assert "default_business" not in hi_text

    # 2. Romanized Gujarati candidate ideas
    res_gu = client.post("/api/reviews/ideas", json={
        "rating": 5,
        "aspects": ["Breakfast", "Cleanliness"],
        "user_note": "Food quality and chai were very good",
        "language": "gujarati",
    })
    assert res_gu.status_code == 200
    ideas_gu = res_gu.json()["ideas"]
    assert len(ideas_gu) >= 3
    gu_text = " ".join([i["text"] for i in ideas_gu])
    assert not _has_indic_unicode(gu_text), "Gujarati ideas must use Romanized Latin script"
    assert any(w in gu_text.lower() for w in ["saras", "khub", "ane", "rahyo", "gamyo"])
    assert "default_business" not in gu_text
    # Check distinct style labels & word lengths
    focus_labels = [i["focus"] for i in ideas_gu]
    assert focus_labels == ["Short & Natural", "Medium & Expressive", "Detailed & Personal"]
    wc = [len(i["text"].split()) for i in ideas_gu]
    assert wc[0] < wc[1] < wc[2], f"Expected Short < Medium < Detailed word lengths, got {wc}"

    # 3. English candidate ideas
    res_en = client.post("/api/reviews/ideas", json={
        "rating": 5,
        "aspects": ["Breakfast", "Staff"],
        "language": "english",
    })
    assert res_en.status_code == 200
    ideas_en = res_en.json()["ideas"]
    assert len(ideas_en) >= 3
    en_text = " ".join([i["text"] for i in ideas_en])
    assert "breakfast" in en_text.lower() or "chai" in en_text.lower()
    assert "default_business" not in en_text

def test_gujarati_review_with_english_proper_nouns_and_dynamic_tenant(client):
    """Verify Romanized Gujarati review preserves English proper nouns and resolves custom business name dynamically."""
    payload = {
        "business_id": "artisan_coffee",
        "rating": 5,
        "aspects": ["Chai / Coffee", "Food & Taste"],
        "user_note": "Cappuccino and Blueberry Muffin were outstanding",
        "language": "gujarati",
    }
    res = client.post("/api/reviews/generate", json=payload)
    assert res.status_code == 200
    review = res.json()["review"]
    assert not _has_indic_unicode(review), "Romanized Gujarati must stay in Latin script"
    assert any(w in review.lower() for w in ["saras", "khub", "ane", "rahyo", "lagyu"])
    # Never leak default_business
    assert "default_business" not in review
    # Preserves English proper nouns without corruption
    assert "cappuccino" in review.lower()
    # Resolves tenant name
    assert "artisan coffee" in review.lower()

def test_backward_compatibility_omitted_language(client):
    """When language is omitted, system gracefully defaults to English without breaking clients."""
    # Ideas endpoint without language
    res_ideas = client.post("/api/reviews/ideas", json={
        "rating": 4,
        "aspects": ["Breakfast"],
    })
    assert res_ideas.status_code == 200
    assert len(res_ideas.json()["ideas"]) >= 3

    # Generate endpoint without language
    res_gen = client.post("/api/reviews/generate", json={
        "rating": 4,
        "aspects": ["Breakfast"],
    })
    assert res_gen.status_code == 200
    assert "review" in res_gen.json()

def test_unknown_or_invalid_language_handling(client):
    """Unknown language inputs smoothly fall back to English without throwing errors."""
    res = client.post("/api/reviews/generate", json={
        "rating": 5,
        "aspects": ["Food"],
        "language": "esperanto_unsupported",
    })
    assert res.status_code == 200
    assert "review" in res.json()
    assert len(res.json()["review"]) > 10

def test_hospitality_specific_topics_configuration(client):
    """Hospitality categories (Cafe, Restaurant, Hotel, Salon) have tailored topic presets."""
    # Artisan Coffee has category "Cafe" without explicit topics override
    res = client.get("/api/businesses/artisan_coffee/review-link")
    assert res.status_code == 200
    topics = res.json()["topics"]
    assert "Chai / Coffee" in topics or "Food & Taste" in topics or "Cleanliness" in topics

def test_duplicate_submission_protection_idempotency(client):
    """Rapid duplicate submissions with identical payload return the existing ticket idempotently."""
    payload = {
        "business_id": "default_business",
        "rating": 2,
        "diner_note": "Soup was cold today and tea was delayed.",
        "aspects": ["Food & Taste"],
        "guest_contact": ""
    }
    res1 = client.post("/api/reviews/private-feedback", json=payload)
    assert res1.status_code == 200
    ticket_id_1 = res1.json()["ticket_id"]

    # Immediate second submission (rapid duplicate)
    res2 = client.post("/api/reviews/private-feedback", json=payload)
    assert res2.status_code == 200
    ticket_id_2 = res2.json()["ticket_id"]
    assert ticket_id_1 == ticket_id_2, "Rapid duplicate feedback must return idempotent ticket_id"
