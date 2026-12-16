"""Authentication session and customer review session persistence repository."""

from __future__ import annotations

import sqlite3
import time
from typing import Any, Callable, Dict, Optional

from backend.app.core.database.transaction import read_connection, transaction


def _resolve_tenant_alias(tenant_id: str) -> str:
    return "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id


class SessionRepository:
    """Owns SQL operations for `sessions` and `review_sessions` tables."""

    def __init__(self, connect_fn: Callable[[], sqlite3.Connection]) -> None:
        self._connect = connect_fn

    def create_session(
        self,
        token_hash: str,
        user_id: str,
        active_tenant_id: str,
        expires_at: float,
        ip_address: str = "",
        user_agent: str = "",
        expected_password_hash: str | None = None,
    ) -> Optional[Dict[str, Any]]:
        target_tenant = _resolve_tenant_alias(active_tenant_id)
        now = time.time()
        # An in-flight login using an old password cannot outlive a concurrent reset.
        with transaction(self._connect, immediate=expected_password_hash is not None) as db:
            if expected_password_hash is not None and not db.execute(
                "SELECT 1 FROM users WHERE id = ? AND is_active = 1 AND password_hash = ?",
                (user_id, expected_password_hash),
            ).fetchone():
                return None
            db.execute(
                """
                INSERT INTO sessions (
                    token_hash, user_id, active_tenant_id, created_at, expires_at,
                    revoked_at, ip_address, user_agent
                ) VALUES (?, ?, ?, ?, ?, NULL, ?, ?)
                """,
                (token_hash, user_id, target_tenant, now, expires_at, ip_address, user_agent),
            )
        return self.get_session(token_hash)

    def get_session(self, token_hash: str) -> Optional[Dict[str, Any]]:
        with read_connection(self._connect) as db:
            row = db.execute(
                "SELECT * FROM sessions WHERE token_hash = ?",
                (token_hash,),
            ).fetchone()
            return dict(row) if row else None

    def update_session_active_tenant(self, token_hash: str, new_tenant_id: str) -> bool:
        target_tenant = _resolve_tenant_alias(new_tenant_id)
        with transaction(self._connect) as db:
            cur = db.execute(
                "UPDATE sessions SET active_tenant_id = ? WHERE token_hash = ? AND revoked_at IS NULL",
                (target_tenant, token_hash),
            )
            return cur.rowcount > 0

    def revoke_session(self, token_hash: str) -> bool:
        now = time.time()
        with transaction(self._connect) as db:
            cur = db.execute(
                "UPDATE sessions SET revoked_at = ? WHERE token_hash = ? AND revoked_at IS NULL",
                (now, token_hash),
            )
            return cur.rowcount > 0

    def revoke_all_user_sessions(self, user_id: str) -> int:
        now = time.time()
        with transaction(self._connect) as db:
            cur = db.execute(
                "UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
                (now, user_id),
            )
            return cur.rowcount

    def clean_expired_sessions(self) -> int:
        now = time.time()
        with transaction(self._connect) as db:
            cur = db.execute(
                "DELETE FROM sessions WHERE expires_at < ? OR revoked_at IS NOT NULL",
                (now,),
            )
            return cur.rowcount

    def create_review_session(
        self,
        session_id: str,
        tenant_id: str,
        traffic_source: str = "customer",
        table_number: Optional[str] = None,
        dining_type: Optional[str] = None,
        ttl_seconds: float = 86400.0,
    ) -> Dict[str, Any]:
        target_tenant = _resolve_tenant_alias(tenant_id)
        now = time.time()
        expires_at = now + ttl_seconds
        with transaction(self._connect) as db:
            db.execute(
                """
                INSERT OR REPLACE INTO review_sessions (
                    session_id, tenant_id, traffic_source, table_number, dining_type, created_at, expires_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (session_id, target_tenant, traffic_source, table_number or "", dining_type or "", now, expires_at),
            )
        return {
            "session_id": session_id,
            "tenant_id": target_tenant,
            "business_id": target_tenant,
            "traffic_source": traffic_source,
            "table_number": table_number or "",
            "dining_type": dining_type or "",
            "created_at": now,
            "expires_at": expires_at,
        }

    def get_review_session(self, session_id: str, check_expiry: bool = True) -> Optional[Dict[str, Any]]:
        if not session_id:
            return None
        with read_connection(self._connect) as db:
            row = db.execute(
                "SELECT * FROM review_sessions WHERE session_id = ?",
                (session_id,),
            ).fetchone()
            if not row:
                return None
            res = dict(row)
            if check_expiry and res.get("expires_at", 0) <= time.time():
                return None
            res["business_id"] = res["tenant_id"]
            return res
