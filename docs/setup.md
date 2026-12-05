# Deployment & Setup

EcoLoop is deployed from GitHub to **Vercel**, with **Supabase** for the database and file storage. GitHub Actions runs the tests and applies database migrations. You don't need to install anything on your computer to deploy.

```mermaid
flowchart LR
  dev[Push to GitHub main] --> gha[GitHub Actions<br/>tests + build]
  gha -->|tests pass| mig[alembic upgrade head]
  mig --> db[(Supabase PostgreSQL)]
  dev --> vercel[Vercel build<br/>frontend + API function]
  vercel --> site[your-project.vercel.app]
  site -->|/api/*| fn[FastAPI function] --> db
  fn --> st[(Supabase Storage)]
```

## 1. Create the Supabase project

1. Sign in at <https://supabase.com> and create a new project. The free tier is enough to start. Note the **database password** you choose.
2. **Database connection strings.** Open **Connect** at the top of the project dashboard:
   - **Transaction pooler** (port **6543**) is used by the deployed app → `DATABASE_URL`.
   - **Session pooler** (port **5432**) is used for migrations → `SUPABASE_MIGRATIONS_DATABASE_URL`.

   Replace `[YOUR-PASSWORD]` in each string with your database password.
3. **Storage bucket.** Go to **Storage → New bucket** and name it `ecoloop-uploads`. Leave **Public bucket off**: verification documents must stay private, and the API will serve files through short-lived signed URLs.
4. **API keys.** Go to **Project Settings → API** and copy the **Project URL** (`SUPABASE_URL`) and the **service_role** secret key (`SUPABASE_SERVICE_ROLE_KEY`).
   > The service-role key bypasses all Supabase security rules. Put it only in Vercel's server-side environment variables. Never put it in frontend code or a `VITE_*` variable.

## 2. Configure GitHub (migrations)

In the GitHub repository go to **Settings → Environments → New environment** and name it `production`. Add this environment secret:

| Secret | Value |
|---|---|
| `SUPABASE_MIGRATIONS_DATABASE_URL` | The **session pooler** connection string from step 1 |

On every push to `main`, the workflow in [.github/workflows/ci.yml](../.github/workflows/ci.yml) runs the backend and frontend tests. If they pass, it runs `alembic upgrade head` against Supabase. Without the secret, the migration step is skipped with a notice.

## 3. Create the Vercel project

1. At <https://vercel.com> click **Add New → Project** and import the `EcoLoop` GitHub repository.
2. Leave **Root Directory** as the repository root. The build settings come from [vercel.json](../vercel.json):
   - install: `npm ci --prefix frontend`
   - build: `npm run build --prefix frontend` → `frontend/dist`
   - `api/index.py` becomes a Python serverless function, and `/api/*` is routed to it.
   - All other paths serve the React app.
3. **Region (important for speed).** The API function must run next to your database. [vercel.json](../vercel.json) sets `"regions": ["sin1"]` (Singapore) because the Supabase project is in `ap-southeast-1`. If your Supabase project is elsewhere, change it to the matching Vercel region (e.g. `bom1` Mumbai, `fra1` Frankfurt, `iad1` Washington). The region is shown in Supabase's connection string (`aws-0-<region>.pooler.supabase.com`). A mismatch makes every page several seconds slower.
4. Under **Environment Variables**, add the variables below for **Production** (and **Preview** if you use preview deployments).
5. Click **Deploy**. Each later push to `main` redeploys automatically.

### Environment variables

| Variable | Required | Value |
|---|---|---|
| `ENVIRONMENT` | yes | `production` |
| `SECRET_KEY` | yes | 32+ random characters, e.g. from `python -c "import secrets; print(secrets.token_urlsafe(48))"` or any password generator |
| `DATABASE_URL` | yes | Supabase **transaction pooler** string (port 6543) |
| `SUPABASE_URL` | yes | Project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | yes | service_role key |
| `SUPABASE_STORAGE_BUCKET` | yes | `ecoloop-uploads` |
| `FRONTEND_URL` | yes | Your site URL, e.g. `https://ecoloop.vercel.app` |
| `LOG_FORMAT` | recommended | `json` |
| `NOMINATIM_USER_AGENT` | for address lookup | e.g. `EcoLoop/0.1 (you@example.org)`. Nominatim's policy requires contact details. |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` / `GOOGLE_REDIRECT_URI` | optional | Google Sign-In; see [authentication.md](authentication.md#google-cloud-console-setup) |
| `NVIDIA_API_KEY` (sensitive) / `NVIDIA_MODEL` / `NVIDIA_VISION_MODEL` | optional | AI assistance. Tested choices: `nvidia/nemotron-3.5-bolt-e4b` (text) and `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` (vision); see [ai-models.md](ai-models.md) |
| `EWASTE_CONFIDENCE_THRESHOLD` | optional | Default `0.6`. Below it, users must pick the e-waste category themselves |
| `SMTP_HOST` / `SMTP_PORT` / `SMTP_USERNAME` / `SMTP_PASSWORD` (sensitive) / `SMTP_FROM` | recommended | Account emails only (confirmation, password reset). Gmail with an App password works |
| `OSRM_URL` | optional | Routing server. Without it, maps show straight-line distance only. |

`CORS_ORIGINS` isn't needed on Vercel because the site and API share one domain. Vercel sets `VERCEL=1` itself, which makes the API open one database connection per request so that Supabase's pooler can manage connections.

If `SECRET_KEY`, the database or Supabase Storage is missing or misconfigured, the API starts in a degraded mode: the **Server configuration** row on `/status` names the missing settings (never their values), and every other endpoint answers `503` until you fix them and redeploy.

## 4. Verify the deployment

- `https://<your-site>/status` shows each service. Database and File storage should be **Operational**. Optional services show **Not enabled** until configured.
- `https://<your-site>/api/v1/health/ready` returns `{"status":"ok", ...}`.
- `https://<your-site>/api/docs` shows the interactive API documentation.

If the status page reports the database unavailable, check that `DATABASE_URL` uses the transaction pooler and the correct password. Then confirm in the GitHub Actions run that migrations completed.

## 5. Workflows (GitHub → Actions)

| Workflow | When it runs | Secrets it uses (environment `production`) |
|---|---|---|
| **CI** | Every push and pull request: backend tests (SQLite), backend tests on PostgreSQL 16, frontend tests and build; on `main`, then migrations | `SUPABASE_MIGRATIONS_DATABASE_URL` |
| **Grant admin** | Manually. Enter email(s); missing accounts are created with a temporary password that must be changed at first sign-in | `SUPABASE_MIGRATIONS_DATABASE_URL`, `ADMIN_INITIAL_PASSWORD` |
| **Demo data** | Manually. `load` or `reset` fictional records (`demo.*@example.org`); type `demo data` to confirm. Only run it on a database where sample data is acceptable | `SUPABASE_MIGRATIONS_DATABASE_URL`, `DEMO_PASSWORD` |

From a terminal with `DATABASE_URL` set, the same commands are `python -m app.cli grant-admin EMAIL` and `DEMO_PASSWORD=… python -m app.seed load|reset`.

## Running tests or the API from a terminal (optional)

You don't need this to deploy, but it's useful for development. You'll need Python 3.12+ and Node 24+.

```bash
# Backend
cd backend
python -m venv .venv
.venv/Scripts/activate            # Windows; use `source .venv/bin/activate` on macOS/Linux
pip install -r requirements-dev.txt
python -m pytest                  # uses a throwaway test database, never Supabase

# Point at Supabase (copy .env.example to .env and fill DATABASE_URL etc.)
uvicorn app.main:app --reload     # http://localhost:8000/api/docs

# Frontend (second terminal) — /api is proxied to :8000
cd frontend
npm install
npm run dev                       # http://localhost:5173
npm test
```

**Test database.** Tests never use your Supabase data. CI also runs the whole suite against a real PostgreSQL 16 service. By default they create a temporary SQLite file. To test against PostgreSQL, set `TEST_DATABASE_URL` to a **separate, disposable** database. Every table in it is dropped after the run.

**Windows note.** If Vitest fails with `Vitest failed to find the current suite` or `Cannot read properties of undefined (reading 'config')`, your terminal's path starts with a lowercase drive letter (`c:\`). Open the folder as `C:\...` and run the tests again.

## Creating a migration

After changing models in `backend/app/models/`:

```bash
cd backend
DATABASE_URL=sqlite:///./_gen.db alembic revision --autogenerate -m "describe change"
rm _gen.db
```

Review the generated file in `alembic/versions/`, then commit it. CI applies it to Supabase on the next push to `main`. The `test_migrations.py` test fails if the migrations and models disagree.

## Troubleshooting

| Symptom | Check |
|---|---|
| `/status` → Server configuration *unavailable* | The detail names the missing variable. Add it in Vercel and redeploy. |
| `/status` → File storage *unavailable* | The bucket name, `SUPABASE_URL` and secret key are wrong, or the bucket is public (it must be private). |
| `/status` → Email *not configured* | `SMTP_HOST` and `SMTP_FROM` must both be set for **Production**, then redeploy the latest deployment. |
| Reset or confirmation emails don't arrive | Check spam first. Vercel → Logs → search `Email delivery failed`; usually the App password or `SMTP_USERNAME`. |
| Photo suggestions always "not available" | `/admin` → AI services shows error codes (e.g. `http_429` rate-limited, `unparseable_response`). Users can still pick categories manually. |
| Every page takes several seconds | The Vercel function region doesn't match the Supabase region; see step 3 of *Create the Vercel project*. |
| Login works but pages show errors after a deploy | The CI migration job may not have finished. Wait for the green **Apply database migrations** job. |
