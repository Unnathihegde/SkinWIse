# SkinWise — Project Progress

**Last updated:** 2026-12-20
**Current phase:** MVP rebuild — backend core implemented and tested; ML training/frontend remain out of scope for this session
**Repository state:** Original repo unrecoverable; MVP rebuild started. Backend core, migrations and tests are present in the working tree; pinned Python 3.11 environment from 2026-12-20.

> This file is the single source of truth for project status. Update it at the end of every working session. Do not mark a milestone complete unless its exit criteria were executed and observed.

---

## Milestone checklist

| # | Milestone | Status | Evidence / notes |
|---|-----------|--------|------------------|
| 1 | Repository audit and environment | 🟡 **Environment ✅ done; repository recovery is an OPEN BLOCKER** | Audit done (session 1). Pinned Python 3.11.15 `.venv`, split requirements, smoke test PASS, `pytest` exit 5 (0 tests). Expected repo and `9870c61` still absent. See `docs/REPO_AUDIT.md` §12. |
| 2 | Dataset verification | ⬜ Not started — **blocked by B1** | No rights manifest exists; repository recovery is pending the owner's decision. No datasets downloaded. |
| 3 | ML data pipeline | ⬜ Not started | Depends on Milestone 2 decisions. |
| 4 | Classification experiments | ⬜ Not started | Depends on a legally usable labelled dataset. |
| 5 | Detection experiments | ⬜ Not started | Depends on a legally usable bounding-box dataset; `ultralytics` is installed in the pinned environment but no detector has been trained. |
| 6 | Inference integration | ⬜ Not started | Depends on a trained model and the ML package layout. |
| 7 | FastAPI backend | ⬜ Not started | Depends on inference interface and database schema. |
| 8 | Frontend | ⬜ Not started | Depends on backend API contract. |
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
| B3 | No dataset rights manifest | Open | Cannot confirm any dataset is legal for public demo use | Recover manifest or perform Milestone 2 rights research |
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
