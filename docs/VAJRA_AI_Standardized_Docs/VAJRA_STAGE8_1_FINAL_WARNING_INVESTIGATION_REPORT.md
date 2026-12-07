# VAJRA AI — Stage 8.1: Final Third-Party & Frontend Warning Investigation Report

**Date:** 2026-12-06  
**Scope:** Elimination of the final Starlette `httpx`/`httpx2` backend warning and the final `UnifiedClientPortal.jsx` frontend lint warning  
**Status:** Complete & Verified (**1,119 passed, 0 failed, 4 skipped, 0 warnings**; **0 lint warnings** across both frontends)

---

## 1. Backend Third-Party Warning Investigation (`StarletteDeprecationWarning`)

- **Warning Investigated:**
  `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.`
- **Installed Versions:** `fastapi==0.148.0`, `starlette==1.9.0`, `httpx==0.28.1` (Python `3.12.16`).
- **Root Cause (`.venv/lib/python3.12/site-packages/starlette/testclient.py:25-44`):**
  Starlette `1.9.0` attempts `import httpx2 as httpx` and falls back to `import httpx` with `StarletteDeprecationWarning` when `httpx2` is absent.
- **Compatibility & Resolution:**
  - `httpx2` (`2.18.0`) is an official PyPI package in its own `httpx2` namespace (`httpcore2==2.18.0`, `truststore>=0.10`, `anyio>=4.10`, `idna>=3.18`), introducing zero conflicts with `httpx==0.28.1` (still required by `huggingface_hub` and `login_rate_limit_store.py`).
  - Added `[project.optional-dependencies]` `test = ["pytest", "httpx2>=2.18.0"]` in `pyproject.toml` and installed `.[test]` via `.venv/bin/pip install -e ".[test]"`.
  - **Result:** Eliminated the final backend warning completely (**0 warnings** in `.venv/bin/pytest Project_Files/Tests/ -q`).

---

## 2. Frontend Lint Warning Investigation (`UnifiedClientPortal.jsx:7`)

- **Warning Investigated:**
  `Identifier 'ProductAReviewSetup' is imported but never used.` in `NastaGhar/frontend/src/components/portal/UnifiedClientPortal.jsx:7`.
- **Root Cause:**
  `UnifiedClientPortal.jsx` (`activeTab === 'reviews-setup'`) intentionally renders `data-testid="review-setup-readonly-notice"` ("Centrally Managed Template Architecture") instead of `<ProductAReviewSetup />`. Two older frontend contract tests (`test_phase2a_design_system.py:142` and `test_phase4_product_a_integration.py:178`) still asserted `"ProductAReviewSetup" in content` on `UnifiedClientPortal.jsx`.
- **Resolution:**
  - Updated `Project_Files/Tests/frontend/test_phase2a_design_system.py` and `Project_Files/Tests/frontend/test_phase4_product_a_integration.py` to assert `"review-setup-readonly-notice"` in `UnifiedClientPortal.jsx` (matching the actual implemented governance behavior, while keeping `ProductAReviewSetup.jsx` component tests intact).
  - Removed the dead `import { ProductAReviewSetup } from './product_a/ProductAReviewSetup';` from `NastaGhar/frontend/src/components/portal/UnifiedClientPortal.jsx`.
  - **Result:** `NastaGhar/frontend` `oxlint` reduced from **1 warning** to **0 warnings, 0 errors**.

---

## 3. Files Changed

- `pyproject.toml` — Added `[project.optional-dependencies]` `test = ['pytest', 'httpx2>=2.18.0']`.
- `NastaGhar/frontend/src/components/portal/UnifiedClientPortal.jsx` — Removed unused `ProductAReviewSetup` import.
- `Project_Files/Tests/frontend/test_phase2a_design_system.py` — Updated `reviews-setup` assertion to `"review-setup-readonly-notice"`.
- `Project_Files/Tests/frontend/test_phase4_product_a_integration.py` — Updated `test_03_unified_portal_mounts_product_a_components` assertion to `"review-setup-readonly-notice"`.

---

## 4. Full Verification Results

| Check | Command | Result |
|---|---|---|
| Full Backend Suite | `.venv/bin/pytest Project_Files/Tests/ -q` | **`1,119 passed, 4 skipped, 0 failed, 0 warnings`** (`68.61s`) |
| NastaGhar Lint | `npm --prefix NastaGhar/frontend run lint` | **`0 warnings, 0 errors`** (`85` files) |
| Digital_Card Lint | `npm --prefix Digital_Card/frontend run lint` | **`0 warnings, 0 errors`** (`8` files) |
| NastaGhar Build | `npm --prefix NastaGhar/frontend run build` | **Passed** (`91` modules, `0` errors) |
| Digital_Card Build | `npm --prefix Digital_Card/frontend run build` | **Passed** (`21` modules, `0` errors) |
| Git Hygiene | `git diff --check` | **Passed** (`0` issues) |
| Protected Paths | `git status -s Project_Files/Staging_Deployment/ Project_Files/Data/` | **Clean** (`0` changes) |
| Unified Launcher | `./start_vajra.command --detach` -> proxy checks -> `./stop_vajra.command` | Single backend PID (`20992`), `5173->8000` (`200`), `5174->8000` (`200`), clean shutdown (`8000/5173/5174` freed) |

---

## 5. Final Git Status

- All changes remain uncommitted and unpushed for user review.
