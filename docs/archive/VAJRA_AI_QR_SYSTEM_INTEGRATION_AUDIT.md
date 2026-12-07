# VAJRA AI — QR MANAGEMENT INTEGRATION AUDIT & ARCHITECTURAL SPECIFICATION
**Document Status:** Comprehensive Integration Audit & Technical Proposal  
**Classification:** Internal Architectural Review (Read-Only Phase)  
**Date:** November 2026  
**Audited Repositories:**
1. **Existing QR Management System:** `https://github.com/Isha9656/QR_Code` (Local: `/Volumes/D-Drive/Developer/QR system`)
2. **Main VAJRA AI SaaS Platform:** `tkacha467/Customer_Churn_Predection_NLP` (Local: `/Volumes/D-Drive/Developer/Customer_Churn_Predection_NLP`)

---

## EXECUTIVE SUMMARY

VAJRA AI's foundational architectural invariant (**AGENTS.md Section 2**) strictly mandates:
1. **No Client-Facing QR Controls in Product A Owner Portal:** Restaurant owners must never have access to QR code generation, QR downloading, or QR configuration inside `OwnerPortal.jsx`.
2. **Internal Operations Tooling Only:** QR code generation, physical inventory tracking, sheet printing, assignment, and lifecycle management belong exclusively to the internal VAJRA AI operational team.
3. **No Duplicate Architecture:** VAJRA AI must not build a duplicate QR code engine, inventory tracker, token generator, or redirect gateway inside the main SaaS codebase. The mature, standalone QR repository (`QR_Code`) must be reused as an independent redirect service.

This audit evaluates the capabilities of the standalone QR repository, identifies accidental QR code duplication in VAJRA AI Product B (`DigitalCardEditor.jsx`), defines the exact boundary contracts, and specifies a 4-phase zero-downtime integration plan.

---

## 1. EXISTING QR SYSTEM CAPABILITIES

The existing QR Management repository (`/Volumes/D-Drive/Developer/QR system`) is a production-ready, full-stack application built with **FastAPI**, **SQLAlchemy**, **SQLite (WAL mode)**, **ReportLab/Pillow**, and **React (Vite)**. Its primary capabilities comprise:

### 1.1 Pre-Generated Physical QR Inventory & Token Security
* **Sequential Identifiers:** Pre-assigns human-readable serial numbers formatted as `QR-000001` through `QR-999999` based on database sequential auto-increment (`max(QRCode.id)`).
* **Cryptographic Token Entropy:** Each QR code is issued a 12-character token drawn from `[a-zA-Z0-9]` (`62^12 ≈ 3.22 × 10^21` permutations) using Python's `secrets.choice`.
* **Collision Protection:** Bulk creation queries existing database tokens into an in-memory set and executes a collision check loop (up to 100 attempts per token before failing safely) within a single transaction (`bulk_generate_qr_codes` in `app/services/qr_generator.py`).
* **Clean URLs:** Compact redirect URLs formatted as `{BASE_URL}/q/{token}` minimize QR code matrix density, ensuring maximum scanning reliability even on weathered or curved table standees.

### 1.2 Permanent Redirect Gateway (`/q/{token}` & `/qr/{token}`)
* **High-Speed 302 Redirection:** Scans to `/q/{token}` or `/qr/{token}` hit an indexed lookup on `qr_codes.token`.
* **Status-Aware Landing Experience:**
  * `ACTIVE`: Logs `QRScanEvent` and returns a `302 Found` redirect to `current_destination`.
  * `UNASSIGNED`: Logs scan attempt and returns a branded HTML page explaining the QR code has not been activated.
  * `DISABLED`: Returns a branded HTML notification stating the QR code is temporarily disabled.
  * `RETIRED`: Returns a terminal HTML notification stating the code is permanently out of service.
  * `404 Not Found`: Returns unassigned fallback if the token does not exist.

### 1.3 Strict Lifecycle State Machine & Audit History
The QR system implements an explicit state machine:
```
           ┌──────────────┐
           │  UNASSIGNED  │
           └──────┬───────┘
                  │
        assign()  │
                  ▼
         ┌────────────────┐  deactivate()  ┌──────────────┐
    ┌───►│     ACTIVE     │───────────────►│   DISABLED   │
    │    └────────┬───────┘◄───────────────└──────────────┘
    │             │           reactivate()
    └─────────────┘
      reassign()
           │
           │ (permanent)
           ▼
    ┌──────────────┐
    │   RETIRED    │
    └──────────────┘
```
* **Assignment History (`qr_assignments` table):** Tracks every historical assignment with `business_name`, `destination_url`, `assigned_by`, `assigned_at`, `deactivated_at`, `deactivated_by`, and `notes`.
* **Unique Active Assignment Invariant:** A SQLite partial index ensures only one active assignment exists per QR code:
  ```python
  Index("ix_qr_assignments_active", "qr_code_id", "is_active", unique=True, sqlite_where=Column("is_active") == True)
  ```
* **Reassignment Audit Trail:** Admin-only operation requiring explicit confirmation (`confirm_reassignment=True`). Deactivates the prior assignment record, writes an immutable record to `audit_logs` with JSON diffs, updates denormalized fields, and activates the new target.
* **Temporary Deactivation:** `POST /api/qr/{id}/deactivate` disables redirects immediately while preserving the destination URL and assignment history for quick reinstatement via `POST /api/qr/{id}/reactivate`.
* **Permanent Retirement:** `POST /api/qr/{id}/retire` transitions the QR code into a terminal state, releasing or archiving all assignments.

### 1.4 High-Resolution Print Studio & Export Engine
* **Vector & Raster Generation:** Powered by `qrcode` with `ERROR_CORRECT_H` (30% Reed-Solomon error correction for high durability against physical scratches) and Lanczos anti-aliasing resampling.
* **PNG Export:** Direct byte stream generation (`generate_qr_png_bytes`) with human-readable ID text labels beneath the matrix.
* **A4 Multi-Page PDF Sheet Layout (`app/services/qr_printer.py`):**
  * Configurable grid systems (e.g., 30mm, 40mm, 50mm QR sizes).
  * Dynamic calculation of columns, rows, margins, and inter-cell gutters on standard A4 paper.
  * Professional batch headers, serial range indicators, page numbers, and cut guidelines.
* **Bulk ZIP Archiving:** Streams bundled ZIP files containing individual high-res PNG images alongside an inventory manifest CSV.

### 1.5 Scan Analytics & Telemetry
* **Physical Scan Tracking (`qr_scan_events` table):** Captures `scanned_at`, `result_type` (`redirect`, `unassigned`, `disabled`, `retired`), `user_agent`, and `ip_address` at the gateway layer before the user reaches the VAJRA AI application.

### 1.6 Authentication & Role-Based Access Control (RBAC)
* **JWT Bearer Authentication:** Separate `ADMIN` and `OPERATOR` roles with Argon2/PBKDF2 password hashing.
* **Token Blacklisting:** Instant token invalidation via `revoked_tokens` table for secure sign-out.
* **Policy Enforcement:** Granular toggle `OPERATOR_CAN_ASSIGN` allows admins to restrict assignment privileges.

---

## 2. EXISTING VAJRA AI QR IMPLEMENTATION

The main VAJRA AI platform (`Customer_Churn_Predection_NLP`) serves two core products:

### 2.1 Product A (Review Manager / NastaGhar)
* **Architecture Compliance:** Strict adherence to **AGENTS.md Section 2**. The client-facing `OwnerPortal.jsx` and `ProductAReviewSetup.jsx` contain **zero** QR code generators, canvas renderers, or download buttons.
* **Public Customer Review Endpoints:**
  * Canonical routing: `/b/:tenant/review?table=Table+4` (and legacy query param format `/review?business_id={id}&table=Table+4`).
  * In `CustomerReview.jsx`, when a diner loads this URL, a session request is dispatched to `POST /api/reviews/session`.
* **Analytics Event Hierarchy:**
  * `session_created`: Triggered when the web page is mounted. In `backend/app/api/service.py`, `qr_scans` is directly derived from `event_counts.get("session_created", 0)`.
  * `review_generation_completed` / `review_ideas_generated`: AI review options generated.
  * `google_review_link_clicked`: Diner clicks the Google Maps link.
* **Physical Experience:** Pilot restaurants were provided pre-printed stickers pointing directly to `/b/:tenant/review?table={n}` or `/review?business_id=...`.

### 2.2 Product B (Digital Card)
* **Public Card Endpoints:** `/b/:tenant/card` and `/card/:tenant`.
* **Metadata Route:** `GET /businesses/{business_id}/card/qr-info` in `backend/app/api/routes.py` returning static paths:
  ```json
  {
    "business_id": "test_tenant",
    "card_path": "/card/test_tenant",
    "card_url": "/card/test_tenant",
    "is_published": true
  }
  ```
* **Frontend Editor:** Located in `Digital_Card/frontend/src/components/DigitalCardEditor.jsx`.

---

## 3. DUPLICATE FUNCTIONALITY IDENTIFIED

A critical architecture discrepancy was uncovered during the audit of Product B:

### 3.1 Client-Side Static QR Generation in `DigitalCardEditor.jsx`
Lines 2 and 203–218 of `Digital_Card/frontend/src/components/DigitalCardEditor.jsx`:
```javascript
import QRCode from 'qrcode';
...
// ─── 3. GENERATE CARD QR CODE ──────────────────────────────────────────────
const canonicalCardUrl = `${window.location.origin}/b/${encodeURIComponent(businessId)}/card`;

useEffect(() => {
  if (!canonicalCardUrl) return;
  QRCode.toDataURL(canonicalCardUrl, {
    width: 320,
    margin: 2,
    color: {
      dark: qrForegroundColor || '#061329',
      light: '#ffffff',
    },
  })
    .then((url) => setCardQrDataUrl(url))
    .catch((err) => console.error('Failed generating Card QR:', err));
}, [canonicalCardUrl, qrForegroundColor]);
```
Lines 526–532:
```javascript
const handleDownloadCardQr = () => {
  if (!cardQrDataUrl) return;
  const a = document.createElement('a');
  a.href = cardQrDataUrl;
  a.download = `${businessId}-card-qr.png`;
  a.click();
};
```

### 3.2 Architectural Defects of This Duplicate Implementation
1. **No Redirection Layer (Brittle Static Links):** The printed or downloaded QR code contains a hardcoded URL (`https://domain/b/{businessId}/card`). If the tenant renames their business, changes domains, or migrates hosting, all printed cards instantly break permanently.
2. **Bypasses Physical QR Inventory:** These QR codes have no tracking in `qr_codes` or `qr_assignments` in the QR system.
3. **Zero Scan Telemetry:** Scans on these direct cards never register in `QRScanEvent`.
4. **Code Bloat & Inconsistency:** Product A strictly forbids client-side QR generation, while Product B bundled the `qrcode` NPM package to do exactly that.

---

## 4. EXACT INTEGRATION POINTS

The integration between the two systems occurs at five distinct boundaries:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                            VAJRA AI ARCHITECTURE                            │
│                                                                             │
│  ┌───────────────────────┐                    ┌──────────────────────────┐  │
│  │   VAJRA AI Operations │                    │   VAJRA AI SaaS Platform │  │
│  │  (Internal Staff Only)│                    │     (Multi-Tenant)       │  │
│  └──────────┬────────────┘                    └────────────▲─────────────┘  │
│             │                                              │                │
│             │ 1. Allocates Batches                         │                │
│             │    & Assigns Tables                          │                │
│             ▼                                              │                │
│  ┌───────────────────────┐                    ┌────────────┴─────────────┐  │
│  │   QR Management Sys   │ 2. Public Redirect │ Diner / Visitor Device   │  │
│  │   (Standalone Service)│    HTTP 302 Found  │                          │  │
│  │   https://qr.vajraai  ├───────────────────►│ https://app.vajraai.com  │  │
│  └───────────────────────┘                    │ /b/{tenant}/review?table=│  │
│                                               └──────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Boundary 1: Canonical Destination URL Schema
VAJRA AI specifies standard destination schemas that the QR System assigns:
* **Product A (Restaurant Review):**
  `https://app.vajraai.com/b/{tenant_id}/review?table={table_identifier}`
  *(e.g., `https://app.vajraai.com/b/nasta_ghar/review?table=Table+4`)*
* **Product B (Digital Business Card):**
  `https://app.vajraai.com/b/{tenant_id}/card`
  *(e.g., `https://app.vajraai.com/b/acme_corp/card`)*

### Boundary 2: Tenant Metadata Propagation
Currently, the QR system only stores a free-text `business_name`. It must be extended to store:
* `tenant_id`: Foreign identifier matching VAJRA AI `tenants.id`.
* `product_type`: Categorical identifier (`review_manager` vs `digital_card`).
* `table_number`: Optional table identifier for Product A.

### Boundary 3: Internal M2M Bridge (Backend-to-Backend)
VAJRA AI backend connects to the QR system over a secure internal network channel using a pre-shared service key:
* `GET /api/internal/tenants/{tenant_id}/qrs`: VAJRA AI retrieves assigned QR codes, tokens, and status for a given tenant.

### Boundary 4: Product B Editor QR Resolution
In `DigitalCardEditor.jsx`, remove the client-side `qrcode` npm generator. When the business owner clicks "Download Card QR" or views the QR preview, the frontend queries VAJRA AI's backend route (`GET /businesses/{id}/card/qr-info`), which returns the canonical dynamic QR redirect image generated and hosted by the QR System.

### Boundary 5: Telemetry Hierarchy
Distinguish physical gateway scans from application engagement:
* Gateway Layer (`QRScanEvent` in QR system): Represents physical device scan and redirect.
* Application Layer (`session_created` in VAJRA AI): Represents successful web client mounting.

---

## 5. RECOMMENDED ARCHITECTURE

### 5.1 Architecture Model: Autonomous Satellite Service
The QR Management System must be deployed as a **dedicated satellite micro-service** running alongside the VAJRA AI core platform.

```mermaid
flowchart TD
    subgraph Public_Traffic["Public Internet / Visitors"]
        Diner["Diner / Customer Mobile Device"]
        Standee["Physical QR Code Standee / Card\n(https://qr.vajraai.com/q/7xK9mP2wQ4zL)"]
    end

    subgraph QR_Service["QR Management Service (qr.vajraai.com)"]
        QR_Gateway["FastAPI Redirect Engine\n/q/{token}"]
        QR_DB[("QR Database (qr_system.db)\nqr_codes, qr_assignments, qr_scan_events")]
        QR_PrintEngine["Print Studio & PDF/PNG Engine\nReportLab & Pillow"]
        QR_AdminUI["Internal Admin Dashboard\n(Restricted to VAJRA Ops)"]
    end

    subgraph VAJRA_Core["VAJRA AI Core SaaS (app.vajraai.com)"]
        VAJRA_API["VAJRA FastAPI Backend\nAuth, Entitlements, Reviews, Cards"]
        VAJRA_DB[("VAJRA Database (nasta_ghar.db)\ntenants, reviews, private_tickets, analytics")]
        ProductA_Web["Product A Customer Review UI\n/b/:tenant/review?table=..."]
        ProductB_Web["Product B Digital Card UI\n/b/:tenant/card"]
        Owner_Portal["Product A Owner Portal\n(5 Invariant Sections, Zero QR controls)"]
    end

    Standee -.->|1. Physical Camera Scan| Diner
    Diner -->|2. HTTP GET /q/7xK9mP2wQ4zL| QR_Gateway
    QR_Gateway -->|3. Query Token & Status| QR_DB
    QR_Gateway -->|4. Log QRScanEvent| QR_DB
    QR_Gateway -- "5. HTTP 302 Found (Location: https://app.vajraai.com/b/nasta_ghar/review?table=Table+4)" --> Diner
    Diner -->|6. Load Review UI| ProductA_Web
    ProductA_Web -->|7. POST /api/reviews/session| VAJRA_API
    VAJRA_API -->|8. Log session_created| VAJRA_DB
    VAJRA_API -.->|M2M Internal Sync (Optional)| QR_Gateway
```

### 5.2 Decoupling Invariants
1. **Complete Database Isolation:** The QR system retains its own database (`qr_system.db`). VAJRA AI retains `nasta_ghar.db`. There are NO cross-database joins or distributed transactions.
2. **Authentication Isolation:** The QR system has its own internal users (`users` table with `ADMIN` and `OPERATOR` roles). VAJRA AI tenant owners NEVER have user records or login privileges in the QR system.
3. **No Code Embedding:** The QR system codebase stays in its own repository and deployment container. Do not copy QR generation logic or ReportLab printing routines into `Customer_Churn_Predection_NLP`.

---

## 6. REQUIRED API CONTRACTS

### 6.1 Public Redirect Contract (Preserve Existing)
```http
GET /q/{token}
Host: qr.vajraai.com
```
* **Status 302 Found:** When token is active and valid.
  * Header: `Location: https://app.vajraai.com/b/{tenant_id}/review?table=Table+4`
* **Status 200 OK (HTML):** When token is `unassigned`, `disabled`, or `retired`.
* **Status 404 Not Found (HTML):** When token does not exist in the database.

### 6.2 Extended Assignment Schema (QR System Enhancement)
Extend `AssignRequest` and `ReassignRequest` in `app/schemas.py`:

```python
class EnhancedAssignRequest(BaseModel):
    business_name: str = Field(..., min_length=1, max_length=200)
    destination_url: str = Field(..., min_length=1)
    # New VAJRA AI Multi-Tenant Metadata Fields:
    tenant_id: Optional[str] = Field(None, max_length=100, description="VAJRA AI Tenant Identifier")
    product_type: Optional[str] = Field("review_manager", regex="^(review_manager|digital_card)$")
    table_number: Optional[str] = Field(None, max_length=50)
    notes: Optional[str] = None
    expiry_date: Optional[datetime] = None

    @field_validator("destination_url")
    @classmethod
    def validate_url(cls, v):
        return _validate_destination_url_security(v)
```

### 6.3 Internal Machine-to-Machine (M2M) API Contract
Exposed by the QR System for authenticated internal consumption by VAJRA AI:

#### Endpoint 1: Query Tenant QR Allocations
```http
GET /api/internal/tenants/{tenant_id}/qrs
Host: qr.vajraai.com
X-Internal-Service-Key: <VAJRA_INTERNAL_SECRET>
```
**Response (200 OK):**
```json
{
  "tenant_id": "nasta_ghar",
  "total_assigned": 12,
  "items": [
    {
      "qr_id": "QR-000104",
      "token": "7xK9mP2wQ4zL",
      "redirect_url": "https://qr.vajraai.com/q/7xK9mP2wQ4zL",
      "destination_url": "https://app.vajraai.com/b/nasta_ghar/review?table=Table+1",
      "product_type": "review_manager",
      "table_number": "Table 1",
      "status": "active",
      "assigned_at": "2026-11-01T10:00:00Z"
    }
  ]
}
```

#### Endpoint 2: Fetch Dynamic QR Image Bytes for Digital Card
```http
GET /api/internal/tenants/{tenant_id}/card-qr-image?format=png&size=400
Host: qr.vajraai.com
X-Internal-Service-Key: <VAJRA_INTERNAL_SECRET>
```
**Response (200 OK):**
* Content-Type: `image/png`
* Binary stream of the high-res QR code pointing to `https://qr.vajraai.com/q/{token}`.

---

## 7. TENANT SECURITY MODEL

### 7.1 Separation of Privileges
| Role | Can Access QR Admin UI? | Can Generate Batches? | Can Assign/Reassign? | Can Access Owner Portal? |
| :--- | :---: | :---: | :---: | :---: |
| **VAJRA Platform Super Admin** | Yes | Yes | Yes | Yes (Preview/Super) |
| **VAJRA Operations Staff** | Yes | Yes | Yes (if enabled) | No |
| **Restaurant Owner / Client** | **NEVER** | **NEVER** | **NEVER** | **Yes (5 Sections Only)** |
| **Anonymous Diner / Visitor** | No | No | No (Only scans `/q/`) | No (Only `/b/:tenant/*`) |

### 7.2 SSRF & Open-Redirect Protection
The existing QR system contains rigorous validation in `_validate_destination_url_security`:
* Blocks non-HTTP/HTTPS schemes.
* Rejects embedded credentials in URLs (`user:pass@host`).
* Validates IP hostnames using Python `ipaddress`:
  * Rejects loopback addresses (`127.0.0.0/8`, `::1`).
  * Rejects cloud metadata addresses (`169.254.169.254`).
  * Rejects link-local and unspecified addresses.
* For VAJRA AI production, this validation will be tightened to ensure destination URLs strictly match the authorized VAJRA AI domain whitelist (`https://app.vajraai.com` or custom tenant enterprise domains).

### 7.3 Rate Limiting & Token Enumeration Defense
* `/q/{token}` endpoints must enforce IP-based rate limiting (e.g., 60 requests per minute per IP) to prevent malicious actors from brute-forcing 12-character tokens.
* Scan events from banned or excessive IPs are flagged or dropped.

---

## 8. PRODUCTION DOMAIN & ROUTING DESIGN

### 8.1 Domain Topology
To ensure optimal performance, brand trust, and physical print efficiency:

1. **`qr.vajraai.com` (Redirect Gateway & Public Scans):**
   * High-speed, lightweight routing.
   * Minimal character length preserves large QR pixel module sizes on physical standees.
   * Publicly accessible routes: `/q/{token}`, `/qr/{token}`.
2. **`ops-qr.vajraai.com` (Internal Operations Portal):**
   * Restricted to internal operations staff via VPN or Cloudflare Access / IP whitelist.
   * Routes: `/`, `/dashboard`, `/inventory`, `/print`, `/audit`.
3. **`app.vajraai.com` (Main SaaS Application):**
   * Product A Review Flow: `app.vajraai.com/b/{tenant_id}/review`
   * Product B Digital Card: `app.vajraai.com/b/{tenant_id}/card`
   * Product A Owner Portal: `app.vajraai.com/owner`

### 8.2 Nginx Reverse Proxy Configuration Spec
```nginx
# --- 1. QR REDIRECT GATEWAY ---
server {
    listen 443 ssl http2;
    server_name qr.vajraai.com;

    ssl_certificate /etc/letsencrypt/live/qr.vajraai.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/qr.vajraai.com/privkey.pem;

    # Public scan redirects
    location ~ ^/(q|qr)/ {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        
        # Sub-millisecond connection keepalive
        proxy_http_version 1.1;
        proxy_set_header Connection "";
    }

    # Deny all internal admin routes on the public domain
    location /api/ {
        return 403 "Forbidden";
    }
}

# --- 2. INTERNAL QR OPERATIONS PORTAL (RESTRICTED) ---
server {
    listen 443 ssl http2;
    server_name ops-qr.vajraai.com;

    ssl_certificate /etc/letsencrypt/live/ops-qr.vajraai.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/ops-qr.vajraai.com/privkey.pem;

    # IP Whitelist / Internal VPN only
    allow 10.0.0.0/8;
    allow 192.168.1.0/24;
    # (or Cloudflare Zero Trust Access headers)
    deny all;

    location / {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }
}
```

---

## 9. DATABASE OWNERSHIP DECISIONS

### 9.1 Boundary Matrix
| Data Entity | Authoritative Database | Justification |
| :--- | :--- | :--- |
| **QR Code Inventory (`qr_codes`)** | `qr_system.db` | Pure physical asset management. |
| **Cryptographic Tokens (`token`)** | `qr_system.db` | High security, isolated from SaaS business records. |
| **Assignment Lifecycle (`qr_assignments`)** | `qr_system.db` | Full audit trail of physical standee locations. |
| **Gateway Scan Telemetry (`qr_scan_events`)**| `qr_system.db` | High-frequency edge access logs. |
| **Internal Operators (`users`)** | `qr_system.db` | VAJRA operations staff credentials. |
| **Tenants & Subscriptions (`tenants`)** | `nasta_ghar.db` | SaaS tenancy and billing core. |
| **Tenant Owner Accounts (`users`)** | `nasta_ghar.db` | Product A & Product B client accounts. |
| **Review Sessions & AI Drafts** | `nasta_ghar.db` | Core Product A application data. |
| **Funnel Analytics (`analytics_events`)** | `nasta_ghar.db` | Product conversion analytics (`session_created` to click). |
| **Private Feedback Tickets** | `nasta_ghar.db` | Product A client customer service data. |

### 9.2 Logical Foreign Keys
* No physical database cross-links.
* Relationship maintained via the indexed, immutable string `tenant_id` (e.g. `"nasta_ghar"`).
* If a tenant is deleted or suspended in VAJRA AI, an event or admin action sets that tenant's assigned QR codes to `disabled` in the QR system.

---

## 10. MIGRATION RISKS & MITIGATIONS

### Risk 1: Legacy QR Standees in Active Restaurant Pilots
* **Impact:** Pilot restaurants already have standees printed with direct URLs (`https://app.vajraai.com/b/nasta_ghar/review?table=Table+1` or `/review?business_id=...`).
* **Mitigation:** VAJRA AI's routing for `/b/:tenant/review` and legacy `/review` will **never** be removed. These URLs remain permanently operational. New batches printed for restaurants will use `https://qr.vajraai.com/q/{token}`.

### Risk 2: Existing Product B Digital Card Static QR Codes
* **Impact:** Clients who already downloaded and printed static PNGs from `DigitalCardEditor.jsx` would have their QR codes broken if the route changed.
* **Mitigation:** The direct URL `https://app.vajraai.com/b/{tenant_id}/card` is permanent and will continue to work indefinitely. Moving forward, the download button will deliver the redirectable QR code from `qr.vajraai.com`.

### Risk 3: High Latency or Outage on QR Redirect Service
* **Impact:** If `qr.vajraai.com` goes down, diners cannot reach the review page.
* **Mitigation:**
  * The redirect endpoint `/q/{token}` performs a single indexed SQLite read (`O(1)` query time < 1ms).
  * SQLite WAL mode enables concurrent reads without database locking.
  * In production, the redirect mapping can be mirrored to an in-memory Redis cache or Cloudflare Worker KV store for 99.999% uptime and sub-10ms global edge redirects.

### Risk 4: Accidental Invariant Regression in Owner Portal
* **Impact:** A developer accidentally introduces QR generation controls into `OwnerPortal.jsx`.
* **Mitigation:** Retain automated invariant test suites in `Project_Files/Tests/` that fail the build if QR canvas or generation components are imported into `OwnerPortal.jsx`.

---

## 11. TEST STRATEGY

Prior to any production rollout, the integration must pass an end-to-end test suite:

### 11.1 Functional Redirect Test Suite
* **Test 1.1:** `GET /q/{valid_active_token}` returns `302 Found` with exact expected `Location` header.
* **Test 1.2:** `GET /q/{unassigned_token}` returns `200 OK` with unassigned landing HTML.
* **Test 1.3:** `GET /q/{disabled_token}` returns `200 OK` with disabled landing HTML.
* **Test 1.4:** `GET /q/{retired_token}` returns `200 OK` with retired landing HTML.
* **Test 1.5:** `GET /q/nonexistent_token` returns `404 Not Found` with fallback HTML.

### 11.2 Security & Validation Suite
* **Test 2.1:** Attempting to assign `http://169.254.169.254/latest/meta-data` is rejected with `422/400 Validation Error`.
* **Test 2.2:** Attempting to assign `http://127.0.0.1:8000/api` is rejected with `422/400 Validation Error`.
* **Test 2.3:** Attempting to assign `javascript:alert(1)` is rejected.
* **Test 2.4:** Calling internal M2M endpoints without `X-Internal-Service-Key` returns `401 Unauthorized`.

### 11.3 Product B Deprecation Verification
* **Test 3.1:** Verify `Digital_Card/frontend/src/components/DigitalCardEditor.jsx` has removed `import QRCode from 'qrcode'`.
* **Test 3.2:** Verify downloading Card QR downloads the dynamic redirect QR pointing to `qr.vajraai.com/q/{token}`.
* **Test 3.3:** Verify build succeeds: `npm --prefix Digital_Card/frontend run build`.

### 11.4 AGENTS.md Invariant Verification
* **Test 4.1:** Verify `NastaGhar/frontend/src/components/OwnerPortal.jsx` contains exactly the 5 approved sections.
* **Test 4.2:** Run full backend and frontend regression suites:
  ```bash
  .venv/bin/pytest Project_Files/Tests/
  npm --prefix NastaGhar/frontend run build
  npm --prefix Digital_Card/frontend run build
  ```

---

## 12. STAGED IMPLEMENTATION ROADMAP

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                       STAGED IMPLEMENTATION ROADMAP                         │
├─────────────────┬─────────────────┬─────────────────┬───────────────────────┤
│    PHASE 1      │    PHASE 2      │    PHASE 3      │       PHASE 4         │
│  QR DB Schema   │ M2M Integration │ Product B Fix   │   Production DNS &    │
│  Enhancement    │   & Endpoints   │ & De-duplication│   Staging Validation  │
├─────────────────┼─────────────────┼─────────────────┼───────────────────────┤
│ • Add tenant_id │ • Build M2M key │ • Remove npm    │ • Configure DNS for   │
│   column        │   auth layer    │   qrcode from   │   qr.vajraai.com      │
│ • Add product_  │ • Implement     │   DigitalCard   │ • Deploy Nginx proxy  │
│   type column   │   /internal/    │ • Update backend│ • Run E2E redirection │
│ • Add table_no  │   tenants/ API  │   qr-info route │   test suite          │
│   column        │ • SQLite schema │ • Test card     │ • Review invariant    │
│ • Unit tests    │   migration     │   download flow │   compliance          │
└─────────────────┴─────────────────┴─────────────────┴───────────────────────┘
```

### Phase 1: QR System Schema Enhancement (Zero Disruption)
* **Tasks:**
  * Add `tenant_id` (String(100), indexed, nullable), `product_type` (String(50), default `'review_manager'`), and `table_number` (String(50), nullable) to `QRAssignment` and `QRCode` in `/Volumes/D-Drive/Developer/QR system/backend/app/models.py`.
  * Update `init_db()` in `app/database.py` to auto-migrate SQLite tables safely without dropping data.
  * Update assignment schemas and routers to accept these optional fields.
* **Deliverable:** The QR system can now track multi-tenant VAJRA AI allocations.

### Phase 2: Internal M2M Integration APIs
* **Tasks:**
  * Implement internal authentication middleware checking `X-Internal-Service-Key` against `INTERNAL_SERVICE_SECRET`.
  * Create `app/routers/internal.py` in the QR system with endpoints:
    * `GET /api/internal/tenants/{tenant_id}/qrs`
    * `POST /api/internal/assign-tenant-qr`
  * Add automated integration tests in the QR system test suite.
* **Deliverable:** Secure programmatic bridge between VAJRA AI and the QR system.

### Phase 3: Product B Elimination of Duplicate QR Generator
* **Tasks:**
  * In `Digital_Card/frontend/src/components/DigitalCardEditor.jsx`:
    * Remove `import QRCode from 'qrcode'`.
    * Remove canvas rendering logic.
    * Update the QR preview and download handler to consume the canonical QR image/redirect URL provided by the backend API.
  * In `backend/app/api/routes.py`:
    * Enhance `GET /businesses/{business_id}/card/qr-info` to query or generate the dynamic redirect QR via the QR system M2M client.
  * Ensure `npm run build` succeeds cleanly.
* **Deliverable:** Full architectural de-duplication; 100% of QR codes in VAJRA AI are dynamic redirectable assets.

### Phase 4: Production DNS, Reverse Proxy, & Verification
* **Tasks:**
  * Provision DNS records: `qr.vajraai.com` and `ops-qr.vajraai.com`.
  * Deploy Nginx reverse proxy configuration with TLS certificates.
  * Execute end-to-end physical scan simulation from mobile user agents.
  * Run full backend regression test suite (`.venv/bin/pytest Project_Files/Tests/`).
  * Verify both frontend production builds (`npm run build`).

---

## CONCLUSION & ARCHITECTURAL SIGN-OFF

The audit confirms that the standalone repository (`https://github.com/Isha9656/QR_Code`) is an exceptionally well-engineered foundation that completely fulfills VAJRA AI's QR management and physical print requirements. 

By executing this proposed integration:
1. **Product A Invariants are 100% Preserved:** The Owner Portal remains strictly free of client QR controls.
2. **Product B is De-duplicated & Hardened:** Brittle static QR codes are replaced with managed, redirectable dynamic QR codes.
3. **Operations is Empowered:** The VAJRA AI internal team retains a standalone, high-performance Print Studio and Inventory Management suite.
4. **Data Integrity is Maintained:** Physical gateway scans and application-level review funnels remain logically correlated yet cleanly segregated.

*Architectural review and user authorization are requested prior to initiating Phase 1.*
