# EcoLoop

**AI-Powered Smart Waste Management, Collection and Redistribution Platform**
*Give Waste a New Way Forward.*

EcoLoop connects people and organizations to recover resources that would otherwise be wasted:

- **Food Rescue & Redistribution.** Restaurants, hotels, supermarkets and caterers list surplus food. Verified NGOs request it, and volunteers help deliver it.
- **E-Waste Collection & Recycling.** Households and organizations request collection of unwanted electronics by recycling partners that accept those items in their area.

Both modules share one account system, role-based permissions, organization verification, maps, notifications, pickup tracking, administration, analytics and optional AI assistance.

## Hosting

EcoLoop runs entirely on managed services. Nothing needs to run on your own machine.

| Layer | Service |
|---|---|
| Frontend (React SPA) | Vercel static hosting |
| API (FastAPI) | Vercel Python serverless function at `/api/*` |
| Database | Supabase PostgreSQL |
| File storage | Supabase Storage |
| Migrations & tests | GitHub Actions |
| Maps | OpenStreetMap tiles, Nominatim geocoding, optional OSRM routing |
| AI (optional) | NVIDIA Build hosted inference |

Deployment steps are in **[docs/setup.md](docs/setup.md)**.

## Current status

Development is phased. See **[TODO.md](TODO.md)** for the checklist.

| Phase | Scope | Status |
|---|---|---|
| 1 | Architecture, project foundation, health endpoints, deployment | **Done** |
| 2 | Authentication (email + Google), roles, profiles | **Done** |
| 3 | Food rescue | **Done** |
| 4 | E-waste | **Done** |
| 5 | AI integration | **Done** |
| 6 | Maps & notifications | **Done** |
| 7 | Administration & analytics | **Done** |
| 8 | Quality, security review, final docs | Next |

What works today:
- The public landing page.
- A live **Platform status** page at `/status`.
- The health API: `/api/v1/health`, `/api/v1/health/ready` and `/api/v1/health/services`.
- Interactive API docs at `/api/docs`.
- The foundation database schema: users, roles, profiles, OAuth accounts, refresh tokens, system settings and audit logs.

## Repository layout

```
api/index.py          Vercel serverless entry point (imports backend/app)
backend/app/          FastAPI application: api/, core/, db/, models/, schemas/
backend/alembic/      Database migrations
backend/tests/        Pytest suite
frontend/             React + Vite + TypeScript + Tailwind + shadcn/ui
docs/                 Architecture, setup, database and API documentation
.github/workflows/    CI: tests, build, Supabase migrations
vercel.json           Vercel build and routing configuration
requirements.txt      API runtime dependencies (installed by Vercel)
```

## Documentation

- [Deployment & setup](docs/setup.md)
- [Architecture](docs/architecture.md)
- [Database](docs/database.md)
- [API](docs/api.md)
- [Authentication](docs/authentication.md)
- [AI models](docs/ai-models.md)
