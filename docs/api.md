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

## Planned endpoint groups

`/auth` (Phase 2), `/profiles` (2), `/organizations` (3), `/food` (3), `/ewaste` (4), `/recyclers` (4), `/pickups` (3–4), `/ai` (5), `/notifications` (6), `/analytics` (7), `/admin` (7).
