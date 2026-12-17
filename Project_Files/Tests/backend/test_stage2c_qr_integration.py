"""
Stage 2C Integration Test Suite: Product C (QR System) Integration into VAJRA AI.
Tests:
1. QRServiceClient canonical slug resolution and strict validation.
2. QRServiceClient destination URL builder (RFC 1123, product paths, dev/prod schemes).
3. M2M client operations (allocate, list, deactivate, reassign, asset streaming).
4. Error translation (401/403, 404, 422, 503 inventory, network timeout).
5. VAJRA AI API endpoints (/api/tenants/{tenant_id}/qr/...).
6. Auto-provisioning on first demand for Digital Card and Review QR.
7. Cross-tenant isolation and security enforcement.
8. Tenant suspension and entitlement revocation deactivation hooks.
"""

import os
import io
import json
import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from fastapi.testclient import TestClient
import httpx

from backend.app.main import app
from backend.app.core.database.storage import ReviewStore
from backend.app.core.qr.qr_client import (
    QRServiceClient,
    get_qr_client,
    QRClientError,
    QRNotFoundError,
    QRValidationError,
    QRAuthenticationError,
    QRServiceUnavailableError,
    QRInventoryExhaustedError,
)
from backend.app.core.auth.auth import make_session, _stores, OWNER_COOKIE, hash_password


@pytest.fixture
def test_db_path(tmp_path):
    db_file = tmp_path / "stage2c_test.sqlite3"
    old_env = os.environ.get("REVIEW_DB_PATH")
    os.environ["REVIEW_DB_PATH"] = str(db_file)
    os.environ["ENVIRONMENT"] = "test"
    _stores.clear()
    store = ReviewStore(str(db_file))
    yield store, str(db_file)
    _stores.clear()
    if old_env:
        os.environ["REVIEW_DB_PATH"] = old_env
    else:
        os.environ.pop("REVIEW_DB_PATH", None)


@pytest.fixture
def client(test_db_path):
    store, _ = test_db_path
    with TestClient(app) as test_client:
        yield test_client


# ==============================================================================
# 1. CANONICAL SLUG RESOLUTION & URL BUILDER TESTS
# ==============================================================================
class TestSlugResolutionAndUrlBuilder:

    def test_resolve_canonical_slug_from_default_business(self, test_db_path):
        store, _ = test_db_path
        slug = QRServiceClient.resolve_canonical_slug("default_business", store)
        assert slug == "nastaghar"

    def test_resolve_canonical_slug_from_alias(self, test_db_path):
        store, _ = test_db_path
        slug = QRServiceClient.resolve_canonical_slug("nasta_ghar", store)
        assert slug == "nastaghar"

    def test_resolve_canonical_slug_from_slug_itself(self, test_db_path):
        store, _ = test_db_path
        slug = QRServiceClient.resolve_canonical_slug("nastaghar", store)
        assert slug == "nastaghar"

    def test_resolve_canonical_slug_nonexistent_raises(self, test_db_path):
        store, _ = test_db_path
        with pytest.raises(QRNotFoundError) as exc_info:
            QRServiceClient.resolve_canonical_slug("nonexistent_biz", store)
        assert "does not exist" in str(exc_info.value)

    def test_resolve_canonical_slug_empty_raises(self, test_db_path):
        store, _ = test_db_path
        with pytest.raises(QRValidationError):
            QRServiceClient.resolve_canonical_slug("", store)

    def test_build_destination_url_review_manager(self):
        url = QRServiceClient.build_destination_url(
            tenant_slug="nastaghar",
            product_type="review_manager",
            platform_domain="vajra-tech.in",
            force_https=True,
        )
        assert url == "https://vajra-tech.in/b/nastaghar/review"

    def test_build_destination_url_review_manager_with_table(self):
        url = QRServiceClient.build_destination_url(
            tenant_slug="nastaghar",
            product_type="review_manager",
            table_number="Table 12",
            platform_domain="vajra-tech.in",
            force_https=True,
        )
        assert url == "https://vajra-tech.in/b/nastaghar/review?table=Table+12"

    def test_build_destination_url_digital_card(self):
        url = QRServiceClient.build_destination_url(
            tenant_slug="nastaghar",
            product_type="digital_card",
            platform_domain="vajra-tech.in",
            force_https=True,
        )
        assert url == "https://vajra-tech.in/b/nastaghar/card"

    def test_build_destination_url_dev_scheme_default(self):
        url = QRServiceClient.build_destination_url(
            tenant_slug="nastaghar",
            product_type="digital_card",
            platform_domain="lvh.me",
        )
        assert url == "http://lvh.me/b/nastaghar/card"

    def test_production_client_fails_closed_without_internal_key(self, monkeypatch):
        monkeypatch.setenv("ENVIRONMENT", "production")
        monkeypatch.delenv("QR_SERVICE_INTERNAL_KEY", raising=False)
        with pytest.raises(QRAuthenticationError):
            QRServiceClient(base_url="http://127.0.0.1:8001")

    def test_build_destination_url_invalid_product_raises(self):
        with pytest.raises(QRValidationError):
            QRServiceClient.build_destination_url(
                tenant_slug="nastaghar",
                product_type="unsupported_product",
            )

    def test_build_destination_url_invalid_slug_raises(self):
        with pytest.raises(QRValidationError):
            QRServiceClient.build_destination_url(
                tenant_slug="-invalid-slug-",
                product_type="digital_card",
            )


# ==============================================================================
# 2. QR SERVICE CLIENT M2M OPERATIONS & ERROR HANDLING
# ==============================================================================
class TestQRServiceClientOperations:

    @pytest.mark.anyio
    async def test_allocate_qr_success(self):
        client = QRServiceClient(base_url="http://mock-qr:8001")
        mock_response = {
            "qr_id": "QR-0001",
            "token": "tok_abc123",
            "redirect_url": "http://mock-qr:8001/q/tok_abc123",
            "destination_url": "https://nastaghar.vajraai.com/review",
            "business_name": "Nasta Ghar",
            "tenant_id": "nastaghar",
            "product_type": "review_manager",
            "status": "active",
            "is_idempotent_replay": False,
        }

        with patch("httpx.AsyncClient.post") as mock_post:
            mock_res = MagicMock()
            mock_res.is_error = False
            mock_res.json.return_value = mock_response
            mock_post.return_value = mock_res

            res = await client.allocate_qr_async(
                tenant_slug="nastaghar",
                business_name="Nasta Ghar",
                destination_url="https://nastaghar.vajraai.com/review",
                product_type="review_manager",
            )
            assert res["qr_id"] == "QR-0001"
            assert res["token"] == "tok_abc123"

    @pytest.mark.anyio
    async def test_list_tenant_qrs_success(self):
        client = QRServiceClient(base_url="http://mock-qr:8001")
        mock_items = [
            {"qr_id": "QR-0001", "product_type": "digital_card", "status": "active"},
            {"qr_id": "QR-0002", "product_type": "review_manager", "status": "active"},
        ]

        with patch("httpx.AsyncClient.get") as mock_get:
            mock_res = MagicMock()
            mock_res.is_error = False
            mock_res.json.return_value = {"total": 2, "items": mock_items}
            mock_get.return_value = mock_res

            items = await client.list_tenant_qrs_async("nastaghar")
            assert len(items) == 2
            assert items[0]["qr_id"] == "QR-0001"

    @pytest.mark.anyio
    async def test_deactivate_qrs_success(self):
        client = QRServiceClient(base_url="http://mock-qr:8001")
        with patch("httpx.AsyncClient.post") as mock_post:
            mock_res = MagicMock()
            mock_res.is_error = False
            mock_res.json.return_value = {"deactivated_count": 2, "status": "deactivated"}
            mock_post.return_value = mock_res

            res = await client.deactivate_qrs_async("nastaghar", reason="Suspended")
            assert res["deactivated_count"] == 2

    @pytest.mark.anyio
    async def test_get_card_qr_asset_success(self):
        client = QRServiceClient(base_url="http://mock-qr:8001")
        fake_png = b"\x89PNG\r\n\x1a\nfake_image_bytes"

        with patch("httpx.AsyncClient.get") as mock_get:
            mock_res = MagicMock()
            mock_res.is_error = False
            mock_res.content = fake_png
            mock_get.return_value = mock_res

            png = await client.get_card_qr_asset_async("nastaghar", size=400)
            assert png == fake_png

    @pytest.mark.anyio
    async def test_error_mapping_401_403(self):
        client = QRServiceClient(base_url="http://mock-qr:8001")
        with patch("httpx.AsyncClient.post") as mock_post:
            mock_res = MagicMock()
            mock_res.is_error = True
            mock_res.status_code = 401
            mock_res.json.return_value = {"detail": "Invalid internal service key"}
            mock_res.text = "Unauthorized"
            mock_post.return_value = mock_res

            with pytest.raises(QRAuthenticationError):
                await client.allocate_qr_async(
                    tenant_slug="nastaghar",
                    business_name="Nasta Ghar",
                    destination_url="https://nastaghar.vajraai.com/review",
                    product_type="review_manager",
                )

    @pytest.mark.anyio
    async def test_error_mapping_404(self):
        client = QRServiceClient(base_url="http://mock-qr:8001")
        with patch("httpx.AsyncClient.get") as mock_get:
            mock_res = MagicMock()
            mock_res.is_error = True
            mock_res.status_code = 404
            mock_res.json.return_value = {"detail": "No active QR found"}
            mock_get.return_value = mock_res

            with pytest.raises(QRNotFoundError):
                await client.get_card_qr_asset_async("nastaghar")

    @pytest.mark.anyio
    async def test_error_mapping_422(self):
        client = QRServiceClient(base_url="http://mock-qr:8001")
        with patch("httpx.AsyncClient.post") as mock_post:
            mock_res = MagicMock()
            mock_res.is_error = True
            mock_res.status_code = 422
            mock_res.json.return_value = {"detail": "Invalid destination URL"}
            mock_post.return_value = mock_res

            with pytest.raises(QRValidationError):
                await client.allocate_qr_async(
                    tenant_slug="nastaghar",
                    business_name="Nasta Ghar",
                    destination_url="https://nastaghar.vajraai.com/review",
                    product_type="review_manager",
                )

    @pytest.mark.anyio
    async def test_error_mapping_503_inventory_exhausted(self):
        client = QRServiceClient(base_url="http://mock-qr:8001")
        with patch("httpx.AsyncClient.post") as mock_post:
            mock_res = MagicMock()
            mock_res.is_error = True
            mock_res.status_code = 503
            mock_res.json.return_value = {"detail": "No unassigned QR codes in inventory"}
            mock_post.return_value = mock_res

            with pytest.raises(QRInventoryExhaustedError):
                await client.allocate_qr_async(
                    tenant_slug="nastaghar",
                    business_name="Nasta Ghar",
                    destination_url="https://nastaghar.vajraai.com/review",
                    product_type="review_manager",
                )

    @pytest.mark.anyio
    async def test_network_connection_timeout(self):
        client = QRServiceClient(base_url="http://mock-qr:8001")
        with patch("httpx.AsyncClient.post", side_effect=httpx.ConnectTimeout("Connection timed out")):
            with pytest.raises(QRServiceUnavailableError):
                await client.allocate_qr_async(
                    tenant_slug="nastaghar",
                    business_name="Nasta Ghar",
                    destination_url="https://nastaghar.vajraai.com/review",
                    product_type="review_manager",
                )


# ==============================================================================
# 3. VAJRA AI API ENDPOINTS INTEGRATION TESTS
# ==============================================================================
class TestVajraAIQREndpoints:

    def test_get_card_qr_asset_success(self, client):
        fake_png = b"\x89PNG\r\n\x1a\nfake_image_bytes"

        with patch("backend.app.core.qr.qr_client.QRServiceClient.get_card_qr_asset_async", new_callable=AsyncMock) as mock_asset:
            mock_asset.return_value = fake_png

            res = client.get("/api/tenants/default_business/qr/card-asset")
            assert res.status_code == 200
            assert res.headers["content-type"] == "image/png"
            assert res.content == fake_png

    def test_get_card_qr_asset_auto_allocation_on_404(self, client):
        fake_png = b"\x89PNG\r\n\x1a\nallocated_image_bytes"

        with patch("backend.app.core.qr.qr_client.QRServiceClient.get_card_qr_asset_async", new_callable=AsyncMock) as mock_asset, \
             patch("backend.app.core.qr.qr_client.QRServiceClient.allocate_qr_async", new_callable=AsyncMock) as mock_alloc:

            # First call raises QRNotFoundError, second call after allocation returns PNG
            mock_asset.side_effect = [
                QRNotFoundError("No active QR found"),
                fake_png,
            ]
            mock_alloc.return_value = {"qr_id": "QR-0001", "status": "active"}

            res = client.get("/api/tenants/default_business/qr/card-asset")
            assert res.status_code == 200
            assert res.content == fake_png
            mock_alloc.assert_called_once()

    def test_get_card_qr_info_success(self, client):
        mock_qr_item = {
            "qr_id": "QR-0010",
            "token": "tok_card_001",
            "redirect_url": "http://qr.local/q/tok_card_001",
            "destination_url": "https://nastaghar.vajraai.com/card",
            "status": "active",
        }

        with patch("backend.app.core.qr.qr_client.QRServiceClient.list_tenant_qrs_async", new_callable=AsyncMock) as mock_list:
            mock_list.return_value = [mock_qr_item]

            res = client.get("/api/tenants/default_business/qr/card-info")
            assert res.status_code == 200
            data = res.json()
            assert data["canonical_slug"] == "nastaghar"
            assert data["qr_id"] == "QR-0010"
            assert data["redirect_url"] == "http://qr.local/q/tok_card_001"
            assert data["is_dynamic"] is True

    def test_get_review_qr_asset_success(self, client):
        fake_png = b"\x89PNG\r\n\x1a\nreview_image_bytes"

        with patch("backend.app.core.qr.qr_client.QRServiceClient.list_tenant_qrs_async", new_callable=AsyncMock) as mock_list, \
             patch("backend.app.core.qr.qr_client.QRServiceClient.get_qr_asset_async", new_callable=AsyncMock) as mock_asset:

            mock_list.return_value = [{"qr_id": "QR-0020", "table_number": "Table 1"}]
            mock_asset.return_value = fake_png

            res = client.get("/api/tenants/default_business/qr/review-asset?table_number=Table+1")
            assert res.status_code == 200
            assert res.headers["content-type"] == "image/png"
            assert res.content == fake_png

    def test_get_review_qr_asset_unassigned_returns_404_no_auto_allocation(self, client):
        """SEC-PROV-01: Verifies that GET review-asset does NOT auto-allocate inventory."""
        with patch("backend.app.core.qr.qr_client.QRServiceClient.list_tenant_qrs_async", new_callable=AsyncMock) as mock_list, \
             patch("backend.app.core.qr.qr_client.QRServiceClient.allocate_qr_async", new_callable=AsyncMock) as mock_alloc:

            mock_list.return_value = []  # No existing assignment

            res = client.get("/api/tenants/default_business/qr/review-asset?table_number=UnassignedTable99")
            assert res.status_code == 404
            assert "No active Review QR assigned" in res.json()["detail"]
            # CRITICAL: Must not allocate inventory on GET
            mock_alloc.assert_not_called()

    def test_get_review_qr_info_unassigned_returns_404(self, client):
        """SEC-PROV-01: Verifies that GET review-info returns 404 when unassigned."""
        with patch("backend.app.core.qr.qr_client.QRServiceClient.list_tenant_qrs_async", new_callable=AsyncMock) as mock_list, \
             patch("backend.app.core.qr.qr_client.QRServiceClient.allocate_qr_async", new_callable=AsyncMock) as mock_alloc:

            mock_list.return_value = []

            res = client.get("/api/tenants/default_business/qr/review-info?table_number=Table+404")
            assert res.status_code == 404
            assert "No active Review QR found" in res.json()["detail"]
            mock_alloc.assert_not_called()

    def test_list_tenant_qrs_cross_tenant_returns_403(self, client, test_db_path):
        """CODE-01: Verifies cross-tenant access returns HTTP 403 (not 500 AttributeError)."""
        store, _ = test_db_path
        # Create second tenant and user
        store.upsert_tenant({"id": "tenant_b", "slug": "tenantb", "business_name": "Tenant B", "status": "active"})
        u2 = store.create_user("mgr2@tenantb.com", hash_password("pass"), "Manager B")
        store.add_membership(u2["id"], "tenant_b", role="manager")
        sess_b = make_session(u2["id"], "tenant_b")

        # Manager of tenant B attempts to list QR codes for default_business
        client.cookies.clear()
        client.cookies.update({OWNER_COOKIE: sess_b})
        res = client.get("/api/tenants/default_business/qr/list")
        assert res.status_code == 403
        assert any(term in res.json()["detail"] for term in ("Forbidden", "Access denied"))

    def test_list_tenant_qrs_status_filter_alias_compatibility(self, client, test_db_path):
        """CODE-01: Verifies ?status= query parameter works through alias without shadowing."""
        store, _ = test_db_path
        u1 = store.create_user("mgr1@nastaghar.com", hash_password("pass"), "Manager A")
        store.add_membership(u1["id"], "default_business", role="manager")
        sess_a = make_session(u1["id"], "default_business")

        with patch("backend.app.core.qr.qr_client.QRServiceClient.list_tenant_qrs_async", new_callable=AsyncMock) as mock_list:
            mock_list.return_value = [{"qr_id": "QR-0001", "status": "active"}]

            client.cookies.clear()
            client.cookies.update({OWNER_COOKIE: sess_a})
            res = client.get("/api/tenants/default_business/qr/list?status=active")
            assert res.status_code == 200
            assert res.json()["total"] == 1
            # Verify status keyword was passed cleanly to client
            mock_list.assert_called_once_with(
                tenant_slug="nastaghar",
                product_type=None,
                status="active",
            )

    def test_list_tenant_qrs_platform_admin_access(self, client, test_db_path):
        """Verifies platform admin can list any tenant's QR codes."""
        store, _ = test_db_path
        u_admin = store.create_user("vajra.techworks@gmail.com", hash_password("pass"), "Platform Admin", is_platform_admin=1)
        sess_admin = make_session(u_admin["id"], "default_business")

        store.upsert_tenant({"id": "tenant_c", "slug": "tenantc", "business_name": "Tenant C", "status": "active"})

        with patch("backend.app.core.qr.qr_client.QRServiceClient.list_tenant_qrs_async", new_callable=AsyncMock) as mock_list:
            mock_list.return_value = [{"qr_id": "QR-0099", "status": "active"}]

            client.cookies.clear()
            client.cookies.update({OWNER_COOKIE: sess_admin})
            res = client.get("/api/tenants/tenant_c/qr/list")
            assert res.status_code == 200
            assert res.json()["total"] == 1

    def test_explicit_allocation_by_authorized_manager(self, client, test_db_path):
        """Verifies explicit allocation via POST /allocate works for authorized manager."""
        store, _ = test_db_path
        u1 = store.create_user("mgr_alloc@nastaghar.com", hash_password("pass"), "Manager Alloc")
        store.add_membership(u1["id"], "default_business", role="manager")
        sess = make_session(u1["id"], "default_business")

        mock_alloc_res = {
            "qr_id": "QR-0088",
            "token": "tok_alloc_88",
            "redirect_url": "http://qr/q/tok_alloc_88",
            "destination_url": "https://nastaghar.vajraai.com/review?table=Table+7",
            "business_name": "Nasta Ghar",
            "tenant_id": "nastaghar",
            "product_type": "review_manager",
            "table_number": "Table 7",
            "status": "active",
            "is_idempotent_replay": False,
        }

        with patch("backend.app.core.qr.qr_client.QRServiceClient.allocate_qr_async", new_callable=AsyncMock) as mock_alloc:
            mock_alloc.return_value = mock_alloc_res

            client.cookies.clear()
            client.cookies.update({OWNER_COOKIE: sess})
            res = client.post(
                "/api/tenants/default_business/qr/allocate",
                json={"product_type": "review_manager", "table_number": "Table 7"},
            )
            assert res.status_code == 200
            assert res.json()["qr_id"] == "QR-0088"

    def test_inactive_tenant_returns_forbidden(self, client, test_db_path):
        store, _ = test_db_path
        # Create an inactive tenant
        store.upsert_tenant({
            "id": "suspended_cafe",
            "slug": "suspendedcafe",
            "business_name": "Suspended Cafe",
            "status": "inactive",
        })

        res = client.get("/api/tenants/suspended_cafe/qr/card-asset")
        assert res.status_code == 403
        assert "inactive or suspended" in res.json()["detail"]


# ==============================================================================
# 4. TENANT SUSPENSION HOOK INTEGRATION TESTS
# ==============================================================================
class TestTenantSuspensionHook:

    def test_suspension_via_upsert_triggers_deactivation(self, test_db_path):
        store, _ = test_db_path

        with patch("backend.app.core.qr.qr_client.QRServiceClient.deactivate_qrs") as mock_deact:
            mock_deact.return_value = {"deactivated_count": 1}

            store.upsert_tenant({
                "id": "default_business",
                "business_name": "Nasta Ghar",
                "slug": "nastaghar",
                "status": "inactive",
            })

            mock_deact.assert_called_once()
            args, kwargs = mock_deact.call_args
            tenant_slug_arg = kwargs.get("tenant_slug") or (args[0] if args else None)
            assert tenant_slug_arg == "nastaghar"
            assert "Tenant status set to inactive" in kwargs["reason"]

    def test_suspension_resilience_when_qr_service_offline(self, test_db_path):
        store, _ = test_db_path

        with patch("backend.app.core.qr.qr_client.QRServiceClient.deactivate_qrs", side_effect=QRServiceUnavailableError("Service down")):
            # Must not crash or fail tenant update
            tenant = store.upsert_tenant({
                "id": "default_business",
                "business_name": "Nasta Ghar",
                "slug": "nastaghar",
                "status": "inactive",
            })
            assert tenant["status"] == "inactive"
