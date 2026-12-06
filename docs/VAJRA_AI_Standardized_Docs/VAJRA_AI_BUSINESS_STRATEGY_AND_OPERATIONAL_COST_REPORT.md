# VAJRA AI — Business Strategy & Oracle Cloud (`1 GB RAM / 1 Core CPU`) Operational Cost Report

**Project Name:** VAJRA AI  
**Organization / Footer Branding:** Powered by Vajra Tech  
**Document ID:** VAJRA-AI-BIZ-OPS-2026  
**Scope:** Product A (`Vajra Review Studio`) & Product B (`Digital Business Card & Document Hub`) Commercial Strategy, Advantages, and Grounded `1 GB RAM / 1 Core CPU` Oracle Cloud Deployment Analysis

> **Accuracy & Provider Verification Disclosure:**  
> Actual implementation details are verified directly against source files in `Customer_Churn_Predection_NLP`. Third-party cloud specs (`Oracle Cloud Infrastructure Always Free`, `Cloudflare Free DNS / Turnstile`, domain registrar fees) are **external provider facts requiring current provider verification before provisioning**. All financial figures and scaling tiers below are **Estimates / Projections** with stated assumptions. Concurrency capacity on a `1 GB RAM` node has **not** been load-tested and is marked **Requires Load Testing**.

---

## 1. Strategic Overview: Two Complementary B2B Products

**VAJRA AI** helps physical local businesses (restaurants, hospitality venues, salons, clinics, retail stores, and service providers) improve online customer conversion using two cleanly separated products sharing one multi-tenant backend:

1. **Product A — Vajra Review Studio (`review_manager`):** Helps guests turn real visit experiences into clear, multi-language Google review drafts in seconds (English, Romanized Hindi, Romanized Gujarati) using deterministic, rule-based composition (`Short & Natural`, `Medium & Expressive`, `Detailed & Personal`), while giving managers a fixed 5-section Owner Portal and an optional Private Feedback Inbox.
2. **Product B — Digital Business Card & Document Hub (`digital_card`):** Gives businesses a fast mobile digital identity card with one-tap `vCard 3.0` contact download, WhatsApp/social/map links, and uploaded PDF menus/brochures/catalogs—plus an optional link directing happy visitors to Google Reviews.

---

## 2. Commercial Execution Model ("How To Operate & Deliver")

| Offering Tier | Entitlements | Delivery & Onboarding Workflow | Customer Value Proposition |
| :--- | :--- | :--- | :--- |
| **Product A Standalone** | `review_manager` | Internal VAJRA AI admin configures client category, template (`15` categories / `45` designs), cover photo, logo, and Google link in Admin Studio; QR access links (`/b/:tenant/review`) are distributed internally by VAJRA AI; owner uses the 5-section portal for content, analytics, and private inbox triage. | Reduces friction for customers writing reviews in English, Romanized Hindi, or Romanized Gujarati without gating or blocking Google Maps access. |
| **Product B Standalone** | `digital_card` | Owner or admin configures profile details, hours, contact/social/map links, visual preset, and uploads PDF menus or catalogs (`<= 10 MiB`) via `DigitalCardEditor.jsx`. | Replaces static paper visiting cards and loose PDF links with a single updatable mobile profile (`/b/:tenant/card`). |
| **Unified Bundle (A + B)** | `["review_manager", "digital_card"]` | Provisioned under one `tenant_id` in SQLite with shared business profile assets (`logo_url`), unified authentication (`nasta_owner_session`), and cross-linking from Product B to Product A's Google Review destination. | Captures both customer discovery (menus/contact/WhatsApp) and post-visit feedback/reviews from one vendor relationship. |

---

## 3. Verified Strategic & Technical Advantages

1. **Zero External AI API Dependency in Default Review Suggestion Mode:** Product A's suggestion engine (`/api/reviews/ideas` and default `LocalLLMProvider`) executes deterministic rule-based composition (`backend/app/core/dictionary/engine.py`) with curated multilingual phrases. This avoids per-review LLM token fees, eliminates external LLM rate-limit outages during review generation, and prevents fabricated menu items or claims.
2. **Zero-Cost Multilingual UX (`English`, `Romanized Hindi`, `Romanized Gujarati`):** Browser language detection (`navigator.languages`) and UI localization run completely inside the customer's browser, avoiding Google Translate / DeepL API charges.
3. **Centralized Template Studio Without Code Forks:** All clients share `DynamicStudioTemplate.jsx` and the fixed 5-section Owner Portal (`AGENTS.md` invariant), letting VAJRA AI manage visual branding centrally in `/admin` without maintaining custom per-client codebases.
4. **Google Policy Safety:** Product A prepares editable review suggestions and opens the business's Google Review URL across all star ratings (`1★–5★`) without mandatory feedback gates or automated Google review posting.
5. **Low-Overhead Shared Backend:** Combining Product A and Product B onto one `FastAPI` + `SQLite (WAL)` backend with local file storage removes the immediate operational cost of managing separate relational databases, Celery workers, or message brokers (Kafka/RabbitMQ).

---

## 4. Oracle Cloud `1 GB RAM / 1 Core CPU` Deployment Reality & Requirements

### 4.1 External OCI Always Free Compute Options *(Requires Current Provider Verification)*

| OCI Shape | Architecture | Documented Always Free Allowance *(Verify with OCI before signup)* | Storage & Network Pool | Key Operational Caveats |
| :--- | :--- | :--- | :--- | :--- |
| **`VM.Standard.E2.1.Micro`** | x86_64 (AMD EPYC) | Up to 2 instances, **`1 GB RAM` fixed**, `1/8 OCPU` micro compute slice (note: older repo doc `VERIFIED_FREE_HOSTING_DECISION.md` cites "1 OCPU"; verify current OCI shape spec in console) | Shared `200 GB` Always Free Block Storage pool; `10 TB/month` outbound egress; 1 public IPv4 | **Tight `1 GB` RAM ceiling**; subject to Oracle's **7-day idle reclamation policy** if CPU/RAM/network stay `< 20%`. |
| **`VM.Standard.A1.Flex`** *(Alternative in OCI Free Tier)* | ARM64 (Ampere Altra) | Up to **`2 OCPUs` and `12 GB RAM`** total pool (reduced from earlier 4 OCPU / 24 GB allowance) | Shared `200 GB` Always Free Block Storage; `10 TB/month` free egress | Frequently **"Out of host capacity"** in popular regions on free accounts; same 7-day idle reclamation rule applies. |

### 4.2 Codebase Readiness & Configuration Constraints on `1 GB RAM`

Two codebase controls verified in `backend/app/main.py` govern **`1 GB RAM`** Oracle `E2.1.Micro` deployment:

- **Control 1 — Configurable Startup Priming & Optional Runtime NLP Model Loading (`ENABLE_STARTUP_MODEL_PRIMING` & `ENABLE_NLP_MODELS`):**
  - Previously, `startup_event()` unconditionally primed PyTorch + RoBERTa at startup, and runtime requests (`POST /api/reviews/generate` -> `ReviewValidator.validate_direct()`, `POST /api/reviews/validate`, `/api/predict`, `/api/debug`) lazy-loaded PyTorch + RoBERTa whenever host RAM sat below `AHRE_RAM_DICTIONARY_THRESHOLD` (`70.0%`). Live acceptance testing with startup priming off alone confirmed `/api/reviews/generate` spiked `uvicorn` RSS from **`92.81 MB`** to **`1,068.56 MB` (`1,071.27 MB` after concurrent requests)**.
  - **Implemented Status (`Implemented & Verified on Dev Host`):**
    - `ENABLE_STARTUP_MODEL_PRIMING` (`backend/app/main.py`, default `true`) skips startup RoBERTa warmup when `false`.
    - **`ENABLE_NLP_MODELS`** (`backend/app/config/settings.py` + `backend/app/models/model_loader.py` + `service.py` + `validator.py`, default `true`, set **`false`** in `staging.env.example`) centrally blocks `_ensure_ml_imports()`, `loader.get_sentiment()`, and `loader.get_sarcasm()` (`NLPModelsDisabledError`), routes `/api/reviews/ideas`, `/api/reviews/generate`, `/api/reviews/validate`, and `/api/reviews/manager-reply` to deterministic dictionary composition/validation, and returns structured `503 NLP_MODELS_DISABLED` on `/api/predict` & `/api/debug`.
    - Live measurements on a `16 GB` development machine with both flags set to `false`: **`91.11 MB`** startup RSS, **`94.83 MB`** after 3 review-generation styles, and **`96.67 MB`** after 10 concurrent requests (`0` PyTorch/Transformers imports).
  - **Remaining 1 GB VM Verification Boundary:** Measuring `91–97 MB` Uvicorn RSS + `7.28 MB` Valkey RSS on a `16 GB` macOS host does **not** prove production capacity under sustained real user traffic on a `1 GB RAM / 1/8 OCPU` OCI Linux VM; real target-VM soak & swap behavior remains unverified until OCI hardware testing.
- **Control 2 — Production `REDIS_URL` & Single-Worker Requirements (`backend/app/main.py:204-301`):**
  - When `ENVIRONMENT=production` (or `staging`), `validate_environment_config()` **requires `REDIS_URL`** (or `VALKEY_URL`), requires `REDIS_FAILURE_POLICY=fail_closed`, enforces single-worker (`WEB_CONCURRENCY=1` / `--workers 1`) unless overridden, and in `production` rejects `localhost`/`127.0.0.1` unless `ALLOW_LOCALHOST_REDIS_IN_PRODUCTION=true` is explicitly set.
- **Recommended Deployment Checklist for `1 GB RAM / 1 Core CPU`:**
  1. **Set Both `ENABLE_STARTUP_MODEL_PRIMING=false` AND `ENABLE_NLP_MODELS=false`:** Configured in `staging.env.example`; skip pre-downloading Hugging Face model caches in container images targeting `1 GB RAM`.
  2. **Pre-Build Frontends Off-Instance:** Build `NastaGhar/frontend/dist` and `Digital_Card/frontend/dist` locally or in CI—never run Vite/Node builds inside a `1 GB` VM.
  3. **Valkey (`--maxmemory 64mb–96mb`) + `2 GB` Swap + Single Worker:** Run `uvicorn backend.app.main:app --workers 1` behind a planned reverse proxy (Nginx or Caddy, not yet in repo), configure a `2 GB` swapfile on OCI Block Storage, bind local Valkey to `127.0.0.1:6379` with `--maxmemory 64mb–96mb` and `--maxmemory-policy noeviction`, set `ALLOW_LOCALHOST_REDIS_IN_PRODUCTION=true` and `REDIS_FAILURE_POLICY=fail_closed`.
  4. **Preferred Free-Tier Alternative When Available:** If `VM.Standard.A1.Flex` (`2 OCPU / 12 GB RAM`) capacity is available in your OCI home region, verify availability and provision `A1.Flex` instead of `1 GB E2.1.Micro`.

---

## 5. Actual vs. Estimated Operational Cost Breakdown

> **Status Legend:**  
> - **Actual Current Expense (Dev):** Currently zero external cloud spend while running locally.  
> - **Estimated Deployment Cost:** Projected costs for launching on Oracle Always Free `VM.Standard.E2.1.Micro` (`1 GB RAM`). Assumptions are stated explicitly.

| Expense Item | Implementation / Provider | Current Expense | Estimated Monthly Cost (Launch Phase) | Assumptions & Verification Status |
| :--- | :--- | :--- | :--- | :--- |
| **Virtual Machine (`1 GB RAM / 1/8 OCPU`)** | Oracle Cloud `VM.Standard.E2.1.Micro` (Always Free) | `$0.00` *(local dev)* | **`$0.00` (Estimated)** | Assumes staying within OCI Always Free limits in home region; valid payment card verification (`~$1` temp hold) required at signup; subject to idle reclamation rules. |
| **Disk Storage & Snapshot Backups** | OCI Block Storage (`<= 200 GB`) + OCI Object Storage (`<= 20 GB`) | `$0.00` | **`$0.00` (Estimated)** | Assumes uploaded logos/covers/PDFs + SQLite backups stay within OCI Always Free storage quotas (`backup_restore.py` cron must be configured). |
| **Network Egress** | OCI Outbound (`<= 10 TB/month`) | `$0.00` | **`$0.00` (Estimated)** | Standard Always Free egress tier. |
| **DNS, TLS & Bot Challenge** | Cloudflare Free DNS/SSL + Cloudflare Turnstile Free Tier | `$0.00` | **`$0.00` (Estimated)** | Assumes free-tier limits remain sufficient and reverse proxy (Caddy/Nginx) is configured during deployment (**currently planned, not yet in repo**). |
| **Custom Domain Name** | External Registrar (`.com` / `.in` via Cloudflare Registrar / Namecheap / Porkbun) | Not yet provisioned | **`~$0.85 – $1.25 / month` (Estimated)** | Based on typical **`$10–$15/year`** standard TLD registration; exact price depends on chosen TLD & registrar. |
| **Review Suggestion Generation** | Product A Rule-Based Dictionary Engine (`engine.py`) | `$0.00` | **`$0.00` (Verified)** | Deterministic Python execution; no external AI API required. |
| **Optional Cloud LLM / Email / Paid Backups** | Optional `GEMINI_API_KEY` / SMTP relay / Paid VPS upgrade (`$5–$12/mo`) | Not configured (`$0.00`) | **`$0.00 – $12.00+ / month` (Variable Estimate)** | Only incurred if optional external LLM APIs, paid email providers, or a larger non-free VPS (`2–4 GB RAM`) are adopted. |
| **Maintenance & Operations Time** | Admin onboarding, OS patching, backup verification, monitoring | Internal labor | **Unquantified (Requires Confirmation)** | Does not include founder/developer time cost. |

### Important Financial & Capacity Disclaimers

- **No Fabricated Profit Margins or User Caps:** Specific client pricing tiers, SaaS revenue projections, gross margin percentages, and daily QR capacity numbers (e.g., "max businesses on 1 GB RAM") are **not verified** by accounting records or load testing and are therefore **omitted / marked Requires Confirmation**.
- **Load Testing Required:** Before onboarding multiple concurrent commercial tenants onto a `1 GB RAM / 1/8 OCPU` VM, run load tests (e.g., with `locust` or `k6`) measuring RSS memory, CPU utilization, `SQLite` WAL write latency, and `AHRE` pressure transitions under realistic image upload and review-generation concurrency.
