# EcoLoop
# EcoLoop

**AI-Powered Smart Waste Management, Collection and Redistribution Platform**
*Give Waste a New Way Forward.*

Live: **https://ecoloope.vercel.app**

EcoLoop connects people who have something to give away with the people who can put it to good use:

- **Food rescue.** Restaurants, hotels, caterers, shops and households post surplus food. Verified NGOs nearby request it, the donor picks one, and the NGO's team or a volunteer collects and delivers it.
- **E-waste collection.** People photograph old electronics, get an AI category suggestion they confirm or correct, choose a verified recycler and follow the collection until the items are recycled.

Both modules share one account system, role-based permissions, partner verification, a live community feed with a map, in-app notifications, ratings and reviews, an admin area and analytics.

---

## Contents

1. [Who uses EcoLoop](#who-uses-ecoloop)
2. [How it works](#how-it-works)
3. [Features](#features)
4. [Architecture and technology](#architecture-and-technology)
5. [Set up your own copy](#set-up-your-own-copy)
6. [After deployment: first steps](#after-deployment-first-steps)
7. [Development and tests](#development-and-tests)
8. [Documentation](#documentation)
9. [Known limitations and future work](#known-limitations-and-future-work)

---

## Who uses EcoLoop

| Role | What they do |
|---|---|
| **Food donor** | Posts surplus food (individual or as a business), accepts one NGO's request, rates the NGO afterwards |
| **NGO** | Gets verified, finds and requests food nearby, assigns its team or a volunteer to collect, confirms completion, rates the donor |
| **Volunteer** | Receives pickup assignments from NGOs, marks food picked up and delivered |
| **Citizen** | Requests e-waste collection with photos, chooses a recycler, tracks the collection |
| **Recycler** | Gets verified, accepts or declines collections, schedules pickups, records receipt, processing and recycling |
| **Admin** | Verifies partners, manages users and roles, monitors workflows, sees the full history of every donation and collection (and each user's history and ratings), moderates food and e-waste reviews, tunes matching, reads the audit log |

One account can hold several roles (for example, citizen and food donor). Roles can be added later from **Account**. Admin is never self-assigned.

## How it works

**Food donation**

```
Donor posts food ─▶ NGOs nearby are notified ─▶ NGOs request ─▶ Donor accepts one
   ─▶ NGO assigns its team or a volunteer ─▶ Picked up ─▶ Delivered ─▶ NGO confirms: Completed
   ─▶ Donor and NGO rate each other
```

Listings expire automatically at the pickup deadline. Until a request is accepted, others see only an approximate area. The exact address and phone number go only to the accepted NGO and the person collecting.

**E-waste collection**

```
Citizen adds photos ─▶ AI suggests categories ─▶ Citizen confirms ─▶ Chooses a recycler (ranked, with reasons)
   ─▶ Recycler accepts ─▶ Schedules pickup ─▶ Picked up ─▶ Received (weight recorded)
   ─▶ Processing ─▶ Recycled ─▶ Completed
```

Every detail page shows a **Next step** panel that says whose turn it is ("Your turn" or "Waiting for the recycler"), and every step sends an in-app notification to the other side. Screens update automatically, without reloading.

**Community feed (Home → Live near you).** Every role sees every open food and e-waste post, as photo cards and on a map, filtered by Food / E-waste / Both and by distance (5–100 km or Everywhere). People who aren't part of a post see its photo, an approximate area (about 1 km) and the poster's first name, never contact details.

**Ratings and reviews.** After a completed donation, the donor rates the NGO and the NGO rates the donor (1–5 stars and an optional comment, once per side, within 60 days). Ratings appear on NGO requests, donation pages, the feed and each user's Account page. After a completed e-waste collection, the citizen and the recycler rate each other the same way. Admins can hide abusive reviews, which then stop counting.

**History.** Every dashboard shows your recent history and your ratings and latest reviews for each role you're rated in. A **Reviews** page lists what's waiting for your rating and every review about you; on phones, History and Reviews are one tap away in the top bar. Notifications ask both sides to rate each other when work completes, say when someone rates you, and can be filtered into Activity, Reviews and Account. Every user also has a History page listing each donation, received donation, pickup and e-waste collection they took part in: who donated it, which NGO received it, who collected it (or which recycler handled it), when it was picked up and delivered, and a shortcut to rate it if they haven't yet. Each detail page's timeline also names who did each step.

## Features

| Area | What works |
|---|---|
| Accounts | Email and password with a confirmation email, Google Sign-In (also for Gmail admins), password reset, rotating sessions with theft detection, rate limiting, self-service deletion with a 30-day restore window |
| Onboarding | Step by step: name and phone, optional password for Google users, location (search, GPS or map pin), roles, role details. You can switch to another account before finishing |
| Food rescue | Photo (camera or gallery, compressed in the browser), preparation time, storage, safe-until and pickup deadline; drafts; NGO discovery with filters and a map; row-locked acceptance; pickup assignment; full lifecycle; expiry |
| E-waste | Photo upload, AI suggestion with the model's own likelihood, user-confirmed category; quantity, weight and condition; recycler matching with reasons; full lifecycle |
| Matching | Deterministic, explainable scoring (distance, categories, capacity, workload) with admin-tunable weights |
| Feed and maps | Live community feed with photos, a map, a preview pop-up, refresh and auto-refresh; OpenStreetMap / Leaflet; approximate locations for non-participants |
| Reviews and history | Donor ↔ NGO and citizen ↔ recycler ratings after completion, per-user history of who donated, received and collected, star breakdown, recent reviews, admin moderation |
| AI (optional) | E-waste photo suggestions, food listing assistant (grounded in the donor's own text), "Ask EcoLoop" assistant, admin summary. Every AI feature has a non-AI fallback |
| Notifications | In-app bell for all activity, which also refreshes open screens. Email only for account matters (confirmation, password reset, password changed) |
| Administration | Overview with record-based charts, users, partner verification, workflow monitoring, reviews, audit log, categories, matching settings, AI status, platform status, API documentation with token help |
| Analytics | Calculated from completion records only. Meal estimates only for plates and portions, and labelled as estimates |

## Architecture and technology

```mermaid
flowchart LR
  Browser[React app] -->|pages| Static[Vercel static hosting]
  Browser -->|/api/*| API[FastAPI on a Vercel Python function]
  Browser -->|signed upload| Storage[(Supabase Storage, private)]
  API --> DB[(Supabase PostgreSQL, RLS on)]
  API --> Storage
  API -.-> NVIDIA[NVIDIA Build AI]
  API -.-> Google[Google OAuth]
  API -.-> OSM[Nominatim / OSRM]
  API -.->|account emails| SMTP[SMTP e.g. Gmail]
  GH[GitHub Actions] -->|tests, migrations| DB
```

| Layer | Technology |
|---|---|
| Frontend | React 19, Vite, TypeScript, Tailwind CSS, shadcn/ui, TanStack Query, React Router, React Hook Form, Zod, Recharts, Leaflet |
| Backend | Python, FastAPI, Pydantic, SQLAlchemy 2, Alembic, Argon2id, PyJWT, Authlib, Pillow, httpx |
| Data | Supabase PostgreSQL (Row Level Security on every table) and Supabase Storage (private bucket, signed URLs) |
| AI | NVIDIA Build hosted models; offline PyTorch training pipeline in [ml/](ml/README.md) |
| Hosting and CI | Vercel (frontend and serverless API, region `sin1`), GitHub Actions (tests on SQLite and PostgreSQL, migrations, admin and demo-data workflows) |

```
api/index.py          Vercel serverless entry point (imports backend/app)
backend/app/          FastAPI app: api/v1 routers, services (business rules), models, schemas, core
backend/alembic/      Database migrations 0001–0009
backend/tests/        Pytest suite
frontend/src/         React app: pages, features, components, layouts, services, types
ml/                   Offline classifier training, evaluation and ONNX export (not trained yet)
docs/                 Setup, architecture, database, API, authentication, AI models, security
.github/workflows/    CI, Grant admin, Demo data
vercel.json           Build, region, routing, security headers and the daily purge job
```

More detail: [docs/architecture.md](docs/architecture.md).

## Set up your own copy

Everything runs in the cloud: you don't need to install anything to deploy. You need free accounts on **GitHub**, **Supabase** and **Vercel**. Google, NVIDIA and an SMTP mailbox are optional. The full step-by-step guide with troubleshooting is in [docs/setup.md](docs/setup.md); this is the short version.

### 1. Supabase (database and file storage)

1. Create a project at <https://supabase.com> and note the **database password**. Note the **region** too (for example, Singapore `ap-southeast-1`).
2. Open **Connect** and copy two connection strings, replacing `[YOUR-PASSWORD]` (percent-encode special characters, e.g. `@` → `%40`):
   - **Transaction pooler** (port 6543) → `DATABASE_URL`, used by the app.
   - **Session pooler** (port 5432) → `SUPABASE_MIGRATIONS_DATABASE_URL`, used for migrations.
3. **Storage → New bucket** named `ecoloop-uploads`, **not public**.
4. **Project Settings → API:** copy the **Project URL** and the **secret / service_role key**. This key must only go into Vercel's server-side variables, never into frontend code.

### 2. GitHub (tests and migrations)

1. Fork or push this repository to GitHub.
2. **Settings → Environments → New environment** named `production`, then add these secrets:

   | Secret | Value | Used by |
   |---|---|---|
   | `SUPABASE_MIGRATIONS_DATABASE_URL` | Session pooler string | CI migrations, Grant admin, Demo data |
   | `ADMIN_INITIAL_PASSWORD` | A temporary password for new admins | Grant admin |
   | `DEMO_PASSWORD` | Password for demo accounts (optional) | Demo data |

Every push to `main` runs the tests, then applies database migrations to Supabase.

### 3. Vercel (website and API)

1. **Add New → Project**, import the repository and keep the root directory. Build settings come from `vercel.json`.
2. **Region:** set `"regions"` in [vercel.json](vercel.json) to the Vercel region closest to your Supabase region (`sin1` Singapore, `bom1` Mumbai, `fra1` Frankfurt, `iad1` Washington, …). A mismatch makes every page several seconds slower.
3. Add these **Environment Variables** (Production):

   | Variable | Required | Value |
   |---|---|---|
   | `ENVIRONMENT` | yes | `production` |
   | `SECRET_KEY` | yes | 32+ random characters |
   | `DATABASE_URL` | yes | Transaction pooler string |
   | `SUPABASE_URL` | yes | Project URL |
   | `SUPABASE_SERVICE_ROLE_KEY` | yes | Secret / service_role key |
   | `SUPABASE_STORAGE_BUCKET` | yes | `ecoloop-uploads` |
   | `FRONTEND_URL` | yes | Your site URL, e.g. `https://your-project.vercel.app` |
   | `NOMINATIM_USER_AGENT` | recommended | e.g. `EcoLoop/1.0 (contact@your-domain)`, required by the map search policy |
   | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM` | recommended | Account emails. A Gmail App password works |
   | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | optional | Google Sign-In ([how](docs/authentication.md#google-cloud-console-setup)) |
   | `NVIDIA_API_KEY`, `NVIDIA_MODEL`, `NVIDIA_VISION_MODEL` | optional | AI features ([tested models](docs/ai-models.md)) |
   | `EWASTE_CONFIDENCE_THRESHOLD` | optional | Default `0.6` |
   | `OSRM_URL` | optional | Driving routes; otherwise distances are straight-line |

4. **Deploy.** Later pushes to `main` redeploy automatically.

If a required setting is missing, the site still loads, and the status page names the missing setting (never its value) until you add it and redeploy.

### 4. Create the first admin

GitHub → **Actions → Grant admin → Run workflow**, then enter the admin email(s). New accounts get `ADMIN_INITIAL_PASSWORD` and must change it at first sign-in. Admins with a Gmail address can also sign in with Google.

### 5. Check it works

- Sign in as the admin and open **Administration → Platform status**. Database and File storage must be **Operational**; optional services show **Not enabled** until configured.
- `https://<your-site>/api/v1/health/ready` returns `{"status":"ok", …}`.
- Optional: GitHub → **Actions → Demo data → load** fills the platform with fictional accounts and records (`demo.*@example.org`). Don't run it on a database where sample data isn't wanted.

## After deployment: first steps

1. **Sign up** at `/register`, confirm the email, then complete onboarding (location and roles).
2. **NGOs and recyclers** are created as *pending*. An admin approves them under **Administration → Partner verification**. Only verified partners can request food or receive e-waste collections.
3. **Donors** post food from **Donate food**; **citizens** request collection from **Recycle e-waste** (take a photo or choose from the gallery).
4. Everyone follows progress on the detail pages and in **Home → Live near you**; the bell shows what changed.
5. **Admins** find everything under **Administration**. The overview shows platform figures, recent activity (who donated, received and collected) and review health (average rating, low ratings, hidden reviews); the tabs cover users (each with their history and ratings), history, reviews, audit log, categories, matching weights, platform status and the API documentation (with help getting a bearer token).

## Development and tests

You only need this to work on the code. Requirements: Python 3.12+ and Node 24+.

```bash
# Backend
cd backend
python -m venv .venv
.venv/Scripts/activate              # Windows; on macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest                    # 180+ tests on a throwaway SQLite database, never Supabase
uvicorn app.main:app --reload       # http://localhost:8000/api/docs (copy .env.example to .env first)

# Frontend (second terminal; /api is proxied to :8000)
cd frontend
npm install
npm run dev                         # http://localhost:5173
npm test                            # 45 tests
```

- CI also runs the whole backend suite on PostgreSQL 16 and checks that migrations match the models and downgrade cleanly.
- To test against PostgreSQL locally, set `TEST_DATABASE_URL` to a separate, disposable database.
- After changing models, create a migration: see [docs/setup.md](docs/setup.md#creating-a-migration).
- Windows: run Vitest from a path that starts with an uppercase drive letter (`C:\…`), or it fails with "failed to find the current suite".

**API.** Interactive documentation is at `/api/docs`. Get a token with `POST /api/v1/auth/token` (form fields `username` = email and `password`), or use **Authorize** in the docs; see [docs/api.md](docs/api.md#getting-a-bearer-token).

## Documentation

| Doc | Contents |
|---|---|
| [Setup and deployment](docs/setup.md) | Services, environment variables, region, workflows, testing, troubleshooting |
| [Architecture](docs/architecture.md) | Layers, serverless decisions, deviations from the original brief |
| [Database](docs/database.md) | Tables, ER diagram, state machines |
| [API](docs/api.md) | Every endpoint and how to get a bearer token |
| [Authentication](docs/authentication.md) | Sessions, Google OAuth, email policy, admins |
| [AI models](docs/ai-models.md) | Models used, measured selection, safeguards, local classifier plan |
| [Security](docs/security.md) | Controls, review results, residual risks |

## Known limitations and future work

**Limitations**

- **One NGO per donation:** a donation goes to a single NGO; splitting it across several isn't supported yet.
- **No local photo classifier:** it isn't trained because dataset licenses still need checking. Production uses the hosted NVIDIA vision model, with manual selection as the fallback. The model's likelihoods are its own estimates, not calibrated probabilities, and users always confirm the category.
- **Straight-line distances:** routing (OSRM) is off by default. "Get directions" opens OpenStreetMap.
- **No verification documents:** partners are verified from their details only. The upload system already supports the `org_document` purpose.
- **Near-real-time updates:** screens refresh within about 15 seconds of a change (or immediately when you return to the tab), not instantly.
- **Google sign-in is tested with a locally signed token,** not against Google's live service.

**Next improvements**

- Partial claims, so one large donation can be split among several NGOs.
- Verification document uploads for partners.
- A trained and evaluated local classifier (pipeline ready in `ml/`).
- Organization teams, so several staff accounts can act for one NGO or recycler.
- Opt-in push notifications or email digests, within the sending limits.
