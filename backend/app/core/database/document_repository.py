"""Tenant document metadata persistence repository (Product B & menus)."""

from __future__ import annotations

import sqlite3
import time
from typing import Any, Callable, Dict, List, Optional

from backend.app.core.database.transaction import read_connection, transaction


def _resolve_tenant_alias(tenant_id: str) -> str:
    return "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id


class DocumentRepository:
    """Owns SQL operations for `tenant_documents` table."""

    def __init__(self, connect_fn: Callable[[], sqlite3.Connection], tenant_exists_fn: Optional[Callable[[str], bool]] = None) -> None:
        self._connect = connect_fn
        self._tenant_exists = tenant_exists_fn

    def _check_tenant_exists(self, tenant_id: str) -> bool:
        if self._tenant_exists is not None:
            return self._tenant_exists(tenant_id)
        with read_connection(self._connect) as db:
            row = db.execute("SELECT 1 FROM tenants WHERE id = ?", (tenant_id,)).fetchone()
            return bool(row)

    def add_tenant_document(self, doc_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        target_tenant = _resolve_tenant_alias(doc_data["tenant_id"])
        if not self._check_tenant_exists(target_tenant):
            raise KeyError(f"Cannot add document: Tenant '{target_tenant}' does not exist.")

        now = time.time()
        doc_id = doc_data["id"]
        with transaction(self._connect) as db:
            db.execute(
                """
                INSERT INTO tenant_documents (
                    id, tenant_id, document_type, display_name, original_filename,
                    stored_filename, file_size_bytes, mime_type, sha256_hash,
                    is_published, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    target_tenant,
                    doc_data.get("document_type", "food_menu"),
                    doc_data.get("display_name", "Menu"),
                    doc_data.get("original_filename", "menu.pdf"),
                    doc_data.get("stored_filename", f"{doc_id}.pdf"),
                    int(doc_data.get("file_size_bytes", 0)),
                    doc_data.get("mime_type", "application/pdf"),
                    doc_data.get("sha256_hash", ""),
                    1 if doc_data.get("is_published", True) else 0,
                    doc_data.get("created_at", now),
                    now,
                ),
            )
        return self.get_tenant_document(target_tenant, doc_id)

    def get_tenant_document(self, tenant_id: str, document_id: str) -> Optional[Dict[str, Any]]:
        target_tenant = _resolve_tenant_alias(tenant_id)
        with read_connection(self._connect) as db:
            row = db.execute(
                "SELECT * FROM tenant_documents WHERE tenant_id = ? AND id = ?",
                (target_tenant, document_id),
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            d["is_published"] = bool(d.get("is_published", 0))
            return d

    def get_document_by_id(self, document_id: str) -> Optional[Dict[str, Any]]:
        with read_connection(self._connect) as db:
            row = db.execute("SELECT * FROM tenant_documents WHERE id = ?", (document_id,)).fetchone()
            if not row:
                return None
            d = dict(row)
            d["is_published"] = bool(d.get("is_published", 0))
            return d

    def list_tenant_documents(self, tenant_id: str, published_only: bool = False) -> List[Dict[str, Any]]:
        target_tenant = _resolve_tenant_alias(tenant_id)
        with read_connection(self._connect) as db:
            if published_only:
                rows = db.execute(
                    "SELECT * FROM tenant_documents WHERE tenant_id = ? AND is_published = 1 ORDER BY created_at ASC",
                    (target_tenant,),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM tenant_documents WHERE tenant_id = ? ORDER BY created_at ASC",
                    (target_tenant,),
                ).fetchall()
            result = []
            for r in rows:
                d = dict(r)
                d["is_published"] = bool(d.get("is_published", 0))
                result.append(d)
            return result

    def delete_tenant_document(self, tenant_id: str, document_id: str) -> bool:
        target_tenant = _resolve_tenant_alias(tenant_id)
        with transaction(self._connect) as db:
            cur = db.execute(
                "DELETE FROM tenant_documents WHERE tenant_id = ? AND id = ?",
                (target_tenant, document_id),
            )
            return cur.rowcount > 0

    def set_document_published(self, tenant_id: str, document_id: str, is_published: bool) -> bool:
        target_tenant = _resolve_tenant_alias(tenant_id)
        now = time.time()
        with transaction(self._connect) as db:
            cur = db.execute(
                "UPDATE tenant_documents SET is_published = ?, updated_at = ? WHERE tenant_id = ? AND id = ?",
                (1 if is_published else 0, now, target_tenant, document_id),
            )
            return cur.rowcount > 0

    def update_tenant_document(
        self,
        tenant_id: str,
        document_id: str,
        updates: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        target_tenant = _resolve_tenant_alias(tenant_id)
        existing = self.get_tenant_document(target_tenant, document_id)
        if not existing:
            return None

        from backend.app.api.document_storage import normalize_document_type

        display_name = updates.get("display_name") if updates.get("display_name") is not None else existing["display_name"]
        document_type = (
            normalize_document_type(updates["document_type"])
            if updates.get("document_type") is not None
            else existing["document_type"]
        )
        is_published = (
            int(updates["is_published"])
            if updates.get("is_published") is not None
            else (1 if existing["is_published"] else 0)
        )
        now = time.time()

        with transaction(self._connect) as db:
            cur = db.execute(
                """
                UPDATE tenant_documents
                SET display_name = ?, document_type = ?, is_published = ?, updated_at = ?
                WHERE tenant_id = ? AND id = ?
                """,
                (display_name, document_type, is_published, now, target_tenant, document_id),
            )
            if cur.rowcount == 0:
                return None

        return self.get_tenant_document(target_tenant, document_id)
