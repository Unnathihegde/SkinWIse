# SkinWise

SkinWise is a  skincare web application built as a student portfolio project. Users register, record a self-reported skin profile, upload a facial photo for quality checks and possible region detection, and browse verified product recommendations and routines. **Cosmetic information only, not a medical diagnosis** — it never diagnoses, treats, or replaces a dermatologist.

## What it does

- **Authentication & profile:** Email/password registration and login, self-reported skin profile (skin type, concerns, ingredient exclusions, preferred categories, budget), and full account/data deletion.
- **Photo upload & quality checks:** Validates file type, size, and decoded image dimensions, strips EXIF metadata, stores uploads privately, and reports OpenCV brightness/blur warnings.
- **Detection & experimental classifier:** Runs a trained YOLOv8n dark-circle detector (returns `"unavailable"` for the untrained acne detector with no fake boxes) and keeps the weak SCIN classifier in a collapsed experimental section.
- **Product recommendations & routines:** Matches 38 verified products across 10 brands using self-reported profile concerns, page-ticked concerns, and detector findings (never the classifier), with ingredient-exclude, brand, and category filters plus saved AM/PM routines.

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | HTML5, CSS3, vanilla JavaScript (ES modules), Fetch API |
| Backend | Python 3.11, FastAPI, Pydantic, SQLAlchemy 2, Alembic, Uvicorn |
| Database | SQLite (local dev/tests), PostgreSQL via `DATABASE_URL` |
| ML | PyTorch (CPU), torchvision, OpenCV (`opencv-python-headless`), Ultralytics YOLOv8n, scikit-learn, Pillow |
| Auth & Security | Argon2id, PyJWT (`HttpOnly` cookies), SHA-256 rotating refresh tokens, CSRF double-submit |

## Architecture

```mermaid
flowchart LR
  B["Browser"] --> F["Static Frontend (python -m http.server 5173)"]
  F -->|"Fetch + Cookies + X-CSRF-Token"| A["FastAPI Backend (:8000)"]
  A --> DB["SQLite (dev) / PostgreSQL"]
  A --> S["Private Upload Storage (uploads/)"]
  A --> ML["ML Inference Service"]
  ML --> D1["YOLOv8n Dark-Circle Detector (trained)"]
  ML --> D2["YOLOv8n Acne Detector (unavailable)"]
  ML --> C["MobileNetV2 SCIN Classifier (experimental)"]
```

```mermaid
sequenceDiagram
  participant U as Browser
  participant API as FastAPI
  participant Q as OpenCV Quality Check
  participant ML as Detector + Classifier
  participant FS as Private Storage + DB
  U->>API: POST /api/v1/analysis (cookie + X-CSRF-Token + image)
  API->>API: Verify auth, CSRF, rate limit, file type/size
  API->>Q: Decode image, strip EXIF, check brightness/blur
  API->>ML: Run dark-circle detector, acne detector (unavailable), SCIN classifier
  API->>FS: Save EXIF-stripped JPEG + SkinAnalysis + DetectedConcern rows
  API-->>U: 201 JSON (quality warnings, detector boxes, experimental classifier, notice)
```

## Machine learning

| Model | Status | Evaluation unit / split | Key metrics (real test output) | Source file |
|---|---|---|---|---|
| `detector_dark_circle` (YOLOv8n) | Trained (Colab T4) | 33 test images, 52 boxes | Precision `0.854`, Recall `0.788`, F1 `0.820`, mAP50 `0.812`, mAP50-95 `0.380` | `ml/artifacts/detectors.json` |
| `detector_acne` (YOLOv8n) | Not trained | — | Reports `"unavailable"`; never draws fake boxes | `ml/artifacts/detectors.json` |
| SCIN classifier (MobileNetV2) | Experimental (collapsed in UI) | 225 test cases (28 `acne_related`, 197 `other`) | Case macro-F1 `0.6882`, acne precision `0.3684`, acne recall `0.7500`, acne F1 `0.4941` | `ml/artifacts/metrics.json` |

- The dark-circle test set is tiny (**33 images / 52 boxes**), so metrics are approximate.
- The SCIN classifier is weak and experimental; it is collapsed in the UI and never used for product recommendations.
- The acne detector is **not trained** because configured Roboflow acne sources were rejected as ACNE04-derived.
- The SCIN split is **case-level** (`case_id`), **not** participant-independent (the reviewed SCIN schema does not expose participant IDs).

## Datasets and licences

| Dataset | Source | Licence | How used | Attribution / caveats |
|---|---|---|---|---|
| SCIN (1,500-case subset) | [google-research-datasets/scin](https://github.com/google-research-datasets/scin) | SCIN Data Use License | Coarse `acne_related` vs `other` classifier training | "Contains information from the SCIN dataset (Google LLC), used under the SCIN Data Use License; images resized and labels regrouped by SkinWise." |
| DarkCircle (`kartik-weather/darkcircle-c2czb`) | [Roboflow Universe](https://universe.roboflow.com/kartik-weather/darkcircle-c2czb) | CC BY 4.0 (community-assigned) | Dark-circle detector training (demo/portfolio only) | Original photo provenance unverified; attribution required (`kartik weather, Roboflow Universe, CC BY 4.0`). |
| Dark Circles (`skin-condition-detection/dark-circles-19mqw`) | [Roboflow Universe](https://universe.roboflow.com/skin-condition-detection/dark-circles-19mqw) | CC BY 4.0 (community-assigned) | Dark-circle detector training (demo/portfolio only) | Original photo provenance unverified; attribution required (`skin condition detection, Roboflow Universe, CC BY 4.0`). |

Full licence evidence and rejected sources are documented in [ml/DATASET_RIGHTS.md](ml/DATASET_RIGHTS.md).

## Product catalogue

- Products in [data/products.csv](data/products.csv) are added only after reading official brand pages; rows missing a full ingredient list or official product URL are skipped.
- Current catalogue: **38 verified products across 10 brands** (Minimalist: 5, Hyphen: 4, Cetaphil: 4, The Derma Co: 4, Dot & Key: 4, Plum: 4, Deconstruct: 4, Dr. Sheth's: 3, Foxtale: 3, Re'equil: 3).
\- Prices listed on official brand websites are recorded along with a `price_checked_at` timestamp, which is displayed in the UI as **"Price checked on [date]."** If a brand's website does not provide pricing information (e.g., Cetaphil India), the `price` field remains empty, and the UI displays **"Price not shown on the official site."**oooooooooooooooooooooooo
- Import into the database with: `python scripts/import_products.py --csv data/products.csv`.

## Setup on Windows (PowerShell)

```powershell
uv venv --python 3.11 .venv
.\.venv\Scripts\Activate.ps1
uv pip install -r requirements-ml.txt -r requirements-backend.txt -r requirements-dev.txt `
  --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match
uv pip uninstall opencv-python
uv pip install --reinstall opencv-python-headless==5.1.0.95
Copy-Item .env.example .env
alembic upgrade head
```

`ultralytics` declares `opencv-python` as a dependency, so uninstalling `opencv-python` and reinstalling `opencv-python-headless==5.1.0.95` keeps a single headless `cv2` build.

## Run

Start the backend and frontend in two PowerShell windows (with `.venv` activated):

```powershell
# Terminal 1 — FastAPI backend (http://localhost:8000)
uvicorn backend.app.main:app --reload --port 8000

# Terminal 2 — Static frontend (http://localhost:5173)
cd frontend
python -m http.server 5173
```

Open `http://localhost:5173` (use `localhost`, not `127.0.0.1`). For local HTTP, `.env` must set `CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173` and `COOKIE_SECURE=false`. See [frontend/README.md](frontend/README.md) for frontend details.

## Train detectors in Google Colab

1. Create a clean repo archive: `git archive -o skinwise-colab.zip HEAD`.
2. Upload and unzip it in Colab at `/content/SkinWise`, and switch runtime to **T4 GPU**.
3. Open Colab **Secrets** and add `ROBOFLOW_API_KEY` (enable notebook access).
4. Paste and run [ml/colab/train_detectors.py](ml/colab/train_detectors.py) in a single cell.
5. Download the generated `detectors.zip` and unzip its weights (`detector_dark_circle.pt`) and `detectors.json` into `ml/artifacts/`.

## Tests

```powershell
pytest -q
```

Latest observed full-suite result: **153 passed in 40.14s**.

## API overview

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Health check |
| `GET` | `/api/v1/auth/csrf` | Issue CSRF double-submit cookie |
| `POST` | `/api/v1/auth/register` | Register account |
| `POST` | `/api/v1/auth/login` | Log in and set `HttpOnly` cookies |
| `POST` | `/api/v1/auth/refresh` | Rotate refresh token |
| `POST` | `/api/v1/auth/logout` | Revoke refresh token and clear cookies |
| `GET` | `/api/v1/auth/me` | Current authenticated user |
| `DELETE` | `/api/v1/users/me` | Delete account and all user data |
| `GET`, `PUT` | `/api/v1/profile` | Read or update self-reported skin profile |
| `POST`, `GET` | `/api/v1/analysis` | Upload photo for analysis or list analyses |
| `GET`, `DELETE` | `/api/v1/analysis/{analysis_id}` | Read or delete a single analysis |
| `GET` | `/api/v1/analysis/{analysis_id}/image` | Fetch private analysis image (owner only) |
| `GET`, `POST` | `/api/v1/products` | List catalogue or create product (admin only) |
| `GET` | `/api/v1/recommendations` | Generate recommendations (`concerns`, `exclude`, `brand`, `category`) |
| `GET`, `POST` | `/api/v1/routines` | List or create routines |
| `GET`, `PUT`, `PATCH`, `DELETE` | `/api/v1/routines/{routine_id}` | Read, update, or delete a routine |

## Security and privacy

- **Implemented:** Argon2id password hashing, `HttpOnly` `SameSite=Lax` JWT access cookies, SHA-256 hashed rotating refresh tokens with reuse revocation, CSRF double-submit (`X-CSRF-Token`), EXIF stripping on upload, private image storage with owner-only `404` checks, full account/image/analysis deletion, and per-process in-memory rate limiting.
- **Not implemented:** Password-reset email workflow, shared Redis rate limiting for multi-worker production, and live cloud deployment.

## Limitations and roadmap

- **Limitations:** Acne detector is untrained; dark-circle detector was evaluated on only 33 test images; SCIN classifier is weak (`0.37` acne precision) and not participant-independent; several candidate brands (CeraVe India, La Roche-Posay India, Neutrogena India, Sebamed India) lacked verifiable prices/ingredients on their official India pages and were omitted.
- **Roadmap:** Obtain a vetted non-ACNE04 acne bounding-box dataset, display timestamps in browser local timezone, add password-reset flow, add Docker/Compose deployment, and migrate rate limiting to Redis.

## Credits and licences

- **SCIN Dataset:** Google LLC, SCIN Data Use License ([github.com/google-research-datasets/scin](https://github.com/google-research-datasets/scin)).
- **Roboflow Dark-Circle Datasets:** [kartik-weather/darkcircle-c2czb](https://universe.roboflow.com/kartik-weather/darkcircle-c2czb) and [skin-condition-detection/dark-circles-19mqw](https://universe.roboflow.com/skin-condition-detection/dark-circles-19mqw) (CC BY 4.0).
- **Ultralytics YOLOv8:** Used under AGPL-3.0 (note that AGPL-3.0 applies to the Ultralytics library).
