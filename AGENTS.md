# AGENTS.md — SkinWise Project Rules

This file is the operating contract for every coding agent working on SkinWise. Read it before changing anything. The full specification is `docs/SKINWISE_MASTER_PROMPT.md`; if this file and the master prompt disagree, the master prompt wins. Record any deviation in `docs/PROJECT_PROGRESS.md`.

---

## 1. What SkinWise is

SkinWise is a consumer-facing AI skincare **information** tool. It analyses visible skin concerns from a user-uploaded facial photograph and offers non-medical product guidance.

It is **not** a medical device and must never:

- diagnose a skin disease,
- replace a dermatologist,
- claim clinically validated treatment,
- imply that a cosmetic product treats a medical condition.

Every user-facing surface that shows analysis results must carry a clear limitation notice.

---

## 2. Current repository state (2026-12-20)

> **The workspace is empty.** There is no existing code, test suite, notebook, rights manifest, or Git history. Commit `9870c61` and the reported 23 passing tests are **not present** and could not be verified.

Before starting any milestone, read `docs/REPO_AUDIT.md`. Do not assume prior work exists. Do not invent it.

The project is blocked on recovering the original repository or on an explicit decision to rebuild. See `docs/PROJECT_PROGRESS.md` → Blockers.

---

## 3. Technology stack (do not silently change)

| Layer | Required technology |
|-------|---------------------|
| Frontend | HTML5, CSS3, vanilla JavaScript, Fetch API; responsive. **No React/Angular/Vue.** |
| Backend | Python 3.11+, FastAPI, Pydantic, SQLAlchemy, Alembic, Uvicorn |
| Database | PostgreSQL |
| ML | NumPy, Pandas, Matplotlib, Seaborn, scikit-learn, PyTorch, Torchvision, OpenCV, Ultralytics YOLO, Pillow |
| Tooling | Git, Docker, Docker Compose, environment variables |
| Hosting | Free/low-cost tiers; static frontend, Python API, managed PostgreSQL, private object storage |

If a genuine limitation forces a change, document the reason, the alternative, and the cost in `docs/PROJECT_PROGRESS.md` **before** implementing it.

---

## 4. Non-negotiable rules

### Implementation

1. Actually implement the work. Do not stop at suggestions, roadmaps, or pseudocode.
2. Inspect existing code before editing it. Never overwrite working code without understanding its purpose.
3. Do not create duplicate modules or parallel implementations of the same concern.
4. Do not add unnecessary frameworks, services, or complexity.
5. Use type hints where practical and meaningful error messages.
6. Keep ML code modular and independent of any single model architecture.
7. Keep classification and object detection separate.
8. Every button, form, and API call must work. No placeholder controls, no fake loading states, no simulated results.

### Honesty

9. Never fabricate datasets, annotations, predictions, metrics, accuracy, product data, prices, links, or deployment success.
10. Never claim a model is accurate without measured evidence from a real evaluation.
11. Never claim tests pass without running them and showing the real output.
12. Never claim a feature is complete when it is partial. Record incomplete work and blockers honestly.
13. If a model or checkpoint is unavailable, return an explicit "model unavailable" state. Do not substitute random or hardcoded predictions.

### Data and licensing

14. Never ignore dataset licensing or terms of use.
15. Do not download or train on restricted facial images.
16. Do not assume public downloadability implies permission for public demonstration.
17. Never use SCIN case-level labels as lesion bounding boxes.
18. Never train a detector on fabricated boxes. If no permitted detection dataset exists, keep the pipeline ready and mark it **untrained**.
19. Never claim participant-independent evaluation when participant IDs are unavailable. SCIN's reviewed schema does not expose them; document this limitation.
20. Record every dataset's source, licence, provenance, attribution, restrictions, and download procedure in the rights manifest before use.

### Splitting and evaluation

21. Keep all images from the same case/group in exactly one split.
22. Reject groups with inconsistent labels when the task requires one label per group; reject or explicitly handle missing group IDs.
23. Use deterministic random seeds.
24. Never use test data for checkpoint selection. Select on validation macro-F1 (where appropriate) and evaluate the selected checkpoint on test **once**.
25. Report the correct evaluation unit. For SCIN, aggregate per case before primary case-level metrics; never mix image-level and case-level numbers.

### Security and privacy

26. Treat facial photographs as sensitive personal data.
27. Never commit secrets, passwords, API keys, `.env` files, raw datasets, uploads, or private model artefacts.
28. Store uploads privately with randomised object keys; never expose permanent public URLs.
29. Enforce ownership checks on every analysis, image, report, and routine.
30. Hash passwords with Argon2id or bcrypt. Do not store auth tokens in `localStorage`; use secure HttpOnly cookies and CSRF protection where cookie auth is used.
31. Validate file type, size, and image content before processing. Rate-limit uploads.
32. Provide real deletion for images, analyses, and accounts.
33. Do not train on user-uploaded images without separate, explicit, informed consent.
34. Use safe error messages; log without exposing image content or secrets.

### Process

35. Work milestone by milestone. Do not start the next milestone before the current one's exit criteria are met and documented.
36. Preserve existing tests. Add tests for important functionality, including failure paths.
37. Run the full test suite after every major change and report the real result.
38. Keep dependencies documented and pinned.
39. Use meaningful Git commit messages. Do not push or publish sensitive information.
40. Update `docs/PROJECT_PROGRESS.md` at the end of every session.
41. Explain important ML and engineering decisions in plain English; the project owner is learning.

---

## 5. Definition of done

A task is done only when all of the following are true:

- The implementation exists and is wired into the application (not just written).
- It was executed successfully, and the real output/result was observed.
- Relevant tests were added or updated and the suite was run.
- Errors and edge cases (invalid input, missing checkpoint, unauthorized access) are handled.
- Documentation and `docs/PROJECT_PROGRESS.md` are updated.
- No secrets, datasets, or private artefacts are staged.
- Any limitation is stated explicitly.

If a task cannot be completed because an external dependency is unavailable, implement everything that does not depend on it, record the blocker, and continue with non-blocked work. Do not halt the whole project for one blocked component.

---

## 6. Repository conventions (target layout)

```text
SkinWise/
├── AGENTS.md
├── README.md
├── .gitignore
├── .env.example
├── docker-compose.yml
├── docs/
│   ├── SKINWISE_MASTER_PROMPT.md
│   ├── REPO_AUDIT.md
│   ├── PROJECT_PROGRESS.md
│   └── dataset_rights_manifest.md
├── ml/
│   ├── src/{data,preprocessing,training,evaluation,inference}/
│   ├── configs/
│   ├── artifacts/          # git-ignored
│   ├── datasets/           # git-ignored
│   ├── notebooks/          # 01–07
│   └── tests/
├── backend/
│   ├── app/{core,models,schemas,routers,services,repositories,ml}/
│   ├── migrations/
│   ├── tests/
│   └── requirements.txt
└── frontend/
    ├── index.html
    ├── css/
    ├── js/
    └── assets/
```

Adapt to the recovered repository rather than duplicating modules. Do not create empty scaffolding just to match this tree.

---

## 7. Commands

```powershell
# Environment (recommended, not yet created)
uv venv --python 3.11
.\.venv\Scripts\Activate.ps1
uv pip install -r requirements.txt

# Tests
python -m pytest -v

# Backend (once it exists)
uvicorn app.main:app --reload

# Frontend (once it exists)
python -m http.server 5500 --directory frontend

# Docker (once compose exists)
docker compose up --build
```

Never commit `.venv/`, `.pytest_cache/`, `__pycache__/`, `.ipynb_checkpoints/`, datasets, uploads, model weights, or `.env`.

---

## 8. Milestone gates

1. Repository audit and environment — **audit complete; blocked on missing codebase**
2. Dataset verification — requires a documented rights manifest
3. ML data pipeline — requires deterministic grouped splits and tests
4. Classification experiments — requires a permitted labelled dataset
5. Detection experiments — requires a permitted bounding-box dataset
6. Inference integration — requires a selected checkpoint
7. FastAPI backend — requires the inference interface and schema
8. Frontend — requires the API contract
9. Integration — requires backend + frontend + ML
10. Deployment — requires a working local stack and hosting research
11. Final quality review — requires all prior gates

Do not skip a gate. Do not mark a gate complete without evidence.
