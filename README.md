# EcoLoop

**AI-Powered Smart Waste Management, Collection and Redistribution Platform**
*Give Waste a New Way Forward.*

Live: **https://ecoloope.vercel.app** · API docs: **https://ecoloope.vercel.app/api/docs**

## The problem and what EcoLoop does

Edible surplus food is thrown away while people nearby go hungry, and old electronics sit in drawers or end up in general waste. The people who could fix both (NGOs, recyclers, volunteers) are hard to reach at the moment it matters. EcoLoop connects them:

- **Food rescue.** Restaurants, hotels, supermarkets, caterers and households list surplus food. Verified NGOs nearby are notified, request it, and the donor chooses who gets it. The NGO's team or a volunteer collects and delivers it, and every step is tracked.
- **E-waste collection.** People photograph unwanted electronics and get a category suggestion, which they confirm or correct. They then pick a verified recycler that accepts those items in their area and follow the collection until the items are recycled.

Both modules share one account system, role-based permissions, partner verification, maps, in-app notifications, an admin area and analytics.

## Features

| Area | What works |
|---|---|
| Accounts | Email and password with confirmation email, Google Sign-In, password reset, rotating sessions with theft detection, rate limiting |
| Onboarding | Step-by-step: name and phone, optional password for Google users, location (search, GPS or map pin), roles, role details |
| Roles | Citizen, food donor, NGO, recycler, volunteer, admin (admin is granted only by an admin or the bootstrap workflow) |
| Food rescue | Listings with photo, preparation time, storage, safe-until and pickup deadline; draft/publish; NGO discovery with filters and map; row-locked acceptance; pickup assignment to the NGO team or a nearby volunteer; full lifecycle; expiry |
| E-waste | Photo upload, then an AI suggestion (model-reported likelihood), then the user's confirmed category; items with quantity, weight and condition; recycler matching with reasons; accept/decline; schedule; receipt weight; processing; recycled; completed |
| Matching | Deterministic, explainable scoring (distance, categories, capacity, workload) with admin-tunable weights |
| AI (optional) | E-waste photo suggestions, food listing assistant (grounded in the donor's text), "Ask EcoLoop" assistant, admin summary. Every feature has a non-AI fallback. |
| Maps | OpenStreetMap / Leaflet; Nominatim lookups (cached, rate-limited); approximate locations until a request is accepted; straight-line distances only |
| Notifications | In-app bell for all activity, including new nearby listings for NGOs and new partners for admins. Email only for account matters. |
| Administration | Overview with record-based charts, user management, partner verification, workflow monitoring, audit log, categories, matching settings, AI status |
| Analytics | Computed from completion records only. Meal estimates only for plates and portions, clearly labelled. |

## Architecture

```mermaid
flowchart LR
  Browser[React SPA] -->|pages| Static[Vercel static]
  Browser -->|/api/*| API[FastAPI on Vercel Python function]
  Browser -->|signed PUT| Storage[(Supabase Storage, private)]
  API --> DB[(Supabase PostgreSQL, RLS on)]
  API --> Storage
  API -.-> NVIDIA[NVIDIA Build]
  API -.-> Google[Google OAuth]
  API -.-> OSM[Nominatim / OSRM]
  API -.->|account emails| SMTP[Gmail SMTP]
  GH[GitHub Actions] -->|tests, Postgres tests, migrations| DB
```

Details: [docs/architecture.md](docs/architecture.md).

| Layer | Technology |
|---|---|
| Frontend | React 19, Vite, TypeScript, Tailwind CSS, shadcn/ui, Lucide, React Router, TanStack Query, Axios, React Hook Form, Zod, Recharts, Leaflet / React Leaflet |
| Backend | Python, FastAPI, Pydantic, SQLAlchemy 2, Alembic, Argon2id, PyJWT, Authlib, Pillow, httpx |
| Data | Supabase PostgreSQL (Row Level Security on every table) and Supabase Storage (private bucket, signed URLs) |
| AI | NVIDIA Build hosted models; offline PyTorch training pipeline in [ml/](ml/README.md) |
| Hosting & CI | Vercel (frontend + serverless API), GitHub Actions (tests on SQLite and PostgreSQL, migrations, admin and demo-data workflows) |

## Repository layout

```
api/index.py          Vercel serverless entry point (imports backend/app)
backend/app/          FastAPI app: api/v1 routers, services (business rules), models, schemas, core, ml
backend/alembic/      Migrations 0001–0007
backend/tests/        Pytest suite
frontend/src/         React app: pages, features, components, layouts, services, types
ml/                   Offline classifier training, evaluation, ONNX export (not trained yet)
docs/                 Setup, architecture, database, API, authentication, AI models, security
.github/workflows/    CI, Grant admin, Demo data
vercel.json           Build, routing and security headers
```

## Getting started

- **Deploy or configure:** [docs/setup.md](docs/setup.md) covers Supabase, Vercel, GitHub secrets, Google, NVIDIA, SMTP, admins and demo data.
- **Run tests:**
  - `cd backend && python -m pytest`: 160+ tests on a throwaway SQLite database, or on PostgreSQL with `TEST_DATABASE_URL`.
  - `cd frontend && npm test`: 25 tests.
  - CI runs both, plus the full backend suite on PostgreSQL 16.

## Documentation

| Doc | Contents |
|---|---|
| [Setup & deployment](docs/setup.md) | Services, environment variables, workflows, testing, troubleshooting |
| [Architecture](docs/architecture.md) | Layers, serverless decisions, deviations from the original brief |
| [Database](docs/database.md) | Tables, ER diagram, state machines |
| [API](docs/api.md) | Every endpoint (interactive docs at `/api/docs`) |
| [Authentication](docs/authentication.md) | Sessions, Google OAuth, email policy, admins |
| [AI models](docs/ai-models.md) | Models used, measured selection, safeguards, local classifier plan |
| [Security](docs/security.md) | Controls, review results, residual risks |

## Known limitations

- **One NGO per donation:** a donation goes to a single NGO; splitting it across several isn't supported yet.
- **No local classifier yet:** the local photo classifier isn't trained, because the dataset licenses still need checking. Production uses the hosted NVIDIA vision model, with manual selection as the fallback. No accuracy figure is claimed.
- **Uncalibrated likelihoods:** the vision model's likelihoods are its own estimates, not calibrated probabilities. The UI says so, and users always confirm.
- **No route timing:** routing (OSRM) is off by default, so distances are straight-line. "Get directions" opens OpenStreetMap.
- **No verification documents:** partners are verified from their details, and uploading verification documents isn't built yet (the upload system already supports the `org_document` purpose).
- **No real-time updates:** notifications refresh about every 45 seconds rather than instantly.
- **Not live-tested on production:** Google sign-in can't be exercised by automated tests against the live Google service; the flow is tested end to end with a locally signed token.

## Future improvements

- Partial claims, so one large donation can be split among several NGOs.
- Partner document uploads in the verification flow.
- A trained and evaluated local classifier (pipeline ready in `ml/`).
- Push notifications or email digests for users who opt in, within the sending limits.
- Organization teams, so several staff accounts can act for one NGO or recycler.
- Reviews and ratings between donors, NGOs and recyclers.
