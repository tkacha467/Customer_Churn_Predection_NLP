"""User and tenant membership persistence repository."""

from __future__ import annotations

import sqlite3
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

from backend.app.core.database.transaction import read_connection, transaction


def _resolve_tenant_alias(tenant_id: str) -> str:
    return "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id


class UserRepository:
    """Owns SQL operations for `users` and `tenant_memberships` tables."""

    def __init__(self, connect_fn: Callable[[], sqlite3.Connection]) -> None:
        self._connect = connect_fn

    def create_user(
        self,
        email: str,
        password_hash: str,
        display_name: str = "",
        is_active: int = 1,
        is_platform_admin: int = 0,
    ) -> Optional[Dict[str, Any]]:
        user_id = str(uuid.uuid4())
        normalized_email = email.strip().lower()
        now = time.time()
        with transaction(self._connect) as db:
            db.execute(
                """
                INSERT INTO users (id, email, password_hash, display_name, is_active, is_platform_admin, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (user_id, normalized_email, password_hash, display_name.strip(), is_active, is_platform_admin, now, now),
            )
        return self.get_user_by_id(user_id)

    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        normalized_email = email.strip().lower()
        with read_connection(self._connect) as db:
            row = db.execute("SELECT * FROM users WHERE email = ?", (normalized_email,)).fetchone()
            return dict(row) if row else None

    def get_user_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        with read_connection(self._connect) as db:
            row = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return dict(row) if row else None

    def update_user_password(self, user_id: str, new_password_hash: str) -> bool:
        now = time.time()
        with transaction(self._connect) as db:
            cur = db.execute(
                "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
                (new_password_hash, now, user_id),
            )
            return cur.rowcount > 0

    def reset_admin_password(self, user_id: str, email: str, old_hash: str, new_hash: str) -> bool:
        """Recheck identity, role and password version and revoke sessions in one commit."""
        now = time.time()
        with transaction(self._connect, immediate=True) as db:
            updated = db.execute(
                """UPDATE users SET password_hash = ?, updated_at = ?
                   WHERE id = ? AND email = ? AND password_hash = ?
                   AND is_active = 1 AND is_platform_admin = 1""",
                (new_hash, now, user_id, email, old_hash),
            )
            if updated.rowcount != 1:
                return False
            db.execute("UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
                       (now, user_id))
            return True

    def set_user_active(self, user_id: str, is_active: bool) -> bool:
        now = time.time()
        val = 1 if is_active else 0
        with transaction(self._connect) as db:
            cur = db.execute(
                "UPDATE users SET is_active = ?, updated_at = ? WHERE id = ?",
                (val, now, user_id),
            )
            return cur.rowcount > 0

    def add_membership(self, user_id: str, tenant_id: str, role: str = "manager") -> Optional[Dict[str, Any]]:
        target_tenant = _resolve_tenant_alias(tenant_id)
        membership_id = str(uuid.uuid4())
        now = time.time()
        with transaction(self._connect) as db:
            db.execute(
                """
                INSERT INTO tenant_memberships (id, user_id, tenant_id, role, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id, tenant_id) DO UPDATE SET
                    role = excluded.role
                """,
                (membership_id, user_id, target_tenant, role, now),
            )
        return self.get_membership(user_id, target_tenant)

    def get_membership(self, user_id: str, tenant_id: str) -> Optional[Dict[str, Any]]:
        target_tenant = _resolve_tenant_alias(tenant_id)
        with read_connection(self._connect) as db:
            row = db.execute(
                "SELECT * FROM tenant_memberships WHERE user_id = ? AND tenant_id = ?",
                (user_id, target_tenant),
            ).fetchone()
            return dict(row) if row else None

    def list_user_memberships(self, user_id: str) -> List[Dict[str, Any]]:
        with read_connection(self._connect) as db:
            rows = db.execute(
                """
                SELECT m.id, m.user_id, m.tenant_id, m.role, m.created_at,
                       t.business_name, t.status, t.category, t.primary_accent
                FROM tenant_memberships m
                JOIN tenants t ON m.tenant_id = t.id
                WHERE m.user_id = ? AND t.status = 'active'
                ORDER BY m.created_at ASC
                """,
                (user_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def remove_membership(self, user_id: str, tenant_id: str) -> bool:
        target_tenant = _resolve_tenant_alias(tenant_id)
        with transaction(self._connect) as db:
            cur = db.execute(
                "DELETE FROM tenant_memberships WHERE user_id = ? AND tenant_id = ?",
                (user_id, target_tenant),
            )
            return cur.rowcount > 0
