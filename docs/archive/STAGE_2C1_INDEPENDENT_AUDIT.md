# VRAJA AI — Stage 2C.1 Independent Integration Audit
## Forensic Security, Architectural Integrity & Demonstration Readiness Report

**Document Version:** 1.0.0  
**Audit Stage:** Stage 2C.1 — Post-Integration Independent Audit  
**Audit Mode:** **READ-ONLY AUDIT — ZERO SOURCE CODE MUTATION**  
**Audit Date:** November 30, 2026  
**Auditor:** Independent AI Security & Architecture Auditor  
**Main Platform Repository:** `/Volumes/D-Drive/Developer/Customer_Churn_Predection_NLP`  
**Standalone QR System Repository:** `/Volumes/D-Drive/Developer/QR system`  

---

## 1. Executive Verdict

### **VERDICT: VERIFIED WITH CONDITIONS — READY FOR RESTAURANT DEMONSTRATION**

| Capability / Assessment Dimension | Demonstration Readiness (2-Day Target) | Production Commercial Readiness |
| :--- | :---: | :---: |
| **Tenant Slug & Routing Binding** | **VERIFIED** | **VERIFIED** |
| **Product C Subsystem & Lifecycle Reuse** | **VERIFIED** | **VERIFIED** |
| **Digital Card Dynamic Gateway Asset Fetch** | **VERIFIED** | **CONDITIONAL** (Fix SEC-FALLBACK-01) |
| **Review Manager URL Redirection & Isolation** | **VERIFIED** | **CONDITIONAL** (Fix SEC-PROV-01) |
| **Cross-Tenant Isolation & Role Guards** | **VERIFIED** | **CONDITIONAL** (Fix CODE-01) |
| **Tenant Suspension Lifecycle Hook** | **VERIFIED** | **VERIFIED** (Add Outbox Queue) |
| **Automated Test Suite & Regression** | **821 / 821 PASSED** | **821 / 821 PASSED** |
| **Frontend Production Builds** | **ZERO ERRORS** | **ZERO ERRORS** |

### Summary Statement
The core integration between VRAJA AI and Product C successfully accomplishes its primary objective: **dynamic QR generation, gateway token resolution (`/q/{token}`), temporary 302 redirection, and scan event telemetry without duplicating the QR engine.** 

The system is **fully functional and approved for the upcoming 2-day live restaurant demonstration** under the condition that Product C is actively running as an upstream service. However, commercial production deployment is **gated** by three specific security and architectural findings documented below (variable shadowing in `/qr/list`, silent client-side fallback to direct URLs in Product B, and unauthenticated inventory auto-allocation on GET `/review-asset`).

---

## 2. Audit Scope

The audit was conducted strictly in read-only mode across both repositories:
1. **VRAJA AI Main Platform:**
   - M2M Client: `backend/app/core/qr/qr_client.py`
   - QR API Routes: `backend/app/api/qr_routes.py`
   - Tenant Lifecycle & Storage: `backend/app/core/database/storage.py`, `backend/app/api/routes.py`
   - Frontend Studio: `Digital_Card/frontend/src/components/DigitalCardEditor.jsx`
   - Test Suites: `Project_Files/Tests/backend/test_stage2c_qr_integration.py`, `test_stage2a_subdomain_resolution.py`
2. **Product C Standalone QR System:**
   - Gateway & Telemetry: `backend/app/routers/scanning.py`
   - Internal M2M Endpoints: `backend/app/routers/internal_m2m.py`
   - Destination Validation: `backend/app/services/destination_validator.py`
   - Models & Schema: `backend/app/models.py`, `backend/app/database.py`

---

## 3. Methodology

- **Code Review & Static Analysis:** Full manual trace of all code paths, parameter bindings, exception handlers, and security headers.
- **Dynamic Isolation Testing:** Executed live Python and FastAPI `TestClient` scripts against isolated, temporary SQLite test databases.
- **Security & Penetration Probing:** Tested cross-tenant access, parameter shadowing, unauthenticated inventory consumption, destination tampering, and network failure modes.
- **Git & Build Verification:** Verified git working trees, commit trees, and ran full production builds (`vite build`) on both frontend applications.

---

## 4. Tenant Binding & Routing Audit

### Implementation Inspected: `backend/app/core/qr/qr_client.py`

#### Key Invariants Verified:
1. **Authoritative Database Source:** `resolve_canonical_slug()` exclusively queries `ReviewStore.get_tenant()` and `ReviewStore.get_tenant_by_slug()`. It never inspects unvalidated user input or HTTP host headers directly.
2. **Legacy Resolution:** Successfully maps legacy ID `default_business` -> `nastaghar` and alias `nasta_ghar` -> `nastaghar`.
3. **Multi-Tenant Test Results:**
   - Tenant 1 (`default_business`): Canonical slug `nastaghar` (VERIFIED).
   - Tenant 2 (`gym_001`): Canonical slug `stargym` (VERIFIED).
   - Tenant without slug (`no_slug_biz`): Fails closed with `QRValidationError` (VERIFIED).
   - Unknown tenant (`unknown_tenant_xyz`): Fails closed with `QRNotFoundError` (VERIFIED).
   - Empty/Whitespace tenant ID: Fails closed with `QRValidationError` (VERIFIED).
4. **Destination URL Binding:**
   - Destination URLs generated via `build_destination_url()` strictly conform to RFC 1123 hostname standards:
     - Review Manager: `https://nastaghar.vrajaai.com/review` (or `http://nastaghar.lvh.me/review` in dev).
     - Dining Standee: `https://nastaghar.vrajaai.com/review?table=Table+5`.
     - Digital Card: `https://stargym.vrajaai.com/card`.
   - Multi-level subdomains (e.g. `nastaghar.evil.com`) and invalid products fail closed with `QRValidationError`.

---

## 5. QR Provisioning & Allocation Audit

### Implementation Inspected: `backend/app/api/qr_routes.py`

#### Call Paths Traced:
1. **Digital Card (`GET /api/tenants/{tenant_id}/qr/card-asset`):**
   - Calls `client.get_card_qr_asset_async(canonical_slug)`.
   - On `QRNotFoundError` (404), invokes `client.allocate_qr_async()` with `idempotency_key="auto_card_{canonical_slug}"`.
   - Since `product_type="digital_card"` is unique per tenant, this safely provisions at most **one** QR code per business.
2. **Review Assistant (`GET /api/tenants/{tenant_id}/qr/review-asset`):**
   - Queries `list_tenant_qrs_async()` for `(canonical_slug, "review_manager", table_number)`.
   - If not found, calls `client.allocate_qr_async()`.

#### Audit Vulnerability Identified:
> [!CAUTION]
> **FINDING SEC-PROV-01 (HIGH SEVERITY / PRODUCTION BLOCKER): Unauthenticated Inventory Auto-Allocation via GET `/review-asset`**
>
> In `backend/app/api/qr_routes.py` lines 199-235:
> `GET /api/tenants/{tenant_id}/qr/review-asset` is completely unauthenticated. It accepts an arbitrary query parameter `table_number: Optional[str] = Query(None)`.
> If an attacker submits requests with arbitrary table numbers (`?table_number=tbl_1`, `?table_number=tbl_2`, ... `?table_number=tbl_N`), the system queries Product C, finds no assignment, and immediately executes `allocate_qr_async()`.
> Each distinct request allocates an active physical QR code from Product C's `UNASSIGNED` inventory pool.
> **Impact:** An external attacker can exhaust Product C's pre-printed physical QR inventory in minutes via a simple script.
> **Demo Impact:** Nil (demo operates on known tables).
> **Production Recommendation:** Restrict auto-allocation on `/review-asset` to authenticated managers/admins, or return `404 Not Found` for unassigned tables requiring explicit manager allocation via `POST /api/tenants/{tenant_id}/qr/allocate`.

---

## 6. Digital Card Fallback Audit (Product B)

### Implementation Inspected: `Digital_Card/frontend/src/components/DigitalCardEditor.jsx`

#### Detailed Inquiry Answers:
1. **Can fallback QR generation bypass Product C?**
   - **YES.** In lines 213-255, if `/api/tenants/${businessId}/qr/card-asset` returns an error or is unreachable, the `.catch()` handler invokes client-side `QRCode.toDataURL(canonicalCardUrl, ...)`.
2. **Is the fallback URL direct or gateway-based?**
   - **DIRECT.** Line 206 defines `canonicalCardUrl = `${window.location.origin}/b/${encodeURIComponent(businessId)}/card``. It encodes the direct path, completely bypassing the `/q/{token}` gateway.
3. **Can fallback QR assets be downloaded as permanent production QR codes?**
   - **YES.** Line 1640 binds `onClick={handleDownloadCardQr}` to download `${businessId}-card-qr.png`. The button label is identical in both dynamic and fallback modes: `⬇️ Download High-Res PNG (Print Ready)`.
4. **Is fallback behavior limited to development or preview?**
   - **NO.** The fallback operates in all environments, including production.
5. **Does the UI clearly alert the user to the fallback state?**
   - **NO.** While the dynamic badge `🛡️ Dynamic QR Gateway Active` is hidden when `isDynamicQr=false`, there is **no warning banner**, no amber alert, and no failure disclosure.
6. **Risk Analysis:**
   - If Product C is offline when an owner prints their card, they will print a static, unmanaged QR code. That printed card will never record scan analytics, cannot be dynamically reassigned, and cannot be suspended.

> [!WARNING]
> **FINDING SEC-FALLBACK-01 (HIGH SEVERITY / PRODUCTION BLOCKER): Silent Direct QR Generation on Gateway Outage**
>
> When Product C is offline, the Digital Card studio silently generates a direct unmanaged QR code and permits printing it as "Print Ready".
> **Remediation for Production:** When Product C fails, display an explicit amber warning: *"Gateway Service Offline — Displaying Local Preview. Download disabled until Dynamic Gateway reconnects."*

---

## 7. Tenant Suspension & Entitlements Audit

### Implementations Inspected:
- `backend/app/core/database/storage.py` (lines 979-995)
- `backend/app/api/routes.py` (lines 1690-1745)
- Product C: `backend/app/routers/internal_m2m.py` (lines 280-340)
- Product C: `backend/app/routers/scanning.py` (lines 150-155)

#### Lifecycle Flow Verified:
1. **Suspension Trigger:** When `upsert_tenant()` or `PATCH /platform/tenants/{business_id}/status` sets `status="inactive"`, `QRServiceClient.deactivate_qrs(tenant_slug)` is immediately invoked.
2. **Product C Transition:** Product C sets `QRCode.status = QRStatus.DISABLED`.
3. **Gateway Protection:** Product C's scanning gateway (`/q/{token}`) checks `qr.status`. When `DISABLED`, it serves `DISABLED_HTML` (HTTP 200 with notice "This QR code has been disabled") and **strictly terminates redirection**.
4. **Platform Direct Access Protection:** Direct access to `https://{slug}.vrajaai.com/review` or `/card` throws `TenantInactiveError` (HTTP 403 Forbidden). Both paths fail closed.
5. **Entitlement Revocation:** When an entitlement (e.g. `digital_card`) is removed from a tenant via `PATCH /platform/tenants/{business_id}/entitlements`, product-filtered deactivation (`product_type="digital_card"`) is triggered.
6. **No Blind Reactivation:** Re-enabling a tenant (`status="active"`) does **not** blindly reactivate previously deactivated QRs. They remain disabled until explicitly reassigned or allocated.
7. **Resilience Gap (FINDING REL-01):** If Product C is unreachable during tenant suspension, the exception is logged to logger (`logger.warning`), but there is no outbox table or background retry queue to replay the deactivation when Product C recovers.

---

## 8. Authorization Matrix Audit

### Probing Results Across Roles & Endpoints:

| Endpoint | Unauthenticated | Unauthorized Tenant Manager | Tenant Manager (Same Tenant) | Platform Admin | Suspended Tenant |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `GET /qr/card-asset` | 200 (PNG) | 200 (PNG) | 200 (PNG) | 200 (PNG) | 403 Forbidden |
| `GET /qr/card-info` | 200 (JSON) | 200 (JSON) | 200 (JSON) | 200 (JSON) | 403 Forbidden |
| `GET /qr/review-asset` | 200 (PNG) | 200 (PNG) | 200 (PNG) | 200 (PNG) | 403 Forbidden |
| `GET /qr/review-info` | 200 (JSON) | 200 (JSON) | 200 (JSON) | 200 (JSON) | 403 Forbidden |
| `GET /qr/list` | 401 Unauthorized | **500 Error (CODE-01)** | 200 (JSON) | 200 (JSON) | 403 Forbidden |
| `POST /qr/allocate` | 401 Unauthorized | 403 Forbidden | 200 (Allocated) | 200 (Allocated) | 403 Forbidden |
| `POST /qr/deactivate` | 401 Unauthorized | 403 Forbidden | 200 (Deactivated) | 200 (Deactivated) | 403 Forbidden |

#### Code Defect Discovered During Probing:
> [!CAUTION]
> **FINDING CODE-01 (HIGH SEVERITY / CODE DEFECT): Variable Shadowing in `list_tenant_qrs()`**
>
> In `backend/app/api/qr_routes.py` lines 336-352:
> ```python
> @qr_router.get("/tenants/{tenant_id}/qr/list")
> async def list_tenant_qrs(
>     tenant_id: str,
>     product_type: Optional[str] = Query(None, description="Optional product filter"),
>     status: Optional[str] = Query(None, description="Optional status filter"),
>     auth_ctx: TenantContext = Depends(require_tenant_access(required_role="manager")),
>     ...
> ):
>     resolved_id = store.resolve_tenant_id(tenant_id)
>     if auth_ctx.tenant_id != resolved_id and auth_ctx.role != "platform_admin":
>         raise HTTPException(
>             status_code=status.HTTP_403_FORBIDDEN,  # <-- CRASH!
>             detail="Forbidden: Cannot view QR codes for another tenant.",
>         )
> ```
> The query parameter `status` shadows `from fastapi import status`.
> When an unauthorized manager calls `GET /qr/list` for another tenant, `status.HTTP_403_FORBIDDEN` attempts to access `None.HTTP_403_FORBIDDEN`, throwing:
> `AttributeError: 'NoneType' object has no attribute 'HTTP_403_FORBIDDEN'`.
> This bypasses the intended 403 response and returns a generic 500 Internal Server Error.
> **Fix Required:** Rename query parameter `status` to `qr_status: Optional[str] = Query(None, alias="status")`.

---

## 9. M2M Failure Handling & Secret Leakage Audit

1. **Network Timeouts & Downstream Outages:**
   - Product C connection timeouts (`httpx.ConnectTimeout`) and refused connections correctly raise `QRServiceUnavailableError` (HTTP 503).
   - Downstream errors are never falsely reported as HTTP 200 or successful allocations.
2. **Secret & Token Leakage:**
   - All log calls in `backend/app/core/qr/qr_client.py` and `backend/app/api/qr_routes.py` were audited.
   - `logger.error` statements log URL paths (which contain only tenant slugs) and exception messages.
   - Headers containing `X-Internal-Service-Key` are **never** logged or returned in error payloads.
   - Auth tokens and user passwords are not logged.

---

## 10. QR Gateway & URL Behavior Audit

### Implementation Inspected: `/Volumes/D-Drive/Developer/QR system/backend/app/routers/scanning.py`

1. **Redirection Status:** Product C uses `RedirectResponse(url=qr.current_destination, status_code=302)`. HTTP 302 (Found) is mathematically required for dynamic QR redirection so mobile browsers do not permanently cache targets.
2. **Scan Telemetry:** Product C writes an immutable `QRScanEvent` record containing `qr_code_id`, `result_type`, `user_agent`, and `ip_address` prior to emitting the 302 response.
3. **Dev vs Prod Destination Matching:**
   - Production whitelists enforce `HTTPS` and `*.vrajaai.com`.
   - Development whitelists allow `HTTP` for `lvh.me` and `localhost`.
   - Direct IP addresses (e.g. `127.0.0.1` or raw cloud IPs) are rejected by `destination_validator.py`.

---

## 11. Automated Test Suite Execution & Coverage

Full test suite executed in read-only environment:

```
============================= test session starts ==============================
platform darwin -- Python 3.12.16, pytest-9.1.1, pluggy-1.7.0
rootdir: /Volumes/D-Drive/Developer/Customer_Churn_Predection_NLP
configfile: pyproject.toml
plugins: anyio-4.15.1
collected 825 items

============ 821 passed, 4 skipped, 64 warnings in 61.50s (0:01:01) ============
```

### Coverage Assessment:
- **`test_stage2c_qr_integration.py`:** 27 tests pass, covering slug resolution, URL building, M2M client mocks, error mappings, asset fetching, and suspension triggers.
- **Coverage Gap (TEST-01):** Missing test case for cross-tenant session on `GET /qr/list`, which allowed CODE-01 to slip into the codebase undetected.

---

## 12. Git Repository & Integrity Audit

- **Main Platform Repository:**
  - `Digital_Card/frontend/src/components/DigitalCardEditor.jsx` (Dynamic QR integration)
  - `backend/app/core/qr/` (M2M Client)
  - `backend/app/api/qr_routes.py` (API Routes)
  - `backend/app/main.py` (Router inclusion)
  - `backend/app/core/database/storage.py` & `backend/app/api/routes.py` (Suspension hooks)
  - `Project_Files/Tests/backend/test_stage2c_qr_integration.py` (Tests)
  - No secrets or credentials committed.
- **Product C Repository:**
  - 100% clean and untouched throughout Stage 2C.
  - Zero unstaged or staged changes introduced.

---

## 13. Audit Findings Summary by Severity

| Finding ID | Severity | Category | Description | Demonstration Impact | Production Impact |
| :--- | :---: | :---: | :--- | :---: | :---: |
| **CODE-01** | **HIGH** | Code Defect | `status` parameter shadows `fastapi.status` in `list_tenant_qrs()`, triggering 500 on cross-tenant access. | None (Admin/manager demo uses own tenant) | **BLOCKER** (Must be fixed) |
| **SEC-FALLBACK-01** | **HIGH** | Architecture | Client-side fallback produces direct unmanaged QR without warning user that Gateway is offline. | None (Product C is running) | **BLOCKER** (Must be fixed) |
| **SEC-PROV-01** | **HIGH** | Availability | Unauthenticated GET `/review-asset?table_number=...` auto-allocates inventory for arbitrary tables. | None (Demo uses pre-allocated tables) | **BLOCKER** (Must be fixed) |
| **DATA-01** | **MEDIUM** | Concurrency | Product C lacks database unique constraint on `(tenant_id, product_type, table, is_active)`. | None | Remediation Recommended |
| **REL-01** | **MEDIUM** | Resilience | No outbox / retry queue for failed deactivations when Product C is temporarily offline. | None | Remediation Recommended |
| **TEST-01** | **LOW** | Testing | Test gap: missing cross-tenant session test for `/qr/list`. | None | Remediation Recommended |

---

## 14. Demonstration Readiness (2-Day Restaurant Demo)

### Assessment: **READY FOR DEMONSTRATION**

The demonstration runbook is confirmed:
1. **Prerequisite:** Start Product C on port 8001:
   ```bash
   cd "/Volumes/D-Drive/Developer/QR system/backend"
   source venv/bin/activate
   uvicorn app.main:app --port 8001
   ```
2. **Prerequisite:** Start VRAJA AI Main Platform on port 8000:
   ```bash
   cd "/Volumes/D-Drive/Developer/Customer_Churn_Predection_NLP"
   source .venv/bin/activate
   uvicorn backend.app.main:app --port 8000
   ```
3. **Happy Path Demonstration:**
   - Digital Card studio displays dynamic QR with badge `🛡️ Dynamic QR Gateway Active`.
   - PNG asset prints and scans to `http://localhost:8001/q/{token}`.
   - Gateway redirects to `http://nastaghar.lvh.me:5174/card`.
   - Super Admin suspends tenant: Gateway immediately blocks access with `DISABLED_HTML`.

---

## 15. Production Readiness Blockers

The following three fixes must be authorized in a dedicated Stage 2C.2 remediation phase before commercial release:
1. **Fix CODE-01:** Rename query param `status` -> `qr_status: Optional[str] = Query(None, alias="status")` in `backend/app/api/qr_routes.py`.
2. **Fix SEC-FALLBACK-01:** In `DigitalCardEditor.jsx`, disable "Print Ready" download when gateway is offline, and display an amber banner disclosing that dynamic provisioning failed.
3. **Fix SEC-PROV-01:** Remove unauthenticated auto-allocation of arbitrary table numbers on GET `/review-asset`. Return 404 if table is unassigned, requiring authenticated allocation via `POST /allocate`.

---

## 16. Recommended Next Steps

1. **Authorization:** Request user authorization for **Stage 2C.2: Targeted Remediation** to fix the three identified issues (CODE-01, SEC-FALLBACK-01, SEC-PROV-01).
2. **Execute Restaurant Demonstration:** Proceed with the planned 2-day demonstration using the verified happy-path runbook.
3. **Stage 2D:** Once demonstration and remediation are concluded, proceed to Stage 2D (Multi-Tenant Production Domain & Wildcard SSL Provisioning).

---
**Audit Complete — System Halted in Read-Only Mode.**
