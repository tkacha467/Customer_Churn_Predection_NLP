#!/usr/bin/env python3
"""Idempotent migration for VAJRA client onboarding, subscriptions, activation, and email outbox tables."""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.app.core.database.schema import init_dev_test_db


def migrate(db_path: str) -> None:
    path = Path(db_path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"Database not found: {path}")
    conn = sqlite3.connect(str(path))
    conn.execute("PRAGMA journal_mode=WAL")
    init_dev_test_db(conn)
    conn.commit()
    chk = conn.execute("PRAGMA integrity_check").fetchone()
    conn.close()
    print(f"Migrated {path} (integrity={chk[0] if chk else 'unknown'})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", default=os.getenv("REVIEW_DB_PATH", "data/nasta-ghar/reviews.sqlite3"))
    args = parser.parse_args()
    migrate(args.database)
