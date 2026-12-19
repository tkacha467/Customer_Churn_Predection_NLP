"""SQLite persistence facade for multi-tenant identity, review analytics, and private diner feedback."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from backend.app.core.database.analytics_repository import AnalyticsRepository
from backend.app.core.database.connection import DatabaseConnectionFactory
from backend.app.core.database.database_config import (
    DatabaseConfig,
    assert_not_production_db,
    set_secure_file_permissions,
)
from backend.app.core.database.digital_card_repository import DigitalCardRepository
from backend.app.core.database.document_repository import DocumentRepository
from backend.app.core.database.schema import (
    init_dev_test_db,
    seed_initial_tenants,
    validate_authoritative_schema,
)
from backend.app.core.database.session_repository import SessionRepository
from backend.app.core.database.tenant_repository import TenantRepository
from backend.app.core.database.transaction import transaction
from backend.app.core.database.user_repository import UserRepository


def _normalize_profile_url(url: Optional[str]) -> str:
    if not url:
        return ""
    s = str(url).strip()
    if not s:
        return ""
    if not s.startswith(("http://", "https://")):
        return f"https://{s}"
    return s


def normalize_tenant_id(tenant_id: Optional[str]) -> Optional[str]:
    """Authoritative tenant mapping: resolves default aliases, preserves valid tenant strings, maps empties to None."""
    if not tenant_id:
        return None
    tid = str(tenant_id).strip()
    if not tid:
        return None
    if tid in ("default_business", "nasta_ghar", "nasta-ghar"):
        return "default_business"
    return tid


class ReviewStore:
    """Backward-compatible facade delegating persistence operations to domain repositories."""

    def __init__(self, database_path: str | None = None):
        config = DatabaseConfig.resolve(database_path)
        env = config.environment
        self.path = config.db_path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn_factory = DatabaseConnectionFactory(self.path, timeout=config.timeout, foreign_keys=True)
        db_exists_before = self.path.exists()
        with self._transaction() as db:
            if env in ("test", "testing", "dev", "development"):
                self._init_dev_test_db(db)
            else:
                self._validate_authoritative_schema(db, env)

        # SEC-03: Apply secure permissions (0600) to newly created database files,
        # and safely correct dev/test databases. Never unsafely mutate existing production/staging files.
        if not db_exists_before or env in ("test", "testing", "dev", "development"):
            set_secure_file_permissions(self.path)
            for suffix in ("-wal", "-shm"):
                wal_or_shm = self.path.parent / (self.path.name + suffix)
                if wal_or_shm.exists():
                    set_secure_file_permissions(wal_or_shm)

        # Domain repositories (use lambda so runtime monkeypatching of store._connect works)
        connect_proxy = lambda: self._connect()
        self.tenant_repo = TenantRepository(connect_proxy)
        self.user_repo = UserRepository(connect_proxy)
        self.session_repo = SessionRepository(connect_proxy)
        self.analytics_repo = AnalyticsRepository(connect_proxy)
        self.document_repo = DocumentRepository(connect_proxy, tenant_exists_fn=self.tenant_repo.tenant_exists)
        self.digital_card_repo = DigitalCardRepository(
            connect_proxy,
            get_tenant_fn=self.tenant_repo.get_tenant,
            tenant_exists_fn=self.tenant_repo.tenant_exists,
            list_documents_fn=self.document_repo.list_tenant_documents,
        )

        from backend.app.core.database.template_storage import TemplateRepository
        self.template_repo = TemplateRepository(connect_proxy)
        from backend.app.core.database.review_studio_storage import ReviewStudioRepository
        self.studio_repo = ReviewStudioRepository(connect_proxy)
        from backend.app.core.database.review_content_storage import ReviewContentRepository
        self.content_repo = ReviewContentRepository(connect_proxy)

    def _init_dev_test_db(self, db) -> None:
        init_dev_test_db(db, seed_fn=self._seed_initial_tenants)

    def _validate_authoritative_schema(self, db, env: str) -> None:
        validate_authoritative_schema(db, env, self.path)

    def _validate_template_subsystem_schema(self, db, env: str) -> None:
        from backend.app.core.database.template_storage import validate_strict_template_schema
        validate_strict_template_schema(db, env, str(self.path))

    def _seed_initial_tenants(self, db):
        seed_initial_tenants(db)

    def _connect(self):
        return self._conn_factory()

    def _transaction(self, *, immediate: bool = False):
        return transaction(self._connect, immediate=immediate)

    # ---------------------------------------------------------
    # Tenant Operations (delegated to TenantRepository)
    # ---------------------------------------------------------
    def get_tenant(self, tenant_id: str) -> Optional[Dict[str, Any]]:
        return self.tenant_repo.get_tenant(tenant_id)

    def get_tenant_by_domain(self, domain: str) -> Optional[Dict[str, Any]]:
        return self.tenant_repo.get_tenant_by_domain(domain)

    def get_tenant_by_slug(self, slug: str, active_only: bool = False) -> Optional[Dict[str, Any]]:
        return self.tenant_repo.get_tenant_by_slug(slug, active_only=active_only)

    def slug_exists(self, slug: str) -> bool:
        return self.tenant_repo.slug_exists(slug)

    def resolve_tenant_id(self, identifier: str) -> Optional[str]:
        return self.tenant_repo.resolve_tenant_id(identifier)

    def tenant_exists(self, tenant_id: str) -> bool:
        return self.tenant_repo.tenant_exists(tenant_id)

    def list_tenants(self, include_removed: bool = False) -> List[Dict[str, Any]]:
        return self.tenant_repo.list_tenants(include_removed=include_removed)

    def list_removed_tenants(self) -> List[Dict[str, Any]]:
        return self.tenant_repo.list_removed_tenants()

    def remove_tenant(
        self,
        tenant_id: str,
        admin_email: str,
        admin_user_id: str,
        on_before_commit: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> Dict[str, Any]:
        return self.tenant_repo.remove_tenant(
            tenant_id=tenant_id,
            admin_email=admin_email,
            admin_user_id=admin_user_id,
            on_before_commit=on_before_commit,
        )

    def restore_tenant(
        self,
        tenant_id: str,
        admin_email: str,
        admin_user_id: str,
        on_before_commit: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> Dict[str, Any]:
        return self.tenant_repo.restore_tenant(
            tenant_id=tenant_id,
            admin_email=admin_email,
            admin_user_id=admin_user_id,
            on_before_commit=on_before_commit,
        )

    def get_tenant_admin_details(self, tenant_id: str) -> Optional[Dict[str, Any]]:
        return self.tenant_repo.get_tenant_admin_details(tenant_id)

    def upsert_tenant(self, tenant_data: Dict[str, Any]) -> Dict[str, Any]:
        return self.tenant_repo.upsert_tenant(tenant_data)

    # ---------------------------------------------------------
    # User & Membership Operations (delegated to UserRepository)
    # ---------------------------------------------------------
    def create_user(
        self,
        email: str,
        password_hash: str,
        display_name: str = "",
        is_active: int = 1,
        is_platform_admin: int = 0,
    ) -> Dict[str, Any]:
        return self.user_repo.create_user(
            email=email,
            password_hash=password_hash,
            display_name=display_name,
            is_active=is_active,
            is_platform_admin=is_platform_admin,
        )

    def get_user_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        return self.user_repo.get_user_by_email(email)

    def get_user_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        return self.user_repo.get_user_by_id(user_id)

    def update_user_password(self, user_id: str, new_password_hash: str) -> bool:
        return self.user_repo.update_user_password(user_id, new_password_hash)

    def reset_admin_password(self, user_id: str, email: str, old_hash: str, new_hash: str) -> bool:
        return self.user_repo.reset_admin_password(user_id, email, old_hash, new_hash)

    def set_user_active(self, user_id: str, is_active: bool) -> bool:
        return self.user_repo.set_user_active(user_id, is_active)

    def add_membership(self, user_id: str, tenant_id: str, role: str = "manager") -> Dict[str, Any]:
        return self.user_repo.add_membership(user_id, tenant_id, role=role)

    def get_membership(self, user_id: str, tenant_id: str) -> Optional[Dict[str, Any]]:
        return self.user_repo.get_membership(user_id, tenant_id)

    def list_user_memberships(self, user_id: str) -> List[Dict[str, Any]]:
        return self.user_repo.list_user_memberships(user_id)

    def remove_membership(self, user_id: str, tenant_id: str) -> bool:
        return self.user_repo.remove_membership(user_id, tenant_id)

    # ---------------------------------------------------------
    # Session Operations (delegated to SessionRepository)
    # ---------------------------------------------------------
    def create_session(
        self,
        token_hash: str,
        user_id: str,
        active_tenant_id: str,
        expires_at: float,
        ip_address: str = "",
        user_agent: str = "",
        expected_password_hash: str | None = None,
        *,
        session_id: str = "",
        session_scope: str = "owner",
        last_activity_at: float | None = None,
        absolute_expires_at: float | None = None,
        refresh_token_hash: str = "",
    ) -> Optional[Dict[str, Any]]:
        return self.session_repo.create_session(
            token_hash=token_hash,
            user_id=user_id,
            active_tenant_id=active_tenant_id,
            expires_at=expires_at,
            ip_address=ip_address,
            user_agent=user_agent,
            expected_password_hash=expected_password_hash,
            session_id=session_id,
            session_scope=session_scope,
            last_activity_at=last_activity_at,
            absolute_expires_at=absolute_expires_at,
            refresh_token_hash=refresh_token_hash,
        )

    def get_session(self, token_hash: str) -> Optional[Dict[str, Any]]:
        return self.session_repo.get_session(token_hash)

    def get_session_by_refresh_token(self, refresh_token_hash: str) -> Optional[Dict[str, Any]]:
        return self.session_repo.get_session_by_refresh_token(refresh_token_hash)

    def touch_session_activity(self, token_hash: str, last_activity_at: float, expires_at: float) -> bool:
        return self.session_repo.touch_session_activity(token_hash, last_activity_at, expires_at)

    def rotate_session_tokens(
        self,
        old_token_hash: str,
        new_token_hash: str,
        new_refresh_token_hash: str,
        new_expires_at: float,
        last_activity_at: float,
    ) -> bool:
        return self.session_repo.rotate_session_tokens(
            old_token_hash, new_token_hash, new_refresh_token_hash, new_expires_at, last_activity_at
        )

    def update_session_active_tenant(self, token_hash: str, new_tenant_id: str) -> bool:
        return self.session_repo.update_session_active_tenant(token_hash, new_tenant_id)

    def revoke_session(self, token_hash: str, reason: str = "") -> bool:
        return self.session_repo.revoke_session(token_hash, reason=reason)

    def revoke_session_family(self, session_id: str, reason: str = "") -> int:
        return self.session_repo.revoke_session_family(session_id, reason=reason)

    def revoke_all_user_sessions(self, user_id: str, reason: str = "") -> int:
        return self.session_repo.revoke_all_user_sessions(user_id, reason=reason)

    def clean_expired_sessions(self) -> int:
        return self.session_repo.clean_expired_sessions()

    def create_review_session(
        self,
        session_id: str,
        tenant_id: str,
        traffic_source: str = "customer",
        table_number: Optional[str] = None,
        dining_type: Optional[str] = None,
        ttl_seconds: float = 86400.0,
    ) -> Dict[str, Any]:
        return self.session_repo.create_review_session(
            session_id=session_id,
            tenant_id=tenant_id,
            traffic_source=traffic_source,
            table_number=table_number,
            dining_type=dining_type,
            ttl_seconds=ttl_seconds,
        )

    def get_review_session(self, session_id: str, check_expiry: bool = True) -> Optional[Dict[str, Any]]:
        return self.session_repo.get_review_session(session_id, check_expiry=check_expiry)

    # ---------------------------------------------------------
    # Analytics & Private Tickets (delegated to AnalyticsRepository)
    # ---------------------------------------------------------
    def add_event(
        self,
        event: dict[str, Any],
        tenant_id: str | None = None,
        traffic_source: str = "customer",
    ) -> dict[str, Any]:
        return self.analytics_repo.add_event(event, tenant_id=tenant_id, traffic_source=traffic_source)

    def list_events(self, business_id: str | None = None) -> list[dict[str, Any]]:
        return self.analytics_repo.list_events(business_id=business_id)

    def list_preview_events(self, business_id: str | None = None) -> list[dict[str, Any]]:
        return self.analytics_repo.list_preview_events(business_id=business_id)

    def add_ticket(self, ticket: dict[str, Any], tenant_id: str | None = None) -> None:
        self.analytics_repo.add_ticket(ticket, tenant_id=tenant_id)

    def list_tickets(self, business_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        return self.analytics_repo.list_tickets(business_id=business_id, limit=limit)

    def ticket_count(self, business_id: str | None = None) -> int:
        return self.analytics_repo.ticket_count(business_id=business_id)

    def update_ticket_status(self, ticket_id: str, status: str, tenant_id: str | None = None) -> bool:
        return self.analytics_repo.update_ticket_status(ticket_id, status, tenant_id=tenant_id)

    # ---------------------------------------------------------
    # Digital Card & Shared Business Profile (delegated to DigitalCardRepository)
    # ---------------------------------------------------------
    def get_business_profile(self, tenant_id: str) -> Optional[Dict[str, Any]]:
        return self.digital_card_repo.get_business_profile(tenant_id)

    def upsert_business_profile(self, tenant_id: str, profile_data: Dict[str, Any]) -> Dict[str, Any]:
        return self.digital_card_repo.upsert_business_profile(tenant_id, profile_data)

    def set_profile_published(self, tenant_id: str, is_published: bool) -> bool:
        return self.digital_card_repo.set_profile_published(tenant_id, is_published)

    def get_card_studio_state(self, tenant_id: str) -> Dict[str, Any]:
        return self.digital_card_repo.get_card_studio_state(tenant_id)

    def save_card_studio_draft(
        self,
        tenant_id: str,
        profile_updates: Optional[Dict[str, Any]],
        studio_config: Dict[str, Any],
    ) -> Dict[str, Any]:
        return self.digital_card_repo.save_card_studio_draft(tenant_id, profile_updates, studio_config)

    def publish_card_studio(
        self,
        tenant_id: str,
        profile_updates: Optional[Dict[str, Any]],
        studio_config: Dict[str, Any],
    ) -> Dict[str, Any]:
        return self.digital_card_repo.publish_card_studio(tenant_id, profile_updates, studio_config)

    def reset_card_studio_default(
        self,
        tenant_id: str,
        template_id: str = "premium_minimal",
    ) -> Dict[str, Any]:
        return self.digital_card_repo.reset_card_studio_default(tenant_id, template_id=template_id)

    def get_shared_business_profile(self, tenant_id: str) -> Optional[Dict[str, Any]]:
        return self.digital_card_repo.get_shared_business_profile(tenant_id)

    def update_shared_business_profile(self, tenant_id: str, update_dict: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return self.digital_card_repo.update_shared_business_profile(tenant_id, update_dict)

    def update_shared_business_logo(self, tenant_id: str, logo_path: str) -> Optional[Dict[str, Any]]:
        return self.digital_card_repo.update_shared_business_logo(tenant_id, logo_path)

    # ---------------------------------------------------------
    # Tenant Document Operations (delegated to DocumentRepository)
    # ---------------------------------------------------------
    def add_tenant_document(self, doc_data: Dict[str, Any]) -> Dict[str, Any]:
        return self.document_repo.add_tenant_document(doc_data)

    def get_tenant_document(self, tenant_id: str, document_id: str) -> Optional[Dict[str, Any]]:
        return self.document_repo.get_tenant_document(tenant_id, document_id)

    def get_document_by_id(self, document_id: str) -> Optional[Dict[str, Any]]:
        return self.document_repo.get_document_by_id(document_id)

    def list_tenant_documents(self, tenant_id: str, published_only: bool = False) -> List[Dict[str, Any]]:
        return self.document_repo.list_tenant_documents(tenant_id, published_only=published_only)

    def delete_tenant_document(self, tenant_id: str, document_id: str) -> bool:
        return self.document_repo.delete_tenant_document(tenant_id, document_id)

    def set_document_published(self, tenant_id: str, document_id: str, is_published: bool) -> bool:
        return self.document_repo.set_document_published(tenant_id, document_id, is_published)

    def update_tenant_document(
        self,
        tenant_id: str,
        document_id: str,
        updates: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        return self.document_repo.update_tenant_document(tenant_id, document_id, updates)
