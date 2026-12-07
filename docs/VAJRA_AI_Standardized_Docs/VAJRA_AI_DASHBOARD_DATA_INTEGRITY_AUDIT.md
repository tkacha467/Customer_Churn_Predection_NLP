# VAJRA AI — Dashboard Data Integrity & Fake Data Audit Report

**Audit Date:** 2026-12-06  
**Scope:** Product A (Vajra Review Studio), Product B (Digital Business Card & Document Hub), Unified Customer Admin Panel, VAJRA MASTER ADMIN, and legacy/dev-only dashboard components.  
**Core Requirement:** Every customer-facing metric, chart, counter, percentage, and activity record must accurately represent real recorded events in SQLite, with zero fabricated defaults, zero silent API error fallbacks, strict tenant/product isolation, and timezone-accurate aggregations.

---

## 1. Classification Summary

| Area / Finding | Classification | Details |
|---|---|---|
| Product A Dashboard Overview KPIs, Trend Chart, Recent Activity | **VERIFIED** | Strictly sourced from `GET /api/reviews/analytics` -> `analytics_events` + `private_tickets` scoped by `tenant_id`. |
| Product A Dashboard Overview API Error Handling (`ProductADashboardOverview.jsx`) | **FIXED** | Previously rendered `0` KPI cards alongside the error banner when the API failed; now hides KPIs/charts on `errorMsg` so failed requests never masquerade as `0` business activity. |
| Product A Review Analytics Initial Defaults & Error State (`ProductAReviewAnalytics.jsx`) | **FIXED** | Removed hardcoded initial defaults (`average_rating: 5.0`, `peak_usage_time: '13:00 – 14:00'`, `busiest_day: 'Sunday'`); unified KPI 4 semantics with `eligible_generation_sessions` vs `volume_conversion_rate_percent`; hid KPIs/charts when `errorMsg` is active. |
| Backend Empty-State Analytics Defaults (`backend/app/api/service.py`) | **FIXED** | `get_analytics_summary()` previously returned `'13:00 – 14:00'`, `'Sunday'`, and `5.0` when `events` or `ratings_count` were empty, and defaulted missing event ratings to `5-star` in `recent_activity`. Now returns `'No data yet'`, `'No data yet'`, `None`, and `'created a review draft'` when rating is absent. |
| Product B Dashboard Overview Silent Error Swallowing (`ProductBDashboardOverview.jsx`) | **FIXED** | Previously swallowed non-401 API/network errors silently (`// Safe degrade`), displaying `Private Draft` and `0` PDFs/Links on failure. Now sets `errorMsg` and renders an explicit error alert with Retry. |
| Legacy `OwnerPortal.jsx` Fallback Defaults (`OwnerPortal.jsx`) | **FIXED** | Removed legacy UI fallbacks (`|| 5.0`, `|| '13:00 – 14:00'`, `|| 'Sunday'`) even though `OwnerPortal.jsx` is no longer mounted in `App.jsx`. |
| Product B Engagement Analytics (Card Views, PDF Downloads, Link Clicks) | **UNSUPPORTED** | Product B currently tracks and displays **configuration/publication state** (`Card Visibility`, `Published PDFs`, `Active Channels & Links`). View/click event counters are not implemented and are not fabricated. |
| Master Admin Platform KPIs (`VajraAdmin.jsx`) | **VERIFIED** | `Total Tenants`, `Active Tenants`, `Suspended`, `Full Suite`, `Review Only`, and `Card Only` are computed directly from `GET /api/platform/tenants` (`tenants` table). |
| Security Shield Overview (`SecurityShieldDashboard.jsx`) | **VERIFIED** | Reads live counts and records from `/api/platform/security-shield/{overview,incidents,events,outbox}`. |
| `AdminDesignSystemPrototype.jsx` | **VERIFIED (UNUSED)** | Contains `demoLineData` / `demoDonutData` / `demoBarData` / `demoTableData`, but grep confirms it is not imported or routed anywhere in `NastaGhar/frontend/src/` or `Digital_Card/frontend/src/`. |
| Historical Retention Cap (`storage.py`) | **VERIFIED (SCOPED)** | `list_events()` retrieves up to `2000` most recent `analytics_events` per tenant (matching per-tenant retention pruning at `2000` rows in `add_event()`), and `list_tickets()` retrieves up to `500` tickets in `get_analytics_summary()`. |

---

## 2. Complete Dashboard Inventory & Trace Matrix

### 2.1 Product A — Unified Customer Portal (`Dashboard Overview`)
Component: `NastaGhar/frontend/src/components/portal/product_a/ProductADashboardOverview.jsx`  
API Endpoint: `GET /api/reviews/analytics?business_id={id}[&start_date=...&end_date=...]` (`backend/app/api/routes.py`)  
Backend Service: `ReviewService.get_analytics_summary()` (`backend/app/api/service.py`)

| Displayed Element | Backend Field | Source Events / Table | Calculation / Rule |
|---|---|---|---|
| **QR Sessions** | `qr_scans` | `analytics_events` (`event_name = 'session_created'`) | Count of `session_created` events in tenant & date window. |
| **Review Drafts Created** | `total_generations` | `analytics_events` (`review_generation_completed` + `review_ideas_generated`) | Sum of both draft-generation event types in window. |
| **Google Review Link Clicks** | `google_clicks` | `analytics_events` (`google_maps_direct_click`, `google_maps_redirect`, `google_review_link_opened`, `google_review_link_clicked`) | Distinct valid `session_id` count (deduplicated per session; excludes `anonymous`/`local-*`/invalid IDs). |
| **Draft-to-Link Conversion / Google Clicks / Drafts** | `conversion_rate_percent` / `volume_conversion_rate_percent` | `analytics_events` + `review_sessions` | When `eligible_generation_sessions > 0`: strict funnel `(eligible_handoff_sessions / eligible_generation_sessions) * 100` where handoff occurs at `ts >= earliest_gen_ts` within session expiry. When `0` eligible sessions (e.g., legacy anonymous records): displays `Google Clicks / Drafts` volume ratio with explicit disclosure. |
| **Daily Review Activity** | `calendar_heatmap`, `monthly_trends` | `analytics_events` (all events in window) | Grouped by local date (`YYYY-MM-DD`) for `Last 7 Days` / `Last 30 Days` or `YYYY-MM` for `All Time` in tenant timezone (default `Asia/Kolkata`). Total badge sums `calendar_heatmap` values across the filtered range. |
| **Recent Activity** | `recent_activity` | `analytics_events` (latest 20 reversed, sliced to 10 by API, 5 in Overview) | Formatted in tenant local timezone (`HH:MM • ...`). Missing rating metadata outputs `created a review draft` instead of fabricating `5-star`. |

### 2.2 Product A — Unified Customer Portal (`Activity & Analytics`)
Component: `NastaGhar/frontend/src/components/portal/product_a/ProductAReviewAnalytics.jsx`  
API Endpoints: `GET /api/reviews/analytics`, `GET /api/reviews/analytics/export`

| Displayed Element | Backend Field | Source / Rule |
|---|---|---|
| **Core KPIs (4 cards)** | `qr_scans`, `total_generations`, `google_clicks`, `conversion_rate_percent` / `volume_conversion_rate_percent` | Identical semantics to Overview (`eligible_generation_sessions > 0` vs volume ratio). |
| **Hourly Usage Analysis (24-Hour Local Time)** | `hourly_distribution`, `peak_usage_time` | 24 hourly buckets (`00:00`–`23:00`) in tenant timezone; `peak_usage_time` is `'No data yet'` when 0 events exist. |
| **Weekly Usage Analysis** | `weekly_distribution`, `busiest_day` | Monday–Sunday counts in tenant timezone; `busiest_day` is `'No data yet'` when 0 events exist. |
| **Monthly & Seasonal Trends** | `monthly_trends`, `seasonal_analysis` | Aggregated in tenant timezone across Summer (Mar–Jun), Monsoon (Jul–Sep), Autumn & Festive (Oct–Nov), Winter (Dec–Feb). |
| **Festival Impact** | `festival_analysis` | Year-specific 2025/2026/2027 festival date ranges; flags `insufficient_historical_data: true` when `len(events) < 15` or `fest_count == 0`. |
| **Customer Rating Distribution** | `rating_distribution`, `rating_overview.total_ratings` | Counts of `metadata.rating` (`5★` down to `1★`); `average_rating` is `None` when `total_ratings == 0`. |
| **CSV Export** | `GET /api/reviews/analytics/export` | Exports filtered `analytics_events` for the authenticated tenant with CSV formula-injection escaping. |

### 2.3 Product B — Unified Customer Portal (`Digital Business Card Overview`)
Component: `NastaGhar/frontend/src/components/portal/product_b/ProductBDashboardOverview.jsx`  
API Endpoints: `GET /api/businesses/{business_id}/profile`, `GET /api/businesses/{business_id}/documents`

| Displayed Element | Source | Rule |
|---|---|---|
| **Card Visibility** | `profile.is_published` (`business_profiles`) | `'Published Live'` when true, `'Private Draft'` when false; error banner on failed fetch. |
| **Published PDFs** | `documents` (`tenant_documents`) | Count of documents where `d.is_published === true`. |
| **Active Channels & Links** | `profile` fields (`whatsapp_url`, `whatsapp_group_url`, `instagram_url`, `facebook_url`, `youtube_url`, `website_url`, `custom_links`) | Exact count of non-empty configured channels and custom links. |

### 2.4 VAJRA MASTER ADMIN (`VajraAdmin.jsx` & `SecurityShieldDashboard.jsx`)
- `VajraAdmin.jsx`: Computes `Total Tenants`, `Active Tenants`, `Suspended`, `Full Suite`, `Review Only`, and `Card Only` directly from `GET /api/platform/tenants` (`tenants` SQLite table).
- `SecurityShieldDashboard.jsx`: Reads real incident/event/outbox counts from `/api/platform/security-shield/*`.

---

## 3. Tenant, Product Entitlement, Date-Range, and Timezone Integrity

- **Tenant Isolation:** All `/api/reviews/analytics`, `/api/reviews/private-tickets`, and `/api/businesses/{id}/*` endpoints enforce `require_tenant_access(...)` and filter SQLite queries by indexed `tenant_id`. Cross-tenant requests return `403 Forbidden`.
- **Preview Segregation:** Internal preview traffic is written to `preview_analytics_events` (`traffic_source="preview"`) and never counted in customer `analytics_events`.
- **Product Entitlements:** Product A endpoints require `review_manager`; Product B endpoints require `digital_card`. Unentitled access returns `403 Forbidden`.
- **Timezone & Date Filtering:** `routes.py` converts local `YYYY-MM-DD` `start_date`/`end_date` boundaries in the tenant's configured timezone (`Asia/Kolkata` default) into UTC epoch bounds `[start_ts, end_ts)`, and `get_analytics_summary()` groups hourly/daily/monthly buckets in that same `ZoneInfo` timezone.

---

## 4. Verification Evidence

### 4.1 Automated Backend & Frontend Checks
Executed after all final edits:
- **Backend Test Suite:** `.venv/bin/pytest Project_Files/Tests/` -> **1099 passed, 4 skipped** (`Project_Files/Tests/api/test_neutral_sentiment.py`), **0 failed** — including 7 isolated scenarios in `Project_Files/Tests/test_dashboard_data_integrity.py` covering all 12 audit scenarios plus handoff timing, session expiry, and chart distribution consistency.
- **Frontend Production Builds:**
  - `npm --prefix NastaGhar/frontend run build` -> **Passed** (`✓ built in 119ms`).
  - `npm --prefix Digital_Card/frontend run build` -> **Passed** (`✓ built in 81ms`).
- **Frontend Lint:** `npm --prefix NastaGhar/frontend run lint` (`oxlint`) -> **0 errors** (67 pre-existing unused-var/duplicate warnings).

### 4.2 Live Playwright Verification (Isolated Scratch Database)
Executed against an isolated scratch SQLite DB and temporary `DOCUMENTS_PATH` on `127.0.0.1:8019` / `127.0.0.1:5179`:
- `01_empty_tenant_overview.png`: Confirmed `0` QR sessions, `0` drafts, `0` Google clicks, `0.0%`, `0 total interactions`, and empty-state notices.
- `02_empty_tenant_analytics.png`: Confirmed `Peak window: No data yet` and `busiest day: No data yet` (no fabricated `13:00 – 14:00`, `Sunday`, or `5.0`).
- `03_active_tenant_overview.png`: Confirmed `2` QR sessions, `3` drafts, `1` deduplicated Google click, `50.0%` (`1 of 2 verified sessions reached Google`), `7 total interactions`, and chronological `Recent Activity`.
- `04_active_tenant_analytics.png`: Confirmed `2`, `3`, `1`, `50.0%` (`1 of 2 sessions`) in `Asia/Kolkata`.
- `05_product_b_overview.png`: Confirmed `Published Live`, `1` Published PDF (excluding unpublished draft PDF), and `2` Active Channels & Links.
- `06_api_error_state.png`: Intercepted `/api/reviews/analytics` with HTTP `500` and confirmed the error banner rendered with Retry button while `dashboard-kpi-grid` was completely hidden (`count === 0`).
- `07_master_admin_kpis.png`: Confirmed Master Admin KPIs (`5` Total Tenants, `5` Active, `0` Suspended, `2` Full Suite, `2` Review Only, `1` Card Only) matched the isolated DB rows.

---

## 5. Actual Nasta Ghar Read-Only Database Verification (`reviews.sqlite3`)

Inspected `Project_Files/Data/nasta-ghar/reviews.sqlite3` strictly in read-only mode (`sqlite3.connect("file:...?mode=ro", uri=True)`), without modifying customer records or exposing customer-sensitive data. Aggregate counts for `default_business` (in `Asia/Kolkata`) matched `ReviewService.get_analytics_summary()` 1-to-1 across all three reporting windows:

| Window | QR Sessions (`session_created`) | Drafts (`total_generations`) | Google Clicks (dedup sessions) | Conversion / Volume Ratio | Total Interactions (`heatmap == monthly == hourly == weekly`) | Status |
|---|---|---|---|---|---|---|
| **Last 7 Days** | `10` | `62` (`review_ideas_generated`) | `2` (from `3` redirect events) | `0.0%` verified (`eligible_generation_sessions=0`), `3.2%` Google Clicks / Drafts | `120` | **VERIFIED** |
| **Last 30 Days** | `24` | `90` (`review_ideas_generated`) | `3` (from `4` redirect events) | `0.0%` verified, `3.3%` Google Clicks / Drafts | `173` | **VERIFIED** |
| **All Time** (`2026-10-20` to `2026-12-05`) | `158` | `169` (`review_ideas_generated`) | `8` (`9` `google_maps_redirect` + `6` `google_review_link_opened`) | `0.0%` verified, `4.7%` Google Clicks / Drafts | `445` | **VERIFIED** |

- **Segregation Confirmed:** `45` rows in `preview_analytics_events` and `9` unassigned (`tenant_id IS NULL`) rows in `analytics_events` were strictly excluded from `default_business` totals (`445`). `private_tickets` count for `default_business` is `0`.
- **Recent Activity & Peak Metrics (7d):** `peak_usage_time = 16:00 – 17:00`, `busiest_day = Thursday`, `rating_overview = 3.4★` (`110` ratings), `recent_activity` (`10` items) matching latest recorded events in `Asia/Kolkata`.

---

## 6. Additional Integrity Checks & Remaining Limitations

1. **Review Draft Event Separation (`review_ideas_generated` vs `review_generation_completed`):**
   - `POST /api/reviews/ideas` emits `review_ideas_generated` (initial 3-idea generation). `POST /api/reviews/generate` is only triggered when the guest clicks *"Make it sound more natural"* (`CustomerReview.jsx:handleMakeNatural`) and emits `review_generation_completed`. They cannot double-fire for the same endpoint invocation, and `eligible_generation_sessions` deduplicates at the session level.
   - **Remaining Limitation:** `service.py:512` logs `review_ideas_generated` without forwarding `session_id` (recording `"anonymous"`). Consequently, sessions that complete only `/api/reviews/ideas` without calling `/api/reviews/generate` have `eligible_generation_sessions = 0` and display the explicitly labeled **Google Clicks / Drafts** volume ratio (`3.2%`) instead of a verified session-funnel conversion percentage.
2. **Google Click & Conversion Accuracy (**VERIFIED**):**
   - `google_clicks` deduplicates per valid `session_id` (excluding `anonymous`, `local-*`, and legacy aliases in the same session).
   - Verified conversion enforces `handoff_ts >= earliest_gen_ts` and `earliest_gen_ts <= session.expires_at`.
3. **Daily Activity Chart Consistency (**VERIFIED**):**
   - `sum(calendar_heatmap) == sum(monthly_trends) == sum(hourly_distribution) == sum(weekly_distribution)` holds across `7d`, `30d`, and `All Time` (`120`, `173`, `445` on actual Nasta Ghar data).
4. **Product B Engagement Metrics (**UNSUPPORTED**):**
   - Card views, PDF downloads, and link click counters are **UNSUPPORTED** (no event tracking exists) and are never fabricated; only live configuration/publication metrics (`Card Visibility`, `Published PDFs`, `Active Channels & Links`) are shown.

