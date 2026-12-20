# VAJRA Techworks — Razorpay Billing & Website Integration Contract (V1)

**Contract Version:** `v1.0`  
**Backend Repository:** `tkacha467/Customer_Churn_Predection_NLP`  
**Consumer Repository:** `vidhi2626/vajra_ai` (Marketing Website — read-only reference; no secrets stored in frontend)  
**Canonical API Base URL (Production):** `https://vajra-tech.in/api`

---

## 1. Security & Architectural Invariants

1. **Authoritative Server Pricing & Entitlements:**
   - Prices (`INR`), billing cycles (`12_months`), and product entitlements (`review_manager`, `digital_card`) are resolved **exclusively** on the backend from `COMMERCIAL_PLANS` and `PLAN_ENTITLEMENTS`.
   - Frontend clients MUST NOT send custom `amount`, `discount_amount`, `duration_days`, or `expires_at` fields (requests with extra fields are rejected with `HTTP 422`).
   - Plan-to-entitlement mapping:
     - `starter` (`₹999/year`): `["review_manager"]`
     - `growth` (`₹1,699/year`): `["review_manager", "digital_card"]`
     - `business-pro` (`₹2,199/year`): `["review_manager", "digital_card"]`
2. **Pre-Checkout Email Verification:**
   - New customer onboarding checkout requires verifying ownership of `owner_email` via a 6-digit OTP (`request-otp` -> `verify-otp`) before `create-order` is permitted.
   - `onboarding_verification_token` is single-use, email-bound, and expires in 30 minutes.
3. **Order Ownership & `X-Checkout-Token`:**
   - `create-order` returns a short-lived `checkout_token` (TTL: 1 hour) in the JSON response body.
   - Store `checkout_token` in memory (`React state` / `sessionStorage` if needed) — **never** place it in URL query parameters or browser logs.
   - Pass `X-Checkout-Token: <checkout_token>` on `POST /api/billing/razorpay/verify-payment` and `GET /api/billing/razorpay/orders/{order_id}`.
4. **No Secrets in Frontend:**
   - Only `key_id` (`rzp_test_...` or `rzp_live_...`) is exposed via `/api/billing/razorpay/config`. `RAZORPAY_KEY_SECRET` and `RAZORPAY_WEBHOOK_SECRET` stay strictly on the backend.

---

## 2. Endpoints

### `GET /api/billing/razorpay/config`
Returns public checkout availability, active mode (`test` | `live`), public `key_id`, and authoritative plans.

**Response (`200 OK`):**
```json
{
  "enabled": false,
  "mode": "test",
  "key_id": "",
  "currency": "INR",
  "supported_billing_cycles": ["12_months"],
  "plans": {
    "starter": {
      "code": "starter",
      "name": "Starter Plan",
      "price_inr": 999,
      "amount_paise": 99900,
      "currency": "INR",
      "billing_cycle": "12_months",
      "entitlements": ["review_manager"]
    }
  }
}
```

### `POST /api/billing/razorpay/email/request-otp`
Sends a 6-digit verification code to a new customer's email (rejects with `409` if an account already exists).

**Request:**
```json
{ "email": "owner@business.com" }
```

**Response (`200 OK`):**
```json
{ "sent": true, "email": "owner@business.com", "expires_in": 600 }
```

### `POST /api/billing/razorpay/email/verify-otp`
Verifies the 6-digit OTP (max 5 attempts -> `429`) and returns `onboarding_verification_token`.

**Request:**
```json
{ "email": "owner@business.com", "otp": "123456" }
```

**Response (`200 OK`):**
```json
{
  "verified": true,
  "email": "owner@business.com",
  "onboarding_verification_token": "<opaque-token>",
  "expires_in": 1800
}
```

### `POST /api/billing/razorpay/create-order`
Creates a Razorpay order and reserves `requested_slug` for 30 minutes.

**Request:**
```json
{
  "plan_code": "business-pro",
  "billing_cycle": "12_months",
  "owner_email": "owner@business.com",
  "owner_name": "Jane Doe",
  "business_name": "Sunrise Cafe",
  "requested_slug": "sunrise-cafe",
  "category": "Cafe",
  "idempotency_key": "web_uuid_v4_or_unique_key",
  "onboarding_verification_token": "<opaque-token>"
}
```
*(For authenticated existing-tenant renewals, pass `tenant_id` with session cookie; `onboarding_verification_token` is not required.)*

**Response (`200 OK`):**
```json
{
  "order_id": "ord_...",
  "razorpay_order_id": "order_...",
  "amount_paise": 219900,
  "currency": "INR",
  "key_id": "rzp_test_...",
  "mode": "test",
  "plan_code": "business-pro",
  "billing_cycle": "12_months",
  "entitlements": ["review_manager", "digital_card"],
  "business_name": "Sunrise Cafe",
  "requested_slug": "sunrise-cafe",
  "status": "created",
  "checkout_token": "<opaque-checkout-token>",
  "checkout_token_expires_in": 3600,
  "idempotent_replay": false
}
```

### `POST /api/billing/razorpay/verify-payment`
Verifies Razorpay Checkout handler payload (`razorpay_order_id`, `razorpay_payment_id`, `razorpay_signature`) against Razorpay API and triggers idempotent tenant provisioning & welcome/receipt email delivery.

**Headers:** `X-Checkout-Token: <checkout_token>` (or authenticated owner/admin cookie)  
**Request:**
```json
{
  "razorpay_order_id": "order_...",
  "razorpay_payment_id": "pay_...",
  "razorpay_signature": "<hmac_sha256_hex>"
}
```

**Response (`200 OK`):**
```json
{
  "status": "paid",
  "provisioning_status": "completed",
  "already_processed": false,
  "order_id": "ord_...",
  "razorpay_order_id": "order_...",
  "razorpay_payment_id": "pay_...",
  "tenant_id": "sunrise-cafe",
  "subscription_id": "sub_...",
  "payment_mode": "test"
}
```

### `GET /api/billing/razorpay/orders/{order_id}`
Polls order and provisioning status (e.g., if the user closed the tab or `verify-payment` is awaiting webhook confirmation).

**Headers:** `X-Checkout-Token: <checkout_token>` (or authenticated owner/admin cookie)

### `POST /api/billing/razorpay/webhook`
Server-to-server Razorpay webhook receiver (`X-Razorpay-Signature`, `X-Razorpay-Event-Id`). Handles `payment.captured`, `order.paid`, `payment.failed` (never downgrades `paid`), and `refund.created` / `refund.processed` (tracks partial vs full refunds).
