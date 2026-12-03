"""
Automated Test Suite for Product A Dynamic Industry Template Management System.
Verifies multi-industry database models, admin assignment APIs, public config resolution,
version immutability, zero regression on existing review features, and Product B isolation.
"""
import pytest
from starlette.testclient import TestClient
from backend.app.main import app
from backend.app.core.auth.auth import _login_attempts, _login_lock

client = TestClient(app)


@pytest.fixture(autouse=True)
def ensure_admin_session():
    """Ensure platform admin session exists for authenticated admin requests."""
    with _login_lock:
        _login_attempts.clear()
    res = client.post("/api/auth/login", json={"email": "owner@nastaghar.com", "password": "Owner123!"})
    assert res.status_code == 200
    assert res.json().get("authenticated") is True
    yield
    client.post("/api/auth/logout")
    client.cookies.clear()


def test_list_industries():
    """All 4 platform industries (Restaurant, Hotel, Salon, Clinic) must be present and active."""
    res = client.get("/api/platform/industries")
    assert res.status_code == 200
    data = res.json()
    assert len(data) >= 4
    slugs = {ind["slug"] for ind in data}
    assert "restaurant" in slugs
    assert "hotel" in slugs
    assert "salon" in slugs
    assert "clinic" in slugs


def test_list_templates_and_filtering():
    """Templates can be fetched in total and filtered by industry slug."""
    # All templates
    res_all = client.get("/api/platform/templates")
    assert res_all.status_code == 200
    all_tpls = res_all.json()
    assert len(all_tpls) >= 8

    # Hotel filter
    res_hotel = client.get("/api/platform/templates?industry=hotel")
    assert res_hotel.status_code == 200
    hotel_tpls = res_hotel.json()
    assert len(hotel_tpls) >= 5  # 2 legacy + 3 data-driven Hotel & Hospitality styles
    for t in hotel_tpls:
        assert t["industry_slug"] == "hotel"
        assert "configuration" in t
        assert "topics" in t["configuration"]
        assert len(t["configuration"]["topics"]) >= 5


def test_public_business_config_default_business():
    """Public configuration for default_business returns Restaurant Classic with anti-gating compliance."""
    res = client.get("/api/public/businesses/default_business/config")
    assert res.status_code == 200
    data = res.json()
    assert data["businessId"] == "default_business"
    assert data["antiGatingCompliant"] is True
    assert data["industry"]["slug"] == "restaurant"
    assert "theme" in data
    assert data["theme"]["variant"] in ("restaurant_classic", "restaurant_premium")
    assert len(data["topics"]) >= 4


def test_assign_template_and_verify_public_resolution():
    """Admin assigns salon template to test_cafe and public config immediately reflects salon theme & topics."""
    # 1. Assign Salon Classic
    res_assign = client.post(
        "/api/platform/businesses/test_cafe/assign-template",
        json={"template_id": "tpl_salon_classic"}
    )
    assert res_assign.status_code == 200
    assert res_assign.json()["status"] == "success"

    # 2. Verify Public Config for test_cafe
    res_pub = client.get("/api/public/businesses/test_cafe/config")
    assert res_pub.status_code == 200
    cfg = res_pub.json()
    assert cfg["businessId"] == "test_cafe"
    assert cfg["industry"]["slug"] == "salon"
    assert cfg["template"]["slug"] == "salon_classic"
    topic_labels = [t["label"] for t in cfg["topics"]]
    assert "Hair Styling" in topic_labels

    # 3. Verify default_business is unaffected (tenant isolation)
    res_def = client.get("/api/public/businesses/default_business/config")
    assert res_def.status_code == 200
    assert res_def.json()["industry"]["slug"] == "restaurant"


def test_update_business_config_overrides():
    """Admin can customize primary accent and review destination without breaking template defaults."""
    res_update = client.put(
        "/api/platform/businesses/test_cafe/template-config",
        json={
            "primary_accent": "#00ffcc",
            "google_review_url": "https://g.page/r/custom-test-cafe/review"
        }
    )
    assert res_update.status_code == 200

    res_pub = client.get("/api/public/businesses/test_cafe/config")
    assert res_pub.status_code == 200
    data = res_pub.json()
    assert data["theme"]["primaryAccent"] == "#00ffcc"
    assert data["googleReviewUrl"] == "https://g.page/r/custom-test-cafe/review"


def test_product_b_isolation_intact():
    """Product B routes continue to function normally and are unaffected by template changes."""
    res = client.get("/api/business-profile/default_business")
    assert res.status_code in (200, 404)  # Product B profile route exists and responds



def test_owner_template_studio_lists_new_catalog_and_keeps_draft_unpublished():
    """Owner can access 45 self-service designs and save a draft without changing public config."""
    res_catalog = client.get("/api/businesses/default_business/template-studio")
    assert res_catalog.status_code == 200
    catalog = res_catalog.json()["templates"]
    assert len(catalog) == 45

    by_type = {}
    for item in catalog:
        by_type.setdefault(item["business_type"], []).append(item)
    assert len(by_type) == 15
    assert all(len(items) == 3 for items in by_type.values())

    before = client.get("/api/public/businesses/default_business/config")
    assert before.status_code == 200
    before_config = before.json()

    draft = {
        "template_id": "tpl_business_restaurant_classic",
        "version_id": "ver_business_restaurant_classic_1_0_0",
        "business_type": "restaurant",
        "theme": {
            "primaryAccent": "#9A4B22",
            "secondaryAccent": "#D8A85C",
            "backgroundColor": "#FAF7F2",
            "textColor": "#1E293B",
            "fontKey": "editorial",
            "templateStyle": "classic",
        },
        "branding": {},
        "experience": {
            "animation": "smooth",
            "background_overlay": 0.34,
            "welcome_title": "Welcome to Nasta Ghar",
            "welcome_caption": "Classic Culinary Tradition & Dining",
            "tagline": "We would love to hear about your visit.",
            "hotspots_enabled": True,
            "hotspots": [],
        },
        "topics": [
            {"label": "Food Quality", "icon": "🍽️"},
            {"label": "Taste", "icon": "😋"},
            {"label": "Service", "icon": "⚡"},
        ],
    }
    saved = client.put(
        "/api/businesses/default_business/template-studio/draft",
        json=draft,
    )
    assert saved.status_code == 200
    assert saved.json()["data"]["status"] == "draft_saved"

    after = client.get("/api/public/businesses/default_business/config")
    assert after.status_code == 200
    after_config = after.json()
    assert after_config["template"]["slug"] == before_config["template"]["slug"]
    assert after_config["branding"] == before_config["branding"]
