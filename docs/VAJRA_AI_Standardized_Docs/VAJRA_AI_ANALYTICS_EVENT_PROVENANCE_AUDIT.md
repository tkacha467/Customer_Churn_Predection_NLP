# VAJRA AI — Analytics Event Provenance & Authenticity Audit

**Audit Date:** 2026-12-06  
**Target Database (Read-Only):** `Project_Files/Data/nasta-ghar/reviews.sqlite3` (`mode=ro`, zero modifications)  
**Scope:** Provenance, authenticity classification, timestamp/burst analysis, rating-distribution investigation, and code-path audit for all analytics records.

---

## Executive Answer

> **Can we prove that the 10 QR sessions, 62 review drafts, 2 Google clicks, and 120 interactions came from genuine customer activity?**  
> **NO.** We **cannot** prove that these records came from genuine restaurant diners. On the contrary, forensic inspection shows:
> 1. **No client origin, host, IP, or User-Agent provenance** is stored in `analytics_events` or `review_sessions` to distinguish a real diner from a local developer or Playwright browser hitting `/review`.
> 2. **The database contains explicit test/audit pollution** (`12` `audit_*_tenant` / `audit_*_test` rows in `analytics_events`).
> 3. **The 7-day window (`120` events on `2026-12-03`–`2026-12-05`) exhibits machine/testing burst patterns** (`<=2s` event clusters, duplicate rapid-fire full-funnel flows 16 seconds apart, `dictionary`/`ai` hybrid mode testing matching commits on `2026-12-03`, and `62` `review_ideas_generated` events logged without a `session_id`).
> 4. **All `120` 7-day events should therefore be classified as `UNKNOWN OR INSUFFICIENT EVIDENCE` (likely local development/manual/automated testing on the public `/review` route), NOT confirmed real customer activity.**

---

## 1. Read-Only Forensic Inventory (`reviews.sqlite3`)

### 1.1 `analytics_events` Tenant Distribution
| `tenant_id` | Row Count | Provenance Assessment |
|---|---:|---|
| `default_business` | 445 | Mixed historical dev/manual/test traffic (`2026-10-20` to `2026-12-05`); cannot be proven genuine customer activity. |
| `vajra_cafe` | 51 | Demo/test tenant activity. |
| `NULL` (unassigned) | 9 | Legacy unattributed rows (excluded from tenant dashboards). |
| `audit_*_tenant` / `audit_*_test` (12 tenants, 1 row each) | 12 | **CONFIRMED AUTOMATED TEST / AUDIT ACTIVITY** written directly into `reviews.sqlite3`. |

### 1.2 `default_business` Session ID & Metadata Profile (`n = 445` All Time, `n = 120` Last 7 Days)
- **Session IDs (All Time):** `276` valid UUIDv4 (`review_sessions` with `traffic_source='customer'`, `table_number='Walk-in'` (`156`) or `'counter'` (`2`)), `169` `'anonymous'` (all `169` `review_ideas_generated` events, because `backend/app/api/service.py:512` omits `session_id`).
- **Metadata flags:**
  - All Time: `traffic_source`: `None` (`298`), `'customer'` (`147`); `is_preview`: `None` (`298`), `False` (`147`); `generation_mode`: `'dictionary'` (`37`), `'ai'` (`7`).
  - Last 7 Days (`120` events): `traffic_source='customer'` (`120`), `is_preview=False` (`120`), `generation_mode`: `'dictionary'` (`37`), `'ai'` (`7`).
- **Preview Segregation (`preview_analytics_events` & `review_sessions`):**
  - `preview_analytics_events` holds `45` segregated rows (`34 internal_admin`, `11 preview`).
  - `review_sessions` holds `45` rows (`16 customer`, `24 internal_admin`, `5 preview`).
  - `0` rows in `analytics_events` match non-customer `review_sessions`, confirming `?preview=true` routing is segregated—**but** any developer or Playwright test hitting `/review` without `?preview=true` is recorded with `traffic_source='customer'` and `is_preview=False`.
- **`private_tickets` (`default_business`):** `0` rows.

---

## 2. Code-Path Provenance Audit

Every production write path to `analytics_events` flows through `ReviewService.record_event()` (`backend/app/api/service.py:149`) -> `ReviewStore.add_event()` (`backend/app/core/database/storage.py:1266`):

| Event Name | Backend Emitter | Originating Frontend Action |
|---|---|---|
| `session_created` | `routes.py:1166` (`POST /api/reviews/session`) | Customer or test loads `/review` / `/b/:tenant/review` |
| `review_ideas_generated` | `service.py:512` (`POST /api/reviews/ideas`) | "Create Review" step (**omits `session_id`**, logs as `anonymous`) |
| `review_generation_completed` | `service.py:861` (`POST /api/reviews/generate`) | "Make it sound more natural" (`handleMakeNatural`) |
| `rating_selected`, `aspects_selected`, `language_selected`, `idea_selected`, `review_selected`, `review_approved`, `review_clipboard_success`, `google_review_handoff_started`, `google_maps_redirect`, `google_review_link_opened` | `routes.py:1340` (`POST /api/reviews/events`) | Client-side event logging in `CustomerReview.jsx` |
| `private_feedback_submitted` | `service.py:969` (`POST /api/reviews/private-feedback`) | Low-rating private feedback submission |

**Why test/audit rows appeared in `reviews.sqlite3`:**
- Previously executed audit/test scripts (which did not override `REVIEW_DB_PATH` to a temporary directory) wrote `audit_*_tenant` and `audit_*_test` records directly into `Project_Files/Data/nasta-ghar/reviews.sqlite3`.
- Furthermore, `default_business` has no `origin`/`host`/`user_agent` column or metadata, so local `127.0.0.1:5173/review` development sessions are indistinguishable from live diner scans in SQLite.

---

## 3. Timestamp & Burst Pattern Analysis

Inspecting `default_business` (`n = 445`) in `Asia/Kolkata`:
- **58 events** share an identical `(session_id, event_name)` within `<= 2.0s` (primarily rapid-fire `anonymous` `review_ideas_generated` calls and duplicate `session_created` bursts).
- **Suspicious Day & Burst Clusters:**
  - `2026-10-21`: `96` events (`66` `session_created` + `30` `review_ideas_generated`) in a single day.
  - `2026-12-03 16:30:12`: `8` events (`4 rating_selected + 4 review_ideas_generated`) within `<=2s` gaps — 48 minutes before commit `2026-12-03 17:18:53 +0530` (`fix(product-a): support full multi-category review generation...`).
  - `2026-12-03 16:39:42` & `16:39:58`: Two identical 6-event full-funnel sequences (`review_selected` -> `google_maps_redirect`) 16 seconds apart.
  - `2026-12-05 11:07:34`: `12` events (`6 rating_selected + 6 review_ideas_generated`) within seconds, followed by `7` events at `11:08:19` and `6` events at `11:08:30`.

---

## 4. Rating Distribution Investigation (`201` 5★, `7` 4★, `32` 3★, `25` 2★, `22` 1★)

The `287` All-Time ratings (`110` in the 7-day window) do **not** represent `287` distinct customer ratings or published Google reviews:
- `ReviewService.get_analytics_summary()` (`backend/app/api/service.py:1084-1085`) increments `ratings_count[str(meta["rating"])]` for **every** event in `analytics_events` that carries `metadata.rating`:
  - `review_ideas_generated`: `169` (`5★: 132, 4★: 4, 3★: 14, 2★: 10, 1★: 9`)
  - `rating_selected`: `35`
  - `aspects_selected`: `18`
  - `review_clipboard_success`: `10`
  - `review_selected`, `idea_selected`, `review_approved`, `google_review_handoff_started`, `google_maps_redirect`: `9` each
  - `google_review_link_opened`: `6`
  - `language_selected`: `4`
- **Result:** A single customer/test journey multiplies the rating counter **6–10×** across multiple lifecycle events in `analytics_events`.

---

## 5. Authenticity Classification (`analytics_events` + `preview_analytics_events`)

| Classification | Count | Scope / Evidence |
|---|---:|---|
| **CONFIRMED REAL CUSTOMER ACTIVITY** | **0** | Database lacks request origin/IP/UA/deployment-environment provenance; no record can be proven to come from a real diner. |
| **CONFIRMED AUTOMATED TEST ACTIVITY** | **12** | `audit_automotive_tenant`, `audit_education_tenant`, `audit_events_tenant`, `audit_fitness_tenant`, `audit_hotel_tenant`, `audit_hotel_test`, `audit_restaurant_tenant`, `audit_retail_tenant`, `audit_salon_tenant`, `audit_travel_tenant`, `audit_unclassified_tenant`, `audit_unclassified_test`. |
| **CONFIRMED DEMO/SEED DATA** | **51** | `vajra_cafe` demo tenant records (none are generated by startup seed scripts for `default_business`). |
| **CONFIRMED PREVIEW ACTIVITY** | **45** | `preview_analytics_events` (`34 internal_admin`, `11 preview`) properly segregated from customer metrics. |
| **POSSIBLE DUPLICATE** | **58** | Same `(session_id, event_name)` within `<= 2.0s` inside `default_business` (e.g., rapid-fire `anonymous` `review_ideas_generated` bursts). |
| **UNKNOWN OR INSUFFICIENT EVIDENCE** | **454** | `445` `default_business` rows (including all `120` 7-day rows: `10` `session_created`, `62` `review_ideas_generated`, `2` deduplicated Google clicks, etc.) + `9` `tenant_id IS NULL` rows. Strongly consistent with local development/testing, but lacking HTTP origin/UA metadata to prove provenance definitively. |

---

## 6. Recommendations

1. **Enforce Isolated Scratch DBs for All Tests & Audits:** Ensure every test/audit script sets `REVIEW_DB_PATH` to a temporary directory (`tmp_path` / `tempfile.mkdtemp()`) and fails fast if targeting `Project_Files/Data/nasta-ghar/reviews.sqlite3`.
2. **Forward `session_id` to `review_ideas_generated`:** Update `service.py:512` to pass `session_id` so draft generation events are session-attributed rather than `"anonymous"`.
3. **Deduplicate Rating Overview by Session/Journey:** Count customer ratings once per unique `session_id` (or strictly on `rating_selected` / final review event) rather than summing `metadata.rating` across 6–10 events per journey.
4. **Record Non-PII Event Source Classification:** Store an explicit `environment` / `event_source` (`production_qr`, `local_dev`, `automated_test`, `preview`) in `analytics_events` metadata (derived server-side from `ENVIRONMENT` and `Host`/`Origin` header without storing PII).
5. **Display Historical Provenance Disclosure:** Surface an explicit notice when viewing pre-hardening historical records whose origin cannot be independently verified as production customer traffic.
