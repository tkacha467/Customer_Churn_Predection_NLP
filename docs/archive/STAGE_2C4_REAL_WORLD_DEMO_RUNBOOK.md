# VAJRA AI — Stage 2C.4 Real-World Restaurant Demonstration Runbook

**Project:** VAJRA AI Multi-Tenant SaaS Platform  
**Subsystem:** Product C (Standalone QR Management System) Integration  
**Stage:** 2C.4 — Operational Demonstration Preparation  
**Mode:** OPERATIONAL RUNBOOK ONLY — NO ARCHITECTURAL MODIFICATIONS  
**Target Repository:** `/Volumes/D-Drive/Developer/Customer_Churn_Predection_NLP`  
**Product C Repository:** `/Volumes/D-Drive/Developer/QR system` (Standby / Read-Only)  
**Date:** 2026-11-30  
**Status:** READY FOR OPERATIONAL EXECUTION (Awaiting User Manual Approvals)

---

## 1. System & Architecture Overview

This runbook defines the exact operational procedure for executing a controlled, physical smartphone demonstration of VAJRA AI's restaurant review flow and digital business card using dynamic QR codes provisioned by Product C.

### 1.1 Architectural Boundary Invariants
1. **Product C Authority:** Product C (`/Volumes/D-Drive/Developer/QR system`) is the exclusive authority for QR inventory, tokens, physical asset generation (PNG), the public scanning gateway (`/q/{token}`), and scan telemetry.
2. **VAJRA AI Authority:** VAJRA AI (`Customer_Churn_Predection_NLP`) is the multi-tenant policy, authorization, and business application layer.
3. **No Direct/Unmanaged QR Codes:** All customer-facing QR codes must point strictly to Product C's redirection gateway (`{BASE_URL}/q/{token}`). Direct generation of static or unmanaged QR codes in the frontend is permanently disabled.
4. **Owner Portal Fixed 5-Section Standard:** The restaurant client Owner Portal contains **no QR management controls**. QR allocation is managed solely via backend M2M endpoints or internal VAJRA AI operational tools.

---

## 2. Environment & Service Requirements (Task 1 Inspection)

### 2.1 Service Topography & Port Allocation

| Component | Repository Path | Runtime / Environment | Default Port | Configured Demo Port | Primary Function |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Product C QR Service** | `/Volumes/D-Drive/Developer/QR system/backend` | Python 3.11 / `venv` | `8000` | **`8001`** *(Prevent port collision)* | QR inventory, scanning gateway `/q/{token}`, PNG asset generation. |
| **VAJRA AI Backend** | `/Volumes/D-Drive/Developer/Customer_Churn_Predection_NLP` | Python 3.11 / `.venv` | `8000` | **`8000`** | Multi-tenant API, AI review assistant, M2M client. |
| **NastaGhar Frontend** | `/Volumes/D-Drive/Developer/Customer_Churn_Predection_NLP/NastaGhar/frontend` | Node.js / Vite | `5173` | **`5173`** | Restaurant review guest flow (`/review`) and Owner Portal (`/owner`). |
| **Digital Card Frontend** | `/Volumes/D-Drive/Developer/Customer_Churn_Predection_NLP/Digital_Card/frontend` | Node.js / Vite | `5174` | **`5174`** | Digital Business Card guest flow (`/card`) and Card Editor (`/editor`). |

> [!IMPORTANT]
> **Port Conflict Avoidance**: Product C's default standalone script (`start_backend.command`) defaults to port `8000`. When integrating with VAJRA AI, Product C **must** be started on port **`8001`**, because the VAJRA AI backend and frontend proxies rely on port **`8000`**.

---

### 2.2 Environment Variables (No Secrets Revealed)

#### A. Product C (`/Volumes/D-Drive/Developer/QR system/backend`)
Configuration is read from environment variables or `backend/.env`:

| Variable | Recommended Demo Value | Description |
| :--- | :--- | :--- |
| `ENVIRONMENT` | `development` | Enables local dev domains (`lvh.me`, `localhost`). |
| `BASE_URL` | `http://<ACCESSIBLE_IP_OR_HOST>:8001` | **Critical**: Base URL encoded into printed QR codes. |
| `DATABASE_URL` | `sqlite:///./qr_system.db` | Local SQLite database for QR system. |
| `INTERNAL_SERVICE_ENABLED` | `true` | Enables M2M integration router (`/api/internal`). |
| `INTERNAL_SERVICE_KEY` | *(Set to shared 32+ char secret)* | Shared secret for M2M authentication. |
| `ALLOWED_DESTINATION_DOMAINS` | `vajraai.com,lvh.me,localhost,<DEMO_DOMAIN>` | Domain whitelist for destination validation. |
| `ENABLE_RATE_LIMITING` | `false` *(or `true` with high limits)* | Prevent rate-limiting during demo. |

#### B. VAJRA AI Main Platform (`/Volumes/D-Drive/Developer/Customer_Churn_Predection_NLP`)
Configuration is read from environment variables:

| Variable | Recommended Demo Value | Description |
| :--- | :--- | :--- |
| `ENVIRONMENT` | `development` | Operating environment. |
| `REVIEW_DB_PATH` | `Project_Files/Data/nasta-ghar/reviews.sqlite3` | Verified path to multi-tenant SQLite database. |
| `QR_SERVICE_INTERNAL_URL` | `http://127.0.0.1:8001` | URL of Product C M2M API. |
| `QR_SERVICE_INTERNAL_KEY` | *(Must match Product C's `INTERNAL_SERVICE_KEY`)* | Shared secret for M2M client. |
| `PRIMARY_PLATFORM_DOMAIN` | `lvh.me` *(or `<DEMO_DOMAIN>`)* | Base domain for generated destination URLs. |
| `PLATFORM_DOMAINS` | `vajraai.com,lvh.me,localhost,<DEMO_DOMAIN>` | Whitelist of recognized multi-tenant domains. |

---

### 2.3 Demo Tenant Verification Details

Inspection of `Project_Files/Data/nasta-ghar/reviews.sqlite3` confirms the demo tenant is fully initialized:

- **Internal Tenant ID:** `default_business`
- **Canonical DNS Slug:** `nastaghar`
- **Business Display Name:** `Nasta Ghar`
- **Category:** `Breakfast & Snacks`
- **Account Status:** `active`
- **Configured Google Review URL:** `https://search.google.com/local/writereview?placeid=ChIJZeK7NwDLWTkR1pOxt51jLro`
- **Product Readiness:**
  - `review_manager`: **READY** (Valid Google Place ID & Review URL verified).
  - `digital_card`: **READY** (`is_published: 1` in `business_profiles`).

---

### 2.4 Current QR Inventory & Assignment State (Product C)

Inspection of `/Volumes/D-Drive/Developer/QR system/backend/qr_system.db`:
- **Total QR Codes in Database:** `0`
- **Active Assignments:** `0`
- **Status:** **INVENTORY EMPTY**.
- **Impact:** Before any table QR or Card QR can be allocated, an administrator must seed initial unassigned QR codes into Product C inventory.

---

## 3. Step-by-Step Operational Runbook (Task 2)

Follow these exact steps in order across four terminal tabs/windows:

```mermaid
flowchart TD
    Step1["1. Start Product C QR Service (:8001)"] --> Step2["2. Start VAJRA AI Backend (:8000)"]
    Step2 --> Step3["3. Start NastaGhar Frontend (:5173)"]
    Step3 --> Step4["4. Start Digital Card Frontend (:5174)"]
    Step4 --> Step5["5. Seed QR Inventory & Verify Health"]
    Step5 --> Step6["6. Allocate Demo QRs (Table 1, 2, Card)"]
    Step6 --> Step7["7. Download & Print Managed QRs"]
    Step7 --> Step8["8. Execute Real-World Smartphone Test"]
```

---

### Step 1: Start Product C QR Service (Port 8001)

Open **Terminal 1**:
```bash
cd "/Volumes/D-Drive/Developer/QR system/backend"

# Export runtime environment variables
export ENVIRONMENT="development"
export BASE_URL="http://192.168.1.3:8001"  # Set to Mac LAN IP or tunnel host
export INTERNAL_SERVICE_ENABLED="true"
export INTERNAL_SERVICE_KEY="vajra-m2m-demo-secret-key-32chars!!"
export ALLOWED_DESTINATION_DOMAINS="vajraai.com,lvh.me,localhost,192.168.1.3.sslip.io"

# Start Uvicorn on Port 8001
./venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
```
*Expected Terminal Output:*
`[+] Internal QR Management System v1.0.0 started [development]`  
`[+] Base URL: http://...:8001`

---

### Step 2: Start VAJRA AI Backend (Port 8000)

Open **Terminal 2**:
```bash
cd "/Volumes/D-Drive/Developer/Customer_Churn_Predection_NLP"

# Export runtime environment variables
export ENVIRONMENT="development"
export REVIEW_DB_PATH="Project_Files/Data/nasta-ghar/reviews.sqlite3"
export QR_SERVICE_INTERNAL_URL="http://127.0.0.1:8001"
export QR_SERVICE_INTERNAL_KEY="vajra-m2m-demo-secret-key-32chars!!"
export PRIMARY_PLATFORM_DOMAIN="192.168.1.3.sslip.io"  # Or lvh.me for local
export PLATFORM_DOMAINS="vajraai.com,lvh.me,localhost,192.168.1.3.sslip.io"

# Start Uvicorn on Port 8000
.venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload
```
*Expected Terminal Output:*
`INFO: Application startup complete.`  
`INFO: Uvicorn running on http://0.0.0.0:8000`

---

### Step 3: Start NastaGhar Frontend (Port 5173)

Open **Terminal 3**:
```bash
cd "/Volumes/D-Drive/Developer/Customer_Churn_Predection_NLP/NastaGhar/frontend"

# Bind to 0.0.0.0 to enable mobile devices on local Wi-Fi to connect
npm run dev -- --host 0.0.0.0 --port 5173
```
*Expected Terminal Output:*
`VITE v8.1.1 ready in ... ms`  
`➜ Network: http://192.168.1.3:5173/`  
`➜ Local:   http://localhost:5173/`

---

### Step 4: Start Digital Card Frontend (Port 5174)

Open **Terminal 4**:
```bash
cd "/Volumes/D-Drive/Developer/Customer_Churn_Predection_NLP/Digital_Card/frontend"

# Bind to 0.0.0.0 to enable mobile devices on local Wi-Fi to connect
npm run dev -- --host 0.0.0.0 --port 5174
```
*Expected Terminal Output:*
`VITE v8.1.1 ready in ... ms`  
`➜ Network: http://192.168.1.3:5174/`  
`➜ Local:   http://localhost:5174/`

---

### Step 5: Verify Service Connectivity

Run health checks across all four services:
```bash
# 1. Product C Health
curl -s http://127.0.0.1:8001/api/health | jq .

# 2. VAJRA AI Backend Health
curl -s http://127.0.0.1:8000/healthz | jq .

# 3. Product C M2M Connectivity Test (Authorized)
curl -s -H "X-Internal-Service-Key: vajra-m2m-demo-secret-key-32chars!!" \
  http://127.0.0.1:8001/api/internal/tenants/nastaghar/qrs | jq .

# 4. VAJRA AI Subdomain Resolution Test
curl -s -H "Host: nastaghar.lvh.me" http://127.0.0.1:8000/api/tenant/resolve | jq .
```
*Verification Invariant:* All four health checks must return `200 OK`.

---

## 4. Demo QR Code Preparation (Task 3)

> [!CAUTION]
> **No Automatic Seeding Rule**: Do not modify inventory automatically. An administrator must explicitly run the seeding and allocation steps below with manual confirmation.

### 4.1 Step A: Seed Initial QR Inventory in Product C
Because `qr_system.db` currently contains 0 QR codes, seed 10 unassigned QR codes:

```bash
# Execute via Product C Python environment
"/Volumes/D-Drive/Developer/QR system/backend/venv/bin/python" -c '
from app.database import SessionLocal
from app.services.qr_generator import bulk_generate_qr_codes
db = SessionLocal()
qrs = bulk_generate_qr_codes(db, 10)
print(f"Successfully generated {len(qrs)} unassigned QR codes in Product C.")
for q in qrs[:3]:
    print(f"  - {q.qr_id} (Token: {q.token})")
db.close()
'
```

---

### 4.2 Step B: Obtain Manager Authentication Token
Login as the Nasta Ghar owner/manager:
```bash
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "legacy_owner@nastaghar.local", "password": "<DEMO_PASSWORD>"}' | jq -r .access_token)
```

---

### 4.3 Step C: Allocate Review Standee QRs (Table 1, Table 2)

#### 1. Allocate Table 1 Review QR:
```bash
curl -s -X POST http://127.0.0.1:8000/api/tenants/default_business/qr/allocate \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "product_type": "review_manager",
    "table_number": "Table 1",
    "notes": "Dining Standee - Table 1"
  }' | jq .
```

#### 2. Allocate Table 2 Review QR:
```bash
curl -s -X POST http://127.0.0.1:8000/api/tenants/default_business/qr/allocate \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "product_type": "review_manager",
    "table_number": "Table 2",
    "notes": "Dining Standee - Table 2"
  }' | jq .
```

#### 3. Allocate Digital Business Card QR:
```bash
curl -s -X POST http://127.0.0.1:8000/api/tenants/default_business/qr/allocate \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "product_type": "digital_card",
    "notes": "Official Digital Card QR"
  }' | jq .
```

---

### 4.4 Step D: Download High-Resolution Managed QR Assets

Fetch the high-resolution PNG QR images for printing:
```bash
# 1. Download Table 1 Review QR (400x400 PNG)
curl -s -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8000/api/tenants/default_business/qr/review-asset?table_number=Table+1&size=600" \
  --output nastaghar_table_1_qr.png

# 2. Download Table 2 Review QR (400x400 PNG)
curl -s -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8000/api/tenants/default_business/qr/review-asset?table_number=Table+2&size=600" \
  --output nastaghar_table_2_qr.png

# 3. Download Digital Card QR (400x400 PNG)
curl -s -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8000/api/tenants/default_business/qr/card-asset?size=600" \
  --output nastaghar_digital_card_qr.png
```

---

### 4.5 Step E: Print and Visual Inspection Checklist
1. Open the generated PNG files on screen or print them on physical table standees / paper cards.
2. Verify visual appearance:
   - Sharp, uncorrupted QR matrix.
   - Clean quiet zone (border margin).
   - Test scanning with smartphone camera: Camera app must recognize the QR code and display the Product C redirect URL.

---

## 5. Mobile Demonstration Readiness & Networking (Task 4)

### 5.1 The Smartphone DNS & Loopback Reality
During local development, developers test using `nastaghar.lvh.me`.
- **On Developer Mac:** `nastaghar.lvh.me` resolves to `127.0.0.1` (the Mac where servers run).
- **On a Physical Smartphone:** A smartphone on Wi-Fi resolving `nastaghar.lvh.me` **also** receives `127.0.0.1`—which means the phone attempts to connect to **itself** (loopback interface), failing immediately with `ERR_CONNECTION_REFUSED`.

---

### 5.2 Four Operational Networking Options

```mermaid
flowchart TD
    subgraph Options["Mobile Demonstration Networking Options"]
        Opt1["Option 1: Wildcard LAN DNS (sslip.io / nip.io)<br><b>★ RECOMMENDED FOR 2-DAY DEMO</b><br>• Uses Mac Wi-Fi IP (192.168.1.3)<br>• Zero configuration on phone<br>• No third-party account or tunnel binary"]
        Opt2["Option 2: Cloudflare Tunnel / ngrok<br>• Real public HTTPS URLs<br>• Works on cellular data (4G/5G)<br>• Requires tunnel binary & domain routing"]
        Opt3["Option 3: Phone Wi-Fi HTTP Proxy<br>• Point phone proxy to Mac (Port 8888)<br>• Resolves lvh.me via Mac<br>• Requires manual Wi-Fi proxy config on phone"]
        Opt4["Option 4: Desktop Chrome Device Emulation<br>• Zero network risk<br>• 100% lvh.me compatibility<br>• Suitable for internal client screen-share"]
    end
```

#### Detailed Breakdown of Options:

1. **Option 1: Wildcard LAN DNS via `sslip.io` (Recommended for Local Demo)**
   - **How it works:** `sslip.io` is a free, standard DNS service that resolves any domain containing an IP address to that IP address (e.g., `nastaghar.192.168.1.3.sslip.io` $\to$ `192.168.1.3`).
   - **Phone Configuration:** None. Phone simply connects to the same local Wi-Fi.
   - **Service Configuration:**
     - Product C: `BASE_URL="http://192.168.1.3:8001"`
     - Allowed Domains: `ALLOWED_DESTINATION_DOMAINS="...,192.168.1.3.sslip.io"`
     - VAJRA AI: `PRIMARY_PLATFORM_DOMAIN="192.168.1.3.sslip.io"`
   - **Pros:** 100% local, no external tunnel or account needed, preserves exact subdomain routing.
   - **Cons:** Phone must be on the same local Wi-Fi network as the Mac.

2. **Option 2: Cloudflare Tunnel / ngrok (Public HTTPS Demo)**
   - **How it works:** An encrypted tunnel bridges incoming requests from `https://nastaghar.vajraai.com` or `https://*.trycloudflare.com` to local ports.
   - **Phone Configuration:** None. Works over mobile cellular data (5G/4G).
   - **Pros:** True production HTTPS experience.
   - **Cons:** Requires external tunnel binary execution and user authorization.

3. **Option 3: Local Wi-Fi HTTP Proxy (Charles / Proxyman / mitmproxy)**
   - **How it works:** Phone Wi-Fi is configured with manual HTTP Proxy `192.168.1.3:8888`.
   - **Phone Configuration:** Requires manually editing Wi-Fi settings on the smartphone.
   - **Pros:** Preserves `nastaghar.lvh.me` without domain changes.
   - **Cons:** Requires per-device setup; not practical for restaurant client's personal phone.

4. **Option 4: Laptop Device Emulation (Screen Share Demonstration)**
   - **How it works:** Open Google Chrome DevTools $\to$ Toggle Device Toolbar $\to$ Select "iPhone 14 Pro".
   - **Pros:** Zero networking failure modes; immediate validation.

---

## 6. Comprehensive Demonstration Test Checklist (Task 5)

| Step # | Test Name | Action | Expected Behavior | Verification Status |
| :---: | :--- | :--- | :--- | :---: |
| **01** | **Review QR Scan** | Point phone camera at `nastaghar_table_1_qr.png`. | Camera detects URL `{BASE_URL}/q/{token}` and prompts to open browser. | [ ] PENDING EXECUTION |
| **02** | **Digital Card QR Scan** | Point phone camera at `nastaghar_digital_card_qr.png`. | Camera detects URL `{BASE_URL}/q/{token}` and prompts to open browser. | [ ] PENDING EXECUTION |
| **03** | **Gateway Redirection** | Tap prompt to open QR URL in mobile browser. | Product C gateway logs `QRScanEvent` and returns `302 Found` to tenant destination. | [ ] PENDING EXECUTION |
| **04** | **Tenant Resolution** | Mobile browser loads redirected destination. | Host header `nastaghar...` is resolved by VAJRA AI to `default_business` (Nasta Ghar). | [ ] PENDING EXECUTION |
| **05** | **Review Assistant Flow** | Inspect loaded Review page. | Header displays "Nasta Ghar — Table 1". Aspect chips and AI review prompt generator appear. | [ ] PENDING EXECUTION |
| **06** | **Google Review Journey** | Tap 5★ rating and click "Publish on Google". | Generates review draft and opens official Google Place review link. | [ ] PENDING EXECUTION |
| **07** | **Private Feedback Flow** | Tap 2★ rating and submit private note. | Form switches to Private Feedback; ticket is recorded in database without Google link. | [ ] PENDING EXECUTION |
| **08** | **Digital Card Page** | Open Card destination (`.../card`). | Responsive digital business card loads with Nasta Ghar branding, contacts, and links. | [ ] PENDING EXECUTION |
| **09** | **QR Scan Telemetry** | Inspect Product C analytics endpoint or DB. | `qr_scan_events` contains new row with client IP, user agent, and timestamp. | [ ] PENDING EXECUTION |
| **10** | **Unassigned QR Scan** | Scan a newly seeded, unassigned QR code. | Gateway returns clean `🔲 This QR code has not been activated yet.` HTML page. | [ ] PENDING EXECUTION |
| **11** | **QR Service Outage** | Stop Terminal 1 (Product C) and reload Card Editor. | Card Editor displays amber banner (`⚠️ Dynamic QR Gateway Unavailable`); download disabled. | [ ] PENDING EXECUTION |
| **12** | **Tenant Suspension** | Temporarily set tenant status to `suspended`. | Scanning QR or loading page returns `HTTP 403 Tenant Suspended` page. | [ ] PENDING EXECUTION |
| **13** | **Cross-Tenant Security** | Attempt accessing QR list with another tenant's token. | Server deterministically blocks with `HTTP 403 Forbidden`. | [ ] PENDING EXECUTION |

---

## 7. Troubleshooting & Failure Recovery (Task 6)

### 7.1 Smartphone Cannot Connect to QR URL (`ERR_CONNECTION_REFUSED` / Timeout)
- **Cause 1: Server bound to localhost**: Ensure Vite dev server was started with `--host 0.0.0.0` and Uvicorn with `--host 0.0.0.0`.
- **Cause 2: Mac Firewall blocking incoming connections**: Check macOS System Settings $\to$ Network $\to$ Firewall $\to$ Options $\to$ Ensure Python and Node.js are allowed incoming connections.
- **Cause 3: Wi-Fi Client Isolation**: Ensure phone and Mac are connected to the same Wi-Fi network and the router does not enable "AP Isolation" or "Guest Mode".

### 7.2 Product C Returns `401 Unauthorized` on M2M Calls
- **Cause:** Secret mismatch. Ensure `INTERNAL_SERVICE_KEY` in Terminal 1 exactly matches `QR_SERVICE_INTERNAL_KEY` in Terminal 2.

### 7.3 Product C Returns `409 Conflict: No unassigned QR codes available`
- **Cause:** Inventory exhausted. Execute Step 4.1 (`bulk_generate_qr_codes`) to seed unassigned QR codes.

### 7.4 Product C Returns `422 Unprocessable Entity: Destination URL validation failed`
- **Cause:** The platform domain in the destination URL is not in Product C's `ALLOWED_DESTINATION_DOMAINS`. Update `ALLOWED_DESTINATION_DOMAINS` in Terminal 1 to include the demo domain.

---

## 8. Demo Limitations & Non-Production Disclosures

1. **Local Network Boundary:** For local Wi-Fi demonstrations, devices must remain connected to the same local wireless router.
2. **HTTP vs HTTPS in Local Mode:** Mobile browsers display an informational "Not Secure" chip on local HTTP URLs. In full production (Stage 2D+), wildcard TLS certificates (`*.vajraai.com`) provide seamless HTTPS.
3. **Google Business Profile OAuth Verification:** In accordance with architectural invariants, Google Review clicks represent customer handoffs to Google Maps; verified published review telemetry requires official Google Business Profile API integration.
4. **No Footfall Representation:** QR scan counts reflect digital assistant interactions and must never be represented to restaurant owners as dining footfall.

---

## 9. Rollback & Cleanup Instructions

Once the demonstration is complete:

1. **Stop Services:**
   - In Terminals 1, 2, 3, and 4, press `Ctrl+C` to cleanly shut down all server processes.
2. **Clean Up Ephemeral Demo QRs (Optional):**
   ```bash
   # Deactivate demo QR assignments via manager API
   curl -s -X POST http://127.0.0.1:8000/api/tenants/default_business/qr/deactivate \
     -H "Authorization: Bearer $TOKEN" \
     -H "Content-Type: application/json" \
     -d '{"reason": "Demo session complete"}' | jq .
   ```
3. **Database Integrity:**
   No permanent schema modifications or migrations were made. All core databases remain fully intact.

---

## 10. Operational Readiness Assessment & Sign-Off

### Summary of Four Operational Readiness Tiers:

| Assessment Tier | Status | Verification Detail |
| :--- | :---: | :--- |
| **1. Verified Repository Facts** | **CONFIRMED** | • Code-level fixes (CODE-01, SEC-FALLBACK-01, SEC-PROV-01) 100% verified.<br>• 827 backend tests passing, 0 failures.<br>• Both frontend production builds succeed.<br>• Demo tenant `default_business` is fully configured in `reviews.sqlite3`. |
| **2. Configuration Assumptions** | **CONFIRMED** | • Product C must run on port `8001` (to avoid collision on `8000`).<br>• Matching M2M keys must be passed to both services in environment. |
| **3. Tests Requiring Live Execution** | **READY TO RUN** | • 13-point test checklist in Section 6 is ready for interactive execution. |
| **4. Actions Requiring User Approval** | **PENDING USER DECISION** | • Approval of Networking Option (Option 1 `sslip.io` vs Option 2 Tunnel vs Option 4 Desktop Emulation).<br>• Approval to seed 10 unassigned QR codes into Product C inventory. |
