# AQRM Final Release Gate Report
**Product A — Adaptive Queue & Resource Management (AQRM)**  
**Feature Branch:** `feat/product-a-aqrm-adaptive-queue`  
**Verified Baseline:** `e5a57b6` (`main`, merged CSTO `feat/product-a-csto-session-security` @ `b63662e`)  
**Accepted Phase 11 Commit:** `abd6d10` (prior baseline implementation `fba30e0`)  
**Report Date:** 2026-12-02  
**Release-Readiness Verdict:** **DEVELOPMENT COMPLETE WITH DOCUMENTED INFRASTRUCTURE GATES** *(Phase 11 accepted on `feat/product-a-aqrm-adaptive-queue`; staging & Chrome verified; not merged, pushed, or deployed; pending Linux CI Valkey tests + POSIX symlink check + CPU-only Linux memory benchmark + physical mobile locked-phone test)*

---

## 1. Executive Summary
AQRM extends the completed Product A CSTO session and security architecture with centralized CPU/RAM/cgroup monitoring, a hysteresis-stabilized 6-state adaptive pressure controller, a single authoritative tenant-fair bounded scheduler integrated into `InferenceResourceGuard`, single logical request admission for multi-stage review generation (`generate_review()`), cooperative client-disconnect cancellation, live session-expiry enforcement across waiting queues, and non-intrusive localized frontend queue/overload messaging across all 30 Product A review templates.

All Product B (`Digital_Card/**`), Product C (`qr_routes.py`, `core/qr/**`), dynamic template designs, QR codes, admin/owner dashboards, and production database records (`reviews.sqlite3`) remain untouched.

---

## 2. Verified Git Baseline & Repository Status
- **Baseline:** `e5a57b6` (`Merge branch 'feat/product-a-csto-session-security'`, incorporating `b63662e`).
- **AQRM Branch:** `feat/product-a-aqrm-adaptive-queue`.
- **Merged / Pushed / Deployed:** **NO** (`main` untouched at `e5a57b6`; zero remote pushes or production deployments).

---

## 3. Final Architecture Diagram
```mermaid
flowchart TD
    A[Customer scans QR] --> B[Public /config & /session outside queue]
    B --> C[Customer requests AI operation]
    C --> D[CSTO require_customer_session + 240s expiry check]
    D --> E[BoundedLayeredRateLimiter + tenant match 403]
    E --> F[ResourceMonitor + AdaptivePressureController]
    F --> G{Critical / Headroom Unsafe?}
    G -->|Yes| H[HTTP 503 RESOURCE_PRESSURE_CRITICAL]
    G -->|No| I{CPU/RAM < 80% & Capacity Available?}
    I -->|Yes| J[Dispatch to ThreadPoolExecutor Slot]
    I -->|No| K[TenantFairQueue FIFO per tenant / RR across tenants]
    K --> L{Queue Full / Session Cap=1 / Tenant Cap=4?}
    L -->|Yes| M[HTTP 503 QUEUE_CAPACITY_REACHED / INFERENCE_OVERLOADED]
    L -->|No| N[Wait for Capacity + Watch Session Expiry & Disconnect]
    N --> O{Session Expired / Timed Out / Disconnected?}
    O -->|Expired| P[EXPIRED -> HTTP 401 CUSTOMER_SESSION_EXPIRED, 0 Inference]
    O -->|Timeout/Abort| Q[CANCELLED/TIMED_OUT -> HTTP 503, 0 Inference]
    O -->|Valid & Ready| J
    J --> R[Local PyTorch Validation / Bounded External LLM Semaphore]
    R --> S[COMPLETED / Terminal Cleanup & Prompt Release]
```

---

## 4. Centralized Resource Monitoring (`backend/app/core/inference/resource_monitor.py`)
- **Single Background Daemon:** `ResourceMonitor` (`aqrm-resource-monitor` thread, started idempotently on FastAPI startup and stopped cleanly on shutdown; zero per-customer threads or browser polling).
- **Metrics Sampled:**
  - Host CPU utilization smoothed over a rolling `5s` window (`AQRM_CPU_SMOOTHING_WINDOW_SECONDS=5`), sampled every `1s` (`AQRM_RESOURCE_SAMPLE_INTERVAL_SECONDS=1`).
  - Host RAM % and available MB (`psutil.virtual_memory().available`).
  - Process RSS MB (`psutil.Process(os.getpid()).memory_info().rss`).
  - **Linux Container Cgroup v1 & v2 Support (`CgroupReader`):** Reads `memory.current`/`memory.max`/`memory.stat` (`inactive_file`, `slab_reclaimable`) & `cpu.max`/`cpu.stat` (`usage_usec`) for cgroup v2, and `memory.usage_in_bytes`/`memory.limit_in_bytes`/`memory.stat` (`total_inactive_file`) & `cpu.cfs_quota_us`/`cpu.cfs_period_us`/`cpuacct.usage` for cgroup v1, applying `effective_cpu_percent` and `effective_ram_percent` against container limits rather than only host totals.
- **Degraded / Stale Fallback:** Never reports `0%` when `psutil` fails or cached samples exceed `AQRM_METRIC_STALENESS_SECONDS` (`5.0s`); degrades to `monitoring_healthy=False, is_stale=True` with conservative `65%` floor (`ELEVATED` concurrency cap).

---

## 5. CPU & RAM Threshold Configuration (`backend/app/core/inference/aqrm_config.py`)
| Setting | Default | Purpose |
|---|---|---|
| `AQRM_ENABLED` | `true` | Enable adaptive controller & queue (CSTO hard bounds remain active even if `false`) |
| `AQRM_ELEVATED_THRESHOLD` | `60.0` | Cap concurrency at `elevated_concurrency` (1) |
| `AQRM_CPU_QUEUE_THRESHOLD` | `80.0` | Activate `QUEUE_MODE` after `5s` sustained CPU pressure |
| `AQRM_RAM_QUEUE_THRESHOLD` | `80.0` | Activate `QUEUE_MODE` immediately on RAM pressure |
| `AQRM_RECOVERY_THRESHOLD` | `70.0` | Begin `RECOVERY` only when both CPU & RAM drop below 70% |
| `AQRM_HIGH_PRESSURE_THRESHOLD` | `90.0` | Pause new inference dispatches immediately |
| `AQRM_CRITICAL_THRESHOLD` | `95.0` | Reject new expensive admissions (`RESOURCE_PRESSURE_CRITICAL`) |
| `AQRM_MIN_AVAILABLE_MB` | `256.0` | Low-memory headroom trigger (`HIGH_PRESSURE`) |
| `AQRM_CRITICAL_AVAILABLE_MB` | `128.0` | Critical memory headroom rejection (`CRITICAL`) |
| `AQRM_NORMAL_CONCURRENCY` / `MAX` / `ELEVATED` | `2` / `4` / `1` | Bounded concurrency ladder inside single worker |
| `AQRM_MAX_QUEUE_DEPTH` / `TENANT` / `SESSION` | `16` / `4` / `1` | Total, per-tenant, and per-session pending limits |

Contradictory settings (e.g., `recovery >= cpu_queue`, `normal > max`, `max_tenant > max_queue`) raise `RuntimeError` during `validate_environment_config()`.

---

## 6. Pressure State Machine (`backend/app/core/inference/pressure_controller.py`)
- **States:** `NORMAL`, `ELEVATED`, `QUEUE_MODE`, `HIGH_PRESSURE`, `CRITICAL`, `RECOVERY`.
- **Independent Evaluation:** CPU and RAM are never averaged; crossing threshold in either triggers protection.
- **Hysteresis:**
  - CPU `>= 80%` caps concurrency (`ELEVATED`) during the `5s` observation window and enters `QUEUE_MODE` at `>= 5s`.
  - RAM `>= 80%` or `available_ram_mb < min_available_mb` enters `QUEUE_MODE`/`HIGH_PRESSURE` immediately.
  - Dips in the `70%–79.9%` band maintain queue protection without oscillating back to `NORMAL`.
  - Below `70%` enters `RECOVERY` (`elevated_concurrency=1`, staggered 1-by-1 dispatch) for `10s` before restoring `NORMAL` (`normal_concurrency=2`).

---

## 7. Queue Scheduling Algorithm & Lifecycle (`backend/app/core/inference/scheduler.py`)
- **States (`OperationState`):** `RECEIVED`, `VALIDATED`, `QUEUED`, `RUNNING`, `COMPLETED`, `FAILED`, `CANCELLED`, `EXPIRED`, `TIMED_OUT`, `REJECTED`.
- **Single Queue Architecture:** `ThreadPoolExecutor` only receives work explicitly dispatched by `InferenceResourceGuard._dispatch_ready_work()` (eliminating hidden double buffering).
- **Bounded Memory & Privacy:** `InferenceOperationRecord` stores operation ID, canonical tenant/business ID, session `jti`, timestamps, state, and `dedup_key` (no raw session tokens or sensitive review text retained after completion; swept terminal records are immediately dereferenced).

---

## 8. Tenant Fairness Implementation
- `TenantFairQueue` (`scheduler.py:92-238`) enforces FIFO within each canonical `tenant_id` (`OrderedDict[str, Deque]`) and round-robin (`_rr_order`) across competing tenants, capped at `max_tenant_queue_depth=4` per tenant, `max_session_pending=1` per `jti`, and `max_total_depth=16` globally.
- Owner/admin inference endpoints (`/api/predict`, `/api/debug`) share the bounded scheduler under canonical `"__owner_admin__"` so neither customer spikes nor owner batch predictions can starve the other.

---

## 9. Logical Review-Generation Admission Design (`backend/app/api/service.py`, `backend/app/api/validator.py`)
- Resolved the CSTO multi-acquisition risk (`generate_review()` calling `run_guarded()` up to 4 times):
  - Added `ReviewValidator.validate_direct()` (`validator.py:51-76`) sharing the short-TTL dedup cache without re-entering `run_guarded()`.
  - `ReviewService.generate_review()` (`service.py:415-580`) computes ONE shared `overall_deadline` (`min(execution_timeout, session_remaining)`), admits ONCE (`operation_type="generate"`), runs internal retries (`max_attempts=2`) against that single deadline, and isolates `CloudLLMProvider` HTTPS calls onto `run_external_llm_call` (`AQRM_EXTERNAL_LLM_MAX_CONCURRENCY=8`) so CPU PyTorch worker slots are never held idle waiting on external network I/O.

---

## 10. Inference Resource-Guard & Event-Loop Isolation (`backend/app/core/inference/resource_guard.py`, `backend/app/api/routes.py`)
- All heavy customer FastAPI `async def` routes (`/api/reviews/ideas`, `/api/reviews/generate`, `/api/reviews/validate`) execute via `_run_inference_off_loop()` (`anyio.to_thread.run_sync` + `0.15s` `request.is_disconnected()` watcher), preventing Uvicorn's asyncio loop from blocking lightweight traffic during inference queue saturation.
- Timed-out running workers retain their `_active_workers` slot until underlying computation finishes; queued stale/expired requests never invoke `fn()`.

---

## 11. Session Expiration & Cancellation Integration
- `CustomerSessionContext` (`session_expires_at` / `session_id`) is validated by `require_customer_session` **before** queue admission, continuously monitored during queue waiting, swept proactively before dispatch, and re-verified inside `_worker()` immediately prior to executing `fn()`.
- Expired waiting ops transition to `EXPIRED` and return HTTP `401 CUSTOMER_SESSION_EXPIRED` (zero inference executed, zero auto-renewal).
- Disconnected clients decrement `op.active_waiters` cooperatively; coalesced shared computations (`_inflight_by_dedup`) stay alive if another authorized customer waiter remains active.

---

## 12. API Security & Observability Verification
- Unauthorized, expired, tampered, cross-tenant (`403`), and rate-limited (`429`) requests fail **before** AQRM queue admission.
- Internal observability is strictly isolated behind `require_platform_admin` at `GET /api/platform/security-shield/aqrm/metrics` (`security_routes.py:264-269`); public `503` responses return machine-readable codes (`INFERENCE_OVERLOADED`, `QUEUE_CAPACITY_REACHED`, `QUEUE_WAIT_TIMEOUT`, `RESOURCE_PRESSURE_CRITICAL`) and `Retry-After` headers without exposing CPU%, RAM%, or other tenants' metadata.

---

## 13. Frontend Queue & Overload UX (`NastaGhar/frontend/src/components/CustomerReview.jsx`)
- Added localized EN/HI/GU strings (`preparingQueue`: `"Preparing your review... This may take a moment."`; `overloadMsg`: `"We're receiving more requests than usual. Please try again."`).
- Preserved all 30 dynamic templates (`NastaGhar/frontend/src/templates/**` diff = 0), legacy canvas styling, CSTO `240s` deadline, and exact `"Tap to refresh"` expiry screen (which clears loading/overload banners immediately on expiry). Duplicate clicks are prevented (`disabled={isRegenerating || loadingIdeas}`), with manual retry only (zero auto-retry storms).

---

## 14. Files Created & Modified
- **Created:**
  - `backend/app/core/inference/aqrm_config.py`
  - `backend/app/core/inference/resource_monitor.py`
  - `backend/app/core/inference/pressure_controller.py`
  - `backend/app/core/inference/scheduler.py`
  - `Project_Files/Tests/test_aqrm_adaptive_queue.py`
  - `AQRM_FINAL_RELEASE_GATE_REPORT.md`
- **Modified:**
  - `requirements.txt` (added `psutil>=5.9.0,<7.0.0`)
  - `backend/app/core/inference/__init__.py`
  - `backend/app/core/inference/resource_guard.py`
  - `backend/app/api/validator.py`
  - `backend/app/api/service.py`
  - `backend/app/api/routes.py`
  - `backend/app/api/security_routes.py`
  - `backend/app/main.py`
  - `NastaGhar/frontend/src/components/CustomerReview.jsx`

---

## 15. Verification & Regression Results (`VERIFIED` Unless Marked Otherwise)
- **AQRM + Core Regression Suite (`test_aqrm_adaptive_queue.py`, `test_csto_session_lifecycle.py`, `test_csto_phase6_8_security.py`, `test_digital_card_frontend_flows.py`, `test_30_distinct_templates_verification.py`, `test_dynamic_templates.py`, `test_two_tenant_e2e_workflow.py`):** **83 passed, 0 failed** (*VERIFIED*).
- **Review Assistant, Auth, Admin, Security Shield & Product C Suite (`test_review_assistant.py`, `test_multi_tenant_auth.py`, `test_platform_admin_entitlements.py`, `test_hostile_security_scenarios.py`, `test_phase_a6_security_shield.py`, `test_multi_client_isolation.py`, `test_stage2c_qr_integration.py`):** **117 passed, 0 failed** (*VERIFIED*).
- **Frontend Production Builds:** `NastaGhar/frontend` (`84 modules`, `exit 0`) & `Digital_Card/frontend` (`22 modules`, `exit 0`) (*VERIFIED*).
- **Headless Chrome Browser E2E (`scratch/verify_aqrm_browser_e2e.py` Scenarios A–G):** **8 / 8 checks passed (`exit 0`)** (*VERIFIED*):
  - `scenario_a_normal_operation`, `scenario_b_queue_activated_lightweight_responsive`, `scenario_c_auto_recovery_dispatched`, `scenario_d_multi_tenant_fairness`, `scenario_f_overload_banner_and_manual_retry`, `scenario_f_manual_retry_recovers`, `scenario_e_expiry_overrides_queue_and_reloads`, `scenario_g_product_b_intact`.
- **Preservation Verification (`e5a57b6..HEAD`):**
  - `Digital_Card/**`: **0 files modified** (*VERIFIED*).
  - Product C (`backend/app/api/qr_routes.py`, `backend/app/core/qr/**`): **0 files modified** (*VERIFIED*).
  - Dynamic Templates (`NastaGhar/frontend/src/templates/**`): **0 files modified** (*VERIFIED*).
  - Production DB (`Project_Files/Data/nasta-ghar/reviews.sqlite3`) SHA-256: **`4FE916F1CBD308844E753C7BEEFAE5D9A4ADA520C0CC7654C93CE2C0C094E744`** (unchanged) (*VERIFIED*).
- **Blocked / Pending External Checks:**
  - Linux CI Valkey SEC-04 & POSIX symlink test: **BLOCKED locally** (Windows host without Docker/Valkey/WSL; remote push disabled until explicit authorization).
  - Physical mobile locked-phone test (`http://192.168.1.5:5173/b/test_cafe/review`): **PENDING** owner test result.
  - CPU-only Linux container RAM measurement: **IMPLEMENTED BUT UNVERIFIED** locally (`ubuntu-latest` / container benchmark outstanding).

---

## 16. Controlled Performance Benchmark Comparison (`scratch/benchmark_aqrm_staging.py`)
**Host Environment:** `Windows-11-10.0.26200-SP0` (`AMD64`, `20` logical CPUs, `24,299.87 MB` total RAM, `8,262.60 MB` available at start, Python `3.12.7`, `1` worker).

### Track A — Real PyTorch DistilBERT + RoBERTa In-Process Benchmark (`NO MockLoader`)
Models loaded cleanly (`1,398.61 MB` RSS after model warm load, `1,457.78 MB` final RSS):

| Workload | Baseline CSTO (`concurrency=4`, AQRM off) | CSTO + AQRM (`normal=2, max=4`, low pressure) |
|---|---|---|
| `c=1` (`3 reqs`) | `21.14 RPS`, `p50=47.54ms`, `p95=50.38ms`, `0 err`, `peak=1403.88 MB` | `18.33 RPS`, `p50=53.27ms`, `p95=57.69ms`, `0 err`, `peak=1435.63 MB` |
| `c=2` (`6 reqs`) | `27.83 RPS`, `p50=66.30ms`, `p95=80.56ms`, `0 err`, `peak=1413.97 MB` | `30.05 RPS`, `p50=63.91ms`, `p95=69.29ms`, `0 err`, `peak=1444.59 MB` |
| `c=4` (`12 reqs`) | `32.84 RPS`, `p50=110.86ms`, `p95=137.63ms`, `0 err`, `peak=1433.07 MB` | `29.40 RPS`, `p50=128.98ms`, `p95=138.60ms`, `0 err`, `peak=1446.34 MB` |
| **84% CPU Overload -> 45% Recovery** | N/A (executes immediately into CPU pressure) | **`queued=4` during `84%` pressure, auto-dispatched `4/4` on recovery (`avg_queue_wait=550.5ms`, `avg_inf=55.0ms`, `0 err`)** |

### Track B — Live Staging HTTP Server Concurrency (`127.0.0.1:8000`, `MockLoader`, Controlled Delay)
- **Lightweight `/api/public/businesses/test_cafe/config`:**
  - `c=10`: `10/10 200` (`338.99 RPS`, `p50=11.71ms`) | `c=25`: `25/25 200` (`331.28 RPS`, `p50=29.21ms`) | `c=50`: `50/50 200` (`283.34 RPS`, `p50=78.30ms`) | `c=100`: `35x 200, 65x 429` (IP 120/min limit enforced cleanly) | `c=250`: `250x 429` (`1160.0 RPS`).
- **AI Validation `/api/reviews/validate` (`0.15s` simulated inference across `test_cafe` & `default_business`):**
  - `c=10`: `9x 200, 1x 503` (`12.9 RPS`, `p50=323.64ms`) | `c=25`: `19x 200, 6x 503` (`32.34 RPS`, `p50=22.75ms`, `9` cache hits) | `c=50`: `25/25` bootstrapped (`25` session `429`), `25/25 200` (`52.97 RPS`, `p50=28.17ms`, `avg_wait=334.35ms`).
- **Lightweight `/healthz` During Saturated 85% AI Queue (`0.5s` slow inference burst):** `10/10 HTTP 200`, **`p50=2.12ms`, `max=24.15ms`** (asyncio event loop unaffected).

---

## 17. Low-Memory Sizing, Risks & Rollback Procedure
- **Memory Reality:** Both real RoBERTa/DistilBERT models consume **~`1,398.6 MB` RSS** idle and **~`1,457.8 MB` RSS** under test concurrency on Windows. **Do NOT deploy the complete AI backend co-located onto a 1 GB Oracle Cloud server**; provisioning requires `>= 2.5–4 GB` RAM (or external inference offload) plus Linux CPU-only container RSS benchmarking.
- **Process-Local Queue Scope:** In-process queue is not shared across multiple containers and is non-durable across worker restarts (acceptable for short 8s interactive review requests). Single-worker enforcement (`WEB_CONCURRENCY=1` / `--workers 1`) remains active.
- **Clean Rollback Procedure:** `git checkout feat/product-a-aqrm-adaptive-queue && git revert --no-commit e5a57b6..HEAD` (restoring exact CSTO `e5a57b6` baseline cleanly without DB migration rollback), followed by frontend rebuild + service restart.

---

## 18. AQRM Phase 11 — Final Acceptance & Module Closure

### 18.1 Phase 11 Hardening Summary (`backend/app/core/inference/` & `backend/app/api/service.py`)
1. **Deadline vs Sustained Pressure & Recovery Compatibility (Task 1):** Verified `request_timeout_seconds = 8.0s`, `cpu_high_sustained_seconds = 5.0s`, and `recovery_stable_seconds = 10.0s`. During `RECOVERY` (`< 70%` CPU & `< 75%` RAM), bounded `effective_concurrency = 1` dispatch allows queued requests to execute safely before their `8.0s` deadline rather than holding them blocked for the full `10.0s` stabilization window.
2. **Independent CPU vs RAM Sensor Failure Isolation (Task 2):** Split CPU and RAM sampling into independent `try/except` blocks in `resource_monitor.py` (`cpu_metrics_available`, `ram_metrics_available`), added corrupt cgroup value rejection (negative/`NaN`/usage > `2x` limit), and removed the unsafe fallback that reported healthy RAM on failure (`available_ram_mb = -1.0`). In `pressure_controller.py`, unknown/missing/stale RAM fails closed (`PressureState.CRITICAL`, `effective_concurrency = 0`, `reject_critical = True`, `reason="memory_safety_unknown_fail_closed"`), while CPU-only failure with verified healthy RAM degrades conservatively to `PressureState.ELEVATED` (`effective_concurrency = 1`). `set_simulated_snapshot(None)` refreshes a live snapshot synchronously.
3. **Exact Threshold Boundary Verification & Bounded Recovery Observation (Task 3):** Verified exact `79%`, `80%`, `81%`, `90%`, `95%` boundaries independently for CPU and RAM in `test_task3_exact_ram_threshold_boundaries_independent_of_cpu` and `test_task3_cpu_boundaries_and_observation_period_caps_unsafe_concurrency` (`Project_Files/Tests/test_aqrm_phase11_acceptance.py`), plus hysteresis/recovery transitions in `test_aqrm_pressure_controller_cpu_ram_and_hysteresis` (`Project_Files/Tests/test_aqrm_adaptive_queue.py`), confirming bounded dispatch (`concurrency = 1`) during the `RECOVERY` observation window.
4. **External Cloud LLM Queue Bound & Per-Session Isolation (Task 4):** Added `external_llm_max_queue_depth = 16` (`AQRM_EXTERNAL_LLM_MAX_QUEUE_DEPTH`) alongside `external_llm_max_concurrency = 8` in `aqrm_config.py`, and replaced the raw `BoundedSemaphore` in `resource_guard.py` `run_external_llm_call()` with condition-bounded active/queued tracking (`_active_external_llm`, `_queued_external_llm`, `_external_llm_overloads`, `_external_llm_timeouts`), per-session pending limit enforcement, disconnect/expiry polling, and telemetry counters passed from `service.py` (`session_jti`, `is_disconnected`). Verified by `test_task4_external_llm_bounded_concurrency_and_pending_capacity`.
5. **Coalescing Anti-Bypass & Independent Expiry / Disconnect Isolation (Tasks 5–6):** Moved `can_admit_session(session_jti)` BEFORE single-flight coalescing so a single customer session cannot bypass `max_session_pending = 1`. Added per-waiter `waiter_expiries` (`register_waiter()`, `remove_waiter()`, `is_session_expired()`) and kept `op.deadline_monotonic` independent so an expired or disconnected first customer never cancels a coalesced operation required by a second valid customer; if all waiters expire before execution, zero inference executes (`test_task5_6_same_session_cannot_bypass_via_coalescing_and_cross_session_expiry_isolated`, `test_task6_all_consumers_expire_executes_zero_inference`).
6. **Clean Async Disconnect Watcher Cancellation (Task 7):** Verified `_run_inference_off_loop` cancels and cleans up its disconnect watcher task with zero leaked `asyncio` tasks (`test_task7_disconnect_watcher_stops_cleanly_without_task_leak`).
7. **Admin Telemetry Endpoint Security (Task 8):** Verified `GET /api/platform/security-shield/aqrm/metrics` rejects anonymous (`401`), customer tokens (`401`), and regular tenant owners (`403`), permitting only authenticated platform admins (`200`) with sanitized operational metrics (`test_task8_aqrm_metrics_rejects_anon_customer_and_ordinary_owner_allows_platform_admin` in `test_aqrm_phase11_acceptance.py` and `test_aqrm_metrics_endpoint_restricted_and_lightweight_routes_unblocked` in `test_aqrm_adaptive_queue.py`).

### 18.2 Phase 11 Verification & Benchmark Results
- **Combined Reported Automated Test Passes (`213 total passed, 0 failed`):**
  - **AQRM Phase 11 & Core Compatibility Suite (`96 passed, 0 failed` in `14.96s`):** Executed `pytest` across `test_aqrm_phase11_acceptance.py` (`13` test items), `test_aqrm_adaptive_queue.py`, `test_csto_session_lifecycle.py`, `test_csto_phase6_8_security.py`, `test_digital_card_frontend_flows.py`, `test_30_distinct_templates_verification.py`, `test_dynamic_templates.py`, and `test_two_tenant_e2e_workflow.py`.
  - **Platform, Auth, Shield & QR Regression Suite (`117 passed, 0 failed` in `29.29s`):** Executed `pytest` across `test_review_assistant.py`, `test_multi_tenant_auth.py`, `test_platform_admin_entitlements.py`, `test_hostile_security_scenarios.py`, `test_phase_a6_security_shield.py`, `test_multi_client_isolation.py`, and `test_stage2c_qr_integration.py`.
- **Frontend Production Builds:** `NastaGhar/frontend` (`vite build` in `336ms`) and `Digital_Card/frontend` (`vite build` in `259ms`) succeeded cleanly after all changes.
- **Chrome Browser E2E Acceptance (`10 / 10 passed, 0 failed`):** Verified live staging across normal flow, queue activation (`HTTP 503`/`202` queued banner), auto-recovery dispatch, multi-tenant fairness, overload banner + manual retry without retry storm, manual retry recovery, CSTO `240s` expiry overriding queue banner with `"Tap to refresh"`, Product B (`Digital_Card`) intact, and localized Hindi (`hi-IN`) & Gujarati (`gu-IN`) queue/overload UI.
- **Real-Model Reproducibility & Sustained Overload Benchmark (PyTorch DistilBERT/RoBERTa + live `/healthz`):**
  - **3-Trial Reproducibility (`c=2`, local CPU):** CSTO average throughput **`31.24 RPS`** (`[33.25, 27.65, 32.82]`, `p50 = [59.82, 64.86, 57.54] ms`) vs AQRM average throughput **`~30.59 RPS`** (`[32.30, 31.67, 27.79]`, exact mean `30.587 RPS`, `p50 = [59.09, 60.30, 64.47] ms`). AQRM **does NOT improve raw inference throughput** and **does NOT guarantee successful processing of every incoming request** under overload; it enforces bounded admission and graceful load shedding.
  - **Sustained `30`-Request Multi-Tenant Overload Wave (`84%` CPU -> `< 70%` recovery over `1.984s` across 4 tenants):** `22` successful, `8` controlled overload rejections, `0` timeouts, `p50 = 1196.23 ms`, `p95 = 1273.66 ms`, `p99 = 1282.77 ms`, `max_active_inference_observed = 1`, `avg_queue_wait_ms = 1001.36 ms`, peak measured Windows RSS **`1506.34 MB`**, `recovered_pressure_state = "RECOVERY"`.
  - **Live `/healthz` under load (`15` samples):** `p50 = 15.73 ms`, `p95 = 58.62 ms`, `max = 58.62 ms`.
- **1 GB Server Capacity Assessment:** Current `1 GB` server capacity remains **unverified** for Linux CPU-only deployments and **insufficient** for the measured Windows local model configuration (`1506.34 MB` peak RSS; `>= 2.5–4 GB` RAM or external inference offload recommended).
- **Preservation & Integrity:** `git diff e5a57b6..HEAD --stat -- Digital_Card/ backend/app/api/qr_routes.py backend/app/core/qr/ NastaGhar/frontend/src/templates/` returned zero diff; `Project_Files/Data/nasta-ghar/reviews.sqlite3` SHA-256 verified unchanged at `4FE916F1CBD308844E753C7BEEFAE5D9A4ADA520C0CC7654C93CE2C0C094E744`.

### 18.3 Documented Open Infrastructure Gates (Not Marked Passed)
| Gate | Status | Reason / Exact Blocker |
| --- | --- | --- |
| Linux CI Valkey SEC-04 Distributed Tests | **BLOCKED** | Local Windows host has no Docker/Valkey/WSL; remote push awaits authorization. |
| POSIX `test_backup_restore_symlink_rejection` | **SKIPPED** | Windows host lacks POSIX/admin symlink permissions in standard test user context. |
| Physical Mobile Locked-Phone Test (`http://10.219.107.213:5173/b/test_cafe/review`) | **PENDING** | Awaiting physical mobile device lock/unlock & wake-from-sleep verification by project owner (host LAN IP shifted from `192.168.1.5` to `10.219.107.213` on restart; staging daemons live). |
| CPU-Only Linux Container RSS Measurement | **UNVERIFIED** | Verified Windows peak RSS (`1506.34 MB`); target CPU-only Linux container RSS must be measured on Linux CI/staging before sizing `1 GB` or larger VMs. |

### 18.4 Final Closure & Merge Readiness
- **Module Status:** **`DEVELOPMENT COMPLETE WITH DOCUMENTED INFRASTRUCTURE GATES`** on `feat/product-a-aqrm-adaptive-queue`.
- **Merge Readiness:** Code, tests, and local staging verification are complete and clean (`main` remains at `e5a57b6`; accepted implementation commit `abd6d10`; no merge, push, or deploy performed). Ready for the next feature specification upon explicit user authorization.
