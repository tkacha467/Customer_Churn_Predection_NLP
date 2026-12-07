# AHRE Final Release Gate Report
**Product A — Adaptive Hybrid Review Engine (AHRE)**  
**AQRM Upgrade: Automatic Dictionary-Based Review Generation Under High Resource Utilization**  
**Feature Branch:** `feat/product-a-ahre-adaptive-dictionary-fallback`  
**Verified Baseline:** `ca385f9` (branch `feat/product-a-aqrm-adaptive-queue`: accepted AQRM `abd6d10` + `main` @ `e5a57b6` + CSTO @ `b63662e`)  
**Report Date:** 2026-12-03 (Updated through Phase 13 Final Acceptance & Closure)  
**Overall Release-Readiness Verdict:** **STAGING & CHROME VERIFIED — DEVELOPMENT COMPLETE WITH DOCUMENTED INFRASTRUCTURE GATES** *(Not merged, pushed, or deployed; production deploy unauthorized; pending Linux CI Valkey tests + POSIX symlink check + CPU-only Linux memory benchmark + physical mobile locked-phone test)*

---

## 1. Executive Summary (`VERIFIED`)
AHRE upgrades Product A's CSTO (`240s` `X-Customer-Session`) and AQRM (`80%` adaptive queue) architecture with a centralized, global **Hybrid Review Mode Controller** (`GlobalHybridModeController`) reusing AQRM's single `ResourceMonitor`. Whenever CPU **or** RAM utilization strictly exceeds **`70%`**, eligible customer review idea and generation requests (`/api/reviews/ideas`, `/api/reviews/generate`) switch immediately and globally across all tenants from expensive AI/LLM inference into the lightweight, structured, multi-industry multilingual dictionary engine (`backend/app/core/dictionary/`), avoiding unnecessary AI queue waiting. Waiting eligible queued operations atomically migrate out of the AQRM queue into dictionary execution while running AI jobs finish safely without resource-accounting leaks or duplicate responses. Normal AI generation resumes automatically only after both CPU and RAM drop below **`60%`** for **`10.0`** continuous seconds. Non-eligible arbitrary-text NLP validation (`/api/reviews/validate`, `/api/predict`, `/api/debug`) and AQRM's `80%` queue + critical memory protection remain intact.

---

## 2. Verified Repository Baseline (`VERIFIED`)
- **Base Commit:** `ca385f9` on `feat/product-a-aqrm-adaptive-queue` (branched above CSTO `b63662e`, `main` `e5a57b6`, AQRM `abd6d10`).
- **LMDO Status:** Audited repository (`git grep -l -i "lmdo"`); no LMDO files or commits exist yet in the repository. No model-unloading interference introduced (`model_loader.py` imports PyTorch/Transformers lazily only on actual ML invocation).
- **AHRE Feature Branch:** `feat/product-a-ahre-adaptive-dictionary-fallback`.
- **Merged / Pushed / Deployed:** **NO** (`main` untouched at `e5a57b6`; no remote pushes or production deployments).

---

## 3. Existing Dictionary Architecture Findings (`VERIFIED`)
- Before AHRE, deterministic synthesis existed in `backend/app/api/prompts.py` (`generate_candidate_ideas`, `humanize_review_draft`, `pick_tasteful_emojis`) powering `LocalLLMProvider` and `CloudLLMProvider` fallback (`backend/app/api/llm_provider.py`).
- Existing `prompts.py` lacked multi-industry/subcategory dictionary structure (collapsing all non-restaurant businesses into one generic branch), lacked multiple sentence structures/regeneration variations, lacked rating-vs-note conflict warnings, lacked explicit unsupported-locale fallback tracking, and had no `> 70%` resource-mode bypass before AQRM queuing or NLP validation.

---

## 4. Dictionary Reuse & Enhancement Details (`VERIFIED`)
- **Unified Authoritative Engine (`backend/app/core/dictionary/phrases.py`, `backend/app/core/dictionary/engine.py`):** Reuses and extends the existing deterministic engine rather than duplicating parallel generators.
- **`backend/app/api/prompts.py` Delegation:** `generate_candidate_ideas()` and `humanize_review_draft()` now delegate cleanly to `compose_dictionary_ideas()` and `compose_dictionary_review()`, maintaining single-source dictionary maintenance across `LocalLLMProvider`, `CloudLLMProvider` fallback, and AHRE `DICTIONARY_MODE`.
- **Client Frontend Fix:** Fixed a pre-existing Gujarati-in-Hindi script typo in `NastaGhar/frontend/src/components/CustomerReview.jsx` (`topicHi = 'सर्विस'`).

---

## 5. Final Hybrid Architecture (`VERIFIED`)
```mermaid
flowchart TD
    A[Customer scans QR] --> B[CSTO Auth & X-Customer-Session + 403/429 Security Checks]
    B --> C[Centralized ResourceMonitor Snapshot]
    C --> D[GlobalHybridModeController]
    D -->|CRITICAL >=95% or <128MB| E[HTTP 503 RESOURCE_PRESSURE_CRITICAL]
    D -->|CPU or RAM >70% / Degraded / RECOVERY_MODE| F[Structured Dictionary Engine + Deterministic Validation]
    D -->|AI_MODE <=70%| G[Existing AQRM InferenceResourceGuard + AI Workflow]
    G -->|Queue Saturated / CloudLLM Overload| F
    G -->|Waiting Op When CPU/RAM Crosses >70%| H[Atomic Waiting Op Migration]
    H --> F
    F --> I[Customer Review Editor & Google Maps Handoff]
    G --> I
```

---

## 6. Exact 70% Activation Behaviour (`VERIFIED`)
- Evaluates CPU and RAM strictly independently (`cpu > 70.0 or ram > 70.0 or available_ram_mb < 256.0`) using strict greater-than (`>`) in `GlobalHybridModeController.evaluate()`.
- No 5-second CPU delay blocks switching: as soon as `ResourceMonitor` publishes utilization above `70%` (bounded by the `1.0s` sampling interval, never claimed as instantaneous sub-interval hardware polling), eligible requests switch immediately to `DICTIONARY_MODE`.
- Boundary truth table verified by `test_ahre_resource_thresholds_independent_cpu_and_ram`: `40/50 -> AI_MODE`, `69/69 -> AI_MODE`, `70/70 -> AI_MODE`, `70.01/50 -> DICTIONARY_MODE`, `50/70.01 -> DICTIONARY_MODE`, `71/50 -> DICTIONARY_MODE`, `50/71 -> DICTIONARY_MODE`, `80/60 -> DICTIONARY_MODE`, `95/40 -> CRITICAL_MODE`.
- Unknown/missing memory headroom or degraded/stale monitoring blocks unverified AI inference (`allow_ai = False`), routing eligible lightweight requests conservatively while preserving critical emergency overload rejections at `>= 95%` or verified `< 128 MB`.

---

## 7. Automatic Recovery Configuration (`VERIFIED`)
- Defaults (`backend/app/core/inference/ahre_config.py`): `AHRE_CPU_AI_RECOVERY_THRESHOLD=60.0`, `AHRE_RAM_AI_RECOVERY_THRESHOLD=60.0`, `AHRE_RECOVERY_DURATION_SECONDS=10.0`.
- Inside the `[60%, 70%]` hysteresis band during active fallback, controller stays in `DICTIONARY_MODE` (resetting recovery timer cleanly to prevent oscillation around `70%`).
- When both CPU and RAM remain below `60%` (`< 60.0`) with healthy memory headroom, enters `RECOVERY_MODE` (`use_dictionary=True, allow_ai=False`) until `10.0s` continuous stability completes, then restores `AI_MODE` automatically.

---

## 8. Global Multi-Tenant Switching Behaviour (`VERIFIED`)
- One shared `GlobalHybridModeController` evaluates centralized backend resources for every Product A customer request regardless of tenant, industry, subcategory, template, table number, or browser tab session, while generated wording remains strictly scoped to the authorized server-resolved business context (`test_ahre_dictionary_mode_bypasses_all_ai_models_and_queue_globally`).

---

## 9. Existing AQRM Queue Integration (`VERIFIED`)
- All AQRM components (`ResourceMonitor`, `AdaptivePressureController` at `80%`, `TenantFairQueue`, FIFO/round-robin, session pending ceiling `1`, `8.0s` execution deadline, external LLM `8 + 16` bounded queue, disconnect cancellation, critical memory fail-closed) remain active and intact.
- Non-eligible arbitrary-text operations (`/api/reviews/validate`, `/api/predict`, `/api/debug`) continue using AQRM directly.

---

## 10. Handling of Already-Queued Requests (`VERIFIED`)
- Eligible waiting operations in `TenantFairQueue` (`fallback_fn` attached) are popped atomically under `guard._lock` via `migrate_eligible_waiting_ops()` when utilization exceeds `70%`, releasing queue/tenant/session slots cleanly and delivering exactly one dictionary result (`test_ahre_migrates_waiting_eligible_ops_without_touching_running_or_ineligible`).
- Coalesced shared operations expire invalid consumers independently while delivering migrated dictionary output to surviving valid consumers; if all consumers expire prior to fallback execution, zero fallback runs (`test_ahre_queue_saturation_cloud_llm_fallback_rate_limit_and_coalesced_expiry`).

---

## 11. Handling of Running Inference (`VERIFIED`)
- Operations already submitted (`OperationState.RUNNING` inside `ThreadPoolExecutor`) are never terminated prematurely or double-processed; `_active_workers` remains accounted until `_worker()` completes cleanly (`test_ahre_migrates_waiting_eligible_ops_without_touching_running_or_ineligible`).

---

## 12. Dictionary Industry Coverage (`VERIFIED`)
- Covers all 11 canonical IDs from `backend/app/core/industry_registry.py`: `restaurant`, `hotel`, `fitness`, `salon`, `retail`, `automotive`, `education`, `events`, `travel`, `healthcare` (compliance-gated at API routes; safe administrative wording if invoked), and `unclassified`, plus subcategory framings (`Cafe & Coffee House`, `Boutique Hotel`, `Barber Shop & Grooming`, `Yoga & Pilates Studio`, `Competitive Exam Coaching`, `Dental Clinic`, etc.) with zero culinary leakage into non-restaurant businesses.

---

## 13. Rating & Topic Compatibility (`VERIFIED`)
- Supports ratings `1–5` honoring negative sentiment (`1–2` stars strictly zero positive emojis), neutral/balanced sentiment (`3` stars), and warm satisfaction (`4–5` stars), grounded exclusively in selected topics and customer notes (`length`: `short`/`medium`/`detailed`; varied phrasing on regeneration).

---

## 14. Language Coverage (`VERIFIED`)
- Preserves existing browser auto-detection and supports **English** (`en`), **Hindi** (`hi` Devanagari script), and **Gujarati** (`gu` Gujarati Unicode script) natively without calling external translation APIs/LLMs.
- Unsupported locales fall back cleanly to English (`language_fallback=True` + advisory warning) while preserving Unicode/emoji `user_note` inputs verbatim.

---

## 15. Review Content Integrity Safeguards (`VERIFIED`)
- Zero fabrication of dishes, products, prices, staff names, discounts, timings, medical/academic claims, or incidents; missing topics + empty notes yield neutral editable starters.
- Conflicting rating-vs-note inputs preserve customer wording and flag explicit clarification warnings via `validate_dictionary_composition()` without faking NLP validation confidence (`sentiment_confidence = 0.0`, `validation_mode = "deterministic_dictionary"`).

---

## 16. CSTO Integration (`VERIFIED`)
- Strict `240s` `X-Customer-Session` lifetime, HMAC-SHA256 validation, UUIDv4 `jti`, cross-tenant `403`, and `429` layered rate limits apply identically in AI and dictionary modes; expired sessions cannot execute dictionary fallback (`SessionExpiredWhileQueuedError` + `_expired_before_fallback` metric) and display only centered refresh icon + `"Tap to refresh"`.

---

## 17. Security Verification (`VERIFIED`)
- Missing/invalid/expired/cross-tenant CSTO credentials and `429` rate limits reject prior to admission.
- Internal observability extended cleanly on `GET /api/platform/security-shield/aqrm/metrics` under `"ahre"` key behind `require_platform_admin` (`401` anonymous/customer, `403` ordinary owner, `200` sanitized admin telemetry).

---

## 18. Frontend Experience (`VERIFIED`)
- Automatic backend switching preserves all 30 dynamic templates (`NastaGhar/frontend/src/templates/**` zero changes), customer editing/regeneration/copy/Google handoff controls, and CSTO `"Tap to refresh"`.
- Added `220ms` deferred queue banner trigger (`showQueueWaitBanner`) in `CustomerReview.jsx` so fast dictionary responses skip unnecessary queue wait screens, added inline warning rendering for conflicting/fallback notices, and never expose CPU/RAM/queue stats.

---

## 19. Exact Files Created (`VERIFIED`)
- `backend/app/core/inference/ahre_config.py`
- `backend/app/core/inference/hybrid_controller.py`
- `backend/app/core/dictionary/__init__.py`
- `backend/app/core/dictionary/phrases.py`
- `backend/app/core/dictionary/engine.py`
- `Project_Files/Tests/test_ahre_hybrid_engine.py`
- `Project_Files/Tests/test_ahre_phase13_acceptance.py`
- `AHRE_FINAL_RELEASE_GATE_REPORT.md`

---

## 20. Exact Files Modified (`VERIFIED`)
- `backend/app/core/inference/__init__.py`
- `backend/app/core/inference/scheduler.py`
- `backend/app/core/inference/resource_guard.py`
- `backend/app/api/prompts.py`
- `backend/app/api/service.py`
- `backend/app/schemas.py`
- `backend/app/main.py`
- `backend/app/models/model_loader.py` (lazy ML imports only when real NLP inference executes; preserves exact model semantics)
- `NastaGhar/frontend/src/components/CustomerReview.jsx`
- `Project_Files/Tests/conftest.py` (resets `inference_guard.start()` & `hybrid_controller` across test isolation boundaries)
- `Project_Files/Tests/test_aqrm_adaptive_queue.py` (resets `hybrid_controller` between tests)
- `Project_Files/Tests/test_aqrm_phase11_acceptance.py` (resets `hybrid_controller` between tests)

---

## 21. Configuration Changes (`VERIFIED`)
Added validated environment variables via `load_ahre_config()` (`backend/app/core/inference/ahre_config.py`):
`AHRE_ENABLED=true`, `AHRE_CPU_DICTIONARY_THRESHOLD=70.0`, `AHRE_RAM_DICTIONARY_THRESHOLD=70.0`, `AHRE_CPU_AI_RECOVERY_THRESHOLD=60.0`, `AHRE_RAM_AI_RECOVERY_THRESHOLD=60.0`, `AHRE_RECOVERY_DURATION_SECONDS=10.0`, `AHRE_FALLBACK_ON_QUEUE_SATURATION=true`, `AHRE_FALLBACK_ON_EXTERNAL_LLM_OVERLOAD=true`, `AHRE_FALLBACK_FOR_ELIGIBLE_WAITING_REQUESTS=true`, `AHRE_FALLBACK_ON_MODEL_UNAVAILABLE=true`, `AHRE_DICTIONARY_MAX_CONCURRENCY=32`, `AHRE_CRITICAL_DICTIONARY_MAX_CONCURRENCY=8`.

---

## 22–23. Automated & Regression Test Results (`VERIFIED` Unless Marked `BLOCKED`/`SKIPPED`)
- **Suite A (`test_ahre_hybrid_engine.py` [32 tests] + `test_aqrm_phase11_acceptance.py` + `test_aqrm_adaptive_queue.py` + `test_csto_session_lifecycle.py` + `test_csto_phase6_8_security.py` + `test_digital_card_frontend_flows.py` + `test_30_distinct_templates_verification.py` + `test_dynamic_templates.py` + `test_two_tenant_e2e_workflow.py`):** **`128 passed, 0 failed` (`10.31s`)** (*VERIFIED*).
- **Suite B (`test_review_assistant.py` + `test_multi_tenant_auth.py` + `test_platform_admin_entitlements.py` + `test_hostile_security_scenarios.py` + `test_phase_a6_security_shield.py` + `test_multi_client_isolation.py` + `test_stage2c_qr_integration.py` + `test_phase_a4_customer_ai_generalization.py` + `test_phase_a5_validation_matrix.py`):** **`181 passed, 0 failed` (`21.54s`)** (*VERIFIED*).
- **Suite C (`test_owner_portal_standard.py` + `test_profile_and_document_apis.py` + `test_phase4_template_foundation.py` + `test_phase1_entitlement_enforcement.py` + `test_phase2e_runtime_sync.py` + `test_phase_a5s_security_hardening.py` + `test_product_transformation.py`):** **`80 passed, 1 skipped` (`test_backup_restore_symlink_rejection`, Windows privilege skip), `0 failed` (`24.39s`)** (*VERIFIED / POSIX SKIPPED*).
- **Combined Executed Test Totals:** **`389 passed, 1 skipped, 0 failed`**.
- **Frontend Production Builds:** `NastaGhar/frontend` (`137ms`) & `Digital_Card/frontend` (`109ms`) succeeded (*VERIFIED*).
- **Live Chrome Playwright Acceptance (`scratch/verify_ahre_browser_e2e.py` Scenarios 1–9):** **`9 / 9 passed, 0 failed` (`exit 0`)** (*VERIFIED*: `scenario_1_normal_ai_mode`, `scenario_2_cpu_73_dictionary`, `scenario_3_ram_75_dictionary`, `scenario_4_global_multi_tenant`, `scenario_5_negative_and_neutral_honest`, `scenario_6_queued_migrates_to_dictionary`, `scenario_7_recovery_restores_ai`, `scenario_8_expiry_in_dictionary_mode`, `scenario_9_product_b_and_hindi_dictionary`; screenshots captured: `ahre_scenario1_normal_ai.png`, `ahre_scenario2_cpu_73_dictionary.png`, `ahre_scenario4_global_multibiz.png`, `ahre_scenario5_negative_honest.png`, `ahre_scenario8_expired_tap_to_refresh.png`).
- **Blocked/Pending External Infrastructure Gates:** Linux CI Valkey SEC-04 tests (**BLOCKED** locally; no Docker/Valkey/WSL; push unauthorized), POSIX symlink test (**SKIPPED** on Windows), Physical Mobile Locked-Phone Test (`http://10.219.107.213:5173/b/test_cafe/review` **PENDING** manual check), and CPU-only Linux container memory RSS measurement (**IMPLEMENTED BUT UNVERIFIED** locally).

---

## 24–25. Product B, Product C & Template Preservation (`VERIFIED`)
- `git diff ca385f9..HEAD --stat -- Digital_Card/ backend/app/api/qr_routes.py backend/app/core/qr/ NastaGhar/frontend/src/templates/` returned **0 modified files**.

---

## 26–29. Controlled Performance Benchmark (`scratch/benchmark_ahre_staging.py`) (`VERIFIED` with Disclosed Methodology)
- **Methodology:** Single-process FastAPI `TestClient` with **real PyTorch models loaded (`real_torch_loaded=true`: RoBERTa + DistilBERT)** alongside **simulated `ResourceSnapshot` pressure inputs**.
- **Scenario A (Normal AI Mode, CPU=30%, RAM=40%):**
  - `c=10` (`30 reqs`): `30/30 200 OK` (`28.65 RPS`, `p50=314.98 ms`, `p95=521.15 ms`, `18` AI mode + `12` queue-saturation dictionary fallbacks).
  - `c=25` (`50 reqs`): `50/50 200 OK` (`27.70 RPS`, `p50=717.79 ms`, `p95=1266.91 ms`, `31` AI mode + `19` queue-saturation fallbacks).
- **Scenario B (Existing AQRM Queue Mode, CPU=84%, AHRE disabled, `c=25`, `30 reqs`):** `17/30 200 OK` + **`13` `503` rejections** (`24.58 RPS`, `local_nlp_calls=17`, `avoided_expensive_inferences=0`, `avg_queue_wait_ms=169.0 ms`).
- **Scenario C (AHRE Dictionary Mode, CPU=75%, RAM=74%):**
  - `c=10` (`50 reqs`): `50/50 200 OK`, `38.10 RPS`, **`local_nlp_calls=0`**, **`ai_queue_executed=0`**, **`avoided_expensive_inferences=50`**.
  - `c=25` (`100 reqs`): `100/100 200 OK`, `41.45 RPS`, `dict_service_avg_ms=0.16 ms`, **`local_nlp_calls=0`**, **`avoided_expensive_inferences=100`**.
  - `c=50` (`150 reqs`): `150/150 200 OK`, `39.64 RPS`, `0` ML calls, `avoided=150`.
  - `c=100` (`200 reqs`): `200/200 200 OK`, `42.63 RPS`, `0` ML calls, `avoided=200`.
  - `c=250` (`250 reqs`): `250/250 200 OK`, `41.42 RPS`, `dict_service_avg_ms=0.248 ms`, `0` ML calls, `avoided=250`.
  - `c=500` (`500 reqs`): `500/500 200 OK`, `45.22 RPS`, `0` ML calls, `avoided=500` (`2542.42 MB` combined RSS under 500 concurrent single-process TestClient threads + SQLite locks; SQLite analytics persistence dominates total HTTP wall latency at `c>=50`, while isolated dictionary generation service time stays **`< 1 ms` average**, well below the **`< 100 ms P95`** service-time target).
- **Scenario D (Multi-Tenant across 5 industries, `c=25`, `50 reqs`):** `50/50 200 OK`, `0` ML calls, `avoided=50`.
- **Scenario E (Recovery):** `82% -> DICTIONARY_MODE`, `45% (+2s) -> RECOVERY_MODE`, `45% (+12.5s) -> AI_MODE`.

---

## 30–35. Integrity, Limitations, Rollback, Deployment & Final Assessment (`VERIFIED` / `IMPLEMENTED BUT UNVERIFIED`)
- **30. Production DB SHA-256:** `Project_Files/Data/nasta-ghar/reviews.sqlite3` verified unchanged: **`4FE916F1CBD308844E753C7BEEFAE5D9A4ADA520C0CC7654C93CE2C0C094E744`**.
- **31. Git Commit Summary:** Preserved exclusively on `feat/product-a-ahre-adaptive-dictionary-fallback` (`main` untouched at `e5a57b6`; zero merges/pushes/deploys).
- **32. Remaining Limitations (1 GB RAM & Unexecuted Gates):**
  - AHRE avoids invoking loaded ML models above `70%` utilization, **but does NOT unload resident PyTorch models already loaded into memory (`1,452–1,724 MB` RSS on Windows)**. Therefore, AHRE alone does **not** make the co-located backend fit inside a `1 GB` server (preserve separate LMDO work; provision `>= 2.5–4 GB` RAM or external inference offload until Linux CPU-only container RSS is measured).
  - SQLite synchronous event logging serializes HTTP requests under extreme (`c>=100`) bursts even when dictionary generation itself takes `< 1 ms`.
- **33. Clean Rollback Procedure:** `git checkout feat/product-a-ahre-adaptive-dictionary-fallback && git revert --no-commit ca385f9..HEAD` (or set `AHRE_ENABLED=false` to restore pure CSTO + AQRM behavior immediately without code rollback), followed by `npm run build` and worker restart. Zero database schema changes needed.
- **34. Production Deployment Requirements:** Keep `WEB_CONCURRENCY=1` / `--workers 1`, keep `PRODUCT_A_CUSTOMER_SESSION_SECRET` isolated, run Linux CI Valkey + POSIX symlink verification + CPU-only Linux container RSS measurement + physical mobile locked-phone test prior to any production rollout.
- **35. Final Release-Readiness Assessment:** **`DEVELOPMENT COMPLETE WITH DOCUMENTED INFRASTRUCTURE GATES`** (Staging, automated suites, real-PyTorch benchmarks, and Chrome E2E verified; production deployment remains unauthorized).

---

## 36. AHRE Phase 13 — Final Acceptance, Separate-Process Benchmark, LMDO Readiness & Closure (`VERIFIED`)

### 36.1 Task 1 — Deterministic Validation Integrity Hardening
- Added explicit `nlp_validated: bool = True` to `ReviewGenerateResponse` and `ReviewValidateResponse` (`backend/app/schemas.py`).
- Dictionary responses now return **`validation_mode = "deterministic_dictionary"`**, **`sentiment_confidence = 0.0`**, and **`nlp_validated = False`** (`backend/app/core/dictionary/engine.py`, `backend/app/api/service.py`).
- Arbitrary customer-authored `user_note` or custom `selected_idea` inputs inside `DICTIONARY_MODE` explicitly emit a structural non-certification warning (`validation_mode="deterministic_dictionary", nlp_validated=False`) rather than false NLP endorsement; rating-vs-note mismatches preserve customer wording and emit explicit conflict warnings. Normal AI NLP validation (`/api/reviews/validate` and `AI_MODE` generate) preserves `validation_mode="nlp_fusion"` and `nlp_validated=True`.

### 36.2 Task 2 & Task 7 — Complete ML/LLM/Translation Bypass & Immediate >70% Switching
- Across all 10 active customer-facing industries (`restaurant`, `hotel`, `fitness`, `salon`, `retail`, `automotive`, `education`, `events`, `travel`, `unclassified`) and EN/HI/GU scripts, direct and migrated dictionary requests executed **`0`** local ML (`sentiment`/`sarcasm`) calls, **`0`** Cloud/external LLM calls, **`0`** AI queue admissions, and **`0`** outbound HTTP translation (`urllib.request.urlopen`) calls, while preserving CSTO `X-Customer-Session` auth, cross-tenant `403`, and layered `429` rate limits (`Project_Files/Tests/test_ahre_phase13_acceptance.py`).
- Boundaries verified: `69% -> AI_MODE`, `70% -> AI_MODE`, `70.01% -> DICTIONARY_MODE` without being blocked by AQRM's 5-second CPU sustained delay.

### 36.3 Task 3 — Atomic `migrate_eligible_waiting_ops()` Disconnect, Expiry & Lock-Freedom
- Added per-waiter cooperative disconnect tracking (`waiter_disconnects`, `are_all_waiters_disconnected()`) in `backend/app/core/inference/scheduler.py` and `backend/app/core/inference/resource_guard.py`.
- Verified under both **CPU > 70%** and **RAM > 70%**: waiting eligible operations migrate out of the waiting queue atomically; `fallback_fn()` executes outside `guard._lock`; already-running `OperationState.RUNNING` AI jobs remain accounted to completion without interruption or duplicate delivery; partially expired coalesced waiters still deliver to remaining valid consumers while all-expired or all-disconnected waiters execute **`0`** fallbacks.

### 36.4 Task 4 — Diff Audit on Existing Test Files (`ca385f9..82666da`)
- Audited exact diffs on `Project_Files/Tests/conftest.py`, `Project_Files/Tests/test_aqrm_adaptive_queue.py`, and `Project_Files/Tests/test_aqrm_phase11_acceptance.py`:
  - `test_aqrm_adaptive_queue.py` & `test_aqrm_phase11_acceptance.py`: **zero** assertion changes; only added `inference_guard.hybrid_controller.reset_for_tests()` in setup/teardown fixtures.
  - `conftest.py`: added `inference_guard.start()` + `hybrid_controller.reset_for_tests()` strictly to avoid cross-test pollution after prior `with TestClient(app):` shutdown tests set `_shutting_down = True` (production `backend/app/main.py` calls `inference_guard.start()` explicitly at boot). Zero production initialization defects concealed.

### 36.5 Task 5 — Lazy Initialization vs Startup Priming Measurements (LMDO Readiness Baseline)
Measured on Windows Python 3.12 with real PyTorch & Hugging Face transformer weights (`scratch/measure_ahre_phase13_lifecycle.py`; full LMDO module intentionally NOT built in Phase 13):
- **Actual FastAPI `startup_event` `prime()` Behavior (`backend/app/main.py:394-406`):** Currently spawns a background thread on boot that eagerly loads Sarcasm (`12.67 s`) + Sentiment (`3.09 s`) models (`torch_loaded = True`, **`1402.2 MB` RSS**).
- **6-Stage Lazy-Import Probe (when `startup_event` `prime()` is withheld):**
  1. **Boot without inference:** **`65.72 MB` RSS**, `torch` not imported (`False`), `sentiment_loaded = False`, `sarcasm_loaded = False`.
  2. **Dictionary request before ML load:** `HTTP 200`, `mode = "dictionary"`, `97.51 ms` cold route latency, **`68.87 MB` RSS**, `torch` still not imported (`False`).
  3. **First cold AI lazy load:** `12.67s + 3.09s` cold weight initialization inside `run_guarded` exceeded AQRM's `8.0s` execution deadline (`HTTP 503 QUEUE_WAIT_TIMEOUT`, `8013.94 ms`), loading **`1081.27 MB` RSS** (`sentiment_loaded = True`, `sarcasm_loaded = True`, identical singleton IDs across aliases).
  4. **Immediate retry while cold slot unwound (`21.47 ms` later):** `HTTP 503 INFERENCE_OVERLOADED` (`1144.0 MB` RSS).
  5. **Dictionary request post-load:** `HTTP 200`, `mode = "dictionary"`, `37.08 ms`, **`1291.83 MB` RSS**, models remain resident with identical singletons (no premature unloading).
  6. **Repeated AI <-> Dictionary switching (5 cycles):** Settled cleanly into alternating `ai` / `dictionary` (`HTTP 200`), **`1408.53 MB` RSS**, identical singleton identities.
- **Architectural Implication for Next Module (LMDO):** Deferring `startup_event` `prime()` cuts idle boot RAM from **`~1402 MB` -> `~66–69 MB`**, but LMDO must also handle the ~`15.8s` cold weight-loading latency cleanly outside AQRM's `8.0s` per-request timeout and add explicit memory lifecycle controls.

### 36.6 Task 6 — Separate-Process Real-Model Staging Benchmark (`scratch/benchmark_ahre_phase13_separate_procs.py`)
Retains the earlier single-process `TestClient` 500-thread run (`Section 26–29`, mocked/co-located thread limits disclosed) and adds a **separate-process** benchmark (Process 1: isolated `uvicorn` server with real PyTorch models; Process 2: independent load generator over localhost TCP; `n = 25` distinct customer payloads per burst, `concurrency = 15`, post-startup-prime):

| Case | Mode / Config | Success Rate (`200`) | HTTP `P50 / P95 / P99` | Dict Service `P50 / P95 / Max` | Local ML Calls | Ext LLM Calls | Queue Admissions / Timeouts | Backend RSS (`MB`) | Load-Gen RSS (`MB`) | Backend CPU% |
|---|---|---|---|---|---|---|---|---|---|---|
| `AQRM_only_CPU74_ELEVATED` | `AHRE=false`, `CPU=74%` (`ELEVATED`, conc=`1`) | `44.0%` (`11/25`, `14` `503`) | `232.83 / 506.21 / 571.31 ms` | N/A | **`22`** | `0` | `10` queued / `0` timeouts | `1440.86` | `26.86` | `1318.4%` (multi-core) |
| `AQRM_only_CPU84_QUEUE` | `AHRE=false`, sustained `CPU=84%` (`QUEUE_MODE`, conc=`0`) | `0.0%` (`0/25`, `25` `503`) | `233.21 / 8101.38 / 8131.55 ms` | N/A | `0` | `0` | `4` queued / **`4` timeouts** | `1419.83` | `27.04` | `3.6%` |
| `AHRE_CPU74_RAM55` | `AHRE=true`, `CPU=74%, RAM=55%` (`DICTIONARY_MODE`) | **`100.0%` (`25/25`)** | `296.38 / 455.88 / 462.94 ms` | **`0.096 / 0.169 / 1.648 ms`** | **`0`** | **`0`** | **`0` / `0`** (`25` avoided) | `1425.89` | `27.11` | `59.5%` |
| `AHRE_CPU84_RAM74` | `AHRE=true`, `CPU=84%, RAM=74%` (`DICTIONARY_MODE`) | **`100.0%` (`25/25`)** | `346.84 / 458.81 / 490.68 ms` | **`0.082 / 0.193 / 3.658 ms`** | **`0`** | **`0`** | **`0` / `0`** (`25` avoided) | `1426.80` | `27.14` | `88.6%` |

*(Note: Backend RSS stays ~`1420–1441 MB` in this benchmark because unmodified `main.py` runs `startup_event` `prime()` at boot; dictionary service execution `P95 <= 0.193 ms` satisfies the `< 100 ms` service target while end-to-end localhost HTTP `P95` stays `456–459 ms` under `c=15`.)*

### 36.7 Tasks 8, 9 & 10 — Post-Edit Verification, Frontend Hardening & Closure Boundaries
- **Frontend UI Hardening (`CustomerReview.jsx`):** Added explicit `setShowQueueWaitBanner(false)` on fast `res.ok` completion in both `fetchAiIdeas` and `handleMakeNatural`, and rendered dismissible `draftWarnings[0]` notices inside the `TemplateRenderer` fixed overlay alongside legacy canvas views without touching `NastaGhar/frontend/src/templates/**`.
- **Post-Final-Edit Regression Results (`pytest`):**
  - **Core Compatibility + Phase 13 Acceptance Suite (`task-10971`):** **`250 passed, 1 skipped`** (`test_backup_restore_symlink_rejection` Windows symlink privilege skip), **`0 failed`** in `34.11s` (includes all `7` Phase 13 tests, `32` AHRE engine tests, AQRM, CSTO, 30 templates, Product A+B isolation, auth, hostile security, owner portal, backup/restore).
  - **Full Repository Test Sweep (`Project_Files/Tests`, `task-10914`, 937 items):** **`901 passed, 5 skipped`**, with `31` pre-existing environment/OS failures outside AHRE/AQRM/CSTO (`25` Linux CI Valkey-required SEC-04 tests, `1` Windows case-insensitive `test_backend_alias_never_creates_duplicate_singletons`, `1` unisolated Windows relative-symlink guard test, and `4` pre-existing Windows `[WinError 32]` SQLite temp-backup file-lock cleanup tests in `test_phase_a5_migration` & `test_template_initialization_safety`).
- **Post-Final-Edit Production Builds & Live Chrome Verification:**
  - `NastaGhar/frontend` (`vite build`, `292ms`) and `Digital_Card/frontend` (`vite build`, `255ms`) both succeeded (`exit 0`).
  - Live Chrome Playwright E2E (`verify_ahre_browser_e2e.py`): **`9 / 9` passed**.
  - Phase 13 Chrome Acceptance (`verify_ahre_phase13_chrome.py`): **`7 / 7` passed** (verified `nlp_validated === false`, `validation_mode === "deterministic_dictionary"`, `sentiment_confidence === 0.0`, rating-conflict warning presence, zero stuck `.vt-aqrm-status-banner` on fast dictionary response, CSTO `"Tap to refresh"` on 240s expiry, Product B `/b/default_business/card` intact).
- **Preservation & Telemetry Audit:**
  - `GET /api/platform/security-shield/aqrm/metrics`: strictly platform-admin gated with zero raw notes, PII, or tokens.
  - `git diff --stat ca385f9 -- Digital_Card backend/app/api/qr_routes.py backend/app/core/qr NastaGhar/frontend/src/templates`: **`0` modified files**.
  - Production database `Project_Files/Data/nasta-ghar/reviews.sqlite3` SHA-256 unchanged: **`4FE916F1CBD308844E753C7BEEFAE5D9A4ADA520C0CC7654C93CE2C0C094E744`**.
- **Retained External Infrastructure Gates:**
  1. Linux CI Valkey SEC-04 verification (`BLOCKED` locally; no Docker/Valkey/WSL; push unauthorized).
  2. POSIX symlink security test (`SKIPPED` on Windows; must run on POSIX Linux CI).
  3. Physical mobile locked-phone test (`PENDING` user test against active LAN Product A URL — `http://192.168.1.5:5173/b/test_cafe/review` after host IP lease change / previously `http://10.219.107.213:5173/b/test_cafe/review`).
  4. CPU-only Linux container memory RSS benchmark (`IMPLEMENTED BUT UNVERIFIED` on target Linux VM).
- **LMDO Next-Module Baseline:** Preserved clean on `feat/product-a-ahre-adaptive-dictionary-fallback`; `main` remains untouched at `e5a57b6`.
