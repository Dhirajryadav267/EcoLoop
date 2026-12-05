# Security

This records the controls in place and the review done at release (Phase 8). Each control lists where it's enforced and the test that covers it.

## Controls

| Area | Control | Where / tested by |
|---|---|---|
| Passwords | Argon2id hashing; length-based policy and common-password block-list; constant-time comparison for unknown accounts | `core/security.py`, `services/passwords.py`; `test_auth.py` |
| Sessions | 15-min access JWT in memory; 30-day refresh token in an `HttpOnly; Secure; SameSite=Lax` cookie scoped to `/api/v1/auth`; hash-only storage; rotation; family revocation on reuse; sign out everywhere | `services/auth.py`; `test_replayed_refresh_token_revokes_whole_session_family` and related tests |
| Google OAuth | Authorization code + PKCE; signed state cookie; ID token signature, issuer, audience, expiry and nonce checked; verified email required; admin accounts never linked by email; unverified passwords discarded on link | `services/google_oauth.py`; `test_google_oauth.py` (forged state, wrong audience or issuer, expired, replayed nonce, takeover) |
| Authorization | Every permission is checked on the server (`require_roles`, ownership checks); other users' records return 404 rather than 403 | `api/deps.py`, services; IDOR tests in `test_food.py`, `test_ewaste.py`, `test_onboarding.py`, `test_notifications.py` |
| Partners | Only **verified** NGOs and recyclers can discover, request or accept; renaming sends a partner back for verification | `services/food.py`, `services/ewaste.py`, `services/onboarding.py` |
| Privacy | Exact addresses and phone numbers are shared only with the accepted NGO or collector, or the recycler after it accepts; others see the city and a ~1 km area | `to_out` in food and e-waste services; tested |
| Concurrency | Critical transitions lock the row (`SELECT … FOR UPDATE`), so a donation can't be accepted twice; unique constraints prevent duplicate requests | `services/food.py`; tests run on PostgreSQL in CI |
| Uploads | Files never pass through the API; the server generates storage keys; declared type and size are checked; stored bytes are verified (magic bytes, full decode, dimensions, decompression-bomb cap); failures are deleted; private bucket with 1-hour signed view links | `services/uploads.py`; `test_food.py` upload tests |
| Supabase | Row Level Security enabled with no policies on **every** table, so nothing is reachable via the public Data API; the service-role key is server-only | migrations; `test_every_table_has_row_level_security_enabled` |
| Rate limiting | PostgreSQL-backed fixed windows for login, registration, password flows, uploads, AI, geocoding and routing | `services/rate_limit.py`; `test_login_is_rate_limited_per_email` |
| Input | Pydantic schemas on every endpoint; `CHECK` constraints in the database; no ORM objects returned directly | schemas, models |
| Errors | One error envelope; stack traces only in server logs; request IDs for correlation | `core/errors.py`; `test_health.py` |
| Secrets | Environment variables only; health endpoints report booleans, never values; production refuses to run with a weak `SECRET_KEY` | `core/config.py`; `test_services_never_leaks_secret_values` |
| AI | Keys server-side; only the submitting user's text or photo (or aggregate figures) is sent; replies validated; facts cross-checked against the user's text; no safety verdicts | `services/ai_assist.py`, `ml/classifier.py`; `test_ai.py`, `test_ewaste.py` |
| Audit | Security and workflow actions recorded with actor, entity and IP; admin viewer | `services/audit.py`; `test_admin.py` |
| Admin | Granted only through a GitHub workflow or another admin; bootstrap accounts must change their password; admins can't disable themselves or remove their own admin role | `cli.py`, `api/v1/admin.py`; tests |
| HTTP | HSTS, CSP (`script-src 'self'`, `frame-ancestors 'none'`, `object-src 'none'`), `X-Frame-Options: DENY`, `nosniff`, Referrer-Policy, Permissions-Policy (geolocation for this site only) | `vercel.json` |

## Release review (2026-12-05)

- **Dependency audit:** `npm audit --omit=dev`: 0 vulnerabilities. `pip-audit -r requirements.txt`: no known vulnerabilities.
- **Secret scan:** the repository was searched for NVIDIA, Supabase, Google, JWT and Postgres-password patterns. The only match is a deliberately fake value in a test.
- **Tests:** the full backend suite runs on SQLite and on PostgreSQL 16 in CI. Migrations are tested up, down and up again on PostgreSQL.

## Residual risks and recommendations

- **CSP `style-src 'unsafe-inline'`:** needed by Leaflet and chart libraries. Scripts remain restricted to `'self'`.
- **Admin bootstrap password:** the `ADMIN_INITIAL_PASSWORD` secret is only usable until each new admin's first sign-in, when a change is forced. Delete the secret once both admins have signed in.
- **`admin@ecoloop.com`:** the domain isn't controlled by the owner, so that account can't receive reset emails, and Google linking is blocked for admins by design. Prefer an admin address on a domain you control.
- **QA accounts:** the automated live checks created accounts named `ecoloop-qa-…@example.org` with no active listings. Disable them from Admin → Users.
- **Free-tier limits:** Supabase, Vercel Hobby, NVIDIA Build and Gmail SMTP all have quotas. AI and email failures fall back gracefully, but sustained traffic needs paid tiers.
