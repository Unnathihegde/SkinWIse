# SkinWise — Project Progress

**Last updated:** 2026-12-20
**Current phase:** MVP rebuild — backend, vanilla JS frontend, and SCIN ML pipeline/experiments implemented; frontend flows verified against the real backend with a temporary database. Completed model-result rendering was verified only with a browser test double; real checkpoint selected and loads through the shared inference loader.
**Repository state:** Original repo unrecoverable; MVP rebuild started. Backend, migrations, ML pipeline files and `frontend/` are present in the working tree; pinned Python 3.11 environment from 2026-12-20. Real checkpoint output, datasets and deployment remain unverified.

> This file is the single source of truth for project status. Update it at the end of every working session. Do not mark a milestone complete unless its exit criteria were executed and observed.

**Context changes (2026-12-20):**
- Project moved from `C:\Users\unnat\OneDrive\Documents\SkinWise` to `D:\dev\SkinWise`; `.venv` recreated there (Python 3.11, CPU torch). Work only in `D:\dev\SkinWise`.
- Dark-circle detector is TRAINED: `ml/artifacts/detector_dark_circle.pt` and `detectors.json` exist (real test metrics: precision 0.854, recall 0.788, mAP50 0.812, mAP50-95 0.380; only 33 test images, small and approximate).
- Acne detector is NOT trained (no vetted acne dataset yet); it must report unavailable, never fake boxes.
- SCIN classifier `ml/artifacts/model.pt` is weak (acne precision 0.37) and stays demoted in the collapsed experimental section.

---

## Milestone checklist

| # | Milestone | Status | Evidence / notes |
|---|-----------|--------|------------------|
| 1 | Repository audit and environment | 🟡 **Environment ✅ done; repository recovery is an OPEN BLOCKER** | Audit done (session 1). Pinned Python 3.11.15 `.venv`, split requirements, smoke test PASS, `pytest` exit 5 (0 tests). Expected repo and `9870c61` still absent. See `docs/REPO_AUDIT.md` §12. |
| 2 | Dataset verification | ✅ **SCIN verified 2026-12-20** | `ml/DATASET_RIGHTS.md`, `docs/dataset_rights_manifest.md`; SCIN Data Use License permits training, public demo, requires attribution. 1,500-case subset downloaded from official GCS. |
| 3 | ML data pipeline | ✅ **Built and tested** | `ml/src/data`, `ml/src/preprocessing`; grouped deterministic split (seed 42), mixed-label/missing-ID rejection, transforms; 37 ML tests pass. |
| 4 | Classification experiments | ✅ **Two real CPU runs completed** | Small CNN and MobileNetV2; case-level primary metrics, image-level secondary; real results in `ml/MODEL_REPORT.md`. Small CNN collapsed to majority class; MobileNetV2 case macro-F1 0.6882. |
| 5 | Detection experiments | 🟡 **Partial — dark-circle trained, acne untrained** | `ml/artifacts/detector_dark_circle.pt` exists; real test metrics precision 0.854, recall 0.788, mAP50 0.812, mAP50-95 0.380 on only 33 test images (small/approximate). No vetted acne dataset; `detector_acne.pt` absent and reports unavailable. |
| 6 | Inference integration | 🟡 **Implemented (classifier weak, acne unavailable)** | Shared inference loader loads checkpoint(s); backend startup logs dark-circle detector loaded and acne unavailable. SCIN classifier is weak (acne precision 0.37) and collapsed in the UI. |
| 7 | FastAPI backend | ⬜ Not started | Depends on inference interface and database schema. |
| 8 | Frontend | 🟡 **Implemented and E2E-verified against the real backend (`model_unavailable` path); completed-result rendering verified with a browser test double only** | 10 HTML pages, CSS, 6 shared JS modules and 10 page modules. 133/133 real-backend Playwright checks passed; 19/19 completed-path test-double checks passed. No committed frontend test suite; no real-model completed result observed. See session log and `frontend/README.md`. |
| 9 | Integration | ⬜ Not started | Depends on Milestones 6–8. |
| 10 | Deployment | ⬜ Not started | Docker available; hosting not selected; no live deployment. |
| 11 | Final quality review | ⬜ Not started | Depends on all prior milestones. |

Status legend: ✅ complete and verified · 🟡 partially complete / complete with blocker · ⬜ not started · 🔴 failed / regressed

---

## Milestone 1 detail

| Step | Task | Status | Notes |
|------|------|--------|-------|
| 1 | Inspect directory tree | ✅ | Workspace empty except `.pytest_cache` created by this audit |
| 2 | `git status` / `log` / `branch` / `remote` | ✅ (attempted) | Not a Git repository; no remotes |
| 3 | Confirm commit `9870c61` | ✅ (attempted) | Cannot exist; no `.git` |
| 4 | List config files | ✅ | None found |
| 5 | Read manifest, YOLO config/runner, auditor, ingestion, splitting, consent docs | ⛔ Blocked | Files do not exist |
| 6 | List and summarise notebooks | ✅ | None exist |
| 7 | Verify Python version and venv | ✅ | 3.13.2 default; 3.11.15 via `uv`; no venv |
| 8 | `pip freeze` summary | ✅ | 278 global packages; key versions in audit §4.2 |
| 9 | Verify required packages | ✅ | `ultralytics` and `opencv-python` missing; headless OpenCV present |
| 10 | Check GPU / CPU / RAM | ✅ | No CUDA; 10C/12T; 15.69 GB RAM |
| 11 | Run `pytest -v` | ✅ | 0 collected, exit code 5; expected 23 passed |
| 12 | Master-prompt compliance table | ✅ | Audit §6 |
| 13 | Write `docs/REPO_AUDIT.md` | ✅ | This session |
| 14 | Write `docs/PROJECT_PROGRESS.md` | ✅ | This session |
| 15 | Create `AGENTS.md` | ✅ | This session |
| 16 | Commit documentation | ✅ | Commit message: `docs: milestone 1 repository audit and progress tracking` |

**Milestone 1 exit criteria (from the brief):** inspect the project, preserve working code, verify the environment, verify existing tests, and document the structure.

- Inspection: done.
- Preservation: nothing existed to preserve; no source was modified.
- Environment: verified, with a documented interpreter mismatch.
- Tests: executed; **the expected 23 passing tests could not be verified**.
- Documentation: done.

**Verdict:** the audit itself is complete, but Milestone 1's implicit assumption — that a working codebase exists — is false. Milestone 2 is blocked until the codebase is recovered or a rebuild is explicitly approved.

### Environment half — completed 2026-12-20 (session 2)

| Step | Task | Status | Evidence |
|------|------|--------|----------|
| E1 | Create `.venv` on Python 3.11 with `uv` | ✅ | `uv venv --python 3.11 .venv` → CPython **3.11.15** |
| E2 | Prove venv interpreter is active | ✅ | `python --version` → `Python 3.11.15`; source → `.venv\Scripts\python.exe` |
| E3 | Split and pin requirements | ✅ | `requirements-base.txt`, `requirements-ml.txt`, `requirements-backend.txt`, `requirements-dev.txt`; 156 distributions in `uv pip freeze` |
| E4 | Install CPU PyTorch from official index | ✅ | `torch==2.16.0+cpu`, `torchvision==0.29.2+cpu`; `torch.cuda.is_available()` → `False` |
| E5 | Resolve OpenCV conflict | ✅ | Removed `opencv-python`; kept only `opencv-python-headless==5.1.0.95` |
| E6 | Write and run smoke test | ✅ | `scripts/env_smoke_test.py` → **PASS**, exit code 0 |
| E7 | Create `pytest.ini` and run `pytest -v` | ✅ | Config loaded; **0 tests collected**, exit code 5 (expected) |
| E8 | Lint the smoke-test script | ✅ | `ruff check scripts\env_smoke_test.py` → passes |
| E9 | Update docs and commit | ✅ | `docs/REPO_AUDIT.md` §12; this file; commit message below |

**Environment verdict:** the environment half of Milestone 1 is **DONE**. The venv is pinned, imports work, and the smoke test passes. `pytest` still collects 0 tests because no test suite exists.

**Repository recovery remains an OPEN BLOCKER (B1).** Nothing in `ml/`, `backend/`, or `frontend/` has been created, no dataset has been downloaded, and no model has been trained.

**Requirements caveat:** direct dependencies are pinned exactly; transitive dependencies are resolved by `uv`. `uv pip check` reports one metadata-only warning because `ultralytics` declares `opencv-python`, while only the headless build is installed; runtime `cv2` works and the smoke test passes. See `docs/REPO_AUDIT.md` §12.4.

**Master prompt status:** `docs/SKINWISE_MASTER_PROMPT.md` is still **missing**; the session used the master prompt text from the conversation. It was not invented.

---

## Decisions made

### Session 1 decisions (audit) — historical; items 5–6 were superseded in session 2

1. **Report the workspace as empty rather than reconstructing history.** No code, tests, metrics, or notebook outputs were invented. The audit reflects only observed evidence.
2. **Do not create project scaffolding in this session.** The session rules permit only the four documentation files. Creating an `ml/` skeleton now would pre-empt Milestone 2 design decisions and could conflict with recovered code.
3. **Do not install packages.** No verification step required installation; `ultralytics` is deliberately deferred until a permitted detection dataset is confirmed.
4. **Initialize Git solely to record the audit commit.** The brief's step 8 requires a commit, but no repository existed. Only the four documentation files are staged. No remote is configured and nothing is pushed.
5. **Recommend Python 3.11 via `uv` for the project environment** (not the global 3.13.2), because the master prompt specifies Python 3.11+ and the existing global environment is unpinned. This is a recommendation, not yet actioned.
6. **Treat `opencv-python-headless` as a candidate** for server-side/ML use, while noting the master prompt names `opencv-python`. Confirm before pinning dependencies.
7. **Plan for CPU-only training.** No CUDA device is present; training size and location must be chosen accordingly.

### Session 2 decisions (environment)

8. **Use Python 3.11.15 via `uv` for the project venv.** A 3.11.17 interpreter was not available; 3.11.15 satisfies the master prompt's Python 3.11+ requirement and is pinned in `.venv`. No packages were installed into the global Python 3.13 interpreter.
9. **Install PyTorch from the official CPU wheel index and pin the `+cpu` builds.** CUDA is unavailable, so CPU wheels are smaller and appropriate. `torch==2.16.0+cpu`, `torchvision==0.29.2+cpu`.
10. **Choose PyJWT over python-jose for backend JWTs.** PyJWT is actively maintained, has a smaller footprint, and supports the HS256/RS256 signing needed for access tokens; python-jose has a weaker maintenance record and prior CVEs.
11. **Keep only `opencv-python-headless`, despite Ultralytics declaring `opencv-python`.** The GUI build is unnecessary on a server and both distributions install the same `cv2` module. After install, `opencv-python` was uninstalled and headless was force-reinstalled. `uv pip check` reports a metadata-only warning; `requirements-ml.txt` documents the required post-install step.
12. **Pin direct dependencies exactly in four purpose-specific files.** Versions were read from `uv pip freeze` (156 distributions total). Transitive dependencies are resolved by `uv` and are not separately locked yet.
13. **Use root test discovery in `pytest.ini` temporarily.** `testpaths = .` lets an empty suite produce the expected exit code 5 instead of a missing-path error; narrow it to `ml/tests`/`backend/tests` once those directories exist.
14. **Do not create application or ML code in this session.** Allowed changes were limited to environment files, the smoke test, `pytest.ini`, and documentation. No datasets downloaded, no training run, no `ml/`, `backend/`, or `frontend/` scaffolding.

### Session 3 decision (MVP rebuild — 2026-12-20)

15. **Rebuild decision (verbatim):** `Repo unrecoverable; rebuilding as MVP. Decision: SQLite for dev/tests, PostgreSQL via DATABASE_URL in Docker/production.`
16. **Backend-core scope only for this session.** Rebuilt auth, profiles, database models, Alembic migrations, and tests under `backend/`. No frontend, ML training, or model work was authored by this session.
17. **Refresh tokens are stored only as SHA-256 hashes.** Raw refresh tokens are random opaque values delivered in HttpOnly cookies; rotation and reuse detection operate on hashes so a database leak does not expose usable session tokens.
18. **`TODO` — password reset is NOT implemented.** There is no forgot/reset-password flow in this MVP backend session; add it before production.
19. **`TODO` — production rate limiting needs shared storage (Redis).** Login/register and upload limiters are in-memory per process, suitable only for local/dev or single-worker deployments; use Redis (or equivalent) behind multiple workers in production.

---

## Blockers

| # | Blocker | Status | Impact | Resolution needed |
|---|---------|--------|--------|-------------------|
| B1 | Existing repository and commit `9870c61` are absent | 🔴 **OPEN BLOCKER** | Cannot preserve, extend, or verify prior work; Milestone 2 cannot build on it | Recover the repo/archive/remote, or approve a rebuild — **awaiting owner decision** |
| B2 | No test suite present | Open | "23 tests pass" is unverified; regression safety is absent | Restore tests with the repo, or write them during rebuild |
| B3 | No dataset rights manifest | ✅ **Resolved 2026-12-20 for SCIN** | SCIN training + public demo permitted with attribution | Manifest written; see `ml/DATASET_RIGHTS.md` |
| B4 | No bounding-box dataset confirmed | Open | Detection experiment cannot start | Milestone 2 research; keep detector untrained until resolved |
| B5 | No GPU/CUDA | Open (accepted) | Training and inference will be CPU-only | Size experiments for CPU; benchmark; consider free GPU notebooks if licences permit |
| B6 | No project virtual environment | ✅ **Resolved 2026-12-20** | Dependency drift and reproducibility risk | Pinned Python 3.11.15 `.venv` with split requirements and passing smoke test |
| B7 | `uv pip check` reports Ultralytics requires `opencv-python`, but only headless is installed | Accepted caveat | Metadata-only warning; no runtime failure | Documented in `requirements-ml.txt`; revisit if Ultralytics changes its dependency |

---

## Open questions

1. **Where is the existing repository?** — **OPEN.** Is it on another machine, a private GitHub remote, a backup, or an archive? If a remote exists, its URL is needed (do not commit credentials). This is blocker B1.
2. **If it cannot be recovered, is a rebuild approved?** — **OPEN.** A rebuild changes the plan from "extend existing pipeline" to "recreate pipeline", and should be an explicit decision.
3. **Which interpreter should be canonical?** — **RESOLVED (2026-12-20):** Python **3.11.15** via `uv` in `.venv`. 3.11.17 was not available; 3.11.15 satisfies 3.11+.
4. **`opencv-python` vs `opencv-python-headless`?** — **RESOLVED (2026-12-20):** keep only `opencv-python-headless==5.1.0.95`; remove `opencv-python` after Ultralytics install. Metadata warning documented.
5. **Where will PostgreSQL run?** — **OPEN.** Docker is installed but `psql` and a PostgreSQL service are not. Docker Compose is the likely route.
6. **Is there an existing dataset download or rights correspondence** that should be preserved when the repo is recovered? — **OPEN.**
7. **Should the project stay on 3.11.15, or should 3.11.17 be provisioned?** — **OPEN (minor).** Current env works; only change if exact patch parity with the original brief is required.

---

## Next actions (proposed Milestone 2 sequence)

> Do not start until B1 (repository recovery) is resolved and the user confirms. Milestone 2 has **not** started.

1. **Recover the repository** and re-run `git log --oneline -20` and `pytest -v`. Confirm `9870c61` and 23 passed. **(OPEN — awaiting owner)**
2. If recovered, **re-audit the actual code**: read the rights manifest, auditor, ingestion, splitting, YOLO runner, and consent docs; replace the "absent" rows in `docs/REPO_AUDIT.md` with real findings. **(Blocked by step 1)**
3. ✅ **Done 2026-12-20:** Python 3.11.15 `.venv` created and pinned; requirements split; CPU PyTorch installed; OpenCV conflict resolved; smoke test passes.
4. **Dataset verification (Milestone 2 proper):**
   - Verify SCIN's current terms for classification and public demonstration.
   - Search for a separate bounding-box dataset with verified provenance and demo permission.
   - Record source, counts, labels, IDs, licence, provenance, attribution, restrictions, and download procedure for at least three candidates.
   - Update the rights manifest; do not download restricted data.
5. **Only after rights are confirmed**, proceed to ingestion/preprocessing/EDA with grouped, deterministic splits and tests.

If the repository is unrecoverable, the sequence becomes: scaffold `ml/` package → implement ingestion/annotation conversion → corrupt/duplicate checks → deterministic grouped splitting → tests → then dataset verification. No model training until data rights are documented.

---

## Session log

### 2026-12-20 — Milestone 1 audit

- Inspected workspace: empty; not a Git repository.
- Searched likely locations for the described project: no matches.
- Verified interpreters, packages, hardware, Docker, PostgreSQL tooling.
- Ran `pytest -v`: 0 collected, exit code 5.
- Created `docs/REPO_AUDIT.md`, `docs/PROJECT_PROGRESS.md`, `AGENTS.md`, `.gitignore`.
- Initialized Git and committed the documentation only. No push.
- **Outcome:** audit complete; project blocked on missing codebase (B1).

### 2026-12-20 — Milestone 1 environment completion

- Read `AGENTS.md`, `docs/REPO_AUDIT.md`, `docs/PROJECT_PROGRESS.md`. Confirmed `docs/SKINWISE_MASTER_PROMPT.md` is still missing.
- Created `.venv` with `uv venv --python 3.11 .venv` → CPython 3.11.15; confirmed active interpreter is `.venv\Scripts\python.exe`.
- Installed and pinned: base, ML (CPU PyTorch 2.16.0+cpu, torchvision 0.29.2+cpu, Ultralytics 8.4.250, Jupyter), backend (FastAPI 0.168.3, SQLAlchemy 2.1.10, PyJWT 2.15.1), dev (pytest 9.2.0, ruff 0.17.8). 156 distributions total.
- Resolved OpenCV conflict: removed `opencv-python`, force-reinstalled `opencv-python-headless==5.1.0.95`; only headless remains.
- Wrote `scripts/env_smoke_test.py`; ran it → **PASS**, exit 0 (CUDA False; torch matmul and cv2 image op OK).
- Wrote `pytest.ini`; ran `pytest -v` → 0 collected, exit code 5 (expected, no tests yet).
- Appended environment section to `docs/REPO_AUDIT.md`; updated this file.
- Not created: `ml/`, `backend/`, `frontend/`, datasets, models. Not trained anything.
- **Outcome:** environment half of Milestone 1 done; **B1 repository recovery remains OPEN** pending owner decision. No push.

### 2026-12-20 — MVP backend core (auth, profiles, database, migrations, tests)

- Recorded decision: `Repo unrecoverable; rebuilding as MVP. Decision: SQLite for dev/tests, PostgreSQL via DATABASE_URL in Docker/production.`
- Implemented `backend/app/` core: `main.py` app factory, middleware/security headers/CORS/CSRF double-submit, `core/{config,database,security,deps,errors}.py`, typed SQLAlchemy 2 models `users`, `skin_profiles`, `refresh_tokens` (UUID PKs, timestamps, unique email, CASCADE), Pydantic schemas, auth/profile/account services, and `/auth`, `/profile`, `/users/me` routes.
- Auth: Argon2id password hashing (minimum 10 characters), HS256 access JWT in HttpOnly SameSite=Lax cookie, opaque refresh token in separate HttpOnly cookie stored only as SHA-256 hash, rotation on every refresh, reuse revokes all refresh tokens for that user, logout revokes and clears cookies. No `localStorage`. CSRF double-submit cookie + `X-CSRF-Token` header required on state-changing API requests.
- Config: `pydantic-settings` from environment; `.env.example` committed without secrets; production startup rejects default/weak `SECRET_KEY` (and requires `COOKIE_SECURE=true`). PostgreSQL URLs normalized to `postgresql+psycopg://`.
- Added Alembic root `alembic.ini`, `backend/migrations/env.py`, and initial migration `ca7753784c4b` (plus subsequent workspace migration `7f3c9a1b2d4e`). Verified fresh SQLite `alembic upgrade head` exits 0 and `alembic check` reports no new operations.
- Added backend tests: registration, duplicate email, weak password, login success/failure, `/me` auth, CSRF missing → 403, refresh rotation/reuse revocation, logout, profile CRUD/isolation, account deletion cascade, rate-limit trip, config safety, and rate-limiter stale-key pruning. Final observed run: **66 passed** via `.venv\Scripts\python.exe -m pytest backend\tests -q`.
- Lint: `.venv\Scripts\ruff.exe check backend` → **All checks passed!**
- **Shared workspace note:** concurrent agents added frontend/ML/backend-extension files to the same working tree. The backend suite currently includes their analysis/products/recommendations/routines/inference tests (all passing at the observed run); those modules are outside this session's authored backend-core scope, still lack trained model/dataset evidence, and must not be interpreted as completing ML milestones.
- **Still missing / limitations:** no frontend in this session; no trained model/checkpoint or dataset; no PostgreSQL service locally (`psql` absent) — SQLite used for dev/tests, PostgreSQL path ready via `DATABASE_URL` for Docker/production; password reset is `TODO`; production rate-limit backing store (Redis) is `TODO`; profile deletion is covered by account deletion/uploads cleanup hook, and file cleanup only applies to files actually managed by storage.
- Commit: `feat(backend): auth, profiles, database, migrations, tests` (no push).
- 2026-12-20: Backend analysis, inference, products, recommendations, and routines complete; pytest 101 passed, ruff clean.

### 2026-12-20 — Frontend (vanilla HTML5/CSS3/JS, real backend contract)

- Built `frontend/` from scratch per the master-prompt rules: 10 HTML pages (`index`, `register`, `login`, `onboarding`, `dashboard`, `analysis`, `history`, `recommendations`, `routine`, `settings`), `css/styles.css`, `assets/favicon.svg`, 6 shared JS modules (`config`, `api`, `auth`, `ui`, `router`) and one module per page under `js/pages/`. No frameworks, no build step, no CDN except Google Fonts (Fraunces + Inter); API base defined only in `frontend/js/config.js` (default `http://localhost:8000`, overridable via `<html data-api-base>` or `window.SKINWISE_API_BASE`).
- Auth/privacy: every request uses `credentials: "include"`; unsafe methods send `X-CSRF-Token`; token read from readable `csrf_token` cookie or fetched via `GET /api/v1/auth/csrf`; no tokens/data in `localStorage`/`sessionStorage`; `js/api.js` parses `{"detail","code"}` errors, performs one deduped `POST /auth/refresh` on 401 with one replay then login redirect, and one CSRF re-sync/replay on `403 csrf_failed`. Passwords have show/hide toggles; register/login/onboarding validate client-side before submit; all buttons are wired to real endpoints and use spinners/disabled states/error alerts/toasts.
- API alignment: read the actual routers/schemas/services under `backend/app/` and aligned every call — `/auth/{csrf,me,register,login,refresh,logout}`, `/profile` (`GET` 404 when unset, `PUT`), `/users/me` (`DELETE` 204, no body), `/analysis` (`POST` multipart field `image`, `GET`, `DELETE`, image endpoint), `/products?limit=500`, `/recommendations` (`items`, `catalogue_empty`, `limitation_notice`, per-item `price_display`/`url`), `/routines` (CRUD; step payload `{product_id, category, note}`; empty steps clear). All API text is inserted with `textContent`/DOM nodes; no `innerHTML`.
- Analysis UI: drag-drop + file picker, image preview, client-side type check (JPG/PNG/WebP) and 10 MB size check, XHR upload progress with CSRF header, polling of `GET /analysis/{id}` for in-progress statuses, quality warnings, confidence bars only for numeric confidence, always-visible cosmetic-only disclaimer plus the backend `limitation_notice`. The exact required `model_unavailable` copy is rendered with no fabricated findings. `image_url` from the response is not rendered in the UI (not required by the brief).
- Backend contract gaps found and adapted honestly (backend files not modified): `UserOut` has no `display_name` and there is no account-edit endpoint → Settings shows sign-in details read-only and links to the self-reported skin profile for edits; there is no bulk "delete all images" route → the Settings button lists `GET /analysis` and calls `DELETE /analysis/{id}` sequentially, reporting counts and any partial failures; `DELETE /users/me` expects no body (typed `DELETE MY ACCOUNT` is a frontend confirmation only); onboarding preserves any existing `routine_preference` on `PUT /profile`. Frontend allows 10 MB per the brief while backend default `MAX_UPLOAD_MB=8` — set `MAX_UPLOAD_MB=10` in `.env` if the server limit should match the client check.
- `.env.example` (already tracked by concurrent work) contains `CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173,http://localhost:5500,http://127.0.0.1:5500`; verified no change needed. `frontend/README.md` documents serving (`cd frontend`; `python -m http.server 5173`) and the actual API contract, notes, CSRF, validation and limitations.
- Static checks: `node --check` on copies of every JS file → **0 syntax failures**; scan for `localStorage`/`sessionStorage`/`innerHTML`/`document.write` found only explanatory comments; stale endpoint/field scan clean (only the intentional `display_name` compatibility fallback in `auth.js`).
- **Real-backend E2E (Playwright, Chromium, 1366×900 + 390×844):** started the real FastAPI app with `uvicorn backend.app.main:app --host 127.0.0.1 --port 8010`, a temporary SQLite database with `alembic upgrade head`, a temporary upload directory, and an **empty** temporary `ML_ARTIFACTS_DIR` so `/analysis` deterministically returns `model_unavailable`; served `frontend/` with `python -m http.server 5173`; set `window.SKINWISE_API_BASE` to the temp backend. Seeded 3 test-fixture products into the temp DB only via `scripts/import_products.py` (no fixture or DB committed). Observed: **133 PASS / 0 FAIL**, 20 expected console messages (401/404 from auth probes and unset profile), 0 unexpected console errors, 0 page errors. Verified: landing + mobile nav; register validation/show-hide/cookies/no storage; onboarding validation/custom exclusion/save; dashboard empty states; analysis upload type/size rejection, real `model_unavailable` exact copy/warnings/limitation/disclaimer; history filter/open/delete; recommendations empty-catalogue then populated cards with reasons/links; routine empty-catalogue dialog, add/reorder/remove/save/reload persistence/discard; settings profile summary, read-only account, delete-all-images sequential flow; second analysis upload + dashboard latest/routine/recommendation previews; refresh-once (deleted access cookie → one `POST /auth/refresh` 200, `/auth/me` 401 then retried once, user stays on dashboard); logout; wrong-password server error; login; typed-phrase account deletion (`DELETE /users/me`); anonymous protected-page redirect to login.
- **Completed-result path (NOT real model output):** the temp backend had no artefacts, so `completed` was never produced by a real model. A controlled Playwright route double served crafted API responses to the real frontend to verify rendering: **19 PASS / 0 FAIL**, 0 console/page errors. Verified findings order/labels, confidence percentages, missing-confidence fallback without a bar, bars only for numeric confidence, quality warnings, backend `limitation_notice`, not-a-diagnosis caption, disclaimer, recommendations link, and `GET /analysis/{id}` polling from `processing` → `completed` with completion toast. This is UI logic evidence only and must not be read as model accuracy or real inference evidence.
- **Not verified / limitations:** completed analysis from a real trained checkpoint (real model quality/status unverified here; ML training was running concurrently and left untouched); no automated frontend test suite is committed (Playwright verification scripts were temporary and exercised the served app); no PostgreSQL run and no deployment; `TODO` items inherited from backend (password reset, Redis rate-limit store); backend lacks account editing and bulk image deletion; routine UI edits at most one newest morning and one newest evening routine and exposes no routine-delete control; `image_url` not shown.
- Cleanup: stopped the temporary backend (PID 25864/26252) and static server (PID 18612); temporary verification DB, uploads, fixture CSV and scripts removed from the temp workspace. Concurrent `ml/src/training/train` and backend test processes were left running/untouched. Only `frontend/` and this file staged; no backend, ML, dataset, secret or DB files included.
- Commit: `feat(frontend): complete vanilla JS interface` (no push).

### 2026-12-20 — SCIN rights, ML data pipeline, classification experiments

- **Rights (Milestone 2):** read the current official SCIN README, schema and SCIN Data Use License (`https://github.com/google-research-datasets/scin/blob/main/LICENSE`). Training and public demo are permitted with attribution (§2(a)(1), §3(a)(1)); only re-identification is prohibited (§3(b)). Wrote `ml/DATASET_RIGHTS.md` and `docs/dataset_rights_manifest.md`.
- **Download:** `ml/scripts/download_scin.py` uses the official public GCS bucket over HTTPS. Downloaded metadata (5,033 cases), inspected real columns (released column is `dermatologist_skin_condition_on_label_name`), derived coarse label `acne_related` vs `other` from SCIN's dermatologist condition list (empty label lists excluded). Selected 1,500 cases stratified (185 acne-related, 1,315 other) → 3,237 images at max 512 px JPEG q90 (108.8 MB), 891.6 s, 1 HTTP 404 (SCIN's known missing image).
- **Pipeline:** `ml/src/data/{dataset,split}.py`, `ml/src/preprocessing/transforms.py`, `ml/src/training/{models,train}.py`, `ml/src/evaluation/metrics.py`; reused the shared `ml/src/inference/` interface (both checkpoint types load through `ModelLoader`). Group split by case_id, seed 42, 70/15/15 → 1,050/225/225 cases, 2,251/504/482 images; mixed-label and missing-ID groups rejected.
- **Experiments (CPU, class-weighted CE, select on val case macro-F1, test once):**
  - Small CNN from scratch: 5/10 epochs (600 s budget stopped it), 616.6 s; test case-level accuracy 0.8756, macro-F1 0.4668 — collapsed to predicting `other` for every case; image-level macro-F1 0.4644.
  - MobileNetV2 (2 frozen epochs + last 3 blocks fine-tuned at 1e-4): 8/8 epochs, 1,432.2 s; test case-level accuracy 0.8089, macro-F1 **0.6882** (acne recall 0.75, precision 0.3684, confusion `[[161,36],[7,21]]`); image-level macro-F1 0.6695.
- **Artifacts:** per-run `ml/artifacts/{cnn_scratch,mobilenet_v2}/{model.pt,labels.json,config.json,metrics.json,split.csv}`; MobileNetV2 selected by validation macro-F1 and copied to `ml/artifacts/{model.pt,labels.json,config.json,metrics.json,split.csv}`. All git-ignored. Verified the selected checkpoint loads through `SkinConcernClassifier(ModelLoader("ml/artifacts"))` and returns a real prediction (0.964 other on a test image).
- **Tests:** `python -m pytest ml/tests -q` → **37 passed** (splits, transforms, model shapes, metrics, shared inference, download label rule).
- **Report:** `ml/MODEL_REPORT.md` — real metrics only, with comparison table and limitations (case-level split is not participant-independent; coarse non-clinical label; 28 positive test cases; single seed/subset; not a medical model).
- **Commit:** `feat(ml): scin classification pipeline and experiments` (no push).
### 2026-12-20 — Detection boxes in API and frontend

- Implemented optional YOLO detector layer `ml/src/inference/detector.py`: loads `detector_acne.pt` and `detector_dark_circle.pt` once at startup via Ultralytics `YOLO(..., task="detect")` on CPU; reads `detectors.json` `model_version`; defaults confidence `0.30`, NMS IoU `0.5`, cap `60`. Missing/unreadable weight files make that detector report `{"status": "unavailable"}` with no boxes; no face detection is claimed or implemented. Boxes are normalized top-left `x,y,w,h` in `0..1` and clipped to the image.
- Backend integration: `create_detector` wired into `create_app` (`app.state.detector`); `get_detector` FastAPI dependency enables `dependency_overrides` in tests; analysis runs classifier and detectors independently. Response now contains separate `classifier` and `detections` blocks (`detections.detectors`, `boxes`, `counts`, `acne_count`, `dark_circle_count`, `message`) while keeping top-level `findings` as the classifier alias for compatibility. Overall `status` is `completed` when either side produced output and `model_unavailable` when neither did.
- Persistence: new Alembic migration `b1d4e8f2a6c9` (after `7f3c9a1b2d4e`) adds `skin_analyses.detector_info` JSON and `detected_concerns.kind/x/y/w/h`; detector boxes are stored as `kind="detection"` rows and serialized back from the database. Boxes/status survive reloads and are covered by ownership checks. Verified fresh SQLite `alembic upgrade head`, `alembic check` (no new operations), and `downgrade -1` all exit 0.
- Frontend: `frontend/js/pages/analysis.js`, `analysis.html`, `js/ui.js`, `css/styles.css`, `frontend/README.md`. Results render a live `<canvas>` overlay over the stored image (never alters the stored photo): red-ish boxes for acne labelled “Possible pimple 82%” and blue boxes for dark circles labelled “Possible dark circle 74%”; legend, confidence slider (hides weak boxes and reports visible count), show/hide boxes toggle, redraw on resize via ResizeObserver/browser resize, counts (“2 possible acne spots found”, “1 possible dark circle found”), clear unavailable/partial detector messages, and separate optional-classifier section. Existing disclaimer, quality warnings, limitation notice, and “possible” wording are preserved.
- Tests: added `backend/tests/test_detection.py` (fake detector via `app.dependency_overrides[get_detector]`, response shape, normalized coordinates in range, persistence, missing-weights unavailable path, partial detector, ownership isolation) and `ml/tests/test_detector.py` (missing weights, metadata version, normalization/clipping, result validation); extended `backend/tests/test_inference.py` separation assertions. Targeted run: **22 passed**. Full root run: **141 passed in 62.82s** (includes concurrent workspace tests). Ruff on changed Python files: **All checks passed!** `node --check` on changed JS: clean.
- Browser verification (temporary Playwright script outside repo, route-intercepted fake API; **20 passed / 0 failed**, 0 page failures): counts, canvas labels/red and blue pixels, slider hiding weak boxes, toggle hiding all boxes, resize redrawing (canvas 400 -> 343 px matching image), no mutation requests from overlay, unavailable/partial messages, disclaimer visible. This is UI-contract evidence only, not real detector inference.
- **Limitations / blockers:** `ml/artifacts/detector_acne.pt`, `detector_dark_circle.pt`, and `detectors.json` are still absent and git-ignored; no permitted bounding-box dataset has been confirmed, so no detector was trained or evaluated and real box output could not be observed. All browser/backend detection tests use an injected fake detector; no accuracy is claimed. Concurrent workspace files (`ml/src/detection/`, `ml/tests/test_detection.py`, `ml/DATASET_RIGHTS.md`, `requirements-ml.txt`, `ml/colab/`, `ml/configs/detection_sources.yaml`) were left untouched and not staged.
- Commit: `feat: detection boxes in api and frontend` (no push).

### 2026-12-20 - Detector metadata version alignment

- Fixed `detectors.json` metadata mismatch: `ml/colab/train_detectors.py` now writes a per-detector `model_version` (for example `detector_dark_circle-2026-12-20`, or `null` when not trained), and `ml/src/inference/detector.py` reads per-detector versions under `detectors.detector_<name>` while retaining legacy top-level `model_version` support.
- Loader tolerates missing per-detector versions for existing weight files by deriving `detector_<name>-YYYY-MM-DD` from the weight file's UTC modified time and logging a warning; the detector still loads instead of being disabled. Startup log now reports available detectors, `model_versions`, and legacy `model_version`.
- Added tests in `ml/tests/test_detector.py` covering writer/loader agreement and missing-version derivation from weight mtime.
- Real startup log confirmed `dark_circle` loaded (`detector_dark_circle-2026-12-20` derived from the existing artifact) and `acne` unavailable (`detector_acne.pt not found`).
- Verification: targeted detector suite 14 passed; full suite `pytest -q` -> 143 passed; ruff clean on changed files.

### 2026-12-20 — D-drive path migration and server connectivity fix

- **Path audit:** searched the repo for hard-coded `C:\`, `C:/Users` and `OneDrive` paths; only historical `docs/REPO_AUDIT.md` mentions the old location. `.env` and `.env.example` now both set `CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173` and `COOKIE_SECURE=false`. From `D:\dev\SkinWise`, `DATABASE_URL=sqlite:///./skinwise.db`, `UPLOAD_DIR=uploads` and `ML_ARTIFACTS_DIR=ml/artifacts` resolve to existing locations. A stale copied SQLite database was at revision `7f3c9a1b2d4e`; ran `alembic upgrade head` to `b1d4e8f2a6c9`.
- **Root cause of "couldn't reach the server":** the stale database raised unhandled 500s, and Starlette's `ServerErrorMiddleware` returned those 500s outside `CORSMiddleware`, so browsers saw a CORS-blocked response as a network `TypeError`; the frontend also labelled every fetch failure with the generic connection message. Fix: catch unhandled exceptions inside the CORS-wrapped middleware and return a JSON 500 with CORS headers; added `backend/tests/test_cors.py` covering 401/403/404/500/preflight CORS.
- **Startup/detector:** `backend/app/services/inference_service.py` logs explicit loaded/unavailable status per detector and guards detector initialization; `ml/src/inference/detector.py` includes the real exception message when a weight file fails to load. Observed startup: `Detector loaded: detector_dark_circle.pt ...` (model_version derived `detector_dark_circle-2026-12-20`) and `Detector unavailable: detector_acne.pt ... not found`. A temporary corrupt `detector_dark_circle.pt` run still started, returned `/health` 200, and logged the real Ultralytics load error.
- **Frontend:** `frontend/js/api.js` now distinguishes network failures (message names `API_BASE_URL`, backend command, `config.js` URL and `CORS_ORIGINS`, `kind: "network"`) from HTTP errors (message includes status code and detail/upload status); `login.js` fallback updated. Verified `frontend/js/config.js` still defaults to `http://localhost:8000`. The weak SCIN classifier is now wrapped in a collapsed `<details>` "Experimental: skin-concern classifier" section.
- **Real requests (cookies + CSRF):** `GET /health` 200 `{"status":"ok"}`; `GET /api/v1/auth/csrf` 200; register 201; login 200; `PUT`/`GET /api/v1/profile` 200; multipart `POST /api/v1/analysis` 201 with synthetic PNG (status `completed`, detections `partial`, acne unavailable, dark_circle available, 0 boxes); real 500 test response had `Access-Control-Allow-Origin: http://localhost:5173` and `Access-Control-Allow-Credentials: true`. On a real SCIN test image the real dark-circle detector returned 1 box (confidence 0.3827) and the results page drew it on the canvas (`1 possible dark circle found`). Synthetic-image E2E passes register → login → upload → results; no detection quality is judged from the synthetic face.
- **Tooling/docs:** added `scripts/run_dev.ps1` (two PowerShell windows with `.venv` activated; removed stale untracked `dev.ps1`), added root `README.md`, updated `frontend/README.md`. Playwright E2E passed with no page errors; network-error UI check showed the new actionable message.
- **Verification:** full suite `python -m pytest -q` -> **147 passed** (includes 4 new tests); `ruff check backend ml/src/inference/detector.py ml/tests/test_detector.py ml/colab/train_detectors.py` -> All checks passed; `node --check` clean on modified JS. Commit: `fix: path migration to D drive and server connectivity` (no push).


### 2026-12-20 — Verified product catalogue & multi-source recommendations

- **Product catalogue (`data/products.csv`):** Verified and added 9 products from official brand pages only (5 Minimalist from `https://beminimalist.co`, 4 Hyphen from `https://letshyphen.com`), recording exact official URLs, INR prices, full INCI ingredients, brand-page `concern_tags`, and `price_checked_at=2026-12-20`.
- **Skipped ("could not verify"):** Cetaphil India (`https://www.cetaphil.in/` has ingredients and product URLs, but no prices on the official site) and Sebamed India (`https://sebamed.in/` lacks prices and ingredient lists in its product pages).
- **Schema & importer:** Added `concern_tags` (JSON) and `price_checked_at` (String(32)) to `Product`, `ProductCreate`/`ProductOut`, `RecommendationItem`, `parse_products_csv`, and `import_products`; added Alembic migration `c2e5f9a3b7d1` (`alembic upgrade head` and `alembic check` clean). Import result: **9 inserted, 0 updated, 0 EXAMPLE skipped, 0 rejected**.
- **Recommendation matching:** `GET /api/v1/recommendations` now accepts `?concerns=...` for user-ticked concerns and combines self-reported profile concerns (`"You told us"`), ticked concerns (`"Ticked on this page"`), and latest completed `kind == "detector"` findings (`"Possible spots found in your photo"`), never using the SCIN classifier. Dark circles match only products whose `concern_tags` mention under-eye or dark circles, and otherwise return `"no verified product in our catalogue for this yet"`. `RECOMMENDATION_LIMITATION_NOTICE` includes `"Patch-test first. See a dermatologist for persistent or painful acne."`.
- **Frontend:** Updated `frontend/recommendations.html` and `frontend/js/pages/recommendations.js` with concern checkboxes, missing-concern notices, `"Buy on official site"` (`target="_blank"`, `rel="noopener noreferrer"`), `"price checked on <date>"`, and clear empty states.
- **Verification:** `ruff check backend scripts/import_products.py` → All checks passed; `.venv\Scripts\python.exe -m pytest -q` → **150 passed in 50.15s**.

### 2026-12-20 — Cetaphil India added & nullable product price

- **Nullable price support:** Updated `Product.price` (Alembic migration `d4f6a8b2c0e3`), `ProductCreate`/`ProductOut`, `RecommendationItem`, `parse_products_csv`, `recommendation_service`, and `frontend/js/pages/recommendations.js` so products without a price on their official brand page are allowed (`price=None` → `"Price not shown on the official site"`), while missing `ingredients` or `source_url` still reject the row.
- **Cetaphil India (`https://www.cetaphil.in/`):** Added 4 verified products (Gentle Skin Cleanser, Cetaphil Pro Oil Control Foam wash, Moisturising Cream, Cetaphil SPF 50+ Sunscreen) with official URLs, complete INCI ingredient lists, and brand-page `concern_tags` (`price` left empty).
- **Sebamed India (`https://sebamed.in/`):** Checked HTML and `wp-json`; ingredient lists and prices are genuinely absent on the official India site, so all checked Sebamed products (`sebamed-clear-face-care-gel`, `sebamed-clear-face-cleansing-foam`, `sebamed-moisturizing-cream`, `sebamed-multi-protect-sunscreen-spf-30`) were skipped as "could not verify".
- **Import & tests:** `scripts/import_products.py --csv data/products.csv` → **4 inserted, 9 updated, 0 EXAMPLE skipped, 0 rejected** (13 total products). `ruff check backend scripts/import_products.py` → All checks passed. `.venv\Scripts\python.exe -m pytest -q` → **152 passed in 38.09s**.

### 2026-12-20 — Expanded verified catalogue (7 India brands) & recommendation filters

- **Brands verified and added (25 products):** The Derma Co (4), Dr. Sheth's (3), Dot & Key (4), Plum (4), Deconstruct (4), Foxtale (3), Re'equil (3) — bringing `data/products.csv` to **38 verified products** total (with Minimalist 5, Hyphen 4, Cetaphil 4).
- **Factual & concern tags:** Added `fragrance-free`, `non-comedogenic`, `alcohol-free`, `paraben-free`, `sulphate-free`, `dermatologist-tested` only when explicitly stated on the official brand page, plus `concern_tags` from the page's own wording.
- **Could not verify (skipped):** CeraVe India (`https://www.ceraveindia.com`, 2,377-byte JS shell with no product pages/ingredients), La Roche-Posay India (`https://www.laroche-posay.co.in`, no product pages/ingredients in HTML), Neutrogena India (`https://www.neutrogena.in`, no full INCI ingredient lists on product pages), plus individual pages lacking full INCI lists (`drsheths.com/.../centella-10-niacinamide-ampoule-serum-30ml`, `drsheths.com/.../ceramide-vitamin-c-sunscreen-50g`, `foxtale.in/.../super-glow-moisturizer-50-ml`, `thedermaco.com/.../tdc-5-nia-ceramide-mattifying-moisturizer-50g`).
- **Recommendation filters:** Added `exclude` (ingredient-list exclusion with `fragrance`/`sulphates`/`parabens` synonym matching), `brand`, and `category` query parameters in `GET /api/v1/recommendations` (`backend/app/routers/recommendations.py`, `backend/app/services/recommendation_service.py`), wired to `frontend/recommendations.html` and `frontend/js/pages/recommendations.js`, with `concern_tags` rendered as small chips.
- **Import & tests:** `scripts/import_products.py --csv data/products.csv` → **0 new, 38 updated, 0 EXAMPLE skipped, 0 rejected**. `ruff check backend scripts/import_products.py` → All checks passed. `.venv\Scripts\python.exe -m pytest -q` → **153 passed in 40.14s**.
