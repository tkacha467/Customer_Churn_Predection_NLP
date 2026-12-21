import time
from fastapi.testclient import TestClient

from backend.app.core.auth.auth import get_store
from backend.app.main import app


def test_public_business_config_rejects_deleted_inactive_and_unknown_tenants(tmp_path, monkeypatch):
    store = get_store()
    active_id = "routing_active_test"
    deleted_id = "routing_deleted_test"
    inactive_id = "routing_inactive_test"
    now = time.time()

    with store._connect() as db:
        for tid in (active_id, deleted_id, inactive_id):
            db.execute("DELETE FROM tenants WHERE id = ?", (tid,))
        db.execute(
            """
            INSERT INTO tenants (id, business_name, slug, category, status, created_at, updated_at, deleted_at)
            VALUES (?, ?, ?, 'Cafe', 'active', ?, ?, NULL)
            """,
            (active_id, "Active Test Cafe", active_id, now, now),
        )
        db.execute(
            """
            INSERT INTO tenants (id, business_name, slug, category, status, created_at, updated_at, deleted_at)
            VALUES (?, ?, ?, 'Cafe', 'active', ?, ?, ?)
            """,
            (deleted_id, "Deleted Legacy Cafe", deleted_id, now, now, now),
        )
        db.execute(
            """
            INSERT INTO tenants (id, business_name, slug, category, status, created_at, updated_at, deleted_at)
            VALUES (?, ?, ?, 'Cafe', 'suspended', ?, ?, NULL)
            """,
            (inactive_id, "Suspended Cafe", inactive_id, now, now),
        )

    client = TestClient(app)
    try:
        assert client.get(f"/api/public/businesses/{active_id}/config").status_code == 200
        assert client.get(f"/api/public/businesses/{deleted_id}/config").status_code == 404
        assert client.get(f"/api/public/businesses/{inactive_id}/config").status_code == 403
        assert client.get("/api/public/businesses/does_not_exist_999/config").status_code == 404
        assert client.get(f"/api/auth/tenant-branding/{deleted_id}").status_code == 404
        assert client.get("/api/auth/tenant-branding/does_not_exist_999").status_code == 404
    finally:
        with store._connect() as db:
            for tid in (active_id, deleted_id, inactive_id):
                db.execute("DELETE FROM tenants WHERE id = ?", (tid,))
