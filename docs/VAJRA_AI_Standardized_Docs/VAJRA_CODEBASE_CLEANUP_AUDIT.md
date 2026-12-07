# VAJRA AI — Complete Codebase Cleanup, Deduplication & Architecture Audit (Phase 1)

**Date:** 2026-12-06  
**Phase:** Stages 1–6 Complete  
**Status:** Complete (See [VAJRA_CODEBASE_CLEANUP_FINAL_REPORT.md](file:///Volumes/D-Drive/Developer/Customer_Churn_Predection_NLP/docs/VAJRA_AI_Standardized_Docs/VAJRA_CODEBASE_CLEANUP_FINAL_REPORT.md))

---

## 1. Executive Summary

A read-only audit of the VAJRA AI repository (`backend/`, `NastaGhar/frontend/`, `Digital_Card/frontend/`, `scripts/`, `docs/`, `Project_Files/`) identified four structural cleanup areas:
1. **Monolithic Database & API Modules:** `backend/app/core/database/storage.py` (`2,242` lines) and `backend/app/api/routes.py` (`3,538` lines) combine unrelated domains, and `routes.py:668` executes raw SQL (`UPDATE users SET password_hash = ?`) outside the storage layer.
2. **Duplicate / Conflicting Naming & Utilities:** Two `security_store.py` modules (`backend/app/core/auth/security_store.py` vs `backend/app/core/security/security_store.py`) and duplicated `api.js` / `appearancePresets.js` across `NastaGhar/frontend` and `Digital_Card/frontend`.
3. **Unreferenced Frontend Prototypes & Unused CSS/Vars:** `AdminDesignSystemPrototype.jsx` (`578` lines), `DigitalCardRedesign.css`, `0`-byte root SQLite stubs (`reviews.db`, `reviews_multitenant.sqlite3`), and `67` `oxlint` unused-variable warnings in `NastaGhar/frontend`.
4. **Root-Level Historical Reports & Staging Snapshots:** ~22 historical phase reports at repo root alongside `docs/VAJRA_AI_Standardized_Docs/`.

---

## 2. Detailed Audit Inventory (Proposed Merges, Refactors & Deletions)

### 2.1 Backend — Database & Connection Centralization

| File Path | Current Responsibility | Why Potentially Redundant / Issue | References & Imports Found | Tests Depend On It? | Proposed Action | Risk Level | Dependencies Affected |
|---|---|---|---|---|---|---|---|
| `backend/app/core/database/storage.py` (`2,242` lines) | Monolithic SQLite persistence for tenants, users, memberships, sessions, analytics, preview analytics, private tickets, business profiles, documents, and card studio | Combines 8+ domains and connection/schema logic in one class (`ReviewStore`), making maintenance and isolated testing harder | Imported across `routes.py`, `auth.py`, `studio_routes.py`, `template_routes.py`, `qr_routes.py`, `service.py`, and 40+ tests | **Yes (Core)** | Extract `connection.py`, `transaction.py`, `schema.py` + domain repositories (`tenant_repository.py`, `user_repository.py`, `session_repository.py`, `analytics_repository.py`, `digital_card_repository.py`, `document_repository.py`), keeping `ReviewStore` as a backward-compatible facade | **Medium** | All backend API routes & tests (facade prevents breaking changes) |
| `backend/app/core/database/slug_migration.py` (`171` lines) | Tenant slug normalization and one-off slug migration | Line `151` calls raw `sqlite3.connect(str(db_path))` directly instead of shared connection helper | Imported by `storage.py`, `scripts/migrate_phase_a5_sessions.py` | **Yes** | Route connection through centralized `connection.py` | **Low** | `storage.py`, `migrate_phase_a5_sessions.py` |
| `backend/app/api/routes.py` (`3,538` lines) | All core HTTP endpoints (auth, reviews, analytics, tickets, admin tenants, profiles, documents, digital card, card studio) | Oversized single router; line `668` opens `store._connect()` directly to run `UPDATE users SET password_hash = ?` | Mounted in `backend/app/main.py` | **Yes (Core)** | Move raw SQL into `user_repository.update_password_hash()` and split routes into domain routers (`auth_routes.py`, `admin_tenant_routes.py`, `card_routes.py`, `document_routes.py`, `review_routes.py`) | **Medium** | `main.py`, `api/__init__.py` |
| `backend/app/core/auth/security_store.py` (`614` lines) | Login rate limiting, IP/account cooldowns, Redis/SQLite lockout state | Shares exact filename `security_store.py` with `backend/app/core/security/security_store.py`, causing developer confusion | Imported by `routes.py`, `main.py`, `test_sec04_*.py` | **Yes** | Rename/alias cleanly (e.g. `login_rate_limit_store.py` with re-export in `auth/security_store.py` for backward compatibility) | **Low** | `routes.py`, `main.py`, `test_sec04_*.py` |
| `backend/app/core/security/security_store.py` (`845` lines) | Security Shield incidents, audit events, and alert outbox | Filename collision with `auth/security_store.py` | Imported by `security_shield.py`, `alert_mailer.py`, `test_phase_a6_*.py` | **Yes** | Keep as Security Shield store; optionally use shared `connection.py` PRAGMA helper | **Low** | `security_shield.py`, `alert_mailer.py` |

### 2.2 Frontend — Unused Files, Prototypes & Duplicate Utilities

| File Path | Current Responsibility | Why Potentially Redundant / Unused | References & Imports Found | Tests Depend On It? | Proposed Action | Risk Level | Dependencies Affected |
|---|---|---|---|---|---|---|---|
| `NastaGhar/frontend/src/components/admin/AdminDesignSystemPrototype.jsx` (`578` lines) | Early design-system prototype showcase | Zero imports or runtime references anywhere in `NastaGhar/`, `Digital_Card/`, or `backend/` | Only self-export at line 18 | **No** | **Delete** in Phase 5 after user approval | **Low** | None |
| `Digital_Card/frontend/src/components/DigitalCardRedesign.css` | Obsolete CSS file from earlier card redesign | Zero imports anywhere in `Digital_Card/frontend/` or `NastaGhar/frontend/` | None found | **No** | **Delete** in Phase 5 after user approval | **Low** | None |
| `NastaGhar/frontend/src/components/admin/AdminDesignSystem.css` (`1,988` lines) | Prototype stylesheet | Imported by unused `AdminDesignSystemPrototype.jsx` AND `OwnerPortal.jsx:6` | `OwnerPortal.jsx:6` | Indirectly via `OwnerPortal.jsx` | Audit which classes `OwnerPortal.jsx` actually uses; extract needed classes or keep scoped | **Medium** | `OwnerPortal.jsx` |
| `NastaGhar/frontend/src/lib/appearancePresets.js` vs `Digital_Card/frontend/src/lib/appearancePresets.js` | URL/hex sanitization and background/header preset helpers | Near-identical helper implementations maintained in two places | `AdminBusinessAppearance.jsx`, `AdminDigitalCardPreview.jsx`, `DigitalCard.jsx`, `DigitalCardEditor.jsx` | Indirectly via builds | Keep separate build-safe copies OR extract shared pure JS package only if both Vite configs share cleanly | **Low** | Both frontends |
| `NastaGhar/frontend/src/lib/api.js` vs `Digital_Card/frontend/src/lib/api.js` | `apiFetch` / `API_BASE` wrapper | Nearly identical `fetch` wrapper across both frontends | Imported across all frontend components | Indirectly via builds | Standardize behavior; keep independent if Vite root isolation is preferred | **Low** | Both frontends |
| `NastaGhar/frontend/src/` (`67` `oxlint` warnings) | Unused variables/imports across templates and portal files | Unused props/imports (`ClinicDentalStudio.jsx`, `ClinicMultiSpecialty.jsx`, `FallbackTemplate.jsx`, `OwnerPortal.jsx`, `ProductAReviewSetup.jsx`) | Reported by `npm --prefix NastaGhar/frontend run lint` | **No** | Clean unused variables/imports (`_`-prefix or remove) to achieve 0 warnings | **Low** | None |

### 2.3 Root Leftovers, Scripts & Documentation

| File Path | Current Responsibility | Why Potentially Redundant / Unused | References & Imports Found | Tests Depend On It? | Proposed Action | Risk Level | Dependencies Affected |
|---|---|---|---|---|---|---|---|
| `reviews.db` (`0` bytes) & `reviews_multitenant.sqlite3` (`0` bytes) | Empty 0-byte SQLite placeholder files in repo root | Leftover empty files from Nov 27; real local DBs live under `Project_Files/Data/` | Check `.gitignore` / tests before removal | Verify first | **Delete** after confirming no test expects empty root stubs | **Low** | None |
| Root-level phase reports (`PRODUCT_A_*.md`, `STAGE_2C*.md`, `AHRE_*.md`, `AQRM_*.md`, `CSTO_*.md`) | Historical stage/gate reports | Clutters repository root; standardized docs live in `docs/VAJRA_AI_Standardized_Docs/` | Referenced only as historical docs | **No** | Archive into `docs/archive/` (do not delete) after approval | **Low** | None |
| `Project_Files/Staging_Deployment/app/` | Embedded staging copy of source tree | Full duplicate source snapshot inside `Project_Files/` | Release manifest | Staging manifest check | Leave untouched unless explicitly authorized to prune staging snapshots | **Medium** | Staging release manifest |

---

## 3. Target Incremental Refactoring Plan (Pending Approval)

1. **Stage 2 — Database Centralization:** Create `backend/app/core/database/connection.py`, `transaction.py`, `schema.py`, and domain repositories (`tenant_repository.py`, `user_repository.py`, `session_repository.py`, `analytics_repository.py`, `digital_card_repository.py`, `document_repository.py`) behind `ReviewStore` facade. Remove raw SQL from `routes.py:668` and raw `sqlite3.connect` from `slug_migration.py`.
2. **Stage 3 — Backend Route & Service Deduplication:** Split `routes.py` into domain routers (`auth_routes.py`, `admin_tenant_routes.py`, `card_routes.py`, `document_routes.py`, `review_routes.py`) and disambiguate `auth/security_store.py`.
3. **Stage 4 — Frontend Cleanup:** Remove `67` `oxlint` unused-variable warnings; audit `OwnerPortal.jsx` usage of `AdminDesignSystem.css`.
4. **Stage 5 — Confirmed Unused File Cleanup:** Remove `AdminDesignSystemPrototype.jsx`, `DigitalCardRedesign.css`, and 0-byte root DB stubs after user sign-off.
5. **Stage 6 — Full Regression & Documentation:** Run full pytest suite, both frontend builds, both lint checks, startup/shutdown verification, and produce `VAJRA_CODEBASE_CLEANUP_FINAL_REPORT.md`.
