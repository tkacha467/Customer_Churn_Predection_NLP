# VAJRA AI — Stage 8: Backend Warning Elimination & Deprecation Cleanup Report

**Date:** 2026-12-06  
**Scope:** Full backend warning inventory, FastAPI `lifespan` migration, Starlette `TestClient` `cookies=` cleanup, and regression verification  
**Status:** Complete & Verified (**1,119 passed, 0 failed, 4 skipped, 1 third-party warning** — down from **149 warnings**)

---

## 1. Warning Inventory (Before Stage 8: 149 Total)

| Category | Exact Warning Message | Source Location | Origin | Count |
|---|---|---|---|---|
| `DeprecationWarning` | `on_event is deprecated, use lifespan event handlers instead.` | `backend/app/main.py:426`, `backend/app/main.py:457`, and 2 internal `fastapi/applications.py:4723` calls | Application code | 4 |
| `DeprecationWarning` | `Setting per-request cookies=<...> is being deprecated, because the expected behaviour on cookie persistence is ambiguous. Set cookies directly on the client instance instead.` | 9 test files (`test_analytics_csv_export.py` 4, `test_phase_a6_5_1_reconciliation.py` 5, `test_phase_a6_5_2_final_authorization_gate.py` 10, `test_phase_a6_5_3_staging_safety_gate.py` 7, `test_phase_a6_5_release_configuration.py` 4, `test_stage2c_qr_integration.py` 4, `test_phase4_product_a_integration.py` 18, `test_multi_industry_review_studio.py` 81, `test_two_tenant_e2e_workflow.py` 11) | Test suite | 144 |
| `StarletteDeprecationWarning` | `Using httpx with starlette.testclient is deprecated; install httpx2 instead.` | `.venv/lib/python3.12/site-packages/fastapi/testclient.py:1` (`fastapi==0.148.0`, `starlette==1.9.0`, `httpx==0.28.1`) | Third-party dependency | 1 |

---

## 2. Fixes Implemented & Files Changed

1. **FastAPI Lifecycle Migration (`backend/app/main.py`)**
   - Replaced `@app.on_event("startup")` and `@app.on_event("shutdown")` with `@asynccontextmanager async def lifespan(_app: FastAPI)` passed to `FastAPI(lifespan=lifespan, **get_fastapi_app_kwargs(_environment))`.
   - Kept `startup_event()` and `async def shutdown_event()` intact as plain functions called inside `lifespan` (`startup_event()` before `yield`, `await shutdown_event()` in `finally:`), preserving execution order, background worker/AQRM initialization, Redis/inference cleanup, and `test_startup_priming_config.py` direct unit calls.
   - **Result:** Eliminated all **4** `on_event` warnings.

2. **Starlette `TestClient` `cookies=` Cleanup (9 Test Files)**
   - Updated:
     - `Project_Files/Tests/api/test_analytics_csv_export.py`
     - `Project_Files/Tests/api/test_phase_a6_5_1_reconciliation.py`
     - `Project_Files/Tests/api/test_phase_a6_5_2_final_authorization_gate.py`
     - `Project_Files/Tests/api/test_phase_a6_5_3_staging_safety_gate.py`
     - `Project_Files/Tests/api/test_phase_a6_5_release_configuration.py`
     - `Project_Files/Tests/backend/test_stage2c_qr_integration.py`
     - `Project_Files/Tests/frontend/test_phase4_product_a_integration.py`
     - `Project_Files/Tests/test_multi_industry_review_studio.py`
     - `Project_Files/Tests/test_two_tenant_e2e_workflow.py`
   - Replaced per-request `cookies=...` arguments with client-level cookie configuration (`client.cookies.clear(); client.cookies.update(...)`, and `_req_with_cookies(...)` with `finally: client.cookies.clear()` in the multi-role test files so anonymous follow-up calls never inherit prior cookies).
   - **Result:** Eliminated all **144** per-request `cookies=` warnings while keeping every authorization, role, and isolation assertion intact.

---

## 3. Remaining Unavoidable Warning (1 Total)

- **`StarletteDeprecationWarning` (`fastapi/testclient.py:1`):** `Using httpx with starlette.testclient is deprecated; install httpx2 instead.`
- **Justification:** Emitted inside `.venv/lib/python3.12/site-packages/fastapi/testclient.py:1` on `from starlette.testclient import TestClient` with `fastapi==0.148.0`, `starlette==1.9.0`, and `httpx==0.28.1`. Not suppressed via `filterwarnings` per Stage 8 rules and cannot be fixed without modifying `.venv` or upgrading upstream FastAPI/Starlette/httpx2.

---

## 4. Regression, Build, Lint & Runtime Verification

| Check | Command | Result |
|---|---|---|
| Full Backend Suite | `.venv/bin/pytest Project_Files/Tests/ -q` | **`1,119 passed, 4 skipped, 0 failed, 1 warning`** (`71.83s`) |
| NastaGhar Lint | `npm --prefix NastaGhar/frontend run lint` | `1 warning` (`UnifiedClientPortal.jsx:7`), `0 errors` |
| Digital_Card Lint | `npm --prefix Digital_Card/frontend run lint` | `0 warnings, 0 errors` |
| NastaGhar Build | `npm --prefix NastaGhar/frontend run build` | Passed (`92` modules, `0` errors) |
| Digital_Card Build | `npm --prefix Digital_Card/frontend run build` | Passed (`21` modules, `0` errors) |
| Git Hygiene | `git diff --check` | Passed (`0` issues) |
| Protected Paths | `git status -s Project_Files/Staging_Deployment/ Project_Files/Data/` | Clean (`0` changes) |
| Unified Launcher | `./start_vajra.command --detach` -> proxy checks -> `./stop_vajra.command` | Single backend PID (`20360`), `5173->8000` (`200`), `5174->8000` (`200`), clean shutdown (`8000/5173/5174` freed) |

---

## 5. Final Git Status

- All changes remain uncommitted and unpushed for user review.
