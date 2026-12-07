"""Tenant lifecycle, lookup, and configuration persistence repository."""

from __future__ import annotations

import json
import logging
import sqlite3
import time
from typing import Any, Callable, Dict, List, Optional

from backend.app.core.database.transaction import read_connection, transaction


def _resolve_tenant_alias(tenant_id: str) -> str:
    return "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id


def _hydrate_tenant_row(db: sqlite3.Connection, row: sqlite3.Row) -> Dict[str, Any]:
    """Convert a `tenants` row into a domain dict with profile overlay and industry resolution."""
    data = dict(row)
    data["topics"] = json.loads(data.get("topics_json") or "[]")
    data["entitlements"] = json.loads(data.get("entitlements_json") or '["review_manager"]')

    profile_row = db.execute(
        "SELECT * FROM business_profiles WHERE tenant_id = ?",
        (data["id"],),
    ).fetchone()
    if profile_row:
        p = dict(profile_row)
        if p.get("display_name"):
            data["business_name"] = p["display_name"]
        if p.get("branch_name"):
            data["branch"] = p["branch_name"]
        if p.get("category"):
            data["category"] = p["category"]
        if p.get("description"):
            data["description"] = p["description"]
        if p.get("logo_path"):
            data["logo_path"] = p["logo_path"]
        if p.get("brand_accent"):
            data["brand_accent"] = p["brand_accent"]
        if p.get("timezone"):
            data["timezone"] = p["timezone"]

    from backend.app.core.industry_registry import resolve_industry

    ind_def = resolve_industry(
        category=data.get("category"),
        explicit_industry_id=data.get("industry_id"),
    )
    data["industry_id"] = ind_def.industry_id
    return data


class TenantRepository:
    """Owns SQL operations for `tenants` and tenant lifecycle transitions."""

    def __init__(self, connect_fn: Callable[[], sqlite3.Connection]) -> None:
        self._connect = connect_fn

    def get_tenant(self, tenant_id: str) -> Optional[Dict[str, Any]]:
        target_id = _resolve_tenant_alias(tenant_id)
        with read_connection(self._connect) as db:
            row = db.execute("SELECT * FROM tenants WHERE id = ?", (target_id,)).fetchone()
            if not row:
                row = db.execute("SELECT * FROM tenants WHERE slug = ?", (target_id.lower(),)).fetchone()
            if not row:
                return None
            return _hydrate_tenant_row(db, row)

    def get_tenant_by_domain(self, domain: str) -> Optional[Dict[str, Any]]:
        if not domain:
            return None
        with read_connection(self._connect) as db:
            row = db.execute(
                "SELECT * FROM tenants WHERE domain = ? AND status = 'active'",
                (domain.strip().lower(),),
            ).fetchone()
            if not row:
                return None
            return _hydrate_tenant_row(db, row)

    def get_tenant_by_slug(self, slug: str, active_only: bool = False) -> Optional[Dict[str, Any]]:
        if not slug:
            return None
        clean_slug = slug.strip().lower()
        with read_connection(self._connect) as db:
            cols = [r["name"] for r in db.execute("PRAGMA table_info(tenants)").fetchall()]
            if "slug" not in cols:
                return None
            if active_only:
                row = db.execute(
                    "SELECT * FROM tenants WHERE slug = ? AND status = 'active'",
                    (clean_slug,),
                ).fetchone()
            else:
                row = db.execute("SELECT * FROM tenants WHERE slug = ?", (clean_slug,)).fetchone()
            if not row:
                return None
            return _hydrate_tenant_row(db, row)

    def slug_exists(self, slug: str) -> bool:
        if not slug:
            return False
        clean_slug = slug.strip().lower()
        with read_connection(self._connect) as db:
            cols = [r["name"] for r in db.execute("PRAGMA table_info(tenants)").fetchall()]
            if "slug" not in cols:
                return False
            row = db.execute("SELECT 1 FROM tenants WHERE slug = ?", (clean_slug,)).fetchone()
            return row is not None

    def resolve_tenant_id(self, identifier: str) -> Optional[str]:
        """Resolve a raw tenant ID, alias, or DNS slug to the canonical tenant ID."""
        if not identifier:
            return None
        clean = identifier.strip().lower()
        if self.tenant_exists(clean):
            return _resolve_tenant_alias(clean)
        tenant = self.get_tenant_by_slug(clean)
        if tenant:
            return tenant["id"]
        return None

    def tenant_exists(self, tenant_id: str) -> bool:
        target_id = _resolve_tenant_alias(tenant_id)
        with read_connection(self._connect) as db:
            row = db.execute("SELECT 1 FROM tenants WHERE id = ?", (target_id,)).fetchone()
            if row:
                return True
            row = db.execute("SELECT 1 FROM tenants WHERE slug = ?", (target_id.lower(),)).fetchone()
            return row is not None

    def list_tenants(self, include_removed: bool = False) -> List[Dict[str, Any]]:
        with read_connection(self._connect) as db:
            cols = {r["name"] for r in db.execute("PRAGMA table_info(tenants)").fetchall()}
            has_deleted_col = "deleted_at" in cols
            where_clause = ""
            if not include_removed:
                where_clause = (
                    "WHERE t.status != 'removed' AND t.deleted_at IS NULL"
                    if has_deleted_col
                    else "WHERE t.status != 'removed'"
                )
            rows = db.execute(
                f"""
                SELECT t.*,
                       COALESCE(NULLIF(bp.display_name, ''), t.business_name) AS business_name,
                       COALESCE(NULLIF(bp.category, ''), t.category) AS category,
                       COALESCE(NULLIF(bp.branch_name, ''), t.branch) AS branch,
                       COALESCE(NULLIF(bp.description, ''), t.description) AS description,
                       bp.logo_path AS logo_path,
                       bp.brand_accent AS brand_accent,
                       (SELECT u.email FROM tenant_memberships tm JOIN users u ON u.id = tm.user_id WHERE tm.tenant_id = t.id AND tm.role = 'owner' LIMIT 1) AS owner_email,
                       (SELECT u.display_name FROM tenant_memberships tm JOIN users u ON u.id = tm.user_id WHERE tm.tenant_id = t.id AND tm.role = 'owner' LIMIT 1) AS owner_name,
                       (SELECT COUNT(*) FROM tenant_documents td WHERE td.tenant_id = t.id) AS document_count
                FROM tenants t
                LEFT JOIN business_profiles bp ON bp.tenant_id = t.id
                {where_clause}
                ORDER BY t.created_at ASC
                """
            ).fetchall()
            result = []
            for r in rows:
                d = dict(r)
                d["topics"] = json.loads(d.get("topics_json") or "[]")
                d["entitlements"] = json.loads(d.get("entitlements_json") or '["review_manager"]')
                result.append(d)
            return result

    def list_removed_tenants(self) -> List[Dict[str, Any]]:
        with read_connection(self._connect) as db:
            cols = {r["name"] for r in db.execute("PRAGMA table_info(tenants)").fetchall()}
            has_deleted_col = "deleted_at" in cols
            where_clause = (
                "WHERE t.status = 'removed' OR t.deleted_at IS NOT NULL"
                if has_deleted_col
                else "WHERE t.status = 'removed'"
            )
            order_clause = (
                "ORDER BY COALESCE(t.deleted_at, t.updated_at) DESC"
                if has_deleted_col
                else "ORDER BY t.updated_at DESC"
            )
            rows = db.execute(
                f"""
                SELECT t.*,
                       COALESCE(NULLIF(bp.display_name, ''), t.business_name) AS business_name,
                       COALESCE(NULLIF(bp.category, ''), t.category) AS category,
                       COALESCE(NULLIF(bp.branch_name, ''), t.branch) AS branch,
                       COALESCE(NULLIF(bp.description, ''), t.description) AS description,
                       (SELECT u.email FROM tenant_memberships tm JOIN users u ON u.id = tm.user_id WHERE tm.tenant_id = t.id AND tm.role = 'owner' LIMIT 1) AS owner_email,
                       (SELECT u.display_name FROM tenant_memberships tm JOIN users u ON u.id = tm.user_id WHERE tm.tenant_id = t.id AND tm.role = 'owner' LIMIT 1) AS owner_name
                FROM tenants t
                LEFT JOIN business_profiles bp ON bp.tenant_id = t.id
                {where_clause}
                {order_clause}
                """
            ).fetchall()
            result = []
            for r in rows:
                d = dict(r)
                d["topics"] = json.loads(d.get("topics_json") or "[]")
                d["entitlements"] = json.loads(d.get("entitlements_json") or '["review_manager"]')
                result.append(d)
            return result

    def remove_tenant(
        self,
        tenant_id: str,
        admin_email: str,
        admin_user_id: str,
        on_before_commit: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> Dict[str, Any]:
        """Atomically soft-delete a suspended tenant inside a BEGIN IMMEDIATE transaction."""
        target_id = _resolve_tenant_alias(tenant_id)
        now = time.time()
        with transaction(self._connect, immediate=True) as db:
            cols = {r["name"] for r in db.execute("PRAGMA table_info(tenants)").fetchall()}
            has_soft_delete_cols = {"deleted_at", "deleted_by", "previous_status"}.issubset(cols)

            row = db.execute("SELECT * FROM tenants WHERE id = ?", (target_id,)).fetchone()
            if not row:
                row = db.execute("SELECT * FROM tenants WHERE slug = ?", (target_id.lower(),)).fetchone()
            if not row:
                raise LookupError(f"Tenant '{target_id}' not found.")

            tenant = dict(row)
            actual_id = tenant["id"]
            current_status = tenant.get("status")
            if current_status == "removed" or tenant.get("deleted_at") is not None:
                raise ValueError(f"Tenant '{actual_id}' is already removed.")
            if current_status != "suspended":
                raise ValueError("Suspend this account before removing it.")

            if has_soft_delete_cols:
                cur = db.execute(
                    """
                    UPDATE tenants
                    SET previous_status = status,
                        status = 'removed',
                        deleted_at = ?,
                        deleted_by = ?,
                        updated_at = ?
                    WHERE id = ? AND status = 'suspended' AND deleted_at IS NULL
                    """,
                    (now, admin_email, now, actual_id),
                )
            else:
                cur = db.execute(
                    """
                    UPDATE tenants
                    SET status = 'removed',
                        updated_at = ?
                    WHERE id = ? AND status = 'suspended'
                    """,
                    (now, actual_id),
                )

            if cur.rowcount != 1:
                raise ValueError(f"Tenant '{actual_id}' state changed concurrently; removal aborted.")

            db.execute(
                """
                UPDATE sessions
                SET revoked_at = ?
                WHERE active_tenant_id = ? AND revoked_at IS NULL
                """,
                (now, actual_id),
            )

            result = {
                "tenant_id": actual_id,
                "business_name": tenant.get("business_name", actual_id),
                "previous_status": current_status,
                "status": "removed",
                "deleted_at": now,
                "deleted_by": admin_email,
                "deleted_by_user_id": admin_user_id,
                "slug": tenant.get("slug"),
            }
            if on_before_commit is not None:
                on_before_commit(result)
            return result

    def restore_tenant(
        self,
        tenant_id: str,
        admin_email: str,
        admin_user_id: str,
        on_before_commit: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> Dict[str, Any]:
        """Atomically restore a soft-deleted tenant into 'suspended' status."""
        target_id = _resolve_tenant_alias(tenant_id)
        now = time.time()
        with transaction(self._connect, immediate=True) as db:
            cols = {r["name"] for r in db.execute("PRAGMA table_info(tenants)").fetchall()}
            has_soft_delete_cols = {"deleted_at", "deleted_by", "previous_status"}.issubset(cols)

            row = db.execute("SELECT * FROM tenants WHERE id = ?", (target_id,)).fetchone()
            if not row:
                row = db.execute("SELECT * FROM tenants WHERE slug = ?", (target_id.lower(),)).fetchone()
            if not row:
                raise LookupError(f"Tenant '{target_id}' not found.")

            tenant = dict(row)
            actual_id = tenant["id"]
            if tenant.get("status") != "removed" and tenant.get("deleted_at") is None:
                raise ValueError(f"Tenant '{actual_id}' is not in removed state.")

            if has_soft_delete_cols:
                cur = db.execute(
                    """
                    UPDATE tenants
                    SET status = 'suspended',
                        deleted_at = NULL,
                        deleted_by = NULL,
                        previous_status = NULL,
                        updated_at = ?
                    WHERE id = ? AND (status = 'removed' OR deleted_at IS NOT NULL)
                    """,
                    (now, actual_id),
                )
            else:
                cur = db.execute(
                    """
                    UPDATE tenants
                    SET status = 'suspended',
                        updated_at = ?
                    WHERE id = ? AND status = 'removed'
                    """,
                    (now, actual_id),
                )

            if cur.rowcount != 1:
                raise ValueError(f"Tenant '{actual_id}' state changed concurrently; restore aborted.")

            result = {
                "tenant_id": actual_id,
                "business_name": tenant.get("business_name", actual_id),
                "status": "suspended",
                "restored_by": admin_email,
                "restored_by_user_id": admin_user_id,
                "restored_at": now,
            }
            if on_before_commit is not None:
                on_before_commit(result)
            return result

    def get_tenant_admin_details(self, tenant_id: str) -> Optional[Dict[str, Any]]:
        target_id = _resolve_tenant_alias(tenant_id)
        with read_connection(self._connect) as db:
            direct = db.execute("SELECT id FROM tenants WHERE id = ?", (target_id,)).fetchone()
            actual_id = target_id
            if not direct:
                slug_row = db.execute("SELECT id FROM tenants WHERE slug = ?", (target_id.lower(),)).fetchone()
                if slug_row:
                    actual_id = slug_row["id"]
                else:
                    return None
            row = db.execute(
                """
                SELECT t.*,
                       (SELECT u.email FROM tenant_memberships tm JOIN users u ON u.id = tm.user_id WHERE tm.tenant_id = t.id AND tm.role = 'owner' LIMIT 1) AS owner_email,
                       (SELECT u.display_name FROM tenant_memberships tm JOIN users u ON u.id = tm.user_id WHERE tm.tenant_id = t.id AND tm.role = 'owner' LIMIT 1) AS owner_name,
                       (SELECT u.id FROM tenant_memberships tm JOIN users u ON u.id = tm.user_id WHERE tm.tenant_id = t.id AND tm.role = 'owner' LIMIT 1) AS owner_user_id,
                       (SELECT COUNT(*) FROM tenant_documents td WHERE td.tenant_id = t.id) AS document_count
                FROM tenants t
                WHERE t.id = ?
                """,
                (actual_id,),
            ).fetchone()
            if not row:
                return None
            d = dict(row)
            d["topics"] = json.loads(d.get("topics_json") or "[]")
            d["entitlements"] = json.loads(d.get("entitlements_json") or '["review_manager"]')

            profile_row = db.execute("SELECT * FROM business_profiles WHERE tenant_id = ?", (actual_id,)).fetchone()
            if profile_row:
                p = dict(profile_row)
                if p.get("display_name"):
                    d["business_name"] = p["display_name"]
                if p.get("branch_name"):
                    d["branch"] = p["branch_name"]
                if p.get("category"):
                    d["category"] = p["category"]
                if p.get("description"):
                    d["description"] = p["description"]
                if p.get("logo_path"):
                    d["logo_path"] = p["logo_path"]
                if p.get("brand_accent"):
                    d["brand_accent"] = p["brand_accent"]
                if p.get("timezone"):
                    d["timezone"] = p["timezone"]
            return d

    def upsert_tenant(self, tenant_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        tenant_id = _resolve_tenant_alias(tenant_data["id"])
        now = time.time()
        topics_json = json.dumps(tenant_data.get("topics", []))
        entitlements_json = json.dumps(tenant_data.get("entitlements", ["review_manager"]))
        domain = tenant_data.get("domain", "").strip().lower()

        with transaction(self._connect) as db:
            cols = [r["name"] for r in db.execute("PRAGMA table_info(tenants)").fetchall()]
            has_ind_col = "industry_id" in cols
            has_slug_col = "slug" in cols
            existing = db.execute("SELECT created_at, slug FROM tenants WHERE id = ?", (tenant_id,)).fetchone()
            created_at = existing["created_at"] if existing else now
            existing_slug = existing["slug"] if (existing and has_slug_col) else None

            raw_slug = tenant_data.get("slug")
            from backend.app.core.database.slug_migration import validate_tenant_slug

            slug_val = validate_tenant_slug(raw_slug) if raw_slug else existing_slug

            columns = [
                "id", "business_name", "status", "platform", "review_url", "branch",
                "category", "description", "topics_json", "primary_accent", "domain",
            ]
            values: List[Any] = [
                tenant_id,
                tenant_data.get("business_name", "Nasta Ghar"),
                tenant_data.get("status", "active"),
                tenant_data.get("platform", "google"),
                tenant_data.get("review_url", ""),
                tenant_data.get("branch", ""),
                tenant_data.get("category", "Breakfast & Snacks"),
                tenant_data.get("description", ""),
                topics_json,
                tenant_data.get("primary_accent", "#f97316"),
                domain,
            ]
            update_assignments = [
                "business_name = excluded.business_name",
                "status = excluded.status",
                "platform = excluded.platform",
                "review_url = excluded.review_url",
                "branch = excluded.branch",
                "category = excluded.category",
                "description = excluded.description",
                "topics_json = excluded.topics_json",
                "primary_accent = excluded.primary_accent",
                "domain = excluded.domain",
            ]

            if has_slug_col:
                columns.append("slug")
                values.append(slug_val)
                update_assignments.append("slug = COALESCE(excluded.slug, tenants.slug)")

            columns.append("entitlements_json")
            values.append(entitlements_json)
            update_assignments.append("entitlements_json = excluded.entitlements_json")

            if has_ind_col:
                columns.append("industry_id")
                values.append(tenant_data.get("industry_id"))
                update_assignments.append("industry_id = excluded.industry_id")

            columns.extend(["created_at", "updated_at"])
            values.extend([created_at, now])
            update_assignments.append("updated_at = excluded.updated_at")

            placeholders = ", ".join(["?"] * len(columns))
            db.execute(
                f"""
                INSERT INTO tenants ({', '.join(columns)})
                VALUES ({placeholders})
                ON CONFLICT(id) DO UPDATE SET
                    {', '.join(update_assignments)}
                """,
                values,
            )

            if tenant_data.get("business_name"):
                db.execute(
                    """
                    UPDATE business_profiles
                    SET display_name = ?, updated_at = ?
                    WHERE tenant_id = ?
                    """,
                    (tenant_data["business_name"], now, tenant_id),
                )

        res_tenant = self.get_tenant(tenant_id)
        if res_tenant and res_tenant.get("status") in ("inactive", "suspended", "removed"):
            try:
                from backend.app.core.qr.qr_client import get_qr_client

                slug = res_tenant.get("slug")
                if slug:
                    get_qr_client().deactivate_qrs(
                        tenant_slug=slug,
                        reason=f"Tenant status set to {res_tenant.get('status')}",
                    )
            except Exception as e:
                logging.getLogger("backend.app.storage").warning(
                    f"Failed deactivating QRs for tenant '{tenant_id}': {e}"
                )

        return res_tenant
