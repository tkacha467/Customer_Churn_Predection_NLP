"""
Comprehensive Automated Verification Suite for Product A:
Dynamic, Multi-Industry Review UI Template System & Internal Admin Studio.
Enforces 3-layer architecture:
  A. Vajra AI Main Admin Panel (require_platform_admin) -> Full Template Studio control
  B. Client / Owner Portal -> Template Studio removed & backend APIs strictly forbidden (403)
  C. Public Customer Review Page -> Published client design, assets, & full review flow
"""
import hashlib
import sqlite3
import struct
import time
from pathlib import Path
import zlib

import pytest
from fastapi.testclient import TestClient

from backend.app.core.auth.auth import (
    ADMIN_COOKIE,
    OWNER_COOKIE,
    SESSION_TTL_SECONDS,
    _login_attempts,
    _login_lock,
    _stores,
    generate_session_token,
    hash_password,
    hash_token,
)
from backend.app.core.database.migration import apply_phase2_schema_alterations
from backend.app.core.database.storage import ReviewStore
from backend.app.core.templates.studio_catalog import STUDIO_CATEGORIES, STUDIO_TEMPLATES
from backend.app.main import app
from backend.app.api.service import review_service
from scripts.migrate_review_studio import run_studio_migration


def _req_with_cookies(client, method, url, cookies=None, **kwargs):
    client.cookies.clear()
    if cookies:
        client.cookies.update(cookies)
    try:
        return client.request(method.upper(), url, **kwargs)
    finally:
        client.cookies.clear()


REQUIRED_15_CATEGORIES = {
    "restaurant",
    "cafe",
    "barber_shop",
    "gym_fitness",
    "shopping_mall",
    "clothing_store",
    "shoe_store",
    "dental_care",
    "salon_spa",
    "hotel_hospitality",
    "hospital_healthcare",
    "automobile_showroom",
    "coaching_classes",
    "electronics_store",
    "grocery_store",
}


def _make_valid_png(width: int = 128, height: int = 128, rgba=(27, 67, 50, 255)) -> bytes:
    """Builds a minimal valid PNG image with exact width/height."""
    def chunk(ctype: bytes, data: bytes) -> bytes:
        c = ctype + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    raw_rows = b"".join(b"\x00" + bytes(rgba) * width for _ in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw_rows))
        + chunk(b"IEND", b"")
    )


@pytest.fixture
def studio_env(tmp_path, monkeypatch):
    db_file = tmp_path / "studio_test.sqlite3"
    links_file = tmp_path / "studio_links.json"
    docs_dir = tmp_path / "documents"
    docs_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("REVIEW_DB_PATH", str(db_file))
    monkeypatch.setenv("BUSINESS_LINKS_PATH", str(links_file))
    monkeypatch.setenv("DOCUMENTS_PATH", str(docs_dir))

    with _login_lock:
        _login_attempts.clear()
    review_service._rate_limits.clear()

    store = ReviewStore(database_path=str(db_file))
    _stores[str(db_file)] = store
    review_service._store = store

    with store._connect() as con:
        apply_phase2_schema_alterations(con)

    # Tenant 1: Cafe Business
    store.upsert_tenant({
        "id": "biz_cafe_1",
        "slug": "roast-corner",
        "business_name": "Roast Corner Cafe",
        "category": "Cafe",
        "industry_id": "restaurant",
        "review_url": "https://search.google.com/local/writereview?placeid=ChIJCafe123",
        "entitlements": ["review_manager", "digital_card"],
    })
    store.upsert_business_profile("biz_cafe_1", {
        "display_name": "Roast Corner Cafe",
        "category": "Cafe",
        "is_published": True,
    })

    # Tenant 2: Barber Shop Business
    store.upsert_tenant({
        "id": "biz_barber_2",
        "slug": "blade-lounge",
        "business_name": "Blade & Bourbon Lounge",
        "category": "Barber Shop",
        "industry_id": "salon",
        "review_url": "https://search.google.com/local/writereview?placeid=ChIJBarber456",
        "entitlements": ["review_manager"],
    })
    store.upsert_business_profile("biz_barber_2", {
        "display_name": "Blade & Bourbon Lounge",
        "category": "Barber Shop",
        "is_published": True,
    })

    # Platform Super Administrator
    admin_u = store.create_user(
        "vajra.techworks@gmail.com",
        hash_password("SuperAdminPass!2026"),
        display_name="Vajra Platform Admin",
        is_platform_admin=True,
    )
    # Ordinary Business Owners & Manager
    u1 = store.create_user("owner1@roastcorner.test", hash_password("Password123!"), display_name="Cafe Owner")
    store.add_membership(u1["id"], "biz_cafe_1", role="owner")

    m1 = store.create_user("manager1@roastcorner.test", hash_password("Password123!"), display_name="Cafe Manager")
    store.add_membership(m1["id"], "biz_cafe_1", role="manager")

    u2 = store.create_user("owner2@bladelounge.test", hash_password("Password123!"), display_name="Barber Owner")
    store.add_membership(u2["id"], "biz_barber_2", role="owner")

    def make_cookie(user_id, tenant_id):
        raw_tok = generate_session_token()
        store.create_session(
            token_hash=hash_token(raw_tok),
            user_id=user_id,
            active_tenant_id=tenant_id,
            expires_at=time.time() + SESSION_TTL_SECONDS,
            ip_address="127.0.0.1",
            user_agent="StudioTestRunner",
        )
        return raw_tok

    return {
        "db_file": db_file,
        "store": store,
        "admin_cookie": make_cookie(admin_u["id"], "default_business"),
        "owner1_cookie": make_cookie(u1["id"], "biz_cafe_1"),
        "manager1_cookie": make_cookie(m1["id"], "biz_cafe_1"),
        "owner2_cookie": make_cookie(u2["id"], "biz_barber_2"),
    }


def test_admin_only_authorization_blocks_owners_managers_and_anonymous(studio_env):
    """Critical Security Test: Ordinary clients/owners MUST get 403 and unauthenticated 401 on ALL Studio APIs."""
    client = TestClient(app)
    owner_cookies = {OWNER_COOKIE: studio_env["owner1_cookie"]}
    mgr_cookies = {OWNER_COOKIE: studio_env["manager1_cookie"]}
    png = _make_valid_png(64, 64)

    protected_calls = [
        ("GET", "/api/platform/studio/catalog", None),
        ("GET", "/api/studio/catalog", None),
        ("GET", "/api/platform/businesses/biz_cafe_1/studio", None),
        ("GET", "/api/businesses/biz_cafe_1/studio", None),
        ("PUT", "/api/platform/businesses/biz_cafe_1/studio/draft", {"json": {"category_slug": "cafe", "template_id": "cafe_modern_bakery", "config": {}}}),
        ("PUT", "/api/businesses/biz_cafe_1/studio/draft", {"json": {"category_slug": "cafe", "template_id": "cafe_modern_bakery", "config": {}}}),
        ("POST", "/api/platform/businesses/biz_cafe_1/studio/publish", {"json": {}}),
        ("POST", "/api/businesses/biz_cafe_1/studio/publish", {"json": {}}),
        ("POST", "/api/platform/businesses/biz_cafe_1/studio/reset-default", {"json": {}}),
        ("POST", "/api/businesses/biz_cafe_1/studio/reset-default", {"json": {}}),
        ("POST", "/api/platform/businesses/biz_cafe_1/studio/logo", {"files": {"file": ("logo.png", png, "image/png")}}),
        ("POST", "/api/businesses/biz_cafe_1/studio/logo", {"files": {"file": ("logo.png", png, "image/png")}}),
        ("DELETE", "/api/platform/businesses/biz_cafe_1/studio/logo", None),
        ("DELETE", "/api/businesses/biz_cafe_1/studio/logo", None),
        ("POST", "/api/platform/businesses/biz_cafe_1/studio/cover-image", {"files": {"file": ("cover.png", png, "image/png")}}),
        ("POST", "/api/businesses/biz_cafe_1/studio/cover-image", {"files": {"file": ("cover.png", png, "image/png")}}),
        ("DELETE", "/api/platform/businesses/biz_cafe_1/studio/cover-image", None),
        ("DELETE", "/api/businesses/biz_cafe_1/studio/cover-image", None),
    ]

    for method, path, kwargs in protected_calls:
        kw = kwargs or {}
        # 1. Unauthenticated -> 401
        r_anon = client.request(method, path, **kw)
        assert r_anon.status_code == 401, f"Expected 401 for anonymous {method} {path}, got {r_anon.status_code}"

        # 2. Ordinary Owner -> 403 Forbidden
        r_own = _req_with_cookies(client, method, path, cookies=owner_cookies, **kw)
        assert r_own.status_code == 403, f"Expected 403 for owner {method} {path}, got {r_own.status_code}"

        # 3. Ordinary Manager -> 403 Forbidden
        r_mgr = _req_with_cookies(client, method, path, cookies=mgr_cookies, **kw)
        assert r_mgr.status_code == 403, f"Expected 403 for manager {method} {path}, got {r_mgr.status_code}"


def test_frontend_architecture_enforces_admin_only_studio():
    """Verify Owner Portal UI never mounts Template Studio while VajraAdmin exposes AdminTemplateStudio."""
    sidebar_src = Path("NastaGhar/frontend/src/components/portal/PortalSidebar.jsx").read_text(encoding="utf-8")
    portal_src = Path("NastaGhar/frontend/src/components/portal/UnifiedClientPortal.jsx").read_text(encoding="utf-8")
    admin_src = Path("NastaGhar/frontend/src/components/VajraAdmin.jsx").read_text(encoding="utf-8")
    admin_studio_src = Path("NastaGhar/frontend/src/components/admin/AdminTemplateStudio.jsx").read_text(encoding="utf-8")

    # Owner Portal restrictions
    assert "Review Setup & Studio" not in sidebar_src
    assert "studio-publish-btn" not in portal_src
    assert "studio/draft" not in portal_src
    assert "review-setup-readonly-notice" in portal_src

    # Admin Panel studio integration
    assert "AdminTemplateStudio" in admin_src
    assert "admin-nav-tab-studio" in admin_src
    assert "/api/platform/businesses/" in admin_studio_src
    assert "cover_position" in admin_studio_src


def test_catalog_contains_15_categories_and_3_distinct_templates_each(studio_env):
    client = TestClient(app)
    res = _req_with_cookies(client, 'get', "/api/platform/studio/catalog", cookies={OWNER_COOKIE: studio_env["admin_cookie"]})
    assert res.status_code == 200
    data = res.json()

    categories = data["categories"]
    templates = data["templates"]

    cat_slugs = {c["slug"] for c in categories}
    assert REQUIRED_15_CATEGORIES.issubset(cat_slugs), f"Missing categories: {REQUIRED_15_CATEGORIES - cat_slugs}"
    assert len(categories) >= 15

    # Verify each of the 15 categories has at least 3 genuinely distinct design options
    for cat_slug in REQUIRED_15_CATEGORIES:
        cat_tpls = [t for t in templates if t["category_slug"] == cat_slug]
        assert len(cat_tpls) >= 3, f"Category '{cat_slug}' only has {len(cat_tpls)} templates"
        directions = {t["design_direction"] for t in cat_tpls}
        assert {"classic", "minimal", "modern"}.issubset(directions), f"Missing design directions in {cat_slug}: {directions}"
        layouts = {t["config"]["layout"]["layout_variant"] for t in cat_tpls}
        assert len(layouts) == 3, f"Templates in {cat_slug} do not differ in layout architecture: {layouts}"

    # Verify frontend TemplateRenderer mounts DynamicStudioTemplate universally without legacy registry
    renderer_text = Path("NastaGhar/frontend/src/templates/TemplateRenderer.jsx").read_text(encoding="utf-8")
    assert "DynamicStudioTemplate" in renderer_text
    assert not Path("NastaGhar/frontend/src/templates/registry.js").exists()


def test_dynamic_extensibility_without_code_changes(studio_env):
    """Adding a brand-new category and template directly in SQLite immediately exposes it via admin catalog API."""
    store = studio_env["store"]
    now = time.time()
    with store._connect() as db:
        db.execute(
            """
            INSERT INTO studio_categories (
                id, slug, name, icon, description, canonical_industry_id, touchpoint_noun,
                default_tagline, note_placeholder, default_topics_json, sort_order, status, created_at, updated_at
            ) VALUES ('cat_pet_care', 'pet_care', 'Pet Care & Grooming', '🐾', 'Vet and pet grooming', 'salon', 'Grooming Table', 'Gentle Pet Care', 'Loved the grooming!', '[{"label":"Gentle Handling","icon":"🐾"}]', 99, 'active', ?, ?)
            """,
            (now, now),
        )
        db.execute(
            """
            INSERT INTO studio_templates (
                id, category_slug, name, design_direction, design_direction_label, description,
                version, configuration_json, sort_order, status, created_at, updated_at
            ) VALUES ('pet_classic_paws', 'pet_care', 'Happy Paws Classic', 'classic', 'Premium / Classic', 'Warm pet lounge', '1.0.0', '{"layout":{"layout_variant":"editorial_split"}}', 99, 'active', ?, ?)
            """,
            (now, now),
        )

    client = TestClient(app)
    res = _req_with_cookies(client, 'get', "/api/platform/studio/catalog?category=pet_care", cookies={OWNER_COOKIE: studio_env["admin_cookie"]})
    assert res.status_code == 200
    data = res.json()
    assert any(c["slug"] == "pet_care" for c in data["categories"])
    assert any(t["id"] == "pet_classic_paws" for t in data["templates"])


def test_logo_and_cover_upload_replace_remove_and_draft_privacy(studio_env):
    client = TestClient(app)
    admin_cookies = {OWNER_COOKIE: studio_env["admin_cookie"]}
    owner_cookies = {OWNER_COOKIE: studio_env["owner1_cookie"]}

    # 1. Reject dangerous SVG payload
    svg_res = _req_with_cookies(client, 'post', "/api/platform/businesses/biz_cafe_1/studio/logo", files={"file": ("evil.svg", b"<svg onload='alert(1)'></svg>", "image/svg+xml")}, cookies=admin_cookies)
    assert svg_res.status_code == 422

    # 2. Admin uploads valid PNG logo into draft
    png1 = _make_valid_png(128, 128, (92, 45, 22, 255))
    up_res = _req_with_cookies(client, 'post', "/api/platform/businesses/biz_cafe_1/studio/logo", files={"file": ("cafe_logo.png", png1, "image/png")}, cookies=admin_cookies)
    assert up_res.status_code == 200
    logo1_url = up_res.json()["url"]
    assert "/studio/logo/" in logo1_url

    # 3. Draft logo is visible to Admin preview, NOT to anonymous or non-admin callers before publish!
    assert _req_with_cookies(client, 'get', logo1_url, cookies=admin_cookies).status_code == 200
    assert client.get(logo1_url).status_code == 404
    assert _req_with_cookies(client, 'get', logo1_url, cookies=owner_cookies).status_code == 404

    reload_res = _req_with_cookies(client, 'get', "/api/platform/businesses/biz_cafe_1/studio", cookies=admin_cookies)
    assert reload_res.status_code == 200
    assert reload_res.json()["draft_config"]["branding"]["logo_url"] == logo1_url

    # 4. Admin uploads cover photograph
    cover_png = _make_valid_png(480, 200, (27, 67, 50, 255))
    cov_res = _req_with_cookies(client, 'post', "/api/platform/businesses/biz_cafe_1/studio/cover-image", files={"file": ("cafe_interior.png", cover_png, "image/png")}, cookies=admin_cookies)
    assert cov_res.status_code == 200
    cover_url = cov_res.json()["url"]
    assert _req_with_cookies(client, 'get', cover_url, cookies=admin_cookies).status_code == 200
    assert client.get(cover_url).status_code == 404  # Not published yet

    # 5. Admin publishes -> both logo and cover photograph become publicly accessible for customers
    pub_res = _req_with_cookies(client, 'post', "/api/platform/businesses/biz_cafe_1/studio/publish", json={
            "category_slug": "cafe",
            "template_id": "cafe_modern_bakery",
            "config": {
                "branding": {
                    "logo_url": logo1_url,
                    "cover_image_url": cover_url,
                    "cover_position": "50% 25%",
                    "cover_zoom": 1.25,
                    "cover_height": "tall",
                }
            },
        }, cookies=admin_cookies)
    assert pub_res.status_code == 200
    pub_logo_resp = client.get(logo1_url)
    assert pub_logo_resp.status_code == 200
    assert pub_logo_resp.headers.get("x-content-type-options") == "nosniff"
    assert client.get(cover_url).status_code == 200

    # 6. Admin replaces logo & removes cover -> fallback active on draft without affecting live until republished
    png2 = _make_valid_png(160, 80, (234, 88, 12, 255))
    rep_res = _req_with_cookies(client, 'post', "/api/platform/businesses/biz_cafe_1/studio/logo", files={"file": ("cafe_logo_v2.png", png2, "image/png")}, cookies=admin_cookies)
    assert rep_res.status_code == 200
    logo2_url = rep_res.json()["url"]
    assert logo2_url != logo1_url

    del_cover = _req_with_cookies(client, 'delete', "/api/platform/businesses/biz_cafe_1/studio/cover-image", cookies=admin_cookies)
    assert del_cover.status_code == 200
    assert del_cover.json()["studio"]["draft_config"]["branding"]["cover_image_url"] == ""
    assert client.get(cover_url).status_code == 200  # Previous published cover stays live until publish!


def test_draft_isolation_publish_and_restore_defaults(studio_env):
    client = TestClient(app)
    admin_cookies = {OWNER_COOKIE: studio_env["admin_cookie"]}

    png = _make_valid_png(128, 128)
    up_res = _req_with_cookies(client, 'post', "/api/platform/businesses/biz_cafe_1/studio/logo", files={"file": ("logo.png", png, "image/png")}, cookies=admin_cookies)
    logo_url = up_res.json()["url"]

    cover_png = _make_valid_png(600, 240, (92, 45, 22, 255))
    cov_res = _req_with_cookies(client, 'post', "/api/platform/businesses/biz_cafe_1/studio/cover-image", files={"file": ("interior.png", cover_png, "image/png")}, cookies=admin_cookies)
    cover_url = cov_res.json()["url"]

    draft_payload = {
        "category_slug": "cafe",
        "template_id": "cafe_modern_bakery",
        "config": {
            "business_name": "Roast Corner Studio",
            "google_review_url": "https://search.google.com/local/writereview?placeid=ChIJCafe123",
            "branding": {
                "tagline": "Single Origin Pour Over & Croissants",
                "logo_url": logo_url,
                "cover_image_url": cover_url,
                "cover_position": "50% 30%",
                "cover_zoom": 1.2,
                "cover_height": "tall",
                "show_logo": True,
                "show_cover_image": True,
            },
            "theme": {
                "primary_color": "#b91c1c",
                "secondary_color": "#f59e0b",
                "background_color": "#fff7ed",
                "text_color": "#1c1917",
                "button_color": "#b91c1c",
                "heading_font_key": "space_grotesk",
                "body_font_key": "dm_sans",
            },
            "layout": {
                "layout_variant": "modern_hero",
                "header_style": "hero_banner",
                "button_style": "elevated",
                "button_shape": "pill",
            },
            "topics": [
                {"label": "Espresso Shots", "icon": "☕"},
                {"label": "Butter Croissant", "icon": "🥐"},
            ],
        },
    }
    draft_res = _req_with_cookies(client, 'put', "/api/platform/businesses/biz_cafe_1/studio/draft", json=draft_payload, cookies=admin_cookies)
    assert draft_res.status_code == 200
    assert draft_res.json()["studio"]["has_unpublished_changes"] is True
    assert draft_res.json()["studio"]["is_published"] is False

    # Verify Public endpoint does NOT serve unpublished draft yet
    pub_before = client.get("/api/public/businesses/biz_cafe_1/config").json()
    assert pub_before["template"]["id"] != "cafe_modern_bakery"

    # Reload Studio -> verify draft persisted
    reloaded = _req_with_cookies(client, 'get', "/api/platform/businesses/biz_cafe_1/studio", cookies=admin_cookies).json()
    assert reloaded["draft_template_id"] == "cafe_modern_bakery"
    assert reloaded["draft_config"]["theme"]["primary_color"] == "#b91c1c"
    assert reloaded["draft_config"]["branding"]["cover_position"] == "50% 30%"

    # Publish Design -> Live public config immediately reflects published template, cover focal & branding
    pub_action = _req_with_cookies(client, 'post', "/api/platform/businesses/biz_cafe_1/studio/publish", json={}, cookies=admin_cookies)
    assert pub_action.status_code == 200
    assert pub_action.json()["studio"]["published_version"] == 1
    assert pub_action.json()["studio"]["has_unpublished_changes"] is False

    pub_after = client.get("/api/public/businesses/biz_cafe_1/config").json()
    assert pub_after["template"]["id"] == "cafe_modern_bakery"
    assert pub_after["template"]["is_studio_template"] is True
    assert pub_after["businessName"] == "Roast Corner Studio"
    assert pub_after["theme"]["primaryColor"] == "#b91c1c"
    assert pub_after["branding"]["logoUrl"] == logo_url
    assert pub_after["branding"]["coverImageUrl"] == cover_url
    assert pub_after["branding"]["coverPosition"] == "50% 30%"
    assert pub_after["branding"]["coverZoom"] == 1.2
    assert pub_after["layout"]["button_shape"] == "pill"
    assert pub_after["antiGatingCompliant"] is True

    # Verify saving a subsequent draft (v2) does NOT clobber v1 live public output
    v2_draft = _req_with_cookies(client, 'put', "/api/platform/businesses/biz_cafe_1/studio/draft", json={"category_slug": "cafe", "template_id": "cafe_classic_roastery", "config": {"business_name": "Draft Cafe Override"}}, cookies=admin_cookies)
    assert v2_draft.status_code == 200
    pub_still_v1 = client.get("/api/public/businesses/biz_cafe_1/config").json()
    assert pub_still_v1["template"]["id"] == "cafe_modern_bakery"
    assert pub_still_v1["businessName"] == "Roast Corner Studio"

    # Restore Default Settings
    reset_res = _req_with_cookies(client, 'post', "/api/platform/businesses/biz_cafe_1/studio/reset-default", json={"category_slug": "cafe", "template_id": "cafe_modern_bakery"}, cookies=admin_cookies)
    assert reset_res.status_code == 200
    reset_cfg = reset_res.json()["studio"]["draft_config"]
    assert reset_cfg["theme"]["primary_color"].lower() == "#ea580c"
    assert reset_cfg["google_review_url"] == "https://search.google.com/local/writereview?placeid=ChIJCafe123"


def test_multi_business_isolation_and_asset_scoping(studio_env):
    """Superadmin configures two separate client businesses with zero data mixing or cross-tenant asset leakage."""
    client = TestClient(app)
    admin = {OWNER_COOKIE: studio_env["admin_cookie"]}

    # Client 1: Cafe Minimal
    png1 = _make_valid_png(128, 128, (10, 20, 30, 255))
    logo1 = _req_with_cookies(client, 'post', "/api/platform/businesses/biz_cafe_1/studio/logo", files={"file": ("l1.png", png1, "image/png")}, cookies=admin).json()["url"]
    p1 = _req_with_cookies(client, 'post', "/api/platform/businesses/biz_cafe_1/studio/publish", json={
            "category_slug": "cafe",
            "template_id": "cafe_minimal_pour",
            "config": {"business_name": "Roast Corner Cafe", "branding": {"logo_url": logo1}},
        }, cookies=admin)
    assert p1.status_code == 200

    # Client 2: Barber Modern Blade
    png2 = _make_valid_png(128, 128, (200, 100, 20, 255))
    logo2 = _req_with_cookies(client, 'post', "/api/platform/businesses/biz_barber_2/studio/logo", files={"file": ("l2.png", png2, "image/png")}, cookies=admin).json()["url"]
    p2 = _req_with_cookies(client, 'post', "/api/platform/businesses/biz_barber_2/studio/publish", json={
            "category_slug": "barber_shop",
            "template_id": "barber_modern_blade",
            "config": {"business_name": "Blade & Bourbon Lounge", "branding": {"logo_url": logo2}},
        }, cookies=admin)
    assert p2.status_code == 200

    # Verify independent live public configs
    pub1 = client.get("/api/public/businesses/biz_cafe_1/config").json()
    pub2 = client.get("/api/public/businesses/biz_barber_2/config").json()
    assert pub1["template"]["id"] == "cafe_minimal_pour"
    assert pub1["branding"]["logoUrl"] == logo1
    assert pub2["template"]["id"] == "barber_modern_blade"
    assert pub2["branding"]["logoUrl"] == logo2

    # Cross-tenant asset filename scoping check -> 404 Not Found
    barber_filename = logo2.split("/")[-1]
    assert client.get(f"/api/businesses/biz_cafe_1/studio/logo/{barber_filename}").status_code == 404
    assert _req_with_cookies(client, 'get', f"/api/businesses/biz_cafe_1/studio/logo/{barber_filename}", cookies={OWNER_COOKIE: studio_env["owner1_cookie"]}).status_code == 404


def test_review_flow_preservation_after_studio_publish(studio_env):
    """Publishing via admin preserves customer session, review ideas, private feedback, and ordinary owner analytics."""
    client = TestClient(app)
    admin = {OWNER_COOKIE: studio_env["admin_cookie"]}
    owner1 = {OWNER_COOKIE: studio_env["owner1_cookie"]}

    pub = _req_with_cookies(client, 'post', "/api/platform/businesses/biz_cafe_1/studio/publish", json={
            "category_slug": "cafe",
            "template_id": "cafe_classic_roastery",
            "config": {
                "business_name": "Roast Corner Cafe",
                "google_review_url": "https://search.google.com/local/writereview?placeid=ChIJCafe123",
                "topics": [{"label": "Coffee & Beverages", "icon": "☕"}, {"label": "Fresh Bakes & Snacks", "icon": "🥐"}],
            },
        }, cookies=admin)
    assert pub.status_code == 200

    # Verify subdomain slug resolves published studio template identically
    pub_by_slug = client.get("/api/public/businesses/roast-corner/config")
    assert pub_by_slug.status_code == 200
    assert pub_by_slug.json()["template"]["id"] == "cafe_classic_roastery"

    # Customer opens review session -> gets CSTO token
    sess_res = client.post("/api/reviews/session", json={"business_id": "biz_cafe_1", "table_number": "Table 3"})
    assert sess_res.status_code == 200
    token = sess_res.json()["customer_session_token"]
    assert token

    # Submit private feedback under custom studio tenant
    fb_res = client.post(
        "/api/reviews/private-feedback",
        headers={"X-Customer-Session": token},
        json={
            "business_id": "biz_cafe_1",
            "table_number": "Table 3",
            "rating": 2,
            "diner_note": "Espresso could be hotter",
            "aspects": ["Coffee & Beverages"],
        },
    )
    assert fb_res.status_code == 200
    assert fb_res.json()["status"] in ("received", "escalated")

    # Ordinary client/owner still retains full legitimate access to Analytics & Private Feedback Inbox
    ana_res = _req_with_cookies(client, 'get', "/api/reviews/analytics?business_id=biz_cafe_1", cookies=owner1)
    assert ana_res.status_code == 200
    tix_res = _req_with_cookies(client, 'get', "/api/reviews/private-tickets?business_id=biz_cafe_1", cookies=owner1)
    assert tix_res.status_code == 200
    assert len(tix_res.json()) >= 1


def test_studio_migration_script_dry_run_apply_and_rollback(tmp_path):
    db_file = tmp_path / "mig_test.sqlite3"
    with sqlite3.connect(str(db_file)) as conn:
        conn.execute("CREATE TABLE tenants (id TEXT PRIMARY KEY)")
        conn.commit()

    pre_hash = hashlib.sha256(db_file.read_bytes()).hexdigest()
    dry = run_studio_migration(str(db_file), dry_run=True)
    assert dry["status"] == "success"
    assert dry["mode"] == "dry_run"
    assert hashlib.sha256(db_file.read_bytes()).hexdigest() == pre_hash

    applied = run_studio_migration(str(db_file), dry_run=False)
    assert applied["status"] == "success"
    assert applied["mode"] == "apply"
    assert applied["categories_count"] >= 15
    assert applied["templates_count"] >= 45

    rolled = run_studio_migration(str(db_file), rollback=True)
    assert rolled["status"] == "success"
    assert rolled["mode"] == "rollback"


def test_client_review_content_crud_and_design_isolation(studio_env):
    """
    Phase 1 & 6 Verification:
    - Owners can add/edit/delete/toggle/reorder items & review aspects per category.
    - Design/theme/template/logo/cover fields sent to client content API are strictly rejected (422).
    - Cross-tenant owner & staff PUT are rejected (403).
    - Admin-published studio design & theme remain completely untouched while public config & AI ideas
      immediately reflect the client's enabled offerings & aspects.
    """
    import re
    client = TestClient(app)
    store = studio_env["store"]
    admin = {OWNER_COOKIE: studio_env["admin_cookie"]}
    owner1 = {OWNER_COOKIE: studio_env["owner1_cookie"]}
    owner2 = {OWNER_COOKIE: studio_env["owner2_cookie"]}

    # Add a staff member for biz_cafe_1 to verify GET allowed / PUT 403
    staff_u = store.create_user("staff1@roastcorner.test", hash_password("Password123!"), display_name="Cafe Staff")
    store.add_membership(staff_u["id"], "biz_cafe_1", role="staff")
    staff_tok = generate_session_token()
    store.create_session(
        token_hash=hash_token(staff_tok),
        user_id=staff_u["id"],
        active_tenant_id="biz_cafe_1",
        expires_at=time.time() + SESSION_TTL_SECONDS,
        ip_address="127.0.0.1",
        user_agent="StudioTestRunner",
    )
    staff1 = {OWNER_COOKIE: staff_tok}

    # 1. Admin publishes specific template & theme for biz_cafe_1
    pub = _req_with_cookies(client, 'post', "/api/platform/businesses/biz_cafe_1/studio/publish", json={
            "category_slug": "cafe",
            "template_id": "cafe_minimal_pour",
            "config": {
                "business_name": "Roast Corner Cafe",
                "google_review_url": "https://search.google.com/local/writereview?placeid=ChIJCafe123",
                "theme": {"primary_color": "#2E4057"},
            },
        }, cookies=admin)
    assert pub.status_code == 200

    # 2. Owner reads category-adapted review content (cafe items & aspects)
    get_res = _req_with_cookies(client, 'get', "/api/businesses/biz_cafe_1/review-content", cookies=owner1)
    assert get_res.status_code == 200
    initial_data = get_res.json()
    assert initial_data["category_slug"] == "cafe"
    assert initial_data["read_only"] is False
    assert len(initial_data["items"]) >= 1
    assert len(initial_data["aspects"]) >= 1

    # 3. Design privacy: sending any design/theme/template key is forbidden (422)
    for bad_key in ("template_id", "theme", "primary_color", "logo_url", "cover_image_url", "layout"):
        bad_res = _req_with_cookies(client, 'put', "/api/businesses/biz_cafe_1/review-content", json={"items": [], "aspects": [], bad_key: "tamper"}, cookies=owner1)
        assert bad_res.status_code == 422, f"Expected 422 for design key '{bad_key}', got {bad_res.status_code}"

    # 4. Cross-tenant & staff authorization boundaries
    assert _req_with_cookies(client, 'get', "/api/businesses/biz_cafe_1/review-content", cookies=owner2).status_code == 403
    assert _req_with_cookies(client, 'put', "/api/businesses/biz_cafe_1/review-content", json={"items": [], "aspects": []}, cookies=owner2).status_code == 403
    assert _req_with_cookies(client, 'get', "/api/businesses/biz_cafe_1/review-content", cookies=staff1).status_code == 200
    assert _req_with_cookies(client, 'get', "/api/businesses/biz_cafe_1/review-content", cookies=staff1).json()["read_only"] is True
    assert _req_with_cookies(client, 'put', "/api/businesses/biz_cafe_1/review-content", json={"items": [], "aspects": []}, cookies=staff1).status_code == 403

    # 5. Owner adds a new beverage, edits an item, removes an item, adds & reorders aspects, disables one
    updated_payload = {
        "items": [
            {"id": "itm_nitro", "name": "Cold Brew Nitro", "category_group": "Cold Coffee", "description": "Velvety slow-steeped espresso tonic", "enabled": True, "sort_order": 0},
            {"id": "itm_matcha", "name": "Iced Matcha Latte", "category_group": "Specialty Drinks", "description": "Ceremonial oat milk blend", "enabled": True, "sort_order": 1},
            {"id": "itm_hidden", "name": "Seasonal Pumpkin Tart", "category_group": "Bakery & Pastries", "description": "Sold out item", "enabled": False, "sort_order": 2},
        ],
        "aspects": [
            {"id": "asp_patio", "label": "Outdoor Patio", "description": "Shaded courtyard seating", "icon": "🌿", "enabled": True, "sort_order": 0},
            {"id": "asp_brew", "label": "Specialty Brews", "description": "Single-origin pour overs", "icon": "☕", "enabled": True, "sort_order": 1},
            {"id": "asp_off", "label": "Late Night Music", "description": "Disabled highlight", "icon": "🎵", "enabled": False, "sort_order": 2},
        ],
    }
    put_res = _req_with_cookies(client, 'put', "/api/businesses/biz_cafe_1/review-content", json=updated_payload, cookies=owner1)
    assert put_res.status_code == 200
    saved = put_res.json()["content"]
    assert [i["name"] for i in saved["items"]] == ["Cold Brew Nitro", "Iced Matcha Latte", "Seasonal Pumpkin Tart"]
    assert [a["label"] for a in saved["aspects"]] == ["Outdoor Patio", "Specialty Brews", "Late Night Music"]

    # 6. Public config reflects ONLY enabled items & aspects while Admin theme/template stays intact
    pub_cfg = client.get("/api/public/businesses/biz_cafe_1/config")
    assert pub_cfg.status_code == 200
    pub_json = pub_cfg.json()
    assert pub_json["template"]["id"] == "cafe_minimal_pour"
    assert pub_json["theme"]["primary_color"].lower() == "#2e4057"
    assert pub_json["antiGatingCompliant"] is True
    assert "placeid=ChIJCafe123" in pub_json["googleReviewUrl"]
    assert [t["label"] for t in pub_json["topics"]] == ["Outdoor Patio", "Specialty Brews"]
    assert [i["name"] for i in pub_json["catalogItems"]] == ["Cold Brew Nitro", "Iced Matcha Latte"]
    assert "Seasonal Pumpkin Tart" not in [i["name"] for i in pub_json["catalogItems"]]
    assert "Late Night Music" not in [t["label"] for t in pub_json["topics"]]

    # 7. Accept-Language auto-detection + Romanized HI/GU + 3 distinct lengths
    sess = client.post("/api/reviews/session", json={"business_id": "biz_cafe_1", "table_number": "Table 2"}).json()
    tok = sess["customer_session_token"]

    for accept_lang, expected_lang in [("gu-IN,gu;q=0.9", "gu"), ("hi-IN,hi;q=0.9", "hi"), ("en-US,en;q=0.9", "en")]:
        ideas_res = client.post(
            "/api/reviews/ideas",
            headers={"X-Customer-Session": tok, "Accept-Language": accept_lang},
            json={
                "business_id": "biz_cafe_1",
                "rating": 5,
                "aspects": ["Cold Brew Nitro", "Outdoor Patio"],
            },
        )
        assert ideas_res.status_code == 200, ideas_res.text
        ideas = ideas_res.json()["ideas"]
        assert len(ideas) == 3
        wc = [len(it["text"].split()) for it in ideas]
        assert wc[0] < wc[1] < wc[2], f"Expected Short < Medium < Detailed for {accept_lang}, got {wc}"
        combined = " ".join(it["text"] for it in ideas)
        assert not re.search(r"[\u0900-\u097F\u0A80-\u0AFF]", combined), f"Unexpected Indic Unicode script in {accept_lang}: {combined}"
        assert "cold brew nitro" in combined.lower()
        assert "outdoor patio" in combined.lower() or "patio" in combined.lower()
        if expected_lang == "gu":
            assert any(w in combined.lower() for w in ["saras", "khub", "ane", "rahyo", "gamyo"])
        elif expected_lang == "hi":
            assert any(w in combined.lower() for w in ["bahut", "achha", "aur", "raha", "pasand"])

    # 8. Persistence across simulated app restart (fresh ReviewStore on same DB)
    restarted_store = ReviewStore(database_path=str(studio_env["db_file"]))
    restarted_content = restarted_store.content_repo.get_content("biz_cafe_1")
    assert [i["name"] for i in restarted_content["items"]] == ["Cold Brew Nitro", "Iced Matcha Latte", "Seasonal Pumpkin Tart"]
    restarted_pub = restarted_store.template_repo.get_public_business_config("biz_cafe_1")
    assert restarted_pub["template"]["id"] == "cafe_minimal_pour"
    assert [t["label"] for t in restarted_pub["topics"]] == ["Outdoor Patio", "Specialty Brews"]


def test_romanized_script_fidelity_rejects_english_false_friends_and_indic_unicode():
    """
    Regression check: validate_script_fidelity must reject untranslated pure English
    even with substring lookalikes ('the', 'checked', 'kitchen') as well as Indic Unicode glyphs.
    """
    assert review_service.validate_script_fidelity("The kitchen checked out great for us.", "hindi") is False
    assert review_service.validate_script_fidelity("The kitchen checked out great for us.", "gujarati") is False
    assert review_service.validate_script_fidelity("Yahan ki coffee bahut achhi thi.", "hindi") is True
    assert review_service.validate_script_fidelity("Ahi ni coffee khub saras hati.", "gujarati") is True
    assert review_service.validate_script_fidelity("यहाँ की कॉफी बहुत अच्छी थी।", "hindi") is False
    assert review_service.validate_script_fidelity("અહીંની કોફી ખૂબ સરસ હતી.", "gujarati") is False


def test_studio_migration_atomic_rollback_on_failure(tmp_path, monkeypatch):
    """Regression: Mid-migration exception must roll back DDL/DML cleanly with zero partial tables."""
    import scripts.migrate_review_studio as mig_mod

    db_file = tmp_path / "atomic_fail.sqlite3"
    with sqlite3.connect(str(db_file)) as conn:
        conn.execute("CREATE TABLE tenants (id TEXT PRIMARY KEY)")
        conn.execute("INSERT INTO tenants VALUES ('existing_tenant')")
        conn.commit()

    def _boom(_conn):
        raise RuntimeError("Simulated mid-migration seed failure")

    monkeypatch.setattr(mig_mod, "seed_studio_catalog", _boom)
    with pytest.raises(RuntimeError, match="Simulated mid-migration seed failure"):
        mig_mod.run_studio_migration(str(db_file), dry_run=False)

    with sqlite3.connect(str(db_file)) as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        existing = conn.execute("SELECT id FROM tenants").fetchall()
    assert tables == {"tenants"}, f"Partial tables leaked on failed migration: {tables}"
    assert existing == [("existing_tenant",)]


def test_cover_upload_auto_initializes_studio_tables_in_dev_and_returns_503_in_prod(studio_env, monkeypatch, caplog):
    """
    Regression for HTTP 500 on POST /api/platform/businesses/{id}/studio/cover-image:
    When an existing database lacks review_ui_studios tables:
      - In development/unconfigured local mode, upload initializes studio schema cleanly -> 200 OK.
      - In production mode, fails closed with ZERO silent DDL -> 503 actionable error (never 500).
    """
    client = TestClient(app, base_url="https://testserver")
    store = studio_env["store"]
    admin = {OWNER_COOKIE: studio_env["admin_cookie"]}
    png_bytes = _make_valid_png(128, 128, (30, 60, 90, 255))

    # Drop studio tables to simulate pre-studio DB
    with store._connect() as db:
        db.execute("DROP TABLE IF EXISTS review_ui_studios")
        db.execute("DROP TABLE IF EXISTS studio_templates")
        db.execute("DROP TABLE IF EXISTS studio_categories")
        db.commit()

    # 1. Production mode must fail closed cleanly with 503 (never 500 or silent DDL)
    monkeypatch.setenv("ENVIRONMENT", "production")
    caplog.clear()
    res_prod = _req_with_cookies(client, 'post', "/api/platform/businesses/biz_cafe_1/studio/cover-image", files={"file": ("cover.png", png_bytes, "image/png")}, cookies=admin, headers={"Origin": "http://localhost:5173"})
    assert res_prod.status_code == 503
    assert "migrate_review_studio.py" in caplog.text
    with store._connect() as db:
        exists_in_prod = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='review_ui_studios'"
        ).fetchone()
    assert exists_in_prod is None

    # 2. Local unconfigured / development mode auto-initializes studio tables cleanly -> 200 OK
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    res_dev = _req_with_cookies(client, 'post', "/api/platform/businesses/biz_cafe_1/studio/cover-image", files={"file": ("cover.png", png_bytes, "image/png")}, cookies=admin)
    assert res_dev.status_code == 200, res_dev.text
    assert "/studio/cover-image/" in res_dev.json()["url"]
    assert res_dev.json()["studio"]["draft_config"]["branding"]["cover_image_url"] == res_dev.json()["url"]


def test_cover_upload_accepts_large_6mib_image_and_rejects_over_20mib_with_413(studio_env):
    """
    Regression for HTTP 413 when uploading high-resolution smartphone/AI cover photos (> 5 MiB):
      - Cover images above the previous 5 MiB cap (~5.5 MiB) are now accepted (200 OK).
      - Payloads exceeding the 20 MiB cap are cleanly rejected with HTTP 413.
    """
    import struct
    import zlib
    from backend.app.api.studio_routes import MAX_STUDIO_COVER_BYTES

    client = TestClient(app)
    admin = {OWNER_COOKIE: studio_env["admin_cookie"]}

    # Construct a valid ~5.5 MiB PNG (with trailing PNG ancillary data / valid tEXt chunk before IEND)
    base_png = _make_valid_png(128, 128, (60, 40, 25, 255))
    iend_marker = b"\x00\x00\x00\x00IEND\xaeB`\x82"
    assert base_png.endswith(iend_marker)
    payload_text = b"Comment\x00" + (b"A" * (5_600_000))
    text_chunk = (
        struct.pack(">I", len(payload_text))
        + b"tEXt"
        + payload_text
        + struct.pack(">I", zlib.crc32(b"tEXt" + payload_text) & 0xFFFFFFFF)
    )
    large_valid_png = base_png[:-len(iend_marker)] + text_chunk + iend_marker
    assert 5 * 1024 * 1024 < len(large_valid_png) < MAX_STUDIO_COVER_BYTES

    res_ok = _req_with_cookies(client, 'post', "/api/platform/businesses/biz_cafe_1/studio/cover-image", files={"file": ("large_hd_cover.png", large_valid_png, "image/png")}, cookies=admin)
    assert res_ok.status_code == 200, res_ok.text
    assert "/studio/cover-image/" in res_ok.json()["url"]

    oversized_payload = base_png[:-len(iend_marker)] + (b"0" * (MAX_STUDIO_COVER_BYTES + 1024)) + iend_marker
    res_413 = _req_with_cookies(client, 'post', "/api/platform/businesses/biz_cafe_1/studio/cover-image", files={"file": ("huge_cover.png", oversized_payload, "image/png")}, cookies=admin)
    assert res_413.status_code == 413
    assert "20 MiB" in res_413.json()["detail"]


def test_admin_cookie_draft_studio_logo_and_cover_retrieval_and_dual_session_isolation(studio_env):
    """
    Root-cause regression test for studio asset 404s in Admin Preview:
    Admin login sets ADMIN_COOKIE (nasta_admin_session), NOT OWNER_COOKIE.
    GET /api/businesses/{id}/studio/logo/{file} & cover-image/{file} must recognize ADMIN_COOKIE
    for unpublished draft assets even when paired with an ordinary owner's OWNER_COOKIE,
    while keeping unpublished drafts hidden (404) from non-admin callers and missing files 404.
    """
    client = TestClient(app)

    # Real /api/auth/login flow with session_scope="admin"
    login_res = client.post(
        "/api/auth/login",
        json={
            "email": "vajra.techworks@gmail.com",
            "password": "SuperAdminPass!2026",
            "session_scope": "admin",
        },
    )
    assert login_res.status_code == 200
    assert ADMIN_COOKIE in login_res.cookies
    real_admin_cookie = login_res.cookies[ADMIN_COOKIE]

    admin_only = {ADMIN_COOKIE: real_admin_cookie}
    owner_only = {OWNER_COOKIE: studio_env["owner1_cookie"]}
    dual_cookies = {OWNER_COOKIE: studio_env["owner1_cookie"], ADMIN_COOKIE: real_admin_cookie}

    png_logo = _make_valid_png(128, 128, (27, 67, 50, 255))
    png_cover = _make_valid_png(320, 160, (120, 60, 20, 255))

    up_logo = _req_with_cookies(
        client,
        "post",
        "/api/platform/businesses/biz_cafe_1/studio/logo",
        files={"file": ("admin_draft_logo.png", png_logo, "image/png")},
        cookies=admin_only,
    )
    assert up_logo.status_code == 200
    logo_url = up_logo.json()["url"]
    assert "slogo_biz_cafe_1_" in logo_url

    up_cover = _req_with_cookies(
        client,
        "post",
        "/api/platform/businesses/biz_cafe_1/studio/cover-image",
        files={"file": ("admin_draft_cover.png", png_cover, "image/png")},
        cookies=admin_only,
    )
    assert up_cover.status_code == 200
    cover_url = up_cover.json()["url"]

    # Admin using ADMIN_COOKIE only OR dual browser cookies can preview unpublished draft assets (200 OK)
    assert _req_with_cookies(client, "get", logo_url, cookies=admin_only).status_code == 200
    assert _req_with_cookies(client, "get", logo_url, cookies=dual_cookies).status_code == 200
    assert _req_with_cookies(client, "get", cover_url, cookies=admin_only).status_code == 200
    assert _req_with_cookies(client, "get", cover_url, cookies=dual_cookies).status_code == 200

    # Anonymous and non-admin owner must still receive 404 for unpublished drafts
    assert client.get(logo_url).status_code == 404
    assert _req_with_cookies(client, "get", logo_url, cookies=owner_only).status_code == 404
    assert _req_with_cookies(client, "get", cover_url, cookies=owner_only).status_code == 404

    # Missing file on disk still returns genuine 404 even for authenticated admin
    missing_url = logo_url.rsplit("/", 1)[0] + "/slogo_biz_cafe_1_deadbeef1234_1796700000_abcd1234.png"
    assert _req_with_cookies(client, "get", missing_url, cookies=admin_only).status_code == 404


def test_shared_logo_replacement_preserves_file_referenced_by_published_studio(studio_env):
    """
    Regression test: Replacing or deleting Shared Business Logo must not unlink a logo file
    that is still referenced in Product A Review Studio's published or draft configuration.
    """
    client = TestClient(app)
    owner_cookies = {OWNER_COOKIE: studio_env["owner1_cookie"]}
    admin_cookies = {ADMIN_COOKIE: studio_env["admin_cookie"]}

    png1 = _make_valid_png(128, 128, (20, 80, 50, 255))
    png2 = _make_valid_png(128, 128, (180, 70, 20, 255))

    up1 = _req_with_cookies(
        client,
        "post",
        "/api/businesses/biz_cafe_1/shared-profile/logo",
        files={"file": ("shared_v1.png", png1, "image/png")},
        cookies=owner_cookies,
    )
    assert up1.status_code == 200
    logo1_url = up1.json()["logo_path"]

    # Admin publishes studio capturing logo1_url in published_config_json
    pub_res = _req_with_cookies(
        client,
        "post",
        "/api/platform/businesses/biz_cafe_1/studio/publish",
        json={"category_slug": "cafe", "template_id": "cafe_modern_bakery", "config": {}},
        cookies=admin_cookies,
    )
    assert pub_res.status_code == 200
    assert pub_res.json()["studio"]["published_config"]["branding"]["logo_url"] == logo1_url

    # Owner replaces shared logo with logo2 -> logo1 file MUST remain accessible for published review UI
    up2 = _req_with_cookies(
        client,
        "post",
        "/api/businesses/biz_cafe_1/shared-profile/logo",
        files={"file": ("shared_v2.png", png2, "image/png")},
        cookies=owner_cookies,
    )
    assert up2.status_code == 200
    logo2_url = up2.json()["logo_path"]
    assert logo2_url != logo1_url
    assert client.get(logo1_url).status_code == 200
    assert client.get(logo2_url).status_code == 200

    # Once Studio republishes with logo2, deleting shared logo no longer holds logo2 hostage,
    # Wait: published still points to logo2 until changed; verify published link stays 200 even on DELETE
    pub2 = _req_with_cookies(
        client,
        "post",
        "/api/platform/businesses/biz_cafe_1/studio/publish",
        json={
            "category_slug": "cafe",
            "template_id": "cafe_modern_bakery",
            "config": {"branding": {"logo_url": logo2_url}},
        },
        cookies=admin_cookies,
    )
    assert pub2.status_code == 200

    del_res = _req_with_cookies(
        client,
        "delete",
        "/api/businesses/biz_cafe_1/shared-profile/logo",
        cookies=owner_cookies,
    )
    assert del_res.status_code == 200
    assert client.get(logo2_url).status_code == 200


def test_brand_image_upload_preserves_old_image_on_db_error(studio_env, monkeypatch):
    """Regression: save_tenant_brand_image must not delete old image before DB update succeeds."""
    client = TestClient(app)
    owner_cookies = {OWNER_COOKIE: studio_env["owner1_cookie"]}
    png1 = _make_valid_png(96, 96, (10, 40, 120, 255))
    png2 = _make_valid_png(96, 96, (200, 100, 20, 255))

    up1 = _req_with_cookies(
        client,
        "post",
        "/api/businesses/biz_cafe_1/images",
        data={"image_type": "logo"},
        files={"file": ("card_v1.png", png1, "image/png")},
        cookies=owner_cookies,
    )
    assert up1.status_code == 200
    img1_url = up1.json()["image_url"]
    assert client.get(img1_url).status_code == 200

    def _fail_upsert(*_args, **_kwargs):
        raise RuntimeError("Simulated DB failure")

    monkeypatch.setattr(studio_env["store"], "upsert_business_profile", _fail_upsert)
    up2 = _req_with_cookies(
        client,
        "post",
        "/api/businesses/biz_cafe_1/images",
        data={"image_type": "logo"},
        files={"file": ("card_v2.png", png2, "image/png")},
        cookies=owner_cookies,
    )
    assert up2.status_code == 500
    assert client.get(img1_url).status_code == 200
