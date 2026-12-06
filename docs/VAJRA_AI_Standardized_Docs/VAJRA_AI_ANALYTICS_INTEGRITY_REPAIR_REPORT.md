# VAJRA AI — Production Analytics Integrity Repair & Event Provenance Report

**Date:** 2026-12-06  
**Status:** Implemented & Verified on Isolated Databases (Production SQLite untouched)

---

## 1. Server-Side Event-Source Architecture

Implemented `classify_event_source()` and `ReviewService.record_event()` in `backend/app/api/service.py` (with `request_host` forwarded from `backend/app/api/routes.py`):

- **Canonical `event_source` values:**
  - `production_customer` — `ENVIRONMENT` in `("production", "staging")` with a non-localhost `Host` (and not inside `pytest`).
  - `local_development` — `ENVIRONMENT` in `("development", "dev", "local", "")` OR `localhost` / `127.0.0.1` / `::1` / `0.0.0.0` / `testserver` host.
  - `automated_test` — `ENVIRONMENT=test` or `PYTEST_CURRENT_TEST` active (unless explicitly opted into isolated production-simulation test mode).
  - `preview` — server-verified tenant preview session (`traffic_source="preview"`).
  - `internal_admin` — server-verified platform admin session (`traffic_source="internal_admin"`).
  - `demo_seed` — server-side explicit seeder (`explicit_demo_seed=True` only).
- **Anti-Spoofing:** Any client-supplied `metadata.event_source` is stripped (`meta.pop("event_source", None)`); classification is strictly derived server-side.
- **Analytics Isolation:** `get_analytics_summary()` and `export_analytics_csv()` exclude all events in `NON_CUSTOMER_EVENT_SOURCES` (`local_development`, `automated_test`, `preview`, `internal_admin`, `demo_seed`). Preview and internal admin events continue routing to `preview_analytics_events`.

---

## 2. Historical Data Treatment (Zero Deletion / Zero Mutation)

- Existing records in `Project_Files/Data/nasta-ghar/reviews.sqlite3` were **never** modified, migrated, or deleted.
- Pre-repair rows lacking `event_source` in `payload` are classified at read time as `historical_unknown_provenance` and tracked separately in `provenance_summary`:
  - `provenance_status`: `"verified_production"` | `"historical_unknown"` | `"mixed_historical_and_production"` | `"no_data"`
  - `verified_production_events`, `historical_unknown_events`, `excluded_non_customer_events`, `has_unverified_historical_data`, `historical_warning`.
- Historical unknown records are never relabeled as confirmed customer activity.

---

## 3. Session Attribution Fix (`POST /api/reviews/ideas`)

- `ReviewService.generate_ideas()` (`backend/app/api/service.py`) now forwards `session_id=session_jti`, `tenant_id=canonical_tenant`, `session_verified=bool(session_jti)`, and `request_host=request_host` when logging `review_ideas_generated`.
- Missing/legacy `session_id` values remain `"anonymous"` and are never promoted into `eligible_generation_sessions`.
- `eligible_generation_sessions` continues to require `review_generation_completed` so existing funnel denominator semantics remain intact.

---

## 4. Authoritative Single-Rating-Per-Session Calculation

Replaced raw `metadata.rating` event counting in `get_analytics_summary()` with session-deduplicated aggregation:
- **Authoritative event:** `rating_selected` (latest selection per valid `session_id`), falling back once per session to `review_generation_completed`, `review_ideas_generated`, or `private_feedback_submitted` only if `rating_selected` was not emitted for that session.
- **Zero lifecycle inflation:** `aspects_selected`, `idea_selected`, `review_selected`, `review_approved`, `review_clipboard_success`, `google_review_handoff_started`, `google_maps_redirect`, `google_review_link_opened`, and `language_selected` no longer multiply the rating count.
- **Explicit disclosure:** `rating_overview` returns `deduplicated: True`, `authoritative_event: "rating_selected"`, and `source_note: "Customer-selected ratings during review assistant sessions (deduplicated per session; not published Google reviews)."`

---

## 5. Test & Audit Database Safety Guard

- Added `assert_not_production_db(db_path)` in `backend/app/core/database/storage.py`, which raises `RuntimeError` if any test or audit write operation targets `Project_Files/Data/nasta-ghar/reviews.sqlite3`.

---

## 6. Dashboard Changes

- **`NastaGhar/frontend/src/components/portal/product_a/ProductADashboardOverview.jsx`:** Displays an amber `Historical Provenance Notice` (`data-testid="historical-provenance-warning"`) whenever `provenance_summary.has_unverified_historical_data` is true.
- **`NastaGhar/frontend/src/components/portal/product_a/ProductAReviewAnalytics.jsx`:** Displays the same `Historical Provenance Notice` and renders the deduplicated rating `source_note` subtitle on `Customer Rating Distribution`.

---

## 7. Verification Results

- **Backend Automated Suite:** `.venv/bin/pytest Project_Files/Tests/` — **1104 passed, 4 skipped** (`test_neutral_sentiment.py`), **0 failed**, including 5 new regression tests in `Project_Files/Tests/test_analytics_provenance_repair.py` covering all 12 required scenarios.
- **Frontend Production Builds:**
  - `npm --prefix NastaGhar/frontend run build` — **Passed** (`✓ built in 130ms`).
  - `npm --prefix Digital_Card/frontend run build` — **Passed** (`✓ built in 83ms`).
- **Frontend Lint:** `npm --prefix NastaGhar/frontend run lint` (`oxlint`) — **0 errors** (67 pre-existing warnings).

---

## 8. Remaining Limitations

- **Historical Pre-Repair Records:** The `445` legacy `default_business` rows in `Project_Files/Data/nasta-ghar/reviews.sqlite3` predate `event_source` tracking and remain marked `historical_unknown` until superseded or filtered by future `production_customer` date ranges.
- **Unauthenticated Public `/review` Access in Production:** When deployed with `ENVIRONMENT=production` on a public hostname, `event_source` accurately separates production traffic from `local_development`, `automated_test`, `preview`, `internal_admin`, and `demo_seed`, but does not attempt bot/CAPTCHA fingerprinting beyond existing rate limits and CSTO session tokens.
- **Product B Engagement Analytics:** Card views, PDF downloads, and link click counts remain **UNSUPPORTED** and are not fabricated.
