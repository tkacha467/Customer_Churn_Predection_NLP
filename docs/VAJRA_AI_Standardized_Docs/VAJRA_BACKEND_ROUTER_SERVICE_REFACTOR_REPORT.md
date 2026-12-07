# VAJRA AI — Backend Router, Service Layer & Security Refactor Report (Stage 3)

**Date:** 2026-12-06  
**Scope:** Phases 3A–3F (Route Audit, Domain Router Separation, Service Extraction, Security Module Disambiguation, Dependency Deduplication, Full Regression)  
**Status:** Complete & Verified (Zero regressions vs Stage 2 baseline)

---

## 1. Before / After Architecture

### Before
- `backend/app/api/routes.py` (`3,535` lines) contained all HTTP endpoints, inline authentication/Turnstile flows, tenant onboarding/soft-delete/appearance logic, analytics date-window parsing, file/image validation, and shared utilities in a single module.
- `backend/app/core/auth/security_store.py` (login rate-limiting/Redis lockout) shared the exact filename `security_store.py` with `backend/app/core/security/security_store.py` (Security Shield incidents & audit outbox).

### After
- **Shared Dependencies & Validation (`backend/app/api/dependencies.py`):** Centralizes `validate_business_id`, `canonical_tenant_id`, `get_client_ip`, `resolve_tenant_review_context`, `resolve_request_language`, `enforce_customer_rate_limit`, `run_inference_off_loop`, `session_ctx_meta`, image validators, and `routes_override()`.
- **Domain Services:**
  - `backend/app/api/auth_service.py` — Login pre-auth/Turnstile gate, scrypt timing-safe check, session issuance, `build_auth_session_response()`, tenant switching, password change.
  - `backend/app/api/tenant_service.py` — Tenant onboarding, slug resolution, soft-delete removal/restoration, status/entitlement updates, appearance sync.
  - `backend/app/api/service.py` — Existing `review_service` for Product A review generation, analytics, and private tickets.
- **Domain Routers (`backend/app/api/`):**
  - `auth_routes.py` (`/auth/*`)
  - `review_routes.py` (`/reviews/ideas`, `/reviews/generate`, `/reviews/validate`, `/reviews/preview-token`, `/reviews/preview-events`, `/reviews/preview-session`, `/reviews/session`, `/reviews/manager-reply`, `/businesses/{business_id}/review-link`, `/businesses/{business_id}/entitlements`, `/businesses/by-domain/{domain}`, `/businesses/{business_id}/config`, `/businesses/{business_id}/industry-config`, `/industries`)
  - `analytics_routes.py` (`/reviews/events`, `/reviews/analytics`, `/reviews/analytics/export` with shared `_resolve_analytics_window()`)
  - `ticket_routes.py` (`/reviews/private-feedback`, `/reviews/private-tickets`, `/reviews/private-tickets/{ticket_id}/status`)
  - `admin_tenant_routes.py` (`/platform/tenants*`, `/tenants/by-slug/{slug}`)
  - `card_routes.py` (`/businesses/{business_id}/card*`, `/businesses/{business_id}/profile`, `/businesses/{business_id}/shared-profile*`, `/platform/businesses/{business_id}/card-studio*`)
  - `document_routes.py` (`/businesses/{business_id}/documents*`, `/documents/{document_id}`, `/businesses/{business_id}/images*`)
- **Backward-Compatible Aggregator (`backend/app/api/routes.py`):** Composes all 7 domain routers into `router` (`104` OpenAPI paths, `121` HTTP operations, `0` duplicates) and re-exports helpers/hooks for existing callers and tests.
- **Security Module Disambiguation:** `backend/app/core/auth/security_store.py` moved to `backend/app/core/auth/login_rate_limit_store.py` with a backward-compatible re-export shim in `backend/app/core/auth/security_store.py`.

---

## 2. Endpoint Extraction Inventory

| Domain Router | Endpoints Moved |
|---|---|
| `auth_routes.py` | `POST /auth/login`, `GET /auth/session`, `GET /auth/session-status`, `POST /auth/logout`, `GET /auth/tenants`, `POST /auth/switch-tenant`, `POST /auth/change-password` |
| `review_routes.py` | `POST /reviews/ideas`, `POST /reviews/generate`, `POST /reviews/validate`, `POST/GET /reviews/preview-token`, `GET /reviews/preview-events`, `POST /reviews/preview-session`, `POST /reviews/session`, `GET /businesses/{business_id}/review-link`, `GET /businesses/{business_id}/entitlements`, `GET /businesses/by-domain/{domain}`, `POST /reviews/manager-reply`, `POST /businesses/{business_id}/config`, `GET /businesses/{business_id}/industry-config`, `GET /industries` |
| `analytics_routes.py` | `POST /reviews/events`, `GET /reviews/analytics`, `GET /reviews/analytics/export` |
| `ticket_routes.py` | `POST /reviews/private-feedback`, `GET /reviews/private-tickets`, `PATCH /reviews/private-tickets/{ticket_id}/status` |
| `admin_tenant_routes.py` | `POST /platform/tenants`, `GET /tenants/by-slug/{slug}`, `GET /platform/tenants`, `GET /platform/tenants/removed`, `POST /platform/tenants/{business_id}/remove`, `POST /platform/tenants/{business_id}/restore`, `PATCH /platform/tenants/{business_id}/status`, `GET /platform/tenants/{business_id}`, `PATCH /platform/tenants/{business_id}/entitlements`, `GET/PUT /platform/tenants/{business_id}/appearance`, `POST/DELETE /platform/tenants/{business_id}/card-cover` |
| `card_routes.py` | `GET /businesses/{business_id}/card`, `GET /platform/businesses/{business_id}/card-studio`, `PUT /platform/businesses/{business_id}/card-studio/draft`, `POST /platform/businesses/{business_id}/card-studio/publish`, `POST /platform/businesses/{business_id}/card-studio/reset-default`, `GET /businesses/{business_id}/card/qr-info`, `GET/PUT/POST /businesses/{business_id}/profile`, `GET/PUT /businesses/{business_id}/shared-profile`, `POST/GET/DELETE /businesses/{business_id}/shared-profile/logo*` |
| `document_routes.py` | `POST/GET /businesses/{business_id}/documents`, `PATCH/DELETE /businesses/{business_id}/documents/{document_id}`, `GET /businesses/{business_id}/documents/{document_id}/file`, `GET /documents/{document_id}`, `POST /businesses/{business_id}/images`, `GET /businesses/{business_id}/images/{filename}` |

---

## 3. New Router, Service & Security Files

- **Created:**
  - `backend/app/api/dependencies.py`
  - `backend/app/api/auth_service.py`
  - `backend/app/api/tenant_service.py`
  - `backend/app/api/auth_routes.py`
  - `backend/app/api/review_routes.py`
  - `backend/app/api/analytics_routes.py`
  - `backend/app/api/ticket_routes.py`
  - `backend/app/api/admin_tenant_routes.py`
  - `backend/app/api/card_routes.py`
  - `backend/app/api/document_routes.py`
  - `backend/app/core/auth/login_rate_limit_store.py`
  - `docs/VAJRA_AI_Standardized_Docs/VAJRA_BACKEND_ROUTER_SERVICE_REFACTOR_REPORT.md`
- **Modified:**
  - `backend/app/api/routes.py` (converted to aggregator + re-export facade)
  - `backend/app/core/auth/security_store.py` (converted to re-export shim)
  - `backend/app/main.py` (updated shutdown import to `login_rate_limit_store`)

---

## 4. Security Module Changes & Backward Compatibility

- **Login Rate-Limit Store vs Security Shield:** `backend/app/core/auth/login_rate_limit_store.py` now clearly owns Redis/SQLite login velocity, IP cooldowns, HMAC account keys, and Turnstile verification, completely separate from `backend/app/core/security/security_store.py` (Security Shield incidents, audit trail, alert outbox).
- **Backward Compatibility:**
  - `backend/app/core/auth/security_store.py` re-exports all symbols from `login_rate_limit_store.py` so existing `test_sec04_*.py` and `conftest.py` imports continue working unchanged.
  - `backend/app/api/routes.py` exposes `router` and re-exports `get_client_ip`, `validate_business_id`, `_enforce_customer_rate_limit`, `_detect_and_validate_raster_image`, `_run_inference_off_loop`, `review_service`, `get_store`, `verify_turnstile_token`, and `emit_security_event`.
  - `routes_override()` ensures existing test `monkeypatch.setattr("backend.app.api.routes.*", ...)` hooks still intercept calls inside the new routers/services.

---

## 5. Remaining Direct Logic in Routes

- `card_routes.py` and `document_routes.py` retain concise filesystem + header-building handlers (`_serve_logo_response`, `_build_pdf_response`, logo atomic write) directly wired to `DocumentStorageService` and `ReviewStore`, avoiding unnecessary single-method wrapper services.

---

## 6. Tests Executed and Baseline Comparison

1. **OpenAPI & Duplicate Route Verification** (`app.openapi()`):
   - **`104` OpenAPI paths, `121` HTTP operations, `0` duplicate routes**.
2. **SEC-04 & Staging Safety Gate** (`.venv/bin/pytest Project_Files/Tests/test_sec04_*.py Project_Files/Tests/api/test_phase_a6_5_3_staging_safety_gate.py -q`):
   - **`100 passed`**.
3. **Auth, Tenant Removal, Digital Card Studio, Shared Profile** (`.venv/bin/pytest Project_Files/Tests/test_multi_tenant_auth.py Project_Files/Tests/api/test_tenant_account_removal.py Project_Files/Tests/api/test_digital_card_studio.py Project_Files/Tests/api/test_shared_profile_api.py -q`):
   - **`41 passed`**.
4. **Full Backend Regression Suite** (`.venv/bin/pytest Project_Files/Tests/ -q`):
   - Stage 2 Baseline: `1114 passed, 4 skipped, 5 failed`
   - Stage 3 Final: **`1114 passed, 4 skipped, 5 failed`** (**0 regressions**; identical 5 pre-existing failures: `test_phase_a4_customer_journey.py::test_restricted_healthcare_enforcement` and 4 `artisan_coffee` tests in `test_review_assistant.py`).

---

## 7. Git Diff Summary

```text
 backend/app/api/routes.py                    | 3610 +-------------------------
 backend/app/core/auth/security_store.py      |  615 +----
 backend/app/main.py                          |    2 +-
```
Plus 11 new modules in `backend/app/api/` and `backend/app/core/auth/login_rate_limit_store.py`.

---

## 8. Remaining Technical Debt (Scheduled for Stages 4–5)

- **Stage 4:** Clean up `67` `oxlint` unused-variable warnings in `NastaGhar/frontend/src/` and audit `OwnerPortal.jsx` usage of `AdminDesignSystem.css`.
- **Stage 5:** Remove confirmed unused files (`AdminDesignSystemPrototype.jsx`, `DigitalCardRedesign.css`, `0`-byte root DB stubs) upon approval.
