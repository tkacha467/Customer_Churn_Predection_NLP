"""Tests for scripts/sync_dev_db.py shared team development DB snapshot sync."""

import sqlite3
import pytest

from backend.app.core.auth.auth import hash_password
from backend.app.core.database.storage import ReviewStore
from scripts.sync_dev_db import apply_seed, export_seed


def test_export_and_apply_across_teammate_db(tmp_path, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")

    source_db = tmp_path / "source.sqlite3"
    teammate_db = tmp_path / "teammate.sqlite3"
    seed_file = tmp_path / "team_dev_seed.json"
    marker_file = tmp_path / "applied.txt"

    # 1. Source PC has 3 tenants + custom updates
    s1 = ReviewStore(database_path=str(source_db))
    sa = s1.create_user(
        email="superadmin@platform.test",
        password_hash=hash_password("SuperSecurePlatformAdmin99!"),
        display_name="Global Administrator",
        is_active=1,
        is_platform_admin=1,
    )
    s1.upsert_tenant({
        "id": "restaurant_demo",
        "business_name": "Saffron Spice Restaurant",
        "category": "Restaurant",
        "status": "active",
        "slug": "saffron-spice",
        "entitlements": ["review_manager", "digital_card"],
    })
    snap = export_seed(db_path=source_db, seed_path=seed_file)
    assert len(snap["tables"]["tenants"]) == 3
    assert any(u["email"] == sa["email"] for u in snap["tables"]["users"])

    # 2. Teammate PC starts with older 2-tenant DB + leftover stale tenant
    s2 = ReviewStore(database_path=str(teammate_db))
    s2.upsert_tenant({
        "id": "old_stale_demo",
        "business_name": "Old Removed Shop",
        "category": "Retail",
        "status": "active",
    })

    # Apply without exact -> adds restaurant_demo & superadmin while preserving existing extra tenant
    res = apply_seed(db_path=teammate_db, seed_path=seed_file, marker_path=marker_file)
    assert res["status"] == "applied"
    assert s2.get_tenant("restaurant_demo")["business_name"] == "Saffron Spice Restaurant"
    assert s2.get_user_by_email("superadmin@platform.test") is not None
    assert s2.get_tenant("old_stale_demo") is not None

    # 3. Re-running apply with same seed_revision is a safe no-op and preserves local teammate edits
    s2.upsert_tenant({"id": "default_business", "business_name": "Local Experiment"})
    res_noop = apply_seed(db_path=teammate_db, seed_path=seed_file, marker_path=marker_file)
    assert res_noop["status"] == "up_to_date"
    assert s2.get_tenant("default_business")["business_name"] == "Local Experiment"

    # 4. Running --exact prunes stale tenant and restores exact seed parity
    res_exact = apply_seed(db_path=teammate_db, seed_path=seed_file, exact=True, marker_path=marker_file)
    assert res_exact["status"] == "applied"
    assert s2.get_tenant("old_stale_demo") is None
    assert s2.get_tenant("default_business")["business_name"] == "Nasta Ghar"


def test_sync_dev_db_refuses_staging_and_production(tmp_path, monkeypatch):
    seed_file = tmp_path / "team_dev_seed.json"
    seed_file.write_text('{"schema_version":1,"seed_revision":"r1","tables":{}}', encoding="utf-8")

    for env_name in ("staging", "production"):
        monkeypatch.setenv("ENVIRONMENT", env_name)
        with pytest.raises(RuntimeError, match="Refusing to run sync_dev_db"):
            apply_seed(db_path=tmp_path / "x.sqlite3", seed_path=seed_file)
