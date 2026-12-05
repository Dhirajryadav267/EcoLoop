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
| POST | `/auth/token` | — | Form fields `username` (email) + `password` → access token only, no cookie or session. For API clients and the docs' **Authorize** button |
| POST | `/auth/refresh` | cookie | Rotate refresh cookie → new access token |
| POST | `/auth/logout` | cookie | Revoke this session |
| POST | `/auth/logout-all` | bearer | Revoke all sessions |
| GET | `/auth/me` | bearer | Current account, roles, profile |
| POST | `/auth/roles` | bearer | Add roles after onboarding, with each role's details |
| POST | `/auth/delete-account` | bearer | `{confirm: "DELETE", password}`; signing in within 30 days cancels it |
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

### Food rescue & uploads (Phase 3)

| Method | Path | Who | Description |
|---|---|---|---|
| POST | `/uploads` | signed in | `{purpose, content_type, size_bytes}` → signed upload URL (PUT the file there) |
| POST | `/uploads/{id}/complete` | owner | Server verifies the stored bytes; returns `ready` or 422 |
| GET | `/food/categories` | — | Active food categories |
| POST | `/food/donations` | food donor | Create (optionally `publish: true`) |
| GET | `/food/donations/mine` | food donor | Own donations |
| GET | `/food/donations/{id}` | involved users | Role-aware view (exact address only for donor, accepted NGO, collector, admin) |
| PUT | `/food/donations/{id}` | donor | Edit while draft/available |
| POST | `/food/donations/{id}/publish` · `/cancel` | donor | |
| GET | `/food/donations/{id}/matches` | donor | Ranked verified NGOs with reasons |
| GET | `/food/discover` | verified NGO | Filters: `radius_km, category, diet, min_quantity, deadline_within_hours, sort` |
| POST | `/food/donations/{id}/requests` | verified NGO | Request a donation |
| GET | `/food/requests/mine` · `/food/ngo/donations` | NGO | Own requests / requested donations |
| POST | `/food/requests/{id}/accept` · `/reject` | donor | Accepting declines all other pending requests |
| POST | `/food/requests/{id}/withdraw` | NGO | Before pickup |
| GET | `/food/donations/{id}/volunteers` | accepted NGO | Volunteers covering the pickup point |
| POST | `/food/donations/{id}/pickup` | accepted NGO | `{assignee_user_id}` (null = NGO's own team) |
| POST | `/food/donations/{id}/pickup/decline` | assignee | Hand the pickup back |
| POST | `/food/donations/{id}/picked-up` · `/delivered` | assignee / NGO (donor may confirm pickup) | |
| POST | `/food/donations/{id}/complete` | accepted NGO | Writes the impact record |
| GET | `/food/pickups/mine` | collector | Assigned pickups |
| GET | `/analytics/food/summary` · `/food/impact/mine` | — / signed in | Figures from impact records |
| POST | `/admin/food/donations/{id}/remove` | admin | Remove a listing (reason required) |

### E-waste (Phase 4)

| Method | Path | Who | Description |
|---|---|---|---|
| GET | `/ewaste/categories` | — | Active categories |
| POST | `/ewaste/classify` | citizen | `{file_id}` → suggestion: `status` (ok / low_confidence / unavailable / error), top-3 with model-reported likelihoods, `requires_manual_selection` |
| POST | `/ewaste/requests` | citizen | Items (`confirmed_category`, optional `photo_file_id` + `prediction_id`), pickup location, availability window |
| GET | `/ewaste/requests/mine` | citizen | Own requests |
| GET | `/ewaste/requests/{id}` | citizen / assigned recycler / admin | Role-aware view |
| GET | `/ewaste/requests/{id}/matches` | citizen | Recyclers ranked, with eligibility and reasons |
| POST | `/ewaste/requests/{id}/recycler` | citizen | Choose an eligible recycler → `matched` |
| POST | `/ewaste/requests/{id}/cancel` | citizen | Before pickup |
| GET | `/ewaste/recycler/requests` | verified recycler | Requests assigned to you |
| POST | `/ewaste/requests/{id}/accept` · `/reject` | recycler | Decline returns it to the citizen |
| POST | `/ewaste/requests/{id}/schedule` | recycler | `{scheduled_for, collector_name, collector_phone}` |
| POST | `/ewaste/requests/{id}/picked-up` · `/received` · `/processing` · `/recycled` · `/complete` | recycler | `received` takes `{received_weight_kg}` |
| GET | `/analytics/ewaste/summary` · `/ewaste/impact/mine` | — / signed in | Figures from impact records |

### AI (Phase 5)

| Method | Path | Who | Description |
|---|---|---|---|
| POST | `/ai/food-listing` | food donor | `{text}` → suggested title/description/category/diet/quantity + missing fields and questions |
| POST | `/ai/assistant` | signed in | `{messages: [{role, content}]}` (last is the user's) → `{answer, source: ai or faq}` |
| GET | `/ewaste/guide/{slug}` | — | Curated preparation guidance |
| GET | `/admin/ai/status` | admin | Models, threshold, 7-day call stats |

### Notifications, email confirmation, routing (Phase 6)

| Method | Path | Who | Description |
|---|---|---|---|
| GET | `/notifications?unread_only=&limit=&category=activity\|reviews\|account` | signed in | Own notifications + unread count. `reviews` covers `review.request` (sent to both sides when a donation or collection completes, linking to `#reviews`) and `review.received` |
| GET | `/notifications/unread-count` | signed in | |
| POST | `/notifications/{id}/read` · `/notifications/read-all` | signed in | Only your own |
| POST | `/auth/email/verify` | — | `{token}` from the confirmation email |
| POST | `/auth/email/resend` | signed in | New confirmation link (old ones stop working) |
| GET | `/geo/route` | signed in | OSRM driving route; 503 unless `OSRM_URL` is set |

### Administration (Phase 7, admin only)

| Method | Path | Description |
|---|---|---|
| GET | `/admin/overview` | Counts by role/status, organizations by kind+status, food & e-waste summaries, 30-day daily series |
| POST | `/admin/ai/summary` | Bullet summary of aggregate figures (AI when configured, otherwise rules) |
| GET | `/admin/users?q=&role=&active=&offset=&limit=` | Search users |
| POST | `/admin/users/{id}/status` | `{active, reason}`; disabling revokes all sessions |
| POST | `/admin/users/{id}/roles` | `{add: [], remove: []}`; can't remove your own admin role |
| POST | `/admin/users/{id}/delete` | Soft-delete (signs out, releases Google link, cancels open listings); restorable for 30 days |
| POST | `/admin/users/{id}/restore` | Restore within 30 days |
| GET | `/admin/food/donations?status=` · `/admin/ewaste/requests?status=` | Workflow monitoring |
| GET | `/admin/audit?action=&actor=&entity_type=&entity_id=&before=&limit=` | Audit log, newest first, cursor paging via `next_before` |
| GET/POST | `/admin/categories/{food or ewaste}` | List / add categories |
| PATCH | `/admin/categories/{module}/{slug}` | Rename, reorder, (de)activate |
| GET | `/admin/settings` · PUT `/admin/settings/{key}` | Matching weights (`food_matching_weights`, `ewaste_matching_weights`) |

### Community feed and reviews

| Method | Path | Who | Description |
|---|---|---|---|
| GET | `/feed/nearby?kinds=&radius_km=&everywhere=` | signed in | Open food and e-waste posts plus verified partners, with photos and ratings. Non-participants get an approximate area and the poster's first name only |
| GET | `/food/donations/{id}/reviews` | participants | Reviews on a donation, whether you can review, and why not |
| POST | `/food/donations/{id}/reviews` | donor or accepted NGO | `{rating: 1-5, comment?}` once per side, only after completion and within 60 days |
| GET | `/ewaste/requests/{id}/reviews` | participants | Reviews on a completed e-waste collection, whether you can review, and why not |
| POST | `/ewaste/requests/{id}/reviews` | requesting citizen or recycler owner | `{rating: 1-5, comment?}` once per side, only after completion and within 60 days |
| GET | `/reviews/users/{id}?context=food\|ewaste` · `/reviews/organizations/{id}` | signed in | Average, star breakdown and recent visible reviews of a person (as a food donor or as an e-waste requester) or of an NGO / recycler. Each review carries `context` and `item_title` |
| GET | `/history?kind=food\|ewaste&limit=` | signed in | Donations, received donations, pickups and e-waste collections you took part in, with who donated, received, collected or recycled, pickup and delivery times, and whether you can still rate |
| GET | `/admin/reviews?hidden=&max_rating=&context=food\|ewaste` | admin | All reviews for moderation, plus `stats` (total, visible average, hidden, visible 1–2 star, food / e-waste counts) |
| GET | `/admin/history?kind=food\|ewaste&completed=&limit=` | admin | Every donation and e-waste collection with who donated/requested, received, collected or recycled it, and the rating each side gave (`ratings`) |
| GET | `/admin/users/{id}/history?kind=` | admin | One person's history, as they see it on their History page |
| POST | `/admin/reviews/{id}/visibility` | admin | `{hidden, reason}`; hidden reviews stop counting towards averages |

### Getting a bearer token

1. In the interactive docs at `/api/docs`, click **Authorize** and sign in with your email (as *username*) and password, or paste a token.
2. Or send a form request:
   ```bash
   curl -X POST https://<your-site>/api/v1/auth/token -d "username=you@example.org" --data-urlencode "password=YOUR_PASSWORD"
   ```
   Then send `Authorization: Bearer <access_token>` with every request. Tokens are short-lived; request a new one after a `401`.

Admins can do both from **Administration → API documentation** inside the app.

## Planned endpoint groups

None; all groups are implemented.
