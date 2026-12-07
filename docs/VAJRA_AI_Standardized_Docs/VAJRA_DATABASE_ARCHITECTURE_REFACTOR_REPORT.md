# VAJRA AI — Database Architecture Refactor Report (Stage 2A, 2B & 2C)

**Date:** 2026-12-06  
**Scope:** Stage 2A (Database Infrastructure), Stage 2B (Domain Repositories), Stage 2C (Direct DB Access Removal)  
**Status:** Complete & Verified (Zero regressions)

---

## 1. New Database Architecture

The monolithic persistence implementation in `backend/app/core/database/storage.py` (`2,242` lines) has been refactored into a layered architecture while preserving `ReviewStore` as a full backward-compatible facade:

1. **Configuration & Safety Layer (`database_config.py`)**
   - Centralizes `DatabaseConfig.resolve()`, `get_repo_root()`, `get_environment()`, `is_test_environment()`, `get_protected_db_paths()`, `assert_not_production_db()`, and `set_secure_file_permissions()`.
   - Preserves all test-mode production DB safety guards and `0600` POSIX file permissions.
2. **Connection & Lifecycle Layer (`connection.py`)**
   - `create_sqlite_connection()` and `DatabaseConnectionFactory` create isolated per-request/per-operation SQLite connections with `sqlite3.Row`, `PRAGMA foreign_keys = ON`, and optional WAL pragmas.
   - No global shared connection state.
3. **Transaction Layer (`transaction.py`)**
   - `transaction(connect_fn, immediate=False)` and `read_connection(connect_fn)` manage atomic commit/rollback via the connection context manager and close connections cleanly in `finally` (while preserving compatibility with lightweight test wrapper objects).
4. **Schema Layer (`schema.py`)**
   - `init_dev_test_db()`, `seed_initial_tenants()`, and `validate_authoritative_schema()` separate dev/test DDL & seeding from read-only staging/production schema validation.
5. **Domain Repository Layer**
   - `tenant_repository.py` (`TenantRepository`)
   - `user_repository.py` (`UserRepository`)
   - `session_repository.py` (`SessionRepository`)
   - `analytics_repository.py` (`AnalyticsRepository`)
   - `digital_card_repository.py` (`DigitalCardRepository`)
   - `document_repository.py` (`DocumentRepository`)
   - Existing specialized repositories preserved: `template_storage.py`, `review_studio_storage.py`, `review_content_storage.py`.
6. **Backward-Compatible Facade (`storage.py`)**
   - `ReviewStore` instantiates all domain repositories using a runtime `connect_proxy = lambda: self._connect()` so callers and tests that monkeypatch `store._connect` continue to intercept all repository queries.

---

## 2. Files Created and Modified

### Created
- `backend/app/core/database/database_config.py`
- `backend/app/core/database/connection.py`
- `backend/app/core/database/transaction.py`
- `backend/app/core/database/schema.py`
- `backend/app/core/database/tenant_repository.py`
- `backend/app/core/database/user_repository.py`
- `backend/app/core/database/session_repository.py`
- `backend/app/core/database/analytics_repository.py`
- `backend/app/core/database/digital_card_repository.py`
- `backend/app/core/database/document_repository.py`
- `Project_Files/Tests/test_stage2a_infrastructure.py`
- `Project_Files/Tests/test_stage2b_repositories.py`
- `docs/VAJRA_AI_Standardized_Docs/VAJRA_DATABASE_ARCHITECTURE_REFACTOR_REPORT.md`

### Modified
- `backend/app/core/database/storage.py` (refactored from `2,242` lines to `361` lines as a facade)
- `backend/app/api/routes.py` (removed direct `store._connect()` + raw SQL password update at line 668)
- `backend/app/core/database/slug_migration.py` (replaced direct `sqlite3.connect(str(db_path))` with `create_sqlite_connection`)
- `docs/VAJRA_AI_Standardized_Docs/VAJRA_CODEBASE_CLEANUP_AUDIT.md` (updated status)

---

## 3. SQL Queries Moved into Repositories

| Repository | Tables Owned | Methods Extracted |
|---|---|---|
| `TenantRepository` | `tenants` (plus `business_profiles` identity overlay) | `get_tenant`, `get_tenant_by_domain`, `get_tenant_by_slug`, `slug_exists`, `resolve_tenant_id`, `tenant_exists`, `list_tenants`, `list_removed_tenants`, `remove_tenant`, `restore_tenant`, `get_tenant_admin_details`, `upsert_tenant` |
| `UserRepository` | `users`, `tenant_memberships` | `create_user`, `get_user_by_email`, `get_user_by_id`, `update_user_password`, `set_user_active`, `mark_platform_admin`, `add_membership`, `get_membership`, `list_user_memberships`, `remove_membership` |
| `SessionRepository` | `sessions`, `review_sessions` | `create_session`, `get_session`, `update_session_active_tenant`, `revoke_session`, `revoke_all_user_sessions`, `clean_expired_sessions`, `create_review_session`, `get_review_session` |
| `AnalyticsRepository` | `analytics_events`, `preview_analytics_events`, `private_tickets` | `add_event`, `list_events`, `list_preview_events`, `add_ticket`, `list_tickets`, `ticket_count`, `update_ticket_status` |
| `DigitalCardRepository` | `business_profiles` | `get_business_profile`, `upsert_business_profile`, `set_profile_published`, `get_card_studio_state`, `save_card_studio_draft`, `publish_card_studio`, `reset_card_studio_default`, `get_shared_business_profile`, `update_shared_business_profile`, `update_shared_business_logo` |
| `DocumentRepository` | `tenant_documents` | `add_tenant_document`, `get_tenant_document`, `get_document_by_id`, `list_tenant_documents`, `delete_tenant_document`, `set_document_published`, `update_tenant_document` |

---

## 4. Direct Database Access Remaining and Why

A repository-wide `grep` for `sqlite3.connect` and `_connect(` across `backend/` confirmed zero remaining direct DB calls in `backend/app/api/`, `backend/app/core/auth/`, or `slug_migration.py`. Only three `sqlite3.connect` calls remain in `backend/`:

1. `backend/app/core/database/connection.py:22` — The centralized connection factory itself.
2. `backend/app/core/security/security_store.py:82` — Connects to the isolated `security_shield.sqlite3` database (separate from `reviews.sqlite3` by design).
3. `backend/app/core/security/code_integrity.py:201` — Opens a read-only SQLite URI (`?mode=ro`) to run `PRAGMA quick_check(1)` and DDL integrity hashing.

---

## 5. ReviewStore Backward Compatibility

- All existing `ReviewStore` method signatures, return shapes, exception types (`LookupError`, `ValueError`, `KeyError`, `RuntimeError`), and internal attributes (`self.path`, `self.template_repo`, `self.studio_repo`, `self.content_repo`) remain unchanged.
- `ReviewStore` also exposes `tenant_repo`, `user_repo`, `session_repo`, `analytics_repo`, `document_repo`, and `digital_card_repo` for direct domain access.
- Passing `lambda: self._connect()` to all repositories ensures existing tests that monkeypatch `store._connect` (such as `test_14_database_failure_rolls_back`) continue to function identically.

---

## 6. Security and Tenant-Isolation Verification

- All queries remain parameterized (`?`).
- Tenant-scoped queries continue filtering on indexed `tenant_id` columns (`analytics_events`, `private_tickets`, `review_sessions`, `tenant_documents`, `business_profiles`).
- `remove_tenant` and `restore_tenant` continue executing atomically inside `BEGIN IMMEDIATE` transactions with session revocation and `on_before_commit` audit hook support.
- `POST /api/auth/change-password` in `backend/app/api/routes.py` now delegates to `store.update_user_password(ctx.user_id, new_hash)`.

---

## 7. Tests Executed and Actual Results

1. **Stage 2A Infrastructure Tests** (`.venv/bin/pytest Project_Files/Tests/test_stage2a_infrastructure.py -v`)
   - **4 passed** (`test_connection_factory_creates_isolated_connections`, `test_transaction_commit_and_rollback`, `test_concurrent_request_isolation`, `test_database_config_test_guard`).
2. **Stage 2B Repository & Facade Tests** (`.venv/bin/pytest Project_Files/Tests/test_stage2b_repositories.py Project_Files/Tests/test_multi_tenant_auth.py Project_Files/Tests/api/test_tenant_account_removal.py -q`)
   - **26 passed**.
3. **Schema Migration & Optimization Tests** (`.venv/bin/pytest Project_Files/Tests/test_phase2_schema_migration.py Project_Files/Tests/test_database_tenant_optimization.py -q`)
   - **26 passed**.
4. **Shared Profile & Rollback Tests** (`.venv/bin/pytest Project_Files/Tests/api/test_shared_profile_api.py Project_Files/Tests/test_stage2a_infrastructure.py Project_Files/Tests/test_stage2b_repositories.py -q`)
   - **19 passed**.
5. **Full Backend Regression Suite** (`.venv/bin/pytest Project_Files/Tests/ -q`)
   - Baseline before Stage 2: `1109 passed, 4 skipped, 5 failed` (pre-existing failures in `test_phase_a4_customer_journey.py::test_restricted_healthcare_enforcement` and 4 `artisan_coffee` tests in `test_review_assistant.py`).
   - Final after Stage 2A/2B/2C: **`1114 passed, 4 skipped, 5 failed`** (same 5 pre-existing failures + 5 new Stage 2 tests passing; **0 regressions**).
6. **Frontend Production Builds**
   - `npm --prefix NastaGhar/frontend run build`: **Passed** (`dist/assets/index-DpHsyYD8.js`, 0 errors).
   - `npm --prefix Digital_Card/frontend run build`: **Passed** (`dist/assets/index-D-aAXBF5.js`, 0 errors).

---

## 8. Remaining Technical Debt (Scheduled for Later Stages)

- **Stage 3:** Split `backend/app/api/routes.py` (`3,535` lines) into domain routers and disambiguate `backend/app/core/auth/security_store.py` vs `backend/app/core/security/security_store.py`.
- **Stage 4:** Clean up `67` `oxlint` unused-variable warnings in `NastaGhar/frontend/src/` and audit `OwnerPortal.jsx` usage of `AdminDesignSystem.css`.
- **Stage 5:** Remove confirmed unused files (`AdminDesignSystemPrototype.jsx`, `DigitalCardRedesign.css`, `0`-byte root DB stubs) upon approval.

---

## 9. Git Diff Summary

```text
 backend/app/api/routes.py                    |    7 +-
 backend/app/core/database/slug_migration.py  |   44 +-
 backend/app/core/database/storage.py         | 2194 +++-----------------------
```
Plus 10 new backend database modules/repositories, 2 new Stage 2 test suites, and 2 updated documentation reports.
