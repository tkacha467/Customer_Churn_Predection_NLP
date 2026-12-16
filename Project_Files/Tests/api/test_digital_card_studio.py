"""
Isolated scratch-database test suite for VAJRA AI Product B Digital Card Studio.
"""

import time
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.database.storage import ReviewStore
from backend.app.core.auth.auth import _stores, hash_password
from backend.app.api.service import review_service
from backend.app.core.security.security_store import SecurityStore
from backend.app.core.security.security_shield import security_shield
from backend.app.core.tenants.google_reviews import google_review_manager


@pytest.fixture
def card_studio_env(tmp_path, monkeypatch):
    main_db_path = tmp_path / "test_card_studio_main.sqlite3"
    sec_db_path = tmp_path / "test_card_studio_sec.sqlite3"
    legacy_json_path = tmp_path / "business_links.json"
    docs_path = tmp_path / "test_docs"
    docs_path.mkdir(parents=True, exist_ok=True)
    legacy_json_path.write_text("{}", encoding="utf-8")

    monkeypatch.setenv("REVIEW_DB_PATH", str(main_db_path))
    monkeypatch.setenv("SECURITY_DB_PATH", str(sec_db_path))
    monkeypatch.setenv("BUSINESS_LINKS_PATH", str(legacy_json_path))
    monkeypatch.setenv("DOCUMENTS_PATH", str(docs_path))
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("OWNER_SESSION_SECRET", "super-secret-key-for-test-32-chars!!")
    monkeypatch.setattr(google_review_manager, "config_path", legacy_json_path, raising=False)

    _stores.clear()
    SecurityStore._instances.clear()
    review_service._rate_limits.clear()
    sec_store = SecurityStore(db_path=str(sec_db_path))
    security_shield._store = sec_store

    store = ReviewStore(database_path=str(main_db_path))
    now = time.time()
    with store._connect() as db:
        db.execute(
            """
            INSERT OR REPLACE INTO tenants (
                id, business_name, status, platform, review_url, branch, category,
                description, topics_json, primary_accent, domain, slug, entitlements_json,
                created_at, updated_at
            ) VALUES
            ('default_business', 'Nasta Ghar', 'active', 'google', 'https://maps.google.com/?cid=1', 'Main', 'Restaurant', 'Authentic snacks', '[]', '#174F3D', '', 'nasta-ghar', '["review_manager","digital_card"]', ?, ?),
            ('tenant_beta', 'Beta Studio', 'active', 'google', 'https://maps.google.com/?cid=2', 'West', 'Cafe', 'Specialty coffee', '[]', '#078BFF', '', 'beta-studio', '["digital_card"]', ?, ?)
            """,
            (now, now, now, now),
        )
        db.execute(
            """
            INSERT OR REPLACE INTO users (id, email, password_hash, display_name, is_active, is_platform_admin, created_at, updated_at)
            VALUES
            ('u_admin', 'vajra.techworks@gmail.com', ?, 'Super Admin', 1, 1, ?, ?),
            ('u_owner', 'owner@vajra.test', ?, 'Owner', 1, 0, ?, ?)
            """,
            (hash_password("AdminPass123!"), now, now, hash_password("OwnerPass123!"), now, now),
        )
        db.execute(
            """
            INSERT OR REPLACE INTO tenant_memberships (id, user_id, tenant_id, role, created_at)
            VALUES ('m_owner', 'u_owner', 'default_business', 'owner', ?)
            """,
            (now,),
        )
        # Seed 1 published doc and 1 private (unpublished) doc
        db.execute(
            """
            INSERT INTO tenant_documents (id, tenant_id, document_type, display_name, original_filename, stored_filename, file_size_bytes, mime_type, sha256_hash, is_published, created_at, updated_at)
            VALUES
            ('doc_pub', 'default_business', 'food_menu', 'Public Menu', 'menu.pdf', 'menu.pdf', 1024, 'application/pdf', 'abc', 1, ?, ?),
            ('doc_priv', 'default_business', 'brochure', 'Private Internal Doc', 'priv.pdf', 'priv.pdf', 1024, 'application/pdf', 'def', 0, ?, ?)
            """,
            (now, now, now, now),
        )
    return store


def test_card_studio_requires_master_admin(card_studio_env):
    with TestClient(app) as anon:
        assert anon.get("/api/platform/businesses/default_business/card-studio").status_code in (401, 403)

    with TestClient(app) as owner:
        assert owner.post(
            "/api/auth/login",
            json={"email": "owner@vajra.test", "password": "OwnerPass123!", "session_scope": "owner"},
        ).status_code == 200
        assert owner.get("/api/platform/businesses/default_business/card-studio").status_code == 403
        assert owner.put("/api/platform/businesses/default_business/card-studio/draft", json={}).status_code == 403
        assert owner.post("/api/platform/businesses/default_business/card-studio/publish", json={}).status_code == 403
        assert owner.post("/api/platform/businesses/default_business/card-studio/reset-default", json={}).status_code == 403


def test_card_studio_draft_publish_isolation_docs_and_restore(card_studio_env):
    with TestClient(app) as admin:
        assert admin.post(
            "/api/auth/login",
            json={"email": "vajra.techworks@gmail.com", "password": "AdminPass123!", "session_scope": "admin"},
        ).status_code == 200

        # 1. Load initial state
        state = admin.get("/api/platform/businesses/default_business/card-studio")
        assert state.status_code == 200
        body = state.json()
        assert len(body["templates"]) == 4
        assert len(body["design_options"]["presets"]) == 6

        # 2. Invalid URL rejected
        bad = admin.put(
            "/api/platform/businesses/default_business/card-studio/draft",
            json={"profile": {"website_url": "javascript:alert(1)"}, "studio_config": body["draft_config"]},
        )
        assert bad.status_code == 422

        # 3. Save Draft (must NOT publish public card yet)
        custom_cfg = {
            "template_id": "modern_gradient",
            "theme": {
                "primary_color": "#0F4C81",
                "secondary_color": "#06B6D4",
                "background_color": "#F0F7FF",
                "card_surface_color": "#FFFFFF",
                "text_color": "#0F172A",
                "button_color": "#0F4C81",
                "border_color": "#CBD5E1",
                "heading_font_key": "space_grotesk",
                "body_font_key": "dm_sans",
                "heading_size": "lg",
                "body_size": "md",
            },
            "layout": {
                "header_style": "banner_header",
                "layout_structure": "modern_profile",
                "button_style": "elevated",
                "button_shape": "pill",
            },
            "sections": [
                {"key": "download_vcard", "label": "Save Our Contact", "visible": True},
                {"key": "about_business", "label": "About Business", "visible": False},
            ],
        }
        draft_res = admin.put(
            "/api/platform/businesses/default_business/card-studio/draft",
            json={
                "profile": {
                    "display_name": "Nasta Ghar Pro",
                    "linkedin_url": "https://linkedin.com/company/nastaghar",
                    "custom_links": [{"title": "Order Direct", "url": "https://order.nastaghar.example", "icon": "shop"}],
                },
                "studio_config": custom_cfg,
            },
        )
        assert draft_res.status_code == 200
        assert draft_res.json()["is_published"] is False
        assert draft_res.json()["has_unpublished_changes"] is True

        # Public card still 404 because not published yet
        assert admin.get("/api/businesses/default_business/card").status_code == 404

        # 4. Publish Design -> public card reflects exact config & hides private docs
        pub_res = admin.post(
            "/api/platform/businesses/default_business/card-studio/publish",
            json={
                "profile": {
                    "display_name": "Nasta Ghar Pro",
                    "linkedin_url": "https://linkedin.com/company/nastaghar",
                    "custom_links": [{"title": "Order Direct", "url": "https://order.nastaghar.example", "icon": "shop"}],
                },
                "studio_config": custom_cfg,
            },
        )
        assert pub_res.status_code == 200
        assert pub_res.json()["is_published"] is True

        pub_card = admin.get("/api/businesses/default_business/card")
        assert pub_card.status_code == 200
        pc = pub_card.json()
        assert pc["business_name"] == "Nasta Ghar Pro"
        assert pc["linkedin_url"] == "https://linkedin.com/company/nastaghar"
        assert pc["card_studio"]["template_id"] == "modern_gradient"
        assert pc["card_studio"]["sections"][0]["key"] == "download_vcard"
        assert pc["card_studio"]["sections"][1]["visible"] is False
        # Private doc must NEVER leak to public card
        doc_ids = [d["id"] for d in pc["documents"]]
        assert "doc_pub" in doc_ids
        assert "doc_priv" not in doc_ids

        # 5. Tenant isolation: tenant_beta unaffected
        beta_state = admin.get("/api/platform/businesses/tenant_beta/card-studio").json()
        assert beta_state["draft_config"]["template_id"] == "premium_minimal"
        assert beta_state["is_published"] is False

        # 6. Restore Defaults resets draft without deleting business info or altering live published card
        reset_res = admin.post(
            "/api/platform/businesses/default_business/card-studio/reset-default",
            json={"template_id": "premium_minimal"},
        )
        assert reset_res.status_code == 200
        rst = reset_res.json()
        assert rst["draft_config"]["template_id"] == "premium_minimal"
        assert rst["profile"]["display_name"] == "Nasta Ghar Pro"
        assert rst["profile"]["linkedin_url"] == "https://linkedin.com/company/nastaghar"
        assert len(rst["profile"]["custom_links"]) == 1
        assert len(rst["documents"]) == 2
        # Live public card remains published with its published accent/config
        live_after_reset = admin.get("/api/businesses/default_business/card")
        assert live_after_reset.status_code == 200
        assert live_after_reset.json()["primary_accent"] == "#0F4C81"
