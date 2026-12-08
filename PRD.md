# PRD — DermaGuard: Multi-Specialty AI Medical Imaging Platform for Clinics & Hospitals

> Product name: **DermaGuard**. Version 1.1 — Draft (multi-specialty update).
> Stack: **FastAPI (Python) + React**. Launch modules: **Skin lesions** + **Brain MRI** (both models already exist). More specialties are added as plug-in **Diagnostic Modules**.
> Market: **Egypt / MENA** (English + Arabic, RTL support).

---

## 1. Overview

DermaGuard is a multi-tenant web platform (SaaS). A clinic or hospital subscribes, creates staff accounts, uploads a patient's medical image or study (skin-lesion photo or brain MRI at launch, more specialties over time), and the matching deep-learning model returns a ranked list of possible diagnoses with confidence scores and a visual explanation (heatmap). Every result is stored in that hospital's private records, reviewed by a clinician, and exportable as a PDF report.

### Multi-specialty by design: Diagnostic Modules

DermaGuard is **not a single-purpose app**. Every specialty is a self-contained **Diagnostic Module**: one package that defines its input type (photo, DICOM series, …), metadata form, preprocessing, model, class list (EN/AR), risk rules, report template, and viewer. The core platform (auth, tenants, patients, cases, billing, audit, reports) contains **no specialty-specific logic**.

| Module | Status | Input |
|---|---|---|
| **Skin lesions** | Launch (model available) | Photo (JPEG/PNG/WebP) |
| **Brain MRI** | Launch (model available) | DICOM series / NIfTI |
| Chest X-ray, CT, mammography, retinal imaging, bone/fracture, dental, ultrasound, ECG, pathology slides, … | Roadmap (candidates, not commitments) | Per module |

Hospitals subscribe to the modules they need (included in the plan or bought as add-ons).

**Important positioning:** DermaGuard is a *clinical decision-support tool*. It does **not** replace a doctor. Every result must be shown with a disclaimer, and a clinician must confirm or override it.

## 2. Goals and Non-Goals

### Goals
- G1. Let a clinician upload an image/study and get a prediction in < 5 s (photo modules) or < 20 s (MRI series), p95.
- G2. Keep each hospital's data fully isolated from other hospitals.
- G3. Store every case, image, prediction, and clinician review in an auditable history.
- G4. Charge hospitals **subscriptions through a local Egyptian payment gateway (Paymob first, behind a provider interface)** with plan-based limits.
- G5. Support **many medical specialties**: adding a new specialty/model is a plug-in task (module package + config) with **no change to core code** (auth, billing, cases, reports, audit).

### Non-Goals (Version 1)
- No specialties beyond Skin and Brain MRI in the launch release (others follow through the module framework).
- No direct integration with hospital HIS/PACS/EMR systems (Phase 3).
- No patient-facing portal or mobile app.
- No automatic treatment recommendations.

## 3. Users and Roles

| Role | Who | Permissions |
|---|---|---|
| **Super Admin** | DermaGuard staff | Manage all organizations, models, plans, platform metrics |
| **Org Owner** | Hospital/clinic administrator | Billing, subscription, invite/remove users, all org data |
| **Org Admin** | Department head / IT | Manage users and settings (no billing) |
| **Clinician** | Doctor | Create patients, upload images, review/confirm results, export reports |
| **Staff (Nurse/Technician)** | Support staff | Create patients, upload images; cannot confirm diagnoses |
| **Viewer** | Auditor / trainee | Read-only access |

## 4. Phases

| Phase | Scope |
|---|---|
| **Launch (Phase 1)** | Core platform (auth, orgs, roles, patients, cases, reports, local-gateway subscriptions, audit, EN/AR UI) + **module framework** + **Skin** and **Brain MRI** modules |
| **Phase 2** | Admin console, clinical pilots, analytics dashboards; first extra modules (cheapest to add: 2D radiology/photo types such as chest X-ray, fracture, dental, retinal) |
| **Phase 3** | More modules (CT, mammography, ultrasound, ECG, pathology…), integrations (HL7/FHIR, PACS/DICOMweb), on-premise option, partner API keys |

## 5. Functional Requirements

### 5.1 Authentication and Account
- FR-A1. Email + password registration for an **organization owner** (creates the org).
- FR-A2. Email verification before first login.
- FR-A3. Login returns a short-lived access token (15 min) and a refresh token in an **httpOnly, Secure, SameSite=Strict cookie** (7 days, rotating).
- FR-A4. Password reset by email (one-time token, 30-minute expiry).
- FR-A5. Optional **TOTP two-factor authentication** (mandatory for Org Owner/Admin in production).
- FR-A6. Account lockout after 5 failed attempts (15 min), with rate limiting per IP.
- FR-A7. Passwords hashed with **Argon2id**; minimum 10 characters.

### 5.2 Organizations and Users
- FR-O1. Each organization has: name, type (clinic/hospital), country, city, license number, logo, contact email/phone, timezone, default language.
- FR-O2. Owner/Admin invites users by email; invitation link expires in 72 hours and carries a role.
- FR-O3. Owner/Admin can change roles, deactivate, or remove users.
- FR-O4. Seat limit enforced by the subscription plan.
- FR-O5. Users belong to exactly one organization (Phase 1).

### 5.3 Patients
- FR-P1. Create/edit/archive patients: medical record number (MRN, unique per org), full name, date of birth, sex, phone, notes, optional history fields (previous skin cancer, family history, sun exposure).
- The synthetic demo uses one clinic directory and a visit timeline keyed by patient ID across specialties. A clinic administrator can choose which specialty cards appear on the home screen.
- Each demo case can store a short visit summary and the doctor's prescription alongside the visit date and examining doctor. These optional notes are available in the case and the patient's visit timeline.
- FR-P2. Search by name, MRN, or phone. Pagination and sorting.
- FR-P3. Patient page shows timeline of all cases and lesions.
- FR-P4. Archive instead of hard-delete (soft delete). Hard delete by Owner only, with confirmation and audit entry.

### 5.4 Cases and Image Upload
- FR-C1. A **case** belongs to a patient, is created for **one diagnostic module**, and contains one or more images/series plus clinical metadata whose fields come from the module's schema (Skin: age, sex, body site, lesion size, symptoms, notes. Brain MRI: age, sex, clinical indication, prior imaging, notes).
- FR-C2. Accepted formats and limits are **per module** (FR-C8). Photo modules: JPEG, PNG, WebP; max 10 MB per image; min 224×224 px.
- FR-C3. Server-side validation of file type by **magic bytes** (not extension), image decoding check, and EXIF stripping (privacy).
- FR-C4. Image quality check (blur, brightness, lesion visible). If too poor, ask for re-upload with a clear message.
- FR-C5. Images stored in **S3-compatible object storage** (encrypted at rest); only a storage key is stored in the DB. Images are served via **short-lived signed URLs** (60 seconds).
- FR-C6. Drag-and-drop upload, camera capture on tablets/phones, upload progress bar.
- FR-C7. Duplicate detection (SHA-256 hash) within the same patient.
- FR-C8. **Module input rules:** formats, sizes, and dimensions are read from the module manifest, not global constants.
- FR-C9. **DICOM / MRI (Brain MRI module):** accept `.dcm` files, a `.zip` of a study, or NIfTI (`.nii`, `.nii.gz`); large uploads go **directly to object storage** (resumable multipart) up to 500 MB per study; validate `Modality = MR`; group by series; **de-identify DICOM tags** (patient name/ID/birth date/accession/UIDs/institution/physician) before anything derived is stored; warn on burned-in text; protect against zip bombs and path traversal; keep the original DICOM only if the org enables “retain original” (encrypted, separate prefix).
- FR-C10. The user may choose which series the model analyzes (default: auto-selected by the module); the chosen series is recorded with the prediction.

### 5.5 AI Inference
- FR-I1. On submission, the API creates a `prediction` record with status `queued` and dispatches a background job. The UI polls (or uses SSE) until `completed` or `failed`.
- FR-I2. The model returns: **top-3 classes with probabilities**, all class probabilities, an **uncertainty/“needs specialist” flag** when top probability < configurable threshold (default 0.60), and a **Grad-CAM heatmap overlay**.
- FR-I3. Model uses **image + metadata** (age, sex, site) when metadata is provided.
- FR-I4. Each prediction stores: `model_version`, `model_sha256`, input hash, class probabilities (JSON), heatmap key, inference time, and timestamp. (Required for reproducibility and audits.)
- FR-I5. Class set is defined **per module / model version** (Skin default: `akiec, bcc, bkl, df, mel, nv, vasc, scc`; Brain MRI: as defined by the brain model card). Each class has a human-readable name (EN/AR), risk level (benign / pre-malignant / malignant), and a short description.
- FR-I6. Each module defines its own **high-risk classes and alert threshold** in its manifest (Skin default: `mel`, `bcc`, `scc` in the top-2 with probability ≥ 0.25). When triggered, show a **high-priority banner**: “Recommend urgent specialist review.”
- FR-I7. Failed jobs retry up to 3 times with backoff; permanent failures show a clear error and do **not** consume quota.

### 5.6 Clinician Review
- FR-R1. A Clinician opens a result and chooses: **Confirm AI result**, **Override with another diagnosis**, or **Mark inconclusive**, plus free-text comments.
- FR-R2. Final diagnosis is stored separately from the AI prediction (never overwrite the prediction).
- FR-R3. Optional field for **biopsy/histopathology result** (ground truth) — used later for model improvement and performance tracking.
- FR-R4. Cases have statuses: `draft → processing → awaiting_review → reviewed → archived`.
- FR-R5. The clinic administrator assigns clinicians to specialties. An assigned clinician can accept or decline a case in that specialty. The API checks the current assignment at submission.
- FR-R6. Doctors assigned to a specialty can add or edit the prescription and visit summary on a saved case. Clinic staff can read all cases within their clinic. Editing saved visit notes and submitting clinician reviews require a current specialty assignment.

### 5.7 Reports
- FR-REP1. Export a **PDF report** per case: org logo, patient info, images, heatmap, top-3 predictions, clinician final diagnosis, disclaimer, model version, date, clinician name/signature.
- FR-REP2. PDF in English or Arabic (RTL correct).
- FR-REP3. CSV export of cases (Owner/Admin) with filters.

### 5.8 Dashboard
- Counts: cases this month, pending reviews, reviewed, malignant flags.
- Chart: cases per day, class distribution, AI-vs-clinician agreement rate.
- Quota widget: images used / plan limit, seats used / limit, renewal date.

### 5.9 Billing and Subscriptions (Local Gateway)
See Section 9 for full details.

### 5.10 Audit and Compliance
- FR-AU1. Immutable **audit log** of: login/logout, failed logins, patient view/create/edit/delete, image view/download, prediction created, review submitted, report exported, user/role changes, billing events.
- FR-AU2. Each entry: org_id, user_id, action, entity type/id, IP, user agent, timestamp, request ID.
- FR-AU3. Audit log viewable by Owner/Admin, filterable, exportable.

### 5.11 Super Admin Console
- List/search organizations, view usage, suspend/reactivate, impersonate **read-only** (audited), upload and activate model versions, edit plan limits, view system health.

### 5.12 Notifications
- Email: invitation, verification, password reset, trial ending, payment failed, subscription canceled, quota 80%/100% reached, case ready for review.
- In-app notification bell for case-ready and quota alerts.

## 6. Subscription Plans

> Prices below are **placeholders** in **EGP, excluding VAT** (verify the VAT rate with your accountant). Set real values in the plan seed / admin console. Review them periodically because of exchange-rate and inflation changes; price changes apply at the next renewal, with notice.

| | **Starter** | **Clinic** | **Hospital** | **Enterprise** |
|---|---|---|---|---|
| Target | Small clinic | Medium clinic | Hospital | Large networks |
| Price / month (EGP) | 2,500 | 10,000 | 30,000 | Custom |
| Price / year (EGP) | 25,000 (2 months free) | 100,000 | 300,000 | Custom |
| Users (seats) | 3 | 15 | 60 | Unlimited |
| AI analyses / month | 100 | 750 | 4,000 | Custom |
| Storage | 5 GB | 50 GB | 250 GB | Custom |
| Diagnostic modules included | 1 of your choice | 2 of your choice | All standard modules | All + custom |
| PDF reports | ✔ | ✔ | ✔ | ✔ |
| Arabic/English | ✔ | ✔ | ✔ | ✔ |
| Audit log | 30 days | 1 year | 3 years | Custom |
| CSV export / analytics | ✖ | ✔ | ✔ | ✔ |
| API access | ✖ | ✖ | ✔ | ✔ |
| Support | Email | Email + chat | Priority | Dedicated |

- **Free trial:** 14 days, Starter limits, no card required (card required to continue).
- **Free tier:** Patient records, case history, doctor assignments, and review remain available. The provisional allowance is three saved photos per clinic, with the final number to be decided. Photo prediction is a paid feature.
- **Overage:** when analyses run out, the user sees a “Upgrade or buy add-on pack” prompt. Add-on: +100 analyses for a one-time price (one-time payment).
- **Extra modules:** any module not included in the plan is sold as a monthly **module add-on** (one recurring price per module, mapped to a gateway plan). Newly launched specialties are sold the same way; a module can be flagged `standard` (included in Hospital) or `premium` (always an add-on).
- **Limits and module access are enforced by the backend**, not the frontend.

## 7. Non-Functional Requirements

| Area | Requirement |
|---|---|
| Performance | Inference p95 < 5 s (photo modules), < 20 s (MRI series); API p95 < 300 ms (non-inference); page load < 2.5 s on 4G |
| Availability | 99.5% monthly (MVP) |
| Scalability | Stateless API; horizontal scaling; separate inference workers |
| Security | TLS 1.2+, encryption at rest (DB + storage), secrets in env/secret manager, OWASP ASVS L2, dependency scanning |
| Privacy | PHI minimization; EXIF stripped; signed URLs; no PHI in logs, URLs, or analytics |
| Multi-tenancy | `org_id` on every tenant table; enforced in a single data-access layer **and** PostgreSQL Row-Level Security |
| Backups | Daily DB backups, 30-day retention, tested restore; versioned storage bucket |
| Observability | Structured JSON logs, request IDs, Sentry, Prometheus metrics, health endpoints |
| Accessibility | WCAG 2.1 AA, keyboard navigation, RTL layout for Arabic |
| i18n | English + Arabic from day one (i18next) |
| Browser support | Latest Chrome, Edge, Safari, Firefox |

### Regulatory / legal (verify with a lawyer before launch)
- **Egypt Personal Data Protection Law No. 151 of 2020** — health data is sensitive: explicit consent, purpose limitation, data subject rights, breach notification, cross-border transfer rules. **Prefer hosting data in-region** or confirm legal basis for transfer.
- **Medical-device software rules** (Egyptian Drug Authority and any target country) — check whether the product must be registered as Software as a Medical Device before clinical use.
- **Each module is potentially a separate regulated device** with its own intended use, validation, and approval status. Enable a module for real patients only after its own legal/regulatory review and pilot.
- Other MENA markets (e.g., KSA PDPL, UAE health data law) have **data residency** requirements — design storage region as configurable per organization.
- Terms of Service, Privacy Policy, and a **Data Processing Agreement** for every hospital.
- Consent: hospital is responsible for obtaining patient consent; platform stores a “consent obtained” flag + date on each patient.

## 8. System Architecture

```
 ┌────────────┐   HTTPS    ┌──────────────┐        ┌───────────────┐
 │ React SPA  │──────────▶│  FastAPI API  │───────▶│ PostgreSQL     │
 │ (Vite, TS) │◀──────────│  (stateless)  │        │ (RLS enabled)  │
 └────────────┘            └──────┬───────┘        └───────────────┘
                                  │  ▲
                     enqueue job  │  │ results
                                  ▼  │
                           ┌──────────────┐     ┌────────────────────┐
                           │ Redis (queue │────▶│ Inference Worker    │
                           │  + cache)    │     │ (Celery + TF/PyTorch│
                           └──────────────┘     │  + Grad-CAM)        │
                                  ▲             └─────────┬──────────┘
                                  │                       │
 ┌────────────┐  webhooks   ┌─────┴────────┐       ┌───────▼────────┐
 │  Paymob    │────────────▶│  FastAPI     │       │ Object Storage  │
 └────────────┘             │  /billing    │       │ (S3 / MinIO)    │
                            └──────────────┘       └────────────────┘
```

### 8.1 Diagnostic Module framework

Each module lives in `backend/app/ml/modules/<code>/`:

| Part | Purpose |
|---|---|
| `manifest.yaml` | code, names (EN/AR), specialty, modality, input type, formats and limits, model file + SHA-256, class list (EN/AR names, risk levels), uncertainty threshold, high-risk classes + alert threshold, viewer type, report template, queue name |
| `schema.json` | JSON Schema of the case metadata — the frontend **renders the form from it**, the backend validates against it |
| `preprocess.py` | Input → model tensor (identical to training) |
| `predictor.py` | Implements `BasePredictor.predict(input, metadata) -> PredictionResult` (probabilities, top-3, uncertainty flag, explanation overlay) |
| `report.py` | Module-specific sections of the PDF report |
| `tests/` | Contract tests + golden predictions |

Rules:
- Core code **never** branches on a module name; it reads the manifest.
- Adding a specialty = new module package + a row in `modules` + (optional) billing price. **No change** to auth, tenancy, billing flow, audit, or the case/review tables.
- Each module has its **own queue and worker pool** (e.g., CPU for Skin, GPU for Brain MRI) so a heavy module cannot starve the others.
- Each module has its **own model card, validation report, and regulatory status**, and is enabled per organization (`org_modules`) — e.g., pilot hospitals first.
- Input types are pluggable **adapters**: `photo`, `dicom_series`, `nifti` now; later `dicom_2d` (X-ray), `signal` (ECG), `wsi` (pathology slides).

### Technology choices

**Backend**
- Python 3.11+, **FastAPI**, Pydantic v2, Uvicorn/Gunicorn
- **SQLAlchemy 2.0** + **Alembic** migrations, **PostgreSQL 15+**
- **Celery + Redis** for inference and email jobs
- **boto3** (S3-compatible: AWS S3, MinIO locally, or any regional provider)
- **httpx** client for the gateway REST API (behind `PaymentProvider`); **cryptography (Fernet)** for card-token encryption
- **TensorFlow/Keras** (matches your current training notebooks) — model exported as `.keras`/SavedModel; optionally ONNX Runtime later
- Pillow, OpenCV for preprocessing; **pydicom + SimpleITK/nibabel** for DICOM/NIfTI; ReportLab or WeasyPrint for PDF (with Arabic shaping: `arabic-reshaper` + `python-bidi`)
- Testing: pytest, httpx, factory-boy, testcontainers
- Lint/type: ruff, mypy

**Frontend**
- **React 18 + TypeScript + Vite**
- React Router, **TanStack Query**, Zustand (light global state)
- Tailwind CSS + shadcn/ui, lucide icons
- react-hook-form + zod
- Recharts for charts
- **Cornerstone3D** (or Niivue) for the MRI/DICOM viewer; zoom/pan viewer for photos; module forms rendered from JSON Schema (e.g., `@rjsf` or custom)
- i18next (EN/AR, RTL via `dir` attribute)
- Gateway **hosted-checkout redirect** (or the gateway's embedded card form); no card fields in our own code
- Testing: Vitest, React Testing Library, Playwright (E2E)

**Infra**
- Docker + docker-compose for dev; Nginx reverse proxy; GitHub Actions CI/CD
- Hosting: any VPS/cloud with an in-region option; Cloudflare in front for WAF/CDN

## 9. Billing Design (Local Gateway — Paymob Accept, Egypt)

> **Decision:** payments use a **local Egyptian gateway**, not Stripe. Reference gateway: **Paymob Accept (Egypt)** — as far as I know it provides hosted/embedded card checkout, card tokenization, a **Subscriptions module** (weekly to annual cycles), saved-card (MOTO) charges, refunds, and callbacks. Everything sits behind a `PaymentProvider` interface so **Fawry, Kashier, PayTabs, Geidea**, etc. can be swapped in.
> **Confirm with the gateway before building (task T5.0):** recurring/subscription enablement on your merchant account, the 3DS and MOTO integration IDs, EGP support, fees and settlement times, callback HMAC details, refund rules, sandbox test cards.

### 9.1 Principles
- Currency **EGP**; amounts stored as integer piastres; prices exclude VAT, which is shown on invoices.
- **Card data never touches our servers** (hosted checkout or the gateway's embedded form). We store only the gateway's **card token** (encrypted at rest, never sent to the frontend or logged) plus brand/last4/expiry.
- **Source of truth:** payment results come from the gateway **callback + transaction inquiry**, never from the browser redirect. Entitlements come from our own DB.
- **Two renewal engines** behind the same interface:
  1. **Gateway-managed subscriptions** (Paymob Subscriptions module): plans created at the gateway, customer enrolls through checkout (3DS), the gateway bills each cycle, we sync via callbacks.
  2. **Self-managed renewals** (fallback and for other gateways): our scheduler charges the saved token (merchant-initiated) on the renewal date with a retry schedule.
- **Manual / offline payment:** many hospitals pay by bank transfer, purchase order, or Fawry reference, and wallets/cash cannot auto-renew. For them we issue an **invoice with a pay link/reference**; access extends when the payment is confirmed (gateway callback, or a Super Admin marks it paid with proof — audited).

### 9.2 Objects
- `plans`: prices per interval in piastres + limits; optional `provider_plan_*` IDs when using gateway-managed subscriptions.
- `organizations`: `billing_provider`, `provider_customer_ref`.
- `subscriptions`: `renewal_mode` (`gateway` / `self` / `manual`), `provider_subscription_id`, period dates, status.
- `payment_methods`: encrypted token, brand, last4, expiry, default flag.
- `invoices` / `payments`: numbered invoices with VAT; `payment_events` for idempotency.

### 9.3 Flows
1. **Subscribe:** Owner picks a plan → `POST /billing/checkout` → backend creates an invoice and a gateway order/intention (amount, EGP, billing data, `merchant_order_id = invoice_id`, save-card/subscription flag, redirect URL) → returns the hosted-checkout URL → user pays (3DS) → returns to `/app/billing/return` (UI shows “processing”) → the **callback** activates the subscription.
2. **Callback:** `POST /billing/webhook/{provider}` → verify the **HMAC** (constant-time compare) → confirm via transaction inquiry before granting access → idempotent on the gateway transaction ID (`payment_events`) → one DB transaction. Outcomes: success (invoice paid, subscription activated/extended, token saved, usage counter reset), failure (record + notify), refund/void (update invoice + audit).
3. **Renewal:**
   - Gateway-managed: each cycle arrives as a callback.
   - Self-managed: a daily job selects subscriptions due within 24 h, charges the saved token with an **idempotency key per invoice**, and uses the retry schedule **day 0, +1, +3, +5** → then `past_due`.
4. **Manage (our own billing page, no hosted portal):** change card (new verification checkout, set default, delete old), upgrade (charge the prorated difference now), downgrade (at period end), cancel (at period end), invoice list and PDF download.
5. **Refunds:** Super Admin only, via the provider’s refund/void API, audited.
6. **Tax invoices:** PDF in Arabic/English with VAT and sequential numbering. Egyptian **e-invoicing** (Egyptian Tax Authority) requirements must be confirmed with your accountant (task T5.16).

### 9.4 Entitlement rules
| Subscription status | Access |
|---|---|
| `trialing`, `active` | Full access within plan limits |
| `past_due` | Full access for the **7-day grace** period, banner shown; then read-only |
| `canceled` / `unpaid` / `expired` | **Read-only**: view/export old data, no new analyses |
| No subscription | Same as expired trial: read-only |

- Data is **never deleted** immediately after cancellation; retained 90 days, with notice before deletion/export.
- Usage counter increments **only on a successful prediction**; check `used < limit + credits` before enqueueing, inside a transaction with a row lock.
- Module access (`org_modules`) follows the plan/add-ons and ends at period end after a downgrade or cancellation.

### 9.5 Security
- Callback endpoint: HMAC verification, rate limiting, optional IP allow-list, replay protection (idempotency).
- Card tokens encrypted with a key from the secret manager (key rotation supported); never returned by any API.
- Separate sandbox and live credentials; secrets only in environment/secret manager.
- Target **PCI SAQ-A** scope (no card data on our systems).
- Nightly **reconciliation** job compares local state with the gateway’s transaction inquiry and alerts on drift.

### 9.6 `PaymentProvider` interface (sketch)
```python
class PaymentProvider(Protocol):
    capabilities: ProviderCapabilities   # native_subscriptions, tokenization, embedded_form
    async def create_checkout(self, invoice, org, *, save_card: bool, subscription: bool) -> CheckoutSession: ...
    async def verify_callback(self, request) -> PaymentEvent: ...
    async def inquire(self, provider_txn_id: str) -> PaymentResult: ...
    async def charge_saved_method(self, method, invoice, idempotency_key: str) -> PaymentResult: ...
    async def refund(self, provider_txn_id: str, amount_piastres: int) -> RefundResult: ...
    # optional, only if capabilities.native_subscriptions
    async def create_plan(...); async def cancel_subscription(...); async def suspend(...); async def resume(...)
```
Implementations: `PaymobProvider`, `MockProvider` (dev/tests). Adding Fawry/Kashier/PayTabs = one new class + config.
## 10. Data Model (PostgreSQL)

All tenant tables include `org_id` (indexed) and `created_at`, `updated_at`. Primary keys are UUIDs.

| Table | Key columns |
|---|---|
| `organizations` | id, name, type, country, city, license_no, logo_key, timezone, language, billing_provider, provider_customer_ref, status (active/suspended), data_region |
| `users` | id, org_id, email (unique), password_hash, full_name, role, is_active, email_verified_at, totp_secret_enc, last_login_at |
| `invitations` | id, org_id, email, role, token_hash, expires_at, accepted_at, invited_by |
| `refresh_tokens` | id, user_id, token_hash, expires_at, revoked_at, user_agent, ip |
| `patients` | id, org_id, mrn (unique per org), full_name, dob, sex, phone, risk_history (JSONB), consent_obtained, consent_date, notes, archived_at |
| `cases` | id, org_id, patient_id, module_id, created_by, status, metadata (JSONB, validated by the module schema), age_at_case, clinical_notes |
| `case_images` | id, org_id, case_id, kind (photo / dicom_series / nifti), storage_key, sha256, width, height, slice_count, series_uid_hash, size_bytes, mime, quality_score |
| `modules` | id, code (unique), specialty, modality, input_type, name_en, name_ar, tier (standard/premium), status (draft/pilot/live), manifest_version, provider_plan_addon |
| `org_modules` | org_id, module_id, source (plan/addon/pilot), enabled_at, expires_at |
| `model_versions` | id, module_id, name, version, sha256, classes (JSONB), thresholds (JSONB), is_active, metrics (JSONB), released_at |
| `predictions` | id, org_id, case_id, image_id, model_version_id, status, probabilities (JSONB), top3 (JSONB), needs_specialist, heatmap_key, inference_ms, error, completed_at |
| `reviews` | id, org_id, case_id, prediction_id, reviewer_id, decision (confirm/override/inconclusive), final_diagnosis, comments, histopathology_result, reviewed_at |
| `plans` | id, code, name, price_monthly_piastres, price_yearly_piastres, provider_plan_monthly, provider_plan_yearly, seats, analyses_per_month, storage_gb, modules_included, features (JSONB) |
| `subscriptions` | id, org_id, plan_id, renewal_mode (gateway/self/manual), provider_subscription_id, status, current_period_start/end, trial_end, cancel_at_period_end |
| `usage_records` | id, org_id, period_start, analyses_used, credits_balance, storage_bytes |
| `invoices` | id, org_id, number, provider_txn_id, subtotal, vat, total, currency (EGP), status, pdf_key, tax_invoice_ref, paid_at |
| `payment_events` | event_id (PK = provider transaction/event ID), provider, type, received_at, processed_at, payload |
| `payment_methods` | id, org_id, provider, token_enc, brand, last4, exp_month, exp_year, is_default |
| `audit_logs` | id, org_id, user_id, action, entity_type, entity_id, ip, user_agent, request_id, metadata (JSONB), created_at |
| `notifications` | id, org_id, user_id, type, payload, read_at |

**Indexes:** `(org_id, mrn)` unique, `(org_id, created_at desc)` on cases, `(org_id, status)` on cases, GIN on JSONB where queried.
**RLS:** `SET app.current_org = :org_id` per request; policy `org_id = current_setting('app.current_org')::uuid`.

## 11. REST API (prefix `/api/v1`)

| Group | Endpoints |
|---|---|
| **Auth** | `POST /auth/register-org`, `/auth/verify-email`, `/auth/login`, `/auth/refresh`, `/auth/logout`, `/auth/forgot-password`, `/auth/reset-password`, `/auth/2fa/setup`, `/auth/2fa/verify` |
| **Users** | `GET /users`, `POST /users/invite`, `POST /invitations/accept`, `PATCH /users/{id}`, `DELETE /users/{id}`, `GET /me`, `PATCH /me` |
| **Organization** | `GET /org`, `PATCH /org`, `POST /org/logo` |
| **Patients** | `GET /patients?q=&page=`, `POST /patients`, `GET /patients/{id}`, `PATCH /patients/{id}`, `DELETE /patients/{id}` |
| **Cases** | `GET /cases?status=&patient_id=`, `POST /cases` (body includes `module_code`), `GET /cases/{id}`, `PATCH /cases/{id}` |
| **Modules** | `GET /modules` (modules the org may use), `GET /modules/{code}` (manifest summary, metadata schema, input rules) |
| **Images** | `POST /cases/{id}/images` (multipart), `GET /images/{id}/url` (signed), `DELETE /images/{id}` |
| **Predictions** | `POST /cases/{id}/analyze`, `GET /predictions/{id}`, `GET /predictions/{id}/stream` (SSE) |
| **Reviews** | `POST /cases/{id}/review`, `PATCH /reviews/{id}` |
| **Reports** | `GET /cases/{id}/report.pdf?lang=en|ar`, `GET /cases/export.csv` |
| **Dashboard** | `GET /dashboard/summary`, `GET /dashboard/charts` |
| **Billing** | `GET /billing/plans`, `GET /billing/subscription`, `POST /billing/checkout` (plan), `POST /billing/addon-checkout`, `POST /billing/module-checkout`, `POST /billing/payment-methods/checkout` (change card), `DELETE /billing/payment-methods/{id}`, `POST /billing/subscription/change-plan`, `POST /billing/subscription/cancel`, `GET /billing/invoices`, `GET /billing/invoices/{id}/pdf`, `POST /billing/webhook/{provider}` |
| **Audit** | `GET /audit-logs`, `GET /audit-logs/export.csv` |
| **Admin** | `GET /admin/orgs`, `PATCH /admin/orgs/{id}`, `GET/POST /admin/modules`, `PATCH /admin/modules/{id}`, `POST /admin/orgs/{id}/modules`, `POST /admin/models`, `POST /admin/models/{id}/activate`, `POST /admin/invoices/{id}/mark-paid`, `POST /admin/payments/{id}/refund`, `GET /admin/metrics` |
| **System** | `GET /health`, `GET /ready` |

Conventions: JSON, `snake_case`, RFC 7807 problem details for errors, cursor/offset pagination, `X-Request-ID` header, OpenAPI docs at `/docs` (disabled in production for public).

## 12. Frontend — Pages and Components

| Route | Page | Notes |
|---|---|---|
| `/` | Landing (marketing) | Features, pricing, FAQ, contact |
| `/pricing` | Pricing | Monthly/yearly toggle, plan cards, CTA |
| `/register` | Register organization | Org + owner details, terms checkbox |
| `/login`, `/forgot-password`, `/reset-password`, `/verify-email`, `/accept-invite` | Auth pages | 2FA step |
| `/app` | Dashboard | KPI cards, charts, quota widget, pending reviews |
| `/app/patients` | Patient list | Search, filters, create modal |
| `/app/patients/:id` | Patient profile | Info, case timeline, lesion history |
| `/app/cases/new` | New case wizard | Step 1 patient → Step 2 **choose module** (only modules the org has) → Step 3 metadata (**form generated from the module schema**) → Step 4 upload (photo or DICOM/NIfTI) → Step 5 submit |
| `/app/cases/:id` | Case detail / result | Image viewer (zoom/pan), heatmap toggle, top-3 bars, risk banner, review form, report button, history |
| `/app/cases` | Cases list | Filters by status/date/class/reviewer |
| `/app/team` | Team management | Invite, roles, deactivate |
| `/app/billing` | Billing | Current plan, usage meters, invoices, upgrade, “Manage billing” |
| `/app/audit` | Audit log | Table with filters |
| `/app/settings` | Org + profile settings | Logo, language, 2FA, password |
| `/admin/*` | Super Admin console | Orgs, models, metrics |

**Shared UI:** app shell with sidebar + top bar, language switcher (EN/AR with RTL), light/dark theme, toast system, skeleton loaders, error boundaries, empty states, confirmation dialogs, role-based route guards, disclaimer footer on all result screens.

**State/data:** TanStack Query for server data; axios/fetch wrapper with automatic token refresh and 401 handling; typed API client generated from OpenAPI (`openapi-typescript`).

**Viewers:** chosen by the module manifest — photo viewer (zoom/pan, heatmap slider) or MRI viewer (slice scroll, window/level, overlay toggle). Locked modules show an “Add this module” prompt in Billing.

**Result screen must show:** original image, heatmap overlay slider, top-3 diagnoses with % and risk color, “needs specialist” flag, model version, timestamp, disclaimer text, review panel.

## 13. Machine-Learning Requirements

### 13.0 Rules for every module
- One **model card** per module/model version: intended use, input spec, classes, datasets, metrics, limitations, known biases.
- Per-class precision/recall/F1, balanced accuracy, ROC-AUC, **sensitivity on high-risk classes**, and calibration, measured on a **patient-level, leakage-free** test set.
- Calibrated probabilities (temperature scaling), uncertainty flag, explainability overlay (Grad-CAM or equivalent), and an out-of-distribution guard for the wrong input type (e.g., non-skin photo, non-brain MRI).
- Model SHA-256 stored in `model_versions` and verified at load.
- Local validation on patients from the target region before any clinical pilot.
- Output text is always “AI suggestion — requires clinician confirmation.”

### 13.1 Launch modules

| | **Skin** | **Brain MRI** |
|---|---|---|
| Input | RGB photo + metadata (age, sex, site) | MRI series (sequences as the model requires) + optional metadata |
| Output | Class probabilities, top-3, heatmap | Class probabilities, top-3, slice-level overlay |
| Worker | CPU (GPU optional) | GPU recommended |
| Latency (p95) | < 5 s | < 20 s |
| Open item | — | Define the exact model input contract (2D slices vs 3D volume, required sequences such as T1/T1c/T2/FLAIR, class list) — **task T3.10** |

### 13.2 Skin module details and shared notes

- **Skin input:** RGB image resized to model size (e.g., 224×224 or 300×300) + metadata vector (age, sex one-hot, body site one-hot).
- **Output:** softmax over configured classes.
- **Skin training data:** HAM10000 + ISIC 2019 (cleaned, `ak` merged into `akiec`, duplicates removed, patient/lesion-level split to avoid leakage).
- **Targets before clinical pilot:** report per-class precision/recall/F1, balanced accuracy, ROC-AUC (one-vs-rest), and **melanoma sensitivity ≥ 0.90** on a held-out test set. Document results on a model card.
- **Calibration:** apply temperature scaling so confidence scores are meaningful.
- **Explainability:** Grad-CAM heatmaps.
- **Out-of-distribution guard:** reject images that are clearly not skin lesions (simple classifier or entropy/confidence check).
- **Fairness note:** public datasets under-represent darker skin tones (Fitzpatrick IV–VI). Document this limitation, and plan a **local validation set from Egyptian/MENA patients** before real clinical use.
- **Model registry:** every model version has metrics, dataset description, SHA-256, and release notes. Activating a new model is a Super Admin action and is audited.
- **Feedback loop:** clinician reviews + histopathology results are exported (with consent, de-identified) for future retraining.
- **Serving:** model loaded once per worker process; warm-up on start; CPU baseline, GPU optional.
- **Brain MRI:** implemented as the `brain_mri` module — pydicom/SimpleITK ingest, DICOM de-identification, series selection, GPU worker pool, slice viewer; same prediction/review tables as every module.
- **Future specialties:** follow the module template in TASKS.md Phase 9; no core changes.

## 14. Environments and Deployment

- **Local:** docker-compose (Postgres, Redis, MinIO, Mailpit) + `uvicorn` + `vite`.
- **Staging / Production:** Docker images, reverse proxy with HTTPS, managed Postgres, S3-compatible storage in the chosen region, separate worker containers, secrets manager.
- **CI:** lint → type-check → unit tests → integration tests → build → security scan (pip-audit, npm audit, Trivy).
- **CD:** deploy to staging on merge to `main`; production by tagged release with manual approval.
- **Config:** 12-factor (`.env` locally; never commit secrets).

## 15. Success Metrics

- Time from upload to result (p95) < 5 s
- Weekly active clinicians per org
- Trial → paid conversion ≥ 20%
- Monthly churn < 5%
- AI/clinician agreement rate (tracked, not a target)
- Zero cross-tenant data leaks (verified by automated tests)

## 16. Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Wrong AI output harms a patient | Critical | Decision-support wording, mandatory clinician review, uncertainty flag, model card, pilot with oversight |
| Gateway limits (recurring billing enablement, card-only auto-renew, callback reliability) | High | Confirm with the gateway first (T5.0); self-managed renewal fallback; manual/offline payment path; reconciliation job; `PaymentProvider` abstraction |
| EGP price erosion from inflation/exchange rates | Medium | Review prices periodically; changes apply at next renewal with notice |
| Regulatory (SaMD, data law) | High | Legal review before launch; configurable data region |
| Dataset bias on darker skin | High | Local validation set; publish limitations |
| Data breach | Critical | Encryption, RLS, audit, pen-test, least privilege |
| Image quality varies in clinics | Medium | Quality check + capture guidelines in UI |
| Too many specialties too fast | High | Each module needs its own data, validation, model card, legal check, and pilot; release one module at a time via the module launch checklist |
| Model drift | Medium | Track agreement + histopathology; scheduled re-evaluation |

## 17. Open Questions

1. Final product name and domain?
2. Which gateway account (Paymob or another) and legal entity will receive payments, and is recurring billing enabled on it?
3. Which hosting provider/region for in-country data storage?
4. Will clinics require on-premise deployment?
5. Who provides legal review (consent forms, ToS, DPA)?
6. Which clinical partner will validate each model in a pilot?
7. Brain model: exact input (2D slices or 3D volume, which MRI sequences), class list, and current test metrics?
8. Which specialty should be the third module (e.g., chest X-ray, fracture, retinal)?
9. VAT registration and Egyptian e-invoicing requirements — who is the accountant?
