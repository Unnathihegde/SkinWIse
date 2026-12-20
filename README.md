# SkinWise

SkinWise is a consumer-facing, **non-medical** skincare information tool. It
accepts a user-uploaded facial photograph, runs available ML models, and offers
general cosmetic guidance. It does not diagnose skin conditions, replace a
dermatologist, or claim to treat medical conditions.

> **Current environment:** work only in `D:\dev\SkinWise`. The project was
> migrated from `C:\Users\unnat\OneDrive\Documents\SkinWise`; paths in `.env`,
> `alembic.ini`, the backend and the frontend are relative or environment-driven.
> The `.venv` is Python 3.11 with CPU PyTorch.

## Repository layout

```text
SkinWise/
├── backend/        FastAPI API, auth, profiles, analysis, Alembic migrations
├── frontend/       Static HTML5/CSS3/vanilla JS app (no build step)
├── ml/             Data pipeline, training, evaluation, inference and artifacts
├── scripts/        Helper scripts (environment smoke test, product import, dev runner)
├── docs/           Project progress, audit and dataset rights manifest
├── .env.example    Environment template (copy to .env)
└── alembic.ini     Alembic config (script location relative to this file)
```

## Quick start (Windows PowerShell)

Run all commands from the repository root `D:\dev\SkinWise`.

```powershell
# 1. Activate the existing Python 3.11 virtual environment
.\.venv\Scripts\Activate.ps1

# 2. Create .env from the template if it does not exist, then review it
#    .env is git-ignored. Required local values:
#    DATABASE_URL=sqlite:///./skinwise.db
#    CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
#    COOKIE_SECURE=false
#    UPLOAD_DIR=uploads
#    ML_ARTIFACTS_DIR=ml/artifacts

# 3. Apply database migrations (creates/upgrades skinwise.db)
python -m alembic upgrade head

# 4. Start backend + frontend in two new windows
powershell -ExecutionPolicy Bypass -File .\scripts\run_dev.ps1
```

`scripts/run_dev.ps1` activates `.venv`, starts the backend with
`python -m uvicorn backend.app.main:app --reload --port 8000`, and starts the
frontend with `python -m http.server 5173` from `frontend/`. Open
<http://localhost:5173>.

### Manual start (equivalent)

```powershell
# Terminal 1 — backend from the repository root
.\.venv\Scripts\Activate.ps1
python -m uvicorn backend.app.main:app --reload --port 8000

# Terminal 2 — frontend from the repository root
.\.venv\Scripts\Activate.ps1
Set-Location frontend
python -m http.server 5173
```

The frontend API base URL is defined only in `frontend/js/config.js` (default
`http://localhost:8000`). If the backend is not running, or its `CORS_ORIGINS`
does not include the frontend origin, the UI now reports a network error naming
the API URL and checks to perform; HTTP failures show the status code returned
by the server.

## Model status

- **Dark-circle detector:** `ml/artifacts/detector_dark_circle.pt` is trained
  and loaded at startup. Real test metrics (small 33-image approximate test
  set): precision 0.854, recall 0.788, mAP50 0.812, mAP50-95 0.380.
- **Acne detector:** not trained (no vetted acne dataset); reports
  `unavailable` and never returns invented boxes.
- **SCIN classifier:** `ml/artifacts/model.pt` is weak (acne precision about
  0.37); it is kept in the collapsed experimental section of the analysis UI.
- Model artifacts are git-ignored. If a weight file is missing or corrupt, the
  server still starts and that model reports `unavailable`.

## Tests and tooling

```powershell
# Full test suite
.\.venv\Scripts\python.exe -m pytest backend\tests ml\tests -q

# Lint
.\.venv\Scripts\ruff.exe check backend

# Alembic state
.\.venv\Scripts\python.exe -m alembic current
```

## Documentation

- `AGENTS.md` — operating contract and rules
- `docs/PROJECT_PROGRESS.md` — current status, session log and blockers
- `docs/dataset_rights_manifest.md` — dataset rights and restrictions
- `frontend/README.md` — frontend usage and API contract
- `ml/MODEL_REPORT.md` — measured classifier/detector results and limitations
- `docs/REPO_AUDIT.md` — original repository audit (historical record; the old
  `C:\Users\...\OneDrive\...` paths in it describe where the audit was run)
