# API

- Base path: `/api/v1`
- Interactive docs: `/api/docs` (Swagger UI) and `/api/redoc`
- OpenAPI schema: `/api/v1/openapi.json`

## Conventions

**Errors.** All error responses share one envelope:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Some fields are invalid.",
    "request_id": "3f2a…",
    "fields": [{ "loc": ["body", "email"], "msg": "…", "type": "…" }]
  }
}
```

`fields` appears only on `422` validation errors. Unexpected server errors return `500` with `code: "internal_error"` and no internal details.

**Request IDs.** Every response carries `X-Request-ID`. You can send your own (up to 64 ASCII characters) to correlate logs.

## Implemented endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/health` | Liveness: service name, version, environment |
| GET | `/api/v1/health/ready` | Readiness: checks the database. Returns `503` with `status: "degraded"` if unreachable |
| GET | `/api/v1/health/services` | Status of the database, storage, Google OAuth, NVIDIA AI, geocoding and routing (`ok` / `unavailable` / `not_configured`). Never includes credential values. |

### Auth & profiles (Phase 2)

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/auth/providers` | — | Which sign-in methods are available |
| POST | `/auth/register` | — | Create account → session |
| POST | `/auth/login` | — | Email + password → session |
| POST | `/auth/refresh` | cookie | Rotate refresh cookie → new access token |
| POST | `/auth/logout` | cookie | Revoke this session |
| POST | `/auth/logout-all` | bearer | Revoke all sessions |
| GET | `/auth/me` | bearer | Current account, roles, profile |
| POST | `/auth/onboarding` | bearer | Complete setup once: name, phone, optional password, location, roles, role details |
| POST | `/auth/password/change` | bearer | Change (or set first) password |
| POST | `/auth/password/forgot` | — | Email a reset link (always 202) |
| POST | `/auth/password/reset` | — | Set a new password with a reset token |
| GET | `/auth/google/login` | — | Browser redirect to Google |
| GET | `/auth/google/callback` | — | Google returns here |
| PATCH | `/profiles/me` | bearer | Update your own profile |

### Organizations, volunteers, address lookup, admin

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/meta/options` | — | Option lists: donor types, food & e-waste categories, vehicles, weekdays |
| PATCH | `/organizations/{id}` | owner | Update your organization (name/registration change → re-verification) |
| PUT | `/profiles/me/volunteer` | volunteer | Update volunteer details |
| GET | `/geo/search?q=&country=` | bearer | Address lookup via OpenStreetMap Nominatim (cached, rate-limited) |
| GET | `/geo/reverse?lat=&lon=` | bearer | Address for a map position |
| GET | `/admin/organizations?status=` | admin | Organizations by verification status |
| POST | `/admin/organizations/{id}/decision` | admin | `{decision: verified|rejected, note}`; rejection needs a reason |

A session response is `{access_token, token_type, expires_in, user}` and also sets the `ecoloop_refresh` cookie. See [authentication.md](authentication.md).

## Planned endpoint groups

`/food` (3), `/ewaste` (4), `/recyclers` (4), `/pickups` (3–4), `/ai` (5), `/notifications` (6), `/analytics` (7), `/admin` (7).
