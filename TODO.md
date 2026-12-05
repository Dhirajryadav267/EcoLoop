# EcoLoop — Development Checklist

`[x]` done and tested · `[ ]` not started

## Phase 1 — Foundation ✅
- [x] Architecture plan ([docs/architecture.md](docs/architecture.md))
- [x] Vercel + Supabase hosting layout (`vercel.json`, `api/index.py`)
- [x] FastAPI app: settings validation, JSON logging, request IDs, safe error envelope
- [x] SQLAlchemy models + Alembic migration `0001` (identity, sessions, settings, audit)
- [x] Health endpoints: liveness, readiness, integration status
- [x] React/Vite/TS/Tailwind/shadcn frontend: landing page, platform status page, 404
- [x] Backend tests (17) and frontend tests (4)
- [x] GitHub Actions: tests, build, Supabase migrations
- [x] Setup and deployment docs ([docs/setup.md](docs/setup.md))

## Phase 2 — Authentication ✅
- [x] Argon2id password hashing, registration, login, logout, sign out everywhere
- [x] Access JWT (memory) + rotating refresh cookie with reuse detection
- [x] Password reset (single-use, 30 min; email via optional SMTP)
- [x] Google OAuth: PKCE, signed state cookie, ID-token validation (signature, iss, aud, exp, nonce)
- [x] Account linking by verified email; admin accounts never linked; unverified passwords discarded
- [x] Role onboarding (admin not self-assignable); admin bootstrap via GitHub Action + forced password change
- [x] Profile API + account page; protected routes; backend role/onboarding dependencies
- [x] Database-backed rate limiting
- [x] Tests: 54 backend, 11 frontend; [docs/authentication.md](docs/authentication.md)
- [ ] Optional: link Google from the Account page for existing (incl. admin) accounts

## Phase 2b — Full onboarding ✅
- [x] Step-by-step onboarding: name & phone, optional password (Google users), location, roles, role details, review
- [x] Location picker: Nominatim search + reverse geocoding (cached, 1 req/s global), browser location, draggable map pin
- [x] Organizations (NGO / recycler / food business) with verification status; volunteer details
- [x] Account page: edit personal details, location, organizations, volunteer details
- [x] Admin partner verification page (verify / reject with reason); renaming re-triggers verification
- [x] Accounts from the old roles-only setup are re-onboarded once (migration 0004)

## Phase 3 — Food rescue ✅
- [x] Uploads: signed direct-to-Supabase uploads, server-side verification (magic bytes, decode, size, dimensions), private bucket, signed view links
- [x] Food categories table (seeded reference data, admin-manageable)
- [x] Donations: all brief fields, backend validation (deadline vs preparation vs safe-until, no future prep times, 15-min publish lead)
- [x] Lifecycle state machine with role checks; lazy expiry; donor cancel; admin removal
- [x] Verified-NGO discovery (radius, category, diet, quantity, deadline, sort) with list + map; approximate location until accepted
- [x] Requests: duplicate prevention, category check, row-locked acceptance (no double claims), auto-decline others, withdraw
- [x] Pickups: NGO team or nearby volunteer; hand back; picked up → delivered → completed
- [x] Deterministic NGO matching with configurable weights (`system_settings.food_matching_weights`) and reasons
- [x] Analytics from impact records; meal estimate only for plates/portions (labelled)
- [x] Pages: my donations, editor, detail (role-aware), discover, NGO requests, my pickups; landing-page impact; dashboard tools
- [x] Tests: 104 backend, 17 frontend
- [ ] Partial claims (split one donation across several NGOs)
- [ ] Organization verification document uploads (upload plumbing exists: purpose `org_document`)
- [ ] Demonstration seed script (planned with Phase 4 so it covers both modules)

## Phase 4 — E-waste ✅
- [x] E-waste categories table (13, incl. tablets), seeded reference data
- [x] Photo classification via NVIDIA vision model behind a provider interface; every attempt logged (`ai_prediction_logs`)
- [x] Honest fallbacks: no model → manual; provider error/timeout → manual; low model-reported likelihood (< `EWASTE_CONFIDENCE_THRESHOLD`, 0.6) → manual
- [x] AI-predicted vs user-confirmed category stored separately; suggestion copied from the server log (not client input)
- [x] Requests with items (quantity, weight, condition), pickup location, availability window
- [x] Deterministic recycler matching (radius, all categories accepted, capacity, load) with reasons and ineligibility explanations
- [x] Full lifecycle with recycler accept/decline, scheduling, receipt weight, processing, recycled, completed; citizen cancel before pickup
- [x] Exact address and requester contact only after the recycler accepts
- [x] E-waste analytics from impact records (weight = recorded receipt weights)
- [x] Pages: my collections, new request (photo → suggestion → confirm), detail (choose recycler / recycler actions), recycler queue
- [x] Tests: 120 backend, 18 frontend
- [ ] Local MobileNetV3/ResNet18 classifier (Phase 5: dataset + license review, training, measured evaluation)

## Phase 5 — AI ✅
- [x] NVIDIA Build client: server-side key, timeouts, empty/unparseable reply detection, robust JSON extraction
- [x] Food listing assistant: AI or rule-based; quantity/diet verified against the donor's own text; times/storage/safety never filled
- [x] E-waste preparation guide per category (curated text, not generated)
- [x] EcoLoop assistant: platform facts + public figures only, no personal data; FAQ fallback; rate-limited
- [x] AI monitoring: every call logged (status, latency; no content); `GET /admin/ai/status`
- [x] Local classifier groundwork in `ml/`: dataset/license review, training, held-out evaluation report, ONNX export
- [ ] Train and evaluate a local model (needs a license-checked dataset; no accuracy claimed until `evaluation.json` exists)
- [ ] Admin analytics summary (Phase 7, with the admin dashboard)

## Phase 6 — Maps & notifications ✅
- [x] Leaflet/OSM maps: location picker, donation/collection maps, discovery map (approximate circles until accepted)
- [x] Nominatim search + reverse geocoding (deliberate lookups, cached 30 days, global 1 req/s, identifying User-Agent)
- [x] Straight-line distances only (labelled); "Get directions" opens OpenStreetMap; optional OSRM endpoint when `OSRM_URL` is set
- [x] In-app notifications for every workflow event, bell with unread count, notifications page, mark read / all read
- [x] Broadcasts: new listing → nearby verified NGOs that accept the category; new partner → admins; re-verification → admins
- [x] Email only for account matters (owner's decision, to stay within free SMTP limits): confirmation link on sign-up, password reset, password changed; sent after the response
- [x] Tests: 141 backend, 22 frontend

## Phase 7 — Administration & analytics ✅
- [x] Admin area `/admin`: overview tiles + 30-day charts (record-based, table view), AI status, AI/rules summary of aggregates
- [x] Users: search/filter, disable/enable (revokes sessions), add/remove roles (no self-lockout), notifies the user
- [x] Partner verification (Phase 2b), workflow monitoring for donations and e-waste requests
- [x] Audit log viewer with action/actor filters and cursor paging
- [x] Category management (add, rename, activate/deactivate) for food and e-waste
- [x] Settings: matching weights for food→NGO and e-waste→recycler
- [x] Tests: 157 backend, 25 frontend

## Phase 8 — Quality & release ✅
- [x] CI: full backend suite on PostgreSQL 16 (row locks, upserts, constraints); migrations up/down/up on PostgreSQL
- [x] Security review ([docs/security.md](docs/security.md)): dependency audits clean, secret scan, RLS coverage guard test
- [x] Security headers (CSP, HSTS, frame denial, permissions policy) and long-cache static assets
- [x] Performance: map/chart/form-heavy pages lazy-loaded (Leaflet and Recharts in separate chunks)
- [x] Demonstration seed (25 accounts, 10 donations, 10 e-waste requests across all states) with reset; manual workflow
- [x] Final docs: README, setup (workflows, troubleshooting), security, limitations, future work

## Post-release updates ✅
- [x] Add roles after onboarding (Account → Add a role)
- [x] Google Sign-In for admins with Gmail addresses
- [x] Account deletion: admin and self-service, 30-day restore, daily permanent purge

## Backlog
- [ ] Partial claims (split a donation across NGOs)
- [ ] Partner verification document uploads (`org_document` upload purpose exists)
- [ ] Train and evaluate the local classifier (`ml/`)
- [ ] Reviews and ratings; organization teams
