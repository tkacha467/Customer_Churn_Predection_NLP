"""
Unified Architecture, Single Portal Consolidation & Master-Controlled Appearance Verification Suite.

Covers Parts 1-8:
1. Unified startup/shutdown launcher scripts and retirement of old dual launchers.
2. Backend 403 enforcement preventing non-admin customers from modifying appearance fields.
3. Master Admin exclusive appearance endpoints for Product A & Product B live sync.
4. All three product purchase scenarios + cross-tenant isolation.
5. Frontend unified Product B embedding, removal of customer appearance controls, and Product B :5174 editor retirement.
6. Idempotent tenant entitlement audit & WAL-safe profile backfill script.
"""

import json
import sqlite3
import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.core.database.storage import ReviewStore
from backend.app.core.database.migration import apply_phase2_schema_alterations
from backend.app.core.auth.auth import (
    _stores,
    hash_password,
    hash_token,
    generate_session_token,
    OWNER_COOKIE,
    SESSION_TTL_SECONDS,
    _login_attempts,
    _login_lock,
)
from backend.app.api.service import review_service
from scripts.audit_and_migrate_unified_entitlements import audit_database, apply_safe_migration

REPO_ROOT = Path(__file__).resolve().parents[2]

VALID_PNG = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR"
    b"\x00\x00\x00\x20\x00\x00\x00\x20\x08\x06\x00\x00\x00"
    b"\x73\x7a\x7a\xf4"
    b"\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest.fixture
def unified_env(tmp_path, monkeypatch):
    db_path = tmp_path / "unified_arch.sqlite3"
    docs_dir = tmp_path / "docs"
    links_path = tmp_path / "business_links.json"
    docs_dir.mkdir(parents=True, exist_ok=True)
    links_path.write_text("{}", encoding="utf-8")

    monkeypatch.setenv("REVIEW_DB_PATH", str(db_path))
    monkeypatch.setenv("DOCUMENTS_PATH", str(docs_dir))
    monkeypatch.setenv("BUSINESS_LINKS_PATH", str(links_path))

    with _login_lock:
        _login_attempts.clear()
    review_service._rate_limits.clear()
    _stores.clear()

    store = ReviewStore(database_path=str(db_path))
    _stores[str(db_path)] = store
    review_service._store = store

    with store._connect() as con:
        apply_phase2_schema_alterations(con)

    # Seed 3 purchase scenarios
    tenants_seed = [
        {
            "id": "ten_review_only",
            "business_name": "Review Only Diner",
            "category": "Cafe",
            "review_url": "https://search.google.com/local/writereview?placeid=ChIJTestOnlyA",
            "entitlements": ["review_manager"],
            "primary_accent": "#EA580C",
        },
        {
            "id": "ten_card_only",
            "business_name": "Card Only Studio",
            "category": "Legal Advisory",
            "review_url": "",
            "entitlements": ["digital_card"],
            "primary_accent": "#078BFF",
        },
        {
            "id": "ten_both",
            "business_name": "Dual Suite Bistro",
            "category": "Fine Dining",
            "review_url": "https://search.google.com/local/writereview?placeid=ChIJTestBoth",
            "entitlements": ["review_manager", "digital_card"],
            "primary_accent": "#174D3A",
        },
    ]
    for t in tenants_seed:
        store.upsert_tenant(t)
        store.upsert_business_profile(t["id"], {
            "display_name": t["business_name"],
            "category": t["category"],
            "is_published": True,
            "background_preset": "default_navy",
            "primary_accent": t["primary_accent"],
            "overlay_opacity": 0.75,
        })

    admin = store.create_user("vajra.techworks@gmail.com", hash_password("AdminPass123!"), "Platform Admin", is_platform_admin=1)
    owner_both = store.create_user("owner-both@vajra.test", hash_password("OwnerPass123!"), "Dual Owner")
    owner_card = store.create_user("owner-card@vajra.test", hash_password("OwnerPass123!"), "Card Owner")
    owner_rev = store.create_user("owner-rev@vajra.test", hash_password("OwnerPass123!"), "Review Owner")

    store.add_membership(owner_both["id"], "ten_both", role="owner")
    store.add_membership(owner_card["id"], "ten_card_only", role="owner")
    store.add_membership(owner_rev["id"], "ten_review_only", role="owner")

    def login_as(user_id: str, tenant_id: str) -> TestClient:
        raw_tok = generate_session_token()
        store.create_session(
            token_hash=hash_token(raw_tok),
            user_id=user_id,
            active_tenant_id=tenant_id,
            expires_at=time.time() + SESSION_TTL_SECONDS,
        )
        c = TestClient(app)
        c.cookies.set(OWNER_COOKIE, raw_tok)
        return c

    return {
        "store": store,
        "db_path": db_path,
        "anon": TestClient(app),
        "admin": login_as(admin["id"], "ten_both"),
        "owner_both": login_as(owner_both["id"], "ten_both"),
        "owner_card": login_as(owner_card["id"], "ten_card_only"),
        "owner_rev": login_as(owner_rev["id"], "ten_review_only"),
    }


def test_01_unified_startup_scripts_present_and_legacy_retired():
    assert (REPO_ROOT / "start_vajra.command").is_file()
    assert (REPO_ROOT / "stop_vajra.command").is_file()
    assert (REPO_ROOT / "start_vajra.bat").is_file()
    assert (REPO_ROOT / "stop_vajra.bat").is_file()

    for retired in (
        "start_app.command",
        "start_app.bat",
        "stop_app.bat",
        "start_digital_card.command",
        "start_digital_card.bat",
    ):
        assert not (REPO_ROOT / retired).exists(), f"Legacy startup file should be retired: {retired}"

    import os
    import shutil
    bash_bin = shutil.which("bash")
    if not bash_bin and os.name == "nt":
        git_bash = Path(r"C:\Program Files\Git\bin\bash.exe")
        if git_bash.is_file():
            bash_bin = str(git_bash)
    if bash_bin:
        for script in ("start_vajra.command", "stop_vajra.command"):
            res = subprocess.run([bash_bin, "-n", str(REPO_ROOT / script)], capture_output=True, text=True)
            assert res.returncode == 0, f"Syntax check failed for {script}: {res.stderr}"


def test_02_customer_cannot_mutate_appearance_via_any_api(unified_env):
    owner_both = unified_env["owner_both"]

    # 1. Product B /profile rejects background_preset, overlay_opacity, primary_accent, cover_image_path with 403
    for payload in (
        {"background_preset": "champagne_luxury"},
        {"overlay_opacity": 0.2},
        {"primary_accent": "#FF0000"},
        {"cover_image_path": "/api/businesses/ten_both/images/fake.png"},
    ):
        res = owner_both.put("/api/businesses/ten_both/profile", json=payload)
        assert res.status_code == 403, f"Expected 403 for owner payload {payload}, got {res.status_code}"

    # 2. Shared profile rejects brand_accent mutation with 403
    res_sp = owner_both.put("/api/businesses/ten_both/shared-profile", json={"brand_accent": "#112233"})
    assert res_sp.status_code == 403

    # 3. Product A /config rejects primary_accent mutation with 403
    res_cfg = owner_both.post(
        "/api/businesses/ten_both/config",
        json={
            "google_review_url": "https://search.google.com/local/writereview?placeid=ChIJTestBoth",
            "primary_accent": "#112233",
        },
    )
    assert res_cfg.status_code == 403

    # 4. Cover upload via /images rejected with 403 for owners
    res_cov = owner_both.post(
        "/api/businesses/ten_both/images",
        data={"image_type": "cover"},
        files={"file": ("cover.png", VALID_PNG, "image/png")},
    )
    assert res_cov.status_code == 403

    # 5. Legitimate content/links/hours/profile saves still succeed with 200 and preserve appearance!
    ok_prof = owner_both.put(
        "/api/businesses/ten_both/profile",
        json={
            "display_name": "Dual Suite Bistro Updated",
            "whatsapp_url": "https://wa.me/919999988888",
            "whatsapp_group_url": "https://chat.whatsapp.com/TestGroup123",
            "website_url": "https://dualsuite.example.com",
            "custom_links": [{"title": "Book Table", "url": "https://book.dualsuite.example.com", "icon": "calendar"}],
            "is_published": True,
        },
    )
    assert ok_prof.status_code == 200
    assert ok_prof.json()["background_preset"] == "default_navy"
    assert ok_prof.json()["primary_accent"] == "#174D3A"


def test_03_master_admin_controls_product_a_and_b_appearance_live(unified_env):
    admin = unified_env["admin"]
    owner_both = unified_env["owner_both"]
    anon = unified_env["anon"]

    # Non-admin denied from Master Admin appearance endpoints
    assert owner_both.get("/api/platform/tenants/ten_both/appearance").status_code == 403
    assert owner_both.put("/api/platform/tenants/ten_both/appearance", json={"background_preset": "cyan_horizon"}).status_code == 403

    # Platform Admin updates both Product A and Product B appearance
    upd = admin.put(
        "/api/platform/tenants/ten_both/appearance",
        json={
            "review_primary_accent": "#D97706",
            "card_primary_accent": "#E7BD59",
            "brand_accent": "#C6A66B",
            "background_preset": "champagne_luxury",
            "overlay_opacity": 0.45,
        },
    )
    assert upd.status_code == 200, upd.text
    body = upd.json()
    assert body["review_primary_accent"] == "#D97706"
    assert body["card_primary_accent"] == "#E7BD59"
    assert body["brand_accent"] == "#C6A66B"
    assert body["background_preset"] == "champagne_luxury"
    assert body["overlay_opacity"] == 0.45

    # Public Digital Card API reflects updated Product B appearance live
    pub_card = anon.get("/api/businesses/ten_both/card")
    assert pub_card.status_code == 200
    card_data = pub_card.json()
    assert card_data["background_preset"] == "champagne_luxury"
    assert card_data["overlay_opacity"] == 0.45
    assert card_data["primary_accent"] == "#E7BD59"

    # Platform Admin cover upload & delete lifecycle
    cov_up = admin.post(
        "/api/platform/tenants/ten_both/card-cover",
        files={"file": ("hero.png", VALID_PNG, "image/png")},
    )
    assert cov_up.status_code == 200
    cov_url = cov_up.json()["image_url"]
    assert "/api/businesses/ten_both/images/cover_" in cov_url
    assert anon.get("/api/businesses/ten_both/card").json()["cover_image_path"] == cov_url

    cov_del = admin.delete("/api/platform/tenants/ten_both/card-cover")
    assert cov_del.status_code == 200
    assert anon.get("/api/businesses/ten_both/card").json()["cover_image_path"] == ""


def test_04_entitlement_and_cross_tenant_enforcement_all_scenarios(unified_env):
    owner_rev = unified_env["owner_rev"]
    owner_card = unified_env["owner_card"]

    # Scenario 1: Review only
    assert owner_rev.get("/api/reviews/analytics?business_id=ten_review_only").status_code == 200
    assert owner_rev.get("/api/businesses/ten_review_only/profile").status_code == 403
    assert owner_rev.put("/api/businesses/ten_review_only/profile", json={"display_name": "Hack"}).status_code == 403

    # Scenario 2: Digital Card only
    assert owner_card.get("/api/businesses/ten_card_only/profile").status_code == 200
    assert owner_card.get("/api/reviews/analytics?business_id=ten_card_only").status_code == 403
    assert owner_card.get("/api/reviews/private-tickets?business_id=ten_card_only").status_code == 403

    # Cross-tenant denied (owner write + private shared-profile read)
    assert owner_card.put("/api/businesses/ten_both/profile", json={"display_name": "Hack"}).status_code == 403
    assert owner_card.get("/api/businesses/ten_both/shared-profile").status_code == 403
    assert owner_rev.get("/api/reviews/analytics?business_id=ten_both").status_code == 403


def test_05_frontend_architecture_consolidation_invariants():
    portal_sidebar = (REPO_ROOT / "NastaGhar/frontend/src/components/portal/PortalSidebar.jsx").read_text(encoding="utf-8")
    portal_header = (REPO_ROOT / "NastaGhar/frontend/src/components/portal/PortalHeader.jsx").read_text(encoding="utf-8")
    portal_shell = (REPO_ROOT / "NastaGhar/frontend/src/components/portal/UnifiedClientPortal.jsx").read_text(encoding="utf-8")
    shared_prof = (REPO_ROOT / "NastaGhar/frontend/src/components/portal/SharedBusinessProfileView.jsx").read_text(encoding="utf-8")
    setup_jsx = (REPO_ROOT / "NastaGhar/frontend/src/components/portal/product_a/ProductAReviewSetup.jsx").read_text(encoding="utf-8")
    owner_portal = (REPO_ROOT / "NastaGhar/frontend/src/components/OwnerPortal.jsx").read_text(encoding="utf-8")
    card_mgr = (REPO_ROOT / "NastaGhar/frontend/src/components/portal/product_b/ProductBDigitalCardManager.jsx").read_text(encoding="utf-8")
    dc_app = (REPO_ROOT / "Digital_Card/frontend/src/App.jsx").read_text(encoding="utf-8")
    admin_jsx = (REPO_ROOT / "NastaGhar/frontend/src/components/VajraAdmin.jsx").read_text(encoding="utf-8")

    # Separate Product B editor eliminated from :5174
    assert "DigitalCardEditor" not in dc_app
    assert "isLegacyEditorRoute" in dc_app

    # Single customer portal integrates Product B without external Card Studio redirect
    assert "ProductBDigitalCardManager" in portal_shell
    assert "Card Studio ↗" not in portal_header
    assert "card-editor" in portal_sidebar
    assert "card-links" in portal_sidebar
    assert "card-publish" in portal_sidebar

    # Zero customer-side color pickers or appearance selectors across all customer UIs
    for src_name, src_text in (
        ("SharedBusinessProfileView", shared_prof),
        ("ProductAReviewSetup", setup_jsx),
        ("OwnerPortal", owner_portal),
        ("ProductBDigitalCardManager", card_mgr),
    ):
        assert 'type="color"' not in src_text, f"Customer component {src_name} still contains color picker!"

    # Master Admin controls Appearance via Template Studio and Digital Card Studio (redundant Business Appearance removed)
    assert "AdminBusinessAppearance" not in admin_jsx
    assert "admin-nav-tab-appearance" not in admin_jsx
    assert "AdminTemplateStudio" in admin_jsx
    assert "AdminDigitalCardStudio" in admin_jsx


def test_06_audit_and_safe_migration_flags_ambiguous_without_guessing(unified_env):
    db_path = unified_env["db_path"]

    # Insert one legacy tenant with NULL entitlements and one missing profile
    with unified_env["store"]._connect() as con:
        now = time.time()
        con.execute(
            """
            INSERT INTO tenants (id, business_name, status, platform, review_url, category, entitlements_json, created_at, updated_at)
            VALUES ('legacy_ambiguous', 'Legacy Diner', 'active', 'google', '', 'Cafe', NULL, ?, ?)
            """,
            (now, now),
        )

    report = audit_database(db_path)
    assert report["counts"]["ambiguous_or_empty"] == 1
    assert report["ambiguous_records"][0]["tenant_id"] == "legacy_ambiguous"
    assert "legacy_ambiguous" in report["missing_profile_tenants"]

    res = apply_safe_migration(db_path, backup_dir=db_path.parent, backfill_missing_profiles=True)
    assert Path(res["backup_path"]).exists()
    assert "legacy_ambiguous" in res["created_profiles"]

    # Verify ambiguous entitlements were NOT auto-granted!
    with sqlite3.connect(str(db_path)) as con:
        ent_val = con.execute("SELECT entitlements_json FROM tenants WHERE id = 'legacy_ambiguous'").fetchone()[0]
        assert ent_val is None


def test_07_master_admin_repeated_product_a_appearance_updates(unified_env):
    """FIX 1: Repeated Master Admin Product A accent updates must always win on /public/businesses/{id}/config."""
    admin = unified_env["admin"]
    anon = unified_env["anon"]

    # Step 1: First Master Admin save (#9333EA)
    r1 = admin.put(
        "/api/platform/tenants/ten_review_only/appearance",
        json={"review_primary_accent": "#9333EA"},
    )
    assert r1.status_code == 200, r1.text
    assert r1.json()["review_primary_accent"] == "#9333EA"

    # Step 2: Public config load (creates business_configurations row if missing)
    pub1 = anon.get("/api/public/businesses/ten_review_only/config")
    assert pub1.status_code == 200, pub1.text
    assert pub1.json()["theme"]["primaryAccent"] == "#9333EA"
    assert pub1.json()["theme"]["primary_accent"] == "#9333EA"

    # Step 3: Second Master Admin save (#0D9488)
    r2 = admin.put(
        "/api/platform/tenants/ten_review_only/appearance",
        json={"review_primary_accent": "#0D9488"},
    )
    assert r2.status_code == 200, r2.text
    assert r2.json()["review_primary_accent"] == "#0D9488"

    # Step 4: Public config load MUST reflect #0D9488 (not stale #9333EA)
    pub2 = anon.get("/api/public/businesses/ten_review_only/config")
    assert pub2.status_code == 200, pub2.text
    assert pub2.json()["theme"]["primaryAccent"] == "#0D9488"
    assert pub2.json()["theme"]["primary_accent"] == "#0D9488"

    # Step 5: Third update & re-read from Master Admin + Public confirms persistence
    r3 = admin.put(
        "/api/platform/tenants/ten_review_only/appearance",
        json={"review_primary_accent": "#2563EB"},
    )
    assert r3.status_code == 200
    assert admin.get("/api/platform/tenants/ten_review_only/appearance").json()["review_primary_accent"] == "#2563EB"
    pub3 = anon.get("/api/public/businesses/ten_review_only/config")
    assert pub3.status_code == 200
    assert pub3.json()["theme"]["primaryAccent"] == "#2563EB"


def test_08_product_b_save_confirmation_and_pdf_metadata_lifecycle(unified_env):
    """FIX 2 & FIX 3: Silent session refresh on save; supported PDF document_types & explicit privacy."""
    owner_card = unified_env["owner_card"]
    anon = unified_env["anon"]

    # Frontend invariants for FIX 2 & FIX 3
    session_ctx = (REPO_ROOT / "NastaGhar/frontend/src/components/portal/PortalSessionContext.jsx").read_text(encoding="utf-8")
    card_mgr = (REPO_ROOT / "NastaGhar/frontend/src/components/portal/product_b/ProductBDigitalCardManager.jsx").read_text(encoding="utf-8")
    assert "silent = false" in session_ctx
    assert "refreshSession?.({ silent: true })" in card_mgr
    assert "id: 'food_menu'" in card_mgr
    assert "id: 'service_guide'" in card_mgr
    assert "id: 'menu'" not in card_mgr
    assert "id: 'catalog'" not in card_mgr
    assert "formData.append('is_published'" in card_mgr

    # API lifecycle: upload food_menu (explicit private), service_guide (explicit private), omitted is_published (private default)
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n"
    owner_card.put("/api/businesses/ten_card_only/profile", json={"display_name": "Card Only", "is_published": True})

    up_menu = owner_card.post(
        "/api/businesses/ten_card_only/documents",
        files={"file": ("menu.pdf", pdf_bytes, "application/pdf")},
        data={"document_type": "food_menu", "display_name": "Lunch Menu", "is_published": "false"},
    )
    assert up_menu.status_code == 201, up_menu.text
    menu_doc = up_menu.json()
    assert menu_doc["document_type"] == "food_menu"
    assert menu_doc["is_published"] is False

    up_guide = owner_card.post(
        "/api/businesses/ten_card_only/documents",
        files={"file": ("services.pdf", pdf_bytes, "application/pdf")},
        data={"document_type": "service_guide", "display_name": "Service Guide", "is_published": "false"},
    )
    assert up_guide.status_code == 201, up_guide.text
    guide_doc = up_guide.json()
    assert guide_doc["document_type"] == "service_guide"
    assert guide_doc["is_published"] is False

    # Omitting is_published must never expose private documents automatically
    up_omitted = owner_card.post(
        "/api/businesses/ten_card_only/documents",
        files={"file": ("internal.pdf", pdf_bytes, "application/pdf")},
        data={"document_type": "other", "display_name": "Internal Notes"},
    )
    assert up_omitted.status_code == 201
    assert up_omitted.json()["is_published"] is False

    # Unpublished docs stay hidden from public card & anonymous download, while owner can inspect
    assert len(anon.get("/api/businesses/ten_card_only/card").json()["documents"]) == 0
    assert anon.get(f"/api/businesses/ten_card_only/documents/{guide_doc['id']}/file").status_code == 404
    assert anon.get(f"/api/documents/{guide_doc['id']}").status_code == 404
    assert owner_card.get(f"/api/businesses/ten_card_only/documents/{guide_doc['id']}/file").status_code == 200

    # Publish service_guide -> verify public exposure + safe PDF headers + deletion
    pub_patch = owner_card.patch(
        f"/api/businesses/ten_card_only/documents/{guide_doc['id']}",
        json={"is_published": True},
    )
    assert pub_patch.status_code == 200
    assert pub_patch.json()["is_published"] is True

    pub_card_docs = anon.get("/api/businesses/ten_card_only/card").json()["documents"]
    assert [d["id"] for d in pub_card_docs] == [guide_doc["id"]]
    dl = anon.get(f"/api/businesses/ten_card_only/documents/{guide_doc['id']}/file")
    assert dl.status_code == 200
    assert dl.content == pdf_bytes
    assert dl.headers.get("x-content-type-options") == "nosniff"

    # Delete all test docs cleanly
    for did in (menu_doc["id"], guide_doc["id"], up_omitted.json()["id"]):
        assert owner_card.delete(f"/api/businesses/ten_card_only/documents/{did}").status_code == 200
    assert anon.get(f"/api/businesses/ten_card_only/documents/{guide_doc['id']}/file").status_code == 404


def test_09_unentitled_navigation_guard_and_product_a_tabs():
    """FIX 4: reviews-content is included in Product A guard and guardNotice is preserved across redirect."""
    portal_shell = (REPO_ROOT / "NastaGhar/frontend/src/components/portal/UnifiedClientPortal.jsx").read_text(encoding="utf-8")
    portal_sidebar = (REPO_ROOT / "NastaGhar/frontend/src/components/portal/PortalSidebar.jsx").read_text(encoding="utf-8")

    assert "reviews-content" in portal_sidebar
    assert "'reviews-content'" in portal_shell
    assert "preserveGuardNotice: true" in portal_shell
    assert 'data-testid="portal-guard-banner"' in portal_shell
    assert "if (!hasEntitlement('review_manager')) return null;" in portal_shell
    assert "if (!hasEntitlement('digital_card')) return null;" in portal_shell


def test_10_launcher_ownership_guards_and_safe_stop(tmp_path):
    """FIX 5: stop_vajra.command preserves unrelated node listeners and removes stale PID files safely."""
    import os
    import shutil
    import socket
    from urllib.request import urlopen

    stop_sh = (REPO_ROOT / "stop_vajra.command").read_text(encoding="utf-8")
    start_sh = (REPO_ROOT / "start_vajra.command").read_text(encoding="utf-8")
    start_bat = (REPO_ROOT / "start_vajra.bat").read_text(encoding="utf-8")
    stop_bat = (REPO_ROOT / "stop_vajra.bat").read_text(encoding="utf-8")

    assert 'grep -qE "uvicorn|vite|node|$ROOT_DIR"' not in stop_sh
    assert "is_vajra_owned_pid" in stop_sh
    assert "Win32_Process" in start_bat and "CommandLine" in start_bat
    assert "Win32_Process" in stop_bat and "Skipping non-project PID" in stop_bat
    assert 'project_listener_state "$PRODUCT_B_PORT" "$PRODUCT_B_DIR" "vite"' in start_sh

    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("Node.js binary not available in PATH")

    def free_port():
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

    p_backend = free_port()
    p_a = free_port()
    p_b = free_port()

    runtime_dir = REPO_ROOT / ".vajra_runtime"
    runtime_dir.mkdir(exist_ok=True)
    stale_pid_file = runtime_dir / "backend.pid"
    had_pid_file = stale_pid_file.exists()
    prev_pid_content = stale_pid_file.read_text(encoding="utf-8") if had_pid_file else None

    unrelated_proc = subprocess.Popen(
        [
            node_bin,
            "-e",
            f"const http=require('http'); const s=http.createServer((q,r)=>r.end('OK_UNRELATED')); s.listen({p_b}, '127.0.0.1');",
        ],
        cwd="/tmp",
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        # Wait until unrelated node listener accepts HTTP
        for _ in range(30):
            try:
                if urlopen(f"http://127.0.0.1:{p_b}/", timeout=0.5).read() == b"OK_UNRELATED":
                    break
            except Exception:
                time.sleep(0.1)
        assert urlopen(f"http://127.0.0.1:{p_b}/", timeout=1).read() == b"OK_UNRELATED"

        # Seed a stale/reused PID pointing at the unrelated node process
        stale_pid_file.write_text(f"{unrelated_proc.pid}\n", encoding="utf-8")

        env = os.environ.copy()
        env["VAJRA_BACKEND_PORT"] = str(p_backend)
        env["VAJRA_PRODUCT_A_PORT"] = str(p_a)
        env["VAJRA_PRODUCT_B_PORT"] = str(p_b)

        if os.name == "nt" or not Path("/bin/bash").exists():
            pytest.skip("POSIX /bin/bash launcher test not applicable on Windows")
        stop_res = subprocess.run(
            ["/bin/bash", str(REPO_ROOT / "stop_vajra.command")],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
        )
        assert stop_res.returncode == 0, stop_res.stderr
        assert f"Skipping non-project PID {unrelated_proc.pid}" in stop_res.stdout
        assert unrelated_proc.poll() is None, "stop_vajra.command killed unrelated /tmp node process!"
        assert urlopen(f"http://127.0.0.1:{p_b}/", timeout=1).read() == b"OK_UNRELATED"
        assert not stale_pid_file.exists()
    finally:
        if unrelated_proc.poll() is None:
            unrelated_proc.terminate()
            unrelated_proc.wait(timeout=3)
        if had_pid_file and prev_pid_content is not None:
            stale_pid_file.write_text(prev_pid_content, encoding="utf-8")
        elif stale_pid_file.exists():
            stale_pid_file.unlink()


def test_11_migration_backup_collision_resistance_and_wal_rollback(tmp_path):
    """FIX 6: Consecutive --apply calls within the same second never overwrite backups and preserve WAL integrity."""
    import shutil
    from datetime import datetime, timezone
    from unittest.mock import patch
    from backend.app.core.database.storage import ReviewStore
    import scripts.audit_and_migrate_unified_entitlements as mig_mod

    db_path = tmp_path / "wal_mig_test.sqlite3"
    backup_dir = tmp_path / "backups"
    store = ReviewStore(database_path=str(db_path))
    now = time.time()
    with store._connect() as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.execute(
            """
            INSERT INTO tenants (id, business_name, status, platform, review_url, category, entitlements_json, created_at, updated_at)
            VALUES ('wal_ambig', 'WAL Ambiguous', 'active', 'google', '', 'Cafe', NULL, ?, ?)
            """,
            (now, now),
        )
        con.execute(
            """
            INSERT INTO tenants (id, business_name, status, platform, review_url, category, entitlements_json, created_at, updated_at)
            VALUES ('wal_card', 'WAL Card', 'active', 'google', '', 'Cafe', '["digital_card"]', ?, ?)
            """,
            (now, now),
        )

    # Pin timestamp to prove same-second / same-microsecond collision resistance
    fixed_dt = datetime(2026, 12, 5, 18, 0, 0, 123456, tzinfo=timezone.utc)
    with patch.object(mig_mod, "datetime") as mock_dt:
        mock_dt.now.return_value = fixed_dt
        res1 = mig_mod.apply_safe_migration(db_path, backup_dir=backup_dir, backfill_missing_profiles=True)
        res2 = mig_mod.apply_safe_migration(db_path, backup_dir=backup_dir, backfill_missing_profiles=True)

    bak1 = Path(res1["backup_path"])
    bak2 = Path(res2["backup_path"])
    assert bak1 != bak2
    assert bak1.is_file() and bak2.is_file()
    assert "wal_ambig" in res1["created_profiles"]
    assert "wal_card" in res1["created_profiles"]
    assert res2["created_profiles"] == []
    assert res2["updated_entitlements"] == []

    # Verify ambiguous tenant remained NULL and integrity holds across main + backups
    import gc
    from contextlib import closing
    for check_path in (db_path, bak1, bak2):
        with closing(sqlite3.connect(str(check_path))) as con:
            assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

    with closing(sqlite3.connect(str(db_path))) as con:
        assert con.execute("SELECT entitlements_json FROM tenants WHERE id = 'wal_ambig'").fetchone()[0] is None
        assert json.loads(con.execute("SELECT entitlements_json FROM tenants WHERE id = 'wal_card'").fetchone()[0]) == ["digital_card"]

    # Rollback verification: restore pre-first-migration backup into a clean restored file & over db_path
    del store
    gc.collect()
    for suffix in ("-wal", "-shm"):
        side = Path(f"{db_path}{suffix}")
        if side.exists():
            side.unlink()
    shutil.copy2(bak1, db_path)
    with closing(sqlite3.connect(str(db_path))) as con:
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert con.execute("SELECT COUNT(*) FROM business_profiles WHERE tenant_id = 'wal_ambig'").fetchone()[0] == 0


def test_12_session_status_and_admin_owner_cookie_isolation(unified_env):
    """Non-failing session-status returns 200 when logged out and isolates admin vs owner cookies."""
    anon = unified_env["anon"]

    # 1. Signed-out probe returns 200 authenticated=False (no console 401), while strict /auth/session keeps 401
    st_owner = anon.get("/api/auth/session-status")
    assert st_owner.status_code == 200 and st_owner.json()["authenticated"] is False
    st_admin = anon.get("/api/auth/session-status?scope=admin")
    assert st_admin.status_code == 200 and st_admin.json()["authenticated"] is False
    assert anon.get("/api/auth/session").status_code == 401

    # 2. Simulate one browser holding concurrent Admin (/admin) and Owner (/owner) sessions
    shared_browser = TestClient(app)

    # Non-admin login with admin scope never sets nasta_admin_session and cannot access platform endpoints
    bad_client = TestClient(app)
    bad_admin = bad_client.post(
        "/api/auth/login",
        json={"email": "owner-both@vajra.test", "password": "OwnerPass123!", "session_scope": "admin"},
    )
    assert bad_admin.status_code == 200
    assert bad_admin.json()["user"]["is_platform_admin"] is False
    assert "nasta_admin_session" not in bad_client.cookies
    assert bad_client.get("/api/auth/session-status?scope=admin").json()["authenticated"] is False
    assert bad_client.patch(
        "/api/platform/tenants/ten_both/entitlements",
        json={"entitlements": ["review_manager"]},
    ).status_code == 403

    # Platform admin logs into /admin -> gets nasta_admin_session
    ok_admin = shared_browser.post(
        "/api/auth/login",
        json={"email": "vajra.techworks@gmail.com", "password": "AdminPass123!", "session_scope": "admin"},
    )
    assert ok_admin.status_code == 200
    assert "nasta_admin_session" in shared_browser.cookies

    # Business owner logs into /owner in same browser -> sets ONLY nasta_owner_session without clobbering admin
    ok_owner = shared_browser.post(
        "/api/auth/login",
        json={"email": "owner-both@vajra.test", "password": "OwnerPass123!", "tenant_id": "ten_both", "session_scope": "owner"},
    )
    assert ok_owner.status_code == 200
    assert "nasta_owner_session" in shared_browser.cookies
    assert "nasta_admin_session" in shared_browser.cookies

    # Both tabs remain functional simultaneously without 403 cross-tab clobbering!
    assert shared_browser.get("/api/auth/session-status?scope=admin").json()["user"]["is_platform_admin"] is True
    assert shared_browser.get("/api/auth/session-status").json()["user"]["is_platform_admin"] is False
    ent_patch = shared_browser.patch(
        "/api/platform/tenants/ten_both/entitlements",
        json={"entitlements": ["review_manager", "digital_card"]},
    )
    assert ent_patch.status_code == 200, ent_patch.text

    # Logging out owner scope preserves admin session cleanly
    shared_browser.post("/api/auth/logout?scope=owner")
    assert shared_browser.get("/api/auth/session-status?scope=owner").json()["authenticated"] is False
    assert shared_browser.get("/api/auth/session-status?scope=admin").json()["authenticated"] is True


