# VAJRA AI — Tenant Account Removal & Suspension-Gated Deletion Implementation Report

**Date:** 2026-12-06  
**Status:** **FIXED AND VERIFIED**  
**Scope:** Root-cause fix for `POST /api/platform/tenants/artisan_coffee/remove` HTTP 500, transactional audit-log rollback, suspension-gated soft-deletion, Removed Accounts management, and restoration workflow across backend API, SQLite storage, and VAJRA Admin Panel UI.

---

## 0. HTTP 500 Root Cause & Resolution Summary

- **Observed Error:** `POST /api/platform/tenants/artisan_coffee/remove` returned `500 Internal Server Error`.
- **Exact Python Exception (`.vajra_runtime/logs/backend.log`):**
  ```text
  File "backend/app/api/routes.py", line 2076, in remove_tenant_admin
    result = store.remove_tenant(...)
  File "backend/app/core/database/storage.py", line 835, in remove_tenant
    cur = db.execute("""
  sqlite3.OperationalError: no such column: previous_status
  ```
- **Why It Occurred:**
  1. `start_vajra.command` starts `uvicorn` without `ENVIRONMENT=development`, so `ReviewStore.__init__` executes `_validate_authoritative_schema()` rather than `_init_dev_test_db()`.
  2. `Project_Files/Data/nasta-ghar/reviews.sqlite3` had `artisan_coffee` in `status = 'suspended'`, but its `tenants` table did not yet have `deleted_at`, `deleted_by`, or `previous_status` columns.
  3. Because `_validate_authoritative_schema()` permitted those columns as optional, startup succeeded, while `remove_tenant()` and `restore_tenant()` unconditionally issued `UPDATE tenants SET previous_status = ..., deleted_at = ..., deleted_by = ...`, triggering `sqlite3.OperationalError`.
  4. Additionally, `emit_security_event()` ran after `store.remove_tenant()` committed, and unexpected exceptions were uncaught.
- **Root-Cause Fix:**
  1. Made `ReviewStore.remove_tenant()` and `ReviewStore.restore_tenant()` inspect `PRAGMA table_info(tenants)` and support both migrated schemas (updating `previous_status`, `deleted_at`, `deleted_by`) and pre-migration authoritative schemas (atomically updating `status = 'removed'` / `'suspended'` and `updated_at`).
  2. Integrated `on_before_commit` audit-event emission inside the `BEGIN IMMEDIATE` transaction in `remove_tenant()` and `restore_tenant()` so any audit-logging failure automatically rolls back the SQLite transaction.
  3. Wrapped unexpected exceptions in `routes.py` with `logger.exception(...)` and a clean `500` JSON response (`"Tenant removal failed due to an internal error. No changes were applied."`) with zero internal traceback leakage.
  4. Updated `VajraAdmin.jsx` Removed Accounts date rendering to fall back to `rt.updated_at` when `rt.deleted_at` is absent.
  5. *(Operational note: restart the local backend process `uvicorn` if it was started before these edits so the running server loads the fixed code.)*

---

## 1. Files Modified & Created

### Backend
- **`backend/app/core/database/storage.py`:**
  - Added soft-delete columns (`deleted_at`, `deleted_by`, `previous_status`) and index `idx_tenants_status_deleted` to `tenants`.
  - Updated `_validate_authoritative_schema()` to allow `deleted_at`, `deleted_by`, and `previous_status` as backward-compatible optional columns on `tenants`.
  - Updated `list_tenants(include_removed: bool = False)` to exclude removed tenants from normal tenant listings by default.
  - Added `list_removed_tenants()` to list soft-deleted accounts ordered by removal timestamp.
  - Added atomic `remove_tenant()` and `restore_tenant()` using `BEGIN IMMEDIATE` transactions.
  - Updated `upsert_tenant()` QR deactivation status check to include `'removed'`.
- **`backend/app/schemas.py`:**
  - Added `TenantRemoveRequest` requiring `confirm_tenant_id`.
- **`backend/app/api/routes.py`:**
  - `GET /api/platform/tenants`: excludes removed tenants (`include_removed=False`).
  - `GET /api/platform/tenants/removed`: returns removed accounts for platform administrators.
  - `POST /api/platform/tenants/{business_id}/remove`: enforces `require_platform_admin`, exact `confirm_tenant_id` match, suspension-gated deletion, QR deactivation, config sync, and `TENANT_ACCOUNT_REMOVED` security audit event emission.
  - `POST /api/platform/tenants/{business_id}/restore`: enforces `require_platform_admin`, restores tenant into `suspended` state, syncs config, and emits `TENANT_ACCOUNT_RESTORED` security audit event.
  - `PATCH /api/platform/tenants/{business_id}/status`: rejects direct status updates on removed tenants (`409 Conflict`) until restored via `/restore`.
  - `GET /api/businesses/by-domain/{domain}`: tightened status check from `== "suspended"` to `!= "active"` so removed tenants are blocked.

### Frontend
- **`NastaGhar/frontend/src/components/admin/AdminIcons.jsx`:**
  - Added uniform `16px` `TrashIcon` and `RotateCcwIcon` SVG icons.
- **`NastaGhar/frontend/src/components/VajraAdmin.jsx`:**
  - Added **Remove** danger button (`vajra-btn vajra-btn-sm vajra-btn-danger`, `9px` radius, `36px` height) inside `Quick Links & Tools` on desktop and responsive cards on mobile.
  - Disabled **Remove** for active tenants with tooltip `"Suspend this account before removing it."`.
  - Added **Remove Tenant Account** confirmation modal displaying Business Name, Tenant ID, Owner Email, Current Status, suspension warning, exact Tenant ID confirmation input, `Cancel`, and `Confirm Account Removal` danger button.
  - Added **Removed Accounts (N)** view toggle in Tenant Directory top actions displaying Business Name, Tenant ID, Owner Account, Removal Date, Removed By, and **Restore Account** action.

### Tests
- **`Project_Files/Tests/api/test_tenant_account_removal.py`:**
  - Isolated scratch-database pytest suite covering all 13 required scenarios.

---

## 2. Database Schema Changes

- Added to `tenants`:
  - `deleted_at REAL DEFAULT NULL`
  - `deleted_by TEXT DEFAULT NULL`
  - `previous_status TEXT DEFAULT NULL`
- Added index:
  - `CREATE INDEX IF NOT EXISTS idx_tenants_status_deleted ON tenants(status, deleted_at)`
- **Data Preservation:** Physical `DELETE FROM tenants` is never executed; all foreign-key-linked tables (`analytics_events`, `private_tickets`, `review_sessions`, `business_profiles`, `tenant_documents`, `tenant_memberships`, and `security_audit_events`) remain completely intact for auditability and recovery.

---

## 3. Backend Authorization & Lifecycle Implementation

1. **Authorization:** All removal, removed-listing, and restoration endpoints require `Depends(require_platform_admin)`. Unauthenticated callers and non-admin tenant owners receive `401` or `403`.
2. **Mandatory Suspension Gate:** `remove_tenant()` verifies `status == 'suspended'` inside a `BEGIN IMMEDIATE` SQLite transaction. Active tenants return `409 Conflict` (`"Suspend this account before removing it."`).
3. **Exact Confirmation Check:** `POST /api/platform/tenants/{business_id}/remove` rejects mismatched `confirm_tenant_id` with `400 Bad Request`.
4. **Concurrency Safety:** Conditional `UPDATE tenants ... WHERE id = ? AND status = 'suspended' AND deleted_at IS NULL` guarantees at most one concurrent request can remove a tenant (`rowcount == 1`); competing requests fail cleanly with `409 Conflict`.
5. **Session & Access Lockdown:**
   - All active rows in `sessions` for `active_tenant_id` are immediately revoked (`revoked_at = now`).
   - Owner login (`POST /api/auth/login`) and public/portal routes (`/api/businesses/...`, `/api/tenants/by-slug/...`, `/api/b/...`, `/api/card/...`) reject non-`active` (`suspended` / `removed`) tenants with `403`.
6. **Audit Trail:** Both removal (`TENANT_ACCOUNT_REMOVED`, `HIGH`) and restoration (`TENANT_ACCOUNT_RESTORED`, `MEDIUM`) emit structured events via `emit_security_event()`.

---

## 4. Soft-Deletion & Restoration Behavior

- **Removal:** Transitions `status` from `'suspended'` to `'removed'`, records `previous_status`, `deleted_at`, and `deleted_by` (admin email), and excludes the tenant from `GET /api/platform/tenants`.
- **Restoration:** `POST /api/platform/tenants/{business_id}/restore` clears `deleted_at`, `deleted_by`, and `previous_status`, and sets `status = 'suspended'`. Restored tenants **never** auto-reactivate; an administrator must explicitly reactivate them via `PATCH /api/platform/tenants/{business_id}/status`.

---

## 5. Verification Results

### 5.1 Frontend Builds & Lint
- `npm --prefix NastaGhar/frontend run build`: **Passed** (`✓ built in 101ms`).
- `npm --prefix Digital_Card/frontend run build`: **Passed** (`✓ built in 79ms`).
- `npm --prefix NastaGhar/frontend run lint` (`oxlint`): **0 errors** (67 pre-existing warnings outside Admin Panel).

### 5.2 Isolated Scratch-Database Backend Tests
Command:
```bash
.venv/bin/pytest Project_Files/Tests/api/test_tenant_account_removal.py Project_Files/Tests/api/test_phase_a6_4_final_verification.py::test_task4_real_security_center_browser_playwright_e2e Project_Files/Tests/test_unified_architecture_and_appearance_governance.py Project_Files/Tests/api/test_phase_a6_security_shield.py
```
Result: **31 passed, 5 warnings in 7.73s**.

All Tenant Account Removal & HTTP 500 regression requirements verified:
1. Active tenant cannot be removed (`409`).
2. Suspended tenant can be removed (`200`).
3. Incorrect tenant ID confirmation rejected (`400`).
4. Unauthorized/non-admin callers rejected (`401`/`403`).
5. Removed tenant sessions revoked and re-login blocked (`403`).
6. Removed tenant public business routes blocked (`403`).
7. Removed tenant excluded from normal tenant listing.
8. Removed tenant visible in `/api/platform/tenants/removed`.
9. Restore operation succeeds (`200`).
10. Restored tenant remains `suspended` until explicit reactivation.
11. Historical `analytics_events`, `private_tickets`, and `security_audit_events` preserved intact.
12. Concurrent `remove_tenant` execution (5 threads) allows exactly 1 success and 4 clean rejections.
13. Existing Suspend and Reactivate (`PATCH /status`) operations pass.
14. Repeated removal request returns `409 Conflict` (`"Tenant '...' is already removed."`).
15. Audit logging failure rolls back the `BEGIN IMMEDIATE` transaction cleanly (`500`, zero partial state, no traceback leak).
16. Unmigrated `tenants` schema (reproducing `reviews.sqlite3` without `deleted_at`/`deleted_by`/`previous_status`) removes and restores `artisan_coffee` cleanly (`200`).

### 5.3 Visual & 6-Viewport Playwright Verification
1. **6-Viewport Geometry Verification** (`1920x1080`, `1440x900`, `1024x768`, `768x1024`, `390x844`, `360x800`):
   - `PLAYWRIGHT_PHASE2_RESPONSIVE_SUCCESS`
   - `docOverflow: False`, `stdHeights: [40]`, `smHeights: [36]`, `stdRadii: ['9px']`, `smRadii: ['9px']`, `clipped: []`, `pkgRowMismatches: 0`, `pkgCrossRowXMismatches: 0`, `overlaps: 0`.
2. **End-to-End Removal & Restoration UI Workflow** (`verify_tenant_removal_ui.py`):
   - `PLAYWRIGHT_TENANT_REMOVAL_E2E_SUCCESS`
   - Verified disabled `Remove` button + tooltip on active tenants, enabled `Remove` on suspended tenants, mismatch vs exact ID validation in confirmation modal, removal from directory, `Removed Accounts (1)` view, mobile `390x844` card layout, and `Restore Account` returning tenant to `suspended` state.

---

## 6. Screenshot Evidence Paths

- **6-Viewport Responsive Acceptance:**
  - `/Users/tushi/.gemini/antigravity/brain/a12bfbb2-3e0c-4ae5-8659-7868cacb5e55/admin_phase2_screenshots/vp_1920x1080.png`
  - `/Users/tushi/.gemini/antigravity/brain/a12bfbb2-3e0c-4ae5-8659-7868cacb5e55/admin_phase2_screenshots/vp_1440x900.png`
  - `/Users/tushi/.gemini/antigravity/brain/a12bfbb2-3e0c-4ae5-8659-7868cacb5e55/admin_phase2_screenshots/vp_1024x768.png`
  - `/Users/tushi/.gemini/antigravity/brain/a12bfbb2-3e0c-4ae5-8659-7868cacb5e55/admin_phase2_screenshots/vp_768x1024.png`
  - `/Users/tushi/.gemini/antigravity/brain/a12bfbb2-3e0c-4ae5-8659-7868cacb5e55/admin_phase2_screenshots/vp_390x844.png`
  - `/Users/tushi/.gemini/antigravity/brain/a12bfbb2-3e0c-4ae5-8659-7868cacb5e55/admin_phase2_screenshots/vp_360x800.png`
- **Tenant Removal & Restoration E2E Captures:**
  - `/Users/tushi/.gemini/antigravity/brain/a12bfbb2-3e0c-4ae5-8659-7868cacb5e55/tenant_removal_screenshots/01_directory_desktop.png`
  - `/Users/tushi/.gemini/antigravity/brain/a12bfbb2-3e0c-4ae5-8659-7868cacb5e55/tenant_removal_screenshots/02_remove_modal_mismatch.png`
  - `/Users/tushi/.gemini/antigravity/brain/a12bfbb2-3e0c-4ae5-8659-7868cacb5e55/tenant_removal_screenshots/03_remove_modal_ready.png`
  - `/Users/tushi/.gemini/antigravity/brain/a12bfbb2-3e0c-4ae5-8659-7868cacb5e55/tenant_removal_screenshots/04_removed_accounts_desktop.png`
  - `/Users/tushi/.gemini/antigravity/brain/a12bfbb2-3e0c-4ae5-8659-7868cacb5e55/tenant_removal_screenshots/05_removed_accounts_mobile.png`
  - `/Users/tushi/.gemini/antigravity/brain/a12bfbb2-3e0c-4ae5-8659-7868cacb5e55/tenant_removal_screenshots/06_restored_mobile.png`

---

## 7. Remaining Limitations & Risks

- **Pre-existing Staging/Production DBs:** `_validate_authoritative_schema()` permits `deleted_at`, `deleted_by`, and `previous_status` as optional backward-compatible columns so existing unmigrated DBs do not fail startup validation, though those DBs should have the `ALTER TABLE tenants ADD COLUMN ...` statements applied before using soft-delete endpoints in `staging`/`production` mode.
- **Permanent Purge:** Physical deletion is intentionally not implemented; if future data-retention policies require permanent purging, it should be implemented as a separate, backup-verified administrative workflow.
