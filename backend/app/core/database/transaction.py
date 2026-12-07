"""Centralized SQLite transaction management with guaranteed commit, rollback, and close."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Callable, Iterator


@contextmanager
def transaction(
    connect_fn: Callable[[], sqlite3.Connection],
    *,
    immediate: bool = False,
) -> Iterator[sqlite3.Connection]:
    """
    Open an isolated SQLite connection for a unit of work.

    - Uses the connection's context manager for atomic commit/rollback.
    - Supports both real `sqlite3.Connection` and lightweight test wrappers.
    - Always closes the connection in finally when `.close()` is available.
    """
    conn = connect_fn()
    try:
        with conn:
            if immediate:
                conn.execute("BEGIN IMMEDIATE")
            yield conn
    finally:
        if hasattr(conn, "close"):
            conn.close()


@contextmanager
def read_connection(
    connect_fn: Callable[[], sqlite3.Connection],
) -> Iterator[sqlite3.Connection]:
    """
    Open an isolated SQLite connection for read-only queries and close it on exit.
    """
    conn = connect_fn()
    try:
        yield conn
    finally:
        if hasattr(conn, "close"):
            conn.close()
