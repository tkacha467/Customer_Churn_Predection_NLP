# VAJRA Super Admin recovery on EC2

## Scope and delivery audit

Only the existing active user with normalized email `vajra.techworks@gmail.com` **and** `is_platform_admin = 1` may exercise platform privileges or recover the account. The address is fixed in server code. Changing the alert recipient, SMTP sender or browser inputs cannot redirect recovery. The password login, Turnstile gate and opaque session cookies or bearer tokens still use FastAPI and SQLite. OTP is for password reset. No new sign-in method or public registration exists. Customer review tokens and tenant memberships remain separate.

The marketing service runs from `/home/ubuntu/apps/vajra_ai` as `vajra-contact.service`. Nginx forwards `/api/contact` to Node on `127.0.0.1:3001`. The deployment supplies `/etc/vajra-ai/contact.env`. Repository inspection established the following behavior.

- [server/index.js](https://github.com/vidhi2626/vajra_ai/blob/HEAD/server/index.js) routes contact submissions to the Node handler.
- [server/contactHandler.js](https://github.com/vidhi2626/vajra_ai/blob/HEAD/server/contactHandler.js) fills missing settings from local dotenv files, validates the form, rate limits by IP and sends to the same fixed mailbox. A Resend key takes precedence, followed by SendGrid, then Nodemailer with a usable SMTP password. These are configuration branches. A delivery error does not cascade through providers. Gmail defaults to port 587 with required STARTTLS. Port 465 or `SMTP_SECURE=true` uses implicit TLS. The handler also has test and local logging paths. Source alone cannot identify which secrets are set on EC2.
- [package.json](https://github.com/vidhi2626/vajra_ai/blob/HEAD/package.json) lists Nodemailer and Firebase. No marketing source or dependency changes are required. The Python application never calls the contact endpoint or Firebase.

Use the SMTP settings only after the operator confirms a working mailbox, authorized sender and TLS. If contact delivery currently uses Resend or SendGrid alone, configure SMTP or SES separately. Inject only the required values into the **FastAPI service** through a dedicated root-readable systemd environment file or a secret manager. Do not copy the contact environment wholesale, print its contents, pass secrets on the command line or put secrets in Vite variables. Prefer dedicated revocable sender credentials. Existing alert transport settings can affect incident delivery independently. Keep alert mock and pause flags at their approved values.

## Configuration

| FastAPI setting | Deployment requirement |
| --- | --- |
| `ENVIRONMENT`, `COOKIE_SECURE`, `WEB_CONCURRENCY` | Use `production`, `true`, `1` respectively. Use `staging` for rehearsal. |
| `REVIEW_DB_PATH`, `BUSINESS_LINKS_PATH`, `SECURITY_DB_PATH`, `DOCUMENTS_PATH` | Preserve current persistent paths and permissions. OTP content never enters either database or the security outbox. |
| `OWNER_SESSION_SECRET`, `PRODUCT_A_CUSTOMER_SESSION_SECRET`, `SECURITY_HMAC_SECRET` | Retain separate existing secrets, each at least 32 characters. Retire `OWNER_PASSWORD`. |
| `VAJRA_OTP_HMAC_SECRET` | Independent random key, generate 32 random bytes and store as 64 hex characters. Same value across VAJRA workers. Never share with QR. Missing or shorter than 32 bytes disables recovery. |
| `REDIS_URL` or `VALKEY_URL`, `REDIS_FAILURE_POLICY` | First nonempty URL wins. Use private Valkey 8+ with primary writes, cluster mode disabled, no eviction and `fail_closed`. Use verified `rediss://` for remote connections and `REDIS_SSL_CA_CERTS` if needed. Existing localhost production deployments require explicit `ALLOW_LOCALHOST_REDIS_IN_PRODUCTION=true`. |
| `ALLOWED_HOSTS`, `CORS_ORIGINS`, `TRUSTED_PROXIES` | Exact hostnames and HTTPS origins. Trust only the adjacent proxy. No wildcards. |
| `TURNSTILE_ENABLED`, `TURNSTILE_SITE_KEY`, `TURNSTILE_SECRET_KEY`, `TURNSTILE_ALLOWED_HOSTNAMES` | Keep enabled with valid deployment keys and real hostnames. Keep the official site verification URL. |
| `VAJRA_EMAIL_PROVIDER` | Explicitly set to `smtp` or `ses`. Unknown values fail closed. No mock, dev inbox or automatic fallback. |

**SMTP.** Supply `SMTP_HOST` (defaults to `smtp.gmail.com`) and `SMTP_PORT` (defaults to 587). Username precedence is `SMTP_USERNAME`, `SMTP_USER`, `GMAIL_USER`. Password precedence is `SMTP_PASSWORD`, `SMTP_PASS`, `GMAIL_APP_PASSWORD`. Supply an explicit username even if Node relies on its default. Sender precedence is `SMTP_FROM_EMAIL`, `EMAIL_FROM`, `SMTP_FROM`, then username. Use a provider-approved app password or relay credential. Use 465 for implicit TLS or 587 for required STARTTLS. On another implicit TLS port set `SMTP_SECURE=true`. Certificate and hostname validation always apply. The alert flag `SMTP_USE_TLS=false` cannot downgrade OTP transport.

**Amazon SES API.** Install the declared boto3 dependency. Set `AWS_REGION` or `AWS_DEFAULT_REGION` and `SES_FROM_EMAIL`. Use an EC2 instance profile with only `ses:SendEmail` on the regional verified sender identity ARN. Restrict `ses:FromAddress` and `ForAllValues:StringEquals` on `ses:Recipients` to the sender and approved recipient respectively. Do not grant raw email or wildcard send access. No static AWS keys are required. Confirm sender verification in the selected region and, in the sandbox, recipient verification. SES SMTP credentials instead use the SMTP provider. Disable SDK debug logging and request-body capture at Nginx, APM and application layers. SES acceptance requires a MessageId. SMTP acceptance requires a successful send with no refused recipient. Acceptance is not proof of inbox delivery.

## API and storage

1. POST `/api/auth/admin/recovery/request` with JSON `{}`. No email, message or namespace input is allowed. Keep the returned random `challenge_id` in the current page only. A resend uses the same endpoint and replaces the old challenge. Returning to sign-in or reloading loses the ID.
2. POST `/api/auth/admin/recovery/reset` with `challenge_id`, `otp` as a six-character ASCII digit string including any leading zeroes, and `new_password` of 12–256 characters excluding outer padding for the minimum. No separate verification token or login cookie is issued. Sign in again with the new password.
3. Invalid, exhausted, stale or replayed challenges return 400. Invalid input returns 422, insecure transport or disallowed origin 403, throttling 429 with Retry-After, and unavailable dependencies 503. After an uncertain delivery or database failure request a fresh code once the cooldown expires.

Valkey stores the HMAC-SHA256 digest bound to the challenge, account ID and current password hash, plus the random ID and remaining attempts. The six digits are generated with Python secrets. Activation follows provider acceptance. A 300-second TTL never slides. WATCH/MULTI/EXEC consumes a code once or deletes it on the fifth failure. A 60-second account cooldown applies even on failed delivery. Fixed windows allow five sends per IP per 15 minutes, five per account per hour, ten verification requests per IP and twenty per account per 15 minutes. IPv6 uses the shared subnet normalization. Reserve `vajra:auth:v1:login:*` and `vajra:auth:v1:password-reset:*` for VAJRA. QR is a separate deployment with its own credentials and `qr:auth:v1:*` namespace. Never flush shared Valkey. Login uses Lua and recovery uses transactions. Allow both on the VAJRA principal.

The code is consumed before the database commit. A single SQLite transaction rechecks the active role, identity and old hash, writes a freshly salted scrypt hash (N=16384, r=8, p=5) and revokes all sessions for that user. Session creation checks the password version under the write lock. No schema or WAL change is needed.

## Deployment

1. In an isolated test environment with Valkey listening on loopback port 6379, set `REDIS_URL=redis://127.0.0.1:6379/0` and install requirements. Never point the tests at a shared or production instance. Run the backend suite and both frontend builds below. The live concurrency test uses the isolated store and intercepts mail.
2. Check the production database for the approved active admin and an active default tenant without exporting password hashes. Arrange individual tenant logins for anyone still using password-only access. Other previously flagged administrators will lose platform access. If the approved account is absent, an authorized operator may run `.venv/bin/python Project_Files/Scripts/create_tenant_owner.py --email vajra.techworks@gmail.com --tenant default_business --platform-admin` from the repository with production settings and a secure interactive prompt. Use a trusted, non-recorded TTY with OWNER_BOOTSTRAP_PASSWORD unset. The tool prompts twice, creates no tenant membership, and refuses inactive or missing tenants. For emergency rotation only, append --emergency-reset to that command while signed into the host with authorized operator access. It rechecks the approved active account, rotates its hash and revokes all sessions atomically. Record the incident and time separately without credentials. Audit an existing non-admin account separately. The tool refuses automatic promotion.
3. Take a hot backup with `.venv/bin/python Project_Files/Scripts/backup_restore.py backup` and verify the resulting directory using the same script's `verify` command. Retain the previous backend image, frontend assets and protected configuration. No database migration is required.
4. Rehearse on staging. Configure private Valkey, sender and secrets. Restrict inbound EC2 traffic to the TLS edge. Bind FastAPI to loopback behind local Nginx. Overwrite Host, X-Forwarded-Proto and X-Forwarded-For with trusted values. With direct Nginx termination use Uvicorn `--proxy-headers --forwarded-allow-ips=127.0.0.1` and pass the real peer address. Reject HTTP auth requests before reading bodies. Disable logging of query strings and bodies on auth paths. Keep `/api/contact` routed to Node and `/api/auth/` routed to FastAPI.
5. Deploy backend and NastaGhar assets together. Drain old workers first to avoid mixed authorization rules and split rate limits. The new login key prefix starts a fresh rate window. Keep edge limits active during cutover. Restart the existing FastAPI unit with its updated environment and verify `/healthz`. Leave the contact service running.
6. With approval for a real staging delivery, use **Forgot password?** on the Admin page. Confirm the authorized inbox receives one code, immediate resend returns 429, and a reset invalidates previous sessions and the old password. Verify HTTPS-only login, tenant boundaries, no secrets in logs and unchanged marketing contact behavior. Never reset production credentials as a smoke test. Monitor 429/503 counts, Valkey errors, provider rejections and bounces without recording codes.

```bash
export PYTHONPATH="$PWD"
.venv/bin/pytest Project_Files/Tests/
npm --prefix NastaGhar/frontend run build
npm --prefix Digital_Card/frontend run build
```

## Rollback

Block both recovery endpoints at the edge and remove `VAJRA_OTP_HMAC_SECRET` from all workers. Restart FastAPI and wait at least five minutes or rotate the key before reopening. Remove any new sender permission or revoke the dedicated app credential if needed. Restore the last compatible frontend. Keep the authorization fixes in place. If an older backend would restore password-only access or trust other privileged accounts, keep public administrator access closed and deploy a patched build before reopening. Preserve the current database, password hashes and session revocations. A pre-reset backup could revive old passwords and sessions. Restore only for database corruption, into an isolated destination, with a fresh credential reset and revocation before reconnecting. Recheck tenant login, TLS and contact delivery.

See [OWASP account recovery](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html), [SES IAM conditions](https://docs.aws.amazon.com/ses/latest/dg/control-user-access.html), [SES sandbox restrictions](https://docs.aws.amazon.com/ses/latest/dg/request-production-access.html).
