"""
Per-Tenant Business Review Content Storage (Phase 1 & Phase 6).
Strictly separates business-owner content management (dishes, beverages, products, services,
review highlights/aspects, ordering, and enable/disable toggles) from centralized Vraja AI
Template Studio design/theme/layout controls.
"""
from __future__ import annotations

import json
import sqlite3
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

from backend.app.core.templates.studio_catalog import (
    get_studio_category,
    resolve_default_category_for_tenant,
)

# Category-specific labels, item terminology, and structured starter offerings & aspects
CATEGORY_CONTENT_PROFILES: Dict[str, Dict[str, Any]] = {
    "restaurant": {
        "item_section_label": "Dishes & Menu Highlights",
        "item_singular": "Dish / Menu Item",
        "item_placeholder": "e.g. Paneer Tikka Masala",
        "default_groups": ["Signature Dishes", "Beverages", "Desserts", "Service"],
        "default_items": [
            {"id": "item_r1", "name": "Signature Main Course", "category_group": "Signature Dishes", "description": "House-crafted freshly prepared dishes", "enabled": True},
            {"id": "item_r2", "name": "Starters & Appetizers", "category_group": "Signature Dishes", "description": "Freshly plated starters served hot", "enabled": True},
            {"id": "item_r3", "name": "Fresh Beverages & Mocktails", "category_group": "Beverages", "description": "Refreshing handcrafted drinks", "enabled": True},
        ],
        "default_aspects": [
            {"id": "asp_r1", "label": "Food Quality", "description": "Freshness and ingredient standards", "icon": "🍽️", "enabled": True},
            {"id": "asp_r2", "label": "Taste & Flavour", "description": "Authentic flavour balance and seasoning", "icon": "😋", "enabled": True},
            {"id": "asp_r3", "label": "Table Service", "description": "Attentiveness and polite staff care", "icon": "😊", "enabled": True},
            {"id": "asp_r4", "label": "Ambience & Seating", "description": "Dining atmosphere, music, and comfort", "icon": "✨", "enabled": True},
            {"id": "asp_r5", "label": "Cleanliness", "description": "Table hygiene and spotless kitchen feel", "icon": "🧼", "enabled": True},
            {"id": "asp_r6", "label": "Value for Money", "description": "Fair portion size and pricing", "icon": "👍", "enabled": True},
        ],
    },
    "cafe": {
        "item_section_label": "Coffee, Beverages, Snacks & Bakery Items",
        "item_singular": "Beverage / Bakery Item",
        "item_placeholder": "e.g. Iced Caramel Latte or Almond Croissant",
        "default_groups": ["Coffee & Espresso", "Specialty Beverages", "Bakery & Pastries", "Cafe Snacks"],
        "default_items": [
            {"id": "item_c1", "name": "Espresso & Pour-Over Coffee", "category_group": "Coffee & Espresso", "description": "Freshly brewed artisan roast coffee", "enabled": True},
            {"id": "item_c2", "name": "Fresh Bakes & Croissants", "category_group": "Bakery & Pastries", "description": "Warm oven-baked pastries and cakes", "enabled": True},
            {"id": "item_c3", "name": "Cold Brew & Iced Lattes", "category_group": "Specialty Beverages", "description": "Chilled house specialty beverages", "enabled": True},
        ],
        "default_aspects": [
            {"id": "asp_c1", "label": "Coffee & Beverages", "description": "Brew aroma, espresso craft, and drinks", "icon": "☕", "enabled": True},
            {"id": "asp_c2", "label": "Fresh Bakes & Snacks", "description": "Bakery freshness and snack quality", "icon": "🥐", "enabled": True},
            {"id": "asp_c3", "label": "Cozy Ambience", "description": "Cafe atmosphere, warmth, and music", "icon": "🪴", "enabled": True},
            {"id": "asp_c4", "label": "Barista Friendliness", "description": "Warm and helpful barista service", "icon": "😊", "enabled": True},
            {"id": "asp_c5", "label": "Wi-Fi & Seating", "description": "Comfortable seating and workspace Wi-Fi", "icon": "💻", "enabled": True},
            {"id": "asp_c6", "label": "Cleanliness", "description": "Counter and seating tidiness", "icon": "✨", "enabled": True},
            {"id": "asp_c7", "label": "Value for Money", "description": "Pricing fairness and portion satisfaction", "icon": "💰", "enabled": True},
        ],
    },
    "hotel_hospitality": {
        "item_section_label": "Rooms, Hospitality & Facilities",
        "item_singular": "Room Type / Amenity",
        "item_placeholder": "e.g. Executive Suite or Rooftop Breakfast",
        "default_groups": ["Rooms & Suites", "Dining & Breakfast", "Guest Services"],
        "default_items": [
            {"id": "item_h1", "name": "Deluxe & Executive Rooms", "category_group": "Rooms & Suites", "description": "Comfortable bedding and quiet stay", "enabled": True},
            {"id": "item_h2", "name": "Morning Breakfast Buffet", "category_group": "Dining & Breakfast", "description": "Fresh complimentary morning dining", "enabled": True},
        ],
        "default_aspects": [
            {"id": "asp_h1", "label": "Rooms & Comfort", "description": "Bed quality, lighting, and quiet comfort", "icon": "🛏️", "enabled": True},
            {"id": "asp_h2", "label": "Cleanliness", "description": "Room housekeeping and spotless bathrooms", "icon": "🧼", "enabled": True},
            {"id": "asp_h3", "label": "Hospitality", "description": "Warm welcome and check-in ease", "icon": "🏨", "enabled": True},
            {"id": "asp_h4", "label": "Food & Dining", "description": "In-room dining and breakfast quality", "icon": "🍽️", "enabled": True},
            {"id": "asp_h5", "label": "Staff Service", "description": "Prompt front desk and concierge help", "icon": "😊", "enabled": True},
        ],
    },
    "gym_fitness": {
        "item_section_label": "Training Programs, Equipment & Facilities",
        "item_singular": "Program / Facility",
        "item_placeholder": "e.g. Personal Strength Coaching",
        "default_groups": ["Training Programs", "Equipment Zones", "Wellness Amenities"],
        "default_items": [
            {"id": "item_g1", "name": "Strength & Free Weights Zone", "category_group": "Equipment Zones", "description": "Maintained racks, barbells, and benches", "enabled": True},
            {"id": "item_g2", "name": "Personal Coaching Sessions", "category_group": "Training Programs", "description": "Guided 1-on-1 form and fitness plans", "enabled": True},
        ],
        "default_aspects": [
            {"id": "asp_g1", "label": "Equipment", "description": "Machine condition and weight availability", "icon": "🏋️", "enabled": True},
            {"id": "asp_g2", "label": "Trainers", "description": "Coach knowledge, energy, and guidance", "icon": "💪", "enabled": True},
            {"id": "asp_g3", "label": "Cleanliness", "description": "Floor hygiene, towels, and sanitization", "icon": "✨", "enabled": True},
            {"id": "asp_g4", "label": "Facilities", "description": "Locker rooms, showers, and ventilation", "icon": "🚿", "enabled": True},
            {"id": "asp_g5", "label": "Membership", "description": "Plan value and smooth check-in", "icon": "🏅", "enabled": True},
        ],
    },
    "dental_care": {
        "item_section_label": "Treatments & Clinical Services",
        "item_singular": "Treatment / Service",
        "item_placeholder": "e.g. Painless Root Canal or Teeth Whitening",
        "default_groups": ["General Dentistry", "Cosmetic Care", "Hygiene & Checkups"],
        "default_items": [
            {"id": "item_d1", "name": "Preventive Checkup & Cleaning", "category_group": "Hygiene & Checkups", "description": "Gentle scaling and oral examination", "enabled": True},
            {"id": "item_d2", "name": "Smile & Cosmetic Care", "category_group": "Cosmetic Care", "description": "Whitening and alignment consultation", "enabled": True},
        ],
        "default_aspects": [
            {"id": "asp_d1", "label": "Treatments", "description": "Gentle procedures and care outcome", "icon": "🦷", "enabled": True},
            {"id": "asp_d2", "label": "Doctor Experience", "description": "Clear diagnosis and patient reassurance", "icon": "🩺", "enabled": True},
            {"id": "asp_d3", "label": "Hygiene", "description": "Sterilized instruments and spotless clinic", "icon": "✨", "enabled": True},
            {"id": "asp_d4", "label": "Staff", "description": "Polite nursing and reception assistance", "icon": "😊", "enabled": True},
            {"id": "asp_d5", "label": "Appointment Experience", "description": "Punctual scheduling and smooth wait times", "icon": "📅", "enabled": True},
        ],
    },
    "clothing_store": {
        "item_section_label": "Products, Apparel & Collections",
        "item_singular": "Product / Collection",
        "item_placeholder": "e.g. Handloom Linen Kurta Collection",
        "default_groups": ["New Arrivals", "Signature Collections", "Tailoring & Fit"],
        "default_items": [
            {"id": "item_cl1", "name": "Seasonal Apparel Collection", "category_group": "New Arrivals", "description": "Curated everyday and festive wear", "enabled": True},
            {"id": "item_cl2", "name": "Custom Fit & Alterations", "category_group": "Tailoring & Fit", "description": "In-store fitting and alterations", "enabled": True},
        ],
        "default_aspects": [
            {"id": "asp_cl1", "label": "Products", "description": "Style variety and curated garments", "icon": "👗", "enabled": True},
            {"id": "asp_cl2", "label": "Fabric Quality", "description": "Material comfort, stitching, and finish", "icon": "🧵", "enabled": True},
            {"id": "asp_cl3", "label": "Collections", "description": "Latest designs and size range", "icon": "✨", "enabled": True},
            {"id": "asp_cl4", "label": "Staff Assistance", "description": "Helpful styling and size guidance", "icon": "😊", "enabled": True},
            {"id": "asp_cl5", "label": "Fit and Comfort", "description": "Trial rooms and tailoring precision", "icon": "🛍️", "enabled": True},
        ],
    },
}


def get_content_profile_for_category(category_slug: str, tenant: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    slug = (category_slug or "restaurant").strip().lower()
    if slug in CATEGORY_CONTENT_PROFILES:
        prof = CATEGORY_CONTENT_PROFILES[slug]
        return {
            "item_section_label": prof["item_section_label"],
            "item_singular": prof["item_singular"],
            "item_placeholder": prof["item_placeholder"],
            "default_groups": list(prof["default_groups"]),
            "default_items": [
                {**item, "sort_order": idx}
                for idx, item in enumerate(prof["default_items"])
            ],
            "default_aspects": [
                {**asp, "sort_order": idx}
                for idx, asp in enumerate(prof["default_aspects"])
            ],
        }

    cat = get_studio_category(slug) or get_studio_category("restaurant")
    cat_name = cat["name"] if cat else "Business"
    topics = cat.get("default_topics", []) if cat else []
    default_aspects = []
    for idx, t in enumerate(topics):
        lbl = t.get("label") if isinstance(t, dict) else str(t)
        ico = t.get("icon", "✨") if isinstance(t, dict) else "✨"
        default_aspects.append({
            "id": f"asp_{slug}_{idx + 1}",
            "label": lbl,
            "description": f"Customer feedback highlight for {lbl.lower()}",
            "icon": ico,
            "enabled": True,
            "sort_order": idx,
        })

    return {
        "item_section_label": f"{cat_name} Products & Services",
        "item_singular": "Product / Service",
        "item_placeholder": f"e.g. Signature {cat_name} offering",
        "default_groups": ["Featured Services", "Popular Products", "General Experience"],
        "default_items": [
            {
                "id": f"item_{slug}_1",
                "name": f"Signature {cat_name} Service",
                "category_group": "Featured Services",
                "description": f"Core service offered by this {cat_name.lower()}",
                "enabled": True,
                "sort_order": 0,
            }
        ],
        "default_aspects": default_aspects,
    }


def init_review_content_schema(db: sqlite3.Connection) -> None:
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS business_review_content (
            business_id TEXT PRIMARY KEY,
            items_json TEXT NOT NULL DEFAULT '[]',
            aspects_json TEXT NOT NULL DEFAULT '[]',
            updated_by TEXT,
            created_at REAL,
            updated_at REAL
        )
        """
    )


class ReviewContentRepository:
    """Tenant-isolated CRUD for client-managed products/services & review aspects."""

    def __init__(self, connect_fn: Callable[[], sqlite3.Connection]):
        self._connect = connect_fn

    def _ensure_table(self, db: sqlite3.Connection) -> None:
        exists = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='business_review_content'"
        ).fetchone()
        if not exists:
            init_review_content_schema(db)

    def _resolve_category_slug(self, db: sqlite3.Connection, tenant: Dict[str, Any]) -> str:
        row = None
        has_studio = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='review_ui_studios'"
        ).fetchone()
        if has_studio:
            row = db.execute(
                "SELECT category_slug FROM review_ui_studios WHERE business_id = ?",
                (tenant["id"],),
            ).fetchone()
        if row and row[0]:
            return str(row[0])
        return resolve_default_category_for_tenant(tenant)

    def get_content(self, business_id: str) -> Dict[str, Any]:
        clean_id = "default_business" if business_id in ("default_business", "nasta_ghar", "nasta-ghar") else business_id
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            self._ensure_table(db)
            tenant_row = db.execute("SELECT * FROM tenants WHERE id = ?", (clean_id,)).fetchone()
            if not tenant_row:
                raise ValueError(f"Business '{business_id}' not found.")
            tenant = dict(tenant_row)
            cat_slug = self._resolve_category_slug(db, tenant)
            cat_meta = get_studio_category(cat_slug)
            profile = get_content_profile_for_category(cat_slug, tenant)

            saved = db.execute(
                "SELECT * FROM business_review_content WHERE business_id = ?",
                (clean_id,),
            ).fetchone()

            if saved:
                try:
                    items = json.loads(saved["items_json"] or "[]")
                except Exception:
                    items = []
                try:
                    aspects = json.loads(saved["aspects_json"] or "[]")
                except Exception:
                    aspects = []
                updated_at = saved["updated_at"]
            else:
                # Non-mutating default hydration combining any custom tenant topics + category defaults
                items = profile["default_items"]
                existing_topics = []
                try:
                    existing_topics = json.loads(tenant.get("topics_json") or "[]")
                except Exception:
                    existing_topics = []

                if isinstance(existing_topics, list) and len(existing_topics) > 0:
                    prof_by_lbl = {a["label"].lower(): a for a in profile["default_aspects"]}
                    aspects = []
                    for idx, raw_t in enumerate(existing_topics):
                        lbl = str(raw_t.get("label") if isinstance(raw_t, dict) else raw_t).strip()
                        if not lbl:
                            continue
                        matched = prof_by_lbl.get(lbl.lower())
                        aspects.append({
                            "id": f"asp_t_{idx + 1}",
                            "label": lbl,
                            "description": matched["description"] if matched else f"Experience highlight for {lbl}",
                            "icon": (raw_t.get("icon") if isinstance(raw_t, dict) else None) or (matched["icon"] if matched else "✨"),
                            "enabled": True,
                            "sort_order": idx,
                        })
                else:
                    aspects = profile["default_aspects"]
                updated_at = None

            items_sorted = sorted(
                [self._normalize_item(x, idx) for idx, x in enumerate(items)],
                key=lambda x: x["sort_order"],
            )
            aspects_sorted = sorted(
                [self._normalize_aspect(x, idx) for idx, x in enumerate(aspects)],
                key=lambda x: x["sort_order"],
            )

            return {
                "business_id": clean_id,
                "business_name": tenant.get("business_name", ""),
                "category_slug": cat_slug,
                "category_name": cat_meta["name"] if cat_meta else (tenant.get("category") or "Business"),
                "category_icon": cat_meta["icon"] if cat_meta else "✨",
                "item_section_label": profile["item_section_label"],
                "item_singular": profile["item_singular"],
                "item_placeholder": profile["item_placeholder"],
                "default_groups": profile["default_groups"],
                "items": items_sorted,
                "aspects": aspects_sorted,
                "updated_at": updated_at,
            }

    @staticmethod
    def _normalize_item(raw: Dict[str, Any], idx: int) -> Dict[str, Any]:
        return {
            "id": str(raw.get("id") or f"item_{uuid.uuid4().hex[:8]}"),
            "name": str(raw.get("name") or "").strip(),
            "category_group": str(raw.get("category_group") or "Featured").strip(),
            "description": str(raw.get("description") or "").strip(),
            "enabled": bool(raw.get("enabled", True)),
            "sort_order": int(raw.get("sort_order") if raw.get("sort_order") is not None else idx),
        }

    @staticmethod
    def _normalize_aspect(raw: Dict[str, Any], idx: int) -> Dict[str, Any]:
        return {
            "id": str(raw.get("id") or f"asp_{uuid.uuid4().hex[:8]}"),
            "label": str(raw.get("label") or "").strip(),
            "description": str(raw.get("description") or "").strip(),
            "icon": str(raw.get("icon") or "✨").strip() or "✨",
            "enabled": bool(raw.get("enabled", True)),
            "sort_order": int(raw.get("sort_order") if raw.get("sort_order") is not None else idx),
        }

    def save_content(
        self,
        business_id: str,
        items: List[Dict[str, Any]],
        aspects: List[Dict[str, Any]],
        updated_by: str = "owner",
    ) -> Dict[str, Any]:
        clean_id = "default_business" if business_id in ("default_business", "nasta_ghar", "nasta-ghar") else business_id
        now = time.time()

        norm_items: List[Dict[str, Any]] = []
        for idx, raw in enumerate(items or []):
            it = self._normalize_item(raw, idx)
            if it["name"]:
                it["sort_order"] = len(norm_items)
                norm_items.append(it)

        norm_aspects: List[Dict[str, Any]] = []
        seen_labels = set()
        for idx, raw in enumerate(aspects or []):
            asp = self._normalize_aspect(raw, idx)
            if asp["label"] and asp["label"].lower() not in seen_labels:
                seen_labels.add(asp["label"].lower())
                asp["sort_order"] = len(norm_aspects)
                norm_aspects.append(asp)

        enabled_aspect_labels = [a["label"] for a in norm_aspects if a["enabled"]]

        with self._connect() as db:
            self._ensure_table(db)
            tenant_row = db.execute("SELECT id FROM tenants WHERE id = ?", (clean_id,)).fetchone()
            if not tenant_row:
                raise ValueError(f"Business '{business_id}' not found.")

            exists = db.execute(
                "SELECT business_id FROM business_review_content WHERE business_id = ?",
                (clean_id,),
            ).fetchone()

            if exists:
                db.execute(
                    """
                    UPDATE business_review_content
                    SET items_json = ?, aspects_json = ?, updated_by = ?, updated_at = ?
                    WHERE business_id = ?
                    """,
                    (json.dumps(norm_items), json.dumps(norm_aspects), updated_by, now, clean_id),
                )
            else:
                db.execute(
                    """
                    INSERT INTO business_review_content (
                        business_id, items_json, aspects_json, updated_by, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (clean_id, json.dumps(norm_items), json.dumps(norm_aspects), updated_by, now, now),
                )

            # Sync ONLY enabled aspect labels into tenants.topics_json for customer generation validation.
            # NEVER modifies template_id, design/theme, logo, cover, or review_ui_studios styling.
            db.execute(
                "UPDATE tenants SET topics_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(enabled_aspect_labels), now, clean_id),
            )

        return self.get_content(clean_id)

    def get_public_enabled_content(self, business_id: str) -> Optional[Dict[str, Any]]:
        """Returns ONLY enabled items & enabled aspects when client has saved content."""
        clean_id = "default_business" if business_id in ("default_business", "nasta_ghar", "nasta-ghar") else business_id
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            exists = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='business_review_content'"
            ).fetchone()
            if not exists:
                return None
            saved = db.execute(
                "SELECT items_json, aspects_json FROM business_review_content WHERE business_id = ?",
                (clean_id,),
            ).fetchone()
            if not saved:
                return None
            try:
                raw_items = json.loads(saved["items_json"] or "[]")
            except Exception:
                raw_items = []
            try:
                raw_aspects = json.loads(saved["aspects_json"] or "[]")
            except Exception:
                raw_aspects = []

            enabled_items = [
                self._normalize_item(x, idx)
                for idx, x in enumerate(raw_items)
                if x.get("enabled", True) and str(x.get("name") or "").strip()
            ]
            enabled_aspects = [
                self._normalize_aspect(x, idx)
                for idx, x in enumerate(raw_aspects)
                if x.get("enabled", True) and str(x.get("label") or "").strip()
            ]
            enabled_items.sort(key=lambda x: x["sort_order"])
            enabled_aspects.sort(key=lambda x: x["sort_order"])
            return {
                "items": enabled_items,
                "aspects": enabled_aspects,
            }
