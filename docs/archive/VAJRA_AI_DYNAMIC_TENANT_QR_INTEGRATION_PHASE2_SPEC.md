# VAJRA AI — DYNAMIC TENANT URL & QR INTEGRATION ARCHITECTURAL SPECIFICATION
**Document Reference:** `VAJRA-PHASE2-ARCH-SPEC-002` (Revised Edition)  
**Classification:** System Architecture, Security Specification & Implementation Plan  
**Status:** Approved Architectural Direction — Ready for Phase 2 Implementation  
**Audited Repositories:**
1. **Main SaaS Platform:** `tkacha467/Customer_Churn_Predection_NLP` (Local: `/Volumes/D-Drive/Developer/Customer_Churn_Predection_NLP`)
2. **Standalone QR Management System:** `https://github.com/Isha9656/QR_Code` (Local: `/Volumes/D-Drive/Developer/QR system`)

---

## ARCHITECTURAL STATUS & STATUS TAXONOMY

To prevent ambiguity, every finding, requirement, and proposed design in this specification is categorized under one of four explicit labels:

* **`[VERIFIED CURRENT IMPLEMENTATION]`**: Code, database tables, or endpoints verified to exist and function in the current codebases.
* **`[APPROVED ARCHITECTURAL DECISION]`**: Decisions approved by platform leadership (Decisions 1, 2, and 3).
* **`[PROPOSED FUTURE IMPLEMENTATION]`**: Implementation specifications designed for upcoming Phase 2 engineering.
* **`[UNVERIFIED DEPLOYMENT ASSUMPTION]`**: Infrastructure and networking targets that require external DNS/TLS/server provisioning and must not be claimed as already operational.

---

## 1. CURRENT ARCHITECTURE FINDINGS

### 1.1 VAJRA AI SaaS Platform (`Customer_Churn_Predection_NLP`) `[VERIFIED CURRENT IMPLEMENTATION]`
* **Multi-Tenant Storage:** SQLite in Write-Ahead Logging (WAL) mode (`Project_Files/Data/nasta-ghar/reviews.sqlite3` accessed via `ReviewStore` in `backend/app/core/database/storage.py`). All analytical queries, reviews, private tickets, and sessions are strictly scoped by indexed `tenant_id`.
* **Tenant Schema (`tenants` table):**
  * Existing columns: `id` (PK, TEXT), `business_name` (TEXT), `status` (TEXT: `'active'`, `'suspended'`), `platform` (TEXT: `'google'`), `review_url` (TEXT), `branch` (TEXT), `category` (TEXT), `description` (TEXT), `topics_json` (TEXT), `primary_accent` (TEXT), `domain` (TEXT), `entitlements_json` (TEXT), `created_at` (REAL), `updated_at` (REAL).
* **Entitlements System (`backend/app/core/entitlements/entitlements.py`):**
  * `review_manager` (Product A — AI Customer Review Manager).
  * `digital_card` (Product B — Digital Business Card & Document Showcase).
  * Enforced via `check_tenant_entitlement(tenant_id, entitlement)`.
* **Authentication & RBAC:**
  * Session-based cookie auth with SHA-256 token hashing (`sessions` table).
  * Roles: `owner`, `manager`, `staff` (via `tenant_memberships` table), plus `is_platform_admin`.
  * Context model: `TenantContext` in `backend/app/core/auth/auth.py` binds authenticated users to their active tenant.
* **Frontend Applications:**
  * `NastaGhar/frontend`: Hosts client Owner Portal (`OwnerPortal.jsx` / `UnifiedClientPortal.jsx`) and customer review experience (`CustomerReview.jsx`).
  * `Digital_Card/frontend`: Hosts Digital Card Editor (`DigitalCardEditor.jsx`) and public card experience (`DigitalCard.jsx`).

### 1.2 Standalone QR Management System (`QR system`) `[VERIFIED CURRENT IMPLEMENTATION]`
* **Independent Service:** Fully decoupled FastAPI service with its own database (`qr_system.db`), isolated authentication (`ADMIN` and `OPERATOR` JWTs), and ReportLab/Pillow print engine.
* **Phase 1 Schema Enhancements (Committed in `ff34816`):**
  * `qr_assignments` table contains:
    * `tenant_id` (`VARCHAR(100)`, indexed): Logical VAJRA AI tenant ID.
    * `product_type` (`VARCHAR(50)`, default `'review_manager'`): Categorical product identifier.
    * `table_number` (`VARCHAR(50)`, nullable): Hospitality dining table identifier.
    * Composite index: `ix_qr_assignments_tenant_active (tenant_id, is_active)`.
  * `qr_codes` table contains:
    * `current_tenant_id` (`VARCHAR(100)`, indexed): Denormalized projection of active assignment's tenant ID for $O(1)$ fast lookup.
* **Redirect Gateway (`/q/{token}` & `/qr/{token}`):**
  * Direct 302 redirect to `current_destination` when `ACTIVE`.
  * Dedicated landing HTML for `UNASSIGNED`, `DISABLED`, and `RETIRED` states.
  * Captures gateway access telemetry into `qr_scan_events`.

---

## 2. EXISTING IMPLEMENTATION FINDINGS & CODEBASE GAPS

### 2.1 Existing Tenant Database Audit `[VERIFIED CURRENT IMPLEMENTATION]`
An inspection of `Project_Files/Data/nasta-ghar/reviews.sqlite3` revealed 23 existing tenants:

| Tenant `id` | `business_name` | `status` | Current `domain` | `entitlements` |
| :--- | :--- | :--- | :--- | :--- |
| `default_business` | Nasta Ghar | active | `""` | `["review_manager", "digital_card"]` |
| `artisan_coffee` | Artisan Coffee Roasters | active | `""` | `["digital_card"]` |
| `cuore_bistro` | Cuore Downtown | active | `""` | `["review_manager", "digital_card"]` |
| `test_cafe` | Test Cafe | active | `""` | `["review_manager", "digital_card"]` |
| `vajra_cafe` | Vajra Artisanal Cafe | active | `""` | `["review_manager", "digital_card"]` |
| `restaurant_demo` | Saffron Spice Bistro | active | `""` | `["digital_card", "review_manager"]` |
| `gym_demo` | Pulse Fitness Club | active | `""` | `["digital_card"]` |
| `service_demo` | Apex Legal Partners | active | `""` | `["digital_card"]` |
| `test_clinic` | City Health Clinic | active | `""` | `["review_manager"]` |
| `audit_hotel_test` | Grand Horizon Hotel | active | `""` | `["review_manager"]` |
| `audit_med_care` | MedCare Dental | active | `""` | `["review_manager"]` |
| *12 other audit tenants* | *Various Vajra categories* | active | `""` | `["review_manager"]` |

### 2.2 Key Architectural Gaps Identified `[VERIFIED CURRENT IMPLEMENTATION]`
1. **Underscore vs. DNS Subdomain Mismatch:** Almost all existing tenant IDs contain underscores (`_`). RFC 1123 strictly forbids underscores in DNS hostnames. Subdomains must match `^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$`.
2. **`default_business` Assumption Warning:** The system contains historical code assuming `default_business` represents Nasta Ghar. In multi-tenant production, `default_business` must be treated as an explicit tenant identity and **never** assumed to represent all clients.
3. **Hardcoded Fallbacks in Frontends:** When no tenant is matched, frontends currently fall back to `'default_business'`. In a multi-tenant environment, an unmapped subdomain must return a clean HTTP 404 "Business Not Found" page to preserve brand and data isolation.
4. **Duplicate Static QR Generator in Product B:** `DigitalCardEditor.jsx` bundles `qrcode` npm package and generates static non-redirectable QR codes directly to `${window.location.origin}/b/${businessId}/card`.

---

## 3. CONFIRMED URL ARCHITECTURE

### 3.1 URL Standard `[APPROVED ARCHITECTURAL DECISION]`
All client experiences will be delivered via dynamic, tenant-specific subdomains combined with standardized product root paths:

```
https://{business_slug}.{platform_domain}/{product_slug}
```

### 3.2 Hostname & Path Topology `[APPROVED ARCHITECTURAL DECISION]`
| Role | Hostname Pattern | Path | Example Target |
| :--- | :--- | :--- | :--- |
| **Product A (Review Assistant)** | `{slug}.{platform_domain}` | `/review` | `https://nastaghar.vajraai.com/review?table=Table+4` |
| **Product B (Digital Card)** | `{slug}.{platform_domain}` | `/card` | `https://nastaghar.vajraai.com/card` |
| **Future Product N** | `{slug}.{platform_domain}` | `/{product_slug}` | `https://nastaghar.vajraai.com/menu` |
| **SaaS Owner Portal** | `app.{platform_domain}` | `/owner` | `https://app.vajraai.com/owner` |
| **SaaS Platform Admin** | `admin.{platform_domain}` | `/` | `https://admin.vajraai.com` |
| **Platform API Gateway** | `api.{platform_domain}` | `/api/...` | `https://api.vajraai.com/api/...` |
| **QR Redirect Gateway** | `qr.{platform_domain}` | `/q/{token}` | `https://qr.vajraai.com/q/7xK9mP2wQ4zL` |
| **QR Internal Operations** | `ops-qr.{platform_domain}`| `/` | `https://ops-qr.vajraai.com` (Restricted VPN/IP) |

---

## 4. TENANT SLUG MIGRATION & SAFETY ARCHITECTURE

### 4.1 Immutable Primary Keys & Dedicated Slug Column `[APPROVED ARCHITECTURAL DECISION]`
To achieve 100% DNS compliance without disrupting historical foreign keys:
1. **Existing Tenant IDs Remain Immutable:** Columns `tenants.id`, `analytics_events.tenant_id`, `private_tickets.tenant_id`, and `sessions.active_tenant_id` will **never** be renamed or mutated.
2. **Dedicated `slug` Column Added:**
   ```sql
   ALTER TABLE tenants ADD COLUMN slug VARCHAR(63) NULL;
   CREATE UNIQUE INDEX IF NOT EXISTS ix_tenants_slug ON tenants (slug);
   ```

### 4.2 Migration & Backfill Safety Rules `[PROPOSED FUTURE IMPLEMENTATION]`
* **Zero Automatic Merging:** Tenants will never be merged automatically based on name similarity.
* **Manual / Audited Slug Assignment:** Staff or an explicit migration script assigns slugs individually based on audited business identity:
  * `default_business` $\rightarrow$ Assigned slug `nastaghar` (after verification that it represents the Nasta Ghar tenant).
  * `cuore_bistro` $\rightarrow$ `cuore-bistro`
  * `artisan_coffee` $\rightarrow$ `artisan-coffee`
  * `vajra_cafe` $\rightarrow$ `vajra-cafe`
  * `restaurant_demo` $\rightarrow$ `saffron-spice`
  * `gym_demo` $\rightarrow$ `pulse-fitness`
* **Format Validation Rule:**
  * Regex: `^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$`
  * Length: 1 to 63 characters.
  * No leading or trailing hyphens.
  * No uppercase characters, underscores, or symbols.
* **Collision Protection:** Database-enforced unique constraint (`ix_tenants_slug`). The onboarding API must check collision before insertion (`SELECT 1 FROM tenants WHERE slug = ?`).
* **Unassigned Slug Handling:**
  * If a legacy tenant has `slug IS NULL`, it **cannot** be accessed via subdomain.
  * It remains fully operational and accessible via canonical paths (`/b/{tenant_id}/review`, `/b/{tenant_id}/card`).
  * Subdomain routing is only activated when an operator audits and provisions a verified slug.

### 4.3 Handling Future Slug Changes Safely `[PROPOSED FUTURE IMPLEMENTATION]`
If a tenant legally rebrands and changes their slug (e.g. from `nastaghar` to `nastaghar-downtown`):
1. **Physical Standee Protection:** Physical QR codes point to `https://qr.vajraai.com/q/{token}`. The QR code does **not** contain the slug.
2. **Automated Destination Reassignment:** When the slug is updated in VAJRA AI, the system executes an M2M call to the QR System (`POST /api/internal/qr/{id}/reassign`) updating `current_destination` to the new subdomain. The physical standee remains active without reprinting!
3. **Subdomain Alias Redirect Table:** To protect printed collateral or customer browser bookmarks using the old subdomain, VAJRA AI maintains a `tenant_slug_redirects` table:
   ```sql
   CREATE TABLE tenant_slug_redirects (
       old_slug VARCHAR(63) PRIMARY KEY,
       tenant_id TEXT NOT NULL REFERENCES tenants(id),
       created_at REAL NOT NULL
   );
   ```
   Requests to `old_slug.vajraai.com` issue an immediate `HTTP 301 Moved Permanently` redirect to `new_slug.vajraai.com`.

---

## 5. TENANT RESOLUTION ARCHITECTURE

```
                               Incoming HTTP Request
                       Host: nastaghar.vajraai.com /review
                                       │
                                       ▼
                     ┌───────────────────────────────────┐
                     │     1. Host Extraction & Filter   │
                     │  - Strip port (:8000, :5173)      │
                     │  - Normalize to lowercase         │
                     └─────────────────┬─────────────────┘
                                       │
            ┌──────────────────────────┴──────────────────────────┐
            │ Is Host a Reserved Subdomain?                       │
            │ (app, admin, api, qr, ops-qr, www)                 │
            ▼ YES                                                 ▼ NO
  ┌───────────────────┐                               ┌──────────────────────────┐
  │ Route to System   │                               │ 2. Extract Candidate Slug│
  │ Application / API │                               │    slug = parts[0]       │
  └───────────────────┘                               └────────────┬─────────────┘
                                                                   │
                                                                   ▼
                                                      ┌──────────────────────────┐
                                                      │ 3. Validate DNS Slug     │
                                                      │    Regex RFC 1123        │
                                                      └────────────┬─────────────┘
                                                                   │
                                           ┌───────────────────────┴───────────────────────┐
                                           │ Valid DNS Format?                             │
                                           ▼ YES                                           ▼ NO
                             ┌──────────────────────────┐                    ┌──────────────────────────┐
                             │ 4. Lookup in ReviewStore │                    │ HTTP 400 Bad Request     │
                             │    tenants.slug = ?      │                    │ "Invalid Subdomain"      │
                             └─────────────┬────────────┘                    └──────────────────────────┘
                                           │
                        ┌──────────────────┴──────────────────┐
                        │ Tenant Found & Status Active?       │
                        ▼ YES                                 ▼ NO
          ┌──────────────────────────┐          ┌──────────────────────────┐
          │ Attach Tenant Context    │          │ Not Found: HTTP 404      │
          │ Proceed to Product Route │          │ Suspended: HTTP 403      │
          └──────────────────────────┘          └──────────────────────────┘
```

### 5.1 Step-by-Step Resolution Pipeline `[PROPOSED FUTURE IMPLEMENTATION]`
1. **Host Header Normalization:** Strip port numbers; lower-case all characters.
2. **Reserved Domain Check:** Block tenant resolution on `app`, `admin`, `api`, `auth`, `ops`, `ops-qr`, `qr`, `www`, `mail`, `status`, `cdn`, `static`, `staging`, `dev`, `test`, `localhost`.
3. **Format Validation:** Ensure slug satisfies RFC 1123 (`^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$`).
4. **Primary Lookup:** Query `SELECT * FROM tenants WHERE slug = ?`.
5. **Custom Enterprise Domain Fallback:** If the Host does not match `.{platform_domain}`, query `SELECT * FROM tenants WHERE domain = ?`.
6. **Status Gate:**
   * If tenant does not exist: Return HTTP 404 with a branded "Business Not Found" page. **Never fall back to `default_business`**.
   * If tenant status is `'suspended'` or `'inactive'`: Return HTTP 403 Forbidden with a clear notice ("This business account is currently inactive").
   * If active: Attach `tenant` to `request.state.tenant` and proceed.

---

## 6. PRODUCT READINESS VALIDATION & ROUTING ARCHITECTURE

Product access must never depend solely on a simple entitlement boolean string. The platform enforces an end-to-end **Product Readiness Pipeline**:

```mermaid
flowchart TD
    Req["Incoming Request /review or /card"] --> TCheck{"Tenant Exists & Active?"}
    TCheck -- NO (Missing) --> E404["HTTP 404: Business Not Found"]
    TCheck -- NO (Suspended) --> E403S["HTTP 403: Business Suspended"]
    TCheck -- YES --> ECheck{"Entitlement Enabled?"}
    
    ECheck -- NO --> E403E["HTTP 403: Module Not Enabled"]
    ECheck -- YES --> PCheck{"Product Readiness Validation"}
    
    subgraph Readiness_Validation["Readiness Check Pipeline"]
        direction TB
        R1["Product A (review):\n- google_review_url is non-empty & valid\n- Place ID / Review Link verified\n- Category aspects configured"]
        R2["Product B (card):\n- business_profile exists\n- is_published == 1\n- Card design preset configured"]
    end
    
    PCheck --> Readiness_Validation
    Readiness_Validation -- "Config Incomplete (Guest Visitor)" --> Splash["HTTP 200 / 422 Branded Splash:\n'Setup in Progress — Coming Soon'"]
    Readiness_Validation -- "Config Incomplete (Authenticated Staff)" --> Preview["Render in Preview Mode with Setup Banners"]
    Readiness_Validation -- "Fully Ready" --> Active["Render Live Experience\n(CustomerReview.jsx / DigitalCard.jsx)"]
```

### 6.1 Readiness Verification Rules `[PROPOSED FUTURE IMPLEMENTATION]`
1. **Product A (`review_manager`):**
   * Checks `tenant.review_url`. If empty or unconfigured, visiting `/review` does not crash or redirect to a broken Google link. It renders a clean, branded "Review Setup in Progress" splash.
2. **Product B (`digital_card`):**
   * Checks `business_profiles.is_published`. If unpublished, guest visitors receive a "Card Under Construction" page. Authenticated owners/staff can view drafts via preview token.

---

## 7. ROUTING ARCHITECTURE TAXONOMY

To eliminate architectural entanglement, the routing system is categorized into five distinct layers:

| Layer | Responsibility | Hostname / Path Pattern | Auth Requirement |
| :--- | :--- | :--- | :--- |
| **1. Tenant Resolution** | Extracts & validates tenant identity from Host header | `*.{platform_domain}` | None (Middleware) |
| **2. Public Product Routes** | Serves customer-facing experiences | `{slug}.{platform_domain}/review`<br/>`{slug}.{platform_domain}/card` | Anonymous / Diner (Rate Limited) |
| **3. Owner Portal Routes** | Fixed 5-section client management portal | `app.{platform_domain}/owner` | Authenticated Tenant Owner Session Cookie |
| **4. Super Admin Routes** | Platform operator controls | `admin.{platform_domain}` | Authenticated Platform Admin |
| **5. Legacy Fallback Routes** | Backward compatibility for pilot standees | `/b/{tenant}/review`<br/>`/b/{tenant}/card` | Anonymous / Diner |

---

## 8. QR ASSIGNMENT & ACTIVATION SAFETY LIFECYCLE

The physical manufacturing and activation lifecycle comprises six distinct, auditable phases:

```mermaid
stateDiagram-v2
    [*] --> UNASSIGNED : 1. Batch Manufacturing (QR-000001)
    UNASSIGNED --> PREPARED : 2. Operator drafts assignment
    PREPARED --> UNASSIGNED : Validation failed (Rollback)
    PREPARED --> ACTIVE : 3. Validation passed & Activated
    
    ACTIVE --> DISABLED : 4. Temporary Deactivation (Standee preserved)
    DISABLED --> ACTIVE : 5. Reactivation (Destination verified)
    
    ACTIVE --> ACTIVE : 6. Reassignment (Table/Slug changed)
    
    ACTIVE --> RETIRED : 7. Physical Loss / Damaged (Terminal)
    DISABLED --> RETIRED : Terminal Retirement
    RETIRED --> [*]
```

### 8.1 Detailed Phase Breakdown `[PROPOSED FUTURE IMPLEMENTATION]`
1. **Advance Manufacturing (Inventory):**
   * Operator bulk-generates physical codes: `POST /api/qr/bulk-generate`.
   * Codes created in status `UNASSIGNED` with random 12-char tokens.
   * Factory prints acrylic standees with human-readable labels (`QR-000104`).
2. **Assignment Preparation & Validation:**
   * Staff pick physical stand `QR-000104` from the warehouse for Nasta Ghar Table 4.
   * Staff prepare assignment payload:
     `{ qr_id: "QR-000104", tenant_id: "nasta_ghar", slug: "nastaghar", product_type: "review_manager", table_number: "Table 4" }`.
   * Validation pre-checks:
     * Tenant exists, is `active`.
     * Tenant has `review_manager` entitlement.
     * Product A is configured (valid `review_url`).
     * Destination URL matches strict HTTPS pattern `https://nastaghar.vajraai.com/review?table=Table+4`.
3. **Activation (Atomic Commit):**
   * Single database transaction updates `qr_codes` (`status = 'active'`, `current_destination`, `current_tenant_id`) and inserts active `qr_assignments` record.
   * Audit log emitted with operator ID and payload diff.
4. **Reassignment Safeguards:**
   * Requires explicit confirmation (`confirm_reassignment=True`).
   * Atomically sets previous assignment `is_active = False` (`deactivated_at = utcnow()`).
   * Creates new active assignment record; updates `current_destination`.
5. **Terminal Retirement:**
   * Once marked `RETIRED`, the QR code is permanently decommissioned. Cannot be assigned, activated, or reactivated.

---

## 9. DESTINATION URL SECURITY VALIDATION IN QR SYSTEM

The standalone QR System enforces **Zero Blind Trust**. It never trusts a destination URL simply because the request originates from VAJRA AI.

### 9.1 Verification Rules in `_validate_destination_url_security` `[PROPOSED FUTURE IMPLEMENTATION]`
1. **Protocol:** Strict HTTPS required (`http://` allowed only in local test mode).
2. **Domain Whitelist:** Host must end with authorized platform domain (`.{platform_domain}`, e.g. `.vajraai.com` or `.lvh.me`) or be registered in the enterprise custom domain table.
3. **Subdomain / Slug Format:** First label must match RFC 1123 DNS pattern.
4. **Product Path Whitelist:** Path must strictly match `/review` or `/card`. Arbitrary paths (e.g. `/admin`, `/api/auth`) are rejected.
5. **Product Type / Path Match:**
   * If `product_type == 'review_manager'`, path must be `/review`.
   * If `product_type == 'digital_card'`, path must be `/card`.
6. **Query Parameter Restrictions:** Only `table` is permitted (e.g. `?table=Table+4`). Characters restricted to `[a-zA-Z0-9 _-]`.
7. **SSRF & Network Probing Defense:** Rejects private RFC 1918 IPs, loopbacks, cloud metadata (`169.254.169.254`), credentials in URLs (`user:pass@host`), whitespace, and CRLF characters.

---

## 10. TENANT SUSPENSION & OUTBOX SYNCHRONIZATION

### 10.1 Multi-Layer Defense-in-Depth `[PROPOSED FUTURE IMPLEMENTATION]`
QR state must **never** be the sole security boundary.
1. **Layer 1 (VAJRA AI Application Layer — Immediate):** When a tenant is suspended, VAJRA AI immediately blocks all incoming customer requests to `{slug}.vajraai.com` with HTTP 403 Forbidden. Even if the QR code is still ACTIVE and redirects the diner, the customer cannot access reviews or generate AI drafts.
2. **Layer 2 (QR Gateway Layer — Deactivation):** To provide a clean user experience (rendering the QR "Temporarily Disabled" page at the edge rather than hitting a suspended SaaS app), VAJRA AI synchronizes tenant status to the QR System.

### 10.2 Retryable Outbox Architecture `[PROPOSED FUTURE IMPLEMENTATION]`
```mermaid
flowchart LR
    Admin["Admin Suspends Tenant"] --> VAJRA_DB["Update tenants.status = 'suspended'"]
    VAJRA_DB --> Outbox["Insert into tenant_sync_outbox\n(action='deactivate_qrs', status='pending')"]
    Outbox --> Worker["Background Sync Worker"]
    Worker --> M2M["POST /api/internal/tenants/{id}/deactivate\n(QR Management System)"]
    M2M -- SUCCESS --> OutboxDone["Mark outbox record COMPLETED"]
    M2M -- FAILURE / TIMEOUT --> OutboxRetry["Increment attempts, schedule backoff\n(Never claim success silently)"]
```

### 10.3 Dead-Letter & Reconciliation
* If synchronization fails after 5 retries, the task transitions to `DEAD_LETTER` and alerts operations staff.
* **Nightly Reconciliation Job:** A scheduled task cross-checks all tenants with `status != 'active'` against the QR System. If any active QR code is found pointing to an inactive tenant, it is deactivated automatically.

---

## 11. MACHINE-TO-MACHINE (M2M) API CONTRACT SPECIFICATION

```http
Base URL (Internal Network): http://qr-system:8001/api/internal
Auth Header: X-Internal-Service-Key: <VAJRA_INTERNAL_SERVICE_SECRET>
```

### 11.1 API Schema Definitions `[PROPOSED FUTURE IMPLEMENTATION]`

#### Endpoint 1: Programmatic QR Allocation
* **Route:** `POST /api/internal/tenants/{tenant_id}/allocate`
* **Request Schema:**
  ```json
  {
    "product_type": "review_manager",
    "destination_url": "https://nastaghar.vajraai.com/review?table=Table+4",
    "business_name": "Nasta Ghar Restaurant",
    "table_number": "Table 4",
    "notes": "Table 4 Acrylic Standee"
  }
  ```
* **Response (200 OK):**
  ```json
  {
    "qr_id": "QR-000104",
    "token": "7xK9mP2wQ4zL",
    "redirect_url": "https://qr.vajraai.com/q/7xK9mP2wQ4zL",
    "destination_url": "https://nastaghar.vajraai.com/review?table=Table+4",
    "status": "active",
    "assigned_at": "2026-11-29T21:00:00Z"
  }
  ```

#### Endpoint 2: Query Tenant QR Codes
* **Route:** `GET /api/internal/tenants/{tenant_id}/qrs?product_type=review_manager`
* **Response (200 OK):** Returns array of active/disabled QR records matching `current_tenant_id`.

#### Endpoint 3: Deactivate Tenant QR Codes (Bulk or Single)
* **Route:** `POST /api/internal/tenants/{tenant_id}/deactivate`
* **Action:** Transitions all QR codes assigned to `tenant_id` to `DISABLED`.

#### Endpoint 4: Reactivate QR Code
* **Route:** `POST /api/internal/qr/{qr_id}/reactivate`
* **Action:** Restores status to `ACTIVE`.

#### Endpoint 5: Reassign QR Code
* **Route:** `POST /api/internal/qr/{qr_id}/reassign`
* **Action:** Updates destination and table number with full audit history.

#### Endpoint 6: Stream Product B Dynamic QR Asset
* **Route:** `GET /api/internal/tenants/{tenant_id}/card-qr-image?format=png&size=400`
* **Response:** High-resolution PNG image bytes.

---

## 12. PRODUCT B PHASED QR GENERATOR REPLACEMENT

To ensure zero downtime and prevent broken QR downloads in the Digital Card Editor, the static generator will be retired following this strict 8-step verification sequence `[APPROVED ARCHITECTURAL DECISION]`:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    PRODUCT B QR REPLACEMENT SEQUENCE                        │
├─────────────────────────────────────────────────────────────────────────────┤
│ 1. Deploy & verify M2M API connection between VAJRA AI and QR System.       │
│                                  ▼                                          │
│ 2. Implement backend endpoint: GET /api/businesses/{id}/card/qr-asset.     │
│                                  ▼                                          │
│ 3. Verify the generated QR code matrix decodes to qr.vajraai.com/q/{token}. │
│                                  ▼                                          │
│ 4. Verify physical scan returns HTTP 302 to {slug}.vajraai.com/card.        │
│                                  ▼                                          │
│ 5. Verify physical scan registers in qr_scan_events telemetry table.        │
│                                  ▼                                          │
│ 6. Wire DigitalCardEditor.jsx "Download QR" button to the new asset.        │
│                                  ▼                                          │
│ 7. Verify graceful fallback if QR System M2M service is temporarily offline.│
│                                  ▼                                          │
│ 8. ONLY NOW remove import QRCode from 'qrcode' from DigitalCardEditor.jsx.  │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 13. WILDCARD DNS, REVERSE PROXY & DEPLOYMENT REQUIREMENTS

> **NOTICE:** The following are target deployment requirements and engineering specifications. They must not be interpreted as claims of live configured production infrastructure `[UNVERIFIED DEPLOYMENT ASSUMPTION]`.

### 13.1 Production DNS Requirements
* **Wildcard Record:** `CNAME *.vajraai.com -> app.vajraai.com` (or `A *.vajraai.com -> <INGRESS_IP>`).
* **Static Service Records (Higher priority over wildcard):**
  * `qr.vajraai.com -> <QR_GATEWAY_IP>`
  * `ops-qr.vajraai.com -> <QR_OPS_IP>`
  * `api.vajraai.com -> <VAJRA_API_IP>`

### 13.2 TLS / SSL Wildcard Certificate Requirements
* **Scope:** `*.vajraai.com` and `vajraai.com`.
* **Validation Method:** DNS-01 ACME challenge via Let's Encrypt / Certbot (requires DNS provider API token, e.g. Cloudflare or AWS Route 53).

### 13.3 Reverse Proxy Target Specification (Nginx)
```nginx
# Illustrative Target Configuration
server {
    listen 443 ssl http2;
    server_name ~^(?<tenant_slug>[a-z0-9-]+)\.vajraai\.com$;

    ssl_certificate /etc/letsencrypt/live/vajraai.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/vajraai.com/privkey.pem;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $http_host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Tenant-Slug $tenant_slug;
    }
}
```

### 13.4 Local Testing with `lvh.me` `[APPROVED ARCHITECTURAL DECISION]`
* `lvh.me` is a public domain whose DNS resolves all subdomains to `127.0.0.1`.
* Local testing workflow:
  * Nasta Ghar Review Flow: `http://nastaghar.lvh.me:5173/review`
  * Nasta Ghar Digital Card: `http://nastaghar.lvh.me:5173/card`
* Zero `/etc/hosts` modifications required.

---

## 14. DATABASE CHANGES REQUIRED (BOTH SYSTEMS)

### 14.1 VAJRA AI Platform (`reviews.sqlite3`) `[PROPOSED FUTURE IMPLEMENTATION]`
1. **Add `slug` Column to `tenants` Table:**
   ```sql
   ALTER TABLE tenants ADD COLUMN slug VARCHAR(63) NULL;
   CREATE UNIQUE INDEX IF NOT EXISTS ix_tenants_slug ON tenants (slug);
   ```
2. **Add Outbox Synchronization Table:**
   ```sql
   CREATE TABLE IF NOT EXISTS tenant_sync_outbox (
       id INTEGER PRIMARY KEY AUTOINCREMENT,
       tenant_id TEXT NOT NULL,
       action TEXT NOT NULL,
       status TEXT NOT NULL DEFAULT 'pending',
       payload_json TEXT,
       attempts INTEGER NOT NULL DEFAULT 0,
       last_error TEXT,
       created_at REAL NOT NULL,
       updated_at REAL NOT NULL
   );
   CREATE INDEX IF NOT EXISTS ix_sync_outbox_status ON tenant_sync_outbox (status);
   ```

### 14.2 Standalone QR System (`qr_system.db`) `[VERIFIED CURRENT IMPLEMENTATION]`
* **Status:** Complete. Phase 1 added and verified all necessary columns (`tenant_id`, `product_type`, `table_number` in `qr_assignments`; `current_tenant_id` in `qr_codes`). Zero further schema modifications required.

---

## 15. RISKS, ASSUMPTIONS & IMPLEMENTATION BLOCKERS ASSESSMENT

### Remaining Blockers Assessment
| Category | Item | Status | Resolution / Path |
| :--- | :--- | :---: | :--- |
| **Architectural Decisions** | 1. Dedicated `slug` column<br/>2. `lvh.me` for local testing<br/>3. Phased Product B QR replacement | **APPROVED** | Ready for execution. |
| **QR System Schema** | Multi-tenant fields in `qr_system.db` | **COMPLETED** | Verified in commit `ff34816` (35/35 tests passing). |
| **VAJRA AI Owner Portal** | Invariant 2 (No client QR controls) | **PROTECTED** | Retains strict 5-section layout. |
| **External Infrastructure** | Wildcard DNS & TLS | **UNVERIFIED** | Will be simulated locally with `lvh.me` during development. Production DNS/TLS will be provisioned in Stage 2D. |

**Final Conclusion:** All architectural decisions are aligned, safeguards are specified, and the implementation path is clear. There are **zero technical blockers** preventing the commencement of Phase 2 Stage 2A.
