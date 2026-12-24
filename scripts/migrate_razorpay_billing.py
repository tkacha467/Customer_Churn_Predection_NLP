"""Idempotent production/staging migration for Razorpay billing tables and subscription columns."""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def migrate_razorpay_billing(db_path: str) -> dict[str, list[str]]:
    path = Path(db_path)
    if not path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    applied: list[str] = []
    conn = sqlite3.connect(str(path), timeout=30.0)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("BEGIN IMMEDIATE")

        sub_cols = {row[1] for row in conn.execute("PRAGMA table_info(subscriptions)").fetchall()}
        for col, ddl in (
            ("payment_provider", "ALTER TABLE subscriptions ADD COLUMN payment_provider TEXT DEFAULT 'manual'"),
            ("payment_mode", "ALTER TABLE subscriptions ADD COLUMN payment_mode TEXT DEFAULT 'live'"),
            ("razorpay_order_id", "ALTER TABLE subscriptions ADD COLUMN razorpay_order_id TEXT DEFAULT ''"),
            ("razorpay_payment_id", "ALTER TABLE subscriptions ADD COLUMN razorpay_payment_id TEXT DEFAULT ''"),
        ):
            if col not in sub_cols:
                conn.execute(ddl)
                applied.append(f"subscriptions.{col}")

        conn.execute(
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
        po_cols = {row[1] for row in conn.execute("PRAGMA table_info(payment_orders)").fetchall()}
        for col, ddl in (
            ("checkout_token_hash", "ALTER TABLE payment_orders ADD COLUMN checkout_token_hash TEXT DEFAULT ''"),
            ("checkout_token_expires_at", "ALTER TABLE payment_orders ADD COLUMN checkout_token_expires_at REAL DEFAULT NULL"),
            ("refunded_amount_paise", "ALTER TABLE payment_orders ADD COLUMN refunded_amount_paise INTEGER DEFAULT 0"),
            ("slug_reserved_until", "ALTER TABLE payment_orders ADD COLUMN slug_reserved_until REAL DEFAULT NULL"),
            ("private_grant_id", "ALTER TABLE payment_orders ADD COLUMN private_grant_id TEXT DEFAULT NULL"),
        ):
            if col not in po_cols:
                conn.execute(ddl)
                applied.append(f"payment_orders.{col}")

        conn.execute("CREATE INDEX IF NOT EXISTS idx_payment_orders_tenant ON payment_orders(tenant_id, created_at DESC)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_payment_orders_status ON payment_orders(status, provisioning_status)")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_payment_orders_rzp_pid ON payment_orders(razorpay_payment_id) WHERE razorpay_payment_id != ''"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_payment_orders_reserved_slug ON payment_orders(requested_slug, status, slug_reserved_until)"
        )

        conn.execute(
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
        conn.execute("CREATE INDEX IF NOT EXISTS idx_private_checkout_grants_exp ON private_checkout_grants(expires_at, revoked_at)")

        conn.execute(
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
        conn.execute("CREATE INDEX IF NOT EXISTS idx_webhook_events_order ON payment_webhook_events(razorpay_order_id, processed_at DESC)")

        conn.execute(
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
        conn.execute("CREATE INDEX IF NOT EXISTS idx_checkout_email_verif_email ON checkout_email_verifications(email, expires_at)")

        conn.commit()
        return {"applied": applied}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply idempotent Razorpay billing schema migration.")
    parser.add_argument("--db-path", required=True, help="Path to target SQLite database")
    args = parser.parse_args()
    result = migrate_razorpay_billing(args.db_path)
    print(f"Razorpay migration completed cleanly: {result}")


if __name__ == "__main__":
    main()
