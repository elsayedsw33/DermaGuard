# AGENTS.md — Instructions for AI Coding Agents (DermaGuard)

Read this file **and `PRD.md`** before writing code. Pick work from `TASKS.md`, one task at a time.

## 1. Project Summary

DermaGuard is a multi-tenant SaaS: clinics/hospitals upload medical images (skin photos and brain MRI at launch, more specialties later), the matching deep-learning model returns a diagnosis suggestion, results are stored per hospital, and subscription billing uses a **local Egyptian payment gateway (Paymob first, behind a `PaymentProvider` interface)**.
Stack: **FastAPI + PostgreSQL + Redis/Celery + S3-compatible storage** (backend) and **React + TypeScript + Vite** (frontend). Launch modules: **Skin** and **Brain MRI**. The platform is **multi-specialty by design** — every specialty is a plug-in *Diagnostic Module* (see §7.1).

This is **medical-adjacent software handling sensitive health data**. Security, privacy, and correctness beat speed.

## 2. Development Environment (Windows + VS Code)

Use **PowerShell** commands. Do not give bash-only commands.

```powershell
# Infrastructure (Postgres, Redis, MinIO, Mailpit)
docker compose up -d

# Backend
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env
alembic upgrade head
uvicorn app.main:app --reload --port 8000

# Worker (separate terminal; on Windows use the solo pool)
celery -A app.workers.celery_app worker --loglevel=info --pool=solo

# Frontend
cd frontend
npm install
copy .env.example .env
npm run dev          # http://localhost:5173

# Payment callbacks: either use the built-in mock provider (BILLING_PROVIDER=mock in .env)
# or expose the backend with a tunnel and set it as the callback URL in the Paymob sandbox portal
ngrok http 8000

# Tests and checks
cd backend;  pytest -q;  ruff check .;  ruff format --check .;  mypy app
cd frontend; npm run test; npm run lint; npm run typecheck
```

## 3. Repository Layout

```
dermaguard/
├── PRD.md  AGENTS.md  TASKS.md
├── docker-compose.yml
├── backend/
│   ├── app/
│   │   ├── main.py                # app factory, middleware, routers
│   │   ├── core/                  # config, security, logging, errors, rate-limit
│   │   ├── db/                    # session, base, RLS helpers
│   │   ├── models/                # SQLAlchemy models (one file per entity)
│   │   ├── schemas/               # Pydantic request/response models
│   │   ├── api/v1/                # routers: auth, users, patients, cases, images,
│   │   │                          #   predictions, reviews, reports, billing, audit, admin
│   │   ├── services/              # business logic (no HTTP here)
│   │   ├── repositories/          # tenant-scoped data access
│   │   ├── billing/               # PaymentProvider interface + paymob_provider.py, mock_provider.py, renewals.py
│   │   ├── storage/               # S3 client, signed URLs
│   │   ├── ml/                    # module framework (see §7.1)
│   │   │   ├── base.py  registry.py  gradcam.py  adapters/
│   │   │   └── modules/
│   │   │       ├── skin/          # manifest.yaml schema.json preprocess.py predictor.py report.py tests/
│   │   │       └── brain_mri/     # same files + dicom.py
│   │   ├── workers/               # celery_app, tasks (inference, email, cleanup)
│   │   └── reports/               # PDF builder (EN/AR)
│   ├── migrations/                # alembic
│   └── tests/                     # unit/, integration/, security/
├── frontend/
│   └── src/
│       ├── api/                   # generated client + axios instance
│       ├── components/            # ui/ (shadcn), layout/, shared/
│       ├── features/              # auth, patients, cases, billing, dashboard, admin
│       ├── hooks/  lib/  i18n/    # en.json, ar.json
│       ├── routes/                # route config + guards
│       └── pages/
└── docs/                          # model card, runbooks, ADRs
```

## 4. Agent Roles

When working, act as one role per task and stay inside its boundaries.

| Agent | Owns | Must not |
|---|---|---|
| **Backend Agent** | `backend/app` except `ml/` | Put business logic in routers; bypass the repository layer |
| **Frontend Agent** | `frontend/` | Call gateway secret APIs; store tokens in localStorage |
| **ML Agent** | `backend/app/ml/`, training notebooks, model card | Change API contracts without Backend Agent review |
| **Billing Agent** | `backend/app/billing/`, `/billing` pages | Trust the client for plan/quota; skip webhook verification |
| **Security/QA Agent** | tests, `tests/security`, CI | Weaken a check to make a test pass |
| **DevOps Agent** | Docker, CI/CD, deploy configs | Commit secrets or real keys |

If a task crosses roles, finish the contract first (OpenAPI schema / Pydantic model), then each side.

## 5. Coding Standards

### Backend
- Python 3.11+, full **type hints**, Pydantic v2 for all I/O. `ruff` + `mypy --strict` must pass.
- Layering: `router → service → repository`. Routers only parse input, call a service, return a schema.
- **Async** endpoints; CPU-heavy work (inference, PDF, image processing) goes to Celery or a threadpool, never blocks the event loop.
- Every DB query on tenant data goes through a **tenant-scoped repository** that requires `org_id`. Never write a raw query without `org_id`.
- Migrations only through Alembic. Never edit an applied migration; add a new one.
- Errors: raise domain exceptions → mapped to RFC 7807 responses. Never leak stack traces or internal IDs.
- Config via `pydantic-settings`; no hard-coded URLs, keys, or thresholds.
- Use UUIDs for IDs; UTC for all timestamps.

### Frontend
- TypeScript `strict`. No `any` without a comment explaining why.
- Server state with **TanStack Query**; forms with react-hook-form + zod.
- All user-visible strings go through **i18next** (EN + AR). No hard-coded text. Use logical CSS (`ms-`, `me-`, `ps-`, `pe-`) so RTL works.
- Role-based guards on routes **and** hide UI actions the role cannot use (backend still enforces).
- Components small, accessible (labels, focus states, ARIA), keyboard-friendly.
- Access token in memory only; refresh token is an httpOnly cookie handled by the backend.

### General
- Conventional Commits (`feat:`, `fix:`, `chore:` …), small PRs, one task ID per PR.
- No dead code, no commented-out blocks, no TODOs without a task ID.

## 6. Security and Privacy Rules (non-negotiable)

1. **Tenant isolation:** every tenant table has `org_id`; every query filters by it; PostgreSQL RLS is enabled. Every new endpoint needs a test proving org A cannot read/write org B.
2. **Authorization:** check role **and** ownership on every endpoint. Default deny.
3. **No PHI in logs, URLs, error messages, analytics, or Sentry events.** Log IDs only. Scrub request bodies.
4. **Files:** validate by magic bytes, decode with Pillow, enforce size/dimension limits, strip EXIF, rename to random keys, store in private bucket, serve via signed URLs (≤ 60 s). Never serve user files from the app's static path.
5. **Secrets:** only from environment. Never commit `.env`, keys, or model files with embedded data. Use the gateway's **sandbox credentials** in dev.
6. **Passwords:** Argon2id. Tokens (reset/invite/refresh) stored **hashed**. Rate-limit auth endpoints. Lockout after repeated failures.
7. **Payments:** never touch card data (hosted or embedded gateway form only). Always verify the callback **HMAC** (constant-time compare) and confirm with the gateway's transaction inquiry before granting access. Make callback handlers **idempotent** (`payment_events`). Card tokens are encrypted at rest and **never** sent to the frontend, returned by an API, or logged. The callback — not the browser redirect — is the source of truth for payment state. Renewal charges use an idempotency key per invoice so a retry can never double-charge.
8. **Quota/entitlement** is enforced server-side, inside a transaction with row locking.
9. **Audit** every read/write of patient data and every admin action.
10. **Dependencies:** pin versions; run `pip-audit` and `npm audit` in CI.
11. **SQL:** only SQLAlchemy parameterized queries. No string-built SQL.
12. **CORS:** explicit origins only. **CSRF:** SameSite=Strict cookie + custom header for refresh/logout.
13. **DICOM / medical files:** de-identify DICOM tags before storing or processing derived data; never log DICOM headers; limit study size; treat zips as hostile (zip bombs, path traversal, nested archives); use direct-to-storage uploads with short-lived presigned URLs for large studies.

## 7. ML Rules

- Every specialty is a **module** under `backend/app/ml/modules/<code>/` (§7.1). Predictors implement `BasePredictor.predict(input, metadata) -> PredictionResult`. Core code never branches on a module name — it reads the manifest.
- Load the model **once per worker** at startup; verify its SHA-256 against `model_versions`.
- Preprocessing at inference must be **identical** to training (same size, scaling, color order). Put it in one shared module and unit-test it against a saved reference.
- Always store `model_version`, class probabilities, and heatmap key with each prediction.
- Apply the uncertainty threshold and high-risk alert logic from each module's manifest (PRD §5.5) — one shared, config-driven function with tests per module.
- Never present output as a definitive diagnosis. Result text must say “AI suggestion — requires clinician confirmation.”
- Do not retrain or replace the active model from application code; model activation is a Super Admin action.
- Training happens in notebooks/scripts outside the API; only exported artifacts + the model card enter the repo/storage.

## 7.1 Adding or Changing a Diagnostic Module

Launch modules: `skin` (photo) and `brain_mri` (DICOM/NIfTI). New specialties follow this checklist **without editing core code**:

1. Create `backend/app/ml/modules/<code>/` with `manifest.yaml`, `schema.json`, `preprocess.py`, `predictor.py`, `report.py`, `tests/`.
2. The manifest defines: names (EN/AR), input type + limits, class list with EN/AR names and risk levels, uncertainty threshold, high-risk classes + alert threshold, model path + SHA-256, viewer type, report template, queue name.
3. Case metadata form = JSON Schema in `schema.json`. The frontend renders it; the backend validates it. Do not hand-code module forms in React.
4. Add a migration/seed inserting the row into `modules` (status `draft`) and, if sold separately, the billing price/plan mapping.
5. Pass the **module contract suite** (`tests/ml/test_module_contract.py`): manifest valid, preprocessing matches a golden sample, probabilities valid and sum to 1, thresholds applied, wrong input rejected, failures don't consume quota.
6. Provide `docs/models/<code>.md` (model card) with metrics and limitations. No model goes live without it.
7. Enable for pilot orgs only (`org_modules`), then globally after sign-off.
8. If a new **input type** is needed (ECG signal, whole-slide image…), add an adapter in `backend/app/ml/adapters/`; never special-case it in the cases API.

Brain MRI specifics: de-identify DICOM before persisting, run on the GPU queue, enforce study-size limits, never log headers.

## 8. Testing Requirements

| Layer | Tooling | Minimum |
|---|---|---|
| Backend unit | pytest | Services, ML decision logic, quota logic |
| Backend integration | pytest + httpx + testcontainers (Postgres/Redis) | Every endpoint: success, validation error, 401, 403, cross-tenant 404 |
| Module contract | pytest | Every module passes the shared contract suite (§7.1) |
| Billing | MockProvider + gateway sandbox + recorded callback fixtures | Success, failure, duplicate callback, bad HMAC, renewal retries, concurrent renewal workers (no double charge), refund |
| Security | pytest | Tenant isolation, file upload abuse (fake extension, huge file, polyglot), rate limit |
| Frontend unit | Vitest + RTL | Forms, guards, result screen, billing states |
| E2E | Playwright | Register → subscribe (test card) → add patient → upload → result → review → PDF |
| Coverage | | Backend ≥ 80%, critical paths (auth, billing, tenancy) ≥ 95% |

Use the gateway's **sandbox test cards** (from the Paymob developer docs: one that succeeds, one that is declined) and the `MockProvider` for billing tests. Never use real cards.

## 9. Definition of Done (for every task)

- [ ] Acceptance criteria in `TASKS.md` met
- [ ] Tests written and passing; coverage not reduced
- [ ] `ruff`, `mypy`, `eslint`, `tsc` clean
- [ ] OpenAPI updated and frontend client regenerated if the API changed
- [ ] Alembic migration included (and reversible) if the schema changed
- [ ] i18n keys added for EN **and** AR
- [ ] Audit log entries added for sensitive actions
- [ ] No secrets, PHI, or debug prints committed
- [ ] Docs/README/ADR updated when behavior or architecture changed
- [ ] Task checkbox ticked in `TASKS.md`

## 10. Workflow for Agents

1. Read `PRD.md` section(s) relevant to the task and the task’s dependencies.
2. State the plan in 3–6 bullets before coding.
3. Write the failing test first when practical.
4. Implement the smallest change that satisfies the acceptance criteria.
5. Run the full check commands (Section 2) and fix everything.
6. Summarize: what changed, files touched, how to verify, any follow-ups.

## 11. Ask Before Doing

Stop and ask a human before you:
- change the database schema in a way that affects existing data,
- change pricing, plan limits, or gateway plan configuration,
- add a new third-party service or dependency that receives patient data,
- modify RLS policies, auth flows, or the audit log,
- change what the UI says about diagnoses, risk, or disclaimers,
- delete data, or run destructive commands.

## 12. Never Do

- Never send patient images or data to a third-party AI/API.
- Never use real patient data in tests, fixtures, screenshots, or prompts. Use synthetic or public-dataset images only.
- Never disable TLS verification, CORS checks, auth, or RLS “temporarily.”
- Never put gateway secret keys, the HMAC secret, or saved card tokens in frontend code.
- Never auto-confirm a diagnosis without a clinician action.
- Never hard-code specialty-specific logic (class names, thresholds, metadata fields, viewers) in core code — it belongs in the module.
- Never overwrite an AI prediction; store the clinician’s decision separately.
- Never invent medical claims, accuracy numbers, or regulatory statements in the UI or docs.

## 13. Environment Variables (`.env.example`)

```
# App
APP_ENV=development
APP_BASE_URL=http://localhost:5173
API_BASE_URL=http://localhost:8000
SECRET_KEY=change-me
ACCESS_TOKEN_MINUTES=15
REFRESH_TOKEN_DAYS=7
DEMO_ORG_NAME=DermaGuard Demo Clinic
DEMO_ORG_SLUG=demo-clinic
DEMO_CLINICIAN_EMAIL=clinician@demo.dermaguard.local
DEMO_CLINICIAN_PASSWORD=change-this-local-demo-password
DEMO_STAFF_EMAIL=staff@demo.dermaguard.local
DEMO_STAFF_PASSWORD=change-this-other-demo-password
AUTH_IP_LIMIT=20
AUTH_IP_WINDOW_MINUTES=15
CORS_ORIGINS=http://localhost:5173

# Database / queue
DATABASE_URL=postgresql+asyncpg://clinic:clinic@localhost:5432/dermaguard
REDIS_URL=redis://localhost:6379/0

# Storage
S3_ENDPOINT=http://localhost:9000
S3_BUCKET=dermaguard-private
S3_ACCESS_KEY=minioadmin
S3_SECRET_KEY=minioadmin
S3_REGION=us-east-1
SIGNED_URL_SECONDS=60

# Email
SMTP_HOST=localhost
SMTP_PORT=1025
EMAIL_FROM=no-reply@dermaguard.example

# Billing (sandbox credentials only in dev)
BILLING_PROVIDER=paymob          # paymob | mock
BILLING_CURRENCY=EGP
PAYMOB_REGION=egypt
PAYMOB_API_KEY=
PAYMOB_SECRET_KEY=
PAYMOB_PUBLIC_KEY=
PAYMOB_HMAC_SECRET=
PAYMOB_CARD_3DS_INTEGRATION_ID=
PAYMOB_MOTO_INTEGRATION_ID=
PAYMOB_REDIRECT_URL=http://localhost:5173/app/billing/return
PAYMOB_CALLBACK_URL=https://<your-tunnel>/api/v1/billing/webhook/paymob
CARD_TOKEN_ENCRYPTION_KEY=       # Fernet key; secret manager in production
RENEWAL_RETRY_DAYS=0,1,3,5
GRACE_PERIOD_DAYS=7

# ML (per-module settings live in each module's manifest.yaml)
MODELS_DIR=./models
ENABLED_MODULES=skin,brain_mri
MAX_DICOM_UPLOAD_MB=500

# Observability
SENTRY_DSN=
```

Frontend `.env.example`:
```
VITE_API_URL=http://localhost:8000/api/v1
# VITE_PAYMOB_PUBLIC_KEY=   # only if the embedded card form is used
```
