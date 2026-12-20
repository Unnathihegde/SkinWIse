# SkinWise — Frontend

Plain HTML5, CSS3, and vanilla JavaScript (ES modules). No frameworks, no build
step, no CDN dependencies except Google Fonts (Fraunces + Inter).

## Serve locally

From the repository root:

```powershell
cd frontend
python -m http.server 5173
```

Then open <http://localhost:5173>. ES modules require HTTP, so opening the
files directly with `file://` will not work.

The API base URL defaults to `http://localhost:8000` and is defined in
`js/config.js`. Override it without editing the file by adding
`data-api-base="https://api.example.com"` to the `<html>` element, or by setting
`window.SKINWISE_API_BASE` before the page module loads.

## Backend CORS and cookies

The backend must allow the frontend origin and credentials. `.env.example` in
the repository root sets:

```
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

`.env` in the local workspace must match, with `COOKIE_SECURE=false` for local
HTTP. The backend's built-in development default also allows ports 5500; the
checked-in `.env.example` lists the two 5173 origins used by the dev runner.
Cookies are sent
with `credentials: "include"` on every request, including the XMLHttpRequest
upload. Session cookies are `HttpOnly`, `SameSite=Lax`, and `Path=/`; the
`csrf_token` cookie is readable by JavaScript (required for the double-submit
header). For a cross-site deployment use HTTPS and `COOKIE_SECURE=true` plus an
appropriate cookie policy.

## Authentication and CSRF

- No token is ever written to `localStorage` or `sessionStorage`.
- Every unsafe request (`POST`, `PUT`, `PATCH`, `DELETE`) sends `X-CSRF-Token`.
  The token is read from the readable `csrf_token` cookie or fetched from
  `GET /api/v1/auth/csrf` when the cookie is not readable (for example when the
  API is on another host). This matters even for sign-in and refresh, because
  the backend enforces the double-submit check on every unsafe `/api/` request.
- On a `401`, `js/api.js` calls `POST /api/v1/auth/refresh` once, de-duplicating
  concurrent refreshes, then replays the original request once. If refresh
  fails, the browser is sent to `login.html?redirect=...` (never on the public
  landing page).
- Error bodies shaped like `{"detail": "...", "code": "..."}` are parsed and
  displayed with `textContent`. FastAPI validation arrays in `detail` are
  flattened to readable messages.

## Pages

| File | Purpose |
|------|---------|
| `index.html` | Landing: hero, how it works, features, privacy & safety, CTA, footer |
| `register.html` | Create account (email, password ≥ 10 chars, show/hide, acknowledgement) |
| `login.html` | Sign in with safe `redirect` handling |
| `onboarding.html` | Self-reported skin type, concerns, ingredient exclusions, budget, categories |
| `dashboard.html` | Profile summary, latest analysis, routine preview, recommendation count |
| `analysis.html` | Upload with drag/drop, preview, client type/size check, XHR progress, result view |
| `history.html` | Full analysis list, status filter, open, delete with confirmation dialog |
| `recommendations.html` | Product cards with the reason for each match and an empty-catalogue state |
| `routine.html` | Morning/evening builder: add, reorder, remove, discard, save |
| `settings.html` | Sign-in details, profile summary, delete all images, logout, delete account |

## API contract used by this frontend

All paths below are relative to `/api/v1` and match the backend currently in
`backend/app/routers/`.

| Method | Path | Body / notes |
|--------|------|--------------|
| `GET` | `/auth/csrf` | → `{csrf_token}` and sets the readable `csrf_token` cookie |
| `POST` | `/auth/register` | `{email, password}` → `{id, email, created_at}` (201) and starts a session |
| `POST` | `/auth/login` | `{email, password}` → `{id, email, created_at}` and sets session cookies |
| `POST` | `/auth/logout` | No body → `204`; clears session and CSRF cookies |
| `POST` | `/auth/refresh` | No body; rotates session cookies using the refresh cookie → `{id, email, created_at}` |
| `GET` | `/auth/me` | → `{id, email, created_at}`; `401` when signed out |
| `GET` | `/profile` | → `SkinProfile`; `404` when no profile has been saved |
| `PUT` | `/profile` | `{skin_type, concerns[], ingredient_exclusions[], preferred_categories[], budget_max, routine_preference}` |
| `DELETE` | `/users/me` | No body → `204`; deletes the account and clears cookies |
| `POST` | `/analysis` | `multipart/form-data`, field `image` (JPG/PNG/WebP) → `AnalysisResponse` (201) |
| `GET` | `/analysis` | → `[AnalysisResponse]` (newest first) |
| `GET` | `/analysis/{id}` | → `AnalysisResponse`; also fetched while status is in progress |
| `DELETE` | `/analysis/{id}` | → `204`; removes the analysis and its stored image |
| `GET` | `/analysis/{id}/image` | Stored image (`image_url` in the response is relative to the API host) |
| `GET` | `/products?limit=500` | → `[ProductOut]` for the routine product picker |
| `GET` | `/recommendations` | → `{recommendations, items, total, catalogue_empty, limitation_notice, generated_at}` |
| `GET` | `/routines` | → `[RoutineOut]` |
| `POST` | `/routines` | `{name?, time_of_day, steps: [{product_id?, category, note?}]}` → `RoutineOut` (201) |
| `PUT` | `/routines/{id}` | `{name?, time_of_day?, steps?}` → `RoutineOut` |
| `PATCH` | `/routines/{id}` | Partial update → `RoutineOut` |
| `DELETE` | `/routines/{id}` | → `204` |

### Notes on the current backend contract

- `UserOut` has no display name field (`{id, email, created_at}` only), and the
  backend has no account-edit endpoint. Settings therefore shows sign-in
  details as read-only and links to the self-reported skin profile for edits.
- The backend has no bulk "delete all images" route. The Settings button lists
  `GET /analysis` and calls `DELETE /analysis/{id}` for each stored analysis,
  reporting how many succeeded and any failures.
- `DELETE /users/me` takes no request body; the typed `DELETE MY ACCOUNT` phrase
  is a frontend confirmation step before the call is made.

### Analysis object

```json
{
  "id": 12,
  "status": "completed | model_unavailable",
  "model_version": "cnn_scratch-v1",
  "findings": [{ "label": "Redness", "confidence": 0.62, "rank": 1 }],
  "classifier": {
    "status": "available | unavailable",
    "model_version": "cnn_scratch-v1",
    "findings": [{ "label": "Redness", "confidence": 0.62, "rank": 1 }]
  },
  "detections": {
    "status": "available | partial | unavailable",
    "model_version": "detectors-v1",
    "detectors": {
      "acne": { "status": "available | unavailable" },
      "dark_circle": { "status": "available | unavailable" }
    },
    "boxes": [
      { "label": "acne", "confidence": 0.82, "x": 0.10, "y": 0.20, "w": 0.15, "h": 0.12 }
    ],
    "counts": { "acne": 1, "dark_circle": 0 },
    "acne_count": 1,
    "dark_circle_count": 0,
    "message": null
  },
  "quality_warnings": [{ "code": "low_light", "message": "Photo is slightly underexposed" }],
  "limitation_notice": "SkinWise provides general, non-medical cosmetic skin information only...",
  "created_at": "2026-12-20T10:00:00Z",
  "image_url": "/api/v1/analysis/12/image"
}
```

- Confidence is reported as `0..1` and displayed as a percentage; bars are only
  drawn when a numeric confidence is present.
- The optional SCIN classifier (`classifier`, plus the top-level `findings`
  alias kept for compatibility) is separate from the optional YOLO detector
  result (`detections`). Either can be unavailable independently; overall
  `status` is `completed` when at least one produced output and
  `model_unavailable` when neither did.
- Box coordinates are normalised to the stored image (`x`, `y`, `w`, `h` all
  within `0..1`, with `x + w <= 1` and `y + h <= 1`). The analysis page draws
  them on a `<canvas>` overlay over `image_url` without modifying the stored
  photo: red-ish boxes for acne (labelled “Possible pimple …%”), blue boxes for
  dark circles (“Possible dark circle …%”), a legend, a confidence slider that
  hides weaker boxes, and a show/hide toggle. Boxes redraw on image resize.
- Missing detector weight files report per-detector `status: "unavailable"`
  with no boxes and a clear message; no boxes are fabricated. The repository
  does not currently ship trained detector weights (`detector_acne.pt`,
  `detector_dark_circle.pt` are git-ignored).
- When status is `model_unavailable` the page shows: *"The analysis model isn't
  available yet. Quality checks ran, but no skin analysis was produced."* Quality
  warnings are listed, and nothing is substituted in place of a model result.
- The API currently computes and returns the result on upload; the page also
  accepts an in-progress status and polls `GET /analysis/{id}` while it lasts.
- The visible disclaimer ("cosmetic information only — not a medical diagnosis")
  is always present on the analysis and results surfaces, alongside the API's
  `limitation_notice` when one is returned. Detector copy uses “possible” and
  never presents boxes as a diagnosis.

### Profile object

```json
{
  "id": "uuid",
  "user_id": "uuid",
  "skin_type": "dry | oily | combination | normal | sensitive | unsure",
  "concerns": ["dryness"],
  "ingredient_exclusions": ["fragrance"],
  "preferred_categories": ["cleanser", "moisturizer"],
  "budget_max": 60,
  "routine_preference": null,
  "created_at": "2026-12-20T10:00:00Z",
  "updated_at": "2026-12-20T10:00:00Z"
}
```

### Product object

```json
{
  "id": 1,
  "brand": "Example",
  "name": "Gentle Gel Cleanser",
  "category": "cleanser",
  "price": 18.0,
  "currency": "USD",
  "ingredients": ["Water", "Glycerin"],
  "source_url": "https://example.com/product",
  "url": "https://example.com/product",
  "price_display": "USD 18.00"
}
```

A product link is only rendered when `source_url`/`url` is an `http(s)` URL. An
empty catalogue shows an honest empty state; no products or prices are invented.
Each recommendation card always renders its `reason`, or states that none was
provided.

### Routine object

```json
{
  "id": 3,
  "name": "Morning routine",
  "time_of_day": "morning",
  "steps": [
    { "id": 9, "product_id": 1, "category": "cleanser", "step_order": 1, "note": "After waking" }
  ],
  "created_at": "2026-12-20T10:00:00Z",
  "updated_at": "2026-12-20T10:00:00Z"
}
```

The builder edits up to one newest morning routine and one newest evening
routine (the list is ordered newest first). Adding a step needs a catalogue
product; its `category` is sent with the step because the backend requires one.
Saving creates a routine with `POST /routines` or replaces its steps with
`PUT /routines/{id}`.

## Validation, states, and escaping

- Email format and password minimum length (10 characters) are validated before
  submit on register, login, and onboarding. Passwords have show/hide toggles.
- Every form disables its submit button, shows a spinner and busy label while
  submitting, and renders server errors in an alert region.
- Loading skeletons/spinners, empty states, retryable error states, and success
  toasts are implemented for all API-backed views.
- All API-provided strings are inserted with `textContent`/DOM text nodes or
  attribute setters. No API data is passed to `innerHTML`.
- Uploads are checked client-side for MIME type (with extension fallback) and a
  10 MB limit before the request is made. The backend also validates the file
  and enforces its own `MAX_UPLOAD_MB` (default 8 MB); set it to 10 in `.env` if
  you want the server limit to match the client check exactly. Upload progress
  uses `XMLHttpRequest.upload.onprogress`, with `withCredentials = true` and the
  CSRF header attached.
- Delete actions use a confirmation dialog; deleting the account requires typing
  `DELETE MY ACCOUNT` exactly (client-side only, then `DELETE /users/me`).

## Configuration and privacy notes

- No API tokens, images, or personal data are stored in browser storage.
- `frontend/js/config.js` is the only place that defines the API base URL.
- The frontend never logs request bodies, image content, or credentials.
