# Authentication

EcoLoop supports **email and password** and, optionally, **Google Sign-In**. Email and password always works, whether or not Google is configured.

## Sessions

| Token | Where it lives | Lifetime | Notes |
|---|---|---|---|
| Access token (JWT, HS256, signed with `SECRET_KEY`) | Browser memory only | 15 min (`ACCESS_TOKEN_MINUTES`) | Sent as `Authorization: Bearer …` |
| Refresh token (random, 64 chars) | `ecoloop_refresh` cookie: `HttpOnly; Secure; SameSite=Lax; Path=/api/v1/auth` | 30 days (`REFRESH_TOKEN_DAYS`) | Only its SHA-256 hash is stored in the database |

- **Rotation.** Every `POST /auth/refresh` revokes the presented refresh token and issues a new one in the same *family*.
- **Theft detection.** Presenting an already-rotated token revokes the whole family, which signs out every session descended from that login. A 30-second grace window lets two browser tabs refresh at the same moment without triggering this.
- **Sign-out** revokes the current refresh token. **Sign out on all devices** revokes all of the user's tokens. A password reset does the same.
- Each user is loaded from the database on every request, so a disabled account or removed role takes effect immediately rather than when the token expires.

## Email and password

- Passwords are hashed with **Argon2id** (`argon2-cffi`). Plaintext passwords are never stored or logged.
- **Policy:** 8–128 characters, not a common password, and not the email address (length-based, following NIST SP 800-63B).
- **Login** returns the same error for an unknown email and a wrong password. Unknown emails still run a password-hash check so response time doesn't reveal which accounts exist.
- **Rate limits**, stored in PostgreSQL so they hold across serverless instances:

| Action | Limit |
|---|---|
| Login | 10 per email and 50 per IP, per 15 min |
| Register | 10 per IP, per hour |
| Forgot password | 3 per email and 10 per IP, per hour |
| Reset password | 20 per IP, per hour |
| Change password | 10 per user, per 15 min |
| Google callback | 30 per IP, per 15 min |

- **Password reset:** `POST /auth/password/forgot` always answers `202` with the same message. If the account exists, a single-use link valid for 30 minutes is emailed. Using the link marks the email verified and signs out all sessions. Sending needs SMTP (see below); without it, the page says reset emails are unavailable.

## Google Sign-In

Authorization-code flow with **PKCE**, using Authlib's OAuth2 client. ID tokens are verified with PyJWT against Google's published keys.

```mermaid
sequenceDiagram
  participant B as Browser
  participant A as EcoLoop API
  participant G as Google
  B->>A: GET /auth/google/login?next=/dashboard
  A-->>B: 302 to Google + signed cookie {state, nonce, PKCE verifier} (10 min)
  B->>G: consent
  G-->>B: 302 /api/v1/auth/google/callback?code&state
  B->>A: callback (cookie returned)
  A->>A: state == cookie.state?
  A->>G: exchange code + verifier
  G-->>A: id_token
  A->>A: verify signature, iss, aud, exp, nonce, email_verified
  A-->>B: 302 /auth/callback + refresh cookie
  B->>A: POST /auth/refresh → access token
```

**Account rules:**
1. A known Google subject (`sub`) signs into its linked account.
2. Otherwise, if an account has the same **verified** Google email, it is linked to the existing account.
   - If that account's password was never verified, the password is **discarded** and its sessions revoked. This stops someone registering a victim's address ahead of time.
   - **Admin accounts are linked by email only for Google-owned addresses** (`@gmail.com`, `@googlemail.com`), where Google owns the domain and addresses are never reissued. Admins on any other domain sign in with their password, because a custom domain can change hands. A linked admin keeps their password.
3. Otherwise a new account is created with **no roles**, and the user picks roles during onboarding. Google users are never given privileged roles automatically.

### Google Cloud Console setup
1. At <https://console.cloud.google.com>, create a project and open **Google Auth Platform → Get started**. Use audience **External**.
2. Under **Branding**, add the authorized domain (e.g. `ecoloope.vercel.app`).
3. Under **Clients**, create a **Web application** client:
   - Authorized JavaScript origin: `https://<your-site>`
   - Authorized redirect URI: `https://<your-site>/api/v1/auth/google/callback`
4. Set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` and `GOOGLE_REDIRECT_URI` (the redirect URI above) in Vercel.
5. While the app is in **Testing** mode, only listed test users can sign in. **Publish** it for everyone. The `openid email profile` scopes don't require Google's verification review.

## Roles and onboarding

- New accounts choose one or more of: `citizen`, `food_donor`, `ngo`, `recycler`, `volunteer`. `admin` can't be self-assigned.
- Backend dependencies: `get_current_user`, `get_onboarded_user`, and `require_roles(Role.X, …)`. Organization roles (NGO, recycler) will also need a **verified organization** before partner features unlock (Phase 3/4).

## Administrators

Admins are granted with **GitHub → Actions → "Grant admin" → Run workflow**, entering one or more emails separated by spaces.
- **Existing account:** gains the admin role and keeps its password.
- **No account yet:** created with the password from the `ADMIN_INITIAL_PASSWORD` secret (in the `production` environment). It must **choose a new password at first sign-in**, and every other endpoint returns `403 password_change_required` until it does.
- No password is ever committed to the repository or passed on a command line.

The same command can be run from a terminal with `DATABASE_URL` set: `python -m app.cli grant-admin you@example.org`.

## Email confirmation

Email-and-password sign-ups get a single-use **confirmation link** (valid 48 hours) through `POST /auth/email/verify`. The dashboard shows a banner with **Resend link** (`POST /auth/email/resend`, 3 per hour) until the address is confirmed. Google sign-ups are confirmed by Google. A password reset also confirms the address.

## What is emailed

EcoLoop emails **only account matters**: the confirmation link, the password-reset link, and "your password was changed / reset". Everything about donations, collections, pickups and verification is an **in-app notification** (bell icon). This keeps sending well within free SMTP limits, such as Gmail's daily cap. Emails are sent after the HTTP response, so nobody waits for SMTP.

## Email (optional, free)

Password-reset emails use SMTP. With Gmail: turn on 2-Step Verification, create an **App password**, then set:

```
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USERNAME=you@gmail.com
SMTP_PASSWORD=<16-character app password>
SMTP_FROM=EcoLoop <you@gmail.com>
```

## Account deletion

- **Admin → Users → Delete…** or **Account → Delete my account** (password plus typing DELETE) soft-deletes the account. It is signed out everywhere, its Google link is released, and its open donations and requests are cancelled.
- **Restore window: 30 days.** Admins can restore any deleted account. A user who deleted their own account cancels it by signing in again. While deleted, the email can't be registered again.
- **After 30 days** a daily Vercel Cron job (`/api/v1/health/purge-deleted-accounts`, 03:00 UTC) erases the account and everything that cascades from it. Impact records stay, anonymised, so platform totals remain correct.
- Admins can't delete their own account.
