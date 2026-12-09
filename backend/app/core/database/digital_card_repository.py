"""Digital Card, Shared Business Profile, and Card Studio persistence repository."""

from __future__ import annotations

import json
import sqlite3
import time
from typing import Any, Callable, Dict, List, Optional

from backend.app.core.database.transaction import read_connection, transaction


def _resolve_tenant_alias(tenant_id: str) -> str:
    return "default_business" if tenant_id in ("default_business", "nasta_ghar", "nasta-ghar") else tenant_id


def _normalize_profile_url(url: Optional[str]) -> str:
    if not url:
        return ""
    s = str(url).strip()
    if not s:
        return ""
    if not s.startswith(("http://", "https://")):
        return f"https://{s}"
    return s


class DigitalCardRepository:
    """Owns SQL operations for `business_profiles` and Product B Card Studio state."""

    def __init__(
        self,
        connect_fn: Callable[[], sqlite3.Connection],
        *,
        get_tenant_fn: Optional[Callable[[str], Optional[Dict[str, Any]]]] = None,
        tenant_exists_fn: Optional[Callable[[str], bool]] = None,
        list_documents_fn: Optional[Callable[..., List[Dict[str, Any]]]] = None,
    ) -> None:
        self._connect = connect_fn
        self._get_tenant = get_tenant_fn
        self._tenant_exists = tenant_exists_fn
        self._list_documents = list_documents_fn

    def _check_tenant_exists(self, tenant_id: str) -> bool:
        if self._tenant_exists is not None:
            return self._tenant_exists(tenant_id)
        with read_connection(self._connect) as db:
            row = db.execute("SELECT 1 FROM tenants WHERE id = ?", (tenant_id,)).fetchone()
            return bool(row)

    def get_business_profile(self, tenant_id: str) -> Optional[Dict[str, Any]]:
        target_id = _resolve_tenant_alias(tenant_id)
        with read_connection(self._connect) as db:
            row = db.execute("SELECT * FROM business_profiles WHERE tenant_id = ?", (target_id,)).fetchone()
            if not row:
                tenant_row = db.execute("SELECT id FROM tenants WHERE slug = ?", (target_id.lower(),)).fetchone()
                if tenant_row:
                    row = db.execute("SELECT * FROM business_profiles WHERE tenant_id = ?", (tenant_row["id"],)).fetchone()
            if not row:
                return None
            data = dict(row)
            try:
                data["custom_links"] = json.loads(data.get("custom_links_json") or "[]")
            except Exception:
                data["custom_links"] = []
            data["is_published"] = bool(data.get("is_published", 0))
            data["show_review_button"] = bool(data.get("show_review_button", 1))
            data["display_name"] = data.get("display_name") or ""
            data["category"] = data.get("category") or ""
            data["opening_hours"] = data.get("opening_hours") or ""
            data["welcome_message"] = data.get("welcome_message") or ""
            data["email"] = data.get("email") or ""
            data["whatsapp_group_url"] = data.get("whatsapp_group_url") or ""
            data["background_preset"] = data.get("background_preset") or ""
            data["overlay_opacity"] = float(data.get("overlay_opacity") if data.get("overlay_opacity") is not None else 0.75)
            data["primary_accent"] = data.get("primary_accent") or "#078BFF"
            data["linkedin_url"] = data.get("linkedin_url") or ""
            from backend.app.core.templates.card_studio_catalog import (
                build_default_card_studio_config,
                normalize_card_studio_config,
            )

            try:
                raw_pub_cs = json.loads(data.get("card_studio_published_json") or "{}")
            except Exception:
                raw_pub_cs = {}
            data["card_studio"] = (
                normalize_card_studio_config(raw_pub_cs)
                if raw_pub_cs
                else build_default_card_studio_config()
            )
            return data

    def upsert_business_profile(self, tenant_id: str, profile_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        target_id = _resolve_tenant_alias(tenant_id)
        if not self._check_tenant_exists(target_id):
            raise KeyError(f"Cannot manage business profile: Tenant '{target_id}' does not exist.")

        now = time.time()
        existing = self.get_business_profile(target_id)

        if existing:
            tagline = profile_data.get("tagline") if profile_data.get("tagline") is not None else existing.get("tagline", "")
            display_name = str(profile_data.get("display_name")).strip() if profile_data.get("display_name") is not None else existing.get("display_name", "")
            branch_name = str(profile_data.get("branch_name")).strip() if profile_data.get("branch_name") is not None else existing.get("branch_name", "")
            category = str(profile_data.get("category")).strip() if profile_data.get("category") is not None else existing.get("category", "")
            description = str(profile_data.get("description")).strip() if profile_data.get("description") is not None else existing.get("description", "")
            opening_hours = str(profile_data.get("opening_hours")).strip() if profile_data.get("opening_hours") is not None else existing.get("opening_hours", "")
            welcome_message = str(profile_data.get("welcome_message")).strip() if profile_data.get("welcome_message") is not None else existing.get("welcome_message", "")
            email = str(profile_data.get("email")).strip().lower() if profile_data.get("email") is not None else existing.get("email", "")
            phone_number = profile_data.get("phone_number") if profile_data.get("phone_number") is not None else existing.get("phone_number", "")
            website_url = _normalize_profile_url(profile_data.get("website_url") if profile_data.get("website_url") is not None else existing.get("website_url", ""))
            address = profile_data.get("address") if profile_data.get("address") is not None else existing.get("address", "")
            map_url = _normalize_profile_url(profile_data.get("map_url") if profile_data.get("map_url") is not None else existing.get("map_url", ""))
            whatsapp_url = _normalize_profile_url(profile_data.get("whatsapp_url") if profile_data.get("whatsapp_url") is not None else existing.get("whatsapp_url", ""))
            whatsapp_group_url = _normalize_profile_url(profile_data.get("whatsapp_group_url") if profile_data.get("whatsapp_group_url") is not None else existing.get("whatsapp_group_url", ""))
            instagram_url = _normalize_profile_url(profile_data.get("instagram_url") if profile_data.get("instagram_url") is not None else existing.get("instagram_url", ""))
            facebook_url = _normalize_profile_url(profile_data.get("facebook_url") if profile_data.get("facebook_url") is not None else existing.get("facebook_url", ""))
            youtube_url = _normalize_profile_url(profile_data.get("youtube_url") if profile_data.get("youtube_url") is not None else existing.get("youtube_url", ""))
            linkedin_url = _normalize_profile_url(profile_data.get("linkedin_url") if profile_data.get("linkedin_url") is not None else existing.get("linkedin_url", ""))
            logo_path = profile_data.get("logo_path") if profile_data.get("logo_path") is not None else existing.get("logo_path", "")
            cover_image_path = profile_data.get("cover_image_path") if profile_data.get("cover_image_path") is not None else existing.get("cover_image_path", "")
            background_preset = str(profile_data.get("background_preset") or "").strip() if profile_data.get("background_preset") is not None else existing.get("background_preset", "")
            overlay_opacity = float(profile_data["overlay_opacity"]) if profile_data.get("overlay_opacity") is not None else float(existing.get("overlay_opacity", 0.75))
            primary_accent = str(profile_data.get("primary_accent") or "").strip() if profile_data.get("primary_accent") is not None else existing.get("primary_accent", "#078BFF")

            if "custom_links" in profile_data and profile_data["custom_links"] is not None:
                custom_links_json = json.dumps(profile_data["custom_links"])
            else:
                custom_links_json = json.dumps(existing.get("custom_links", []))

            is_published = int(profile_data["is_published"]) if profile_data.get("is_published") is not None else int(existing.get("is_published", 0))
            show_review_button = int(profile_data["show_review_button"]) if profile_data.get("show_review_button") is not None else int(existing.get("show_review_button", 1))
            created_at = existing["created_at"]
        else:
            tagline = profile_data.get("tagline") or ""
            display_name = str(profile_data.get("display_name") or "").strip()
            branch_name = str(profile_data.get("branch_name") or "").strip()
            category = str(profile_data.get("category") or "").strip()
            description = str(profile_data.get("description") or "").strip()
            opening_hours = str(profile_data.get("opening_hours") or "").strip()
            welcome_message = str(profile_data.get("welcome_message") or "").strip()
            email = str(profile_data.get("email") or "").strip().lower()
            phone_number = profile_data.get("phone_number") or ""
            website_url = _normalize_profile_url(profile_data.get("website_url") or "")
            address = profile_data.get("address") or ""
            map_url = _normalize_profile_url(profile_data.get("map_url") or "")
            whatsapp_url = _normalize_profile_url(profile_data.get("whatsapp_url") or "")
            whatsapp_group_url = _normalize_profile_url(profile_data.get("whatsapp_group_url") or "")
            instagram_url = _normalize_profile_url(profile_data.get("instagram_url") or "")
            facebook_url = _normalize_profile_url(profile_data.get("facebook_url") or "")
            youtube_url = _normalize_profile_url(profile_data.get("youtube_url") or "")
            linkedin_url = _normalize_profile_url(profile_data.get("linkedin_url") or "")
            logo_path = profile_data.get("logo_path") or ""
            cover_image_path = profile_data.get("cover_image_path") or ""
            background_preset = str(profile_data.get("background_preset") or "").strip()
            overlay_opacity = float(profile_data.get("overlay_opacity", 0.75))
            primary_accent = str(profile_data.get("primary_accent") or "#078BFF").strip()
            custom_links_json = json.dumps(profile_data.get("custom_links") or [])
            is_published = int(profile_data.get("is_published", 0))
            show_review_button = int(profile_data.get("show_review_button", 1))
            created_at = now

        with transaction(self._connect) as db:
            db.execute(
                """
                INSERT INTO business_profiles (
                    tenant_id, tagline, display_name, category, branch_name, description, opening_hours, welcome_message,
                    email, phone_number, website_url, address, map_url,
                    whatsapp_url, whatsapp_group_url, instagram_url, facebook_url, youtube_url,
                    logo_path, cover_image_path, background_preset, overlay_opacity, primary_accent,
                    custom_links_json, is_published, show_review_button, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(tenant_id) DO UPDATE SET
                    tagline = excluded.tagline,
                    display_name = excluded.display_name,
                    category = excluded.category,
                    branch_name = excluded.branch_name,
                    description = excluded.description,
                    opening_hours = excluded.opening_hours,
                    welcome_message = excluded.welcome_message,
                    email = excluded.email,
                    phone_number = excluded.phone_number,
                    website_url = excluded.website_url,
                    address = excluded.address,
                    map_url = excluded.map_url,
                    whatsapp_url = excluded.whatsapp_url,
                    whatsapp_group_url = excluded.whatsapp_group_url,
                    instagram_url = excluded.instagram_url,
                    facebook_url = excluded.facebook_url,
                    youtube_url = excluded.youtube_url,
                    logo_path = excluded.logo_path,
                    cover_image_path = excluded.cover_image_path,
                    background_preset = excluded.background_preset,
                    overlay_opacity = excluded.overlay_opacity,
                    primary_accent = excluded.primary_accent,
                    custom_links_json = excluded.custom_links_json,
                    is_published = excluded.is_published,
                    show_review_button = excluded.show_review_button,
                    updated_at = excluded.updated_at
                """,
                (
                    target_id, tagline, display_name, category, branch_name, description, opening_hours, welcome_message,
                    email, phone_number, website_url, address, map_url,
                    whatsapp_url, whatsapp_group_url, instagram_url, facebook_url, youtube_url,
                    logo_path, cover_image_path, background_preset, overlay_opacity, primary_accent,
                    custom_links_json, is_published, show_review_button, created_at, now,
                ),
            )

            bp_cols = {r["name"] for r in db.execute("PRAGMA table_info(business_profiles)").fetchall()}
            if "linkedin_url" in bp_cols:
                db.execute("UPDATE business_profiles SET linkedin_url = ? WHERE tenant_id = ?", (linkedin_url, target_id))

            tenant_sync = {}
            if display_name:
                tenant_sync["business_name"] = display_name
            if category:
                tenant_sync["category"] = category
            if branch_name:
                tenant_sync["branch"] = branch_name
            if description:
                tenant_sync["description"] = description
            if tenant_sync:
                t_set = [f"{col} = ?" for col in tenant_sync.keys()]
                t_params = list(tenant_sync.values()) + [now, target_id]
                db.execute(f"UPDATE tenants SET {', '.join(t_set)}, updated_at = ? WHERE id = ?", t_params)

        return self.get_business_profile(target_id)

    def set_profile_published(self, tenant_id: str, is_published: bool) -> bool:
        target_id = _resolve_tenant_alias(tenant_id)
        now = time.time()
        with transaction(self._connect) as db:
            cur = db.execute(
                "UPDATE business_profiles SET is_published = ?, updated_at = ? WHERE tenant_id = ?",
                (1 if is_published else 0, now, target_id),
            )
            return cur.rowcount > 0

    def get_card_studio_state(self, tenant_id: str) -> Dict[str, Any]:
        from backend.app.core.templates.card_studio_catalog import (
            CARD_STUDIO_TEMPLATES,
            build_default_card_studio_config,
            get_card_design_options,
            normalize_card_studio_config,
        )

        target_id = _resolve_tenant_alias(tenant_id)
        tenant = self._get_tenant(target_id) if self._get_tenant else None
        if not tenant:
            raise LookupError(f"Tenant '{target_id}' not found.")
        profile = self.get_business_profile(target_id) or {}

        raw_draft = {}
        raw_pub = {}
        try:
            raw_draft = json.loads(profile.get("card_studio_draft_json") or "{}")
        except Exception:
            raw_draft = {}
        try:
            raw_pub = json.loads(profile.get("card_studio_published_json") or "{}")
        except Exception:
            raw_pub = {}

        draft_cfg = normalize_card_studio_config(raw_draft) if raw_draft else (
            normalize_card_studio_config(raw_pub) if raw_pub else build_default_card_studio_config()
        )
        pub_cfg = normalize_card_studio_config(raw_pub) if raw_pub else None
        has_unpublished = bool(raw_draft) and (draft_cfg != pub_cfg or bool(raw_draft.get("draft_profile")))

        draft_profile_overlay = raw_draft.get("draft_profile") if isinstance(raw_draft.get("draft_profile"), dict) else {}
        base_profile = {
            "display_name": profile.get("display_name") or tenant.get("business_name", ""),
            "category": profile.get("category") or tenant.get("category", ""),
            "description": profile.get("description") or tenant.get("description", ""),
            "tagline": profile.get("tagline", ""),
            "welcome_message": profile.get("welcome_message", ""),
            "opening_hours": profile.get("opening_hours", ""),
            "email": profile.get("email", ""),
            "phone_number": profile.get("phone_number", ""),
            "website_url": profile.get("website_url", ""),
            "address": profile.get("address", ""),
            "map_url": profile.get("map_url", ""),
            "whatsapp_url": profile.get("whatsapp_url", ""),
            "whatsapp_group_url": profile.get("whatsapp_group_url", ""),
            "instagram_url": profile.get("instagram_url", ""),
            "facebook_url": profile.get("facebook_url", ""),
            "youtube_url": profile.get("youtube_url", ""),
            "linkedin_url": profile.get("linkedin_url", ""),
            "logo_path": profile.get("logo_path", ""),
            "cover_image_path": profile.get("cover_image_path", ""),
            "primary_accent": profile.get("primary_accent") or tenant.get("primary_accent") or "#078BFF",
            "background_preset": profile.get("background_preset") or "default_navy",
            "overlay_opacity": float(profile.get("overlay_opacity") if profile.get("overlay_opacity") is not None else 0.75),
            "custom_links": profile.get("custom_links", []),
            "show_review_button": bool(profile.get("show_review_button", True)),
            "google_review_url": tenant.get("review_url", ""),
        }
        for k, v in draft_profile_overlay.items():
            if k in base_profile and v is not None:
                base_profile[k] = v

        docs = self._list_documents(target_id, published_only=False) if self._list_documents else []
        return {
            "business_id": target_id,
            "business_name": base_profile.get("display_name") or tenant.get("business_name", target_id),
            "slug": tenant.get("slug"),
            "category": base_profile.get("category") or tenant.get("category", ""),
            "is_published": bool(profile.get("is_published", False)),
            "has_unpublished_changes": has_unpublished,
            "profile": base_profile,
            "documents": docs,
            "draft_config": draft_cfg,
            "published_config": pub_cfg,
            "templates": CARD_STUDIO_TEMPLATES,
            "design_options": get_card_design_options(),
        }

    def save_card_studio_draft(
        self,
        tenant_id: str,
        profile_updates: Optional[Dict[str, Any]],
        studio_config: Dict[str, Any],
    ) -> Dict[str, Any]:
        from backend.app.core.templates.card_studio_catalog import normalize_card_studio_config

        target_id = _resolve_tenant_alias(tenant_id)
        if not self._check_tenant_exists(target_id):
            raise KeyError(f"Cannot manage business profile: Tenant '{target_id}' does not exist.")
        if not self.get_business_profile(target_id):
            self.upsert_business_profile(target_id, {"is_published": False})
        normalized = normalize_card_studio_config(studio_config)
        if profile_updates:
            normalized["draft_profile"] = dict(profile_updates)
        now = time.time()
        with transaction(self._connect) as db:
            bp_cols = {r["name"] for r in db.execute("PRAGMA table_info(business_profiles)").fetchall()}
            if "card_studio_draft_json" in bp_cols:
                db.execute(
                    "UPDATE business_profiles SET card_studio_draft_json = ?, updated_at = ? WHERE tenant_id = ?",
                    (json.dumps(normalized), now, target_id),
                )
        return self.get_card_studio_state(target_id)

    def publish_card_studio(
        self,
        tenant_id: str,
        profile_updates: Optional[Dict[str, Any]],
        studio_config: Dict[str, Any],
    ) -> Dict[str, Any]:
        from backend.app.core.templates.card_studio_catalog import normalize_card_studio_config

        target_id = _resolve_tenant_alias(tenant_id)
        normalized = normalize_card_studio_config(studio_config)
        updates = dict(profile_updates or {})
        updates["is_published"] = True
        self.upsert_business_profile(target_id, updates)
        now = time.time()
        serialized = json.dumps(normalized)
        with transaction(self._connect) as db:
            bp_cols = {r["name"] for r in db.execute("PRAGMA table_info(business_profiles)").fetchall()}
            if {"card_studio_draft_json", "card_studio_published_json"}.issubset(bp_cols):
                db.execute(
                    """
                    UPDATE business_profiles
                    SET card_studio_draft_json = ?,
                        card_studio_published_json = ?,
                        primary_accent = ?,
                        is_published = 1,
                        updated_at = ?
                    WHERE tenant_id = ?
                    """,
                    (
                        serialized,
                        serialized,
                        normalized["theme"].get("button_color") or normalized["theme"]["primary_color"],
                        now,
                        target_id,
                    ),
                )
        return self.get_card_studio_state(target_id)

    def reset_card_studio_default(
        self,
        tenant_id: str,
        template_id: str = "premium_minimal",
    ) -> Dict[str, Any]:
        from backend.app.core.templates.card_studio_catalog import build_default_card_studio_config

        target_id = _resolve_tenant_alias(tenant_id)
        if not self._check_tenant_exists(target_id):
            raise LookupError(f"Tenant '{target_id}' not found.")
        if not self.get_business_profile(target_id):
            self.upsert_business_profile(target_id, {})
        default_cfg = build_default_card_studio_config(template_id)
        now = time.time()
        with transaction(self._connect) as db:
            bp_cols = {r["name"] for r in db.execute("PRAGMA table_info(business_profiles)").fetchall()}
            if "card_studio_draft_json" in bp_cols:
                db.execute(
                    "UPDATE business_profiles SET card_studio_draft_json = ?, updated_at = ? WHERE tenant_id = ?",
                    (json.dumps(default_cfg), now, target_id),
                )
        return self.get_card_studio_state(target_id)

    def get_shared_business_profile(self, tenant_id: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve canonical Shared Business Profile from business_profiles,
        augmented with active entitlements from tenants.
        """
        target_id = _resolve_tenant_alias(tenant_id)
        with read_connection(self._connect) as db:
            row = db.execute("SELECT * FROM business_profiles WHERE tenant_id = ?", (target_id,)).fetchone()
            if not row:
                return None
            data = dict(row)

            t_row = db.execute("SELECT entitlements_json FROM tenants WHERE id = ?", (target_id,)).fetchone()
            entitlements: List[str] = []
            if t_row and t_row["entitlements_json"]:
                try:
                    raw_ents = json.loads(t_row["entitlements_json"])
                    if isinstance(raw_ents, list):
                        entitlements = [str(e) for e in raw_ents]
                except Exception:
                    entitlements = []

            return {
                "tenant_id": target_id,
                "display_name": data.get("display_name") or "",
                "category": data.get("category") or "",
                "branch_name": data.get("branch_name") or "",
                "description": data.get("description") or "",
                "tagline": data.get("tagline") or "",
                "logo_path": data.get("logo_path") or "",
                "phone_number": data.get("phone_number") or "",
                "email": data.get("email") or "",
                "address": data.get("address") or "",
                "website_url": data.get("website_url") or "",
                "opening_hours": data.get("opening_hours") or "",
                "map_url": data.get("map_url") or "",
                "brand_accent": data.get("brand_accent"),
                "timezone": data.get("timezone") or "Asia/Kolkata",
                "entitlements": entitlements,
                "created_at": float(data.get("created_at") or 0.0),
                "updated_at": float(data.get("updated_at") or 0.0),
            }

    def update_shared_business_profile(self, tenant_id: str, update_dict: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Update canonical Shared Business Profile in business_profiles atomically."""
        target_id = _resolve_tenant_alias(tenant_id)
        allowed_columns = {
            "display_name", "category", "branch_name", "description",
            "tagline", "phone_number", "email", "address",
            "website_url", "opening_hours", "map_url", "brand_accent", "timezone",
        }
        filtered = {k: v for k, v in update_dict.items() if k in allowed_columns}
        now = time.time()

        with transaction(self._connect) as db:
            existing = db.execute("SELECT tenant_id FROM business_profiles WHERE tenant_id = ?", (target_id,)).fetchone()
            if not existing:
                return None

            if filtered:
                set_clauses = [f"{col} = ?" for col in filtered.keys()]
                params = list(filtered.values()) + [now, target_id]
                query = f"UPDATE business_profiles SET {', '.join(set_clauses)}, updated_at = ? WHERE tenant_id = ?"
                db.execute(query, params)

                tenant_sync = {}
                if "display_name" in filtered and filtered["display_name"] is not None:
                    tenant_sync["business_name"] = filtered["display_name"]
                if "branch_name" in filtered and filtered["branch_name"] is not None:
                    tenant_sync["branch"] = filtered["branch_name"]
                if "category" in filtered and filtered["category"] is not None:
                    tenant_sync["category"] = filtered["category"]
                if "description" in filtered and filtered["description"] is not None:
                    tenant_sync["description"] = filtered["description"]
                if tenant_sync:
                    t_set = [f"{col} = ?" for col in tenant_sync.keys()]
                    t_params = list(tenant_sync.values()) + [now, target_id]
                    db.execute(f"UPDATE tenants SET {', '.join(t_set)}, updated_at = ? WHERE id = ?", t_params)

        return self.get_shared_business_profile(target_id)

    def update_shared_business_logo(self, tenant_id: str, logo_path: str) -> Optional[Dict[str, Any]]:
        """Update canonical logo_path on business_profiles atomically."""
        target_id = _resolve_tenant_alias(tenant_id)
        now = time.time()
        with transaction(self._connect) as db:
            cur = db.execute(
                "UPDATE business_profiles SET logo_path = ?, updated_at = ? WHERE tenant_id = ?",
                (logo_path, now, target_id),
            )
            if cur.rowcount == 0:
                return None
        return self.get_shared_business_profile(target_id)
