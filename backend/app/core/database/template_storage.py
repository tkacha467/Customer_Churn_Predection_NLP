"""
Product A Configuration Storage & Public Resolution (Studio-Unified).
Maintains the strict database schema validation contract, tenant business_configurations overrides,
and resolves public customer configurations strictly through Template Studio defaults or published configs.
"""
import json
import sqlite3
import time
import uuid
from typing import Any, Dict, List, Optional

from backend.app.core.templates.studio_catalog import (
    build_default_studio_config,
    get_studio_category,
    get_studio_template,
)


RESTAURANT_DEFAULT_TOPICS = [
    {"label": "Food Quality", "icon": "🍽️"},
    {"label": "Taste", "icon": "😋"},
    {"label": "Freshness", "icon": "🥗"},
    {"label": "Presentation", "icon": "✨"},
    {"label": "Service", "icon": "⚡"},
    {"label": "Staff Behaviour", "icon": "😊"},
    {"label": "Ambience", "icon": "🕯️"},
    {"label": "Cleanliness", "icon": "🧼"},
    {"label": "Value for Money", "icon": "💰"},
]


# ─── STRICT DATABASE INITIALIZATION & SCHEMA CONTRACT ────────────────────────

TEMPLATE_SCHEMA_CONTRACT = {
    "industries": {
        "columns": [
            {"cid": 0, "name": "id", "type": "TEXT", "notnull": 0, "dflt_value": None, "pk": 1},
            {"cid": 1, "name": "name", "type": "TEXT", "notnull": 1, "dflt_value": None, "pk": 0},
            {"cid": 2, "name": "slug", "type": "TEXT", "notnull": 1, "dflt_value": None, "pk": 0},
            {"cid": 3, "name": "description", "type": "TEXT", "notnull": 0, "dflt_value": "''", "pk": 0},
            {"cid": 4, "name": "icon", "type": "TEXT", "notnull": 0, "dflt_value": "'🏢'", "pk": 0},
            {"cid": 5, "name": "status", "type": "TEXT", "notnull": 1, "dflt_value": "'active'", "pk": 0},
            {"cid": 6, "name": "created_at", "type": "REAL", "notnull": 1, "dflt_value": None, "pk": 0},
            {"cid": 7, "name": "updated_at", "type": "REAL", "notnull": 1, "dflt_value": None, "pk": 0},
        ],
        "pk": ["id"],
        "unique_constraints": [["slug"]],
        "foreign_keys": [],
        "indexes": {
            "idx_industries_slug": {"columns": [("slug", 0)]},
        },
    },
    "templates": {
        "columns": [
            {"cid": 0, "name": "id", "type": "TEXT", "notnull": 0, "dflt_value": None, "pk": 1},
            {"cid": 1, "name": "industry_id", "type": "TEXT", "notnull": 1, "dflt_value": None, "pk": 0},
            {"cid": 2, "name": "name", "type": "TEXT", "notnull": 1, "dflt_value": None, "pk": 0},
            {"cid": 3, "name": "slug", "type": "TEXT", "notnull": 1, "dflt_value": None, "pk": 0},
            {"cid": 4, "name": "description", "type": "TEXT", "notnull": 0, "dflt_value": "''", "pk": 0},
            {"cid": 5, "name": "status", "type": "TEXT", "notnull": 1, "dflt_value": "'active'", "pk": 0},
            {"cid": 6, "name": "created_at", "type": "REAL", "notnull": 1, "dflt_value": None, "pk": 0},
            {"cid": 7, "name": "updated_at", "type": "REAL", "notnull": 1, "dflt_value": None, "pk": 0},
        ],
        "pk": ["id"],
        "unique_constraints": [["slug"]],
        "foreign_keys": [
            {"from": "industry_id", "table": "industries", "to": "id", "on_delete": "CASCADE"},
        ],
        "indexes": {
            "idx_templates_industry": {"columns": [("industry_id", 0)]},
            "idx_templates_slug": {"columns": [("slug", 0)]},
        },
    },
    "template_versions": {
        "columns": [
            {"cid": 0, "name": "id", "type": "TEXT", "notnull": 0, "dflt_value": None, "pk": 1},
            {"cid": 1, "name": "template_id", "type": "TEXT", "notnull": 1, "dflt_value": None, "pk": 0},
            {"cid": 2, "name": "version", "type": "TEXT", "notnull": 1, "dflt_value": None, "pk": 0},
            {"cid": 3, "name": "configuration_json", "type": "TEXT", "notnull": 1, "dflt_value": None, "pk": 0},
            {"cid": 4, "name": "schema_version", "type": "TEXT", "notnull": 1, "dflt_value": "'1.0'", "pk": 0},
            {"cid": 5, "name": "publication_status", "type": "TEXT", "notnull": 1, "dflt_value": "'published'", "pk": 0},
            {"cid": 6, "name": "published_at", "type": "REAL", "notnull": 0, "dflt_value": None, "pk": 0},
            {"cid": 7, "name": "created_at", "type": "REAL", "notnull": 1, "dflt_value": None, "pk": 0},
            {"cid": 8, "name": "created_by", "type": "TEXT", "notnull": 0, "dflt_value": "'system'", "pk": 0},
        ],
        "pk": ["id"],
        "unique_constraints": [["template_id", "version"]],
        "foreign_keys": [
            {"from": "template_id", "table": "templates", "to": "id", "on_delete": "CASCADE"},
        ],
        "indexes": {
            "idx_template_versions_tpl": {"columns": [("template_id", 0)]},
            "idx_template_versions_pub": {"columns": [("template_id", 0), ("publication_status", 0)]},
        },
    },
    "business_template_assignments": {
        "columns": [
            {"cid": 0, "name": "id", "type": "TEXT", "notnull": 0, "dflt_value": None, "pk": 1},
            {"cid": 1, "name": "business_id", "type": "TEXT", "notnull": 1, "dflt_value": None, "pk": 0},
            {"cid": 2, "name": "template_id", "type": "TEXT", "notnull": 1, "dflt_value": None, "pk": 0},
            {"cid": 3, "name": "template_version_id", "type": "TEXT", "notnull": 1, "dflt_value": None, "pk": 0},
            {"cid": 4, "name": "assigned_by", "type": "TEXT", "notnull": 0, "dflt_value": "'system'", "pk": 0},
            {"cid": 5, "name": "assigned_at", "type": "REAL", "notnull": 1, "dflt_value": None, "pk": 0},
            {"cid": 6, "name": "status", "type": "TEXT", "notnull": 1, "dflt_value": "'active'", "pk": 0},
        ],
        "pk": ["id"],
        "unique_constraints": [],
        "foreign_keys": [
            {"from": "business_id", "table": "tenants", "to": "id", "on_delete": "CASCADE"},
            {"from": "template_id", "table": "templates", "to": "id", "on_delete": "RESTRICT"},
            {"from": "template_version_id", "table": "template_versions", "to": "id", "on_delete": "RESTRICT"},
        ],
        "indexes": {
            "idx_biz_assignments_biz": {"columns": [("business_id", 0)]},
            "idx_biz_assignments_status": {"columns": [("business_id", 0), ("status", 0)]},
        },
    },
    "business_configurations": {
        "columns": [
            {"cid": 0, "name": "id", "type": "TEXT", "notnull": 0, "dflt_value": None, "pk": 1},
            {"cid": 1, "name": "business_id", "type": "TEXT", "notnull": 1, "dflt_value": None, "pk": 0},
            {"cid": 2, "name": "logo_url", "type": "TEXT", "notnull": 0, "dflt_value": "''", "pk": 0},
            {"cid": 3, "name": "cover_image_url", "type": "TEXT", "notnull": 0, "dflt_value": "''", "pk": 0},
            {"cid": 4, "name": "primary_accent", "type": "TEXT", "notnull": 0, "dflt_value": "''", "pk": 0},
            {"cid": 5, "name": "custom_topics_json", "type": "TEXT", "notnull": 0, "dflt_value": "'[]'", "pk": 0},
            {"cid": 6, "name": "localized_content_json", "type": "TEXT", "notnull": 0, "dflt_value": "'{}'", "pk": 0},
            {"cid": 7, "name": "google_review_url", "type": "TEXT", "notnull": 0, "dflt_value": "''", "pk": 0},
            {"cid": 8, "name": "status", "type": "TEXT", "notnull": 1, "dflt_value": "'active'", "pk": 0},
            {"cid": 9, "name": "created_at", "type": "REAL", "notnull": 1, "dflt_value": None, "pk": 0},
            {"cid": 10, "name": "updated_at", "type": "REAL", "notnull": 1, "dflt_value": None, "pk": 0},
        ],
        "pk": ["id"],
        "unique_constraints": [["business_id"]],
        "foreign_keys": [
            {"from": "business_id", "table": "tenants", "to": "id", "on_delete": "CASCADE"},
        ],
        "indexes": {
            "idx_biz_configs_biz": {"columns": [("business_id", 0)]},
        },
    },
}


def validate_strict_template_table(db: sqlite3.Connection, table_name: str, contract: dict, env: str, db_path_str: str) -> None:
    """Strictly validates one template table against its authoritative schema contract."""
    row = db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table_name,)).fetchone()
    if not row:
        raise RuntimeError(
            f"Database schema unmigrated: missing required template table '{table_name}'. "
            f"In environment '{env or 'unconfigured'}' runtime startup does not auto-create schema or seed data. "
            f"Run 'scripts/migrate_template_subsystem.py --database {db_path_str}' before starting the application."
        )

    actual_cols = db.execute(f"PRAGMA table_info({table_name})").fetchall()
    expected_cols = contract["columns"]
    if len(actual_cols) != len(expected_cols):
        act_names = [c[1] for c in actual_cols]
        exp_names = [c["name"] for c in expected_cols]
        missing = set(exp_names) - set(act_names)
        unexpected = set(act_names) - set(exp_names)
        raise RuntimeError(
            f"Incompatible '{table_name}' table schema in environment '{env}': "
            f"expected {len(expected_cols)} columns, got {len(actual_cols)} "
            f"(missing: {missing}, unexpected: {unexpected}). "
            f"Run 'scripts/migrate_template_subsystem.py --database {db_path_str}'."
        )

    for exp, act in zip(expected_cols, actual_cols):
        col_name = act[1]
        if col_name != exp["name"]:
            raise RuntimeError(
                f"Incompatible '{table_name}' table schema in environment '{env}': "
                f"column at position {exp['cid']} expected name '{exp['name']}', got '{col_name}'. "
                f"Run 'scripts/migrate_template_subsystem.py --database {db_path_str}'."
            )
        if act[2].upper() != exp["type"].upper():
            raise RuntimeError(
                f"Incompatible '{table_name}.{col_name}' declared type in environment '{env}': "
                f"expected '{exp['type']}', got '{act[2]}'. "
                f"Run 'scripts/migrate_template_subsystem.py --database {db_path_str}'."
            )
        if act[3] != exp["notnull"]:
            raise RuntimeError(
                f"Incompatible '{table_name}.{col_name}' NOT NULL constraint in environment '{env}': "
                f"expected notnull={exp['notnull']}, got {act[3]}. "
                f"Run 'scripts/migrate_template_subsystem.py --database {db_path_str}'."
            )
        if act[4] != exp["dflt_value"]:
            raise RuntimeError(
                f"Incompatible '{table_name}.{col_name}' default value in environment '{env}': "
                f"expected default {exp['dflt_value']!r}, got {act[4]!r}. "
                f"Run 'scripts/migrate_template_subsystem.py --database {db_path_str}'."
            )
        if act[5] != exp["pk"]:
            raise RuntimeError(
                f"Incompatible '{table_name}.{col_name}' primary key flag in environment '{env}': "
                f"expected pk={exp['pk']}, got {act[5]}. "
                f"Run 'scripts/migrate_template_subsystem.py --database {db_path_str}'."
            )

    actual_fks = []
    for fk in db.execute(f"PRAGMA foreign_key_list({table_name})").fetchall():
        actual_fks.append({"from": fk[3], "table": fk[2], "to": fk[4], "on_delete": fk[6].upper()})
    actual_fks.sort(key=lambda x: (x["from"], x["table"]))
    expected_fks = sorted(contract["foreign_keys"], key=lambda x: (x["from"], x["table"]))
    if actual_fks != expected_fks:
        raise RuntimeError(
            f"Incompatible '{table_name}' foreign keys in environment '{env}': "
            f"expected {expected_fks}, got {actual_fks}. "
            f"Run 'scripts/migrate_template_subsystem.py --database {db_path_str}'."
        )

    idx_list = db.execute(f"PRAGMA index_list({table_name})").fetchall()
    actual_uniques = []
    for idx in idx_list:
        if idx[2] == 1 and idx[3] == "u":
            cols = [r[2] for r in db.execute(f"PRAGMA index_info({idx[1]})").fetchall()]
            actual_uniques.append(cols)
    actual_uniques.sort()
    expected_uniques = sorted(contract["unique_constraints"])
    if actual_uniques != expected_uniques:
        raise RuntimeError(
            f"Incompatible '{table_name}' unique constraints in environment '{env}': "
            f"expected unique constraints on {expected_uniques}, got {actual_uniques}. "
            f"Run 'scripts/migrate_template_subsystem.py --database {db_path_str}'."
        )

    for idx_name, idx_spec in contract["indexes"].items():
        found = False
        for idx in idx_list:
            if idx[1] == idx_name:
                found = True
                xinfo = db.execute(f"PRAGMA index_xinfo({idx_name})").fetchall()
                key_cols = [(r[2], r[3]) for r in xinfo if r[5] == 1]
                if key_cols != idx_spec["columns"]:
                    raise RuntimeError(
                        f"Incompatible index '{idx_name}' on '{table_name}' in environment '{env}': "
                        f"expected columns/order/direction {idx_spec['columns']}, got {key_cols}. "
                        f"Run 'scripts/migrate_template_subsystem.py --database {db_path_str}'."
                    )
                break
        if not found:
            raise RuntimeError(
                f"Database schema unmigrated: missing required index '{idx_name}' on '{table_name}'. "
                f"In environment '{env or 'unconfigured'}' runtime startup does not auto-create schema. "
                f"Run 'scripts/migrate_template_subsystem.py --database {db_path_str}' before starting in '{env}' mode."
            )


def validate_strict_template_schema(db: sqlite3.Connection, env: str, db_path_str: str) -> None:
    """Strictly validates schema compatibility for configuration tables."""
    for table_name, contract in TEMPLATE_SCHEMA_CONTRACT.items():
        validate_strict_template_table(db, table_name, contract, env, db_path_str)


def init_template_schema(db: sqlite3.Connection) -> None:
    """Create configuration tables preserving schema contract compatibility."""
    db.execute("""
        CREATE TABLE IF NOT EXISTS industries (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            slug TEXT UNIQUE NOT NULL,
            description TEXT DEFAULT '',
            icon TEXT DEFAULT '🏢',
            status TEXT NOT NULL DEFAULT 'active',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
    """)
    db.execute("CREATE INDEX IF NOT EXISTS idx_industries_slug ON industries(slug)")

    db.execute("""
        CREATE TABLE IF NOT EXISTS templates (
            id TEXT PRIMARY KEY,
            industry_id TEXT NOT NULL REFERENCES industries(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            slug TEXT UNIQUE NOT NULL,
            description TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'active',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
    """)
    db.execute("CREATE INDEX IF NOT EXISTS idx_templates_industry ON templates(industry_id)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_templates_slug ON templates(slug)")

    db.execute("""
        CREATE TABLE IF NOT EXISTS template_versions (
            id TEXT PRIMARY KEY,
            template_id TEXT NOT NULL REFERENCES templates(id) ON DELETE CASCADE,
            version TEXT NOT NULL,
            configuration_json TEXT NOT NULL,
            schema_version TEXT NOT NULL DEFAULT '1.0',
            publication_status TEXT NOT NULL DEFAULT 'published',
            published_at REAL,
            created_at REAL NOT NULL,
            created_by TEXT DEFAULT 'system',
            UNIQUE(template_id, version)
        )
    """)
    db.execute("CREATE INDEX IF NOT EXISTS idx_template_versions_tpl ON template_versions(template_id)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_template_versions_pub ON template_versions(template_id, publication_status)")

    db.execute("""
        CREATE TABLE IF NOT EXISTS business_template_assignments (
            id TEXT PRIMARY KEY,
            business_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            template_id TEXT NOT NULL REFERENCES templates(id) ON DELETE RESTRICT,
            template_version_id TEXT NOT NULL REFERENCES template_versions(id) ON DELETE RESTRICT,
            assigned_by TEXT DEFAULT 'system',
            assigned_at REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'active'
        )
    """)
    db.execute("CREATE INDEX IF NOT EXISTS idx_biz_assignments_biz ON business_template_assignments(business_id)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_biz_assignments_status ON business_template_assignments(business_id, status)")

    db.execute("""
        CREATE TABLE IF NOT EXISTS business_configurations (
            id TEXT PRIMARY KEY,
            business_id TEXT UNIQUE NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            logo_url TEXT DEFAULT '',
            cover_image_url TEXT DEFAULT '',
            primary_accent TEXT DEFAULT '',
            custom_topics_json TEXT DEFAULT '[]',
            localized_content_json TEXT DEFAULT '{}',
            google_review_url TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'active',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
    """)
    db.execute("CREATE INDEX IF NOT EXISTS idx_biz_configs_biz ON business_configurations(business_id)")


def seed_default_templates(db: sqlite3.Connection) -> None:
    """Seed baseline business_configurations for default_business if missing."""
    now = time.time()
    existing_cfg = db.execute("SELECT id FROM business_configurations WHERE business_id = 'default_business'").fetchone()
    if not existing_cfg:
        r_url = "https://search.google.com/local/writereview?placeid=ChIJZeK7NwDLWTkR1pOxt51jLro"
        p_acc = "#1B4332"
        try:
            tenant_cols = [c[1] for c in db.execute("PRAGMA table_info(tenants)").fetchall()]
            if "review_url" in tenant_cols and "primary_accent" in tenant_cols:
                default_tenant = db.execute(
                    "SELECT review_url, primary_accent FROM tenants WHERE id = 'default_business'"
                ).fetchone()
                if default_tenant:
                    r_url = default_tenant[0] or r_url
                    p_acc = default_tenant[1] or p_acc
        except Exception:
            pass
        db.execute("""
            INSERT INTO business_configurations (
                id, business_id, logo_url, cover_image_url, primary_accent,
                custom_topics_json, localized_content_json, google_review_url, status, created_at, updated_at
            ) VALUES (?, 'default_business', '', '', ?, '[]', '{}', ?, 'active', ?, ?)
        """, (str(uuid.uuid4()), p_acc, r_url, now, now))


# ─── REPOSITORY IMPLEMENTATION ───────────────────────────────────────────────

class TemplateRepository:
    def __init__(self, db_connect_fn):
        self._connect = db_connect_fn

    def list_templates(self) -> List[Dict[str, Any]]:
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            tables = {
                row[0]
                for row in db.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' "
                    "AND name IN ('templates', 'industries')"
                ).fetchall()
            }
            if {"templates", "industries"} <= tables:
                rows = db.execute(
                    """
                    SELECT t.*, i.slug AS industry_slug
                    FROM templates AS t
                    JOIN industries AS i ON i.id = t.industry_id
                    WHERE t.status = 'active' AND i.status = 'active'
                    ORDER BY i.slug, t.name
                    """
                ).fetchall()
                if rows:
                    return [dict(row) for row in rows]

        from backend.app.core.database.review_studio_storage import ReviewStudioRepository

        studio_repo = ReviewStudioRepository(self._connect)
        templates = studio_repo.list_templates()
        industry_slugs = {
            category["slug"]: category.get("canonical_industry_id") or category["slug"]
            for category in studio_repo.list_categories()
        }
        for template in templates:
            template.setdefault("slug", template.get("id", ""))
            template["industry_slug"] = industry_slugs.get(
                template.get("category_slug"),
                template.get("category_slug", ""),
            )
        return templates

    def get_or_create_business_config(self, business_id: str) -> Dict[str, Any]:
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            row = db.execute("SELECT * FROM business_configurations WHERE business_id = ?", (business_id,)).fetchone()
            if row:
                item = dict(row)
                try:
                    item["custom_topics"] = json.loads(item.get("custom_topics_json") or "[]")
                except Exception:
                    item["custom_topics"] = []
                try:
                    item["localized_content"] = json.loads(item.get("localized_content_json") or "{}")
                except Exception:
                    item["localized_content"] = {}
                return item

            now = time.time()
            new_id = str(uuid.uuid4())
            tenant = db.execute("SELECT review_url, primary_accent FROM tenants WHERE id = ?", (business_id,)).fetchone()
            r_url = tenant["review_url"] if tenant else ""
            accent = tenant["primary_accent"] if tenant else "#1B4332"

            db.execute("""
                INSERT INTO business_configurations (
                    id, business_id, logo_url, cover_image_url, primary_accent,
                    custom_topics_json, localized_content_json, google_review_url, status, created_at, updated_at
                ) VALUES (?, ?, '', '', ?, '[]', '{}', ?, 'active', ?, ?)
            """, (new_id, business_id, accent, r_url, now, now))

            return {
                "id": new_id,
                "business_id": business_id,
                "logo_url": "",
                "cover_image_url": "",
                "primary_accent": accent,
                "custom_topics": [],
                "localized_content": {},
                "google_review_url": r_url,
                "status": "active",
            }

    def update_business_config(
        self,
        business_id: str,
        logo_url: Optional[str] = None,
        cover_image_url: Optional[str] = None,
        primary_accent: Optional[str] = None,
        custom_topics: Optional[List[Dict[str, Any]]] = None,
        localized_content: Optional[Dict[str, Any]] = None,
        google_review_url: Optional[str] = None,
        default_language: Optional[str] = None,
    ) -> Dict[str, Any]:
        existing = self.get_or_create_business_config(business_id)
        now = time.time()

        up_logo = logo_url if logo_url is not None else existing.get("logo_url", "")
        up_cover = cover_image_url if cover_image_url is not None else existing.get("cover_image_url", "")
        up_accent = primary_accent if primary_accent is not None else existing.get("primary_accent", "#1B4332")
        up_topics = json.dumps(custom_topics) if custom_topics is not None else json.dumps(existing.get("custom_topics", []))
        merged_loc = dict(localized_content) if localized_content is not None else dict(existing.get("localized_content", {}))
        if default_language is not None:
            merged_loc["default_language"] = default_language
        up_loc = json.dumps(merged_loc)
        up_url = google_review_url if google_review_url is not None else existing.get("google_review_url", "")

        with self._connect() as db:
            db.execute("""
                UPDATE business_configurations
                SET logo_url = ?, cover_image_url = ?, primary_accent = ?, custom_topics_json = ?,
                    localized_content_json = ?, google_review_url = ?, updated_at = ?
                WHERE business_id = ?
            """, (up_logo, up_cover, up_accent, up_topics, up_loc, up_url, now, business_id))

            if default_language is not None:
                tbl = db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='review_ui_studios'"
                ).fetchone()
                if tbl:
                    s_row = db.execute(
                        "SELECT draft_config_json, published_config_json FROM review_ui_studios WHERE business_id = ?",
                        (business_id,),
                    ).fetchone()
                    if s_row:
                        s_updates = []
                        s_params: List[Any] = []
                        for col_idx, col_name in enumerate(("draft_config_json", "published_config_json")):
                            raw_s = s_row[col_idx]
                            if raw_s:
                                try:
                                    scfg = json.loads(raw_s)
                                    if isinstance(scfg, dict):
                                        scfg["default_language"] = default_language
                                        s_updates.append(f"{col_name} = ?")
                                        s_params.append(json.dumps(scfg))
                                except Exception:
                                    pass
                        if s_updates:
                            s_updates.append("updated_at = ?")
                            s_params.extend([now, business_id])
                            db.execute(
                                f"UPDATE review_ui_studios SET {', '.join(s_updates)} WHERE business_id = ?",
                                tuple(s_params),
                            )

        return self.get_or_create_business_config(business_id)

    def sync_review_studio_accent(self, business_id: str, primary_accent: str) -> None:
        """Synchronizes primary accent color inside any existing review_ui_studios config JSON."""
        clean_accent = (primary_accent or "").strip()
        if not clean_accent:
            return
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            tbl = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='review_ui_studios'"
            ).fetchone()
            if not tbl:
                return
            row = db.execute(
                "SELECT draft_config_json, published_config_json FROM review_ui_studios WHERE business_id = ?",
                (business_id,),
            ).fetchone()
            if not row:
                return
            updates = []
            params: List[Any] = []
            for col in ("draft_config_json", "published_config_json"):
                raw_json = row[col]
                if not raw_json:
                    continue
                try:
                    cfg = json.loads(raw_json)
                except Exception:
                    continue
                if isinstance(cfg, dict):
                    theme = cfg.setdefault("theme", {})
                    theme["primary_color"] = clean_accent
                    theme["primary_accent"] = clean_accent
                    theme["button_color"] = clean_accent
                    updates.append(f"{col} = ?")
                    params.append(json.dumps(cfg))
            if updates:
                updates.append("updated_at = ?")
                params.append(time.time())
                params.append(business_id)
                db.execute(
                    f"UPDATE review_ui_studios SET {', '.join(updates)} WHERE business_id = ?",
                    tuple(params),
                )

    def _format_studio_public_response(
        self,
        t_dict: Dict[str, Any],
        s_cfg: Dict[str, Any],
        s_tpl: Dict[str, Any],
        s_cat: Dict[str, Any],
        shared_logo: str,
        studio_version: Optional[int],
        client_content: Optional[Dict[str, Any]],
        biz_cfg: Dict[str, Any],
    ) -> Dict[str, Any]:
        s_theme = dict(s_cfg.get("theme") or {})
        s_branding = dict(s_cfg.get("branding") or {})
        s_layout = dict(s_cfg.get("layout") or {})

        primary_col = s_theme.get("primary_color") or s_theme.get("primary_accent") or "#1B4332"
        secondary_col = s_theme.get("secondary_color") or s_theme.get("secondary_accent") or "#C5A059"
        bg_col = s_theme.get("background_color") or "#FAF7F2"
        surf_col = s_theme.get("card_surface_color") or "#FFFFFF"
        txt_col = s_theme.get("text_color") or "#1A241E"
        btn_col = s_theme.get("button_color") or primary_col
        border_col = s_theme.get("border_color") or "#E5DEC9"
        logo_url = s_branding.get("logo_url") or shared_logo or biz_cfg.get("logo_url", "")
        cover_url = s_branding.get("cover_image_url") or biz_cfg.get("cover_image_url", "")

        theme_out = {
            **s_theme,
            "primary_accent": primary_col,
            "primaryAccent": primary_col,
            "primary_color": primary_col,
            "primaryColor": primary_col,
            "secondary_accent": secondary_col,
            "secondaryAccent": secondary_col,
            "secondary_color": secondary_col,
            "secondaryColor": secondary_col,
            "background_color": bg_col,
            "backgroundColor": bg_col,
            "card_surface_color": surf_col,
            "cardSurfaceColor": surf_col,
            "text_color": txt_col,
            "textColor": txt_col,
            "button_color": btn_col,
            "buttonColor": btn_col,
            "border_color": border_col,
            "borderColor": border_col,
            "logo_url": logo_url,
            "cover_image_url": cover_url,
        }
        branding_out = {
            **s_branding,
            "logo_url": logo_url,
            "logoUrl": logo_url,
            "cover_image_url": cover_url,
            "coverImageUrl": cover_url,
            "cover_position": s_branding.get("cover_position", "50% 50%"),
            "coverPosition": s_branding.get("cover_position", "50% 50%"),
            "cover_zoom": float(s_branding.get("cover_zoom", 1.0) or 1.0),
            "coverZoom": float(s_branding.get("cover_zoom", 1.0) or 1.0),
            "cover_height": s_branding.get("cover_height", "standard"),
            "coverHeight": s_branding.get("cover_height", "standard"),
            "tagline": s_branding.get("tagline", ""),
        }
        eff_url = (
            t_dict.get("review_url")
            or s_cfg.get("google_review_url")
            or biz_cfg.get("google_review_url")
            or (
                "https://search.google.com/local/writereview?placeid=ChIJZeK7NwDLWTkR1pOxt51jLro"
                if t_dict["id"] in ("default_business", "nasta_ghar")
                else ""
            )
        )
        compat_flags = (
            {"legacy_experience": "nasta_ghar_canvas_world"}
            if t_dict["id"] in ("default_business", "nasta_ghar")
            else None
        )
        eff_lang = (
            s_cfg.get("default_language")
            or (s_cfg.get("localized_content") or {}).get("default_language")
            or biz_cfg.get("localized_content", {}).get("default_language")
            or "auto"
        )
        custom_topics = biz_cfg.get("custom_topics")
        default_topics = s_cfg.get("topics") or RESTAURANT_DEFAULT_TOPICS
        fallback_topics = custom_topics if (isinstance(custom_topics, list) and len(custom_topics) > 0) else default_topics

        return {
            "businessId": t_dict["id"],
            "businessName": s_cfg.get("business_name") or t_dict.get("business_name", "Nasta Ghar"),
            "category": s_cat.get("name") or t_dict.get("category", "Restaurant"),
            "googleReviewUrl": eff_url,
            "antiGatingCompliant": True,
            "industry": {
                "slug": s_cat.get("canonical_industry_id") or s_cat.get("slug", "restaurant"),
                "studioCategorySlug": s_cat.get("slug", "restaurant"),
                "name": s_cat.get("name", "Restaurant"),
                "icon": s_cat.get("icon", "🍽️"),
            },
            "template": {
                "id": s_tpl["id"],
                "name": s_tpl["name"],
                "slug": s_tpl.get("slug") or s_tpl["id"],
                "design_direction": s_tpl.get("design_direction", "classic"),
                "is_studio_template": True,
                "version": str(s_tpl.get("version", "1.0.0")),
            },
            "theme": theme_out,
            "layout": s_layout,
            "branding": branding_out,
            "industryVisual": s_cfg.get("industry_visual", {}),
            "studioVersion": studio_version,
            "components": list(s_cfg.get("components") or [
                "business_header", "rating_selector", "topic_selector",
                "personal_note", "ai_suggestions", "review_editor",
                "google_handoff", "private_feedback",
            ]),
            "topics": (
                [{"label": a["label"], "icon": a.get("icon", "✨"), "description": a.get("description", "")} for a in client_content["aspects"]]
                if client_content and len(client_content.get("aspects") or []) > 0
                else fallback_topics
            ),
            "catalogItems": client_content["items"] if client_content else [],
            "ratingLabels": s_cfg.get("rating_labels") or {},
            "experienceLabels": s_cfg.get("experience_labels") or {},
            "localizedContent": s_cfg.get("localized_content") or biz_cfg.get("localized_content") or {},
            "defaultLanguage": str(eff_lang),
            "compatibility_flags": compat_flags,
            "compatibilityFlags": compat_flags,
        }

    def get_public_business_config(self, business_id: str) -> Dict[str, Any]:
        """
        Builds the complete, sanitized public customer configuration DTO.
        Resolves exclusively from published Template Studio settings (or a non-draft
        Template Studio category baseline merged with tenant appearance/config).
        Guarantees Google Anti-Gating compliance and draft-to-public isolation.
        """
        with self._connect() as db:
            db.row_factory = sqlite3.Row
            tenant_cols = {c[1] for c in db.execute("PRAGMA table_info(tenants)").fetchall()}
            tenant = db.execute("SELECT * FROM tenants WHERE id = ?", (business_id,)).fetchone()
            if not tenant and "slug" in tenant_cols:
                tenant = db.execute("SELECT * FROM tenants WHERE slug = ?", (business_id,)).fetchone()
            if not tenant:
                raise ValueError(f"Business '{business_id}' not found")
            if "deleted_at" in tenant_cols and tenant["deleted_at"] is not None:
                raise ValueError(f"Business '{business_id}' not found")
            if "status" in tenant_cols and (tenant["status"] or "").lower() != "active":
                raise PermissionError(f"Business '{business_id}' is inactive or suspended.")

            t_dict = dict(tenant)
            shared_logo = ""
            try:
                prof = db.execute(
                    "SELECT logo_path, display_name FROM business_profiles WHERE tenant_id = ?",
                    (t_dict["id"],),
                ).fetchone()
                if prof:
                    shared_logo = prof["logo_path"] or ""
                    if prof["display_name"]:
                        t_dict["business_name"] = prof["display_name"]
            except Exception:
                pass

        try:
            t_dict["topics"] = json.loads(t_dict.get("topics_json") or "[]")
        except Exception:
            t_dict["topics"] = []

        client_content = None
        try:
            from backend.app.core.database.review_content_storage import ReviewContentRepository
            content_repo = ReviewContentRepository(self._connect)
            client_content = content_repo.get_public_enabled_content(t_dict["id"])
        except Exception:
            client_content = None

        biz_cfg = self.get_or_create_business_config(t_dict["id"])

        pub_studio = None
        try:
            from backend.app.core.database.review_studio_storage import ReviewStudioRepository
            studio_repo = ReviewStudioRepository(self._connect)
            pub_studio = studio_repo.get_published_studio_for_public(t_dict["id"])
        except Exception:
            pub_studio = None

        if pub_studio:
            return self._format_studio_public_response(
                t_dict=t_dict,
                s_cfg=pub_studio["config"],
                s_tpl=pub_studio["template"],
                s_cat=pub_studio["category"],
                shared_logo=pub_studio["tenant"].get("_shared_logo", "") or shared_logo,
                studio_version=pub_studio.get("published_version", 1),
                client_content=client_content,
                biz_cfg=biz_cfg,
            )

        # No explicit published studio row yet: build a clean non-draft category Studio baseline
        # (never exposes unpublished studio drafts) and apply tenant/business_configurations overrides.
        baseline = build_default_studio_config(None, t_dict, shared_logo, preserve_tenant_accent=True)
        s_cfg = baseline["config"]
        s_cat = get_studio_category(baseline["category_slug"]) or {
            "slug": baseline["category_slug"],
            "name": baseline["category_slug"].replace("_", " ").title(),
            "icon": "🏢",
            "canonical_industry_id": "restaurant",
        }
        s_tpl = get_studio_template(baseline["template_id"]) or {
            "id": baseline["template_id"],
            "slug": baseline["template_id"],
            "name": baseline["template_id"],
            "design_direction": s_cfg.get("design_direction", "classic"),
            "version": "1.0.0",
        }

        tenant_accent = (t_dict.get("primary_accent") or "").strip()
        cfg_accent = (biz_cfg.get("primary_accent") or "").strip()
        tenant_updated = float(t_dict.get("updated_at") or 0.0)
        cfg_updated = float(biz_cfg.get("updated_at") or 0.0)
        theme_dict = s_cfg.setdefault("theme", {})
        if tenant_accent and tenant_updated > cfg_updated:
            effective_accent = tenant_accent
        else:
            effective_accent = cfg_accent or tenant_accent or theme_dict.get("primary_color") or "#1B4332"

        if effective_accent:
            theme_dict["primary_color"] = effective_accent
            theme_dict["primary_accent"] = effective_accent
            theme_dict["button_color"] = effective_accent

        return self._format_studio_public_response(
            t_dict=t_dict,
            s_cfg=s_cfg,
            s_tpl=s_tpl,
            s_cat=s_cat,
            shared_logo=shared_logo,
            studio_version=None,
            client_content=client_content,
            biz_cfg=biz_cfg,
        )
