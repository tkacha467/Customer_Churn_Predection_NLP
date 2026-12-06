"""SQLite persistence for multi-tenant identity, review analytics, and private diner feedback."""

import json
import os
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Optional, Dict, List


def _normalize_profile_url(url: Optional[str]) -> str:
    if not url:
        return ""
    s = str(url).strip()
    if not s:
        return ""
    if not s.startswith(("http://", "https://")):
        return f"https://{s}"
    return s


def normalize_tenant_id(tenant_id: Optional[str]) -> Optional[str]:
    """Authoritative tenant mapping: resolves default aliases, preserves valid tenant strings, maps empties to None."""
    if not tenant_id:
        return None
    tid = str(tenant_id).strip()
    if not tid:
        return None
    if tid in ("default_business", "nasta_ghar", "nasta-ghar"):
        return "default_business"
    return tid


def assert_not_production_db(db_path: Path | str) -> None:
    """Safety guard for audit/test scripts: fails immediately if pointed at the real customer SQLite file."""
    resolved = Path(db_path).expanduser().resolve()
    prod_db = (Path(__file__).resolve().parents[4] / "Project_Files" / "Data" / "nasta-ghar" / "reviews.sqlite3").resolve()
    if resolved == prod_db:
        raise RuntimeError(
            f"Refusing to run test/audit write operation against production-development database: {resolved}. "
            "Use an isolated temporary database via REVIEW_DB_PATH."
        )


def set_secure_file_permissions(file_path: Path | str) -> None:
    """
    Applies restrictive permissions (0600: read/write by owner only) on POSIX systems (SEC-03).
    Silently handles platforms where POSIX permissions are unavailable (e.g. Windows)
    or filesystems that do not support permission bits.
    Never alters directory permissions or ownership.
    """
    try:
        p = Path(file_path)
        if p.exists() and os.name == "posix":
            os.chmod(p, 0o600)
    except (OSError, NotImplementedError, PermissionError):
        pass


class ReviewStore:
    def __init__(self, database_path: str | None = None):
        _repo_root = next((p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").exists() or (p / "backend").exists() or (p / "Backend").exists()), Path(__file__).resolve().parents[5])
        _candidate_dbs = [
            _repo_root / "Project_Files" / "Data" / "nasta-ghar" / "reviews.sqlite3",
            _repo_root / "data" / "nasta-ghar" / "reviews.sqlite3",
        ]
        default_path = next((p for p in _candidate_dbs if p.exists()), _candidate_dbs[0])
        _default_security_db = _repo_root / "Project_Files" / "Data" / "security_shield.sqlite3"
        _protected_dbs = {p.resolve() for p in [*_candidate_dbs, _default_security_db]}

        env = os.getenv("ENVIRONMENT", "").strip().lower()
        is_test_mode = (env == "test" or "PYTEST_CURRENT_TEST" in os.environ)
        env_db_path = os.getenv("REVIEW_DB_PATH", "").strip()

        if is_test_mode:
            if not database_path and not env_db_path:
                raise RuntimeError(
                    "TEST-ENVIRONMENT DATABASE SAFETY GUARD TRIGGERED: "
                    "ReviewStore() attempted to resolve to default/production database without explicit REVIEW_DB_PATH or database_path."
                )
            resolved_candidate = Path(database_path or env_db_path).expanduser().resolve()
            if resolved_candidate in _protected_dbs:
                raise RuntimeError(
                    f"TEST-ENVIRONMENT DATABASE SAFETY GUARD TRIGGERED: "
                    f"ReviewStore attempted to connect to protected production database '{resolved_candidate}' during test execution."
                )

        self.path = Path(database_path or (env_db_path if env_db_path else str(default_path))).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db_exists_before = self.path.exists()
        with self._connect() as db:
            if env in ("test", "testing", "dev", "development"):
                self._init_dev_test_db(db)
            else:
                self._validate_authoritative_schema(db, env)

        # SEC-03: Apply secure permissions (0600) to newly created database files,
        # and safely correct dev/test databases. Never unsafely mutate existing production/staging files.
        if not db_exists_before or env in ("test", "testing", "dev", "development"):
            set_secure_file_permissions(self.path)
            for suffix in ("-wal", "-shm"):
                wal_or_shm = self.path.parent / (self.path.name + suffix)
                if wal_or_shm.exists():
                    set_secure_file_permissions(wal_or_shm)

        from backend.app.core.database.template_storage import TemplateRepository
        self.template_repo = TemplateRepository(self._connect)
        from backend.app.core.database.review_studio_storage import ReviewStudioRepository
        self.studio_repo = ReviewStudioRepository(self._connect)
        from backend.app.core.database.review_content_storage import ReviewContentRepository
        self.content_repo = ReviewContentRepository(self._connect)

    def _init_dev_test_db(self, db) -> None:
        """
        Ephemeral test and development initialization only.
        Executes schema creation DDL, index creations, legacy migrations, and initial seeds.
        Strictly prohibited in staging and production.
        """
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("""
            CREATE TABLE IF NOT EXISTS analytics_events (
                event_id TEXT PRIMARY KEY,
                created_at REAL NOT NULL,
                payload TEXT NOT NULL,
                tenant_id TEXT
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS private_tickets (
                ticket_id TEXT PRIMARY KEY,
                created_at REAL NOT NULL,
                payload TEXT NOT NULL,
                tenant_id TEXT
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS preview_analytics_events (
                event_id TEXT PRIMARY KEY,
                created_at REAL NOT NULL,
                payload TEXT NOT NULL,
                tenant_id TEXT,
                traffic_source TEXT NOT NULL DEFAULT 'preview'
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS tenants (
                id TEXT PRIMARY KEY,
                business_name TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                platform TEXT NOT NULL DEFAULT 'google',
                review_url TEXT NOT NULL DEFAULT '',
                branch TEXT DEFAULT '',
                category TEXT DEFAULT 'Breakfast & Snacks',
                description TEXT DEFAULT '',
                topics_json TEXT DEFAULT '[]',
                primary_accent TEXT DEFAULT '#f97316',
                domain TEXT DEFAULT '',
                slug TEXT DEFAULT NULL,
                entitlements_json TEXT DEFAULT '["review_manager"]',
                deleted_at REAL DEFAULT NULL,
                deleted_by TEXT DEFAULT NULL,
                previous_status TEXT DEFAULT NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                display_name TEXT DEFAULT '',
                is_active INTEGER NOT NULL DEFAULT 1,
                is_platform_admin INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS tenant_memberships (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
                role TEXT NOT NULL DEFAULT 'manager',
                created_at REAL NOT NULL,
                UNIQUE(user_id, tenant_id)
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                active_tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
                created_at REAL NOT NULL,
                expires_at REAL NOT NULL,
                revoked_at REAL,
                ip_address TEXT DEFAULT '',
                user_agent TEXT DEFAULT ''
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_sessions_expiry ON sessions(expires_at)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_memberships_user ON tenant_memberships(user_id)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_memberships_tenant ON tenant_memberships(tenant_id)")

        db.execute("""
            CREATE TABLE IF NOT EXISTS review_sessions (
                session_id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                traffic_source TEXT NOT NULL DEFAULT 'customer',
                table_number TEXT DEFAULT '',
                dining_type TEXT DEFAULT '',
                created_at REAL NOT NULL,
                expires_at REAL NOT NULL
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS idx_review_sessions_tenant_created ON review_sessions(tenant_id, created_at DESC)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_review_sessions_expiry ON review_sessions(expires_at)")

        db.execute("""
            CREATE TABLE IF NOT EXISTS business_profiles (
                tenant_id TEXT PRIMARY KEY REFERENCES tenants(id) ON DELETE CASCADE,
                tagline TEXT DEFAULT '',
                display_name TEXT DEFAULT '',
                category TEXT DEFAULT '',
                branch_name TEXT DEFAULT '',
                description TEXT DEFAULT '',
                opening_hours TEXT DEFAULT '',
                welcome_message TEXT DEFAULT '',
                email TEXT DEFAULT '',
                phone_number TEXT DEFAULT '',
                website_url TEXT DEFAULT '',
                address TEXT DEFAULT '',
                map_url TEXT DEFAULT '',
                whatsapp_url TEXT DEFAULT '',
                whatsapp_group_url TEXT DEFAULT '',
                instagram_url TEXT DEFAULT '',
                facebook_url TEXT DEFAULT '',
                youtube_url TEXT DEFAULT '',
                linkedin_url TEXT DEFAULT '',
                logo_path TEXT DEFAULT '',
                cover_image_path TEXT DEFAULT '',
                background_preset TEXT DEFAULT '',
                overlay_opacity REAL DEFAULT 0.75,
                primary_accent TEXT DEFAULT '#078BFF',
                brand_accent TEXT DEFAULT NULL,
                timezone TEXT DEFAULT 'Asia/Kolkata',
                custom_links_json TEXT DEFAULT '[]',
                card_studio_draft_json TEXT DEFAULT '{}',
                card_studio_published_json TEXT DEFAULT '{}',
                is_published INTEGER NOT NULL DEFAULT 0,
                show_review_button INTEGER NOT NULL DEFAULT 1,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS tenant_documents (
                id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
                document_type TEXT NOT NULL DEFAULT 'food_menu',
                display_name TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                stored_filename TEXT NOT NULL,
                file_size_bytes INTEGER NOT NULL,
                mime_type TEXT NOT NULL DEFAULT 'application/pdf',
                sha256_hash TEXT NOT NULL,
                is_published INTEGER NOT NULL DEFAULT 1,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS idx_business_profiles_published ON business_profiles(is_published)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_tenant_documents_tenant ON tenant_documents(tenant_id)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_tenant_documents_published ON tenant_documents(is_published)")

        for stmt in (
            "ALTER TABLE analytics_events ADD COLUMN tenant_id TEXT",
            "ALTER TABLE private_tickets ADD COLUMN tenant_id TEXT",
            "ALTER TABLE tenants ADD COLUMN domain TEXT DEFAULT ''",
            "ALTER TABLE tenants ADD COLUMN slug TEXT DEFAULT NULL",
            "ALTER TABLE tenants ADD COLUMN entitlements_json TEXT DEFAULT '[\"review_manager\"]'",
            "ALTER TABLE tenants ADD COLUMN deleted_at REAL DEFAULT NULL",
            "ALTER TABLE tenants ADD COLUMN deleted_by TEXT DEFAULT NULL",
            "ALTER TABLE tenants ADD COLUMN previous_status TEXT DEFAULT NULL",
            "ALTER TABLE users ADD COLUMN is_platform_admin INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE business_profiles ADD COLUMN display_name TEXT DEFAULT ''",
            "ALTER TABLE business_profiles ADD COLUMN category TEXT DEFAULT ''",
            "ALTER TABLE business_profiles ADD COLUMN branch_name TEXT DEFAULT ''",
            "ALTER TABLE business_profiles ADD COLUMN description TEXT DEFAULT ''",
            "ALTER TABLE business_profiles ADD COLUMN brand_accent TEXT DEFAULT NULL",
            "ALTER TABLE business_profiles ADD COLUMN timezone TEXT DEFAULT 'Asia/Kolkata'",
            "ALTER TABLE business_profiles ADD COLUMN opening_hours TEXT DEFAULT ''",
            "ALTER TABLE business_profiles ADD COLUMN welcome_message TEXT DEFAULT ''",
            "ALTER TABLE business_profiles ADD COLUMN email TEXT DEFAULT ''",
            "ALTER TABLE business_profiles ADD COLUMN whatsapp_group_url TEXT DEFAULT ''",
            "ALTER TABLE business_profiles ADD COLUMN background_preset TEXT DEFAULT ''",
            "ALTER TABLE business_profiles ADD COLUMN overlay_opacity REAL DEFAULT 0.75",
            "ALTER TABLE business_profiles ADD COLUMN primary_accent TEXT DEFAULT '#078BFF'",
            "ALTER TABLE business_profiles ADD COLUMN linkedin_url TEXT DEFAULT ''",
            "ALTER TABLE business_profiles ADD COLUMN card_studio_draft_json TEXT DEFAULT '{}'",
            "ALTER TABLE business_profiles ADD COLUMN card_studio_published_json TEXT DEFAULT '{}'",
        ):
            try:
                db.execute(stmt)
            except sqlite3.OperationalError:
                pass

        db.execute("CREATE INDEX IF NOT EXISTS idx_analytics_tenant_created ON analytics_events(tenant_id, created_at DESC)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_tickets_tenant_created ON private_tickets(tenant_id, created_at DESC)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_preview_events_tenant_created ON preview_analytics_events(tenant_id, created_at DESC)")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_tenants_slug ON tenants(slug)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_tenants_status_deleted ON tenants(status, deleted_at)")

        count = db.execute("SELECT COUNT(*) FROM tenants").fetchone()[0]
        if count == 0:
            self._seed_initial_tenants(db)

        db.execute("""
            UPDATE analytics_events
            SET tenant_id = 'default_business'
            WHERE tenant_id IS NULL
              AND json_extract(payload, '$.metadata.business_id') IN ('default_business', 'nasta_ghar', 'nasta-ghar')
        """)
        db.execute("""
            UPDATE private_tickets
            SET tenant_id = 'default_business'
            WHERE tenant_id IS NULL
              AND json_extract(payload, '$.business_id') IN ('default_business', 'nasta_ghar', 'nasta-ghar')
        """)
        db.execute("""
            UPDATE analytics_events
            SET tenant_id = json_extract(payload, '$.metadata.business_id')
            WHERE tenant_id IS NULL
              AND json_extract(payload, '$.metadata.business_id') IN (SELECT id FROM tenants)
        """)
        db.execute("""
            UPDATE private_tickets
            SET tenant_id = json_extract(payload, '$.business_id')
            WHERE tenant_id IS NULL
              AND json_extract(payload, '$.business_id') IN (SELECT id FROM tenants)
        """)

        from backend.app.core.database.template_storage import init_template_schema, seed_default_templates
        init_template_schema(db)
        seed_default_templates(db)

        from backend.app.core.database.review_studio_storage import init_studio_schema, seed_studio_catalog
        init_studio_schema(db)
        seed_studio_catalog(db)

        from backend.app.core.database.review_content_storage import init_review_content_schema
        init_review_content_schema(db)

    def _validate_authoritative_schema(self, db, env: str) -> None:
        """
        In staging, production, and unconfigured environments, performs strict read-only
        schema validation.
        Executes ZERO DDL statements and ZERO DML statements.
        Fails closed with RuntimeError on any missing table, missing/unexpected column,
        incompatible primary key, or missing index.
        """
        # 1. Strict validation of review_sessions table and its indexes
        table_row = db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='review_sessions'"
        ).fetchone()
        if not table_row:
            raise RuntimeError(
                f"Database schema unmigrated: missing required table 'review_sessions'. "
                f"In environment '{env or 'unconfigured'}' runtime startup does not auto-create schema. "
                f"Run 'scripts/migrate_phase_a5_sessions.py --database {self.path}' before starting the application."
            )

        col_info = db.execute("PRAGMA table_info(review_sessions)").fetchall()
        existing_cols = {row[1] for row in col_info}
        pk_cols = [row[1] for row in col_info if row[5] > 0]
        expected_cols = {
            "session_id", "tenant_id", "traffic_source", "table_number", "dining_type", "created_at", "expires_at"
        }
        missing_cols = expected_cols - existing_cols
        unexpected_cols = existing_cols - expected_cols
        if missing_cols or unexpected_cols:
            raise RuntimeError(
                f"Incompatible 'review_sessions' table schema in environment '{env}': "
                f"expected columns {expected_cols}, got {existing_cols} "
                f"(missing: {missing_cols}, unexpected: {unexpected_cols}). "
                f"Run 'scripts/migrate_phase_a5_sessions.py --database {self.path}'."
            )
        if pk_cols != ["session_id"]:
            raise RuntimeError(
                f"Incompatible 'review_sessions' table in environment '{env}': expected primary key ['session_id'], got {pk_cols}."
            )

        idx_info = db.execute("PRAGMA index_list(review_sessions)").fetchall()
        existing_indexes = {row[1] for row in idx_info}
        expected_indexes = {"idx_review_sessions_tenant_created", "idx_review_sessions_expiry"}
        missing_idx = expected_indexes - existing_indexes
        if missing_idx:
            raise RuntimeError(
                f"Database schema unmigrated: missing required indexes {missing_idx} on 'review_sessions'. "
                f"Run 'scripts/migrate_phase_a5_sessions.py --database {self.path}' before starting in '{env}' mode."
            )

        # 2. Strict validation of Dynamic Industry Template subsystem (5 tables & indexes)
        self._validate_template_subsystem_schema(db, env)

        # 3. Strict validation of base application tables, columns, and primary keys
        base_tables_contract = {
            "analytics_events": (
                {"event_id", "created_at", "payload", "tenant_id"},
                ["event_id"]
            ),
            "private_tickets": (
                {"ticket_id", "created_at", "payload", "tenant_id"},
                ["ticket_id"]
            ),
            "preview_analytics_events": (
                {"event_id", "created_at", "payload", "tenant_id", "traffic_source"},
                ["event_id"]
            ),
            "tenants": (
                {
                    "id", "business_name", "status", "platform", "review_url", "branch",
                    "category", "description", "topics_json", "primary_accent", "created_at",
                    "updated_at", "domain", "slug", "entitlements_json"
                },
                ["id"]
            ),
            "users": (
                {"id", "email", "password_hash", "display_name", "is_active", "is_platform_admin", "created_at", "updated_at"},
                ["id"]
            ),
            "tenant_memberships": (
                {"id", "user_id", "tenant_id", "role", "created_at"},
                ["id"]
            ),
            "sessions": (
                {"token_hash", "user_id", "active_tenant_id", "created_at", "expires_at", "revoked_at", "ip_address", "user_agent"},
                ["token_hash"]
            ),
            "business_profiles": (
                {
                    "tenant_id", "tagline", "phone_number", "website_url", "address", "map_url",
                    "whatsapp_url", "instagram_url", "facebook_url", "youtube_url", "logo_path",
                    "cover_image_path", "custom_links_json", "is_published", "show_review_button",
                    "created_at", "updated_at", "display_name", "category", "opening_hours",
                    "welcome_message", "email", "whatsapp_group_url", "background_preset",
                    "overlay_opacity", "primary_accent", "branch_name", "description",
                    "brand_accent", "timezone"
                },
                ["tenant_id"]
            ),
            "tenant_documents": (
                {
                    "id", "tenant_id", "document_type", "display_name", "original_filename",
                    "stored_filename", "file_size_bytes", "mime_type", "sha256_hash", "is_published",
                    "created_at", "updated_at"
                },
                ["id"]
            ),
        }

        all_existing_tables = {
            r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }

        for table_name, (expected_c, expected_pk) in base_tables_contract.items():
            if table_name not in all_existing_tables:
                raise RuntimeError(
                    f"Database schema unmigrated: missing required table '{table_name}'. "
                    f"In environment '{env or 'unconfigured'}' runtime startup does not auto-create schema."
                )
            t_col_info = db.execute(f"PRAGMA table_info({table_name})").fetchall()
            t_cols = {r[1] for r in t_col_info}
            t_pks = [r[1] for r in t_col_info if r[5] > 0]
            missing_t_cols = expected_c - t_cols
            unexpected_t_cols = t_cols - expected_c
            # Permitted backward-compatible optional columns in Phase 2 / Soft-Delete / Card Studio
            if table_name == "tenants":
                optional_cols = {"slug", "deleted_at", "deleted_by", "previous_status"}
                missing_t_cols = missing_t_cols - optional_cols
                unexpected_t_cols = unexpected_t_cols - optional_cols
            elif table_name == "business_profiles":
                bp_optional = {"linkedin_url", "card_studio_draft_json", "card_studio_published_json"}
                missing_t_cols = missing_t_cols - bp_optional
                unexpected_t_cols = unexpected_t_cols - bp_optional
            if missing_t_cols or unexpected_t_cols:
                raise RuntimeError(
                    f"Incompatible '{table_name}' table schema in environment '{env}': "
                    f"expected columns {expected_c}, got {t_cols} "
                    f"(missing: {missing_t_cols}, unexpected: {unexpected_t_cols})."
                )
            if t_pks != expected_pk:
                raise RuntimeError(
                    f"Incompatible '{table_name}' table in environment '{env}': expected primary key {expected_pk}, got {t_pks}."
                )

        # 4. Strict validation of required base composite/lookup indexes
        base_required_indexes = {
            "idx_sessions_user",
            "idx_sessions_expiry",
            "idx_memberships_user",
            "idx_memberships_tenant",
            "idx_business_profiles_published",
            "idx_tenant_documents_tenant",
            "idx_tenant_documents_published",
            "idx_analytics_tenant_created",
            "idx_tickets_tenant_created",
            "idx_preview_events_tenant_created",
        }
        all_existing_indexes = {
            r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()
        }
        missing_base_indexes = base_required_indexes - all_existing_indexes
        if missing_base_indexes:
            raise RuntimeError(
                f"Database schema unmigrated: missing required base indexes {missing_base_indexes} in environment '{env}'. "
                f"Runtime startup does not auto-create indexes in staging/production."
            )

        from backend.app.core.database.template_storage import TemplateRepository
        self.template_repo = TemplateRepository(self._connect)
        from backend.app.core.database.review_studio_storage import ReviewStudioRepository
        self.studio_repo = ReviewStudioRepository(self._connect)
        from backend.app.core.database.review_content_storage import ReviewContentRepository
        self.content_repo = ReviewContentRepository(self._connect)

    def _validate_template_subsystem_schema(self, db, env: str) -> None:
        """
        In staging and production, performs a strict read-only schema validation on the
        5 dynamic industry template subsystem tables and their indexes.
        Fails closed with RuntimeError if any table, column, type, nullability, default,
        PK, unique constraint, FK, or index is missing or incompatible.
        Never executes DDL or seeds records.
        """
        from backend.app.core.database.template_storage import validate_strict_template_schema
        validate_strict_template_schema(db, env, str(self.path))

    def _seed_initial_tenants(self, db):
        from backend.app.core.tenants.google_reviews import DEFAULT_TOPICS
        now = time.time()
        initial_tenants = [
            ("default_business", "Nasta Ghar", "https://search.google.com/local/writereview?placeid=ChIJZeK7NwDLWTkR1pOxt51jLro", "Breakfast & Snacks", "Authentic homestyle breakfast, chai, and snacks in Rajkot.", "#f97316"),
            ("test_cafe", "Test Cafe", "https://g.page/r/test-cafe/review", "Cafe", "Test Cafe in Rajkot", "#0ea5e9"),
        ]
        for b_id, name, url, category, desc, accent in initial_tenants:
            ents = json.dumps(["review_manager", "digital_card"] if b_id == "default_business" else ["review_manager"])
            seed_slug = "nastaghar" if b_id == "default_business" else None
            db.execute("""
                INSERT OR IGNORE INTO tenants (
                    id, business_name, status, platform, review_url, branch,
                    category, description, topics_json, primary_accent, slug, entitlements_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                b_id, name, "active", "google", url, "", category, desc,
                json.dumps(DEFAULT_TOPICS), accent, seed_slug, ents, now, now
            ))

        db.execute("""
            INSERT OR IGNORE INTO business_profiles (
                tenant_id, tagline, display_name, category, opening_hours, welcome_message,
                phone_number, address, website_url, primary_accent, background_preset,
                logo_path, is_published, show_review_button, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?)
        """, (
            "default_business",
            "Authentic Gujarati Breakfast & Chai",
            "Nasta Ghar",
            "Breakfast & Snacks",
            "Mon - Sun: 7:00 AM - 10:00 PM",
            "Welcome to Nasta Ghar! Enjoy authentic Gujarati breakfast, fresh snacks, and special chai.",
            "+91 98765 43210",
            "Near Jubilee Garden, Rajkot, Gujarat, India",
            "https://maps.google.com",
            "#f97316",
            "amber",
            "/restaurant/nasta-ghar-logo.svg",
            now, now
        ))

        # Seed default business owner for Digital Card & Review Studio
        existing_owner = db.execute("SELECT id FROM users WHERE email = 'owner@nastaghar.com'").fetchone()
        if not existing_owner:
            from backend.app.core.auth.auth import hash_password
            owner_uid = str(uuid.uuid4())
            db.execute("""
                INSERT INTO users (id, email, password_hash, display_name, is_active, is_platform_admin, created_at, updated_at)
                VALUES (?, ?, ?, ?, 1, 1, ?, ?)
            """, (owner_uid, "owner@nastaghar.com", hash_password("Owner123!"), "Nasta Ghar Owner", now, now))
            db.execute("""
                INSERT OR IGNORE INTO tenant_memberships (id, user_id, tenant_id, role, created_at)
                VALUES (?, ?, 'default_business', 'owner', ?)
            """, (str(uuid.uuid4()), owner_uid, now))


    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    # ---------------------------------------------------------
    # Tenant Operations
    # ---------------------------------------------------------
    def get_tenant(self, tenant_id: str) -> Optional[Dict[str, Any]]:
        # Resolve aliases
        target_id = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        with self._connect() as db:
            row = db.execute("SELECT * FROM tenants WHERE id = ?", (target_id,)).fetchone()
            if not row:
                row = db.execute("SELECT * FROM tenants WHERE slug = ?", (target_id.lower(),)).fetchone()
            if not row:
                return None
            data = dict(row)
            data["topics"] = json.loads(data.get("topics_json") or "[]")
            data["entitlements"] = json.loads(data.get("entitlements_json") or '["review_manager"]')

            # Overlay canonical shared identity from business_profiles if present
            actual_id = data["id"]
            profile_row = db.execute("SELECT * FROM business_profiles WHERE tenant_id = ?", (actual_id,)).fetchone()
            if profile_row:
                p = dict(profile_row)
                if p.get("display_name"):
                    data["business_name"] = p["display_name"]
                if p.get("branch_name"):
                    data["branch"] = p["branch_name"]
                if p.get("category"):
                    data["category"] = p["category"]
                if p.get("description"):
                    data["description"] = p["description"]
                if p.get("logo_path"):
                    data["logo_path"] = p["logo_path"]
                if p.get("brand_accent"):
                    data["brand_accent"] = p["brand_accent"]
                if p.get("timezone"):
                    data["timezone"] = p["timezone"]

            from backend.app.core.industry_registry import resolve_industry
            ind_def = resolve_industry(
                category=data.get("category"),
                explicit_industry_id=data.get("industry_id")
            )
            data["industry_id"] = ind_def.industry_id
            return data

    def get_tenant_by_domain(self, domain: str) -> Optional[Dict[str, Any]]:
        if not domain:
            return None
        with self._connect() as db:
            row = db.execute("SELECT * FROM tenants WHERE domain = ? AND status = 'active'", (domain.strip().lower(),)).fetchone()
            if not row:
                return None
            data = dict(row)
            data["topics"] = json.loads(data.get("topics_json") or "[]")
            data["entitlements"] = json.loads(data.get("entitlements_json") or '["review_manager"]')

            # Overlay canonical shared identity from business_profiles if present
            profile_row = db.execute("SELECT * FROM business_profiles WHERE tenant_id = ?", (data["id"],)).fetchone()
            if profile_row:
                p = dict(profile_row)
                if p.get("display_name"):
                    data["business_name"] = p["display_name"]
                if p.get("branch_name"):
                    data["branch"] = p["branch_name"]
                if p.get("category"):
                    data["category"] = p["category"]
                if p.get("description"):
                    data["description"] = p["description"]
                if p.get("logo_path"):
                    data["logo_path"] = p["logo_path"]
                if p.get("brand_accent"):
                    data["brand_accent"] = p["brand_accent"]
                if p.get("timezone"):
                    data["timezone"] = p["timezone"]

            from backend.app.core.industry_registry import resolve_industry
            ind_def = resolve_industry(
                category=data.get("category"),
                explicit_industry_id=data.get("industry_id")
            )
            data["industry_id"] = ind_def.industry_id
            return data

    def get_tenant_by_slug(self, slug: str, active_only: bool = False) -> Optional[Dict[str, Any]]:
        if not slug:
            return None
        clean_slug = slug.strip().lower()
        with self._connect() as db:
            cols = [r["name"] for r in db.execute("PRAGMA table_info(tenants)").fetchall()]
            if "slug" not in cols:
                return None
            if active_only:
                row = db.execute("SELECT * FROM tenants WHERE slug = ? AND status = 'active'", (clean_slug,)).fetchone()
            else:
                row = db.execute("SELECT * FROM tenants WHERE slug = ?", (clean_slug,)).fetchone()
            if not row:
                return None
            data = dict(row)
            data["topics"] = json.loads(data.get("topics_json") or "[]")
            data["entitlements"] = json.loads(data.get("entitlements_json") or '["review_manager"]')

            # Overlay canonical shared identity from business_profiles if present
            profile_row = db.execute("SELECT * FROM business_profiles WHERE tenant_id = ?", (data["id"],)).fetchone()
            if profile_row:
                p = dict(profile_row)
                if p.get("display_name"):
                    data["business_name"] = p["display_name"]
                if p.get("branch_name"):
                    data["branch"] = p["branch_name"]
                if p.get("category"):
                    data["category"] = p["category"]
                if p.get("description"):
                    data["description"] = p["description"]
                if p.get("logo_path"):
                    data["logo_path"] = p["logo_path"]
                if p.get("brand_accent"):
                    data["brand_accent"] = p["brand_accent"]
                if p.get("timezone"):
                    data["timezone"] = p["timezone"]

            from backend.app.core.industry_registry import resolve_industry
            ind_def = resolve_industry(
                category=data.get("category"),
                explicit_industry_id=data.get("industry_id")
            )
            data["industry_id"] = ind_def.industry_id
            return data

    def slug_exists(self, slug: str) -> bool:
        if not slug:
            return False
        clean_slug = slug.strip().lower()
        with self._connect() as db:
            cols = [r["name"] for r in db.execute("PRAGMA table_info(tenants)").fetchall()]
            if "slug" not in cols:
                return False
            row = db.execute("SELECT 1 FROM tenants WHERE slug = ?", (clean_slug,)).fetchone()
            return row is not None

    def resolve_tenant_id(self, identifier: str) -> Optional[str]:
        """Resolves a raw tenant ID, alias, or DNS slug to the canonical tenant ID."""
        if not identifier:
            return None
        clean = identifier.strip().lower()
        # Direct check
        if self.tenant_exists(clean):
            return "default_business" if clean in ("default_business", "nasta_ghar", "nasta-ghar") else clean
        # Slug check
        tenant = self.get_tenant_by_slug(clean)
        if tenant:
            return tenant["id"]
        return None

    def tenant_exists(self, tenant_id: str) -> bool:
        target_id = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        with self._connect() as db:
            row = db.execute("SELECT 1 FROM tenants WHERE id = ?", (target_id,)).fetchone()
            if row:
                return True
            row = db.execute("SELECT 1 FROM tenants WHERE slug = ?", (target_id.lower(),)).fetchone()
            return row is not None

    def list_tenants(self, include_removed: bool = False) -> List[Dict[str, Any]]:
        with self._connect() as db:
            cols = {r["name"] for r in db.execute("PRAGMA table_info(tenants)").fetchall()}
            has_deleted_col = "deleted_at" in cols
            where_clause = ""
            if not include_removed:
                where_clause = "WHERE t.status != 'removed' AND t.deleted_at IS NULL" if has_deleted_col else "WHERE t.status != 'removed'"
            rows = db.execute(f"""
                SELECT t.*, 
                       COALESCE(NULLIF(bp.display_name, ''), t.business_name) AS business_name,
                       COALESCE(NULLIF(bp.category, ''), t.category) AS category,
                       COALESCE(NULLIF(bp.branch_name, ''), t.branch) AS branch,
                       COALESCE(NULLIF(bp.description, ''), t.description) AS description,
                       bp.logo_path AS logo_path,
                       bp.brand_accent AS brand_accent,
                       (SELECT u.email FROM tenant_memberships tm JOIN users u ON u.id = tm.user_id WHERE tm.tenant_id = t.id AND tm.role = 'owner' LIMIT 1) AS owner_email,
                       (SELECT u.display_name FROM tenant_memberships tm JOIN users u ON u.id = tm.user_id WHERE tm.tenant_id = t.id AND tm.role = 'owner' LIMIT 1) AS owner_name,
                       (SELECT COUNT(*) FROM tenant_documents td WHERE td.tenant_id = t.id) AS document_count
                FROM tenants t 
                LEFT JOIN business_profiles bp ON bp.tenant_id = t.id
                {where_clause}
                ORDER BY t.created_at ASC
            """).fetchall()
            result = []
            for r in rows:
                d = dict(r)
                d["topics"] = json.loads(d.get("topics_json") or "[]")
                d["entitlements"] = json.loads(d.get("entitlements_json") or '["review_manager"]')
                result.append(d)
            return result

    def list_removed_tenants(self) -> List[Dict[str, Any]]:
        with self._connect() as db:
            cols = {r["name"] for r in db.execute("PRAGMA table_info(tenants)").fetchall()}
            has_deleted_col = "deleted_at" in cols
            where_clause = "WHERE t.status = 'removed' OR t.deleted_at IS NOT NULL" if has_deleted_col else "WHERE t.status = 'removed'"
            order_clause = "ORDER BY COALESCE(t.deleted_at, t.updated_at) DESC" if has_deleted_col else "ORDER BY t.updated_at DESC"
            rows = db.execute(f"""
                SELECT t.*,
                       COALESCE(NULLIF(bp.display_name, ''), t.business_name) AS business_name,
                       COALESCE(NULLIF(bp.category, ''), t.category) AS category,
                       COALESCE(NULLIF(bp.branch_name, ''), t.branch) AS branch,
                       COALESCE(NULLIF(bp.description, ''), t.description) AS description,
                       (SELECT u.email FROM tenant_memberships tm JOIN users u ON u.id = tm.user_id WHERE tm.tenant_id = t.id AND tm.role = 'owner' LIMIT 1) AS owner_email,
                       (SELECT u.display_name FROM tenant_memberships tm JOIN users u ON u.id = tm.user_id WHERE tm.tenant_id = t.id AND tm.role = 'owner' LIMIT 1) AS owner_name
                FROM tenants t
                LEFT JOIN business_profiles bp ON bp.tenant_id = t.id
                {where_clause}
                {order_clause}
            """).fetchall()
            result = []
            for r in rows:
                d = dict(r)
                d["topics"] = json.loads(d.get("topics_json") or "[]")
                d["entitlements"] = json.loads(d.get("entitlements_json") or '["review_manager"]')
                result.append(d)
            return result

    def remove_tenant(
        self,
        tenant_id: str,
        admin_email: str,
        admin_user_id: str,
        on_before_commit: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> Dict[str, Any]:
        """
        Atomically soft-deletes a suspended tenant inside a BEGIN IMMEDIATE transaction.
        Preserves all historical analytics, reviews, audit logs, documents, and memberships.
        Supports both migrated schemas (with deleted_at/deleted_by/previous_status) and
        pre-migration authoritative schemas (updating status = 'removed' safely).
        """
        target_id = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        now = time.time()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            cols = {r["name"] for r in db.execute("PRAGMA table_info(tenants)").fetchall()}
            has_soft_delete_cols = {"deleted_at", "deleted_by", "previous_status"}.issubset(cols)

            row = db.execute("SELECT * FROM tenants WHERE id = ?", (target_id,)).fetchone()
            if not row:
                row = db.execute("SELECT * FROM tenants WHERE slug = ?", (target_id.lower(),)).fetchone()
            if not row:
                raise LookupError(f"Tenant '{target_id}' not found.")

            tenant = dict(row)
            actual_id = tenant["id"]
            current_status = tenant.get("status")
            if current_status == "removed" or tenant.get("deleted_at") is not None:
                raise ValueError(f"Tenant '{actual_id}' is already removed.")
            if current_status != "suspended":
                raise ValueError("Suspend this account before removing it.")

            if has_soft_delete_cols:
                cur = db.execute("""
                    UPDATE tenants
                    SET previous_status = status,
                        status = 'removed',
                        deleted_at = ?,
                        deleted_by = ?,
                        updated_at = ?
                    WHERE id = ? AND status = 'suspended' AND deleted_at IS NULL
                """, (now, admin_email, now, actual_id))
            else:
                cur = db.execute("""
                    UPDATE tenants
                    SET status = 'removed',
                        updated_at = ?
                    WHERE id = ? AND status = 'suspended'
                """, (now, actual_id))

            if cur.rowcount != 1:
                raise ValueError(f"Tenant '{actual_id}' state changed concurrently; removal aborted.")

            # Revoke all active sessions for the removed tenant
            db.execute("""
                UPDATE sessions
                SET revoked_at = ?
                WHERE active_tenant_id = ? AND revoked_at IS NULL
            """, (now, actual_id))

            result = {
                "tenant_id": actual_id,
                "business_name": tenant.get("business_name", actual_id),
                "previous_status": current_status,
                "status": "removed",
                "deleted_at": now,
                "deleted_by": admin_email,
                "deleted_by_user_id": admin_user_id,
                "slug": tenant.get("slug"),
            }
            if on_before_commit is not None:
                on_before_commit(result)
            return result

    def restore_tenant(
        self,
        tenant_id: str,
        admin_email: str,
        admin_user_id: str,
        on_before_commit: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> Dict[str, Any]:
        """
        Atomically restores a soft-deleted tenant into 'suspended' status.
        Restored accounts never auto-reactivate; explicit reactivation is required.
        """
        target_id = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        now = time.time()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            cols = {r["name"] for r in db.execute("PRAGMA table_info(tenants)").fetchall()}
            has_soft_delete_cols = {"deleted_at", "deleted_by", "previous_status"}.issubset(cols)

            row = db.execute("SELECT * FROM tenants WHERE id = ?", (target_id,)).fetchone()
            if not row:
                row = db.execute("SELECT * FROM tenants WHERE slug = ?", (target_id.lower(),)).fetchone()
            if not row:
                raise LookupError(f"Tenant '{target_id}' not found.")

            tenant = dict(row)
            actual_id = tenant["id"]
            if tenant.get("status") != "removed" and tenant.get("deleted_at") is None:
                raise ValueError(f"Tenant '{actual_id}' is not in removed state.")

            if has_soft_delete_cols:
                cur = db.execute("""
                    UPDATE tenants
                    SET status = 'suspended',
                        deleted_at = NULL,
                        deleted_by = NULL,
                        previous_status = NULL,
                        updated_at = ?
                    WHERE id = ? AND (status = 'removed' OR deleted_at IS NOT NULL)
                """, (now, actual_id))
            else:
                cur = db.execute("""
                    UPDATE tenants
                    SET status = 'suspended',
                        updated_at = ?
                    WHERE id = ? AND status = 'removed'
                """, (now, actual_id))

            if cur.rowcount != 1:
                raise ValueError(f"Tenant '{actual_id}' state changed concurrently; restore aborted.")

            result = {
                "tenant_id": actual_id,
                "business_name": tenant.get("business_name", actual_id),
                "status": "suspended",
                "restored_by": admin_email,
                "restored_by_user_id": admin_user_id,
                "restored_at": now,
            }
            if on_before_commit is not None:
                on_before_commit(result)
            return result

    def get_tenant_admin_details(self, tenant_id: str) -> Optional[Dict[str, Any]]:
        target_id = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        with self._connect() as db:
            direct = db.execute("SELECT id FROM tenants WHERE id = ?", (target_id,)).fetchone()
            actual_id = target_id
            if not direct:
                slug_row = db.execute("SELECT id FROM tenants WHERE slug = ?", (target_id.lower(),)).fetchone()
                if slug_row:
                    actual_id = slug_row["id"]
                else:
                    return None
            row = db.execute("""
                SELECT t.*, 
                       (SELECT u.email FROM tenant_memberships tm JOIN users u ON u.id = tm.user_id WHERE tm.tenant_id = t.id AND tm.role = 'owner' LIMIT 1) AS owner_email,
                       (SELECT u.display_name FROM tenant_memberships tm JOIN users u ON u.id = tm.user_id WHERE tm.tenant_id = t.id AND tm.role = 'owner' LIMIT 1) AS owner_name,
                       (SELECT u.id FROM tenant_memberships tm JOIN users u ON u.id = tm.user_id WHERE tm.tenant_id = t.id AND tm.role = 'owner' LIMIT 1) AS owner_user_id,
                       (SELECT COUNT(*) FROM tenant_documents td WHERE td.tenant_id = t.id) AS document_count
                FROM tenants t 
                WHERE t.id = ?
            """, (actual_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            d["topics"] = json.loads(d.get("topics_json") or "[]")
            d["entitlements"] = json.loads(d.get("entitlements_json") or '["review_manager"]')

            # Overlay canonical shared identity from business_profiles if present
            profile_row = db.execute("SELECT * FROM business_profiles WHERE tenant_id = ?", (actual_id,)).fetchone()
            if profile_row:
                p = dict(profile_row)
                if p.get("display_name"):
                    d["business_name"] = p["display_name"]
                if p.get("branch_name"):
                    d["branch"] = p["branch_name"]
                if p.get("category"):
                    d["category"] = p["category"]
                if p.get("description"):
                    d["description"] = p["description"]
                if p.get("logo_path"):
                    d["logo_path"] = p["logo_path"]
                if p.get("brand_accent"):
                    d["brand_accent"] = p["brand_accent"]
                if p.get("timezone"):
                    d["timezone"] = p["timezone"]
            return d

    def upsert_tenant(self, tenant_data: Dict[str, Any]) -> Dict[str, Any]:
        tenant_id = tenant_data["id"]
        # Normalize aliases
        if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar"):
            tenant_id = "default_business"

        now = time.time()
        topics_json = json.dumps(tenant_data.get("topics", []))
        entitlements_json = json.dumps(tenant_data.get("entitlements", ["review_manager"]))
        domain = tenant_data.get("domain", "").strip().lower()

        with self._connect() as db:
            cols = [r["name"] for r in db.execute("PRAGMA table_info(tenants)").fetchall()]
            has_ind_col = "industry_id" in cols
            has_slug_col = "slug" in cols
            existing = db.execute("SELECT created_at, slug FROM tenants WHERE id = ?", (tenant_id,)).fetchone()
            created_at = existing["created_at"] if existing else now
            existing_slug = existing["slug"] if (existing and has_slug_col) else None
            
            # Resolve slug to persist
            raw_slug = tenant_data.get("slug")
            from backend.app.core.database.slug_migration import validate_tenant_slug
            slug_val = validate_tenant_slug(raw_slug) if raw_slug else existing_slug

            if has_ind_col and has_slug_col:
                ind_val = tenant_data.get("industry_id")
                db.execute("""
                    INSERT INTO tenants (
                        id, business_name, status, platform, review_url, branch,
                        category, description, topics_json, primary_accent, domain,
                        slug, entitlements_json, industry_id, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        business_name = excluded.business_name,
                        status = excluded.status,
                        platform = excluded.platform,
                        review_url = excluded.review_url,
                        branch = excluded.branch,
                        category = excluded.category,
                        description = excluded.description,
                        topics_json = excluded.topics_json,
                        primary_accent = excluded.primary_accent,
                        domain = excluded.domain,
                        slug = COALESCE(excluded.slug, tenants.slug),
                        entitlements_json = excluded.entitlements_json,
                        industry_id = excluded.industry_id,
                        updated_at = excluded.updated_at
                """, (
                    tenant_id,
                    tenant_data.get("business_name", "Nasta Ghar"),
                    tenant_data.get("status", "active"),
                    tenant_data.get("platform", "google"),
                    tenant_data.get("review_url", ""),
                    tenant_data.get("branch", ""),
                    tenant_data.get("category", "Breakfast & Snacks"),
                    tenant_data.get("description", ""),
                    topics_json,
                    tenant_data.get("primary_accent", "#f97316"),
                    domain,
                    slug_val,
                    entitlements_json,
                    ind_val,
                    created_at,
                    now,
                ))
            elif has_ind_col and not has_slug_col:
                ind_val = tenant_data.get("industry_id")
                db.execute("""
                    INSERT INTO tenants (
                        id, business_name, status, platform, review_url, branch,
                        category, description, topics_json, primary_accent, domain,
                        entitlements_json, industry_id, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        business_name = excluded.business_name,
                        status = excluded.status,
                        platform = excluded.platform,
                        review_url = excluded.review_url,
                        branch = excluded.branch,
                        category = excluded.category,
                        description = excluded.description,
                        topics_json = excluded.topics_json,
                        primary_accent = excluded.primary_accent,
                        domain = excluded.domain,
                        entitlements_json = excluded.entitlements_json,
                        industry_id = excluded.industry_id,
                        updated_at = excluded.updated_at
                """, (
                    tenant_id,
                    tenant_data.get("business_name", "Nasta Ghar"),
                    tenant_data.get("status", "active"),
                    tenant_data.get("platform", "google"),
                    tenant_data.get("review_url", ""),
                    tenant_data.get("branch", ""),
                    tenant_data.get("category", "Breakfast & Snacks"),
                    tenant_data.get("description", ""),
                    topics_json,
                    tenant_data.get("primary_accent", "#f97316"),
                    domain,
                    entitlements_json,
                    ind_val,
                    created_at,
                    now,
                ))
            elif not has_ind_col and has_slug_col:
                db.execute("""
                    INSERT INTO tenants (
                        id, business_name, status, platform, review_url, branch,
                        category, description, topics_json, primary_accent, domain,
                        slug, entitlements_json, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        business_name = excluded.business_name,
                        status = excluded.status,
                        platform = excluded.platform,
                        review_url = excluded.review_url,
                        branch = excluded.branch,
                        category = excluded.category,
                        description = excluded.description,
                        topics_json = excluded.topics_json,
                        primary_accent = excluded.primary_accent,
                        domain = excluded.domain,
                        slug = COALESCE(excluded.slug, tenants.slug),
                        entitlements_json = excluded.entitlements_json,
                        updated_at = excluded.updated_at
                """, (
                    tenant_id,
                    tenant_data.get("business_name", "Nasta Ghar"),
                    tenant_data.get("status", "active"),
                    tenant_data.get("platform", "google"),
                    tenant_data.get("review_url", ""),
                    tenant_data.get("branch", ""),
                    tenant_data.get("category", "Breakfast & Snacks"),
                    tenant_data.get("description", ""),
                    topics_json,
                    tenant_data.get("primary_accent", "#f97316"),
                    domain,
                    slug_val,
                    entitlements_json,
                    created_at,
                    now,
                ))
            else:
                db.execute("""
                    INSERT INTO tenants (
                        id, business_name, status, platform, review_url, branch,
                        category, description, topics_json, primary_accent, domain,
                        entitlements_json, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        business_name = excluded.business_name,
                        status = excluded.status,
                        platform = excluded.platform,
                        review_url = excluded.review_url,
                        branch = excluded.branch,
                        category = excluded.category,
                        description = excluded.description,
                        topics_json = excluded.topics_json,
                        primary_accent = excluded.primary_accent,
                        domain = excluded.domain,
                        entitlements_json = excluded.entitlements_json,
                        updated_at = excluded.updated_at
                """, (
                    tenant_id,
                    tenant_data.get("business_name", "Nasta Ghar"),
                    tenant_data.get("status", "active"),
                    tenant_data.get("platform", "google"),
                    tenant_data.get("review_url", ""),
                    tenant_data.get("branch", ""),
                    tenant_data.get("category", "Breakfast & Snacks"),
                    tenant_data.get("description", ""),
                    topics_json,
                    tenant_data.get("primary_accent", "#f97316"),
                    domain,
                    entitlements_json,
                    created_at,
                    now,
                ))

            # If business_profiles already exists for this tenant, synchronize display_name
            # so canonical profile overlay does not serve stale data
            if tenant_data.get("business_name"):
                db.execute("""
                    UPDATE business_profiles 
                    SET display_name = ?, updated_at = ?
                    WHERE tenant_id = ?
                """, (tenant_data["business_name"], now, tenant_id))

        res_tenant = self.get_tenant(tenant_id)
        if res_tenant and res_tenant.get("status") in ("inactive", "suspended", "removed"):
            try:
                from backend.app.core.qr.qr_client import get_qr_client
                slug = res_tenant.get("slug")
                if slug:
                    get_qr_client().deactivate_qrs(
                        tenant_slug=slug,
                        reason=f"Tenant status set to {res_tenant.get('status')}"
                    )
            except Exception as e:
                import logging
                logging.getLogger("backend.app.storage").warning(
                    f"Failed deactivating QRs for tenant '{tenant_id}': {e}"
                )

        return res_tenant

    # ---------------------------------------------------------
    # User Operations
    # ---------------------------------------------------------
    def create_user(
        self,
        email: str,
        password_hash: str,
        display_name: str = "",
        is_active: int = 1,
        is_platform_admin: int = 0
    ) -> Dict[str, Any]:
        user_id = str(uuid.uuid4())
        normalized_email = email.strip().lower()
        now = time.time()
        with self._connect() as db:
            db.execute("""
                INSERT INTO users (id, email, password_hash, display_name, is_active, is_platform_admin, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (user_id, normalized_email, password_hash, display_name.strip(), is_active, is_platform_admin, now, now))
        return self.get_user_by_id(user_id)

    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        normalized_email = email.strip().lower()
        with self._connect() as db:
            row = db.execute("SELECT * FROM users WHERE email = ?", (normalized_email,)).fetchone()
            return dict(row) if row else None

    def get_user_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as db:
            row = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return dict(row) if row else None

    def update_user_password(self, user_id: str, new_password_hash: str) -> bool:
        now = time.time()
        with self._connect() as db:
            cur = db.execute(
                "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
                (new_password_hash, now, user_id)
            )
            return cur.rowcount > 0

    def set_user_active(self, user_id: str, is_active: bool) -> bool:
        now = time.time()
        val = 1 if is_active else 0
        with self._connect() as db:
            cur = db.execute(
                "UPDATE users SET is_active = ?, updated_at = ? WHERE id = ?",
                (val, now, user_id)
            )
            return cur.rowcount > 0

    # ---------------------------------------------------------
    # Membership Operations
    # ---------------------------------------------------------
    def add_membership(self, user_id: str, tenant_id: str, role: str = "manager") -> Dict[str, Any]:
        # Normalize tenant alias
        target_tenant = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        membership_id = str(uuid.uuid4())
        now = time.time()
        with self._connect() as db:
            db.execute("""
                INSERT INTO tenant_memberships (id, user_id, tenant_id, role, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id, tenant_id) DO UPDATE SET
                    role = excluded.role
            """, (membership_id, user_id, target_tenant, role, now))
        return self.get_membership(user_id, target_tenant)

    def get_membership(self, user_id: str, tenant_id: str) -> Optional[Dict[str, Any]]:
        target_tenant = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM tenant_memberships WHERE user_id = ? AND tenant_id = ?",
                (user_id, target_tenant)
            ).fetchone()
            return dict(row) if row else None

    def list_user_memberships(self, user_id: str) -> List[Dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute("""
                SELECT m.id, m.user_id, m.tenant_id, m.role, m.created_at,
                       t.business_name, t.status, t.category, t.primary_accent
                FROM tenant_memberships m
                JOIN tenants t ON m.tenant_id = t.id
                WHERE m.user_id = ? AND t.status = 'active'
                ORDER BY m.created_at ASC
            """, (user_id,)).fetchall()
            return [dict(r) for r in rows]

    def remove_membership(self, user_id: str, tenant_id: str) -> bool:
        target_tenant = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        with self._connect() as db:
            cur = db.execute(
                "DELETE FROM tenant_memberships WHERE user_id = ? AND tenant_id = ?",
                (user_id, target_tenant)
            )
            return cur.rowcount > 0

    # ---------------------------------------------------------
    # Server-Side Session Operations
    # ---------------------------------------------------------
    def create_session(
        self,
        token_hash: str,
        user_id: str,
        active_tenant_id: str,
        expires_at: float,
        ip_address: str = "",
        user_agent: str = ""
    ) -> Dict[str, Any]:
        target_tenant = "default_business" if active_tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else active_tenant_id
        now = time.time()
        with self._connect() as db:
            db.execute("""
                INSERT INTO sessions (
                    token_hash, user_id, active_tenant_id, created_at, expires_at,
                    revoked_at, ip_address, user_agent
                ) VALUES (?, ?, ?, ?, ?, NULL, ?, ?)
            """, (token_hash, user_id, target_tenant, now, expires_at, ip_address, user_agent))
        return self.get_session(token_hash)

    def get_session(self, token_hash: str) -> Optional[Dict[str, Any]]:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM sessions WHERE token_hash = ?",
                (token_hash,)
            ).fetchone()
            return dict(row) if row else None

    def update_session_active_tenant(self, token_hash: str, new_tenant_id: str) -> bool:
        target_tenant = "default_business" if new_tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else new_tenant_id
        with self._connect() as db:
            cur = db.execute(
                "UPDATE sessions SET active_tenant_id = ? WHERE token_hash = ? AND revoked_at IS NULL",
                (target_tenant, token_hash)
            )
            return cur.rowcount > 0

    def revoke_session(self, token_hash: str) -> bool:
        now = time.time()
        with self._connect() as db:
            cur = db.execute(
                "UPDATE sessions SET revoked_at = ? WHERE token_hash = ? AND revoked_at IS NULL",
                (now, token_hash)
            )
            return cur.rowcount > 0

    def revoke_all_user_sessions(self, user_id: str) -> int:
        now = time.time()
        with self._connect() as db:
            cur = db.execute(
                "UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
                (now, user_id)
            )
            return cur.rowcount

    def clean_expired_sessions(self) -> int:
        now = time.time()
        with self._connect() as db:
            cur = db.execute("DELETE FROM sessions WHERE expires_at < ? OR revoked_at IS NOT NULL", (now,))
            return cur.rowcount

    # ---------------------------------------------------------
    # Review Assistant Customer Sessions (Multi-Worker Persistent)
    # ---------------------------------------------------------
    def create_review_session(
        self,
        session_id: str,
        tenant_id: str,
        traffic_source: str = "customer",
        table_number: Optional[str] = None,
        dining_type: Optional[str] = None,
        ttl_seconds: float = 86400.0,
    ) -> Dict[str, Any]:
        target_tenant = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        now = time.time()
        expires_at = now + ttl_seconds
        with self._connect() as db:
            db.execute("""
                INSERT OR REPLACE INTO review_sessions (
                    session_id, tenant_id, traffic_source, table_number, dining_type, created_at, expires_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (session_id, target_tenant, traffic_source, table_number or "", dining_type or "", now, expires_at))
        return {
            "session_id": session_id,
            "tenant_id": target_tenant,
            "business_id": target_tenant,
            "traffic_source": traffic_source,
            "table_number": table_number or "",
            "dining_type": dining_type or "",
            "created_at": now,
            "expires_at": expires_at,
        }

    def get_review_session(self, session_id: str, check_expiry: bool = True) -> Optional[Dict[str, Any]]:
        if not session_id:
            return None
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM review_sessions WHERE session_id = ?",
                (session_id,)
            ).fetchone()
            if not row:
                return None
            res = dict(row)
            if check_expiry and res.get("expires_at", 0) <= time.time():
                return None
            res["business_id"] = res["tenant_id"]
            return res

    # ---------------------------------------------------------
    # Legacy Bootstrap Owner Compatibility
    # ---------------------------------------------------------
    def get_or_create_legacy_owner(self) -> Dict[str, Any]:
        """Creates or returns the scoped legacy owner user bound strictly to default_business."""
        # Ensure default_business exists
        if not self.tenant_exists("default_business"):
            self.upsert_tenant({
                "id": "default_business",
                "business_name": "Nasta Ghar",
                "review_url": "https://maps.google.com",
                "branch": "",
                "category": "Breakfast & Snacks",
                "description": "Authentic homestyle breakfast, chai, and snacks in Rajkot.",
                "topics": ["Breakfast", "Chai & Beverages", "Snacks", "Taste & Flavour", "Friendly Staff", "Cleanliness", "Value for Money", "Quick Service"],
                "primary_accent": "#f97316"
            })

        legacy_email = "legacy_owner@nastaghar.local"
        user = self.get_user_by_email(legacy_email)
        if not user:
            # Create user with a dummy non-usable password hash since legacy login matches OWNER_PASSWORD directly
            user = self.create_user(
                email=legacy_email,
                password_hash="legacy$disabled_direct_login",
                display_name="Platform Administrator",
                is_active=1,
                is_platform_admin=1
            )
        else:
            with self._connect() as db:
                db.execute("UPDATE users SET is_platform_admin = 1 WHERE id = ?", (user["id"],))
            user = self.get_user_by_id(user["id"])

        # Ensure membership in default_business
        membership = self.get_membership(user["id"], "default_business")
        if not membership:
            self.add_membership(user["id"], "default_business", role="owner")

        return user

    # ---------------------------------------------------------
    # Analytics & Private Tickets (Optimized with Indexed tenant_id)
    # ---------------------------------------------------------
    def add_event(
        self,
        event: dict[str, Any],
        tenant_id: str | None = None,
        traffic_source: str = "customer"
    ) -> dict[str, Any]:
        raw_bid = tenant_id or event.get("metadata", {}).get("business_id") or event.get("business_id")
        resolved_tid = normalize_tenant_id(raw_bid)

        event_id = event.get("event_id") or str(uuid.uuid4())
        timestamp = event.get("timestamp") or time.time()
        session_id = event.get("session_id") or event.get("metadata", {}).get("session_id") or "anonymous"
        event_name = event.get("event_name") or "unknown"

        # Sliding window deduplication per store instance (30.0s window) for
        # implicit/unkeyed events (preserving callers providing distinct explicit event_id values).
        if not event.get("event_id"):
            dedup_window = 30.0
            dedup_key = f"{resolved_tid}:{session_id}:{event_name}"
            if not hasattr(self, "_dedup_cache"):
                self._dedup_cache = {}

            last_time = self._dedup_cache.get(dedup_key)
            if last_time is not None and abs(timestamp - last_time) < dedup_window:
                return {
                    "status": "deduplicated",
                    "is_duplicate": True,
                    "event_id": event_id,
                }

            self._dedup_cache[dedup_key] = timestamp
            if len(self._dedup_cache) > 2000:
                cutoff = timestamp - 120.0
                self._dedup_cache = {k: v for k, v in self._dedup_cache.items() if v > cutoff}

        event_to_store = dict(event)
        event_to_store["event_id"] = event_id
        event_to_store["timestamp"] = timestamp
        payload_str = json.dumps(event_to_store, ensure_ascii=False)

        with self._connect() as db:
            if traffic_source in ("preview", "internal_admin"):
                # Strict 3-way isolation: write exclusively to preview_analytics_events table
                db.execute(
                    "INSERT OR IGNORE INTO preview_analytics_events(event_id, created_at, payload, tenant_id, traffic_source) VALUES (?, ?, ?, ?, ?)",
                    (event_id, timestamp, payload_str, resolved_tid, traffic_source),
                )
                if resolved_tid:
                    db.execute("""
                        DELETE FROM preview_analytics_events WHERE event_id IN (
                            SELECT event_id FROM preview_analytics_events
                            WHERE tenant_id = ?
                            ORDER BY created_at DESC, rowid DESC
                            LIMIT -1 OFFSET 1000
                        )
                    """, (resolved_tid,))
                return {"status": "recorded", "is_duplicate": False, "event_id": event_id}

            db.execute(
                "INSERT OR IGNORE INTO analytics_events(event_id, created_at, payload, tenant_id) VALUES (?, ?, ?, ?)",
                (event_id, timestamp, payload_str, resolved_tid),
            )
            # Per-tenant retention: prune only events for THIS tenant if exceeding 2000
            if resolved_tid:
                db.execute("""
                    DELETE FROM analytics_events WHERE event_id IN (
                        SELECT event_id FROM analytics_events
                        WHERE tenant_id = ?
                        ORDER BY created_at DESC, rowid DESC
                        LIMIT -1 OFFSET 2000
                    )
                """, (resolved_tid,))

        return {"status": "recorded", "is_duplicate": False, "event_id": event_id}

    def list_events(self, business_id: str | None = None) -> list[dict[str, Any]]:
        tid = normalize_tenant_id(business_id)
        with self._connect() as db:
            if tid:
                rows = db.execute("""
                    SELECT payload FROM analytics_events
                    WHERE tenant_id = ?
                    ORDER BY created_at DESC, rowid DESC LIMIT 2000
                """, (tid,)).fetchall()
            else:
                rows = db.execute(
                    "SELECT payload FROM analytics_events ORDER BY created_at DESC, rowid DESC LIMIT 2000"
                ).fetchall()
        return [json.loads(row["payload"]) for row in reversed(rows)]

    def list_preview_events(self, business_id: str | None = None) -> list[dict[str, Any]]:
        """Retrieves segregated preview and internal admin events without customer metrics."""
        tid = normalize_tenant_id(business_id)
        with self._connect() as db:
            if tid:
                rows = db.execute("""
                    SELECT payload FROM preview_analytics_events
                    WHERE tenant_id = ?
                    ORDER BY created_at DESC, rowid DESC LIMIT 1000
                """, (tid,)).fetchall()
            else:
                rows = db.execute(
                    "SELECT payload FROM preview_analytics_events ORDER BY created_at DESC, rowid DESC LIMIT 1000"
                ).fetchall()
        return [json.loads(row["payload"]) for row in reversed(rows)]

    def add_ticket(self, ticket: dict[str, Any], tenant_id: str | None = None) -> None:
        raw_bid = tenant_id or ticket.get("business_id")
        resolved_tid = normalize_tenant_id(raw_bid)
        with self._connect() as db:
            db.execute(
                "INSERT INTO private_tickets(ticket_id, created_at, payload, tenant_id) VALUES (?, ?, ?, ?)",
                (ticket["ticket_id"], ticket["timestamp"], json.dumps(ticket, ensure_ascii=False), resolved_tid),
            )
            # Per-tenant retention: prune only tickets for THIS tenant if exceeding 5000
            if resolved_tid:
                db.execute("""
                    DELETE FROM private_tickets WHERE ticket_id IN (
                        SELECT ticket_id FROM private_tickets
                        WHERE tenant_id = ?
                        ORDER BY created_at DESC, rowid DESC
                        LIMIT -1 OFFSET 5000
                    )
                """, (resolved_tid,))

    def list_tickets(self, business_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        tid = normalize_tenant_id(business_id)
        with self._connect() as db:
            if tid:
                rows = db.execute("""
                    SELECT payload FROM private_tickets
                    WHERE tenant_id = ?
                    ORDER BY created_at DESC, rowid DESC LIMIT ?
                """, (tid, limit)).fetchall()
            else:
                rows = db.execute(
                    "SELECT payload FROM private_tickets ORDER BY created_at DESC, rowid DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [json.loads(row["payload"]) for row in reversed(rows)]

    def ticket_count(self, business_id: str | None = None) -> int:
        tid = normalize_tenant_id(business_id)
        with self._connect() as db:
            if tid:
                row = db.execute("""
                    SELECT COUNT(*) FROM private_tickets
                    WHERE tenant_id = ?
                """, (tid,)).fetchone()
                return int(row[0]) if row else 0
            return int(db.execute("SELECT COUNT(*) FROM private_tickets").fetchone()[0])

    def update_ticket_status(self, ticket_id: str, status: str, tenant_id: str | None = None) -> bool:
        tid = normalize_tenant_id(tenant_id)
        norm_status = status.strip().upper()
        if norm_status not in ("OPEN", "RESOLVED", "ESCALATED"):
            raise ValueError(f"Invalid ticket status: {status}")
        with self._connect() as db:
            if tid:
                row = db.execute(
                    "SELECT payload FROM private_tickets WHERE ticket_id = ? AND tenant_id = ?",
                    (ticket_id, tid)
                ).fetchone()
            else:
                row = db.execute(
                    "SELECT payload FROM private_tickets WHERE ticket_id = ?",
                    (ticket_id,)
                ).fetchone()

            if not row:
                return False

            data = json.loads(row["payload"])
            data["status"] = norm_status
            data["updated_at"] = time.time()
            new_payload = json.dumps(data, ensure_ascii=False)

            if tid:
                db.execute(
                    "UPDATE private_tickets SET payload = ? WHERE ticket_id = ? AND tenant_id = ?",
                    (new_payload, ticket_id, tid)
                )
            else:
                db.execute(
                    "UPDATE private_tickets SET payload = ? WHERE ticket_id = ?",
                    (new_payload, ticket_id)
                )
            return True

    # ---------------------------------------------------------
    # Shared Business Profile Operations (Product 2 & Combined)
    # ---------------------------------------------------------
    def get_business_profile(self, tenant_id: str) -> Optional[Dict[str, Any]]:
        target_id = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        with self._connect() as db:
            row = db.execute("SELECT * FROM business_profiles WHERE tenant_id = ?", (target_id,)).fetchone()
            if not row:
                tenant_row = db.execute("SELECT id FROM tenants WHERE slug = ?", (target_id.lower(),)).fetchone()
                if tenant_row:
                    row = db.execute("SELECT * FROM business_profiles WHERE tenant_id = ?", (tenant_row["id"],)).fetchone()
            if not row:
                return None
            data = dict(row)
            try:
                data["custom_links"] = json.loads(data.get("custom_links_json") or "[]")
            except Exception:
                data["custom_links"] = []
            data["is_published"] = bool(data.get("is_published", 0))
            data["show_review_button"] = bool(data.get("show_review_button", 1))
            data["display_name"] = data.get("display_name") or ""
            data["category"] = data.get("category") or ""
            data["opening_hours"] = data.get("opening_hours") or ""
            data["welcome_message"] = data.get("welcome_message") or ""
            data["email"] = data.get("email") or ""
            data["whatsapp_group_url"] = data.get("whatsapp_group_url") or ""
            data["background_preset"] = data.get("background_preset") or ""
            data["overlay_opacity"] = float(data.get("overlay_opacity") if data.get("overlay_opacity") is not None else 0.75)
            data["primary_accent"] = data.get("primary_accent") or "#078BFF"
            data["linkedin_url"] = data.get("linkedin_url") or ""
            from backend.app.core.templates.card_studio_catalog import (
                build_default_card_studio_config,
                normalize_card_studio_config,
            )
            try:
                raw_pub_cs = json.loads(data.get("card_studio_published_json") or "{}")
            except Exception:
                raw_pub_cs = {}
            data["card_studio"] = (
                normalize_card_studio_config(raw_pub_cs)
                if raw_pub_cs
                else build_default_card_studio_config()
            )
            return data

    def upsert_business_profile(self, tenant_id: str, profile_data: Dict[str, Any]) -> Dict[str, Any]:
        target_id = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        if not self.tenant_exists(target_id):
            raise KeyError(f"Cannot manage business profile: Tenant '{target_id}' does not exist.")

        now = time.time()
        existing = self.get_business_profile(target_id)

        # Merge updates with existing values to safely preserve omitted fields
        if existing:
            tagline = profile_data.get("tagline") if profile_data.get("tagline") is not None else existing.get("tagline", "")
            display_name = str(profile_data.get("display_name")).strip() if profile_data.get("display_name") is not None else existing.get("display_name", "")
            branch_name = str(profile_data.get("branch_name")).strip() if profile_data.get("branch_name") is not None else existing.get("branch_name", "")
            category = str(profile_data.get("category")).strip() if profile_data.get("category") is not None else existing.get("category", "")
            description = str(profile_data.get("description")).strip() if profile_data.get("description") is not None else existing.get("description", "")
            opening_hours = str(profile_data.get("opening_hours")).strip() if profile_data.get("opening_hours") is not None else existing.get("opening_hours", "")
            welcome_message = str(profile_data.get("welcome_message")).strip() if profile_data.get("welcome_message") is not None else existing.get("welcome_message", "")
            email = str(profile_data.get("email")).strip().lower() if profile_data.get("email") is not None else existing.get("email", "")
            phone_number = profile_data.get("phone_number") if profile_data.get("phone_number") is not None else existing.get("phone_number", "")
            website_url = _normalize_profile_url(profile_data.get("website_url") if profile_data.get("website_url") is not None else existing.get("website_url", ""))
            address = profile_data.get("address") if profile_data.get("address") is not None else existing.get("address", "")
            map_url = _normalize_profile_url(profile_data.get("map_url") if profile_data.get("map_url") is not None else existing.get("map_url", ""))
            whatsapp_url = _normalize_profile_url(profile_data.get("whatsapp_url") if profile_data.get("whatsapp_url") is not None else existing.get("whatsapp_url", ""))
            whatsapp_group_url = _normalize_profile_url(profile_data.get("whatsapp_group_url") if profile_data.get("whatsapp_group_url") is not None else existing.get("whatsapp_group_url", ""))
            instagram_url = _normalize_profile_url(profile_data.get("instagram_url") if profile_data.get("instagram_url") is not None else existing.get("instagram_url", ""))
            facebook_url = _normalize_profile_url(profile_data.get("facebook_url") if profile_data.get("facebook_url") is not None else existing.get("facebook_url", ""))
            youtube_url = _normalize_profile_url(profile_data.get("youtube_url") if profile_data.get("youtube_url") is not None else existing.get("youtube_url", ""))
            linkedin_url = _normalize_profile_url(profile_data.get("linkedin_url") if profile_data.get("linkedin_url") is not None else existing.get("linkedin_url", ""))
            logo_path = profile_data.get("logo_path") if profile_data.get("logo_path") is not None else existing.get("logo_path", "")
            cover_image_path = profile_data.get("cover_image_path") if profile_data.get("cover_image_path") is not None else existing.get("cover_image_path", "")
            background_preset = str(profile_data.get("background_preset") or "").strip() if profile_data.get("background_preset") is not None else existing.get("background_preset", "")
            overlay_opacity = float(profile_data["overlay_opacity"]) if profile_data.get("overlay_opacity") is not None else float(existing.get("overlay_opacity", 0.75))
            primary_accent = str(profile_data.get("primary_accent") or "").strip() if profile_data.get("primary_accent") is not None else existing.get("primary_accent", "#078BFF")

            if "custom_links" in profile_data and profile_data["custom_links"] is not None:
                custom_links_json = json.dumps(profile_data["custom_links"])
            else:
                custom_links_json = json.dumps(existing.get("custom_links", []))

            is_published = int(profile_data["is_published"]) if profile_data.get("is_published") is not None else int(existing.get("is_published", 0))
            show_review_button = int(profile_data["show_review_button"]) if profile_data.get("show_review_button") is not None else int(existing.get("show_review_button", 1))
            created_at = existing["created_at"]
        else:
            tagline = profile_data.get("tagline") or ""
            display_name = str(profile_data.get("display_name") or "").strip()
            branch_name = str(profile_data.get("branch_name") or "").strip()
            category = str(profile_data.get("category") or "").strip()
            description = str(profile_data.get("description") or "").strip()
            opening_hours = str(profile_data.get("opening_hours") or "").strip()
            welcome_message = str(profile_data.get("welcome_message") or "").strip()
            email = str(profile_data.get("email") or "").strip().lower()
            phone_number = profile_data.get("phone_number") or ""
            website_url = _normalize_profile_url(profile_data.get("website_url") or "")
            address = profile_data.get("address") or ""
            map_url = _normalize_profile_url(profile_data.get("map_url") or "")
            whatsapp_url = _normalize_profile_url(profile_data.get("whatsapp_url") or "")
            whatsapp_group_url = _normalize_profile_url(profile_data.get("whatsapp_group_url") or "")
            instagram_url = _normalize_profile_url(profile_data.get("instagram_url") or "")
            facebook_url = _normalize_profile_url(profile_data.get("facebook_url") or "")
            youtube_url = _normalize_profile_url(profile_data.get("youtube_url") or "")
            linkedin_url = _normalize_profile_url(profile_data.get("linkedin_url") or "")
            logo_path = profile_data.get("logo_path") or ""
            cover_image_path = profile_data.get("cover_image_path") or ""
            background_preset = str(profile_data.get("background_preset") or "").strip()
            overlay_opacity = float(profile_data.get("overlay_opacity", 0.75))
            primary_accent = str(profile_data.get("primary_accent") or "#078BFF").strip()
            custom_links_json = json.dumps(profile_data.get("custom_links") or [])
            is_published = int(profile_data.get("is_published", 0))
            show_review_button = int(profile_data.get("show_review_button", 1))
            created_at = now

        with self._connect() as db:
            db.execute("""
                INSERT INTO business_profiles (
                    tenant_id, tagline, display_name, category, branch_name, description, opening_hours, welcome_message,
                    email, phone_number, website_url, address, map_url,
                    whatsapp_url, whatsapp_group_url, instagram_url, facebook_url, youtube_url,
                    logo_path, cover_image_path, background_preset, overlay_opacity, primary_accent,
                    custom_links_json, is_published, show_review_button, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(tenant_id) DO UPDATE SET
                    tagline = excluded.tagline,
                    display_name = excluded.display_name,
                    category = excluded.category,
                    branch_name = excluded.branch_name,
                    description = excluded.description,
                    opening_hours = excluded.opening_hours,
                    welcome_message = excluded.welcome_message,
                    email = excluded.email,
                    phone_number = excluded.phone_number,
                    website_url = excluded.website_url,
                    address = excluded.address,
                    map_url = excluded.map_url,
                    whatsapp_url = excluded.whatsapp_url,
                    whatsapp_group_url = excluded.whatsapp_group_url,
                    instagram_url = excluded.instagram_url,
                    facebook_url = excluded.facebook_url,
                    youtube_url = excluded.youtube_url,
                    logo_path = excluded.logo_path,
                    cover_image_path = excluded.cover_image_path,
                    background_preset = excluded.background_preset,
                    overlay_opacity = excluded.overlay_opacity,
                    primary_accent = excluded.primary_accent,
                    custom_links_json = excluded.custom_links_json,
                    is_published = excluded.is_published,
                    show_review_button = excluded.show_review_button,
                    updated_at = excluded.updated_at
            """, (
                target_id, tagline, display_name, category, branch_name, description, opening_hours, welcome_message,
                email, phone_number, website_url, address, map_url,
                whatsapp_url, whatsapp_group_url, instagram_url, facebook_url, youtube_url,
                logo_path, cover_image_path, background_preset, overlay_opacity, primary_accent,
                custom_links_json, is_published, show_review_button, created_at, now
            ))

            bp_cols = {r["name"] for r in db.execute("PRAGMA table_info(business_profiles)").fetchall()}
            if "linkedin_url" in bp_cols:
                db.execute("""
                    UPDATE business_profiles SET linkedin_url = ? WHERE tenant_id = ?
                """, (linkedin_url, target_id))

            # Mirror canonical shared fields to legacy tenants table
            tenant_sync = {}
            if display_name:
                tenant_sync["business_name"] = display_name
            if category:
                tenant_sync["category"] = category
            if branch_name:
                tenant_sync["branch"] = branch_name
            if description:
                tenant_sync["description"] = description
            if tenant_sync:
                t_set = [f"{col} = ?" for col in tenant_sync.keys()]
                t_params = list(tenant_sync.values()) + [now, target_id]
                db.execute(f"UPDATE tenants SET {', '.join(t_set)}, updated_at = ? WHERE id = ?", t_params)

        return self.get_business_profile(target_id)

    def set_profile_published(self, tenant_id: str, is_published: bool) -> bool:
        target_id = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        now = time.time()
        with self._connect() as db:
            cur = db.execute(
                "UPDATE business_profiles SET is_published = ?, updated_at = ? WHERE tenant_id = ?",
                (1 if is_published else 0, now, target_id)
            )
            return cur.rowcount > 0

    def get_card_studio_state(self, tenant_id: str) -> Dict[str, Any]:
        from backend.app.core.templates.card_studio_catalog import (
            CARD_STUDIO_TEMPLATES,
            build_default_card_studio_config,
            get_card_design_options,
            normalize_card_studio_config,
        )
        target_id = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        tenant = self.get_tenant(target_id)
        if not tenant:
            raise LookupError(f"Tenant '{target_id}' not found.")
        profile = self.get_business_profile(target_id) or {}

        raw_draft = {}
        raw_pub = {}
        try:
            raw_draft = json.loads(profile.get("card_studio_draft_json") or "{}")
        except Exception:
            raw_draft = {}
        try:
            raw_pub = json.loads(profile.get("card_studio_published_json") or "{}")
        except Exception:
            raw_pub = {}

        draft_cfg = normalize_card_studio_config(raw_draft) if raw_draft else (
            normalize_card_studio_config(raw_pub) if raw_pub else build_default_card_studio_config()
        )
        pub_cfg = normalize_card_studio_config(raw_pub) if raw_pub else None
        has_unpublished = bool(raw_draft) and (draft_cfg != pub_cfg or bool(raw_draft.get("draft_profile")))

        draft_profile_overlay = raw_draft.get("draft_profile") if isinstance(raw_draft.get("draft_profile"), dict) else {}
        base_profile = {
            "display_name": profile.get("display_name") or tenant.get("business_name", ""),
            "category": profile.get("category") or tenant.get("category", ""),
            "description": profile.get("description") or tenant.get("description", ""),
            "tagline": profile.get("tagline", ""),
            "welcome_message": profile.get("welcome_message", ""),
            "opening_hours": profile.get("opening_hours", ""),
            "email": profile.get("email", ""),
            "phone_number": profile.get("phone_number", ""),
            "website_url": profile.get("website_url", ""),
            "address": profile.get("address", ""),
            "map_url": profile.get("map_url", ""),
            "whatsapp_url": profile.get("whatsapp_url", ""),
            "whatsapp_group_url": profile.get("whatsapp_group_url", ""),
            "instagram_url": profile.get("instagram_url", ""),
            "facebook_url": profile.get("facebook_url", ""),
            "youtube_url": profile.get("youtube_url", ""),
            "linkedin_url": profile.get("linkedin_url", ""),
            "logo_path": profile.get("logo_path", ""),
            "cover_image_path": profile.get("cover_image_path", ""),
            "custom_links": profile.get("custom_links", []),
            "show_review_button": bool(profile.get("show_review_button", True)),
            "google_review_url": tenant.get("review_url", ""),
        }
        for k, v in draft_profile_overlay.items():
            if k in base_profile and v is not None:
                base_profile[k] = v

        docs = self.list_tenant_documents(target_id, published_only=False)
        return {
            "business_id": target_id,
            "business_name": base_profile.get("display_name") or tenant.get("business_name", target_id),
            "slug": tenant.get("slug"),
            "category": base_profile.get("category") or tenant.get("category", ""),
            "is_published": bool(profile.get("is_published", False)),
            "has_unpublished_changes": has_unpublished,
            "profile": base_profile,
            "documents": docs,
            "draft_config": draft_cfg,
            "published_config": pub_cfg,
            "templates": CARD_STUDIO_TEMPLATES,
            "design_options": get_card_design_options(),
        }

    def save_card_studio_draft(
        self,
        tenant_id: str,
        profile_updates: Optional[Dict[str, Any]],
        studio_config: Dict[str, Any],
    ) -> Dict[str, Any]:
        from backend.app.core.templates.card_studio_catalog import normalize_card_studio_config
        target_id = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        if not self.tenant_exists(target_id):
            raise KeyError(f"Cannot manage business profile: Tenant '{target_id}' does not exist.")
        if not self.get_business_profile(target_id):
            self.upsert_business_profile(target_id, {"is_published": False})
        normalized = normalize_card_studio_config(studio_config)
        if profile_updates:
            normalized["draft_profile"] = dict(profile_updates)
        now = time.time()
        with self._connect() as db:
            bp_cols = {r["name"] for r in db.execute("PRAGMA table_info(business_profiles)").fetchall()}
            if "card_studio_draft_json" in bp_cols:
                db.execute(
                    "UPDATE business_profiles SET card_studio_draft_json = ?, updated_at = ? WHERE tenant_id = ?",
                    (json.dumps(normalized), now, target_id),
                )
        return self.get_card_studio_state(target_id)

    def publish_card_studio(
        self,
        tenant_id: str,
        profile_updates: Optional[Dict[str, Any]],
        studio_config: Dict[str, Any],
    ) -> Dict[str, Any]:
        from backend.app.core.templates.card_studio_catalog import normalize_card_studio_config
        target_id = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        normalized = normalize_card_studio_config(studio_config)
        updates = dict(profile_updates or {})
        updates["is_published"] = True
        self.upsert_business_profile(target_id, updates)
        now = time.time()
        serialized = json.dumps(normalized)
        with self._connect() as db:
            bp_cols = {r["name"] for r in db.execute("PRAGMA table_info(business_profiles)").fetchall()}
            if {"card_studio_draft_json", "card_studio_published_json"}.issubset(bp_cols):
                db.execute(
                    """
                    UPDATE business_profiles
                    SET card_studio_draft_json = ?,
                        card_studio_published_json = ?,
                        primary_accent = ?,
                        is_published = 1,
                        updated_at = ?
                    WHERE tenant_id = ?
                    """,
                    (
                        serialized,
                        serialized,
                        normalized["theme"]["primary_color"],
                        now,
                        target_id,
                    ),
                )
        return self.get_card_studio_state(target_id)

    def reset_card_studio_default(
        self,
        tenant_id: str,
        template_id: str = "premium_minimal",
    ) -> Dict[str, Any]:
        from backend.app.core.templates.card_studio_catalog import build_default_card_studio_config
        target_id = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        if not self.tenant_exists(target_id):
            raise LookupError(f"Tenant '{target_id}' not found.")
        if not self.get_business_profile(target_id):
            self.upsert_business_profile(target_id, {})
        default_cfg = build_default_card_studio_config(template_id)
        now = time.time()
        with self._connect() as db:
            bp_cols = {r["name"] for r in db.execute("PRAGMA table_info(business_profiles)").fetchall()}
            if "card_studio_draft_json" in bp_cols:
                db.execute(
                    "UPDATE business_profiles SET card_studio_draft_json = ?, updated_at = ? WHERE tenant_id = ?",
                    (json.dumps(default_cfg), now, target_id),
                )
        return self.get_card_studio_state(target_id)

    # ---------------------------------------------------------
    # Canonical Shared Business Profile Operations (Phase 2 Subpart 2C)
    # ---------------------------------------------------------
    def get_shared_business_profile(self, tenant_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieves the canonical Shared Business Profile from business_profiles,
        augmented with active entitlements from tenants.
        Returns strictly common identity fields (zero product-specific configuration).
        """
        target_id = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        with self._connect() as db:
            row = db.execute("SELECT * FROM business_profiles WHERE tenant_id = ?", (target_id,)).fetchone()
            if not row:
                return None
            data = dict(row)

            # Retrieve active entitlements from tenants
            t_row = db.execute("SELECT entitlements_json FROM tenants WHERE id = ?", (target_id,)).fetchone()
            entitlements: List[str] = []
            if t_row and t_row["entitlements_json"]:
                try:
                    raw_ents = json.loads(t_row["entitlements_json"])
                    if isinstance(raw_ents, list):
                        entitlements = [str(e) for e in raw_ents]
                except Exception:
                    entitlements = []

            return {
                "tenant_id": target_id,
                "display_name": data.get("display_name") or "",
                "category": data.get("category") or "",
                "branch_name": data.get("branch_name") or "",
                "description": data.get("description") or "",
                "tagline": data.get("tagline") or "",
                "logo_path": data.get("logo_path") or "",
                "phone_number": data.get("phone_number") or "",
                "email": data.get("email") or "",
                "address": data.get("address") or "",
                "website_url": data.get("website_url") or "",
                "opening_hours": data.get("opening_hours") or "",
                "map_url": data.get("map_url") or "",
                "brand_accent": data.get("brand_accent"),
                "timezone": data.get("timezone") or "Asia/Kolkata",
                "entitlements": entitlements,
                "created_at": float(data.get("created_at") or 0.0),
                "updated_at": float(data.get("updated_at") or 0.0),
            }

    def update_shared_business_profile(self, tenant_id: str, update_dict: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Updates the canonical Shared Business Profile record in business_profiles
        using parameterized SQL and atomic transactions.
        Only explicitly provided fields in update_dict are updated.
        Preserves existing values for omitted fields.
        """
        target_id = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        ALLOWED_COLUMNS = {
            "display_name", "category", "branch_name", "description",
            "tagline", "phone_number", "email", "address",
            "website_url", "opening_hours", "map_url", "brand_accent", "timezone"
        }
        filtered = {k: v for k, v in update_dict.items() if k in ALLOWED_COLUMNS}
        now = time.time()

        with self._connect() as db:
            existing = db.execute("SELECT tenant_id FROM business_profiles WHERE tenant_id = ?", (target_id,)).fetchone()
            if not existing:
                return None

            if filtered:
                set_clauses = [f"{col} = ?" for col in filtered.keys()]
                params = list(filtered.values()) + [now, target_id]
                query = f"UPDATE business_profiles SET {', '.join(set_clauses)}, updated_at = ? WHERE tenant_id = ?"
                db.execute(query, params)

                # Mirror canonical updates to legacy tenants table for backward compatibility
                tenant_sync = {}
                if "display_name" in filtered and filtered["display_name"] is not None:
                    tenant_sync["business_name"] = filtered["display_name"]
                if "branch_name" in filtered and filtered["branch_name"] is not None:
                    tenant_sync["branch"] = filtered["branch_name"]
                if "category" in filtered and filtered["category"] is not None:
                    tenant_sync["category"] = filtered["category"]
                if "description" in filtered and filtered["description"] is not None:
                    tenant_sync["description"] = filtered["description"]
                if tenant_sync:
                    t_set = [f"{col} = ?" for col in tenant_sync.keys()]
                    t_params = list(tenant_sync.values()) + [now, target_id]
                    db.execute(f"UPDATE tenants SET {', '.join(t_set)}, updated_at = ? WHERE id = ?", t_params)

        return self.get_shared_business_profile(target_id)

    def update_shared_business_logo(self, tenant_id: str, logo_path: str) -> Optional[Dict[str, Any]]:
        """
        Updates the canonical logo_path on business_profiles.
        Executed within an atomic transaction and returns the updated shared business profile.
        """
        target_id = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        now = time.time()
        with self._connect() as db:
            cur = db.execute(
                "UPDATE business_profiles SET logo_path = ?, updated_at = ? WHERE tenant_id = ?",
                (logo_path, now, target_id)
            )
            if cur.rowcount == 0:
                return None
        return self.get_shared_business_profile(target_id)

    # ---------------------------------------------------------
    # Tenant Document Metadata Operations (Product 2 & Menus)
    # ---------------------------------------------------------
    def add_tenant_document(self, doc_data: Dict[str, Any]) -> Dict[str, Any]:
        target_tenant = "default_business" if doc_data["tenant_id"] in ("default_business", "nasta_ghar", "nasta-ghar") else doc_data["tenant_id"]
        if not self.tenant_exists(target_tenant):
            raise KeyError(f"Cannot add document: Tenant '{target_tenant}' does not exist.")

        now = time.time()
        doc_id = doc_data["id"]
        with self._connect() as db:
            db.execute("""
                INSERT INTO tenant_documents (
                    id, tenant_id, document_type, display_name, original_filename,
                    stored_filename, file_size_bytes, mime_type, sha256_hash,
                    is_published, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                doc_id,
                target_tenant,
                doc_data.get("document_type", "food_menu"),
                doc_data.get("display_name", "Menu"),
                doc_data.get("original_filename", "menu.pdf"),
                doc_data.get("stored_filename", f"{doc_id}.pdf"),
                int(doc_data.get("file_size_bytes", 0)),
                doc_data.get("mime_type", "application/pdf"),
                doc_data.get("sha256_hash", ""),
                1 if doc_data.get("is_published", True) else 0,
                doc_data.get("created_at", now),
                now
            ))
        return self.get_tenant_document(target_tenant, doc_id)

    def get_tenant_document(self, tenant_id: str, document_id: str) -> Optional[Dict[str, Any]]:
        target_tenant = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM tenant_documents WHERE tenant_id = ? AND id = ?",
                (target_tenant, document_id)
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            d["is_published"] = bool(d.get("is_published", 0))
            return d

    def get_document_by_id(self, document_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as db:
            row = db.execute("SELECT * FROM tenant_documents WHERE id = ?", (document_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            d["is_published"] = bool(d.get("is_published", 0))
            return d

    def list_tenant_documents(self, tenant_id: str, published_only: bool = False) -> List[Dict[str, Any]]:
        target_tenant = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        with self._connect() as db:
            if published_only:
                rows = db.execute(
                    "SELECT * FROM tenant_documents WHERE tenant_id = ? AND is_published = 1 ORDER BY created_at ASC",
                    (target_tenant,)
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM tenant_documents WHERE tenant_id = ? ORDER BY created_at ASC",
                    (target_tenant,)
                ).fetchall()
            result = []
            for r in rows:
                d = dict(r)
                d["is_published"] = bool(d.get("is_published", 0))
                result.append(d)
            return result

    def delete_tenant_document(self, tenant_id: str, document_id: str) -> bool:
        target_tenant = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        with self._connect() as db:
            cur = db.execute(
                "DELETE FROM tenant_documents WHERE tenant_id = ? AND id = ?",
                (target_tenant, document_id)
            )
            return cur.rowcount > 0

    def set_document_published(self, tenant_id: str, document_id: str, is_published: bool) -> bool:
        target_tenant = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        now = time.time()
        with self._connect() as db:
            cur = db.execute(
                "UPDATE tenant_documents SET is_published = ?, updated_at = ? WHERE tenant_id = ? AND id = ?",
                (1 if is_published else 0, now, target_tenant, document_id)
            )
            return cur.rowcount > 0

    def update_tenant_document(
        self,
        tenant_id: str,
        document_id: str,
        updates: Dict[str, Any]
    ) -> Optional[Dict[str, Any]]:
        target_tenant = "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id
        existing = self.get_tenant_document(target_tenant, document_id)
        if not existing:
            return None

        from backend.app.api.document_storage import normalize_document_type

        display_name = updates.get("display_name") if updates.get("display_name") is not None else existing["display_name"]
        document_type = (
            normalize_document_type(updates["document_type"])
            if updates.get("document_type") is not None
            else existing["document_type"]
        )
        is_published = int(updates["is_published"]) if updates.get("is_published") is not None else (1 if existing["is_published"] else 0)
        now = time.time()

        with self._connect() as db:
            cur = db.execute("""
                UPDATE tenant_documents
                SET display_name = ?, document_type = ?, is_published = ?, updated_at = ?
                WHERE tenant_id = ? AND id = ?
            """, (display_name, document_type, is_published, now, target_tenant, document_id))
            if cur.rowcount == 0:
                return None

        return self.get_tenant_document(target_tenant, document_id)


