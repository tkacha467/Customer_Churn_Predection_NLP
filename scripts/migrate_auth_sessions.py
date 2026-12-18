"""
Idempotent database migration script for VAJRA Auth & Session Management Upgrade.

Adds session lifecycle columns to `sessions` and revokes legacy pre-upgrade sessions
while preserving all business, tenant, user, analytics, and ticket data.

Usage:
    .venv/bin/python scripts/migrate_auth_sessions.py --database ./data/nasta-ghar/reviews.sqlite3 [--dry-run]
"""

from __future__ import annotations

import argparse
import sqlite3
import time
from pathlib import Path

REQUIRED_SESSION_COLUMNS = (
    ("session_id", "TEXT DEFAULT ''"),
    ("session_scope", "TEXT DEFAULT 'owner'"),
    ("last_activity_at", "REAL DEFAULT NULL"),
    ("absolute_expires_at", "REAL DEFAULT NULL"),
    ("refresh_token_hash", "TEXT DEFAULT ''"),
    ("revocation_reason", "TEXT DEFAULT ''"),
)


def migrate_database(db_path: Path, *, dry_run: bool = False) -> dict:
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        cols = {row[1] for row in conn.execute("PRAGMA table_info(sessions)").fetchall()}
        added_columns = []
        for col_name, col_def in REQUIRED_SESSION_COLUMNS:
            if col_name not in cols:
                added_columns.append(col_name)
                if not dry_run:
                    conn.execute(f"ALTER TABLE sessions ADD COLUMN {col_name} {col_def}")

        if not dry_run:
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_expiry ON sessions(expires_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_refresh ON sessions(refresh_token_hash)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sessions_family ON sessions(session_id)")

        if "session_id" in cols and "last_activity_at" in cols and "absolute_expires_at" in cols:
            legacy_count = conn.execute(
                """
                SELECT COUNT(*) FROM sessions
                WHERE revoked_at IS NULL
                  AND (session_id IS NULL OR session_id = '' OR last_activity_at IS NULL OR absolute_expires_at IS NULL)
                """
            ).fetchone()[0]
        else:
            legacy_count = conn.execute(
                "SELECT COUNT(*) FROM sessions WHERE revoked_at IS NULL"
            ).fetchone()[0]

        revoked_count = 0
        if not dry_run and legacy_count > 0:
            now = time.time()
            cur = conn.execute(
                """
                UPDATE sessions
                SET revoked_at = ?, revocation_reason = 'legacy_session_migration'
                WHERE revoked_at IS NULL
                  AND (session_id IS NULL OR session_id = '' OR last_activity_at IS NULL OR absolute_expires_at IS NULL)
                """,
                (now,),
            )
            revoked_count = cur.rowcount

        if not dry_run:
            conn.commit()

        return {
            "database": str(db_path),
            "dry_run": dry_run,
            "added_columns": added_columns,
            "legacy_sessions_found": legacy_count,
            "legacy_sessions_revoked": revoked_count,
        }
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Migrate VAJRA sessions schema and revoke legacy sessions.")
    parser.add_argument("--database", required=True, help="Path to SQLite database file")
    parser.add_argument("--dry-run", action="store_true", help="Inspect without modifying database")
    args = parser.parse_args()
    result = migrate_database(Path(args.database), dry_run=args.dry_run)
    print(result)


if __name__ == "__main__":
    main()
