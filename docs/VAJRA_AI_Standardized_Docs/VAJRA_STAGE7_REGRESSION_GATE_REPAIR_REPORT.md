# VAJRA AI — Stage 7: Regression Gate Repair Report

**Date:** 2026-12-06  
**Scope:** Repair of all 7 failing backend tests without reverting Stages 2–6 or weakening security/authorization checks  
**Status:** Complete & Verified (**1,119 passed, 0 failed, 4 model-dependent skipped**)

---

## 1. Root Cause of Each Failure

### Group A: Git-Status Gate Failures (2)
1. `Project_Files/Tests/api/test_phase_a6_5_1_reconciliation.py::test_task5_google_reviews_1_to_5_stars_and_product_b_isolation`
2. `Project_Files/Tests/api/test_phase_a6_5_2_final_authorization_gate.py::test_task7_google_reviews_and_product_b_clean`
- **Root Cause:** Both tests run `git status --porcelain Digital_Card` and reject any dirty path not in `allowed_product_b_paths`. After Stage 5 deleted the unused stylesheet `Digital_Card/frontend/src/components/DigitalCardRedesign.css` (left uncommitted per workflow rules), `git status` reported `D Digital_Card/frontend/src/components/DigitalCardRedesign.css`, triggering the failure.

### Group B: Tenant Fixture Failures (5)
1. `Project_Files/Tests/api/test_phase_a4_customer_journey.py::test_restricted_healthcare_enforcement`
   - **Root Cause:** `backend/app/core/tenants/business_links.json` in the working tree had been dirtied prior to Stage 1 (`"status": "removed"` on `test_clinic` and `artisan_coffee`). `conftest.py` seeds each pytest process's isolated `/tmp/nasta-gh-links-<pid>.json` from `business_links.json`, so `test_clinic` started in `"removed"` state and returned `403 "Business 'test_clinic' is inactive or suspended."` before reaching the healthcare restriction check.
2. `Project_Files/Tests/test_review_assistant.py` (`test_generate_review_5_star`, `test_generate_review_3_star`, `test_gujarati_review_with_english_proper_nouns_and_dynamic_tenant`, `test_hospitality_specific_topics_configuration`)
   - **Root Cause:** Twofold:
     1. Dirty `business_links.json` had `"status": "removed"` and missing `"review_manager"` entitlement on `artisan_coffee`.
     2. Even after restoring `business_links.json`, `Project_Files/Tests/api/test_tenant_account_removal.py` (which runs earlier in the full suite) removes and restores `artisan_coffee`, updating the process-global `google_review_manager` singleton to `"status": "suspended"`. `test_review_assistant.py`'s `client` fixture did not ensure `artisan_coffee` was active before running its tests.

---

## 2. Files Changed and Why

- **`backend/app/core/tenants/business_links.json`** (restored to clean `HEAD` via `git checkout -- backend/app/core/tenants/business_links.json`)
  - Removed pre-Stage-1 dirty `"status": "removed"` mutations on `test_clinic`, `artisan_coffee`, `cuore_bistro`, `test_cafe`, `vraja_cafe`, etc.
- **`Project_Files/Tests/api/test_phase_a6_5_1_reconciliation.py`** & **`Project_Files/Tests/api/test_phase_a6_5_2_final_authorization_gate.py`**
  - Added an exact allowlist entry `approved_stage5_deletions = ("D Digital_Card/frontend/src/components/DigitalCardRedesign.css",)` so only the verified Stage 5 deletion (`D`) of that exact file is permitted while preserving all other Product B git-cleanliness checks.
- **`Project_Files/Tests/test_review_assistant.py`**
  - Updated the `client` fixture to explicitly seed/restore `artisan_coffee` as `status="active"` with `entitlements=["review_manager", "digital_card"]` in `google_review_manager`, eliminating cross-test ordering pollution from `test_tenant_account_removal.py`.

---

## 3. Tests Before and After

| Suite / Scope | Before Stage 7 | After Stage 7 |
|---|---|---|
| Repaired 4 modules (`test_phase_a6_5_1_reconciliation.py`, `test_phase_a6_5_2_final_authorization_gate.py`, `test_phase_a4_customer_journey.py`, `test_review_assistant.py`) | 7 failed | **40 passed, 0 failed** (`1.95s`) |
| Ordering test (`test_tenant_account_removal.py` + `test_review_assistant.py`) | 4 failed | **31 passed, 0 failed** (`2.03s`) |
| **Full Backend Suite** (`.venv/bin/pytest Project_Files/Tests/ -q`) | `1,112 passed, 4 skipped, 7 failed` | **`1,119 passed, 4 skipped, 0 failed`** (`70.72s`) |

---

## 4. Frontend, Git & Safety Verification

- **`npm --prefix NastaGhar/frontend run lint`**: **1 warning** (`UnifiedClientPortal.jsx:7` documented import), **0 errors**.
- **`npm --prefix Digital_Card/frontend run lint`**: **0 warnings, 0 errors**.
- **`npm --prefix NastaGhar/frontend run build`**: **Passed** (`92` modules, `0` errors).
- **`npm --prefix Digital_Card/frontend run build`**: **Passed** (`21` modules, `0` errors).
- **`git diff --check`**: **Passed** (0 whitespace/conflict marker issues).
- **Protected Directories (`Project_Files/Staging_Deployment/`, `Project_Files/Data/`):** Clean (0 modifications).

---

## 5. Security Assertions Preserved

- All tenant status checks (`403` on inactive/suspended/removed tenants), healthcare restriction checks (`403`), Product A/B entitlement checks, and Product B git-isolation gates remain active and unmodified in production code.
- Only the exact `D Digital_Card/frontend/src/components/DigitalCardRedesign.css` deletion is permitted by the Stage 5 allowance; any other modification or untracked file in `Digital_Card/` still fails the gate.

---

## 6. Remaining Warnings & Final Git Status

- **Backend pytest warnings (`149`):** Standard FastAPI `@app.on_event` and Starlette `TestClient(cookies=...)` deprecation warnings (no test failures).
- **Skipped tests (`4`):** `@pytest.mark.model_dependent` tests skipped by `conftest.py` unless `--run-model-tests` is passed.
- **Git state:** Uncommitted & unpushed per Stage 7 instructions.
