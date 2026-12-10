"""
Database Persistence Layer for Product A Dynamic Multi-Industry Review UI Studio.
Stores extensible categories, template definitions, and per-tenant draft & published configurations.
"""
import json
import os
import sqlite3
import time
from copy import deepcopy
from typing import Any, Dict, List, Optional

from backend.app.core.templates.studio_catalog import (
    STUDIO_CATEGORIES,
    STUDIO_TEMPLATES,
    SUPPORTED_BUTTON_SHAPES,
    SUPPORTED_BUTTON_STYLES,
    SUPPORTED_FONT_OPTIONS,
    SUPPORTED_HEADER_STYLES,
    SUPPORTED_LAYOUT_VARIANTS,
    build_default_studio_config,
    get_studio_category,
    get_studio_template,
)


def init_studio_schema(db: sqlite3.Connection) -> None:
    """Create additive tables and indexes for the Multi-Industry Review Studio."""
    db.execute("""
        CREATE TABLE IF NOT EXISTS studio_categories (
            id TEXT PRIMARY KEY,
            slug TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            icon TEXT NOT NULL DEFAULT '🏢',
            description TEXT DEFAULT '',
            canonical_industry_id TEXT NOT NULL DEFAULT 'restaurant',
            touchpoint_noun TEXT NOT NULL DEFAULT 'Table / Counter',
            default_tagline TEXT DEFAULT '',
            note_placeholder TEXT DEFAULT '',
            default_topics_json TEXT NOT NULL DEFAULT '[]',
            sort_order INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'active',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
    """)
    db.execute("CREATE INDEX IF NOT EXISTS idx_studio_categories_slug ON studio_categories(slug)")

    db.execute("""
        CREATE TABLE IF NOT EXISTS studio_templates (
            id TEXT PRIMARY KEY,
            category_slug TEXT NOT NULL REFERENCES studio_categories(slug) ON DELETE CASCADE,
            name TEXT NOT NULL,
            design_direction TEXT NOT NULL,
            design_direction_label TEXT NOT NULL,
            description TEXT DEFAULT '',
            version TEXT NOT NULL DEFAULT '1.0.0',
            configuration_json TEXT NOT NULL,
            sort_order INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'active',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
    """)
    db.execute("CREATE INDEX IF NOT EXISTS idx_studio_templates_cat ON studio_templates(category_slug)")

    db.execute("""
        CREATE TABLE IF NOT EXISTS review_ui_studios (
            business_id TEXT PRIMARY KEY REFERENCES tenants(id) ON DELETE CASCADE,
            category_slug TEXT NOT NULL DEFAULT 'restaurant',
            draft_template_id TEXT NOT NULL,
            draft_config_json TEXT NOT NULL,
            published_template_id TEXT DEFAULT '',
            published_config_json TEXT DEFAULT '',
            published_version INTEGER NOT NULL DEFAULT 0,
            has_unpublished_changes INTEGER NOT NULL DEFAULT 0,
            draft_updated_at REAL,
            published_at REAL,
            updated_by TEXT DEFAULT 'system',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
    """)
    db.execute("CREATE INDEX IF NOT EXISTS idx_review_ui_studios_cat ON review_ui_studios(category_slug)")


def seed_studio_catalog(db: sqlite3.Connection) -> None:
    """Idempotently seed all 15+ categories and 45+ templates without overwriting user customizations."""
    now = time.time()
    for idx, cat in enumerate(STUDIO_CATEGORIES):
        db.execute(
            """
            INSERT OR IGNORE INTO studio_categories (
                id, slug, name, icon, description, canonical_industry_id,
                touchpoint_noun, default_tagline, note_placeholder, default_topics_json,
                sort_order, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)
            """,
            (
                cat["id"],
                cat["slug"],
                cat["name"],
                cat["icon"],
                cat["description"],
                cat["canonical_industry_id"],
                cat["touchpoint_noun"],
                cat["default_tagline"],
                cat["note_placeholder"],
                json.dumps(cat["default_topics"]),
                idx,
                now,
                now,
            ),
        )

    for idx, tpl in enumerate(STUDIO_TEMPLATES):
        db.execute(
            """
            INSERT OR IGNORE INTO studio_templates (
                id, category_slug, name, design_direction, design_direction_label,
                description, version, configuration_json, sort_order, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)
            """,
            (
                tpl["id"],
                tpl["category_slug"],
                tpl["name"],
                tpl["design_direction"],
                tpl["design_direction_label"],
                tpl["description"],
                tpl["version"],
                json.dumps(tpl["config"]),
                idx,
                now,
                now,
            ),
        )
        if tpl["id"] in ("restaurant_classic_bistro", "restaurant_minimal_table", "restaurant_modern_urban"):
            db.execute(
                """
                UPDATE studio_templates
                SET name = ?, description = ?, configuration_json = ?, sort_order = ?, updated_at = ?
                WHERE id = ? AND version = '1.0.0'
                """,
                (
                    tpl["name"],
                    tpl["description"],
                    json.dumps(tpl["config"]),
                    idx,
                    now,
                    tpl["id"],
                ),
            )


def _merge_studio_config(base_cfg: Dict[str, Any], override_cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Deep-merges tenant studio configuration overrides cleanly over template defaults."""
    merged = deepcopy(base_cfg)
    if not isinstance(override_cfg, dict):
        return merged

    for top_key in ("business_name", "google_review_url", "default_language", "template_id", "category_slug", "design_direction"):
        if top_key in override_cfg and override_cfg[top_key] is not None:
            merged[top_key] = override_cfg[top_key]

    for nested_key in ("branding", "theme", "layout", "industry_visual", "rating_labels", "experience_labels"):
        if isinstance(override_cfg.get(nested_key), dict):
            if not isinstance(merged.get(nested_key), dict):
                merged[nested_key] = {}
            merged[nested_key].update(override_cfg[nested_key])

    if isinstance(override_cfg.get("topics"), list) and len(override_cfg["topics"]) > 0:
        merged["topics"] = deepcopy(override_cfg["topics"])

    # Keep color aliases synchronized
    theme = merged.setdefault("theme", {})
    p_col = theme.get("primary_color") or theme.get("primary_accent") or "#1B4332"
    s_col = theme.get("secondary_color") or theme.get("secondary_accent") or "#C5A059"
    theme["primary_color"] = p_col
    theme["primary_accent"] = p_col
    theme["secondary_color"] = s_col
    theme["secondary_accent"] = s_col
    if not theme.get("button_color"):
        theme["button_color"] = p_col

    return merged


class StudioSchemaNotMigratedError(RuntimeError):
    """Raised when staging/production DB lacks studio schema tables."""


class ReviewStudioRepository:
    """Repository managing dynamic categories, templates, and tenant draft/published studios."""

    def __init__(self, db_connect_fn):
        self._connect = db_connect_fn

    def _table_exists(self, db: sqlite3.Connection, name: str) -> bool:
        row = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
        return row is not None

    def _ensure_studio_tables_if_allowed(self, db: sqlite3.Connection) -> None:
        if (
            self._table_exists(db, "review_ui_studios")
            and self._table_exists(db, "studio_templates")
            and self._table_exists(db, "studio_categories")
        ):
            return
        env = os.getenv("ENVIRONMENT", "").strip().lower()
        if env in ("production", "staging"):
            raise StudioSchemaNotMigratedError(
                "Studio schema not migrated. Run 'scripts/migrate_review_studio.py --confirm-production'."
            )
        init_studio_schema(db)
        seed_studio_catalog(db)

    def list_categories(self) -> List[Dict[str, Any]]:
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            if not self._table_exists(db, "studio_categories"):
                return deepcopy(STUDIO_CATEGORIES)
            rows = db.execute(
                "SELECT * FROM studio_categories WHERE status = 'active' ORDER BY sort_order ASC, name ASC"
            ).fetchall()
            if not rows:
                return deepcopy(STUDIO_CATEGORIES)
            out = []
            for r in rows:
                d = dict(r)
                try:
                    d["default_topics"] = json.loads(d.get("default_topics_json") or "[]")
                except Exception:
                    d["default_topics"] = []
                out.append(d)
            return out

    def list_templates(self, category_slug: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            if not self._table_exists(db, "studio_templates"):
                items = STUDIO_TEMPLATES
                if category_slug:
                    items = [t for t in items if t["category_slug"] == category_slug.strip().lower()]
                return deepcopy(items)

            query = """
                SELECT t.*, c.name as category_name, c.icon as category_icon
                FROM studio_templates t
                JOIN studio_categories c ON t.category_slug = c.slug
                WHERE t.status = 'active'
            """
            params: List[Any] = []
            if category_slug:
                query += " AND t.category_slug = ?"
                params.append(category_slug.strip().lower())
            query += " ORDER BY t.sort_order ASC, t.name ASC"
            rows = db.execute(query, params).fetchall()
            if not rows and not category_slug:
                return deepcopy(STUDIO_TEMPLATES)
            out = []
            for r in rows:
                d = dict(r)
                try:
                    d["config"] = json.loads(d.get("configuration_json") or "{}")
                except Exception:
                    d["config"] = {}
                out.append(d)
            return out

    def get_template(self, template_id: str) -> Optional[Dict[str, Any]]:
        if not template_id:
            return None
        clean_id = template_id.strip().lower()
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            if self._table_exists(db, "studio_templates"):
                row = db.execute(
                    """
                    SELECT t.*, c.name as category_name, c.icon as category_icon
                    FROM studio_templates t
                    JOIN studio_categories c ON t.category_slug = c.slug
                    WHERE t.id = ? AND t.status = 'active'
                    """,
                    (clean_id,),
                ).fetchone()
                if row:
                    d = dict(row)
                    try:
                        d["config"] = json.loads(d.get("configuration_json") or "{}")
                    except Exception:
                        d["config"] = {}
                    return d
        return deepcopy(get_studio_template(clean_id))

    def get_catalog_bundle(self, category_slug: Optional[str] = None) -> Dict[str, Any]:
        return {
            "categories": self.list_categories(),
            "templates": self.list_templates(category_slug=category_slug),
            "design_options": {
                "fonts": SUPPORTED_FONT_OPTIONS,
                "button_styles": SUPPORTED_BUTTON_STYLES,
                "button_shapes": SUPPORTED_BUTTON_SHAPES,
                "header_styles": SUPPORTED_HEADER_STYLES,
                "layout_variants": SUPPORTED_LAYOUT_VARIANTS,
            },
        }

    def _load_tenant_context(self, db: sqlite3.Connection, business_id: str) -> Dict[str, Any]:
        db.row_factory = sqlite3.Row
        tenant = db.execute("SELECT * FROM tenants WHERE id = ?", (business_id,)).fetchone()
        if not tenant:
            raise ValueError(f"Business '{business_id}' not found")
        t_dict = dict(tenant)
        try:
            t_dict["topics"] = json.loads(t_dict.get("topics_json") or "[]")
        except Exception:
            t_dict["topics"] = []

        shared_logo = ""
        try:
            prof = db.execute(
                "SELECT logo_path, display_name FROM business_profiles WHERE tenant_id = ?",
                (business_id,),
            ).fetchone()
            if prof:
                shared_logo = prof["logo_path"] or ""
                if prof["display_name"]:
                    t_dict["business_name"] = prof["display_name"]
        except Exception:
            pass
        t_dict["_shared_logo"] = shared_logo
        default_lang = "auto"
        try:
            b_cfg = db.execute(
                "SELECT localized_content_json FROM business_configurations WHERE business_id = ?",
                (business_id,),
            ).fetchone()
            if b_cfg and b_cfg[0]:
                loc = json.loads(b_cfg[0])
                if isinstance(loc, dict) and loc.get("default_language"):
                    default_lang = str(loc["default_language"]).strip().lower()
        except Exception:
            pass
        t_dict["_default_language"] = default_lang
        return t_dict

    def _hydrate_config_for_template(
        self, template_id: str, raw_override: Dict[str, Any], tenant_dict: Dict[str, Any]
    ) -> Dict[str, Any]:
        tpl = self.get_template(template_id) or get_studio_template(template_id)
        if not tpl:
            defaults = build_default_studio_config(None, tenant_dict, tenant_dict.get("_shared_logo", ""))
            return _merge_studio_config(defaults["config"], raw_override)
        base = build_default_studio_config(
            tpl["id"],
            tenant_dict,
            tenant_dict.get("_shared_logo", ""),
            preserve_tenant_accent=False,
        )["config"]
        return _merge_studio_config(base, raw_override)

    def get_studio_state(self, business_id: str) -> Dict[str, Any]:
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            tenant = self._load_tenant_context(db, business_id)
            row = None
            if self._table_exists(db, "review_ui_studios"):
                row = db.execute(
                    "SELECT * FROM review_ui_studios WHERE business_id = ?",
                    (business_id,),
                ).fetchone()

            if row:
                rec = dict(row)
                try:
                    draft_raw = json.loads(rec.get("draft_config_json") or "{}")
                except Exception:
                    draft_raw = {}
                draft_cfg = self._hydrate_config_for_template(rec["draft_template_id"], draft_raw, tenant)
                if not draft_cfg.get("default_language"):
                    draft_cfg["default_language"] = tenant.get("_default_language", "auto")

                pub_cfg = None
                if rec.get("published_template_id") and rec.get("published_config_json"):
                    try:
                        pub_raw = json.loads(rec["published_config_json"])
                    except Exception:
                        pub_raw = {}
                    pub_cfg = self._hydrate_config_for_template(rec["published_template_id"], pub_raw, tenant)
                    if not pub_cfg.get("default_language"):
                        pub_cfg["default_language"] = tenant.get("_default_language", "auto")

                return {
                    "business_id": business_id,
                    "business_name": tenant.get("business_name", ""),
                    "slug": tenant.get("slug"),
                    "category_slug": rec["category_slug"],
                    "draft_template_id": rec["draft_template_id"],
                    "draft_config": draft_cfg,
                    "published_template_id": rec.get("published_template_id") or None,
                    "published_config": pub_cfg,
                    "published_version": int(rec.get("published_version") or 0),
                    "has_unpublished_changes": bool(rec.get("has_unpublished_changes")),
                    "is_published": bool(rec.get("published_template_id")),
                    "draft_updated_at": rec.get("draft_updated_at"),
                    "published_at": rec.get("published_at"),
                    "shared_logo_url": tenant.get("_shared_logo", ""),
                }

            # Not yet persisted in review_ui_studios: construct non-mutating baseline
            defaults = build_default_studio_config(None, tenant, tenant.get("_shared_logo", ""))
            defaults["config"]["default_language"] = tenant.get("_default_language", "auto")
            return {
                "business_id": business_id,
                "business_name": tenant.get("business_name", ""),
                "slug": tenant.get("slug"),
                "category_slug": defaults["category_slug"],
                "draft_template_id": defaults["template_id"],
                "draft_config": defaults["config"],
                "published_template_id": None,
                "published_config": None,
                "published_version": 0,
                "has_unpublished_changes": False,
                "is_published": False,
                "draft_updated_at": None,
                "published_at": None,
                "shared_logo_url": tenant.get("_shared_logo", ""),
            }

    def save_draft(
        self,
        business_id: str,
        category_slug: str,
        template_id: str,
        config_override: Dict[str, Any],
        updated_by: str = "owner",
    ) -> Dict[str, Any]:
        tpl = self.get_template(template_id)
        if not tpl:
            raise ValueError(f"Unknown template '{template_id}'.")
        cat = get_studio_category(category_slug) or get_studio_category(tpl["category_slug"])
        resolved_cat = cat["slug"] if cat else tpl["category_slug"]

        now = time.time()
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            self._ensure_studio_tables_if_allowed(db)
            tenant = self._load_tenant_context(db, business_id)
            merged_cfg = self._hydrate_config_for_template(tpl["id"], config_override, tenant)
            merged_cfg["template_id"] = tpl["id"]
            merged_cfg["category_slug"] = resolved_cat
            merged_cfg["design_direction"] = tpl["design_direction"]

            existing = db.execute(
                "SELECT business_id FROM review_ui_studios WHERE business_id = ?",
                (business_id,),
            ).fetchone()

            if existing:
                db.execute(
                    """
                    UPDATE review_ui_studios
                    SET category_slug = ?, draft_template_id = ?, draft_config_json = ?,
                        has_unpublished_changes = 1, draft_updated_at = ?, updated_by = ?, updated_at = ?
                    WHERE business_id = ?
                    """,
                    (
                        resolved_cat,
                        tpl["id"],
                        json.dumps(merged_cfg),
                        now,
                        updated_by,
                        now,
                        business_id,
                    ),
                )
            else:
                db.execute(
                    """
                    INSERT INTO review_ui_studios (
                        business_id, category_slug, draft_template_id, draft_config_json,
                        published_template_id, published_config_json, published_version,
                        has_unpublished_changes, draft_updated_at, published_at,
                        updated_by, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, '', '', 0, 1, ?, NULL, ?, ?, ?)
                    """,
                    (
                        business_id,
                        resolved_cat,
                        tpl["id"],
                        json.dumps(merged_cfg),
                        now,
                        updated_by,
                        now,
                        now,
                    ),
                )
        return self.get_studio_state(business_id)

    def publish_studio(
        self,
        business_id: str,
        category_slug: Optional[str] = None,
        template_id: Optional[str] = None,
        config_override: Optional[Dict[str, Any]] = None,
        published_by: str = "owner",
    ) -> Dict[str, Any]:
        if template_id and config_override is not None:
            self.save_draft(
                business_id=business_id,
                category_slug=category_slug or "",
                template_id=template_id,
                config_override=config_override,
                updated_by=published_by,
            )

        state = self.get_studio_state(business_id)
        pub_tpl_id = state["draft_template_id"]
        pub_cat = category_slug or state["category_slug"]
        pub_cfg = deepcopy(state["draft_config"])
        if config_override is not None and not template_id:
            pub_cfg = _merge_studio_config(pub_cfg, config_override)

        now = time.time()
        next_version = int(state.get("published_version") or 0) + 1

        with self._connect() as db:
            self._ensure_studio_tables_if_allowed(db)
            existing = db.execute(
                "SELECT business_id FROM review_ui_studios WHERE business_id = ?",
                (business_id,),
            ).fetchone()
            if existing:
                db.execute(
                    """
                    UPDATE review_ui_studios
                    SET category_slug = ?, draft_template_id = ?, draft_config_json = ?,
                        published_template_id = ?, published_config_json = ?,
                        published_version = ?, has_unpublished_changes = 0,
                        published_at = ?, updated_by = ?, updated_at = ?
                    WHERE business_id = ?
                    """,
                    (
                        pub_cat,
                        pub_tpl_id,
                        json.dumps(pub_cfg),
                        pub_tpl_id,
                        json.dumps(pub_cfg),
                        next_version,
                        now,
                        published_by,
                        now,
                        business_id,
                    ),
                )
            else:
                db.execute(
                    """
                    INSERT INTO review_ui_studios (
                        business_id, category_slug, draft_template_id, draft_config_json,
                        published_template_id, published_config_json, published_version,
                        has_unpublished_changes, draft_updated_at, published_at,
                        updated_by, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)
                    """,
                    (
                        business_id,
                        pub_cat,
                        pub_tpl_id,
                        json.dumps(pub_cfg),
                        pub_tpl_id,
                        json.dumps(pub_cfg),
                        next_version,
                        now,
                        now,
                        published_by,
                        now,
                        now,
                    ),
                )

            # Synchronize canonical tenant fields without breaking restricted/status invariants
            biz_name = (pub_cfg.get("business_name") or "").strip()
            accent = (pub_cfg.get("theme", {}).get("primary_color") or "").strip()
            review_url = (pub_cfg.get("google_review_url") or "").strip()
            topics_raw = [
                t.get("label") if isinstance(t, dict) else str(t)
                for t in (pub_cfg.get("topics") or [])
                if (isinstance(t, dict) and t.get("label")) or (isinstance(t, str) and t.strip())
            ]
            cat_meta = get_studio_category(pub_cat)
            canonical_ind = cat_meta["canonical_industry_id"] if cat_meta else "restaurant"
            cat_display = cat_meta["name"] if cat_meta else pub_cat

            tenant_cols = {c[1] for c in db.execute("PRAGMA table_info(tenants)").fetchall()}
            update_cols = ["updated_at = ?", "category = ?"]
            update_vals: List[Any] = [now, cat_display]
            if "industry_id" in tenant_cols:
                update_cols.append("industry_id = ?")
                update_vals.append(canonical_ind)
            if biz_name:
                update_cols.append("business_name = ?")
                update_vals.append(biz_name)
            if accent:
                update_cols.append("primary_accent = ?")
                update_vals.append(accent)
            if review_url:
                update_cols.append("review_url = ?")
                update_vals.append(review_url)
            if topics_raw:
                update_cols.append("topics_json = ?")
                update_vals.append(json.dumps(topics_raw))

            update_vals.append(business_id)
            db.execute(
                f"UPDATE tenants SET {', '.join(update_cols)} WHERE id = ?",
                tuple(update_vals),
            )

            # Sync logo & accent in business_configurations if row exists
            logo_url = (pub_cfg.get("branding", {}).get("logo_url") or "").strip()
            cover_url = (pub_cfg.get("branding", {}).get("cover_image_url") or "").strip()
            if self._table_exists(db, "business_configurations"):
                cfg_row = db.execute(
                    "SELECT id, localized_content_json FROM business_configurations WHERE business_id = ?",
                    (business_id,),
                ).fetchone()
                if cfg_row:
                    try:
                        loc_obj = json.loads(cfg_row[1] or "{}")
                    except Exception:
                        loc_obj = {}
                    if pub_cfg.get("default_language"):
                        loc_obj["default_language"] = pub_cfg["default_language"]
                    db.execute(
                        """
                        UPDATE business_configurations
                        SET logo_url = ?, cover_image_url = ?, primary_accent = ?,
                            custom_topics_json = ?, localized_content_json = ?,
                            google_review_url = ?, updated_at = ?
                        WHERE business_id = ?
                        """,
                        (
                            logo_url,
                            cover_url,
                            accent,
                            json.dumps(pub_cfg.get("topics") or []),
                            json.dumps(loc_obj),
                            review_url,
                            now,
                            business_id,
                        ),
                    )

            # Sync display_name & logo_path on business_profiles
            if self._table_exists(db, "business_profiles"):
                prof_row = db.execute(
                    "SELECT tenant_id FROM business_profiles WHERE tenant_id = ?",
                    (business_id,),
                ).fetchone()
                if prof_row:
                    if biz_name:
                        db.execute(
                            "UPDATE business_profiles SET display_name = ?, updated_at = ? WHERE tenant_id = ?",
                            (biz_name, now, business_id),
                        )

        return self.get_studio_state(business_id)

    def reset_draft_to_default(
        self,
        business_id: str,
        template_id: Optional[str] = None,
        category_slug: Optional[str] = None,
        updated_by: str = "owner",
    ) -> Dict[str, Any]:
        current = self.get_studio_state(business_id)
        chosen_tpl_id = template_id or current["draft_template_id"]
        tpl = self.get_template(chosen_tpl_id)
        if not tpl and category_slug:
            tpls = self.list_templates(category_slug=category_slug)
            tpl = tpls[0] if tpls else None
        if not tpl:
            tpl = self.list_templates()[0]

        with self._connect() as db:
            tenant = self._load_tenant_context(db, business_id)

        defaults = build_default_studio_config(
            tpl["id"],
            tenant,
            tenant.get("_shared_logo", ""),
            preserve_tenant_accent=False,
        )
        default_cfg = defaults["config"]
        # Preserve existing Google Review URL & business name while resetting visual design settings
        if current["draft_config"].get("google_review_url"):
            default_cfg["google_review_url"] = current["draft_config"]["google_review_url"]
        if current["draft_config"].get("business_name"):
            default_cfg["business_name"] = current["draft_config"]["business_name"]

        return self.save_draft(
            business_id=business_id,
            category_slug=tpl["category_slug"],
            template_id=tpl["id"],
            config_override=default_cfg,
            updated_by=updated_by,
        )

    def update_draft_asset(
        self,
        business_id: str,
        asset_field: str,  # 'logo_url' | 'cover_image_url'
        asset_url: str,
        updated_by: str = "owner",
    ) -> Dict[str, Any]:
        if asset_field not in ("logo_url", "cover_image_url"):
            raise ValueError("Invalid asset field")
        state = self.get_studio_state(business_id)
        cfg = deepcopy(state["draft_config"])
        branding = cfg.setdefault("branding", {})
        branding[asset_field] = asset_url
        if asset_field == "cover_image_url" and asset_url:
            branding["show_cover_image"] = True
        if asset_field == "logo_url":
            branding["show_logo"] = bool(asset_url) or branding.get("show_logo", True)
        return self.save_draft(
            business_id=business_id,
            category_slug=state["category_slug"],
            template_id=state["draft_template_id"],
            config_override=cfg,
            updated_by=updated_by,
        )

    def get_published_studio_for_public(self, business_id: str) -> Optional[Dict[str, Any]]:
        """
        Returns the published studio configuration for public customer-facing rendering.
        Strictly returns ONLY published configuration, never un-published draft state.
        """
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            if not self._table_exists(db, "review_ui_studios"):
                return None
            row = db.execute(
                "SELECT * FROM review_ui_studios WHERE business_id = ?",
                (business_id,),
            ).fetchone()
            if not row or not row["published_template_id"] or not row["published_config_json"]:
                return None

            rec = dict(row)
            tenant = self._load_tenant_context(db, business_id)
            try:
                pub_raw = json.loads(rec["published_config_json"])
            except Exception:
                pub_raw = {}
            tpl = self.get_template(rec["published_template_id"])
            cat = get_studio_category(rec["category_slug"])
            merged_cfg = self._hydrate_config_for_template(rec["published_template_id"], pub_raw, tenant)
            return {
                "business_id": business_id,
                "tenant": tenant,
                "category": cat or {
                    "slug": rec["category_slug"],
                    "name": rec["category_slug"].replace("_", " ").title(),
                    "icon": "🏢",
                    "canonical_industry_id": "restaurant",
                },
                "template": tpl or {
                    "id": rec["published_template_id"],
                    "slug": rec["published_template_id"],
                    "name": rec["published_template_id"],
                    "design_direction": merged_cfg.get("design_direction", "classic"),
                    "version": f"{rec.get('published_version', 1)}.0.0",
                },
                "published_version": int(rec.get("published_version") or 1),
                "config": merged_cfg,
            }

    def is_asset_url_referenced(self, business_id: str, asset_url: str) -> bool:
        """Return True if a logo or cover URL is still referenced by draft/published studio configs."""
        clean_url = (asset_url or "").strip()
        if not clean_url:
            return False
        target_id = "default_business" if business_id in ("default_business", "nasta_ghar", "nasta-ghar") else business_id
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            if self._table_exists(db, "review_ui_studios"):
                row = db.execute(
                    "SELECT draft_config_json, published_config_json FROM review_ui_studios WHERE business_id = ?",
                    (target_id,),
                ).fetchone()
                if row:
                    for col in ("draft_config_json", "published_config_json"):
                        raw = row[col]
                        if not raw:
                            continue
                        try:
                            cfg = json.loads(raw)
                        except Exception:
                            continue
                        branding = cfg.get("branding") if isinstance(cfg, dict) else None
                        if isinstance(branding, dict) and clean_url in (
                            (branding.get("logo_url") or "").strip(),
                            (branding.get("cover_image_url") or "").strip(),
                        ):
                            return True
            if self._table_exists(db, "business_configurations"):
                cfg_row = db.execute(
                    "SELECT logo_url, cover_image_url FROM business_configurations WHERE business_id = ?",
                    (target_id,),
                ).fetchone()
                if cfg_row and clean_url in (
                    (cfg_row["logo_url"] or "").strip(),
                    (cfg_row["cover_image_url"] or "").strip(),
                ):
                    return True
        return False
