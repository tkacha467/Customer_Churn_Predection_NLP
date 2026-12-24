# VAJRA Phase 4B — Controlled Live Razorpay Checkout

## Architecture
- Reuses existing Super Admin authentication (`require_platform_admin`) to issue short-lived, revocable, single-checkout grants (`private_checkout_grants` table, SHA-256 hashed opaque tokens).
- Controlled by `RAZORPAY_PRIVATE_CHECKOUT_ENABLED=false` (default disabled).
- Public `RAZORPAY_ENABLED=false` remains authoritative for all unauthenticated/unauthorized visitors (`POST /api/billing/razorpay/create-order` returns HTTP `503`).
- An authorized operator supplies `X-Private-Checkout-Grant` in memory only (never in Vite env, URLs, or browser storage).
- `create_razorpay_order` binds the grant strictly to `(allowed_email, allowed_slug, allowed_plan_code, allowed_billing_cycle)` and atomically reserves `orders_created < max_orders` inside `BEGIN IMMEDIATE` before calling Razorpay.
- Orders created under a grant record `private_grant_id`, allowing `verify-payment`, `/orders/{id}`, and `/webhook` reconciliation even after the grant expires or is revoked.

## Rollback Plan
1. Immediately revoke active grants via `POST /api/platform/billing/razorpay/private-grants/{grant_id}/revoke` or set `RAZORPAY_PRIVATE_CHECKOUT_ENABLED=false`.
2. Revert `feature/razorpay-controlled-live-checkout` and restart `vajra-api.service` (existing tenants, subscriptions, and `payment_orders` are preserved).
