# VRAJA AI — PRODUCT A OWNER PANEL
## Phase 1A: Architectural Open Questions, Dependencies & Decisions for Owner Approval

**Document:** `PRODUCT_A_OWNER_PANEL_PHASE_1A_OPEN_QUESTIONS.md`  
**Repository:** `tkacha467/Customer_Churn_Predection_NLP`  
**Scope:** Pre-Phase 1B Decisions & Unresolved Dependencies  
**Date:** November 27, 2026  
**Mode:** Strictly Read-Only  

---

## 1. Executive Context

During the Phase 1A discovery and verification process, the core architectural direction for simplifying the Product A Owner Panel into 6 minimal destinations was verified against actual code, routes, and backend tests.

However, moving into execution (Phase 1B and beyond) involves architectural tradeoffs, legacy file retirements, and product boundaries that require explicit product owner confirmation. This document outlines those open questions, categorized by their nature.

---

## 2. Decisions Requiring Product Owner Approval

### Decision 1: Formal Archival of `OwnerPortal.jsx`
- **Context:** `NastaGhar/frontend/src/components/OwnerPortal.jsx` (1,661 lines) is completely unimported in the active application tree. All owner routes (`/owner`) mount `UnifiedClientPortal.jsx`.
- **Finding:** The only feature present in `OwnerPortal.jsx` but missing from the modular views is the CSV export button calling `/api/reviews/analytics/export`.
- **Proposed Action:** Port the CSV export button to `ProductAReviewAnalytics.jsx`, and then move `OwnerPortal.jsx` into an archive location (e.g. `src/components/legacy/` or remove from active build while keeping git history).
- **Question for Owner:** Does the owner approve permanently retiring `OwnerPortal.jsx` once CSV export parity is verified in `ProductAReviewAnalytics.jsx`?

### Decision 2: Product B Navigation Segregation
- **Context:** In `UnifiedClientPortal.jsx`, three navigation items (`card-editor`, `card-links`, `card-publish`) render placeholder "coming soon" panels. The real Product B editor is a separate application mounted under `${VITE_PRODUCT_B_BASE_URL}/owner/:tenant/card`.
- **Proposed Action:** Remove the 3 placeholder items from the Product A sidebar. Replace them with a clean external launcher pill in `PortalHeader.jsx` labeled *"Card Studio ↗"* (visible only when the tenant has `digital_card` entitlement), invoking `navigateToProductB(tenantId, true)`.
- **Question for Owner:** Does the owner approve removing the 3 incomplete Product B sidebar placeholder tabs and replacing them with a header launcher?

### Decision 3: Canonical Boundary for Business Profile Fields
- **Context:** Business name, branch, and category currently exist in both `Review Setup` (`/api/businesses/{id}/config`) and `Business Profile` (`/api/businesses/{id}/shared-profile`).
- **Proposed Action:** Make `Business Profile` the sole location where business owners edit general identity (name, branch, description, phone, email, address, hours, logo). `Review Setup` will display business identity as read-only context with a link to Business Profile, focusing exclusively on review-specific controls (Google destination URL, Place ID test launcher, aspect chips, and preview).
- **Question for Owner:** Does the owner approve this strict separation between shared business identity and review-specific configuration?

---

## 3. Unverified External Dependencies

### Dependency 1: Real Staging Hostname for Cross-Product Redirection (`VITE_PRODUCT_B_BASE_URL`)
- **Status:** In local development, `navigateToProductB` defaults to `window.location.origin` or port 5174. In staging and production, cross-product navigation requires an environment variable `VITE_PRODUCT_B_BASE_URL` pointing to the canonical public hostname.
- **Verification Gap:** While local code handles fallback, the actual DNS hostnames and reverse-proxy routing rules for the staging environment (e.g. single domain with path routing `/b/...` vs. subdomain routing `card.domain.com`) must be confirmed during staging deployment.

### Dependency 2: Google Business Profile API OAuth Verification
- **Status:** Direct verification of published reviews via the official Google Business Profile API remains blocked pending Google OAuth developer verification.
- **Current State:** Review-flow link clicks (`google_review_link_clicked`) serve as the verified journey proxy, and data integrity disclaimers explicitly clarify that clicks do not represent published reviews.
- **Verification Gap:** External approval timeline for Google developer access is outside repository control.

---

## 4. Technical Risks That Cannot Be Resolved Through Code Inspection Alone

### Risk 1: Mobile Viewport Rendering on Real Physical Devices
- **Risk Description:** Automated tests (Playwright) verify DOM mounting and element existence at standard viewport dimensions (`375x667`). However, real physical mobile devices (iOS Safari with dynamic address bars, Android Chrome with virtual keyboards) frequently introduce layout quirks with sliding navigation drawers, bottom-anchored action bars, and modal overlays.
- **Mitigation Strategy:** Execute physical device testing on actual iOS and Android devices during Phase 3 UX polish before declaring mobile responsiveness complete.

### Risk 2: Client Session Expiration During Long Form Editing
- **Risk Description:** If an owner spends significant time editing business hours or typing aspect keywords and their HTTP-only session expires (or server restarts), submitting the form will return HTTP 401. Currently, `handleSessionExpired` redirects to the login screen, causing unsaved form state to be lost.
- **Mitigation Strategy:** Implement local component dirty-state caching (e.g. `sessionStorage` drafts) in Phase 3 so that an unexpected session expiration allows the user to re-authenticate without losing input.

---
*End of Open Questions Document.*
