"""Database schema initialization (dev/test only) and strict read-only authoritative schema validation."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any


def seed_initial_tenants(db: sqlite3.Connection) -> None:
    """Seed initial dev/test tenants and business profile without any login credentials."""
    from backend.app.core.tenants.google_reviews import DEFAULT_TOPICS

    now = time.time()
    initial_tenants = [
        (
            "default_business",
            "Nasta Ghar",
            "https://search.google.com/local/writereview?placeid=ChIJZeK7NwDLWTkR1pOxt51jLro",
            "Breakfast & Snacks",
            "Authentic homestyle breakfast, chai, and snacks in Rajkot.",
            "#f97316",
        ),
        (
            "test_cafe",
            "Test Cafe",
            "https://g.page/r/test-cafe/review",
            "Cafe",
            "Test Cafe in Rajkot",
            "#0ea5e9",
        ),
    ]
    for b_id, name, url, category, desc, accent in initial_tenants:
        ents = json.dumps(["review_manager", "digital_card"] if b_id == "default_business" else ["review_manager"])
        seed_slug = "nastaghar" if b_id == "default_business" else None
        db.execute(
            """
            INSERT OR IGNORE INTO tenants (
                id, business_name, status, platform, review_url, branch,
                category, description, topics_json, primary_accent, slug, entitlements_json, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                b_id,
                name,
                "active",
                "google",
                url,
                "",
                category,
                desc,
                json.dumps(DEFAULT_TOPICS),
                accent,
                seed_slug,
                ents,
                now,
                now,
            ),
        )

    db.execute(
        """
        INSERT OR IGNORE INTO business_profiles (
            tenant_id, tagline, display_name, category, opening_hours, welcome_message,
            phone_number, address, website_url, primary_accent, background_preset,
            logo_path, is_published, show_review_button, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, 1, ?, ?)
        """,
        (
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
            now,
            now,
        ),
    )


def init_dev_test_db(db: sqlite3.Connection, seed_fn: Any = None) -> None:
    """
    Ephemeral test and development initialization only.
    Executes schema creation DDL, index creations, legacy migrations, and initial seeds.
    Strictly prohibited in staging and production.
    """
    db.execute("PRAGMA journal_mode=WAL")
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS analytics_events (
            event_id TEXT PRIMARY KEY,
            created_at REAL NOT NULL,
            payload TEXT NOT NULL,
            tenant_id TEXT
        )
        """
    )
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS private_tickets (
            ticket_id TEXT PRIMARY KEY,
            created_at REAL NOT NULL,
            payload TEXT NOT NULL,
            tenant_id TEXT
        )
        """
    )
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS preview_analytics_events (
            event_id TEXT PRIMARY KEY,
            created_at REAL NOT NULL,
            payload TEXT NOT NULL,
            tenant_id TEXT,
            traffic_source TEXT NOT NULL DEFAULT 'preview'
        )
        """
    )
    db.execute(
        """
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
        """
    )
    db.execute(
        """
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
        """
    )
    db.execute(
        """
        CREATE TABLE IF NOT EXISTS tenant_memberships (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            role TEXT NOT NULL DEFAULT 'manager',
            created_at REAL NOT NULL,
            UNIQUE(user_id, tenant_id)
        )
        """
    )
    db.execute(
        """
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
        """
    )
    db.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_sessions_expiry ON sessions(expires_at)")
    for stmt in (
        "ALTER TABLE sessions ADD COLUMN session_id TEXT DEFAULT ''",
        "ALTER TABLE sessions ADD COLUMN session_scope TEXT DEFAULT 'owner'",
        "ALTER TABLE sessions ADD COLUMN last_activity_at REAL DEFAULT NULL",
        "ALTER TABLE sessions ADD COLUMN absolute_expires_at REAL DEFAULT NULL",
        "ALTER TABLE sessions ADD COLUMN refresh_token_hash TEXT DEFAULT ''",
        "ALTER TABLE sessions ADD COLUMN revocation_reason TEXT DEFAULT ''",
    ):
        try:
            db.execute(stmt)
        except sqlite3.OperationalError:
            pass
    db.execute("CREATE INDEX IF NOT EXISTS idx_sessions_refresh ON sessions(refresh_token_hash)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_sessions_family ON sessions(session_id)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_memberships_user ON tenant_memberships(user_id)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_memberships_tenant ON tenant_memberships(tenant_id)")

    db.execute(
        """
        CREATE TABLE IF NOT EXISTS review_sessions (
            session_id TEXT PRIMARY KEY,
            tenant_id TEXT NOT NULL,
            traffic_source TEXT NOT NULL DEFAULT 'customer',
            table_number TEXT DEFAULT '',
            dining_type TEXT DEFAULT '',
            created_at REAL NOT NULL,
            expires_at REAL NOT NULL
        )
        """
    )
    db.execute("CREATE INDEX IF NOT EXISTS idx_review_sessions_tenant_created ON review_sessions(tenant_id, created_at DESC)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_review_sessions_expiry ON review_sessions(expires_at)")

    db.execute(
        """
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
        """
    )
    db.execute(
        """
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
        """
    )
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
        "ALTER TABLE tenants ADD COLUMN contact_phone TEXT DEFAULT ''",
        "ALTER TABLE tenants ADD COLUMN contact_email TEXT DEFAULT ''",
        "ALTER TABLE users ADD COLUMN is_platform_admin INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE users ADD COLUMN account_activated_at REAL DEFAULT NULL",
        "ALTER TABLE users ADD COLUMN password_changed_at REAL DEFAULT NULL",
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

    db.execute(
        """
        CREATE TABLE IF NOT EXISTS subscriptions (
            id TEXT PRIMARY KEY,
            tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            plan_code TEXT NOT NULL DEFAULT 'starter',
            billing_cycle TEXT NOT NULL DEFAULT '12_months',
            entitlements_json TEXT NOT NULL DEFAULT '["review_manager"]',
            status TEXT NOT NULL DEFAULT 'active',
            payment_status TEXT NOT NULL DEFAULT 'paid',
            activated_at REAL NOT NULL,
            expires_at REAL NOT NULL,
            renewal_due_at REAL NOT NULL,
            duration_days INTEGER DEFAULT NULL,
            currency TEXT DEFAULT 'INR',
            base_price REAL DEFAULT NULL,
            discount_amount REAL DEFAULT 0,
            final_amount REAL DEFAULT NULL,
            payment_reference TEXT DEFAULT '',
            receipt_number TEXT DEFAULT '',
            payment_date REAL DEFAULT NULL,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
        """
    )
    db.execute("CREATE INDEX IF NOT EXISTS idx_subscriptions_tenant_status ON subscriptions(tenant_id, status, expires_at)")
    for stmt in (
        "ALTER TABLE subscriptions ADD COLUMN currency TEXT DEFAULT 'INR'",
        "ALTER TABLE subscriptions ADD COLUMN base_price REAL DEFAULT NULL",
        "ALTER TABLE subscriptions ADD COLUMN discount_amount REAL DEFAULT 0",
        "ALTER TABLE subscriptions ADD COLUMN final_amount REAL DEFAULT NULL",
        "ALTER TABLE subscriptions ADD COLUMN payment_reference TEXT DEFAULT ''",
        "ALTER TABLE subscriptions ADD COLUMN receipt_number TEXT DEFAULT ''",
        "ALTER TABLE subscriptions ADD COLUMN payment_date REAL DEFAULT NULL",
        "ALTER TABLE subscriptions ADD COLUMN payment_provider TEXT DEFAULT 'manual'",
        "ALTER TABLE subscriptions ADD COLUMN payment_mode TEXT DEFAULT 'live'",
        "ALTER TABLE subscriptions ADD COLUMN razorpay_order_id TEXT DEFAULT ''",
        "ALTER TABLE subscriptions ADD COLUMN razorpay_payment_id TEXT DEFAULT ''",
    ):
        try:
            db.execute(stmt)
        except sqlite3.OperationalError:
            pass

    db.execute(
        """
        CREATE TABLE IF NOT EXISTS payment_orders (
            id TEXT PRIMARY KEY,
            idempotency_key TEXT UNIQUE NOT NULL,
            tenant_id TEXT DEFAULT NULL,
            owner_email TEXT NOT NULL,
            owner_name TEXT DEFAULT '',
            business_name TEXT DEFAULT '',
            requested_slug TEXT DEFAULT '',
            category TEXT DEFAULT '',
            plan_code TEXT NOT NULL,
            billing_cycle TEXT NOT NULL DEFAULT '12_months',
            entitlements_json TEXT NOT NULL,
            expected_amount_paise INTEGER NOT NULL,
            currency TEXT NOT NULL DEFAULT 'INR',
            receipt_ref TEXT NOT NULL,
            razorpay_order_id TEXT UNIQUE NOT NULL,
            razorpay_payment_id TEXT DEFAULT '',
            payment_mode TEXT NOT NULL DEFAULT 'test',
            status TEXT NOT NULL DEFAULT 'created',
            provisioning_status TEXT NOT NULL DEFAULT 'pending',
            provisioning_error TEXT DEFAULT '',
            subscription_id TEXT DEFAULT '',
            failure_reason TEXT DEFAULT '',
            checkout_token_hash TEXT DEFAULT '',
            checkout_token_expires_at REAL DEFAULT NULL,
            refunded_amount_paise INTEGER DEFAULT 0,
            slug_reserved_until REAL DEFAULT NULL,
            private_grant_id TEXT DEFAULT NULL,
            paid_at REAL DEFAULT NULL,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
        """
    )
    for stmt in (
        "ALTER TABLE payment_orders ADD COLUMN checkout_token_hash TEXT DEFAULT ''",
        "ALTER TABLE payment_orders ADD COLUMN checkout_token_expires_at REAL DEFAULT NULL",
        "ALTER TABLE payment_orders ADD COLUMN refunded_amount_paise INTEGER DEFAULT 0",
        "ALTER TABLE payment_orders ADD COLUMN slug_reserved_until REAL DEFAULT NULL",
        "ALTER TABLE payment_orders ADD COLUMN private_grant_id TEXT DEFAULT NULL",
    ):
        try:
            db.execute(stmt)
        except sqlite3.OperationalError:
            pass
    db.execute("CREATE INDEX IF NOT EXISTS idx_payment_orders_tenant ON payment_orders(tenant_id, created_at DESC)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_payment_orders_status ON payment_orders(status, provisioning_status)")
    db.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_payment_orders_rzp_pid ON payment_orders(razorpay_payment_id) WHERE razorpay_payment_id != ''"
    )
    db.execute(
        "CREATE INDEX IF NOT EXISTS idx_payment_orders_reserved_slug ON payment_orders(requested_slug, status, slug_reserved_until)"
    )

    db.execute(
        """
        CREATE TABLE IF NOT EXISTS checkout_email_verifications (
            id TEXT PRIMARY KEY,
            email TEXT NOT NULL,
            otp_hash TEXT NOT NULL,
            verification_token_hash TEXT DEFAULT '',
            attempts INTEGER NOT NULL DEFAULT 0,
            verified_at REAL DEFAULT NULL,
            expires_at REAL NOT NULL,
            consumed_at REAL DEFAULT NULL,
            created_at REAL NOT NULL
        )
        """
    )
    db.execute("CREATE INDEX IF NOT EXISTS idx_checkout_email_verif_email ON checkout_email_verifications(email, expires_at)")

    db.execute(
        """
        CREATE TABLE IF NOT EXISTS private_checkout_grants (
            id TEXT PRIMARY KEY,
            token_hash TEXT UNIQUE NOT NULL,
            issued_by_user_id TEXT NOT NULL,
            allowed_email TEXT NOT NULL,
            allowed_slug TEXT NOT NULL,
            allowed_plan_code TEXT NOT NULL,
            allowed_billing_cycle TEXT NOT NULL DEFAULT '12_months',
            max_orders INTEGER NOT NULL DEFAULT 1,
            orders_created INTEGER NOT NULL DEFAULT 0,
            expires_at REAL NOT NULL,
            revoked_at REAL DEFAULT NULL,
            created_at REAL NOT NULL
        )
        """
    )
    db.execute("CREATE INDEX IF NOT EXISTS idx_private_checkout_grants_exp ON private_checkout_grants(expires_at, revoked_at)")

    db.execute(
        """
        CREATE TABLE IF NOT EXISTS payment_webhook_events (
            id TEXT PRIMARY KEY,
            event_id TEXT UNIQUE NOT NULL,
            event_type TEXT NOT NULL,
            razorpay_order_id TEXT DEFAULT '',
            razorpay_payment_id TEXT DEFAULT '',
            payment_mode TEXT NOT NULL DEFAULT 'test',
            status TEXT NOT NULL DEFAULT 'processed',
            processed_at REAL NOT NULL
        )
        """
    )
    db.execute("CREATE INDEX IF NOT EXISTS idx_webhook_events_order ON payment_webhook_events(razorpay_order_id, processed_at DESC)")

    db.execute(
        """
        CREATE TABLE IF NOT EXISTS account_invitations (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            purpose TEXT NOT NULL,
            token_hash TEXT UNIQUE NOT NULL,
            target_email TEXT DEFAULT '',
            expires_at REAL NOT NULL,
            consumed_at REAL DEFAULT NULL,
            revoked_at REAL DEFAULT NULL,
            created_at REAL NOT NULL
        )
        """
    )
    db.execute("CREATE INDEX IF NOT EXISTS idx_invitations_user_tenant ON account_invitations(user_id, tenant_id, purpose)")

    db.execute(
        """
        CREATE TABLE IF NOT EXISTS email_outbox (
            id TEXT PRIMARY KEY,
            idempotency_key TEXT UNIQUE NOT NULL,
            tenant_id TEXT DEFAULT NULL,
            user_id TEXT DEFAULT NULL,
            recipient_email TEXT NOT NULL,
            template_type TEXT NOT NULL,
            subject TEXT NOT NULL,
            body_text TEXT NOT NULL,
            body_html TEXT NOT NULL,
            sensitive_redacted INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'pending',
            attempts INTEGER NOT NULL DEFAULT 0,
            last_error TEXT DEFAULT '',
            next_retry_at REAL DEFAULT NULL,
            expires_at REAL DEFAULT NULL,
            invitation_id TEXT DEFAULT NULL,
            sent_at REAL DEFAULT NULL,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
        """
    )
    db.execute("CREATE INDEX IF NOT EXISTS idx_email_outbox_status_retry ON email_outbox(status, next_retry_at)")
    for stmt in (
        "ALTER TABLE email_outbox ADD COLUMN expires_at REAL DEFAULT NULL",
        "ALTER TABLE email_outbox ADD COLUMN invitation_id TEXT DEFAULT NULL",
    ):
        try:
            db.execute(stmt)
        except sqlite3.OperationalError:
            pass

    db.execute(
        """
        CREATE TABLE IF NOT EXISTS email_suppressions (
            email TEXT PRIMARY KEY,
            reason TEXT NOT NULL,
            provider TEXT NOT NULL DEFAULT 'ses',
            event_reference TEXT DEFAULT '',
            suppressed_at REAL NOT NULL,
            removed_at REAL DEFAULT NULL,
            removed_by TEXT DEFAULT NULL,
            removal_reason TEXT DEFAULT '',
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        )
        """
    )
    db.execute("CREATE INDEX IF NOT EXISTS idx_email_suppressions_active ON email_suppressions(removed_at, email)")

    db.execute(
        """
        CREATE TABLE IF NOT EXISTS sns_webhook_events (
            message_id TEXT PRIMARY KEY,
            message_type TEXT NOT NULL,
            topic_arn TEXT NOT NULL,
            event_category TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'processed',
            processed_at REAL NOT NULL
        )
        """
    )
    db.execute("CREATE INDEX IF NOT EXISTS idx_sns_webhook_events_processed ON sns_webhook_events(processed_at DESC)")

    db.execute(
        """
        CREATE TABLE IF NOT EXISTS subscription_notifications (
            id TEXT PRIMARY KEY,
            subscription_id TEXT NOT NULL REFERENCES subscriptions(id) ON DELETE CASCADE,
            tenant_id TEXT NOT NULL,
            notification_type TEXT NOT NULL,
            idempotency_key TEXT UNIQUE NOT NULL,
            sent_at REAL NOT NULL,
            created_at REAL NOT NULL
        )
        """
    )

    db.execute(
        """
        CREATE TABLE IF NOT EXISTS client_security_audit (
            id TEXT PRIMARY KEY,
            tenant_id TEXT NOT NULL,
            user_id TEXT DEFAULT NULL,
            actor_user_id TEXT DEFAULT NULL,
            event_type TEXT NOT NULL,
            reason TEXT DEFAULT '',
            ip_address TEXT DEFAULT '',
            created_at REAL NOT NULL
        )
        """
    )
    db.execute("CREATE INDEX IF NOT EXISTS idx_client_sec_audit_tenant ON client_security_audit(tenant_id, created_at DESC)")

    count = db.execute("SELECT COUNT(*) FROM tenants").fetchone()[0]
    if count == 0:
        (seed_fn or seed_initial_tenants)(db)

    db.execute(
        """
        UPDATE analytics_events
        SET tenant_id = 'default_business'
        WHERE tenant_id IS NULL
          AND json_extract(payload, '$.metadata.business_id') IN ('default_business', 'nasta_ghar', 'nasta-ghar')
        """
    )
    db.execute(
        """
        UPDATE private_tickets
        SET tenant_id = 'default_business'
        WHERE tenant_id IS NULL
          AND json_extract(payload, '$.business_id') IN ('default_business', 'nasta_ghar', 'nasta-ghar')
        """
    )
    db.execute(
        """
        UPDATE analytics_events
        SET tenant_id = json_extract(payload, '$.metadata.business_id')
        WHERE tenant_id IS NULL
          AND json_extract(payload, '$.metadata.business_id') IN (SELECT id FROM tenants)
        """
    )
    db.execute(
        """
        UPDATE private_tickets
        SET tenant_id = json_extract(payload, '$.business_id')
        WHERE tenant_id IS NULL
          AND json_extract(payload, '$.business_id') IN (SELECT id FROM tenants)
        """
    )

    from backend.app.core.database.template_storage import init_template_schema, seed_default_templates

    init_template_schema(db)
    seed_default_templates(db)

    from backend.app.core.database.review_studio_storage import init_studio_schema, seed_studio_catalog

    init_studio_schema(db)
    seed_studio_catalog(db)

    from backend.app.core.database.review_content_storage import init_review_content_schema

    init_review_content_schema(db)


def validate_authoritative_schema(db: sqlite3.Connection, env: str, db_path: Path | str) -> None:
    """
    In staging, production, and unconfigured environments, perform strict read-only
    schema validation. Executes ZERO DDL statements and ZERO DML statements.
    """
    table_row = db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='review_sessions'"
    ).fetchone()
    if not table_row:
        raise RuntimeError(
            f"Database schema unmigrated: missing required table 'review_sessions'. "
            f"In environment '{env or 'unconfigured'}' runtime startup does not auto-create schema. "
            f"Run 'scripts/migrate_phase_a5_sessions.py --database {db_path}' before starting the application."
        )

    col_info = db.execute("PRAGMA table_info(review_sessions)").fetchall()
    existing_cols = {row[1] for row in col_info}
    pk_cols = [row[1] for row in col_info if row[5] > 0]
    expected_cols = {
        "session_id",
        "tenant_id",
        "traffic_source",
        "table_number",
        "dining_type",
        "created_at",
        "expires_at",
    }
    missing_cols = expected_cols - existing_cols
    unexpected_cols = existing_cols - expected_cols
    if missing_cols or unexpected_cols:
        raise RuntimeError(
            f"Incompatible 'review_sessions' table schema in environment '{env}': "
            f"expected columns {expected_cols}, got {existing_cols} "
            f"(missing: {missing_cols}, unexpected: {unexpected_cols}). "
            f"Run 'scripts/migrate_phase_a5_sessions.py --database {db_path}'."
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
            f"Run 'scripts/migrate_phase_a5_sessions.py --database {db_path}' before starting in '{env}' mode."
        )

    from backend.app.core.database.template_storage import validate_strict_template_schema

    validate_strict_template_schema(db, env, str(db_path))

    base_tables_contract = {
        "analytics_events": ({"event_id", "created_at", "payload", "tenant_id"}, ["event_id"]),
        "private_tickets": ({"ticket_id", "created_at", "payload", "tenant_id"}, ["ticket_id"]),
        "preview_analytics_events": (
            {"event_id", "created_at", "payload", "tenant_id", "traffic_source"},
            ["event_id"],
        ),
        "tenants": (
            {
                "id",
                "business_name",
                "status",
                "platform",
                "review_url",
                "branch",
                "category",
                "description",
                "topics_json",
                "primary_accent",
                "created_at",
                "updated_at",
                "domain",
                "slug",
                "entitlements_json",
            },
            ["id"],
        ),
        "users": (
            {"id", "email", "password_hash", "display_name", "is_active", "is_platform_admin", "created_at", "updated_at"},
            ["id"],
        ),
        "tenant_memberships": ({"id", "user_id", "tenant_id", "role", "created_at"}, ["id"]),
        "sessions": (
            {"token_hash", "user_id", "active_tenant_id", "created_at", "expires_at", "revoked_at", "ip_address", "user_agent"},
            ["token_hash"],
        ),
        "business_profiles": (
            {
                "tenant_id",
                "tagline",
                "phone_number",
                "website_url",
                "address",
                "map_url",
                "whatsapp_url",
                "instagram_url",
                "facebook_url",
                "youtube_url",
                "logo_path",
                "cover_image_path",
                "custom_links_json",
                "is_published",
                "show_review_button",
                "created_at",
                "updated_at",
                "display_name",
                "category",
                "opening_hours",
                "welcome_message",
                "email",
                "whatsapp_group_url",
                "background_preset",
                "overlay_opacity",
                "primary_accent",
                "branch_name",
                "description",
                "brand_accent",
                "timezone",
            },
            ["tenant_id"],
        ),
        "tenant_documents": (
            {
                "id",
                "tenant_id",
                "document_type",
                "display_name",
                "original_filename",
                "stored_filename",
                "file_size_bytes",
                "mime_type",
                "sha256_hash",
                "is_published",
                "created_at",
                "updated_at",
            },
            ["id"],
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
        if table_name == "tenants":
            optional_cols = {"slug", "deleted_at", "deleted_by", "previous_status", "contact_phone", "contact_email"}
            missing_t_cols = missing_t_cols - optional_cols
            unexpected_t_cols = unexpected_t_cols - optional_cols
        elif table_name == "users":
            user_optional = {"account_activated_at", "password_changed_at"}
            missing_t_cols = missing_t_cols - user_optional
            unexpected_t_cols = unexpected_t_cols - user_optional
        elif table_name == "business_profiles":
            bp_optional = {"linkedin_url", "card_studio_draft_json", "card_studio_published_json"}
            missing_t_cols = missing_t_cols - bp_optional
            unexpected_t_cols = unexpected_t_cols - bp_optional
        elif table_name == "sessions":
            sessions_optional = {
                "session_id",
                "session_scope",
                "last_activity_at",
                "absolute_expires_at",
                "refresh_token_hash",
                "revocation_reason",
            }
            missing_t_cols = missing_t_cols - sessions_optional
            unexpected_t_cols = unexpected_t_cols - sessions_optional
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
