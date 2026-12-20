# SkinWise — Project Progress

**Last updated:** 2026-12-20
**Current phase:** Milestone 1 — Repository audit and environment verification
**Repository state:** Empty workspace; Git repository initialized for this documentation commit only

> This file is the single source of truth for project status. Update it at the end of every working session. Do not mark a milestone complete unless its exit criteria were executed and observed.

---

## Milestone checklist

| # | Milestone | Status | Evidence / notes |
|---|-----------|--------|------------------|
| 1 | Repository audit and environment | 🟡 **Complete as an audit; blocked on missing codebase** | Audit performed, environment verified, tests executed (0 collected). Expected repo and `9870c61` absent. See `docs/REPO_AUDIT.md`. |
| 2 | Dataset verification | ⬜ Not started — **blocked** | No rights manifest exists; repository must be recovered or rebuilt first. No datasets downloaded. |
| 3 | ML data pipeline | ⬜ Not started | Depends on Milestone 2 decisions. |
| 4 | Classification experiments | ⬜ Not started | Depends on a legally usable labelled dataset. |
| 5 | Detection experiments | ⬜ Not started | Depends on a legally usable bounding-box dataset; `ultralytics` not installed. |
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

---

## Decisions made

1. **Report the workspace as empty rather than reconstructing history.** No code, tests, metrics, or notebook outputs were invented. The audit reflects only observed evidence.
2. **Do not create project scaffolding in this session.** The session rules permit only the four documentation files. Creating an `ml/` skeleton now would pre-empt Milestone 2 design decisions and could conflict with recovered code.
3. **Do not install packages.** No verification step required installation; `ultralytics` is deliberately deferred until a permitted detection dataset is confirmed.
4. **Initialize Git solely to record the audit commit.** The brief's step 8 requires a commit, but no repository existed. Only the four documentation files are staged. No remote is configured and nothing is pushed.
5. **Recommend Python 3.11 via `uv` for the project environment** (not the global 3.13.2), because the master prompt specifies Python 3.11+ and the existing global environment is unpinned. This is a recommendation, not yet actioned.
6. **Treat `opencv-python-headless` as a candidate** for server-side/ML use, while noting the master prompt names `opencv-python`. Confirm before pinning dependencies.
7. **Plan for CPU-only training.** No CUDA device is present; training size and location must be chosen accordingly.

---

## Blockers

| # | Blocker | Impact | Resolution needed |
|---|---------|--------|-------------------|
| B1 | Existing repository and commit `9870c61` are absent | Cannot preserve, extend, or verify prior work; Milestone 2 cannot build on it | Recover the repo/archive/remote, or approve a rebuild |
| B2 | No test suite present | "23 tests pass" is unverified; regression safety is absent | Restore tests with the repo, or write them during rebuild |
| B3 | No dataset rights manifest | Cannot confirm any dataset is legal for public demo use | Recover manifest or perform Milestone 2 rights research |
| B4 | No bounding-box dataset confirmed | Detection experiment cannot start | Milestone 2 research; keep detector untrained until resolved |
| B5 | No GPU/CUDA | Training and inference will be CPU-only | Size experiments for CPU; benchmark; consider free GPU notebooks if licences permit |
| B6 | No project virtual environment | Dependency drift and reproducibility risk | Create a pinned Python 3.11 environment in Milestone 2 |

---

## Open questions

1. **Where is the existing repository?** Is it on another machine, a private GitHub remote, a backup, or an archive? If a remote exists, its URL is needed (do not commit credentials).
2. **If it cannot be recovered, is a rebuild approved?** A rebuild changes the plan from "extend existing pipeline" to "recreate pipeline", and should be an explicit decision.
3. **Which interpreter should be canonical: 3.11.15 via `uv`, or install 3.11.17?** The brief says 3.11.17; `uv` can provision a specific patch version if required.
4. **`opencv-python` vs `opencv-python-headless`:** the brief names the former, but the latter is better for a headless backend. Confirm the choice before pinning.
5. **Where will PostgreSQL run?** Docker is installed but `psql` and a PostgreSQL service are not. Docker Compose is the likely route.
6. **Is there an existing dataset download or rights correspondence** that should be preserved when the repo is recovered?

---

## Next actions (proposed Milestone 2 sequence)

> Do not start until B1 is resolved and the user confirms.

1. **Recover the repository** and re-run `git log --oneline -20` and `pytest -v`. Confirm `9870c61` and 23 passed.
2. If recovered, **re-audit the actual code**: read the rights manifest, auditor, ingestion, splitting, YOLO runner, and consent docs; replace the "absent" rows in `docs/REPO_AUDIT.md` with real findings.
3. **Create the pinned Python 3.11 environment** (`uv venv --python 3.11`) and a `requirements.txt` with exact versions; verify imports.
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
