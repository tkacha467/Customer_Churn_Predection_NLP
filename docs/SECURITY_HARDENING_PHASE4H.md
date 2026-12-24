# Phase 4H Security Hardening — Nginx, CSP & Cache-Control

## 1. Security Headers (`deploy/nginx/snippets/vajra-security-headers.conf`)
- `Strict-Transport-Security: max-age=300` (HTTPS only; no `includeSubDomains` or `preload` during initial rollout).
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: SAMEORIGIN`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Permissions-Policy`: allows `camera=(self)` (QR scanning), `clipboard-write=(self)` (copy review/card links), and `payment=(self "https://checkout.razorpay.com" "https://api.razorpay.com")`; disables `geolocation=()` and `microphone=()`.
- `Content-Security-Policy-Report-Only`: validated in Report-Only mode before enforcement.

## 2. CSP Origins & Documented Exceptions
- `script-src 'self' https://checkout.razorpay.com https://challenges.cloudflare.com` — zero `'unsafe-inline'`, zero `'unsafe-eval'` (`vajra_ai` `crypto.randomUUID` polyfill moved to `/assets/js/crypto-polyfill.js`).
- `style-src 'self' 'unsafe-inline' https://fonts.googleapis.com` — `'unsafe-inline'` required for React/Tailwind inline styles.
- `font-src 'self' https://fonts.gstatic.com data:`
- `img-src 'self' data: blob: https:` — `data:`/`blob:` required for QR code PNG/SVG downloads and previews; `https:` for tenant logos.
- `connect-src 'self' https://api.razorpay.com https://lumberjack.razorpay.com https://firestore.googleapis.com https://*.googleapis.com`
- `frame-src 'self' https://api.razorpay.com https://checkout.razorpay.com https://challenges.cloudflare.com`

## 3. Report-Only Violation Collection Strategy
No centralized CSP report collector is deployed yet. During the Report-Only soak period, validate violations in browser DevTools Console and an optional temporary `document.addEventListener('securitypolicyviolation', ...)` check in QA, distinguishing genuine app violations from browser-extension noise before switching `Content-Security-Policy-Report-Only` to `Content-Security-Policy`.

## 4. Cache-Control Policy
- `no-store`: `/api/`, `/api/contact`, `/healthz`, `/qr-api/`, `/admin`, `/login`, `/qr/login`, `/b/*/login`, `/b/*/activate`, and FastAPI `/api/auth/*`, `/api/platform/*`, `/api/billing/*`.
- `no-cache`: public marketing HTML (`/`, `/pricing`, `/contact-us`, legal pages) and `/qr/`.
- Default static caching: hashed `/assets/` and `/qr/assets/`.

## 5. Deployment & Rollback (When Approved)
1. Back up `/etc/nginx/nginx.conf`, `/etc/nginx/sites-available/vajra`, and `/etc/nginx/sites-available/staging-webhooks.vajra-tech.in`.
2. Copy `deploy/nginx/snippets/vajra-security-headers.conf` -> `/etc/nginx/snippets/vajra-security-headers.conf`, and `vajra.conf` / `staging-webhooks.vajra-tech.in.conf` -> `/etc/nginx/sites-available/`.
3. Enable `server_tokens off;` in `/etc/nginx/nginx.conf`.
4. Run `sudo nginx -t && sudo systemctl reload nginx`.
5. **Rollback:** Restore backed-up Nginx files, run `sudo nginx -t && sudo systemctl reload nginx`.
