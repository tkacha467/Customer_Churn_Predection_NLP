#!/usr/bin/env python3
"""
Safe, Idempotent, and Reversible Database Migration for Product A Multi-Industry Review UI Studio.
Adds `studio_categories`, `studio_templates`, and `review_ui_studios` tables without modifying
existing tenant data or legacy template schema contracts.
"""
import argparse
import sqlite3
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.core.database.review_studio_storage import init_studio_schema, seed_studio_catalog
from backend.app.core.database.review_content_storage import init_review_content_schema

PROD_DB_PATH = REPO_ROOT / "Project_Files" / "Data" / "nasta-ghar" / "reviews.sqlite3"


def apply_review_studio_migration(db: sqlite3.Connection) -> None:
    init_studio_schema(db)
    seed_studio_catalog(db)
    init_review_content_schema(db)


def rollback_review_studio_migration(db: sqlite3.Connection) -> None:
    db.execute("DROP TABLE IF EXISTS business_review_content")
    db.execute("DROP TABLE IF EXISTS review_ui_studios")
    db.execute("DROP TABLE IF EXISTS studio_templates")
    db.execute("DROP TABLE IF EXISTS studio_categories")


def run_studio_migration(
    db_path: str,
    dry_run: bool = False,
    rollback: bool = False,
    confirm_production: bool = False,
) -> dict:
    target = Path(db_path).expanduser().resolve()
    if target == PROD_DB_PATH.resolve() and not dry_run and not confirm_production:
        raise PermissionError(
            f"PROTECTED PRODUCTION DATABASE DETECTED: {target}. Pass --confirm-production to migrate."
        )
    if not target.exists():
        raise FileNotFoundError(f"Database file not found: {target}")

    backup_path = None
    if not dry_run:
        backup_dir = target.parent / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup_path = backup_dir / f"{target.stem}.pre_studio_{int(time.time())}.bak"
        with sqlite3.connect(str(target), timeout=30) as src, sqlite3.connect(str(backup_path), timeout=30) as dst:
            src.backup(dst)
        with sqlite3.connect(str(backup_path), timeout=30) as chk:
            if chk.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise RuntimeError(f"Pre-migration backup integrity check failed: {backup_path}")

    conn = sqlite3.connect(str(target), timeout=30, isolation_level=None)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        if dry_run:
            conn.execute("BEGIN IMMEDIATE TRANSACTION")
            try:
                if rollback:
                    rollback_review_studio_migration(conn)
                else:
                    apply_review_studio_migration(conn)
            finally:
                conn.execute("ROLLBACK")
            return {"status": "success", "mode": "dry_run", "rollback": rollback, "file_modified": False}

        conn.execute("BEGIN IMMEDIATE TRANSACTION")
        try:
            if rollback:
                rollback_review_studio_migration(conn)
            else:
                apply_review_studio_migration(conn)
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise

        cats = conn.execute("SELECT count(*) FROM sqlite_master WHERE type='table' AND name='studio_categories'").fetchone()[0]
        cat_count = conn.execute("SELECT count(*) FROM studio_categories").fetchone()[0] if cats else 0
        tpl_count = conn.execute("SELECT count(*) FROM studio_templates").fetchone()[0] if cats else 0
        return {
            "status": "success",
            "mode": "rollback" if rollback else "apply",
            "backup_path": str(backup_path) if backup_path else None,
            "categories_count": cat_count,
            "templates_count": tpl_count,
        }
    finally:
        conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Migrate Product A Review UI Studio tables")
    parser.add_argument("--database", default=str(PROD_DB_PATH), help="Path to SQLite database")
    parser.add_argument("--dry-run", action="store_true", help="Validate without modifying DB")
    parser.add_argument("--rollback", action="store_true", help="Drop studio tables cleanly")
    parser.add_argument("--confirm-production", action="store_true", help="Allow migrating production DB")
    args = parser.parse_args()
    res = run_studio_migration(
        db_path=args.database,
        dry_run=args.dry_run,
        rollback=args.rollback,
        confirm_production=args.confirm_production,
    )
    print(res)
