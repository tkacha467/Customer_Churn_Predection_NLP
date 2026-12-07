"""Stage 2B unit tests: domain repositories, ReviewStore facade compatibility, and tenant isolation."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from backend.app.core.database.storage import ReviewStore


def test_repositories_and_facade_end_to_end(tmp_path: Path):
    db_path = tmp_path / "repo_test.sqlite3"
    store = ReviewStore(database_path=str(db_path))

    # 1. TenantRepository
    t1 = store.tenant_repo.upsert_tenant({
        "id": "tenant_alpha",
        "business_name": "Alpha Cafe",
        "slug": "alpha-cafe",
        "category": "Cafe",
        "status": "active",
    })
    t2 = store.tenant_repo.upsert_tenant({
        "id": "tenant_beta",
        "business_name": "Beta Bistro",
        "slug": "beta-bistro",
        "category": "Restaurant",
        "status": "active",
    })
    assert t1["id"] == "tenant_alpha"
    assert store.get_tenant("alpha-cafe")["id"] == "tenant_alpha"
    assert store.get_tenant("beta-bistro")["id"] == "tenant_beta"
    assert store.tenant_repo.resolve_tenant_id("tenant_beta") == "tenant_beta"

    # 2. UserRepository
    u1 = store.user_repo.create_user("alpha@example.com", "hash1", "Alpha Owner")
    assert u1 is not None
    assert store.user_repo.update_user_password(u1["id"], "hash2") is True
    assert store.get_user_by_id(u1["id"])["password_hash"] == "hash2"
    m1 = store.user_repo.add_membership(u1["id"], "tenant_alpha", role="owner")
    assert m1["tenant_id"] == "tenant_alpha"
    assert len(store.list_user_memberships(u1["id"])) == 1

    # 3. SessionRepository
    sess = store.session_repo.create_session(
        token_hash="tok_alpha_1",
        user_id=u1["id"],
        active_tenant_id="tenant_alpha",
        expires_at=time.time() + 3600,
    )
    assert sess["active_tenant_id"] == "tenant_alpha"
    assert store.revoke_session("tok_alpha_1") is True
    assert store.get_session("tok_alpha_1")["revoked_at"] is not None

    rs = store.session_repo.create_review_session("rs_1", "tenant_alpha", table_number="T4")
    assert rs["tenant_id"] == "tenant_alpha"
    assert store.get_review_session("rs_1")["table_number"] == "T4"

    # 4. AnalyticsRepository (strict tenant scoping)
    store.analytics_repo.add_event(
        {"event_id": "ev_a", "event_name": "session_created", "timestamp": time.time()},
        tenant_id="tenant_alpha",
    )
    store.analytics_repo.add_event(
        {"event_id": "ev_b", "event_name": "session_created", "timestamp": time.time()},
        tenant_id="tenant_beta",
    )
    assert [e["event_id"] for e in store.list_events("tenant_alpha")] == ["ev_a"]
    assert [e["event_id"] for e in store.list_events("tenant_beta")] == ["ev_b"]

    store.analytics_repo.add_ticket(
        {"ticket_id": "tk_a", "timestamp": time.time(), "status": "OPEN"},
        tenant_id="tenant_alpha",
    )
    assert store.ticket_count("tenant_alpha") == 1
    assert store.ticket_count("tenant_beta") == 0
    # Cross-tenant ticket status update must fail
    assert store.update_ticket_status("tk_a", "RESOLVED", tenant_id="tenant_beta") is False
    assert store.update_ticket_status("tk_a", "RESOLVED", tenant_id="tenant_alpha") is True

    # 5. DigitalCardRepository & DocumentRepository (strict tenant scoping)
    prof = store.digital_card_repo.upsert_business_profile("tenant_alpha", {
        "display_name": "Alpha Cafe Updated",
        "is_published": True,
    })
    assert prof["display_name"] == "Alpha Cafe Updated"
    assert store.get_business_profile("tenant_beta") is None

    doc = store.document_repo.add_tenant_document({
        "id": "doc_a1",
        "tenant_id": "tenant_alpha",
        "display_name": "Alpha Menu",
        "original_filename": "menu.pdf",
        "stored_filename": "doc_a1.pdf",
        "file_size_bytes": 1234,
        "sha256_hash": "abc",
    })
    assert doc["tenant_id"] == "tenant_alpha"
    assert store.get_tenant_document("tenant_beta", "doc_a1") is None
    assert len(store.list_tenant_documents("tenant_alpha")) == 1
    assert len(store.list_tenant_documents("tenant_beta")) == 0

    # 6. Tenant suspension & removal via TenantRepository
    with pytest.raises(ValueError, match="Suspend this account before removing it"):
        store.remove_tenant("tenant_alpha", "admin@vajra.ai", "admin_1")

    store.upsert_tenant({"id": "tenant_alpha", "business_name": "Alpha Cafe Updated", "status": "suspended"})
    removed = store.remove_tenant("tenant_alpha", "admin@vajra.ai", "admin_1")
    assert removed["status"] == "removed"
    assert all(t["id"] != "tenant_alpha" for t in store.list_tenants(include_removed=False))
    restored = store.restore_tenant("tenant_alpha", "admin@vajra.ai", "admin_1")
    assert restored["status"] == "suspended"
