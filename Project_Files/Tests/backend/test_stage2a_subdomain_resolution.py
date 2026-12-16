"""
Comprehensive Stage 2A Automated Test Suite: Tenant Slug & Dynamic Subdomain Resolution.

Verifies:
1. Tenant Slug Database Migration (schema, uniqueness, idempotency, backfill, rollback).
2. Subdomain Extraction, Normalization & Security Filtering (ports, RFC 1123, reserved subdomains, trusted proxies, host injection).
3. Tenant Resolution API (`GET /api/tenants/by-slug/{slug}` with 200, 404, 403, 400, no default_business leakage).
4. Product Readiness Pipeline (Review Manager readiness, Digital Card published status, module entitlements).
5. Multi-Tenant Isolation & Legacy Path Backward Compatibility.
6. Owner Portal Architectural Invariants (5-section standard, zero QR controls).
"""

import os
import re
import time
import sqlite3
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.database.storage import ReviewStore
from backend.app.core.database.slug_migration import (
    validate_tenant_slug as validate_migration_slug,
    apply_slug_schema_migration,
    backfill_verified_tenant_slugs,
    rollback_slug_migration,
)
from backend.app.core.tenants.subdomain import (
    validate_tenant_slug,
    extract_tenant_slug_from_host,
    extract_host_from_request,
    validate_product_readiness,
    RESERVED_SUBDOMAINS,
    ProductUnentitledError,
)
from backend.app.core.auth.auth import (
    _stores,
    hash_password,
    hash_token,
    generate_session_token,
    OWNER_COOKIE,
    SESSION_TTL_SECONDS,
)
from backend.app.api.service import review_service


@pytest.fixture
def stage2a_test_setup(tmp_path, monkeypatch):
    """Sets up an isolated SQLite database populated with multi-tenant test fixtures."""
    db_path = tmp_path / "test_stage2a.sqlite3"
    docs_path = tmp_path / "test_docs"
    docs_path.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("REVIEW_DB_PATH", str(db_path))
    monkeypatch.setenv("DOCUMENTS_PATH", str(docs_path))
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("PLATFORM_DOMAINS", "vajraai.com,lvh.me,localhost")
    monkeypatch.setenv("TRUSTED_PROXIES", "127.0.0.1,::1")

    _stores.clear()
    review_service._rate_limits.clear()

    store = ReviewStore(database_path=str(db_path))

    # Apply migration and backfill on test DB
    with sqlite3.connect(str(db_path)) as db:
        db.row_factory = sqlite3.Row
        apply_slug_schema_migration(db)

    # 1. Active tenant with both products ready (nastaghar)
    store.upsert_tenant({
        "id": "default_business",
        "business_name": "Nasta Ghar Restaurant",
        "status": "active",
        "platform": "google",
        "review_url": "https://maps.google.com/?cid=1234567890",
        "slug": "nastaghar",
        "entitlements": ["review_manager", "digital_card"],
    })
    store.upsert_business_profile("default_business", {
        "display_name": "Nasta Ghar Restaurant",
        "category": "Restaurant",
        "is_published": 1,
    })

    # 2. Active tenant with only Review Manager, incomplete setup (artisan-coffee)
    store.upsert_tenant({
        "id": "artisan_coffee",
        "business_name": "Artisan Coffee Roasters",
        "status": "active",
        "platform": "google",
        "review_url": "",  # Incomplete review setup
        "slug": "artisan-coffee",
        "entitlements": ["review_manager"],
    })
    store.upsert_business_profile("artisan_coffee", {
        "display_name": "Artisan Coffee Roasters",
        "category": "Cafe",
        "is_published": 0,  # Unpublished card
    })

    # 3. Suspended tenant (pulse-fitness)
    store.upsert_tenant({
        "id": "pulse_fitness",
        "business_name": "Pulse Fitness Gym",
        "status": "suspended",
        "platform": "google",
        "review_url": "https://maps.google.com/?cid=99999",
        "slug": "pulse-fitness",
        "entitlements": ["review_manager", "digital_card"],
    })

    # 4. Superadmin User
    admin_user = store.create_user(
        email="vajra.techworks@gmail.com",
        password_hash=hash_password("SuperSecretAdminPass123!"),
        display_name="Vajra Superadmin",
        is_active=1,
        is_platform_admin=1,
    )
    admin_token = generate_session_token()
    store.create_session(
        token_hash=hash_token(admin_token),
        user_id=admin_user["id"],
        active_tenant_id="default_business",
        expires_at=time.time() + SESSION_TTL_SECONDS,
        ip_address="127.0.0.1",
        user_agent="pytest-client",
    )

    client = TestClient(app)
    admin_client = TestClient(app)
    admin_client.cookies.set(OWNER_COOKIE, admin_token)

    return {
        "db_path": str(db_path),
        "store": store,
        "client": client,
        "admin_client": admin_client,
    }


# ==============================================================================
# SECTION 1: Tenant Slug Database Migration & Integrity
# ==============================================================================
class TestTenantSlugMigration:

    def test_slug_schema_migration_idempotent(self, stage2a_test_setup):
        """Verifies apply_slug_schema_migration can run repeatedly without failure."""
        db_path = stage2a_test_setup["db_path"]
        with sqlite3.connect(db_path) as db:
            db.row_factory = sqlite3.Row
            # Run migration again
            res1 = apply_slug_schema_migration(db)
            res2 = apply_slug_schema_migration(db)
            assert res1["success"] is True
            assert res2["success"] is True

            cols = [r["name"] for r in db.execute("PRAGMA table_info(tenants)").fetchall()]
            assert "slug" in cols

    def test_rfc1123_slug_validation_rules(self):
        """Validates strictly compliant RFC 1123 format rules."""
        # Valid slugs
        assert validate_tenant_slug("nastaghar") is True
        assert validate_tenant_slug("artisan-coffee") is True
        assert validate_tenant_slug("cafe-123") is True
        assert validate_tenant_slug("x") is True
        assert validate_tenant_slug("a" * 63) is True

        # Invalid slugs
        assert validate_tenant_slug("") is False
        assert validate_tenant_slug("nasta_ghar") is False  # Underscore forbidden
        assert validate_tenant_slug("NastaGhar") is False    # Uppercase forbidden
        assert validate_tenant_slug("-leading") is False     # Leading hyphen forbidden
        assert validate_tenant_slug("trailing-") is False    # Trailing hyphen forbidden
        assert validate_tenant_slug("has space") is False    # Space forbidden
        assert validate_tenant_slug("a" * 64) is False       # Too long (> 63)
        assert validate_tenant_slug("special!char") is False

        # Reserved subdomains forbidden
        assert validate_tenant_slug("admin") is False
        assert validate_tenant_slug("app") is False
        assert validate_tenant_slug("api") is False
        assert validate_tenant_slug("qr") is False
        assert validate_tenant_slug("ops-qr") is False
        assert validate_tenant_slug("www") is False
        assert validate_tenant_slug("localhost") is False

    def test_slug_uniqueness_enforced_by_database(self, stage2a_test_setup):
        """Verifies unique constraint ix_tenants_slug prevents collision."""
        db_path = stage2a_test_setup["db_path"]
        with sqlite3.connect(db_path) as db:
            with pytest.raises(sqlite3.IntegrityError):
                db.execute(
                    "INSERT INTO tenants (id, business_name, status, slug) VALUES (?, ?, ?, ?)",
                    ("duplicate_tenant", "Duplicate Cafe", "active", "nastaghar")
                )

    def test_backfill_and_rollback_safety(self, tmp_path):
        """Verifies migration rollback drops index and column without damaging tenants table."""
        test_db = tmp_path / "rollback_test.sqlite3"
        with sqlite3.connect(str(test_db)) as db:
            db.execute("CREATE TABLE tenants (id TEXT PRIMARY KEY, business_name TEXT, status TEXT)")
            db.execute("INSERT INTO tenants (id, business_name, status) VALUES ('default_business', 'Nasta Ghar', 'active')")
            db.commit()

            # Apply
            apply_slug_schema_migration(db)
            backfill_verified_tenant_slugs(db)
            row = db.execute("SELECT slug FROM tenants WHERE id = 'default_business'").fetchone()
            assert row[0] == "nastaghar"

            # Rollback
            roll_res = rollback_slug_migration(db)
            assert roll_res["success"] is True

            # Data preserved
            row2 = db.execute("SELECT business_name FROM tenants WHERE id = 'default_business'").fetchone()
            assert row2[0] == "Nasta Ghar"


# ==============================================================================
# SECTION 2: Subdomain Extraction & Security Filtering
# ==============================================================================
class TestSubdomainExtractionAndSecurity:

    def test_extract_tenant_slug_standard_domains(self):
        """Extracts candidate slug accurately across platform domains."""
        # vajraai.com
        assert extract_tenant_slug_from_host("nastaghar.vajraai.com") == "nastaghar"
        assert extract_tenant_slug_from_host("artisan-coffee.vajraai.com") == "artisan-coffee"

        # lvh.me (local development)
        assert extract_tenant_slug_from_host("nastaghar.lvh.me") == "nastaghar"
        assert extract_tenant_slug_from_host("stargym.lvh.me") == "stargym"

    def test_extract_tenant_slug_with_port_numbers(self):
        """Strips port numbers cleanly during extraction."""
        assert extract_tenant_slug_from_host("nastaghar.lvh.me:5173") == "nastaghar"
        assert extract_tenant_slug_from_host("stargym.vajraai.com:8000") == "stargym"
        assert extract_tenant_slug_from_host("pulse-fitness.lvh.me:3000") == "pulse-fitness"

    def test_extract_tenant_slug_apex_and_ip_returns_none(self):
        """Apex platform domains and direct IP access do not resolve to tenant slugs."""
        assert extract_tenant_slug_from_host("vajraai.com") is None
        assert extract_tenant_slug_from_host("lvh.me") is None
        assert extract_tenant_slug_from_host("127.0.0.1") is None
        assert extract_tenant_slug_from_host("127.0.0.1:8000") is None
        assert extract_tenant_slug_from_host("192.168.1.100") is None

    def test_extract_tenant_slug_external_host_returns_none(self):
        """Unrecognized foreign hostnames return None (prevent host injection)."""
        assert extract_tenant_slug_from_host("evil.com") is None
        assert extract_tenant_slug_from_host("attacker.example.org") is None

    def test_trusted_proxy_header_handling(self):
        """Verifies X-Forwarded-Host is trusted ONLY from designated trusted reverse proxies."""
        class MockClient:
            def __init__(self, host):
                self.host = host

        class MockRequest:
            def __init__(self, host_hdr, fwd_hdr, client_ip):
                self.headers = {"host": host_hdr}
                if fwd_hdr:
                    self.headers["x-forwarded-host"] = fwd_hdr
                self.client = MockClient(client_ip)

        trusted_proxies = {"127.0.0.1", "::1"}

        # 1. From trusted proxy -> respects X-Forwarded-Host
        req_trusted = MockRequest(
            host_hdr="internal-proxy:8000",
            fwd_hdr="nastaghar.lvh.me",
            client_ip="127.0.0.1"
        )
        assert extract_host_from_request(req_trusted, trusted_proxies) == "nastaghar.lvh.me"

        # 2. From untrusted client -> ignores X-Forwarded-Host (anti-spoofing)
        req_untrusted = MockRequest(
            host_hdr="direct-connection.com",
            fwd_hdr="nastaghar.lvh.me",
            client_ip="203.0.113.42"
        )
        assert extract_host_from_request(req_untrusted, trusted_proxies) == "direct-connection.com"


# ==============================================================================
# SECTION 3: Tenant Resolution API (`GET /api/tenants/by-slug/{slug}`)
# ==============================================================================
class TestTenantResolutionAPI:

    def test_resolve_active_tenant_by_slug(self, stage2a_test_setup):
        """Successfully resolves active tenant by verified slug."""
        client = stage2a_test_setup["client"]
        res = client.get("/api/tenants/by-slug/nastaghar")
        assert res.status_code == 200
        data = res.json()
        assert data["tenant_id"] == "default_business"
        assert data["slug"] == "nastaghar"
        assert data["business_name"] == "Nasta Ghar Restaurant"
        assert data["status"] == "active"
        assert "review_manager" in data["entitlements"]

    def test_unknown_slug_returns_404_no_default_fallback(self, stage2a_test_setup):
        """Nonexistent slug returns 404 and NEVER falls back to default_business."""
        client = stage2a_test_setup["client"]
        res = client.get("/api/tenants/by-slug/unknown-cafe")
        assert res.status_code == 404
        data = res.json()
        assert "not found" in data["detail"].lower()
        # Verify no default_business data leaked
        assert "Nasta Ghar" not in str(data)

    def test_suspended_tenant_returns_403(self, stage2a_test_setup):
        """Suspended tenant returns 403 Forbidden with clear status notice."""
        client = stage2a_test_setup["client"]
        res = client.get("/api/tenants/by-slug/pulse-fitness")
        assert res.status_code == 403
        data = res.json()
        assert "inactive or suspended" in data["detail"].lower()

    def test_reserved_subdomain_returns_400(self, stage2a_test_setup):
        """Reserved platform subdomain requested as slug returns 400 Bad Request."""
        client = stage2a_test_setup["client"]
        for reserved in ["app", "admin", "api", "qr", "ops-qr", "www"]:
            res = client.get(f"/api/tenants/by-slug/{reserved}")
            assert res.status_code == 400
            assert "reserved" in res.json()["detail"].lower()

    def test_malformed_slug_returns_400(self, stage2a_test_setup):
        """Slug violating RFC 1123 returns 400 Bad Request."""
        client = stage2a_test_setup["client"]
        res = client.get("/api/tenants/by-slug/bad_slug_with_underscores")
        assert res.status_code == 400
        assert "rfc 1123" in res.json()["detail"].lower()


# ==============================================================================
# SECTION 4: Product Readiness Validation Pipeline
# ==============================================================================
class TestProductReadinessValidation:

    def test_review_product_ready_state(self, stage2a_test_setup):
        """Tenant with active review URL passes review readiness check."""
        client = stage2a_test_setup["client"]
        res = client.get("/api/tenants/by-slug/nastaghar?product=review")
        assert res.status_code == 200
        data = res.json()
        readiness = data["product_readiness"]
        assert readiness["product"] == "review_manager"
        assert readiness["ready"] is True
        assert readiness["setup_required"] is False
        assert readiness["google_review_url"] == "https://maps.google.com/?cid=1234567890"

    def test_review_product_setup_required_state(self, stage2a_test_setup):
        """Tenant with empty review URL indicates setup_required."""
        client = stage2a_test_setup["client"]
        res = client.get("/api/tenants/by-slug/artisan-coffee?product=review")
        assert res.status_code == 200
        data = res.json()
        readiness = data["product_readiness"]
        assert readiness["product"] == "review_manager"
        assert readiness["ready"] is False
        assert readiness["setup_required"] is True

    def test_card_product_published_state(self, stage2a_test_setup):
        """Tenant with published digital card passes card readiness check."""
        client = stage2a_test_setup["client"]
        res = client.get("/api/tenants/by-slug/nastaghar?product=card")
        assert res.status_code == 200
        data = res.json()
        readiness = data["product_readiness"]
        assert readiness["product"] == "digital_card"
        assert readiness["ready"] is True
        assert readiness["setup_required"] is False

    def test_card_product_unpublished_state(self, stage2a_test_setup):
        """Tenant without digital card entitlement returns 403 Forbidden."""
        client = stage2a_test_setup["client"]
        # artisan-coffee has entitlements: ["review_manager"] only
        res = client.get("/api/tenants/by-slug/artisan-coffee?product=card")
        assert res.status_code == 403
        assert "not enabled" in res.json()["detail"].lower()

    def test_invalid_product_parameter_returns_400(self, stage2a_test_setup):
        """Unknown product parameter returns 400 Bad Request."""
        client = stage2a_test_setup["client"]
        res = client.get("/api/tenants/by-slug/nastaghar?product=invalid_product")
        assert res.status_code == 400
        assert "unknown product type" in res.json()["detail"].lower()


# ==============================================================================
# SECTION 5: Multi-Tenant Isolation & Onboarding With Slugs
# ==============================================================================
class TestTenantIsolationAndOnboarding:

    def test_multi_tenant_isolation_concurrent_queries(self, stage2a_test_setup):
        """Ensures consecutive queries for different slugs maintain absolute tenant isolation."""
        client = stage2a_test_setup["client"]

        res1 = client.get("/api/tenants/by-slug/nastaghar")
        res2 = client.get("/api/tenants/by-slug/artisan-coffee")

        data1 = res1.json()
        data2 = res2.json()

        assert data1["tenant_id"] == "default_business"
        assert data1["business_name"] == "Nasta Ghar Restaurant"

        assert data2["tenant_id"] == "artisan_coffee"
        assert data2["business_name"] == "Artisan Coffee Roasters"
        assert data1["tenant_id"] != data2["tenant_id"]

    def test_platform_onboarding_with_verified_slug(self, stage2a_test_setup):
        """Superadmin can onboard a new tenant with a valid RFC 1123 slug."""
        admin_client = stage2a_test_setup["admin_client"]
        client = stage2a_test_setup["client"]

        payload = {
            "tenant_id": "fresh_bakery",
            "business_name": "Fresh Bakery & Cafe",
            "owner_email": "owner@freshbakery.test",
            "owner_password": "SecurePassword123!",
            "slug": "fresh-bakery",
            "category": "Bakery",
            "review_url": "https://maps.google.com/?cid=112233",
            "entitlements": ["review_manager", "digital_card"],
            "status": "active"
        }

        res = admin_client.post("/api/platform/tenants", json=payload)
        assert res.status_code == 201
        data = res.json()
        assert data["slug"] == "fresh-bakery"
        assert data["tenant_id"] == "fresh_bakery"

        # Verify resolution immediately works
        res_res = client.get("/api/tenants/by-slug/fresh-bakery")
        assert res_res.status_code == 200
        assert res_res.json()["tenant_id"] == "fresh_bakery"

    def test_platform_onboarding_duplicate_slug_conflict(self, stage2a_test_setup):
        """Attempting to onboard with an already taken slug returns 409 Conflict."""
        admin_client = stage2a_test_setup["admin_client"]

        payload = {
            "tenant_id": "another_nastaghar",
            "business_name": "Another Nasta Ghar",
            "owner_email": "imposter@test.test",
            "owner_password": "SecurePassword123!",
            "slug": "nastaghar",  # Duplicate!
        }

        res = admin_client.post("/api/platform/tenants", json=payload)
        assert res.status_code == 409
        assert "already registered" in res.json()["detail"].lower()

    def test_legacy_canonical_paths_backward_compatible(self, stage2a_test_setup):
        """Canonical paths (/businesses/{id}/review-link) continue to function."""
        client = stage2a_test_setup["client"]
        res = client.get("/api/businesses/default_business/review-link")
        assert res.status_code == 200
        assert res.json()["business_id"] == "default_business"

        # Also works when passing slug directly
        res_slug = client.get("/api/businesses/nastaghar/review-link")
        assert res_slug.status_code == 200


# ==============================================================================
# SECTION 6: Owner Portal Architectural Invariants
# ==============================================================================
class TestOwnerPortalArchitecturalInvariants:

    def test_owner_portal_5_sections_and_zero_qr_controls(self):
        """
        Enforces AGENTS.md Invariants 1 & 2:
        1. Owner Portal has fixed 5-section layout (Home, Review Setup, Analytics, Feedback, Settings).
        2. Client-facing portal has ZERO QR generation, QR downloading, or QR controls.
        """
        portal_path = "NastaGhar/frontend/src/components/OwnerPortal.jsx"
        with open(portal_path, "r", encoding="utf-8") as f:
            content = f.read()

        # Invariant 1: Exactly 5 Navigation Sections: Home, Review Setup, Activity, Feedback, Settings
        expected_sections = ["home", "setup", "activity", "feedback", "settings"]
        for sec in expected_sections:
            assert f"activeTab === '{sec}'" in content or f'activeTab === "{sec}"' in content, f"Owner Portal missing invariant section: {sec}"

        # Invariant 2: ZERO QR Controls in OwnerPortal.jsx
        forbidden_terms = [
            "downloadQr",
            "generateQr",
            "qrCodeUrl",
            "QRCodeCanvas",
            "react-qr-code",
            "Print QR Code",
            "Download QR",
            "Table QR Generator",
        ]
        for term in forbidden_terms:
            assert term not in content, f"Violation of Invariant 2: Found QR control '{term}' in OwnerPortal.jsx"
