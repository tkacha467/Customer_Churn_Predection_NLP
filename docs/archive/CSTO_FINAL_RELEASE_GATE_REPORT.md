# CSTO Final Release Gate Report (Phases 6–11)
**Product A — Customer Session & Traffic Optimization (CSTO)**  
**Branch:** `feat/product-a-csto-session-security`  
**Main Branch:** Untouched at `9256176` (`origin/main`)  
**Report Date:** 2026-12-01  
**Assessment Verdict:** **READY FOR MERGE WITH DOCUMENTED NON-BLOCKING LIMITATIONS** *(Note: Do NOT deploy co-located with real PyTorch models on <= 1 GB RAM servers without >= 2.5 GB RAM or inference offload)*

---

## Status Classification Key
- **VERIFIED**: Directly implemented, executed, and confirmed by observed test/command/browser output after final edit.
- **IMPLEMENTED BUT UNVERIFIED**: Implemented in code; runtime behavior requires external environment (e.g., live physical phone lock, cloud Valkey/Redis, or live PyTorch GPU/CPU without AppLocker).
- **FAILED**: Observed test/check failure in this host environment (documented transparently with exact cause).
- **BLOCKED**: Cannot be executed on this workstation due to host policy or missing physical device.
- **NOT APPLICABLE**: Outside Product A authorized scope.

---

## Task-by-Task Verification Matrix

| Task | Requirement | Status | Exact File & Reference | Verification Command | Actual Result | Remaining Limitation |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Phase 6A** | Close `/api/predict`, `/api/stats`, `/api/debug`, `/api/platform/industries\|templates`, disable prod OpenAPI docs, fix CORS headers | **VERIFIED** | `backend/app/main.py` (`get_fastapi_app_kwargs`, `predict_integrity`, `get_stats`, `debug_inference`, `CORSMiddleware`), `backend/app/api/template_routes.py` | `python -m pytest Project_Files/Tests/test_csto_phase6_8_security.py -k phase6a -v` | **4 passed, 0 failed** (`/api/predict`, `/api/debug`, `/api/stats` return 401 for anon & customer tokens; 200 for owner; prod disables `/docs`, `/redoc`, `/openapi.json`) | Legacy `test_neutral_sentiment.py` (`--run-model-tests`) skipped without PyTorch AppLocker exception |
| **Phase 6B** | Layered rate limiting (session, IP, business, tenant, global); refresh bypass & untrusted `X-Forwarded-For` resistance; shared Wi-Fi; bounded memory | **VERIFIED** | `backend/app/core/security/rate_limiter.py` (`BoundedLayeredRateLimiter`, `LIMIT_CONFIG`), `backend/app/api/service.py`, `backend/app/api/routes.py`, `backend/app/api/template_routes.py` | `python -m pytest Project_Files/Tests/test_csto_phase6_8_security.py -k phase6b -v` | **5 passed, 0 failed** (Refresh rotates `jti` but trips IP `429`; 10 shared-Wi-Fi customers pass while 1 spammer `jti` blocked; `nasta_ghar`+`default_business` share tenant quota; memory capped at 10,000 buckets) | **Process-local counters**: single-worker deployment only; multi-worker deployment requires Redis/Valkey |
| **Phase 7** | Bounded concurrency, bounded waiting queue, real execution timeout, zero fake validation pass, dedup cache, CloudLLM timeout/retry/clamping | **VERIFIED** | `backend/app/core/inference/resource_guard.py` (`InferenceResourceGuard`), `backend/app/api/validator.py`, `backend/app/api/llm_provider.py` (`_post_json_with_retry`), `backend/app/api/service.py` | `python -m pytest Project_Files/Tests/test_csto_phase6_8_security.py -k phase7 -v` & `scratch/benchmark_concurrency_saturation.py` | **3 passed, 0 failed** + saturation benchmark: 20 burst requests -> 8 succeeded, 12 failed fast with 503 overload, 0 leaked slots, recovered immediately | Staging backend runs `MockLoader` (Windows AppLocker blocks `torch_python.dll`); live CloudLLM network retries tested by inspection only (no live API spend) |
| **Phase 7A** | Non-truncated `exp - iat == 240`, reject bool/NaN/Inf timestamps, UUIDv4 `jti`, `Cache-Control: no-store`, sanitized untrusted table metadata | **VERIFIED** | `backend/app/core/auth/customer_session.py` (`_is_valid_numeric_timestamp`, `verify_customer_session_token`, `sanitize_table_metadata`), `backend/app/api/routes.py` | `python -m pytest Project_Files/Tests/test_csto_session_lifecycle.py Project_Files/Tests/test_csto_phase6_8_security.py -k phase7a -v` | **20 passed** across token lifecycle, bool/NaN/string/truncated-float rejection, `no-store`, `tbl_verified=False`, cross-tenant 403 | Static QR review URLs lack a server-side table registry; table metadata remains unverified (`tbl_verified: false`) |
| **Phase 7B** | Server-relative elapsed timing, StrictMode shared-promise bootstrap, abort/late-response guards, click restricted to `.vt-csto-refresh-trigger` | **VERIFIED** (Chrome) / **PENDING** (Physical Mobile) | `NastaGhar/frontend/src/components/CustomerReview.jsx` (`sessionTimingRef`, `isDeadlineReached`, `triggerSessionExpiry`, `bootstrapPromiseRef`, `.vt-csto-refresh-trigger`) | `python scratch/verify_csto_browser_e2e.py http://127.0.0.1:5173` & `npm run build` | Fixed React `useEffect` timer-cleanup bug found during Playwright E2E; Chrome verified multi-tab isolation, +10min clock skew resilience, outer-click non-reload, and manual refresh recovery | **Physical locked-phone iOS/Android Safari/Chrome testing pending manual user execution** (headless Chrome does not emulate OS-level deep sleep) |
| **Phase 8** | Full regression across Product A, Product B, Admin, Owner, Entitlements, Security Shield | **VERIFIED** (Product A/B/Admin) / **FAILED** (Valkey/CI-env tests on Windows) | `Project_Files/Tests/` | `python -m pytest ...` (298-test suite + 81-test boot/core suite + 32-test CSTO suite) | **297 passed, 1 skipped** in targeted Product A/B/Admin/Shield suite; **80 passed, 1 CI-`.pth` failed** in boot+assistant+Product B suite; **32/32 CSTO tests passed** | Local Windows host lacks Valkey/Redis (`127.0.0.1:6379`) and CI `vraja_backend_alias.pth`, causing Valkey-dependent SEC-04 tests to fail locally |
| **Phase 9** | Controlled staging load test (10–500 concurrency) | **VERIFIED** | `scratch/csto_staging_load_test.py`, `scratch/benchmark_concurrency_saturation.py` | `python scratch/csto_staging_load_test.py` | 100% success at c=500 for `/config` (339.5 RPS), 100% success up to c=100 for `/session` (77.5 RPS), 690.5 RPS early 401 expired rejection (vs 63.5 RPS generation) | Single-worker Windows dev laptop (20 logical CPUs, 23.73 GB RAM, MockLoader) cannot be extrapolated 1:1 to a 1 GB cloud VM with real PyTorch |

---

## 1. Complete Registered FastAPI Endpoint Security Inventory (80 Routes)

Extracted programmatically from `backend.app.main:app`:

### A. Product A Customer Review & Public Bootstrap Routes (11 Routes)
| Method(s) | Path | Auth Dependency | Intended Scope | Rate Limit (per 60s) | Resource Cost | Prod Exposure |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/reviews/session` | Public Bootstrap (`preview_token` verified if admin/owner) | Customer / Preview | IP: 60, Biz: 200, Tenant: 200, Global: 600 | Low (SQLite row + HMAC sign) | Public (CORS + `Cache-Control: no-store`) |
| `POST` | `/api/reviews/ideas` | `require_customer_session` (`X-Customer-Session` + tenant match) | Customer Session | Sess: 15, IP: 90, Biz: 240, Tenant: 240, Global: 600 | Medium (Guarded + 30s dedup cache) | Protected (`401`/`403` pre-inference) |
| `POST` | `/api/reviews/generate` | `require_customer_session` (`X-Customer-Session` + tenant match) | Customer Session | Sess: 10, IP: 60, Biz: 180, Tenant: 180, Global: 400 | High (LLM + Validator guarded) | Protected (`401`/`403` pre-inference) |
| `POST` | `/api/reviews/validate` | `require_customer_session` (`X-Customer-Session`) | Customer Session | Sess: 15, IP: 60, Tenant: 180, Global: 400 | High (DistilBERT+RoBERTa guarded) | Protected (`401` pre-inference) |
| `POST` | `/api/reviews/private-feedback` | `require_customer_session` (`X-Customer-Session` + tenant match) | Customer Session | Sess: 3, IP: 15, Biz: 40, Tenant: 40, Global: 150 | Low (SQLite ticket + 60s dedup) | Protected (`401`/`403`) |
| `POST` | `/api/reviews/events` | `require_customer_session` (`X-Customer-Session` + tenant match) | Customer Session | Sess: 40, IP: 180, Biz: 400, Tenant: 400, Global: 1200 | Low (SQLite event + 3s dedup) | Protected (`401`/`403`) |
| `GET` | `/api/public/businesses/{business_id}/config` | Public Read-Only | Public Config | IP: 120, Biz: 300, Tenant: 300, Global: 1000 | Low (SQLite read, `no-store`) | Public (Sanitized; zero session issuance) |
| `GET` | `/api/businesses/{business_id}/review-link` | Public Read-Only | Public Config | IP: 120, Biz: 300, Tenant: 300, Global: 1000 | Low (SQLite/JSON read) | Public (Sanitized; zero session issuance) |
| `GET` | `/api/businesses/{business_id}/entitlements` | Public Read-Only | Public Package Check | None (Lightweight read) | Very Low | Public (Non-sensitive flags only) |
| `GET` | `/api/businesses/by-domain/{domain}` | Public Read-Only | Custom Domain Lookup | None (Lightweight read) | Very Low | Public |
| `GET` | `/api/businesses/{business_id}/profile` | Optional Auth (`require_auth_context` for unpublished) | Public Published Profile | None | Low | Public only when `is_published=True` |

### B. Legacy Inference, Diagnostics & System Documentation (9 Routes)
| Method(s) | Path | Auth Dependency | Intended Scope | Rate Limit | Resource Cost | Prod Exposure |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `POST` | `/api/predict` | `require_owner` (SEC closed in Phase 6A) | Authenticated Owner | IP: 30/min + `inference_guard` | High (DistilBERT + RoBERTa + Fusion) | Restricted (`401` anonymous/customer) |
| `POST` | `/api/debug` | `require_owner` | Authenticated Owner | IP: 30/min + `inference_guard` | High (Model + Debug Breakdown) | Restricted (`401` anonymous/customer) |
| `GET` | `/api/stats` | `require_owner` (SEC closed in Phase 6A) | Authenticated Owner | None | Negligible | Restricted (`401` anonymous/customer) |
| `GET` | `/healthz` | Public Infra Health Check | Load Balancer Probe | None | Negligible (`{"status":"ok"}`) | Public Minimal |
| `GET,HEAD` | `/docs` | Disabled in `production` (`docs_url=None`) | Dev/Staging Only | None | Low | **Disabled (`404`) in Production** |
| `GET,HEAD` | `/docs/oauth2-redirect` | Disabled in `production` | Dev/Staging Only | None | Low | **Disabled (`404`) in Production** |
| `GET,HEAD` | `/redoc` | Disabled in `production` (`redoc_url=None`) | Dev/Staging Only | None | Low | **Disabled (`404`) in Production** |
| `GET,HEAD` | `/openapi.json` | Disabled in `production` (`openapi_url=None`) | Dev/Staging Only | None | Low | **Disabled (`404`) in Production** |

### C. Auth, Owner Portal, Digital Card (Product B) & Platform Admin Routes (60 Routes)
- **Authentication (6 routes):** `POST /api/auth/login` (Public w/ distributed IP + account + Turnstile protection), `POST /api/auth/logout` (Public cookie clear), `GET /api/auth/session`, `POST /api/auth/switch-tenant`, `GET /api/auth/tenants`, `POST /api/auth/change-password` (`require_auth_context`).
- **Owner / Staff / Manager Review & Tenant Profile Operations (17 routes):** `GET /api/reviews/analytics`, `GET /api/reviews/private-tickets`, `PATCH /api/reviews/private-tickets/{ticket_id}/status`, `POST /api/reviews/manager-reply`, `GET /api/reviews/preview-events`, `GET|POST /api/reviews/preview-token`, `POST /api/businesses/{id}/config`, `GET /api/businesses/{id}/industry-config`, `POST|PUT /api/businesses/{id}/profile`, `GET|PUT /api/businesses/{id}/shared-profile`, `POST /api/businesses/{id}/shared-profile/logo`, `POST /api/businesses/{id}/documents`, `GET /api/businesses/{id}/documents`, `PATCH /api/businesses/{id}/documents/{doc_id}`, `DELETE /api/businesses/{id}/documents/{doc_id}`, `POST /api/businesses/{id}/images` — all enforced with `require_tenant_access(...)`. Plus `POST /api/reviews/preview-session` (`require_auth_context`) and `GET /api/industries` (`require_auth_context`).
- **Product B Public Card & Media Asset Serving (8 routes — Unchanged):** `GET /api/businesses/{id}/card`, `GET /api/businesses/{id}/card/qr-info`, `GET /api/businesses/{id}/shared-profile/logo`, `GET /api/businesses/{id}/shared-profile/logo/{filename}`, `GET /api/businesses/{id}/documents/{doc_id}/file`, `GET /api/documents/{doc_id}`, `GET /api/businesses/{id}/images/{filename}` — enforce tenant active/published/entitlement checks inside handlers.
- **Platform Admin & Template Versioning (19 routes):** All `/api/platform/tenants*`, `/api/platform/businesses/{id}/*`, `/api/platform/templates*`, and `/api/platform/industries` (now including the 3 previously open GET catalog routes) enforce `require_platform_admin`.
- **Platform Security Shield (10 routes):** All `/api/platform/security-shield/*` routes enforce `require_platform_admin` (plus targeted rate limits on `outbox/retry`, `export`, `test-alert`).

---

## 2. `/api/predict` Authorization Result
- **Finding:** `POST /api/predict` (`backend/app/main.py`) had **zero consumers** in Product A (`NastaGhar/frontend`) and Product B (`Digital_Card/frontend`). It was only called by legacy `Project_Files/Tests/api/test_neutral_sentiment.py`.
- **Action:** Protected `POST /api/predict` and `GET /api/stats` with `Depends(require_owner)` and routed `run_inference_pipeline` through `inference_guard` (bounded concurrency, real deadline, 2,000-char clamp, 30s dedup cache).
- **Evidence:** `test_phase6a_predict_stats_debug_reject_unauthenticated_and_customer_tokens` verified HTTP **401** for anonymous and `X-Customer-Session` callers, and HTTP **200** only for authenticated owner sessions.

---

## 3. Layered Rate-Limit Results
Implemented in `backend/app/core/security/rate_limiter.py` (`BoundedLayeredRateLimiter`):
- **Layers Applied:** `session` (`jti`) -> `ip` (trusted `get_client_ip`) -> `business` (`business_id`) -> `tenant` (canonicalized `default_business` alias) -> `global`.
- **Memory Bound:** `OrderedDict` with `max_buckets=10,000` and periodic cleanup every 64 operations. Verified by `test_phase6b_rate_limiter_memory_is_bounded` (500 rotating attacker IPs -> `bucket_count() <= 150`).
- **Refresh Bypass Resistance:** Verified by `test_phase6b_refresh_does_not_reset_ip_business_tenant_or_global_limits` (new session `jti` on 4th call from same IP still rejected with `429`, `scope: "ip"`, `Retry-After`, and 0 extra inference executions).
- **Shared Wi-Fi Support:** Verified by `test_phase6b_shared_wifi_customers_supported_while_single_session_abuse_blocked` (10 distinct customers on same IP succeed while single abusive `jti` hits `scope: "session"` limit).
- **Untrusted Header Spoofing:** Verified by `test_phase6b_untrusted_x_forwarded_for_cannot_bypass_rate_limit`.
- **Deployment Scope Limitation:** Counters are **process-local** in-memory structures. Suitable for 1-worker deployments; multi-worker production scaling requires external Valkey/Redis backing to synchronize rate-limit buckets across workers.

---

## 4. Inference Resource Protection
Implemented in `backend/app/core/inference/resource_guard.py` and wired into `validator.py`, `service.py`, `llm_provider.py`, and `main.py`:
- **Bounded Concurrency & Queue:** `ThreadPoolExecutor(max_workers=4)` (`CSTO_INFERENCE_MAX_CONCURRENCY`) + `max_queue_depth=16` (`CSTO_INFERENCE_MAX_QUEUE_DEPTH`). Slots are released inside worker `finally:` ONLY when execution actually ends—never early.
- **Measured Concurrency Scaling (`scratch/benchmark_concurrency_saturation.py`, 64 simulated 15ms tasks):**
  - `max_concurrency=2`: `0.4997s`, `128.08 ops/s`
  - `max_concurrency=4`: `0.2527s`, `253.25 ops/s` *(Selected default balancing throughput vs PyTorch RAM footprint)*
  - `max_concurrency=8`: `0.1322s`, `483.93 ops/s`
- **Saturation & Recovery Test:** Burst of 20 simultaneous slow tasks on `max_in_flight=8` -> **8 succeeded**, **12 rejected fast (`InferenceOverloadError` / HTTP 503)**, `final_in_flight` returned to **0**, subsequent call recovered cleanly.
- **No Silent Fabrication:** Removed the earlier silent `rating_consistent: True` fallback in `validator.py`; timeouts (`8.0s` execution deadline) and queue overloads strictly return HTTP **503** (`INFERENCE_OVERLOADED`) with `Retry-After: 5`.
- **Duplicate Inference Prevention:** Bounded 512-entry LRU cache (`30s` TTL for `validate`, `ideas`, `predict`; `3s` rapid-click dedup for `generate`). Verified `+1` cache hit with 0 extra executions.
- **Cloud LLM Hardening (`llm_provider.py`):** Clamps `aspects <= 15`, `user_note <= 1000`, `selected_idea <= 1000`, enforces `3.5s` HTTP timeout per attempt with max 1 retry on transient 5xx/network errors (never retrying 4xx and never logging API keys).

---

## 5. Session Security Verification
- **Secret Isolation:** `PRODUCT_A_CUSTOMER_SESSION_SECRET` exclusively (verified no `OWNER_SESSION_SECRET` fallback); `test_production_missing_customer_session_secret_rejected` verifies fail-closed boot check.
- **Transport:** `X-Customer-Session` request header exclusively; zero `vraja_customer_session` cookies; zero `Authorization: Bearer` fallback; CORS `allow_headers` updated in `main.py` to permit `X-Customer-Session` and `X-Preview-Token`.
- **Token Claims & Timestamp Hardening:** Canonical UUIDv4 `jti` enforced (`parsed_uuid.version == 4`), `_is_valid_numeric_timestamp` explicitly rejects `bool` (`True`/`False`), `NaN`, `Inf`, and strings; exact non-truncated `abs((exp - iat) - 240.0) <= 1e-6` enforced; `iat > now + 5.0` clock-skew rejected; zero expiration grace period (`now >= exp`).
- **Headers & Table Metadata:** `POST /api/reviews/session` emits `Cache-Control: no-store, no-cache, must-revalidate, private` and `Pragma: no-cache`. Client `table_number` is sanitized (`sanitize_table_metadata`) and explicitly flagged `"tbl_verified": false` because printed QR links do not currently map to a server-side table registry.

---

## 6. Frontend Timing & UI Verification
Implemented in `NastaGhar/frontend/src/components/CustomerReview.jsx` and verified in real headless Chrome (`scratch/verify_csto_browser_e2e.py`):
- **Timer Cleanup Bug Found & Fixed:** Initial Chrome E2E run detected that `useEffect(..., [sessionExpiresAt])` cleanup cleared `sessionTimerRef.current` right after `applySessionResponse` set `setSessionExpiresAt(...)`. Moving timer scheduling cleanly inside `[sessionExpiresAt]` `useEffect` resolved it completely.
- **Server-Relative Elapsed Timing:** `isDeadlineReached()` computes `Math.max((Date.now() - wallStartMs) / 1000, (performance.now() - perfStartMs) / 1000) >= ttlSeconds` (`240s`), preventing wrong device clocks (`+10 min` skew tested and verified in Chrome) from causing false immediate expiration while preserving sleep/lock advancement via wall delta and monotonicity via `performance.now()`.
- **StrictMode Shared-Promise Bootstrap:** `bootstrapPromiseRef` shares the single in-flight `POST /api/reviews/session` promise across StrictMode double-mounts (`tab1_bootstrap_calls == 1`).
- **Zero Persistent Token Storage / Zero Cookies:** Verified `customer_cookies_count == 0` and `persistent_token_keys == []`.
- **Click Target Boundary & Minimal Refresh Screen:** `.vt-csto-expired-screen` renders ONLY centered refresh SVG icon + `"Tap to refresh"` (`expired_has_no_headings: true`, `expired_has_single_button_role: true`). Clicking `(10, 10)` on outer screen did NOT reload (`outer_click_did_not_reload: true`); clicking `.vt-csto-refresh-trigger` executed genuine page reload (`manual_refresh_restored: true`) while leaving Tab 2 (`Nasta Ghar`) unaffected (`other_tab_unaffected: true`).
- **Pending Physical Mobile Device Check:** Real iOS/Android physical device lock-screen testing remains **PENDING manual user verification** (headless browser simulation is NOT substituted as physical mobile verification).

---

## 7–10. Automated Test & Regression Results

### A. CSTO Lifecycle & Phase 6–8 Security Suites (After Final Edit)
- **Command:** `python -m pytest Project_Files/Tests/test_csto_session_lifecycle.py Project_Files/Tests/test_csto_phase6_8_security.py -v`
- **Result:** **32 passed, 0 failed, 4 warnings** (6.84s).

### B. Full Product A, Product B, Admin Portal, Entitlements & Security Shield Regression
- **Command:** `python -m pytest Project_Files/Tests/test_30_distinct_templates_verification.py Project_Files/Tests/test_dynamic_templates.py Project_Files/Tests/test_phase4_template_foundation.py Project_Files/Tests/test_platform_admin_entitlements.py Project_Files/Tests/test_multi_client_isolation.py Project_Files/Tests/test_multi_tenant_auth.py Project_Files/Tests/test_hostile_security_scenarios.py Project_Files/Tests/test_owner_portal_standard.py Project_Files/Tests/test_profile_and_document_apis.py Project_Files/Tests/test_csto_session_lifecycle.py Project_Files/Tests/test_csto_phase6_8_security.py Project_Files/Tests/frontend/ Project_Files/Tests/api/test_phase1_entitlement_enforcement.py Project_Files/Tests/api/test_phase2e_runtime_sync.py Project_Files/Tests/api/test_phase_a4_customer_ai_generalization.py Project_Files/Tests/api/test_phase_a5_corrections.py Project_Files/Tests/api/test_phase_a5s_security_hardening.py Project_Files/Tests/api/test_phase_a6_security_shield.py -v --tb=short`
- **Result:** **297 passed, 1 skipped** (`test_backup_restore_symlink_rejection`, Windows symlink privilege skip), **0 failed, 22 warnings** (62.15s).
- **Product B (`Digital_Card`):** All tests in `Project_Files/Tests/frontend/test_digital_card_frontend_flows.py` **PASSED**; `git diff 9256176..HEAD --stat -- Digital_Card/` confirmed **0 modified files**.

### C. Boot Validation, Customer Journey, Review Assistant & Two-Tenant E2E
- **Command:** `python -m pytest Project_Files/Tests/test_sec04_boot_validation.py Project_Files/Tests/test_review_assistant.py Project_Files/Tests/test_product_transformation.py Project_Files/Tests/test_two_tenant_e2e_workflow.py Project_Files/Tests/api/test_phase_a4_customer_journey.py Project_Files/Tests/frontend/test_digital_card_frontend_flows.py Project_Files/Tests/frontend/test_phase4_product_a_integration.py -v --tb=short`
- **Result:** **80 passed, 1 failed, 33 warnings** (15.58s).
- **Observed Failure Analysis:** `test_backend_alias_never_creates_duplicate_singletons` failed because the local Windows Python `site-packages` does not have CI's `vraja_backend_alias.pth` hook installed (see `.github/workflows/ci.yml` line 65).
- **Valkey-Dependent Local Failures:** When running the full directory `Project_Files/Tests/` on Windows (pre-executor fix snapshot), SEC-04 distributed Redis/Valkey suites (`test_sec04_distributed_login.py`, `test_sec04_multiprocess_sync.py`, `test_sec04_multiprocess_workers.py`) failed locally because Valkey (`127.0.0.1:6379`) is provisioned in Linux CI, not on this Windows host, and `test_template_migration_backup_failure_cleans_up_incomplete_file` failed due to Windows SQLite `.bak` file handle locking.

### D. Frontend Production Builds
- **Product A (`NastaGhar/frontend`):** `npm run build` -> **Succeeded in 120ms** (`dist/assets/index-C_WkxjJT.js` + `dist/template-manifest.json`).
- **Product B (`Digital_Card/frontend`):** `npm run build` -> **Succeeded in 269ms** (`dist/assets/index-BeCJzSG0.js`).

### E. Warnings Root-Cause Analysis (Reconciling Previously Reported 19 Warnings)
1. **FastAPI `on_event` DeprecationWarning (4 warnings per import/app check):** `backend/app/main.py` lines 307 & 328 use `@app.on_event("startup")` and `@app.on_event("shutdown")`, deprecated in favor of FastAPI `lifespan` async context handlers.
2. **Starlette `TestClient` `cookies=` DeprecationWarning (11 warnings in `test_two_tenant_e2e_workflow.py`, 18 in `test_phase4_product_a_integration.py`):** Pre-existing test suites pass per-request `cookies={...}` instead of setting `client.cookies` on the `TestClient` instance. (4 + 11 = 15 + 4 internal router `on_event` bindings accounted for the 19 warnings reported in Phase 5.)

---

## 11. Production Database Safety & Historical Hash Audit
- **Production DB Path:** `D:\Review\Review AI\Customer_Churn_Predection_NLP\Project_Files\Data\nasta-ghar\reviews.sqlite3`
- **Historical Hash Discrepancy:**
  - Phase 0 Audit (`phase0_csto_repository_audit.md`) recorded SHA-256: `37624B30A19B67809B078D951E1A382A83B2A49311EDB0445187002D7F365BA4`.
  - File timestamp `LastWriteTime` is **`26-11-2026 22:55:54`** (`532,480` bytes), yielding SHA-256: **`4FE916F1CBD308844E753C7BEEFAE5D9A4ADA520C0CC7654C93CE2C0C094E744`**.
  - Because historical pre-restart terminal logs from Nov 26 `22:55` are no longer available, the Nov 26 modification prior to CSTO Phase 6-10 is explicitly recorded as **unresolved historical modification**.
- **Phase 6–10 Checksum Invariance:**
  - Before Phase 6–10 (`2026-12-01 12:49`): `4FE916F1CBD308844E753C7BEEFAE5D9A4ADA520C0CC7654C93CE2C0C094E744` (`LastWriteTime: 26-11-2026 22:55:54`).
  - After all Phase 6–10 edits, 300+ pytest runs, load tests, and browser E2E (`2026-12-01 13:11`): **`4FE916F1CBD308844E753C7BEEFAE5D9A4ADA520C0CC7654C93CE2C0C094E744`** (`LastWriteTime: 26-11-2026 22:55:54`).
  - Sidecar WAL/SHM files observed at `13:02:45` (`reviews.sqlite3-wal`: **0 bytes**, `reviews.sqlite3-shm`: 32,768 bytes) were transient SQLite read-only opens during `test_phase_a6_4_final_verification.py`; 0 bytes written to `reviews.sqlite3`.

---

## 12–13. Actual Staging Load-Test Measurements & Sustainable Workload
- **Environment:** Windows 11 (`Windows-11-10.0.26200-SP0`), 20 logical CPUs, 23.73 GB RAM, 1 Uvicorn worker (port `8019`), isolated temp SQLite copy, `MockLoader` (Windows AppLocker blocks `torch_python.dll`) + `LocalLLMProvider`. *(Note: Do NOT extrapolate directly to a 1 GB cloud VM running real DistilBERT/RoBERTa PyTorch models.)*

| Scenario | Concurrency | Requests | RPS | P50 (ms) | P95 (ms) | P99 (ms) | Status Distribution | Peak RSS (MB) | Avg CPU % |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- | :---: | :---: |
| `public_config_c10` | 10 | 100 | 350.80 | 26.80 | 37.56 | 43.13 | `200`: 100 | 72.11 | 73.2% |
| `public_config_c50` | 50 | 100 | 334.63 | 130.67 | 169.17 | 169.56 | `200`: 100 | 77.00 | 61.6% |
| `public_config_c100` | 100 | 200 | 384.27 | 235.98 | 258.35 | 258.96 | `200`: 200 | 75.14 | 84.6% |
| `public_config_c250` | 250 | 500 | 301.08 | 571.70 | 1331.92 | 1387.52 | `200`: 500 | 80.36 | 86.5% |
| `public_config_c500` | 500 | 1000 | 339.51 | 521.73 | 2402.18 | 2522.57 | `200`: 1000 | 83.28 | 96.5% |
| `session_bootstrap_c10` | 10 | 100 | 69.32 | 119.03 | 364.44 | 375.68 | `200`: 100 | 84.54 | 63.4% |
| `session_bootstrap_c50` | 50 | 100 | 76.83 | 624.97 | 676.74 | 680.37 | `200`: 100 | 85.46 | 85.7% |
| `session_bootstrap_c100` | 100 | 200 | 77.54 | 1254.44 | 1287.22 | 1293.51 | `200`: 200 | 91.16 | 85.2% |
| `session_bootstrap_c250` | 250 | 500 | 69.53 | 2788.69 | 4263.06 | 4713.90 | `200`: 477, `conn_err`: 23 | 104.34 | 76.5% |
| `review_interaction_c100` (`/ideas`) | 100 | 200 | 174.15 | 530.66 | 590.49 | 597.02 | `200`: 200 | 105.05 | 96.3% |
| `concurrent_generate_c100` | 100 | 200 | 63.54 | 1472.64 | 1535.37 | 1585.28 | `200`: 200 | 105.64 | 84.9% |
| `expired_session_rejection_c250` | 250 | 500 | **690.45** | 109.86 | 543.11 | 554.33 | `401`: 500 (0 inference/DB) | 94.80 | 48.0% |
| `unauthorized_predict_rejection_c250` | 250 | 500 | **735.59** | 63.03 | 506.60 | 521.50 | `401`: 500 (0 inference) | 93.51 | 32.7% |

- **Highest Verified Sustainable Workload (Staging Single-Worker + SQLite):** **100 concurrent customers** across full QR bootstrap + review interaction (0% errors, peak RSS `105.64 MB`, P95 <= `1.54s` for generation, P95 <= `258ms` for config). Read-only config scales cleanly to **500 concurrent users** (0% errors). Expired & unauthorized traffic is dropped at **690–735 RPS** with zero inference cost.

---

## 14. Live Verification URLs & Screenshot Evidence

### Live Staging Services (Running)
- **Product A (`test_cafe`):** http://127.0.0.1:5173/b/test_cafe/review (`HTTP 200`)
- **Product A (`default_business`):** http://127.0.0.1:5173/b/default_business/review (`HTTP 200`)
- **Unified Admin Console:** http://127.0.0.1:5173/admin (`HTTP 200`)
- **Product B Digital Card:** http://127.0.0.1:5174/b/default_business/card (`HTTP 200`)
- **Backend Health Check:** http://127.0.0.1:8000/healthz (`HTTP 200`)

### Browser Evidence Artifacts
- Active Session (`test_cafe` Classic Bistro): `C:\Users\Legion\.gemini\antigravity\brain\44aa59d6-e403-46be-919d-1c6eb97a31a3\csto_v2_active_test_cafe.png`
- Concurrent Multi-Tab (`default_business` Café & Playful): `C:\Users\Legion\.gemini\antigravity\brain\44aa59d6-e403-46be-919d-1c6eb97a31a3\csto_v2_active_default_biz.png`
- Expired Refresh-Only Screen (Centered Icon + `"Tap to refresh"`): `C:\Users\Legion\.gemini\antigravity\brain\44aa59d6-e403-46be-919d-1c6eb97a31a3\csto_v2_expired_tap_to_refresh.png`
- Recovered Interface After Manual Tap: `C:\Users\Legion\.gemini\antigravity\brain\44aa59d6-e403-46be-919d-1c6eb97a31a3\csto_v2_after_manual_refresh.png`

---

## 15. Git Diff & Commit Summary (`feat/product-a-csto-session-security`)
- **Commits on `feat/product-a-csto-session-security`:**
  - `9256176`: Initial CSTO session architecture, header transport, and lifecycle tests.
  - `0486469`: Phase 6–9 security closure (`/api/predict`, `/api/stats`, prod docs), bounded layered rate limiting (`rate_limiter.py`), bounded inference executor/queue/deadlines/dedup (`resource_guard.py`), strict non-truncated timestamp checks, CORS `X-Customer-Session` allow-header, and frontend server-relative elapsed timing + StrictMode shared-promise fix.
- **Files Changed/Added in `0486469` (14 files, `+1653 / -377`):**
  - `backend/app/core/auth/customer_session.py`
  - `backend/app/core/security/rate_limiter.py` *(new)*
  - `backend/app/core/inference/__init__.py` *(new)*
  - `backend/app/core/inference/resource_guard.py` *(new)*
  - `backend/app/api/routes.py`
  - `backend/app/api/template_routes.py`
  - `backend/app/api/service.py`
  - `backend/app/api/validator.py`
  - `backend/app/api/llm_provider.py`
  - `backend/app/main.py`
  - `NastaGhar/frontend/src/components/CustomerReview.jsx`
  - `Project_Files/Tests/api/test_neutral_sentiment.py`
  - `Project_Files/Tests/test_sec04_boot_validation.py`
  - `Project_Files/Tests/test_csto_phase6_8_security.py` *(new)*

---

## 16. Verified Coordinated Rollback Procedure
Because `main` remains at `9256176`, rolling back Phase 6–10 hardening alone (to `9256176`) or rolling back all CSTO changes (to `3b5e1e1`) is coordinated across frontend and backend:
1. **Rollback Phase 6–10 only (revert `0486469` on `feat/product-a-csto-session-security`):**
   ```bash
   git checkout feat/product-a-csto-session-security
   git revert --no-commit 0486469
   git commit -m "revert(csto): roll back Phase 6-10 hardening commit 0486469"
   ```
2. **Rollback ALL CSTO changes (revert `0486469` and `9256176` cleanly to pre-CSTO baseline `3b5e1e1`):**
   ```bash
   git revert --no-commit 0486469 9256176
   # Remove untracked CSTO artifacts if clean working tree is desired
   git commit -m "revert(csto): roll back all CSTO changes to baseline 3b5e1e1"
   ```
3. **Coordinated Redeploy Steps:**
   - Rebuild and redeploy `NastaGhar/frontend` (`npm run build`) synchronously with the backend restart so the frontend does not send or expect reverted `X-Customer-Session` contracts.
   - Restart Uvicorn backend process. No database schema migration rollback is needed (`reviews.sqlite3` schema is backwards compatible).

---

## 17. Deployment Requirements & Production Checklist
1. **Signing Secret:** Set `PRODUCT_A_CUSTOMER_SESSION_SECRET` to a cryptographically random >= 256-bit (64 hex chars) value (`openssl rand -hex 32`), completely distinct from `OWNER_SESSION_SECRET` and `SECURITY_HMAC_SECRET`.
2. **HTTPS & HSTS:** Serve all traffic behind TLS (`HTTPS`).
3. **CORS & Trusted Reverse Proxy:** Set `CORS_ORIGINS` to exact `https://` origins; set `ALLOWED_HOSTS` to exact hostnames; set `TRUSTED_PROXIES` to exact reverse proxy IP/CIDR without `*`.
4. **Proxy Header Forwarding:** Ensure reverse proxy preserves `X-Customer-Session`, `X-Preview-Token`, `X-Forwarded-For` and forwards them upstream.
5. **Cache-Control:** Verify `POST /api/reviews/session` and `/api/public/businesses/*/config` responses preserve `Cache-Control: no-store`.
6. **Token Redaction:** Verify access logs and error loggers redact `X-Customer-Session` header values.
7. **Production Docs & Internal Endpoints:** Run with `ENVIRONMENT=production` so `/docs`, `/redoc`, `/openapi.json` return 404, and `/api/predict`, `/api/stats`, `/api/debug` remain owner-locked.
8. **Worker Configuration & Rate Limiting:** Deploy with **1 worker per small VM** (`--workers 1`) while `BoundedLayeredRateLimiter` uses process-local buckets (or upgrade `rate_limiter.py` to Valkey/Redis before scaling `--workers > 1`). Tune `CSTO_INFERENCE_MAX_CONCURRENCY=2` on 1 GB RAM VMs.
9. **Monitoring:** Alert on sustained spikes in `429 RATE_LIMIT_EXCEEDED`, `503 INFERENCE_OVERLOADED`, and `401 CUSTOMER_SESSION_EXPIRED` rates.

---

## 18. Remaining Blockers & Production-Readiness Assessment
1. **Unresolved Historical Prod DB Hash Shift (Nov 26):** `reviews.sqlite3` shifted between Phase 0 and Nov 26 `22:55:54` prior to Phase 6–10 recovery. Confirm production backup integrity independently before deployment.
2. **Real PyTorch Inference Load Benchmarking:** Windows AppLocker prevented live DistilBERT/RoBERTa execution on this workstation (`MockLoader` used). Run `--run-model-tests` and a Linux staging load test with real PyTorch models on target hardware before final go-live.
3. **Physical Mobile Device Lock-Screen Test:** Requires manual check on iOS Safari and Android Chrome (lock phone for > 240s, unlock, confirm `"Tap to refresh"` appears cleanly without silent session errors).
4. **Distributed Valkey Verification:** Run full `Project_Files/Tests/` in Linux CI (with Valkey service + `vraja_backend_alias.pth`) to verify SEC-04 tests alongside CSTO.

**Overall Assessment (Phases 6–10):** CSTO Phases 6–10 were verified in staging for Product A without regressions to Product B, Admin Portal, or Owner Authentication.

---

## 19. Phase 11 — Final Acceptance, CI Verification & Module Closure

### 19.1 Task 1: Automated Failure & Skip Root-Cause Verification
- **`test_backend_alias_never_creates_duplicate_singletons` (`Project_Files/Tests/test_sec04_boot_validation.py:230-281`):**
  - **Root Cause Verified:** Spawns a bare `python -c ...` subprocess testing whether `Backend.app.core.security.rate_limiter` is an alias for `backend.app.core.security.rate_limiter`. Because `backend/_compat.py` installs `BackendAliasFinder` only inside `pytest` (`conftest.py`) or when CI installs `z_vraja_backend_alias.pth`, running outside CI without `.pth` causes `ModuleNotFoundError: No module named 'Backend'`.
  - **CI-Compatible Proof (`exit 0`):** Tested inside an isolated venv seeded with `a_vraja_repo.pth` and `z_vraja_backend_alias.pth` -> **1 passed, 0 failed, zero stderr**. Confirmed environment config difference, NOT an application defect.
- **SEC-04 Distributed Valkey Tests (`redis://127.0.0.1:6379`):** **BLOCKED locally** (no `docker`, `redis-server`, or `valkey-server` binary on Windows host; `wsl.exe` returns `REGDB_E_CLASSNOTREG`). Requires Linux CI service container.
- **`test_backup_restore_symlink_rejection` (`Project_Files/Tests/test_profile_and_document_apis.py:685-701`):** Calls `pytest.skip` on Windows because `os.symlink` raises `OSError` without Windows Developer Mode / Administrator privilege. **SKIPPED (host OS privilege limit)** on Windows; runs on POSIX Linux CI.

### 19.2 Tasks 2–4: Production Boundaries, Rate Limiter Partitioning & Inference Guard Hardening
- **Production Security Boundaries (`backend/app/main.py`):** Verified `test_phase11_production_docs_and_openapi_actually_404` (`ENVIRONMENT=production` instantiates `FastAPI(docs_url=None, redoc_url=None, openapi_url=None)` and returns actual HTTP `404` for `/docs`, `/redoc`, `/openapi.json`), while `/api/predict`, `/api/stats`, `/api/debug`, and platform template routes enforce owner/admin auth. Single-worker enforcement (`WEB_CONCURRENCY > 1` or `UVICORN_WORKERS > 1` fails closed unless `CSTO_ALLOW_PROCESS_LOCAL_MULTIWORKER=true`) verified by `test_phase11_single_worker_enforced_in_production`.
- **Rate Limiter Memory Partitioning (`backend/app/core/security/rate_limiter.py`):** Replaced single shared `OrderedDict` with three isolated stores: `_global_buckets` (pinned, never evicted), `_protected_buckets` (for `ip`, `business`, `tenant`, capped separately), and `_session_buckets` (for ephemeral `session:<jti>`, capped separately). Verified by `test_phase11_rate_limiter_session_flood_cannot_evict_protected_or_global` that flooding 10,000+ ephemeral session keys cannot evict `ip`, `business`, `tenant`, or `global` rate-limit buckets.
- **Inference Resource Guard & Tenant Dedup (`backend/app/core/inference/resource_guard.py`, `backend/app/api/validator.py`, `backend/app/api/service.py`):**
  - Added `monotonic_deadline`, `aborted_event`, and `total_skipped_stale` so requests queued behind saturation whose caller deadline already expired skip executing `fn()` when dequeued (`test_phase11_queued_expired_requests_skip_expensive_inference`).
  - Expanded dedup cache keys in `validator.py` (`validate(..., business_id=...)`) and `service.py` (`ideas_cache_key`, `gen_key`) to isolate by `business_id` and full prompt context (`test_phase11_dedup_cache_isolates_tenants_and_contexts`).

### 19.3 Task 5: Real PyTorch / DistilBERT + RoBERTa Benchmark & 1 GB RAM Assessment
Measured directly on host Python 3.12 with real `torch 2.14.1+cu126` + `transformers 5.22.1` (NO `MockLoader`):
- `ram_baseline_python_mb`: `18.29 MB`
- `ram_after_fastapi_import_mb`: `686.75 MB`
- `ram_after_sentiment_load_mb`: `1057.78 MB` (load time `1.28s`)
- `ram_after_both_models_loaded_mb`: `1397.88 MB` (sarcasm load `1.22s`, total `3.179s`)
- `single_real_inference_ms`: `58.92 ms` (`Positive`, confidence `0.9871`, `is_sarcastic: false`)
- **Progressive Concurrency:**
  - `c=1`: `18.11 RPS`, `p50=54.93 ms`, `max=56.14 ms`, `peak_rss=1404.01 MB`, `cpu_pct_process=1444.4%`
  - `c=2`: `29.26 RPS`, `p50=65.62 ms`, `max=71.46 ms`, `peak_rss=1413.08 MB`, `cpu_pct_process=1531.7%`
  - `c=4`: `30.68 RPS`, `p50=118.05 ms`, `max=146.80 ms`, `peak_rss=1431.03 MB`, `cpu_pct_process=1558.5%`
- **Saturation & Recovery (`max_concurrency=2, max_queue_depth=2`):** 12-request burst -> `4 succeeded`, `8 rejected_overload_503`, immediately recovered on next request (`Positive`, `final_in_flight=0`), `ram_final_after_recovery_mb=1449.16 MB`.
- **1 GB RAM Production Server Verdict:** **CANNOT FIT IN 1 GB RAM** (`1,397.88 MB` RSS loaded idle, `1,449.16 MB` peak RSS). Production deployments loading real DistilBERT + RoBERTa in-process require **>= 2.5–4 GB RAM** (or offloading ML inference to an external GPU/microservice).

### 19.4 Task 6–8: Browser Acceptance, LAN Physical Mobile Setup & Integrity Verification
- **Real Chrome Playwright Phase 11 Acceptance (`scratch/verify_csto_phase11_browser.py`):** **13 / 13 passed (`exit 0`)**:
  - `step1_3_active_loaded_no_timer`, `strictmode_single_bootstrap`, `still_active_before_240s`, `step4_5_expired_at_240s`, `step6_outer_click_non_clickable`, `step7_zero_protected_calls_after_expiry`, `step8_10_reload_and_fresh_session`, `step11_tab2_unaffected`, `sudden_backward_clock_still_expires_at_240s` (-10 min jump), `sudden_forward_clock_expires_on_focus` (+10 min jump), `bfcache_pageshow_triggers_expiry`, `network_online_triggers_expiry_no_auto_renew`, `late_response_ignored_expired_remains`.
- **Physical Mobile LAN Setup (`http://192.168.1.5:5173/b/test_cafe/review`):**
  - Product A Vite frontend bound to `--host 192.168.1.5 --port 5173` (proxying `/api` via `changeOrigin: true` to loopback-only backend `127.0.0.1:8000`). Verified HTTP 200 on `/b/test_cafe/review` and `/api/public/businesses/test_cafe/config` plus headless Chrome bootstrap over `192.168.1.5:5173`, while verifying direct `http://192.168.1.5:8000/healthz` times out (backend stays loopback-isolated).
  - **Physical Mobile Locked-Phone Status:** **PENDING USER EXECUTION** (open `http://192.168.1.5:5173/b/test_cafe/review` on iOS/Android on the same Wi-Fi, lock phone > 4 min 10 s, unlock, verify only centered refresh icon + `"Tap to refresh"`, outer taps do nothing, tapping trigger restores active view). Note: Host Windows Defender Firewall rules could not be queried due to non-admin UAC (`WinError 5`).
- **Final Post-Edit Automated Regression (`pytest`):** **67 passed, 0 failed in 12.65s** across `test_csto_session_lifecycle.py`, `test_csto_phase6_8_security.py` (including 5 new Phase 11 tests), `test_digital_card_frontend_flows.py`, `test_30_distinct_templates_verification.py`, `test_dynamic_templates.py`, and `test_two_tenant_e2e_workflow.py`. Both `NastaGhar/frontend` (`82 modules`) and `Digital_Card/frontend` (`50 modules`) production Vite builds exited `0`.
- **Product B & DB Integrity:** `git diff 9256176..HEAD --stat -- Digital_Card/` and `git diff --stat -- Digital_Card/` are both empty (`0` changes). `Project_Files/Data/nasta-ghar/reviews.sqlite3` SHA-256 verified unchanged at `4FE916F1CBD308844E753C7BEEFAE5D9A4ADA520C0CC7654C93CE2C0C094E744`.

### 19.5 Final Module Closure Classification
- **Merge Readiness Classification:** **`READY FOR MERGE WITH DOCUMENTED NON-BLOCKING LIMITATIONS`**
- **Documented Non-Blocking Limitations / Infrastructure Gates Before Production Deploy:**
  1. **RAM Sizing (>= 2.5–4 GB):** Real in-process DistilBERT + RoBERTa consumes `1.40–1.45 GB` RSS; cannot run co-located on a 1 GB RAM instance without larger RAM or inference offload.
  2. **Linux CI Checks:** SEC-04 distributed Valkey tests (`redis://127.0.0.1:6379`) and `test_backup_restore_symlink_rejection` (POSIX symlink creation) must pass in Linux CI before production release tag.
  3. **Physical Mobile Verification:** Manual locked-phone check via `http://192.168.1.5:5173/b/test_cafe/review` remains pending user confirmation.
  4. **Process-Local Limiter:** Production deployment is enforced to single-worker (`WEB_CONCURRENCY=1` / `--workers 1`, with `CSTO_ALLOW_PROCESS_LOCAL_MULTIWORKER` disabled by default) until rate-limiter state is backed by Valkey.

---

## 20. Final Closure & Project Handover

### 20.1 Production Launch & Single-Worker Command Enforcement
- **Container Entrypoint (`Dockerfile`):** Explicitly sets `ENV WEB_CONCURRENCY=1` and `CMD ["sh", "-c", "uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]`.
- **Runtime Enforcement (`backend/app/main.py` — `_detect_configured_worker_count`, `validate_environment_config`):** Rejects multi-worker execution across environment variables (`WEB_CONCURRENCY`, `UVICORN_WORKERS`, `GUNICORN_WORKERS`), CLI flags (`--workers N`, `--workers=N`, `-w N`), and active ASGI/WSGI `Config` call frames (`config.workers`), exiting child workers with Uvicorn `STARTUP_FAILURE` (`3`) so the parent supervisor halts immediately instead of serving traffic.
- **`CSTO_ALLOW_PROCESS_LOCAL_MULTIWORKER`:** Disabled by default in production and omitted from `Dockerfile`.
- **Live CLI Proof:** Executed `uvicorn backend.app.main:app --host 127.0.0.1 --port 18996 --workers 2` with `ENVIRONMENT=production` and NO `WEB_CONCURRENCY` env var; all workers exited immediately with `FATAL: CSTO rate limiter uses process-local counters; deploy with WEB_CONCURRENCY=1 / --workers 1` and Uvicorn stopped the parent process without binding traffic (`test_closure_cli_worker_flags_and_dockerfile_single_worker_enforced` also passed).

### 20.2 Tier-Isolated Rate-Limiter Bucket Eviction Protection
- `BoundedLayeredRateLimiter` (`backend/app/core/security/rate_limiter.py`) now isolates `_global_buckets` (pinned), `_tenant_buckets`, `_business_buckets`, `_ip_buckets`, and `_session_buckets` independently, and evicts oldest single-hit (`len(dq) <= 1`) entries ahead of active multi-hit / rate-limited buckets.
- Verified by `test_closure_protected_buckets_resist_high_cardinality_ip_business_tenant_eviction` (high-cardinality IP, fake business, and fake tenant floods cannot evict active `business`, `tenant`, or `ip` limits).
- Post-edit regression (`pytest`): **69 passed, 0 failed in 12.72s** (and Product B `Digital_Card/**` diff = 0 files, `reviews.sqlite3` SHA-256 unchanged).

### 20.3 Linux CI / Valkey / Symlink Status
- **Repository CI Definition (`.github/workflows/ci.yml`):** Targets `ubuntu-latest` with `valkey/valkey:8.0-alpine` (`redis://127.0.0.1:6379/0`) on `push` / `pull_request` to `main`.
- **Execution Status & Exact Blocker:** **BLOCKED locally / NOT EXECUTED.** Pushing/opening a PR to trigger GitHub Actions was withheld per explicit non-push/non-merge authorization rules, `gh` CLI is not installed, and the local Windows host lacks Docker, Valkey/Redis binaries, and WSL (`wsl.exe` -> `REGDB_E_CLASSNOTREG`). Therefore SEC-04 distributed Valkey tests remain **UNEXECUTED (BLOCKED)** and `test_backup_restore_symlink_rejection` remains **SKIPPED** on Windows (`os.symlink` admin privilege required).

### 20.4 Real Model Memory Footprint & Server Sizing Handover
- **Measured on Tested Windows Environment (`torch 2.14.1+cu126`, `transformers 5.22.1`):** ~**1,398 MB** (`1,397.88 MB`) resident memory after loading both DistilBERT/RoBERTa models and **1,449 MB** (`1,449.16 MB`) peak RSS under concurrency saturation/recovery.
- **1 GB Cloud VM Assessment:** The complete AI backend **does NOT fit within a 1 GB Oracle Cloud server**.
- **Outstanding Deployment Verification Requirement:** Measure actual **CPU-only Linux** RSS memory footprint in the target container image (separate deployment infrastructure optimization task; no further CSTO code redesign required).

### 20.5 Active Staging Environment & Physical Mobile Test Status
- **Live Staging URLs:**
  - **Verified LAN Mobile Test URL:** `http://192.168.1.5:5173/b/test_cafe/review` (HTTP `200`, API proxy `200`; backend remains isolated on `127.0.0.1:8000`).
  - **Backend Health:** `http://127.0.0.1:8000/healthz` (HTTP `200`).
  - **Product B Card Preview:** `http://127.0.0.1:5174/b/default_business/card` (HTTP `200`).
- **Physical Mobile Locked-Phone Test:** **PENDING USER RESULT** (`> 240s` device lock test on physical iOS/Android phone via `http://192.168.1.5:5173/b/test_cafe/review`).

### 20.6 Handover Summary
- **Branch State:** Preserved exclusively on `feat/product-a-csto-session-security` (`main` untouched at `9256176`; no merge, push, or deploy performed).
- **Closure Readiness:** CSTO code hardening and local/Chrome verification are closed as **`READY FOR MERGE WITH DOCUMENTED NON-BLOCKING LIMITATIONS`**, awaiting (a) physical mobile locked-phone confirmation from owner, (b) authorized Linux CI + Valkey + POSIX symlink execution on push/PR, and (c) CPU-only Linux container RAM sizing verification prior to production rollout.
