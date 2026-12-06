#!/usr/bin/env python3
"""
VAJRA AI — Tenant Entitlement Audit & Unified Portal Migration Utility

Idempotently inspects all tenant records, entitlement flags, canonical
business_profiles rows, and product usage evidence (analytics_events,
tenant_documents) before migrating to the Unified Client Portal architecture.

Safety guarantees:
1. Defaults to --dry-run (strictly read-only).
2. Never blindly auto-grants both products to ambiguous or malformed tenants.
3. Never overwrites existing appearance fields or existing entitlements unless
   explicitly instructed via --resolve.
4. Creates an online SQLite WAL hot backup before applying any write changes.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import sqlite3
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

ALLOWED_ENTITLEMENTS = ("review_manager", "digital_card")


def _parse_entitlements(raw: Optional[str]) -> tuple[List[str], Optional[str]]:
    if raw is None or not str(raw).strip():
        return [], "missing_or_empty"
    try:
        parsed = json.loads(raw)
    except Exception:
        return [], "invalid_json"
    if not isinstance(parsed, list):
        return [], "non_list_json"
    cleaned: List[str] = []
    unknown: List[str] = []
    for item in parsed:
        norm = str(item).strip().lower()
        if norm in ALLOWED_ENTITLEMENTS:
            if norm not in cleaned:
                cleaned.append(norm)
        elif norm:
            unknown.append(norm)
    if unknown:
        return cleaned, f"unknown_entitlements:{','.join(unknown)}"
    if not cleaned:
        return [], "empty_entitlements_list"
    return cleaned, None


def audit_database(db_path: Path) -> Dict[str, Any]:
    """Performs a read-only audit of tenants, entitlements, profiles, and usage."""
    if not db_path.exists():
        raise FileNotFoundError(f"SQLite database not found: {db_path}")

    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        tenants = con.execute(
            "SELECT id, business_name, status, branch, category, description, review_url, primary_accent, entitlements_json FROM tenants ORDER BY id"
        ).fetchall()

        report: Dict[str, Any] = {
            "database": str(db_path),
            "total_tenants": len(tenants),
            "counts": {
                "both_products": 0,
                "review_manager_only": 0,
                "digital_card_only": 0,
                "ambiguous_or_empty": 0,
                "missing_business_profile": 0,
            },
            "ambiguous_records": [],
            "missing_profile_tenants": [],
            "tenants": [],
        }

        for row in tenants:
            tid = row["id"]
            ents, err_reason = _parse_entitlements(row["entitlements_json"])
            bp = con.execute(
                "SELECT tenant_id, is_published, background_preset, primary_accent, brand_accent FROM business_profiles WHERE tenant_id = ?",
                (tid,),
            ).fetchone()
            docs_count = con.execute(
                "SELECT COUNT(*) FROM tenant_documents WHERE tenant_id = ?", (tid,)
            ).fetchone()[0]
            analytics_count = con.execute(
                "SELECT COUNT(*) FROM analytics_events WHERE tenant_id = ?", (tid,)
            ).fetchone()[0]

            has_a = "review_manager" in ents
            has_b = "digital_card" in ents

            if err_reason:
                report["counts"]["ambiguous_or_empty"] += 1
                report["ambiguous_records"].append(
                    {
                        "tenant_id": tid,
                        "business_name": row["business_name"],
                        "reason": err_reason,
                        "raw_entitlements": row["entitlements_json"],
                        "evidence": {
                            "has_review_url": bool((row["review_url"] or "").strip()),
                            "analytics_events": analytics_count,
                            "card_published": bool(bp and bp["is_published"]),
                            "documents_count": docs_count,
                        },
                    }
                )
            elif has_a and has_b:
                report["counts"]["both_products"] += 1
            elif has_a:
                report["counts"]["review_manager_only"] += 1
            elif has_b:
                report["counts"]["digital_card_only"] += 1

            if bp is None:
                report["counts"]["missing_business_profile"] += 1
                report["missing_profile_tenants"].append(tid)

            report["tenants"].append(
                {
                    "tenant_id": tid,
                    "business_name": row["business_name"],
                    "status": row["status"],
                    "entitlements": ents,
                    "entitlement_issue": err_reason,
                    "has_business_profile": bp is not None,
                    "analytics_events": analytics_count,
                    "documents_count": docs_count,
                }
            )

        return report
    finally:
        con.close()


def _next_unique_backup_path(target_backup_dir: Path, db_stem: str) -> Path:
    """Builds a collision-resistant microsecond UTC backup path that never overwrites an existing file."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    candidate = target_backup_dir / f"{db_stem}.pre_unified_backup_{ts}.sqlite3"
    if not candidate.exists():
        return candidate

    for idx in range(1, 1000):
        seq_candidate = target_backup_dir / f"{db_stem}.pre_unified_backup_{ts}_{idx:03d}.sqlite3"
        if not seq_candidate.exists():
            return seq_candidate

    while True:
        rand_candidate = target_backup_dir / f"{db_stem}.pre_unified_backup_{ts}_{uuid.uuid4().hex[:8]}.sqlite3"
        if not rand_candidate.exists():
            return rand_candidate


def apply_safe_migration(
    db_path: Path,
    backup_dir: Optional[Path] = None,
    backfill_missing_profiles: bool = True,
    explicit_resolutions: Optional[Dict[str, List[str]]] = None,
) -> Dict[str, Any]:
    """
    Applies safe, idempotent migration updates inside an atomic transaction
    after creating an online SQLite WAL hot-backup snapshot.
    Never guesses missing entitlements; applies only explicit_resolutions.
    """
    if not db_path.exists():
        raise FileNotFoundError(f"SQLite database not found: {db_path}")

    target_backup_dir = backup_dir or db_path.parent
    target_backup_dir.mkdir(parents=True, exist_ok=True)
    backup_path = _next_unique_backup_path(target_backup_dir, db_path.stem)

    src_con = sqlite3.connect(str(db_path))
    bak_con = sqlite3.connect(str(backup_path))
    try:
        src_con.backup(bak_con)
    finally:
        bak_con.close()
        src_con.close()

    applied = {
        "backup_path": str(backup_path),
        "created_profiles": [],
        "updated_entitlements": [],
    }

    now = time.time()
    con = sqlite3.connect(str(db_path))
    con.row_factory = sqlite3.Row
    try:
        with con:
            if backfill_missing_profiles:
                missing_rows = con.execute(
                    """
                    SELECT t.id, t.business_name, t.category, t.branch, t.description
                    FROM tenants t
                    LEFT JOIN business_profiles bp ON bp.tenant_id = t.id
                    WHERE bp.tenant_id IS NULL
                    """
                ).fetchall()
                for row in missing_rows:
                    con.execute(
                        """
                        INSERT INTO business_profiles (
                            tenant_id, display_name, category, branch_name, description,
                            is_published, show_review_button, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, 0, 1, ?, ?)
                        """,
                        (
                            row["id"],
                            row["business_name"] or "",
                            row["category"] or "",
                            row["branch"] or "",
                            row["description"] or "",
                            now,
                            now,
                        ),
                    )
                    applied["created_profiles"].append(row["id"])

            if explicit_resolutions:
                for tid, ents in explicit_resolutions.items():
                    clean_ents = [e for e in ents if e in ALLOWED_ENTITLEMENTS]
                    if not clean_ents:
                        raise ValueError(f"No valid entitlements supplied for resolution of '{tid}'.")
                    cur = con.execute(
                        "UPDATE tenants SET entitlements_json = ?, updated_at = ? WHERE id = ?",
                        (json.dumps(clean_ents), now, tid),
                    )
                    if cur.rowcount > 0:
                        applied["updated_entitlements"].append({"tenant_id": tid, "entitlements": clean_ents})
    finally:
        con.close()

    return applied


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit and safely migrate VAJRA AI tenants for the Unified Client Portal."
    )
    parser.add_argument(
        "--db",
        default="Project_Files/Data/nasta-ghar/reviews.sqlite3",
        help="Path to SQLite database (default: Project_Files/Data/nasta-ghar/reviews.sqlite3)",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply safe profile backfill / explicit resolutions (defaults to read-only --dry-run).",
    )
    parser.add_argument(
        "--backup-dir",
        default=None,
        help="Directory for pre-migration SQLite online backup when --apply is set.",
    )
    parser.add_argument(
        "--resolve",
        action="append",
        default=[],
        help="Explicit entitlement mapping for ambiguous tenants: tenant_id=review_manager,digital_card",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON output.",
    )
    args = parser.parse_args(argv)

    db_path = Path(args.db)
    report = audit_database(db_path)

    resolutions: Dict[str, List[str]] = {}
    for item in args.resolve:
        if "=" not in item:
            print(f"[ERROR] Invalid --resolve format '{item}'. Use tenant_id=entitlement1,entitlement2", file=sys.stderr)
            return 2
        tid, raw_ents = item.split("=", 1)
        resolutions[tid.strip()] = [x.strip().lower() for x in raw_ents.split(",") if x.strip()]

    result: Dict[str, Any] = {"mode": "apply" if args.apply else "dry-run", "audit": report}

    if args.apply:
        result["migration"] = apply_safe_migration(
            db_path=db_path,
            backup_dir=Path(args.backup_dir) if args.backup_dir else None,
            backfill_missing_profiles=True,
            explicit_resolutions=resolutions or None,
        )

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        c = report["counts"]
        print(f"Database: {report['database']} ({report['total_tenants']} tenants)")
        print(f"  Both products       : {c['both_products']}")
        print(f"  Review Manager only : {c['review_manager_only']}")
        print(f"  Digital Card only   : {c['digital_card_only']}")
        print(f"  Ambiguous / empty   : {c['ambiguous_or_empty']}")
        print(f"  Missing profiles    : {c['missing_business_profile']}")
        if report["ambiguous_records"]:
            print("Flagged ambiguous tenants (manual review required; NOT auto-granted):")
            for rec in report["ambiguous_records"]:
                print(f"  - {rec['tenant_id']}: {rec['reason']} ({rec['evidence']})")
        if args.apply:
            mig = result["migration"]
            print(f"Hot backup created : {mig['backup_path']}")
            print(f"Backfilled profiles: {len(mig['created_profiles'])} {mig['created_profiles']}")
            print(f"Updated entitlements: {mig['updated_entitlements']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
