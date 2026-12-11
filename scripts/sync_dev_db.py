"""
Team Development Database Snapshot & Sync Tool (VAJRA AI).

Solves SQLite sync across teammates when `*.sqlite3` is gitignored:
  - `python scripts/sync_dev_db.py export`
      Snapshots tenants, dev accounts, business profiles (Product B),
      Template Studio configs (Product A), and business configurations into
      git-tracked `backend/app/core/database/team_dev_seed.json`.
  - `python scripts/sync_dev_db.py apply [--force] [--exact]`
      Idempotently applies `team_dev_seed.json` to the local development SQLite
      database whenever `seed_revision` changes (or when `--force` is passed).
      Safe-guarded to run ONLY in development environments (never staging/prod).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SEED_PATH = REPO_ROOT / "backend" / "app" / "core" / "database" / "team_dev_seed.json"
REVISION_MARKER_PATH = REPO_ROOT / ".vajra_runtime" / "applied_team_seed.txt"

# Tables included in the shared team snapshot (order respects FK dependencies)
SYNC_TABLES: List[Dict[str, Any]] = [
    {"name": "tenants", "pk": ["id"]},
    {"name": "users", "pk": ["id"]},
    {"name": "tenant_memberships", "pk": ["id"]},
    {"name": "business_profiles", "pk": ["tenant_id"]},
    {"name": "business_configurations", "pk": ["business_id"]},
    {"name": "review_ui_studios", "pk": ["business_id"]},
    {"name": "review_content_aspects", "pk": ["id"]},
    {"name": "review_content_items", "pk": ["id"]},
]


def _assert_dev_environment() -> None:
    env = (os.getenv("ENVIRONMENT") or "development").strip().lower()
    if env in ("staging", "stage", "production", "prod"):
        raise RuntimeError(
            f"Refusing to run sync_dev_db in '{env}' environment. Development/local only."
        )


def _get_table_columns(db: sqlite3.Connection, table_name: str) -> List[str]:
    exists = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone()
    if not exists:
        return []
    return [row[1] for row in db.execute(f"PRAGMA table_info({table_name})").fetchall()]


def _compute_payload_hash(tables_data: Dict[str, List[Dict[str, Any]]]) -> str:
    canonical = json.dumps(tables_data, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]


def _resolve_db_path(explicit_db: str | None) -> Path:
    from backend.app.core.database.database_config import DatabaseConfig

    if explicit_db:
        return Path(explicit_db).expanduser().resolve()
    cfg = DatabaseConfig.resolve(None)
    return cfg.db_path


def export_seed(db_path: Path | None = None, seed_path: Path = SEED_PATH) -> Dict[str, Any]:
    """Export current local development database configuration tables to team_dev_seed.json."""
    _assert_dev_environment()
    os.environ.setdefault("ENVIRONMENT", "development")

    from backend.app.core.database.storage import ReviewStore

    store = ReviewStore(database_path=str(db_path) if db_path else None)
    resolved_path = store.path

    tables_data: Dict[str, List[Dict[str, Any]]] = {}
    with sqlite3.connect(str(resolved_path)) as db:
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except sqlite3.DatabaseError:
            pass

        for spec in SYNC_TABLES:
            tname = spec["name"]
            cols = _get_table_columns(db, tname)
            if not cols:
                tables_data[tname] = []
                continue
            order_col = spec["pk"][0]
            rows = db.execute(f"SELECT * FROM {tname} ORDER BY {order_col} ASC").fetchall()
            tables_data[tname] = [dict(r) for r in rows]

    payload_hash = _compute_payload_hash(tables_data)

    # Preserve existing revision string if payload content did not change
    if seed_path.exists():
        try:
            prev = json.loads(seed_path.read_text(encoding="utf-8"))
            if _compute_payload_hash(prev.get("tables") or {}) == payload_hash and prev.get("seed_revision"):
                return prev
        except Exception:
            pass

    revision = f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{payload_hash}"
    snapshot = {
        "schema_version": 1,
        "seed_revision": revision,
        "payload_hash": payload_hash,
        "tables": tables_data,
    }
    seed_path.parent.mkdir(parents=True, exist_ok=True)
    seed_path.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return snapshot


def _upsert_rows(
    db: sqlite3.Connection,
    table_name: str,
    pk_cols: List[str],
    rows: List[Dict[str, Any]],
) -> int:
    existing_cols = set(_get_table_columns(db, table_name))
    if not existing_cols or not rows:
        return 0

    count = 0
    for row in rows:
        cols = [c for c in row.keys() if c in existing_cols]
        if not cols or not all(pk in cols for pk in pk_cols):
            continue
        placeholders = ", ".join("?" for _ in cols)
        col_list = ", ".join(cols)
        non_pk = [c for c in cols if c not in pk_cols]
        if non_pk:
            update_clause = ", ".join(f"{c} = excluded.{c}" for c in non_pk)
            sql = (
                f"INSERT INTO {table_name} ({col_list}) VALUES ({placeholders}) "
                f"ON CONFLICT({', '.join(pk_cols)}) DO UPDATE SET {update_clause}"
            )
        else:
            sql = f"INSERT OR IGNORE INTO {table_name} ({col_list}) VALUES ({placeholders})"
        db.execute(sql, tuple(row[c] for c in cols))
        count += 1
    return count


def apply_seed(
    db_path: Path | None = None,
    seed_path: Path = SEED_PATH,
    force: bool = False,
    exact: bool = False,
    marker_path: Path | None = None,
) -> Dict[str, Any]:
    """Apply team_dev_seed.json to the local development SQLite DB if revision changed or forced."""
    _assert_dev_environment()
    os.environ.setdefault("ENVIRONMENT", "development")

    if not seed_path.exists():
        return {"status": "skipped", "reason": f"Seed file not found at {seed_path}"}

    snapshot = json.loads(seed_path.read_text(encoding="utf-8"))
    seed_rev = str(snapshot.get("seed_revision") or "")
    tables_data = snapshot.get("tables") or {}

    resolved_db = _resolve_db_path(str(db_path) if db_path else None)
    db_missing = not resolved_db.exists() or resolved_db.stat().st_size == 0

    if marker_path is None:
        marker_path = REVISION_MARKER_PATH if db_path is None else resolved_db.with_suffix(".seed_rev")

    if not force and not exact and not db_missing and marker_path.exists():
        applied_rev = marker_path.read_text(encoding="utf-8").strip()
        if applied_rev == seed_rev:
            return {"status": "up_to_date", "seed_revision": seed_rev, "db_path": str(resolved_db)}

    from backend.app.core.database.storage import ReviewStore

    store = ReviewStore(database_path=str(resolved_db))
    applied_counts: Dict[str, int] = {}

    with store._transaction(immediate=True) as db:
        db.execute("PRAGMA foreign_keys = ON")

        if exact:
            # Prune non-seed rows in reverse dependency order before upsert
            for spec in reversed(SYNC_TABLES):
                tname = spec["name"]
                pk = spec["pk"][0]
                if not _get_table_columns(db, tname):
                    continue
                keep_ids = [r[pk] for r in tables_data.get(tname, []) if pk in r]
                if keep_ids:
                    qmarks = ", ".join("?" for _ in keep_ids)
                    db.execute(f"DELETE FROM {tname} WHERE {pk} NOT IN ({qmarks})", tuple(keep_ids))
                else:
                    db.execute(f"DELETE FROM {tname}")

        # Handle unique email / slug collisions cleanly before upsert
        for t in tables_data.get("tenants", []):
            if t.get("id") and t.get("slug"):
                db.execute("DELETE FROM tenants WHERE slug = ? AND id != ?", (t["slug"], t["id"]))
        for u in tables_data.get("users", []):
            if u.get("id") and u.get("email"):
                db.execute("DELETE FROM users WHERE email = ? AND id != ?", (u["email"], u["id"]))

        for spec in SYNC_TABLES:
            tname = spec["name"]
            applied_counts[tname] = _upsert_rows(db, tname, spec["pk"], tables_data.get(tname, []))

    marker_path.parent.mkdir(parents=True, exist_ok=True)
    marker_path.write_text(seed_rev + "\n", encoding="utf-8")

    return {
        "status": "applied",
        "seed_revision": seed_rev,
        "db_path": str(resolved_db),
        "counts": applied_counts,
        "exact": exact,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="VAJRA AI shared development DB snapshot tool")
    sub = parser.add_subparsers(dest="command", required=True)

    p_exp = sub.add_parser("export", help="Export local dev DB config tables to team_dev_seed.json")
    p_exp.add_argument("--database", default=None, help="Optional explicit SQLite path")

    p_app = sub.add_parser("apply", help="Apply team_dev_seed.json to local dev SQLite DB")
    p_app.add_argument("--database", default=None, help="Optional explicit SQLite path")
    p_app.add_argument("--force", action="store_true", help="Apply even if seed_revision matches marker")
    p_app.add_argument("--exact", action="store_true", help="Remove local rows not present in team_dev_seed.json")

    args = parser.parse_args()
    if args.command == "export":
        snap = export_seed(db_path=Path(args.database) if args.database else None)
        print(f"[sync_dev_db] Exported revision {snap['seed_revision']} -> {SEED_PATH}")
        return 0

    res = apply_seed(
        db_path=Path(args.database) if args.database else None,
        force=bool(args.force),
        exact=bool(args.exact),
    )
    print(f"[sync_dev_db] {res['status']} (revision={res.get('seed_revision')})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
