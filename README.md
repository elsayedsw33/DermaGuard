# DermaGuard

DermaGuard demonstrates a single clinic’s skin case review workflow with bundled synthetic images. It runs a binary classifier and conditionally runs a lesion-type classifier. The demo stores AI output and practice clinician decisions separately.

## Project status

The product requirements, agent instructions, and implementation backlog are in [PRD.md](PRD.md), [AGENTS.md](AGENTS.md), and [TASKS.md](TASKS.md). `PRD.md` preserves the longer-term product vision; `TASKS.md` is scoped to the faster demo build; [docs/long-term-roadmap.md](docs/long-term-roadmap.md) preserves the original detailed backlog.

The local demo supports Skin and single-slice Brain MRI inference. The Skin v2 profile runs the six-group classifier first and sends a malignant result to the existing follow-up models. The Brain MRI classifier accepts one JPEG or PNG slice. Full MRI studies are deferred. Model files and training notebooks stay local. [Skin model card](docs/models/skin.md) · [Brain MRI model card](docs/models/brain_mri.md)

After signing in, the demo opens an English or Arabic chooser for 16 medical specialties. Each specialty has its own case history, and the clinic patient directory brings visits from every specialty together. Legacy Designs links open the Skin workspace after sign-in. The [original project review](docs/project-review.md) documents the earlier design phase.

## Repository layout

- `backend/` — FastAPI service, ML modules, workers, and migrations
- `frontend/` — React + TypeScript application
- `docs/` — model cards, architecture decisions, and operations guides
- `scripts/` — local developer commands

## Development setup

Startup, demo sign-in, and shutdown are covered in the [one-page demo guide](docs/demo/run-guide.md).

Use PowerShell. Copy the local infrastructure defaults and start the development services:

```powershell
Copy-Item .env.example .env
docker compose up -d
docker compose ps
```

The storage service uses [Silo](https://github.com/pgsty/silo), a maintained MinIO fork with the same S3 API and `MINIO_*` settings. The [MinIO community repository](https://github.com/minio/minio) was archived in April 2026, so the compose file pins Silo instead of depending on an unavailable upstream image. The S3 endpoint remains `http://localhost:9000`; the storage console is at `http://localhost:9001`.

Configure `backend/.env` from `backend/.env.example`, set distinct passwords of at least 10 characters for `DEMO_CLINICIAN_PASSWORD` and `DEMO_STAFF_PASSWORD`, then initialize the schema and demo accounts:

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env
alembic upgrade head
python -m app.seed_demo
uvicorn app.main:app --reload --port 8000
```

The seed creates the clinic's clinician and staff accounts. The example environment also enables a clinic administrator and a second clinician. Use **Clinic administration** to assign doctors to specialties. The server requires an active specialty assignment before a doctor can accept, decline, or save an AI review. [Demo accounts and setup](docs/demo/run-guide.md)

Open **Pricing** to compare scan bundles in EGP or **Subscription** to preview a bundle and see the clinic's current demo access. [Billing preview](docs/billing-preview.md)

Open the [demo](http://127.0.0.1:5173/), sign in, and choose a specialty. Add a fictional patient by name, or select an existing patient in **New case**. The case stores the optional visit date and examining doctor, and appears under the patient's name in the specialty's history. Skin accepts synthetic JPEG, PNG, and WebP uploads or bundled samples. Brain MRI accepts a synthetic JPEG or PNG slice when enabled. Images are sanitized and stored privately. Paid demo access queues predictions for clinician review.

Run the prediction worker in another PowerShell window. Put the local model files in `MODELS_DIR`, which points to the repository root in the example configuration. Set `DEMO_PREDICTION_PROFILE=disease_first` for Skin v2 and `DEMO_MRI_ENABLED=true` for Brain MRI in `backend/.env` before starting the API and worker. [Demo run guide](docs/demo/run-guide.md)

```powershell
Set-Location backend
.\.venv\Scripts\Activate.ps1
pip install -r requirements-ml.txt
python -m app.workers.predictions
```

The development worker consumes the persisted queue for the seeded clinic and loads the pinned model artifacts once per process. Use `--once` to process at most one queued case.

Follow the remaining environment setup in [AGENTS.md](AGENTS.md). Once the backend and frontend manifests are present, run all configured checks from the repository root with:

```powershell
.\scripts\check.ps1
```

The script runs checks for components that have been scaffolded and reports components that are not ready yet. Never place `.env` files, patient data, or model binaries in commits.

To run the frontend, use PowerShell from the repository root. The clinic workspace uses the loopback API on port 8000 through Vite’s `/api/v1` proxy.

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open the [demo](http://127.0.0.1:5173/) to sign in, choose a specialty, and save a synthetic case.

### End-to-end demo test

Run the browser suite against a dedicated local demo database and object bucket. The suite leaves synthetic patients, visits, and images in that instance. With its frontend, API, storage, and prediction worker running, run from `frontend`:

```powershell
npx playwright install chromium
npm run test:e2e
```

The tests add a synthetic Skin case, wait for the local models, and verify that the clinician review and the original model output persist after signing in again. They also save a named Dental patient and visit, then verify that Brain cannot access the Dental case. The tests default to `http://127.0.0.1:5173` and the example clinician credentials. Set `DEMO_E2E_URL` to use a different loopback port and set `DEMO_CLINICIAN_EMAIL` and `DEMO_CLINICIAN_PASSWORD` if you seeded a different local login. If using an installed Chrome or Edge browser, set `DEMO_E2E_CHANNEL` to `chrome` or `msedge`.

The browser tests verify that Skin v2's six-group result appears on the open case page. [Demo run guide](docs/demo/run-guide.md)

## Patient data in error logs

Use fictional records and synthetic images in the demo. When an API request fails unexpectedly, the application logs the request ID and exception type. Uvicorn's exception records omit the exception message and traceback, which can contain clinical data. Use the `X-Request-ID` response header to find the corresponding application log entry.

## Contribution workflow

Use Conventional Commit messages such as `feat: add patient search` or `fix: reject malformed uploads`. See [CONTRIBUTING.md](CONTRIBUTING.md) for local hooks and checks.
