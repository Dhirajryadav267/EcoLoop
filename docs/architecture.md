# Architecture

EcoLoop is a **modular monolith**. A single FastAPI application contains feature modules (auth, food, e-waste, pickups, notifications, AI, analytics, admin) that share one database and one account system. The application deploys as one Vercel project alongside the React frontend.

## System overview

```mermaid
flowchart TB
  subgraph Browser
    spa[React SPA<br/>React Router · TanStack Query · Leaflet]
  end
  subgraph Vercel["Vercel (one project, one domain)"]
    static[Static assets<br/>frontend/dist]
    fn[Python function api/index.py<br/>FastAPI app]
  end
  subgraph Supabase
    pg[(PostgreSQL<br/>via transaction pooler)]
    storage[(Storage<br/>private bucket)]
  end
  subgraph Optional["Optional external services"]
    google[Google OAuth]
    nvidia[NVIDIA Build]
    osm[OSM tiles · Nominatim · OSRM]
  end

  spa -->|"/ (pages)"| static
  spa -->|"/api/*"| fn
  fn --> pg
  fn --> storage
  fn -.-> google
  fn -.-> nvidia
  fn -.->|geocoding, routing| osm
  spa -.->|map tiles| osm
```

Because the site and API share one origin, requests need no CORS setup and the refresh-token cookie can be `HttpOnly; Secure; SameSite=Lax`.

## Backend layers

```
backend/app/
  api/v1/        HTTP routers: request parsing, auth dependencies, response models
  schemas/       Pydantic request/response models (ORM models are never returned directly)
  services/      Business rules: state machines, matching, permissions, transactions
  repositories/  Reusable query helpers
  models/        SQLAlchemy 2.x ORM models
  core/          Settings, logging, error envelope, security primitives
  db/            Engine/session management, declarative base
  ml/            Inference adapters (Phase 5)
```

Rules:
- Routers stay thin. Each state transition is a service function that checks the actor's role and ownership, validates the transition, writes the audit log and commits once.
- Permissions are enforced only on the backend. The frontend hides controls for convenience, not for security.
- External integrations sit behind interfaces with a non-AI or "not configured" fallback, so a missing credential never blocks a core workflow.

## Decisions driven by Vercel + Supabase hosting

| Constraint | Decision |
|---|---|
| Serverless instances are short-lived | `NullPool` on Vercel (`DATABASE_POOL=auto`). Supabase's transaction pooler handles connection pooling. psycopg prepared statements are disabled because the pooler doesn't support them. |
| No persistent disk | All uploads go to Supabase Storage. A private bucket serves files through short-lived signed URLs. The app refuses to start in production without storage config. |
| 4.5 MB request body limit on Vercel functions | Files do not pass through the API. The API checks the user's permission and issues a short-lived **signed upload URL**. The browser uploads straight to Supabase Storage, and the API then verifies the stored object (size, MIME type, image dimensions) before attaching it to a record. The bucket (`ecoloop-uploads`, private) enforces a 5 MB size limit and a MIME allow-list. |
| No shared memory between instances | OAuth `state`/PKCE values are kept in a signed, short-lived cookie. Rate limiting uses PostgreSQL rather than an in-memory counter. |
| No long-running workers | Work happens within the request. Time-based transitions (e.g. donation expiry) are evaluated when records are read and optionally swept by a Vercel Cron call to an authenticated endpoint. |
| 250 MB function size limit | PyTorch/torchvision are **not** in the runtime `requirements.txt`. Models are trained offline in `ml/` (Phase 5). For serving, the options are an exported ONNX model run with a small runtime, or an NVIDIA Build vision model. The choice will be documented in `docs/ai-models.md` with measured size and accuracy. Until a validated model exists, classification is reported as unavailable and users choose the category manually. |
| Migrations can't run inside a function | GitHub Actions runs `alembic upgrade head` on push to `main`, using Supabase's session pooler. |
| Function timeouts | Outbound calls (NVIDIA, Nominatim, OSRM, Google) use short timeouts and fail over to the fallback path. |

## Cross-cutting concerns

- **Errors.** Every error response has the shape `{"error": {"code", "message", "request_id"}}`. Unhandled exceptions are logged with a stack trace on the server, and clients see only a generic message and the request ID.
- **Logging.** JSON lines on Vercel (`LOG_FORMAT=json`). Each request is logged with its ID, method, path, status and duration. The `X-Request-ID` header is returned on every response.
- **Configuration.** Environment variables only, validated at startup (`Settings.validate_for_runtime`). Health endpoints report which integrations are enabled as booleans, never values.
- **Audit.** Security- and workflow-relevant actions are recorded in `audit_logs`.

## Frontend structure

```
frontend/src/
  app/         App shell, router, providers
  layouts/     Public and (Phase 2+) authenticated dashboard layouts
  pages/       Route-level pages
  features/    Feature modules (auth, food, ewaste, ngo, recycler, volunteer, admin, analytics, system)
  components/  Shared UI; components/ui holds shadcn/ui primitives
  services/    Axios client and error handling
  types/       API types
  utils/       Helpers
```

## Deviations from the original brief

| Brief | Implemented | Reason |
|---|---|---|
| Local PostgreSQL fallback via Docker Compose | Not included. Supabase is the only database. | The product is hosted solely on Vercel + Supabase (owner decision). |
| Local filesystem storage for development | Not included. Supabase Storage only. | Same decision. Serverless disks are also ephemeral. |
| PyTorch inference service | Training offline; serving method decided in Phase 5 | Vercel's 250 MB function limit (see above). |
| Six reference repositories reviewed | Not reviewed | No repository links were provided. |

Automated tests still use a throwaway SQLite database (or `TEST_DATABASE_URL`), so CI never touches production data. The application refuses SQLite outside `ENVIRONMENT=test`.
