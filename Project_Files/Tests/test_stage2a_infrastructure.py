"""Stage 2A unit tests: connection lifecycle, transactions, rollback, concurrency, and schema init."""

from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from backend.app.core.database.connection import DatabaseConnectionFactory, create_sqlite_connection
from backend.app.core.database.database_config import DatabaseConfig
from backend.app.core.database.storage import ReviewStore
from backend.app.core.database.transaction import read_connection, transaction


def test_connection_factory_creates_isolated_connections(tmp_path: Path):
    db_path = tmp_path / "conn_test.sqlite3"
    factory = DatabaseConnectionFactory(db_path, wal_mode=True)
    c1 = factory()
    c2 = factory()
    try:
        assert c1 is not c2
        assert c1.row_factory is sqlite3.Row
        fk = c1.execute("PRAGMA foreign_keys").fetchone()[0]
        jm = c1.execute("PRAGMA journal_mode").fetchone()[0]
        assert fk == 1
        assert jm.lower() == "wal"
    finally:
        c1.close()
        c2.close()


def test_transaction_commit_and_rollback(tmp_path: Path):
    db_path = tmp_path / "tx_test.sqlite3"
    factory = DatabaseConnectionFactory(db_path)

    with transaction(factory) as db:
        db.execute("CREATE TABLE items (id TEXT PRIMARY KEY, val TEXT)")
        db.execute("INSERT INTO items (id, val) VALUES ('1', 'ok')")

    with pytest.raises(RuntimeError, match="force rollback"):
        with transaction(factory) as db:
            db.execute("INSERT INTO items (id, val) VALUES ('2', 'rolled_back')")
            raise RuntimeError("force rollback")

    with read_connection(factory) as db:
        rows = db.execute("SELECT id, val FROM items ORDER BY id").fetchall()
        assert [(r["id"], r["val"]) for r in rows] == [("1", "ok")]


def test_concurrent_request_isolation(tmp_path: Path):
    db_path = tmp_path / "concurrent_test.sqlite3"
    store = ReviewStore(database_path=str(db_path))

    def worker(idx: int) -> str:
        t = store.upsert_tenant({
            "id": f"tenant_concurrent_{idx}",
            "business_name": f"Concurrent Biz {idx}",
            "category": "Cafe",
        })
        return t["id"]

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(worker, range(12)))

    assert len(results) == 12
    for idx in range(12):
        fetched = store.get_tenant(f"tenant_concurrent_{idx}")
        assert fetched is not None
        assert fetched["business_name"] == f"Concurrent Biz {idx}"


def test_database_config_test_guard(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("REVIEW_DB_PATH", raising=False)
    with pytest.raises(RuntimeError, match="TEST-ENVIRONMENT DATABASE SAFETY GUARD"):
        DatabaseConfig.resolve(None)
