"""
VRAJA AI — Tenant Slug Database Migration & Audited Backfill Engine.

Adds dedicated DNS-compliant `slug` column to `tenants` table without modifying
immutable primary key `id` values.

Guarantees:
1. Zero renaming of existing tenant IDs.
2. Zero automatic tenant merging.
3. Strict RFC 1123 format validation: ^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$
4. Unique index enforcement (ix_tenants_slug).
5. Only verified audited slugs are backfilled; legacy/unverified tenants remain NULL.
6. Reversible rollback with zero data loss.
"""

import sys
import sqlite3
import argparse
import re
from pathlib import Path
from typing import Dict, Optional, Tuple, Any

# RFC 1123 Hostname / Subdomain Regex
SLUG_REGEX = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")

RESERVED_SUBDOMAINS = {
    "app", "admin", "api", "auth", "ops", "ops-qr", "qr", "www", "mail",
    "status", "docs", "cdn", "static", "staging", "dev", "test", "localhost",
}

# Audited verified slug mapping for existing database records
AUDITED_TENANT_SLUGS: Dict[str, str] = {
    "default_business": "nastaghar",
    "artisan_coffee": "artisan-coffee",
    "cuore_bistro": "cuore-bistro",
    "test_cafe": "test-cafe",
    "vraja_cafe": "vraja-cafe",
    "restaurant_demo": "saffron-spice",
    "gym_demo": "pulse-fitness",
    "service_demo": "apex-legal",
    "test_clinic": "city-health",
    "audit_hotel_test": "grand-horizon",
    "audit_unclassified_test": "galaxy-explorers",
    "audit_clinic_test": "apex-health",
    "audit_med_care": "medcare-dental",
}


def validate_tenant_slug(slug: str) -> str:
    """Validates that a slug strictly complies with RFC 1123 and is not a reserved system subdomain."""
    if not slug or not isinstance(slug, str):
        raise ValueError("Tenant slug must be a non-empty string.")
    clean = slug.strip().lower()
    if len(clean) > 63:
        raise ValueError(f"Tenant slug '{clean}' exceeds maximum length of 63 characters.")
    if not SLUG_REGEX.match(clean):
        raise ValueError(
            f"Invalid tenant slug '{clean}'. Must be 1-63 lowercase alphanumeric characters or hyphens, "
            f"and cannot start or end with a hyphen (RFC 1123 compliant)."
        )
    if clean in RESERVED_SUBDOMAINS:
        raise ValueError(f"Tenant slug '{clean}' is a reserved system subdomain.")
    return clean


def apply_slug_schema_migration(db: sqlite3.Connection) -> Dict[str, Any]:
    """Adds the dedicated slug column and unique index to the tenants table idempotently."""
    cursor = db.cursor()
    cursor.execute("PRAGMA table_info(tenants)")
    cols = [r[1] for r in cursor.fetchall()]

    if "slug" not in cols:
        cursor.execute("ALTER TABLE tenants ADD COLUMN slug VARCHAR(63) DEFAULT NULL")

    cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_tenants_slug ON tenants (slug)")
    db.commit()
    return {"success": True, "message": "Applied slug schema migration"}


def backfill_verified_tenant_slugs(db: sqlite3.Connection) -> Dict[str, str]:
    """
    Backfills slugs ONLY for verified audited tenants.
    Enforces uniqueness, format validation, and preserves existing tenant IDs.
    Leaves unverified audit tenants with slug = NULL.
    """
    cursor = db.cursor()
    applied: Dict[str, str] = {}

    for tenant_id, raw_slug in AUDITED_TENANT_SLUGS.items():
        validated_slug = validate_tenant_slug(raw_slug)

        # Check tenant existence
        cursor.execute("SELECT id, business_name, slug FROM tenants WHERE id = ?", (tenant_id,))
        row = cursor.fetchone()
        if not row:
            continue

        existing_slug = row[2]
        if existing_slug == validated_slug:
            applied[tenant_id] = validated_slug
            continue

        # Check collision with other tenants
        cursor.execute("SELECT id FROM tenants WHERE slug = ? AND id != ?", (validated_slug, tenant_id))
        collision = cursor.fetchone()
        if collision:
            raise RuntimeError(
                f"Slug collision: Verified slug '{validated_slug}' for tenant '{tenant_id}' "
                f"is already claimed by tenant '{collision[0]}'."
            )

        cursor.execute("UPDATE tenants SET slug = ? WHERE id = ?", (validated_slug, tenant_id))
        applied[tenant_id] = validated_slug

    db.commit()
    return applied


def rollback_slug_migration(db: sqlite3.Connection) -> Dict[str, Any]:
    """Safely drops the index and column (or clears slugs) without corrupting existing records."""
    cursor = db.cursor()
    cursor.execute("DROP INDEX IF EXISTS ix_tenants_slug")

    cursor.execute("PRAGMA table_info(tenants)")
    cols = [r[1] for r in cursor.fetchall()]

    if "slug" in cols:
        try:
            cursor.execute("ALTER TABLE tenants DROP COLUMN slug")
        except sqlite3.OperationalError:
            # Fallback for SQLite versions that do not support ALTER TABLE DROP COLUMN
            cursor.execute("UPDATE tenants SET slug = NULL")

    db.commit()
    return {"success": True, "message": "Rolled back slug migration safely"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Tenant Slug Migration & Backfill Tool")
    parser.add_argument("--database", type=str, required=True, help="Path to SQLite database")
    parser.add_argument("--apply", action="store_true", help="Apply migration and backfill verified slugs")
    parser.add_argument("--rollback", action="store_true", help="Rollback slug column and index")
    parser.add_argument("--audit", action="store_true", help="Audit existing tenant records")

    args = parser.parse_args()
    db_path = Path(args.database).expanduser().resolve()
    if not db_path.exists():
        print(f"Error: Database file not found at {db_path}", file=sys.stderr)
        sys.exit(1)

    from backend.app.core.database.connection import create_sqlite_connection

    conn = create_sqlite_connection(db_path)
    try:
        if args.audit:
            cur = conn.cursor()
            cur.execute("SELECT id, business_name, status, domain FROM tenants ORDER BY id")
            print(f"=== Tenant Audit for {db_path.name} ===")
            for r in cur.fetchall():
                print(f"ID: {r[0]:<25} | Name: {r[1]:<30} | Status: {r[2]:<8} | Domain: {r[3]}")
        elif args.apply:
            print(f"Applying slug migration to {db_path}...")
            apply_slug_schema_migration(conn)
            applied = backfill_verified_tenant_slugs(conn)
            print(f"Successfully migrated schema and backfilled {len(applied)} verified tenant slugs.")
        elif args.rollback:
            print(f"Rolling back slug migration on {db_path}...")
            rollback_slug_migration(conn)
            print("Successfully rolled back slug migration.")
        else:
            parser.print_help()
    finally:
        conn.close()
