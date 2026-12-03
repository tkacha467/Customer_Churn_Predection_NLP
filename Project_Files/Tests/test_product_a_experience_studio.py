"""Regression tests for Product A's owner-managed review experience template studio."""

import sqlite3
from collections import Counter

import pytest
from pydantic import ValidationError

from backend.app.api.template_schemas import BusinessTemplateStudioDraftRequest
from backend.app.core.database.business_template_catalog import BUSINESS_EXPERIENCE_TEMPLATES
from backend.app.core.database.template_storage import (
    init_template_schema,
    validate_business_template_studio_schema,
)


def test_catalog_has_three_templates_for_each_of_fifteen_business_types():
    assert len(BUSINESS_EXPERIENCE_TEMPLATES) == 45
    counts = Counter(item["business_type"] for item in BUSINESS_EXPERIENCE_TEMPLATES)
    assert len(counts) == 15
    assert set(counts.values()) == {3}


def test_healthcare_templates_remain_preview_only():
    healthcare = [
        item for item in BUSINESS_EXPERIENCE_TEMPLATES
        if item["business_type"] in {"dental_care", "hospital_healthcare"}
    ]
    publishable = [item for item in BUSINESS_EXPERIENCE_TEMPLATES if item["deployable"]]
    assert len(healthcare) == 6
    assert all(item["deployable"] is False for item in healthcare)
    assert all(item["config"]["preview_only"] is True for item in healthcare)
    assert len(publishable) == 39


def _valid_draft_payload():
    suffix = "a" * 32
    return {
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
        "branding": {
            "logo_url": f"/api/public/businesses/tenant_alpha/template-studio/assets/logo_{suffix}.png",
            "cover_image_url": f"/api/public/businesses/tenant_alpha/template-studio/assets/cover_{suffix}.webp",
        },
        "experience": {
            "animation": "smooth",
            "background_overlay": 0.34,
            "welcome_title": "Welcome to Nasta Ghar",
            "welcome_caption": "Classic Culinary Tradition & Dining",
            "tagline": "We would love to hear about your visit.",
            "hotspots_enabled": True,
            "hotspots": [
                {"id": "spot-1", "label": "Fresh Food", "caption": "Prepared fresh each morning.", "x": 45, "y": 58}
            ],
        },
        "topics": [
            {"label": "Food Quality", "icon": "🍽️"},
            {"label": "Service", "icon": "⚡"},
        ],
    }


def test_owner_draft_schema_accepts_valid_branding_and_hotspots():
    request = BusinessTemplateStudioDraftRequest(**_valid_draft_payload())
    assert request.business_type == "restaurant"
    assert request.experience["hotspots"][0]["x"] == 45


def test_owner_draft_schema_rejects_external_asset_urls():
    payload = _valid_draft_payload()
    payload["branding"]["logo_url"] = "https://other-tenant.example/logo.png"
    with pytest.raises(ValidationError):
        BusinessTemplateStudioDraftRequest(**payload)


def test_owner_draft_schema_rejects_invalid_font_and_out_of_bounds_hotspot():
    payload = _valid_draft_payload()
    payload["theme"]["fontKey"] = "remote-font-url"
    with pytest.raises(ValidationError):
        BusinessTemplateStudioDraftRequest(**payload)

    payload = _valid_draft_payload()
    payload["experience"]["hotspots"][0]["x"] = 101
    with pytest.raises(ValidationError):
        BusinessTemplateStudioDraftRequest(**payload)


def test_template_studio_table_is_created_idempotently_and_validated():
    db = sqlite3.connect(":memory:")
    db.execute("PRAGMA foreign_keys = ON")
    db.execute("CREATE TABLE tenants (id TEXT PRIMARY KEY)")
    init_template_schema(db)
    init_template_schema(db)

    validate_business_template_studio_schema(db, "test", ":memory:")

    columns = {row[1] for row in db.execute("PRAGMA table_info(business_template_studio)")}
    assert columns == {
        "id",
        "business_id",
        "draft_config_json",
        "published_config_json",
        "updated_at",
        "published_at",
    }
    db.close()
