# VAJRA AI — PRODUCT A OWNER PANEL
## Phase 1A: Final Architecture, Feature Simplification & Redesign Planning

**Document:** `PRODUCT_A_OWNER_PANEL_PHASE_1A_VERIFICATION.md`  
**Repository:** `tkacha467/Customer_Churn_Predection_NLP`  
**Scope:** Product A Client-Side Owner Portal (`NastaGhar/frontend/`)  
**Mode:** Strictly Read-Only Investigation & Architectural Planning  
**Date:** November 27, 2026  
**Status:** Pre-Execution Architecture & Design Specification  

---

## 1. Executive Summary

### 1.1 Purpose & Problem Statement
The VAJRA AI Product A Owner Panel is designed to empower local business owners (starting with restaurant operators) to monitor customer feedback, optimize review generation journeys, and manage customer sentiment. 

A thorough investigation of the existing UI and codebase demonstrates several key architectural and usability shortcomings:
1. **Unfinished & Inconsistent Form Styling:** Varying input radii, mismatched font sizes, and unstyled raw HTML elements sitting alongside polished card primitives.
2. **Poor Information Hierarchy in Analytics:** Visual clutter where every metric (hourly, weekly, monthly, seasonal, festival, ratings) competes with equal weight, lacking collapsible executive summaries.
3. **Underpowered Dashboard Overview:** The landing screen provides high-level counts but lacks actionable operational context (e.g., trend directions, anomaly warnings, or day-over-day changes).
4. **Excessive Empty Space in Private Inbox:** Low ticket volume leaves massive white space with vertically stacked action buttons and no compact visual summary.
5. **Overlapping Profile & Settings:** Business profile metadata is split across `Setup`, `Shared Profile & Logo`, and `Settings & Security`, confusing owners on where canonical updates live.
6. **Placeholder Screens in Core Navigation:** Product B modules (`card-editor`, `card-links`, `card-publish`) render placeholder "coming soon" cards in the main navigation, creating an unfinished enterprise impression.
7. **Architectural Duality:** An active modular shell ([UnifiedClientPortal.jsx](file:///Volumes/D-Drive/Developer/Customer_Churn_Predection_NLP/NastaGhar/frontend/src/components/portal/UnifiedClientPortal.jsx)) sits in `/owner`, while an unimported 1,661-line legacy monolith ([OwnerPortal.jsx](file:///Volumes/D-Drive/Developer/Customer_Churn_Predection_NLP/NastaGhar/frontend/src/components/OwnerPortal.jsx)) remains in the tree with divergence in CSV export and language configuration.

### 1.2 Core Strategic Direction
We adopt a **modern, minimal SaaS philosophy** focused strictly on business value:
- **Consolidate on the Modular Unified Shell (`UnifiedClientPortal.jsx`)**: Retire the unimported legacy monolith `OwnerPortal.jsx` while cherry-picking its CSV export capability.
- **Simplify Navigation to 6 Essential Destinations**: Dashboard, Review Setup, Analytics, Feedback Inbox, Business Profile, Account & Security.
- **Enforce Clean Cross-Product Boundaries**: Product B placeholder routes are removed from the Product A navigation tree. Product B will be accessed via a clean header switcher or separate launcher when entitled.
- **Preserve & Refine VAJRA AI Heritage Identity**: Maintain Warm Ivory (`#F5F3EC`), Deep Emerald (`#174D3A`), and Muted Gold (`#C6A66B`), replacing ad-hoc inline styles with a unified design token system.

---

## 2. Canonical Portal Recommendation

### 2.1 The Two Existing Implementations
1. **Legacy Monolith (`OwnerPortal.jsx` — 1,661 lines)**:
   - Self-contained login gate, canvas animation scene (`NastaGharRestaurantScene`), local state management.
   - Contains manual language toggles (unpersisted to backend) and CSV export logic.
   - **Crucial Finding**: `OwnerPortal.jsx` is **completely unimported** in the active `NastaGhar/frontend/src/App.jsx`. It exists only as dead code / staging reference artifact.
2. **Modular Unified Portal (`UnifiedClientPortal.jsx` + `product_a/*` — 4,873 lines total)**:
   - Officially mounted in `App.jsx` under `PortalSessionProvider` and `PortalAuthGate` for route `/owner`.
   - Backed by automated regression tests (`test_phase3_2_portal_shell.py`, `test_phase4_product_a_integration.py`, `test_multi_industry_owner_portal.py`).
   - Cleanly delegates to modular subviews (`ProductAReviewSetup.jsx`, `ProductAReviewAnalytics.jsx`, `ProductAPrivateInbox.jsx`, `SharedBusinessProfileView.jsx`).

### 2.2 Recommendation: Modular Shell as Canonical Standard
`UnifiedClientPortal.jsx` is the **canonical, permanent client portal architecture**. 
- It natively supports tenant switching, HTTP-only session cookies, multi-industry terminology (`useIndustryConfig`), and role-based permissions (`owner`, `manager`, `staff`).
- `OwnerPortal.jsx` must be formally deprecated. Its only missing feature—the CSV export button—will be ported to `ProductAReviewAnalytics.jsx` in Phase 1B.

---

## 3. Route and Deployment Dependencies

### 3.1 Routing Matrix in `App.jsx`

| Route / Parameter | Active Component | Purpose | Target Action in Redesign |
|---|---|---|---|
| `/owner` | `<UnifiedClientPortal />` | Primary client owner portal | **Preserve & Enhance as Canonical** |
| `/owner/:tenant_id` | `<UnifiedClientPortal />` | Direct deep-link to tenant workspace | **Preserve** |
| `/admin` | `<VajraAdmin />` | Platform super-admin (tenants, billing) | **Preserve untouched** |
| `/b/:tenant/review` | `<CustomerReview />` | Diner-facing review assistant | **Preserve untouched** |
| `/portal` | Unmounted in `App.jsx` (previously `OwnerPortal`) | Legacy single-restaurant route | **Redirect permanently to `/owner`** |

### 3.2 Automated Test Invariants
Inspection of `Project_Files/Tests/frontend/`:
- `test_phase3_2_portal_shell.py` asserts that `UnifiedClientPortal.jsx` synchronizes with URL query params and enforces entitlement route guards.
- `test_multi_industry_owner_portal.py` asserts the existence of tabs: `overview`, `reviews-setup`, `reviews-analytics`, `reviews-inbox`, `settings`.
- `test_phase4_product_a_integration.py` verifies that manual language toggles are removed from `ProductAReviewSetup.jsx` (Decision 2.1).

**Critical Constraint:** The proposed 6 navigation items must map directly to the internal tab keys expected by automated test suites to avoid test regressions.

---

## 4. Full Feature-Parity Matrix

| Feature / Capability | Legacy Monolith (`OwnerPortal.jsx`) | Modular Shell (`UnifiedClientPortal.jsx`) | Final Recommendation |
|---|---|---|---|
| **Authentication & Gate** | Local Turnstile in component | Centralized in `PortalAuthGate.jsx` | **Preserve Centralized Gate** |
| **Tenant Switching** | Not supported (single tenant) | Dynamic dropdown via `PortalSidebar.jsx` | **Preserve Dynamic Dropdown** |
| **KPI Metric Cards** | 5 cards (Home tab) | Overview cards + Analytics KPI grid | **Consolidate on Dashboard** |
| **Peak Hour / Busiest Day** | Calculated in Home tab | Included in `ProductAReviewAnalytics.jsx` | **Elevate to Dashboard Summary** |
| **2D Dining Canvas Scene** | Present (`NastaGharRestaurantScene`) | Excluded | **Retire (Excess weight for SaaS)** |
| **Google Review URL & Test** | Present in Setup | Present in `ProductAReviewSetup.jsx` | **Preserve & Modernize** |
| **Aspect Keywords Management**| Supported | Supported via `useIndustryConfig` | **Preserve Industry Presets** |
| **Accent Color Picker** | Supported | Supported | **Preserve with WCAG Contrast Check** |
| **Review Languages Toggles** | Manual checkboxes (unpersisted) | Auto-detection (Decision 2.1) | **Preserve Auto-Detection (Remove manual)** |
| **24-Hr Timezone Chart** | Present in Activity | Present in `ProductAReviewAnalytics.jsx` | **Preserve with Clean CSS Bar Chart** |
| **Weekly / Monthly Trends** | Present in Activity | Present in `ProductAReviewAnalytics.jsx` | **Preserve & Group** |
| **Seasonal & Festival Analysis**| Present in Activity | Present in `ProductAReviewAnalytics.jsx` | **Preserve with Baseline Disclosures** |
| **CSV Export Functionality** | Present (`/api/reviews/analytics/export`) | Missing | **Port to `ProductAReviewAnalytics.jsx`** |
| **Data Integrity Disclaimers** | Present | Present | **Mandatory Invariant — Preserve** |
| **Private Feedback Listing** | Present in Feedback tab | Present in `ProductAPrivateInbox.jsx` | **Preserve & Modernize** |
| **Ticket Status Transitions** | `OPEN`, `ESCALATED`, `RESOLVED` | `OPEN`, `ESCALATED`, `RESOLVED` | **Preserve Backend PATCH Calls** |
| **Internal Staff Notes** | Basic textarea | Basic textarea | **Preserve (Lightweight note field)** |
| **Shared Business Profile** | Inlined in Setup | Dedicated `<SharedBusinessProfileView />` | **Centralize in Business Profile Destination** |
| **Password Management** | Present in Settings | Present in Settings | **Preserve in Account & Security** |
| **Product B Placeholders** | None | 3 placeholder tabs (`card-*`) | **Remove from Product A Sidebar** |

---

## 5. Recommended Minimal Navigation

We eliminate sidebar clutter, remove unfinished placeholders, and collapse overlapping settings into **6 clear, high-value destinations**:

```
VAJRA AI CLIENT PORTAL
├── 1. Dashboard         (Internal ID: 'overview')
│      └── Executive KPI summary, active review status, quick alerts, recent activity.
├── 2. Review Setup      (Internal ID: 'reviews-setup')
│      └── Google Maps review destination, Place ID test launcher, aspect chips, flow preview.
├── 3. Analytics         (Internal ID: 'reviews-analytics')
│      └── Engagement trends, hourly/weekly distributions, rating breakdown, CSV export.
├── 4. Feedback Inbox    (Internal ID: 'reviews-inbox')
│      └── Private customer complaints, status tracking (Open/Escalated/Resolved), internal notes.
├── 5. Business Profile  (Internal ID: 'profile')
│      └── Canonical business name, branch, phone, address, operating hours, logo.
└── 6. Account & Security(Internal ID: 'settings')
       └── Tenant credentials, membership role badge, password change, sign out.
```

### Mapping to Existing Test Expectations
- `test_multi_industry_owner_portal.py` expects: `overview`, `reviews-setup`, `reviews-analytics`, `reviews-inbox`, `settings`.
- `profile` already exists as a functional route handled in `UnifiedClientPortal.jsx`.
- Moving `profile` out from being an obscure sub-card in Settings into a dedicated navigation item satisfies the 6-destination target while keeping 100% of the internal tab identifiers and test assertions intact.

---

## 6. Feature Retention, Merge, Removal, and Defer Decisions

### 6.1 Features to RETAIN (High Business Value)
1. **Google Review Destination URL & Instant Test Launcher:** Business owners must verify their Google Maps redirect destination.
2. **Dynamic Industry Aspect Chips:** Powered by `useIndustryConfig.js`, enabling one portal to serve dining, hospitality, retail, and fitness.
3. **24-Hour Timezone-Accurate Charting:** Crucial for restaurant owners to identify when lunch and dinner patrons generate drafts.
4. **Accessible Rating Distribution (5★ to 1★):** Clear visual breakdown of customer sentiment.
5. **Private Feedback Resolution Lifecycle:** `OPEN` -> `ESCALATED` -> `RESOLVED` transition flow via `PATCH /api/reviews/private-tickets/{id}/status`.
6. **Data Integrity Disclaimers:** Invariant compliance (disclosing digital interactions vs. dining footfall; link clicks vs. confirmed reviews).
7. **CSV Analytics Export:** Downloadable data for accountant/operations records with formula injection protection.

### 6.2 Features to MERGE (Eliminating Redundancy)
1. **Merge Business Profile Information:**
   - *Current State:* Business name, branch, category, and description are edited in `Review Setup`, while phone, address, social links, and operating hours are edited in `Shared Profile`.
   - *Decision:* Review Setup will focus strictly on *Review-specific* parameters (Google URL, Place ID, review keywords, preview, accent color). All general business metadata (name, address, phones, operating hours, logo) will reside exclusively in the **Business Profile** destination.
2. **Merge Identity Badges:**
   - Remove redundant tenant ID displays across multiple cards; consolidate into the sidebar tenant switcher and Account & Security screen.

### 6.3 Features to REMOVE (Eliminating Clutter & Confusion)
1. **Remove Product B Placeholder Tabs (`card-editor`, `card-links`, `card-publish`):**
   - Incomplete placeholder screens inside Product A's navigation degrade the perceived quality of the SaaS platform.
   - Entitled tenants will switch to Product B via a dedicated header switcher or launch button.
2. **Retire Animated 2D Canvas Scene (`NastaGharRestaurantScene`):**
   - The heavy 2D canvas simulation from `OwnerPortal.jsx` is single-restaurant specific (NastaGhar) and adds unnecessary DOM overhead.
3. **Formal Retirement of `OwnerPortal.jsx`:**
   - Deprecate the 1,661-line unimported monolith after porting its CSV export button to `ProductAReviewAnalytics.jsx`.

### 6.4 Features to DEFER (Future Enhancements)
1. **Direct In-Portal Email/SMS Guest Replies:** Defer until verified email (SMTP) and SMS gateway delivery infrastructure is formally provisioned.
2. **Bulk Ticket Actions (Multi-select):** Defer until tenant ticket volumes warrant bulk batching. Real data indicates daily ticket counts are manageable individually.
3. **Google Business Profile OAuth Integration:** Defer confirmed published review scraping until official Google API credentials are authorized.

---

## 7. Existing Design System & Green Theme Assessment

### 7.1 Evaluation of the VAJRA AI Color System
The official VAJRA AI palette codified in `NastaGhar/frontend/src/components/admin/tokens.js` and `AdminDesignSystem.css` comprises:
- **Warm Ivory (`#F5F3EC`):** Page background canvas. Warm, approachable, avoids harsh pure white glare.
- **Deep Emerald (`#174D3A`):** Primary branding, active navigation, primary action buttons. Distinctive luxury heritage tone.
- **Muted Gold (`#C6A66B`):** Accent badges, premium highlights, subtle borders.
- **Forest Charcoal (`#26352D`):** Primary text and prominent headings. High legibility without jet-black harshness.
- **Pure White (`#FFFFFF`):** Elevated cards, input fills, dropdown panels.
- **Soft Sage (`#DCE5DD`):** Subtle hover states, secondary button fills.

### 7.2 Theme Recommendation: Preserve and Refine
**We strongly recommend PRESERVING the existing Green and Ivory identity.**  
- **Reasoning:** The Deep Emerald and Warm Ivory combination gives VAJRA AI a refined, trustworthy, and premium aesthetic that stands out from generic blue enterprise SaaS dashboards.
- **Required Refinement:** The problem in the current UI is *not* the color palette; it is the **inconsistent execution**:
  - Legacy components use ad-hoc Tailwind/hex colors (`#2d3748`, `#edf2f7`) instead of CSS variables.
  - Form inputs have inconsistent corner radii (some 8px, some 12px, some unrounded).
  - Cards have disparate drop-shadows.
- **Action Plan:** Refactor all Product A views to strictly consume variables from `AdminDesignSystem.css` (`var(--vajra-emerald)`, `var(--vajra-ivory)`, `var(--vajra-border)`).

---

## 8. Screen-by-Screen Redesign Priorities

### 8.1 Destination 1: Dashboard (`overview`)
- **Primary Goal:** Instant visibility into review performance and operational highlights.
- **Components to Retain & Refine:**
  1. *Welcome Header:* Clean greeting with business name, category badge, and active branch.
  2. *Performance Metric Cards (4 cards):* Total AI Drafts Generated, Google Review Link Clicks, Average Rating, Feedback Tickets.
  3. *Operational Highlights:* Peak review generation hour window and Busiest day of week pills.
  4. *Quick Action Launcher:* One-click button to open customer review flow preview.
  5. *Recent Activity Timeline:* Clean, chronological feed of the latest 5-8 customer events with clear status icons.

### 8.2 Destination 2: Review Setup (`reviews-setup`)
- **Primary Goal:** Frictionless configuration of review generation parameters.
- **Components to Retain & Refine:**
  1. *Google Destination Card:* Input field for Google Review Link / Place ID with an inline "Test Destination ↗" button.
  2. *Industry & Aspects Card:* Industry classification dropdown and interactive topic keyword chips (with ability to add custom chips or restore industry defaults).
  3. *Brand Theme Card:* Primary accent color selector with preset brand swatches and WCAG AA contrast badge.
  4. *Live Review Preview Modal:* Interactive iframe simulating the diner review flow on mobile.
  5. *Language Resolution Note:* Clear informational banner stating: *"Customer review assistant automatically supports English, Hindi, and Gujarati based on diner preference."*

### 8.3 Destination 3: Analytics (`reviews-analytics`)
- **Primary Goal:** Actionable understanding of customer review generation trends.
- **Components to Retain & Refine:**
  1. *Executive Summary Row:* Lifetime scans, draft generation rate, and Maps redirect conversion %.
  2. *Usage Patterns (Tabbed/Card Grouping):* 24-hour hourly distribution in local timezone (`Asia/Kolkata`) and 7-day weekly breakdown.
  3. *Customer Sentiment:* 5★ to 1★ star breakdown with accessible progress bars.
  4. *Seasonal & Festival Comparisons:* Indian festival volume comparisons with explicit historical data baseline disclosures.
  5. *Export Action:* Prominent "Export CSV Report" button anchored to the top-right header.
  6. *Mandatory Disclaimers:* Subtle footer alert disclaiming footfall representation and unconfirmed Google reviews.

### 8.4 Destination 4: Feedback Inbox (`reviews-inbox`)
- **Primary Goal:** Fast, organized resolution of negative customer experiences.
- **Components to Retain & Refine:**
  1. *Filter Segmented Control:* `All`, `Open`, `Escalated`, `Resolved` with live count badges.
  2. *Ticket Cards:* Compact card layout showing Star Rating, Aspect Tags, Customer Note, Table/Location, Timestamp, and Guest Contact info.
  3. *Action Buttons:* Clear, horizontal pill buttons (`Mark Escalated`, `Mark Resolved`, `Reopen`).
  4. *Internal Notes Drawer:* Clean expandable text area to record internal staff resolution notes.
  5. *Empty State:* Meaningful, well-designed illustration when inbox has zero complaints ("All customer feedback has been addressed!").

### 8.5 Destination 5: Business Profile (`profile`)
- **Primary Goal:** Single source of truth for business contact details and location.
- **Components to Retain & Refine:**
  1. *Basic Info:* Legal name, trading name, branch, business category.
  2. *Contact & Location:* Phone, email, street address, landmark, postal code.
  3. *Brand Assets:* Logo upload / preview.
  4. *Operating Hours:* Day-of-week schedule with structured open/close times.
  5. *Social Channels:* Instagram, Facebook, WhatsApp, and Website links.

### 8.6 Destination 6: Account & Security (`settings`)
- **Primary Goal:** Secure account credentials and session management.
- **Components to Retain & Refine:**
  1. *Account Metadata:* Current login email, tenant identifier, membership role (`Owner`, `Manager`, `Staff`).
  2. *Password Update Form:* Current password, new password, confirm password with validation feedback.
  3. *Session Management:* "Sign Out" button terminating active HTTP-only session cookie.

---

## 9. Product B Boundary & Cross-Product Navigation

### 9.1 The Separation Standard
- Product A (Google Review Assistant) and Product B (Digital Business Card) share the canonical business profile and backend authentication, but represent distinct product workflows.
- In `UnifiedClientPortal.jsx`, Product B currently renders 3 placeholder panels (`card-editor`, `card-links`, `card-publish`).

### 9.2 Navigation Decision
- **Remove Product B Tabs from Product A Sidebar:** When the user is working inside Product A, the sidebar should display exclusively Product A tools and shared administration.
- **Product Switcher in Header:** If a tenant has `digital_card` entitlement, `PortalHeader.jsx` already features a "Preview Digital Card" action and can house a clean "Switch to Digital Card Studio ↗" link that directs the user to Product B (`navigateToProductB(tenantId)`).
- **Zero Impact on Product B:** No source code or tests in `Digital_Card/` will be touched.

---

## 10. Backend and Authorization Impact

### 10.1 Required Backend Changes
**Zero backend API modifications are required.**  
All 6 proposed destinations map cleanly to existing, verified FastAPI endpoints:
- `GET /api/auth/session` (Session & Entitlements)
- `POST /api/auth/change-password` (Security)
- `GET /api/businesses/{id}/review-link` & `PUT /api/businesses/{id}/config` (Review Setup)
- `GET /api/reviews/analytics` & `GET /api/reviews/analytics/export` (Analytics & CSV)
- `GET /api/reviews/private-tickets` & `PATCH /api/reviews/private-tickets/{id}/status` (Inbox)
- `GET /api/businesses/{id}` & `PUT /api/businesses/{id}` (Shared Profile)

### 10.2 Role Permissions Matrix

| Destination | Required Role | Behavior for Insufficient Role |
|---|---|---|
| **Dashboard** | `staff`, `manager`, `owner` | Accessible to all tenant members |
| **Review Setup** | `owner` / Platform Admin | Viewable by `manager`/`staff`, but form inputs disabled (`read-only`) |
| **Analytics** | `staff`, `manager`, `owner` | Accessible to all tenant members |
| **Feedback Inbox**| `manager`, `owner` | Hidden or access-blocked with 403 notice for `staff` role |
| **Business Profile**| `owner` / Platform Admin | Form inputs disabled for non-owners |
| **Account & Security**| Any authenticated user | Password change applies to current logged-in user |

---

## 11. Phase 1B Consolidation Task List

When Phase 1B begins, execution will proceed in small, verifiable steps:

1. **Step 1: Port CSV Export to `ProductAReviewAnalytics.jsx`**
   - Add the "Export CSV" button to `ProductAReviewAnalytics.jsx` calling `/api/reviews/analytics/export`.
   - Verify file download and sanitization headers.
2. **Step 2: Streamline Sidebar Navigation in `PortalSidebar.jsx`**
   - Update navigation items to the 6 canonical destinations (`overview`, `reviews-setup`, `reviews-analytics`, `reviews-inbox`, `profile`, `settings`).
   - Remove placeholder Product B sidebar tabs (`card-editor`, `card-links`, `card-publish`).
   - Add clean Product B switcher pill in header for entitled tenants.
3. **Step 3: Consolidate Shared Profile Editing**
   - Remove duplicate basic fields from `ProductAReviewSetup.jsx` that belong strictly in `SharedBusinessProfileView.jsx`.
   - Add a direct link in Setup pointing to Business Profile for canonical business edits.
4. **Step 4: Formal Deprecation of `OwnerPortal.jsx`**
   - Archive or remove the unimported 1,661-line file, updating documentation.
5. **Step 5: Verify Automated Test Suite**
   - Run `.venv/bin/pytest Project_Files/Tests/` and frontend builds to confirm zero regressions.

---

## 12. Full Phased Redesign Roadmap

```
Phase 1A: Architecture & Simplification Plan (THIS PHASE - COMPLETED)
  └── Establish 6 canonical destinations, feature parity, and green theme standard.

Phase 1B: Architectural Consolidation & Parity
  └── Port CSV export button to ProductAReviewAnalytics.
  └── Streamline sidebar to 6 clean destinations; remove Product B placeholders.
  └── Consolidate profile editing boundaries.

Phase 2: Modern Minimal UI & Design Token Standardization
  └── Refactor all component styles to use CSS variables from AdminDesignSystem.css.
  └── Standardize form inputs, button states, and card surfaces across all 6 views.
  └── Eliminate hardcoded inline styles.

Phase 3: Screen-by-Screen UX & Usability Enhancements
  └── Dashboard: Add trend direction badges and structured recent activity timeline.
  └── Review Setup: Inline Google URL validation and live preview synchronization.
  └── Analytics: Clean grouping of charts; mobile-responsive heatmap grid.
  └── Feedback Inbox: Compact card layout with inline status update actions and empty state.

Phase 4: Verification, Polish & Performance
  └── End-to-end user workflow verification on desktop and mobile viewports.
  └── Full test suite verification across backend, frontend, and build pipelines.
```

---

## 13. Acceptance Criteria for Each Phase

- **Phase 1B Acceptance:**
  - Sidebar renders exactly 6 navigation items.
  - Zero placeholder screens accessible in Product A navigation.
  - CSV export button operational in `ProductAReviewAnalytics.jsx`.
  - All 746 backend tests pass cleanly. Both frontend builds succeed.
- **Phase 2 Acceptance:**
  - Zero hardcoded color hex codes in component files; all consume `tokens.js` / `AdminDesignSystem.css`.
  - Consistent 8px/12px border radii and typography scale across all screens.
- **Phase 3 Acceptance:**
  - Setup screen validates Google Maps URLs with instant visual indicator.
  - Analytics charts render responsively without horizontal overflow on 360px viewports.
  - Inbox cards display action buttons in compact horizontal layout.
- **Phase 4 Acceptance:**
  - 100% test pass rate with zero skips.
  - Lighthouse accessibility and performance score > 90 for the Owner Portal.

---

## 14. Technical and Regression Risks

1. **Risk: Test Breakage from Navigation Key Renaming**
   - *Mitigation:* We preserve exact internal string keys (`overview`, `reviews-setup`, `reviews-analytics`, `reviews-inbox`, `profile`, `settings`) so existing test assertions in `test_multi_industry_owner_portal.py` and `test_phase3_2_portal_shell.py` remain valid.
2. **Risk: Product B Entitlement Confusion**
   - *Mitigation:* Tenants entitled to Product B will see a clear header launcher directing to `navigateToProductB()`. No Product B code or capability is disabled.
3. **Risk: Data Loss on Profile Merge**
   - *Mitigation:* Business profile data uses the shared `/api/businesses/{id}` endpoints. No fields are deleted; they are simply presented in their canonical home.
4. **Risk: QR Code Invariant Violation**
   - *Mitigation:* We strictly uphold the rule that client-facing QR code controls are never introduced into the Owner Portal.


---

## 15. Phase 1A Corrections and Final Decisions

### 15.1 Legacy Portal Retirement & `/portal` Dependency Verification
- **Router Audit:** Verification of `NastaGhar/frontend/src/App.jsx` confirms that `/portal` is **not registered** in any active client-side router or route detection block (`getInitialView()`). Any browser request to `/portal` currently falls through to `'customer'` (the public customer review flow).
- **Source Dependencies:** `OwnerPortal.jsx` is an unimported source file in `src/components/`. There are zero dynamic imports (`React.lazy` or `import()`) referencing it in either `NastaGhar` or `Digital_Card`.
- **Test Dependencies:** Active automated test suites (`test_phase3_2_portal_shell.py`, `test_phase4_product_a_integration.py`, `test_multi_industry_owner_portal.py`) test `UnifiedClientPortal.jsx` and modular components exclusively. No automated test imports `OwnerPortal.jsx`.
- **Deployment Status:** `OwnerPortal.jsx` exists only as a historical artifact and in the frozen `Project_Files/Staging_Deployment/` snapshot.
- **Decision:** Do NOT create blind route redirects. Preserve Git history and archive `OwnerPortal.jsx` into an internal archive directory only after Phase 1B ports the CSV export feature to `ProductAReviewAnalytics.jsx` and client owner sign-off is granted.

### 15.2 Business Profile vs. Review Setup: Field-Level Ownership Matrix

| Field | Data Ownership Category | Backend Storage Model / DB Table | Primary API Endpoint | View Destination |
|---|---|---|---|---|
| **Business Display Name** | Canonical Shared Identity | `business_profiles.display_name` | `/api/businesses/{id}/shared-profile` | **Business Profile** |
| **Branch Name** | Canonical Shared Identity | `business_profiles.branch_name` | `/api/businesses/{id}/shared-profile` | **Business Profile** |
| **Industry Classification** | Cross-cutting Foundation | `tenants.industry_id`, `business_industry_configs` | `/api/businesses/{id}/industry-config` | **Shared / Setup View** |
| **Business Subcategory** | Cross-cutting Industry | `business_industry_configs.subcategory` | `/api/businesses/{id}/industry-config` | **Review Setup** |
| **Google Review URL** | Product A Review Config | `tenants.google_review_url` | `/api/businesses/{id}/config` | **Review Setup** |
| **Google Place ID** | Product A Review Config | Derived & validated in `google_reviews.py` | `/api/businesses/{id}/config` | **Review Setup** |
| **Aspect Keywords (Topics)**| Product A Review Config | `business_industry_configs.effective_topics` | `/api/businesses/{id}/config` | **Review Setup** |
| **Accent Theme Color** | Shared Presentation | `business_profiles.brand_accent`, `tenants.primary_accent` | `/api/businesses/{id}/config` | **Review Setup / Profile** |
| **Business Description** | Canonical Shared Identity | `business_profiles.description` | `/api/businesses/{id}/shared-profile` | **Business Profile** |
| **Phone & Email** | Canonical Shared Identity | `business_profiles.phone_number`, `email` | `/api/businesses/{id}/shared-profile` | **Business Profile** |
| **Physical Address & Map** | Canonical Shared Identity | `business_profiles.address`, `map_url` | `/api/businesses/{id}/shared-profile` | **Business Profile** |
| **Operating Hours** | Canonical Shared Identity | `business_profiles.opening_hours` | `/api/businesses/{id}/shared-profile` | **Business Profile** |
| **Brand Logo & Social Links**| Canonical Shared Identity | `business_profiles.logo_path`, `website_url` | `/api/businesses/{id}/shared-profile/logo` | **Business Profile** |

*Architectural Invariant:* Industry classification (`industry_id`) is a cross-cutting foundation managed via `useIndustryConfig.js`. It dictates dynamic terminology across both review generation and shared profile categorization and must remain accessible to the Review Setup workflow.

### 15.3 Product B Navigation Verification
- **Existing Header Action:** In `PortalHeader.jsx`, `onPreviewCard` calls `navigateToProductB(businessId, false)`, which redirects to `/b/:tenantId/card` (the **Public Card Preview**).
- **Sidebar Placeholder Actions:** The sidebar items `card-editor`, `card-links`, and `card-publish` currently render static in-page placeholder panels stating: *"Product B embedded component integration (Phase 5 target)"*.
- **Actual Product B Studio Route:** In `App.jsx`, `navigateToProductB(tenantId, true)` is configured to navigate to `${VITE_PRODUCT_B_BASE_URL}/owner/${tenantId}/card` (the dedicated standalone Product B card editor).
- **Decision:** Remove the 3 placeholder tabs (`card-editor`, `card-links`, `card-publish`) from the Product A sidebar to eliminate incomplete UI states. When a tenant has the `digital_card` entitlement, provide a clean external launcher pill in `PortalHeader.jsx`: *"Card Studio ↗"*, which invokes `navigateToProductB(tenantId, true)`.

### 15.4 Multilingual Review Generation Verification
- **Actual Implementation:** Review generation natively supports English, Hindi, and Gujarati.
- **Frontend Detection:** `CustomerReview.jsx` uses `detectBrowserLanguage()` to inspect `navigator.languages` and dynamically set the customer interface language and review synthesis target.
- **Backend Script Fidelity:** `backend/app/api/service.py` (`validate_script_fidelity`) actively inspects generated drafts for Unicode script compliance:
  - Gujarati: Enforces characters in the Unicode range `0x0A80` to `0x0AFF`.
  - Hindi: Enforces characters in the Devanagari range `0x0900` to `0x097F`.
  - Fallback: If native Unicode characters are missing or sparse, the backend automatically invokes `humanize_review_draft()` from `prompts.py` to enforce script-compliant templates.
- **Why Manual Toggles Were Removed:** In `OwnerPortal.jsx`, manual language checkboxes were unpersisted local state (never sent in the payload to `/api/businesses/{id}/config`). Decision 2.1 in `test_phase4_product_a_integration.py` explicitly removed manual toggles because the system auto-adapts to customer language preference without requiring restaurant owners to manually toggle checkboxes.

### 15.5 Verified Role-Based Authorization Matrix

| Destination | Frontend Route Key | Frontend Role Guard | Backend Endpoint | Backend Dependency Guard | Enforcement Policy |
|---|---|---|---|---|---|
| **Dashboard** | `overview` | Accessible to all tenant members | `GET /api/reviews/analytics` | `require_tenant_access("staff")` | Full access for Staff, Manager, Owner |
| **Review Setup** | `reviews-setup` | Read-only for `staff`/`manager`; editable for `owner` | `POST /api/businesses/{id}/config` | `require_tenant_access("owner")` | Owner required for mutations; 403 for Staff/Manager |
| **Analytics** | `reviews-analytics` | Accessible to all tenant members | `GET /api/reviews/analytics`<br>`GET /reviews/analytics/export` | `require_tenant_access("staff")` | Full access for Staff, Manager, Owner |
| **Feedback Inbox** | `reviews-inbox` | Blocked banner for `staff`; accessible to `manager`/`owner` | `GET /api/reviews/private-tickets`<br>`PATCH /private-tickets/{id}/status` | `require_tenant_access("manager")` | Staff blocked with 403; Manager/Owner full access |
| **Business Profile**| `profile` | Read-only for `staff`/`manager`; editable for `owner` | `GET /businesses/{id}/shared-profile`<br>`PUT /businesses/{id}/shared-profile` | `require_tenant_access("staff")` (Read)<br>`require_tenant_access("owner")` (Write) | Owner required to update profile or logo |
| **Account & Security**| `settings` | Accessible to logged-in user | `POST /api/auth/change-password` | Session cookie verification | Applies to currently authenticated user |

*Security Invariant:* Frontend role guards serve solely as UX conveniences (disabling controls or showing warning notices). Security is strictly enforced by FastAPI dependencies on the backend, which return HTTP 403 Forbidden on any unauthorized mutation.

### 15.6 Corrected Test Acceptance Criteria
Blanket "zero skips" requirements are removed. Skips must be explicitly recorded and justified by environmental boundaries:

- **Verified Backend Baseline:**
  - Total tests collected: 750
  - Passed: **746**
  - Failed: **0**
  - Errors: **0**
  - Justified Skips: **4**
    1. `test_profile_and_document_apis.py:700`: Windows symlink creation requiring OS administrator privileges.
    2. `test_phase2_schema_migration.py:788`: Production database migration check skipped in ephemeral/local test DB environments.
    3. `test_phase_a6_3_staging_gate.py:295`: Staging gate skipped when headless Chromium binary is absent.
    4. `test_phase_a6_4_final_verification.py:392`: Final verification skipped when headless Chromium binary is absent.
- **Frontend Acceptance:**
  - `NastaGhar/frontend`: Production build (`npm run build`) must succeed with zero errors.
  - `Digital_Card/frontend`: Production build (`npm run build`) must succeed with zero errors.

### 15.7 Pragmatic Design System Refinement
- **Theme Commitment:** Retain Warm Ivory (`#F5F3EC`), Deep Emerald (`#174D3A`), and Muted Gold (`#C6A66B`).
- **Pragmatic Scope:** Do not attempt repository-wide elimination of every literal hex code. Focus specifically on:
  1. Standardizing shared controls in `NastaGhar/frontend/src/components/admin/common/*`.
  2. Ensuring high contrast (WCAG AA) for all text and interactive buttons.
  3. Consistent 8px/12px border radii and spacing tokens across the 6 Product A destinations.

---
*End of Verification & Planning Specification.*
