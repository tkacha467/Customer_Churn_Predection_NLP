"""Safe, idempotent reconciliation script for tenants created before PR #11 deployment.

Usage:
    python Project_Files/Scripts/reconcile_legacy_tenants.py --database path/to/reviews.sqlite3 --dry-run
    python Project_Files/Scripts/reconcile_legacy_tenants.py --database path/to/reviews.sqlite3 --send-welcome --tenant <slug_or_id>

Guarantees:
- Never deletes, overwrites, or recreates any existing tenant or owner account.
- Never fabricates historical subscription or payment records.
- Never duplicates a welcome_onboarding email already present in email_outbox.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.app.core.auth.activation import create_invitation_in_tx  # noqa: E402
from backend.app.core.database.storage import ReviewStore  # noqa: E402
from backend.app.core.email_outbox import dispatch_outbox_item, enqueue_email  # noqa: E402
from backend.app.core.email_templates import render_activation_email  # noqa: E402


def find_legacy_tenants(store: ReviewStore, only_tenant: str | None = None):
    with store._connect() as db:
        rows = db.execute(
            """
            SELECT t.id, t.slug, t.business_name, t.status,
                   u.id AS owner_id, u.email AS owner_email, u.display_name AS owner_name,
                   u.account_activated_at,
                   (SELECT COUNT(*) FROM email_outbox eo
                    WHERE eo.tenant_id = t.id
                      AND eo.template_type IN ('welcome_onboarding', 'activation_invitation')) AS welcome_count
            FROM tenants t
            LEFT JOIN tenant_memberships m ON m.tenant_id = t.id AND m.role = 'owner'
            LEFT JOIN users u ON u.id = m.user_id AND u.is_active = 1
            WHERE t.status != 'removed'
            GROUP BY t.id
            ORDER BY t.created_at ASC
            """
        ).fetchall()
    results = []
    for r in rows:
        if only_tenant and only_tenant not in (r[0], r[1]):
            continue
        if r[8] == 0:
            results.append(
                {
                    "tenant_id": r[0],
                    "slug": r[1] or r[0],
                    "business_name": r[2],
                    "status": r[3],
                    "owner_id": r[4],
                    "owner_email": r[5],
                    "owner_name": r[6],
                    "activated": bool(r[7]),
                }
            )
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Reconcile pre-PR #11 tenants without duplicating emails.")
    parser.add_argument("--database", required=True, help="Path to SQLite database")
    parser.add_argument("--tenant", default=None, help="Optional single tenant ID or slug")
    parser.add_argument("--dry-run", action="store_true", help="Inspect only; make no database changes")
    parser.add_argument("--send-welcome", action="store_true", help="Enqueue missing activation invitations")
    args = parser.parse_args()

    store = ReviewStore(args.database)
    domain = (os.getenv("PRIMARY_PLATFORM_DOMAIN") or "vajra-tech.in").strip().lower()
    clean_domain = domain.replace("https://", "").replace("http://", "").rstrip("/")

    candidates = find_legacy_tenants(store, only_tenant=args.tenant)
    print(f"Found {len(candidates)} tenant(s) without prior welcome/activation email records:")
    for item in candidates:
        status_note = "no_owner" if not item["owner_email"] else ("activated" if item["activated"] else "pending_activation")
        print(f"  - {item['tenant_id']} ({item['business_name']}) status={item['status']} owner={status_note}")

    if args.dry_run or not args.send_welcome:
        print("Dry-run / preview complete. No database records or emails were modified.")
        return 0

    sent = 0
    for item in candidates:
        if not item["owner_id"] or not item["owner_email"]:
            continue
        if item["activated"]:
            print(f"  [SKIP] {item['tenant_id']}: owner account is already activated; existing access preserved.")
            continue
        with store._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            raw_tok = create_invitation_in_tx(db, user_id=item["owner_id"], tenant_id=item["tenant_id"], purpose="activation")
            subj, txt, htm = render_activation_email(
                owner_name=item["owner_name"] or item["owner_email"].split("@")[0].title(),
                business_name=item["business_name"],
                activation_url=f"https://{clean_domain}/b/{item['slug']}/activate#token={raw_tok}",
                login_url=f"https://{clean_domain}/b/{item['slug']}/login",
            )
            out = enqueue_email(
                db,
                idempotency_key=f"reconcile_act:{item['tenant_id']}:{item['owner_id']}",
                recipient_email=item["owner_email"],
                template_type="activation_invitation",
                subject=subj,
                body_text=txt,
                body_html=htm,
                tenant_id=item["tenant_id"],
                user_id=item["owner_id"],
                sensitive_redacted=True,
            )
            db.commit()
        res = dispatch_outbox_item(store, out["id"])
        print(f"  [ENQUEUED] {item['tenant_id']}: outbox_id={out['id']} status={res.get('status')}")
        sent += 1

    print(f"Reconciliation finished. Enqueued {sent} activation invitation(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
