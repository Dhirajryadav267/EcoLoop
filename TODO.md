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

## Phase 2 — Authentication
- [ ] Password hashing (Argon2), registration, login, logout
- [ ] Access JWT + rotating refresh token (HttpOnly cookie) with reuse detection
- [ ] Password reset flow (optional SMTP; link shown in logs when SMTP is not configured)
- [ ] Google OAuth authorization-code flow with PKCE, state cookie, ID-token validation
- [ ] Account linking via verified email; no privileged roles for Google users
- [ ] Role onboarding; admin bootstrap CLI using environment variables
- [ ] Profile management API + pages
- [ ] Protected routes (frontend) and role/ownership dependencies (backend)
- [ ] Database-backed rate limiting on auth endpoints
- [ ] Auth tests; `docs/authentication.md` including Google Cloud Console setup

## Phase 3 — Food rescue
- [ ] Organizations + verification documents (Supabase Storage, private)
- [ ] Storage abstraction + upload validation (type, size, dimensions)
- [ ] Donation CRUD and validation, lifecycle state machine, expiry
- [ ] NGO discovery (filters, distance), requests, duplicate/over-claim prevention
- [ ] Deterministic weighted matching with explanations
- [ ] Pickup assignment and tracking; history; dashboards
- [ ] Demonstration seed script + reset command

## Phase 4 — E-waste
- [ ] Categories, requests, items; confirmation of the AI-suggested vs user-selected category
- [ ] Recycler profiles, matching, acceptance, collection lifecycle
- [ ] Citizen and recycler dashboards

## Phase 5 — AI
- [ ] NVIDIA Build client (timeouts, validation, logging, health)
- [ ] Food listing assistant (structured JSON), e-waste explainer, platform assistant
- [ ] Classification: dataset and license review, offline training, serving decision, honest fallback
- [ ] `docs/ai-models.md`

## Phase 6 — Maps & notifications
- [ ] Leaflet maps, Nominatim lookups (cached, rate-limited), optional OSRM
- [ ] In-app notifications, unread counts; optional SMTP email

## Phase 7 — Administration & analytics
- [ ] User/role management, partner verification, workflow monitoring, audit log viewer
- [ ] Analytics from database records (estimates labelled), admin AI summary

## Phase 8 — Quality & release
- [ ] Integration tests against PostgreSQL, security review, performance review
- [ ] Final documentation
