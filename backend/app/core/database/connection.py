"""Centralized SQLite connection creation and per-request lifecycle helpers."""

from __future__ import annotations

import sqlite3
from pathlib import Path


def create_sqlite_connection(
    db_path: Path | str,
    *,
    timeout: float = 10.0,
    foreign_keys: bool = True,
    wal_mode: bool = False,
    check_same_thread: bool = True,
) -> sqlite3.Connection:
    """
    Create a fresh, isolated SQLite connection with standard pragmas and Row factory.

    Connections are never shared globally across threads or requests.
    """
    conn = sqlite3.connect(
        str(db_path),
        timeout=timeout,
        check_same_thread=check_same_thread,
    )
    conn.row_factory = sqlite3.Row
    if foreign_keys:
        conn.execute("PRAGMA foreign_keys = ON")
    if wal_mode:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
    return conn


class DatabaseConnectionFactory:
    """Callable connection factory bound to a specific SQLite database path."""

    def __init__(
        self,
        db_path: Path | str,
        *,
        timeout: float = 10.0,
        foreign_keys: bool = True,
        wal_mode: bool = False,
        check_same_thread: bool = True,
    ) -> None:
        self.db_path = Path(db_path)
        self.timeout = timeout
        self.foreign_keys = foreign_keys
        self.wal_mode = wal_mode
        self.check_same_thread = check_same_thread

    def __call__(self) -> sqlite3.Connection:
        return create_sqlite_connection(
            self.db_path,
            timeout=self.timeout,
            foreign_keys=self.foreign_keys,
            wal_mode=self.wal_mode,
            check_same_thread=self.check_same_thread,
        )
