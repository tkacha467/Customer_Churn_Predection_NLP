"""Idempotent migration for email suppression list and SNS webhook replay-protection tables."""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def migrate_email_protection(db_path: str) -> dict[str, list[str]]:
    """Create email_suppressions and sns_webhook_events tables and indexes idempotently."""
    path = Path(db_path)
    if not path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    applied: list[str] = []
    conn = sqlite3.connect(str(path), timeout=30.0)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("BEGIN IMMEDIATE")

        existing_tables = {
            row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }

        conn.execute(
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
        if "email_suppressions" not in existing_tables:
            applied.append("email_suppressions")

        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_email_suppressions_active ON email_suppressions(removed_at, email)"
        )

        conn.execute(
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
        if "sns_webhook_events" not in existing_tables:
            applied.append("sns_webhook_events")

        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_sns_webhook_events_processed ON sns_webhook_events(processed_at DESC)"
        )

        conn.commit()
        return {"applied": applied}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply idempotent email protection schema migration.")
    parser.add_argument("--db-path", required=True, help="Path to target SQLite database")
    args = parser.parse_args()
    result = migrate_email_protection(args.db_path)
    print(f"Email protection migration completed cleanly: {result}")


if __name__ == "__main__":
    main()
