# TASKS.md — DermaGuard Implementation Plan

Legend: `[ ]` todo · `[x]` done · **Dep** = dependencies · **AC** = acceptance criteria
Roles: **BE** backend · **FE** frontend · **ML** machine learning · **BIL** billing · **QA** · **OPS**
Rule: one task per PR. Follow `AGENTS.md` Definition of Done.

---

## Phase 0 — Foundation

- [x] **T0.1 Repo + tooling (OPS)**
      Monorepo layout, `.gitignore`, pre-commit (ruff, eslint, prettier), Conventional Commits, README.
      **AC:** fresh clone runs checks with one command.
- [x] **T0.2 Docker compose (OPS)** — Postgres, Redis, MinIO, Mailpit.
      **AC:** `docker compose up -d` gives all services healthy.
- [x] **T0.3 Backend skeleton (BE)** — FastAPI app factory, settings, structured logging, request-ID middleware, error handlers (RFC 7807), `/health`, `/ready`.
      **AC:** `/health` returns 200; errors follow one format. **Dep:** T0.2
- [x] **T0.4 Database + migrations (BE)** — async SQLAlchemy session, Alembic, base model (UUID, timestamps).
      **AC:** `alembic upgrade head` and `downgrade -1` both work. **Dep:** T0.3
- [ ] **T0.5 Frontend skeleton (FE)** — Vite + React + TS + Tailwind + shadcn/ui, router, query client, layout shell, theme toggle.
      **AC:** app builds; lint/typecheck pass.
- [ ] **T0.6 i18n + RTL (FE)** — i18next with `en.json`/`ar.json`, language switcher, `dir` switching, logical CSS.
      **AC:** switching to Arabic flips layout correctly. **Dep:** T0.5
- [ ] **T0.7 CI pipeline (OPS)** — GitHub Actions: lint, types, tests, build, `pip-audit`, `npm audit`.
      **AC:** failing check blocks merge.
- [ ] **T0.8 OpenAPI client generation (FE/BE)** — `openapi-typescript` script.
      **AC:** `npm run gen:api` produces typed client. **Dep:** T0.3, T0.5

## Phase 1 — Auth, Organizations, Users

- [ ] **T1.1 Models + migration (BE)** — `organizations`, `users`, `invitations`, `refresh_tokens`.
      **AC:** constraints and indexes as in PRD §10. **Dep:** T0.4
- [ ] **T1.2 Security core (BE)** — Argon2id hashing, JWT access tokens, refresh rotation with hashed storage, httpOnly cookie, password policy.
      **AC:** unit tests for hash/verify, token expiry, rotation/reuse detection. **Dep:** T1.1
- [ ] **T1.3 Register org + verify email (BE)** — `POST /auth/register-org`, `/auth/verify-email`, email sending via Celery/Mailpit.
      **AC:** owner can’t log in before verification. **Dep:** T1.2
- [ ] **T1.4 Login/logout/refresh + lockout + rate limit (BE)**
      **AC:** 5 failures lock 15 min; rate-limit test passes. **Dep:** T1.2
- [ ] **T1.5 Password reset (BE)** — token flow, 30 min expiry, single use.
      **AC:** reused/expired token rejected. **Dep:** T1.3
- [ ] **T1.6 TOTP 2FA (BE)** — setup, verify, recovery codes.
      **AC:** login requires code once enabled. **Dep:** T1.4
- [ ] **T1.7 RBAC + tenant dependency (BE)** — `current_user`, `require_role()`, per-request `org_id` context, set `app.current_org` for RLS.
      **AC:** role matrix from PRD §3 tested. **Dep:** T1.4
- [ ] **T1.8 Postgres RLS (BE)** — policies on all tenant tables; test harness proving cross-tenant isolation.
      **AC:** org A cannot read org B even with a raw query bypassing the repository. **Dep:** T1.7
- [ ] **T1.9 Team management API (BE)** — invite, accept, change role, deactivate, list; seat-limit hook.
      **AC:** invite expires at 72 h; owner can’t remove self if last owner. **Dep:** T1.7
- [ ] **T1.10 Auth pages (FE)** — register, login (+2FA step), verify, forgot/reset, accept-invite, token refresh interceptor, route guards.
      **AC:** E2E: register → verify (Mailpit) → login. **Dep:** T1.3–T1.6
- [ ] **T1.11 Team + settings pages (FE)** — invite modal, role editor, profile, org settings, logo upload, 2FA setup.
      **AC:** actions hidden/disabled by role. **Dep:** T1.9
- [ ] **T1.12 Audit log core (BE)** — `audit_logs` table, `audit()` helper/middleware, API + CSV export.
      **AC:** auth and user-management events recorded with IP + request ID. **Dep:** T1.7
- [ ] **T1.13 Audit page (FE)** — filterable table, export.
      **Dep:** T1.12

## Phase 2 — Patients and Cases

- [ ] **T2.1 Models + migration (BE)** — `patients`, `cases`, `case_images` (+ RLS).
      **Dep:** T1.8
- [ ] **T2.2 Patients API (BE)** — CRUD, search (name/MRN/phone), pagination, soft delete, consent fields, audit.
      **AC:** MRN unique per org; cross-tenant test passes. **Dep:** T2.1
- [ ] **T2.3 Storage service (BE)** — S3 client, private bucket, random keys, signed URL generator.
      **AC:** direct bucket URL is not accessible; signed URL expires in 60 s. **Dep:** T0.2
- [ ] **T2.4 Image upload pipeline (BE)** — multipart upload, magic-byte check, decode, size/dimension limits, EXIF strip, SHA-256 dedupe, quality check (blur/brightness).
      **AC:** fake-extension, oversized, corrupted, and polyglot files rejected. **Dep:** T2.3
- [ ] **T2.5 Cases API (BE)** — create/list/get/update with `module_id` and module-validated metadata, status machine.
      **AC:** invalid status transitions rejected. **Dep:** T2.2, T2.4
- [ ] **T2.6 Patients UI (FE)** — list, search, create/edit modal, patient profile with timeline.
      **Dep:** T2.2
- [ ] **T2.7 New-case wizard (FE)** — 5 steps (patient → module → dynamic metadata form → upload → submit), drag-and-drop + camera capture, preview, upload progress, validation, quality-error handling.
      **AC:** E2E upload works on desktop and mobile viewport. **Dep:** T2.5
- [ ] **T2.8 Cases list + filters (FE)** — status/date/class/reviewer filters, pagination.
      **Dep:** T2.5

## Phase 3 — Module Framework, Skin and Brain MRI Inference

- [ ] **T3.0 Module framework (BE/ML)** — manifest spec (see PRD §8.1), module registry/loader, `BasePredictor`, `modules` + `org_modules` tables, per-module queues, JSON-Schema metadata validation, shared **module contract test suite**.
      **AC:** the Skin module loads purely from its manifest; `grep` shows no `if module == "skin"` in core code. **Dep:** T2.1
- [ ] **T3.0b Dynamic metadata form (FE)** — render the case metadata form from the module's JSON Schema (EN/AR labels, validation).
      **AC:** changing `schema.json` changes the form with no frontend code change. **Dep:** T3.0

- [ ] **T3.1 Final skin model + model card (ML)** — export best model (image + metadata), calibration (temperature scaling), per-class metrics, melanoma sensitivity, known limitations.
      **AC:** model file + `model_card.md` + SHA-256; metrics on held-out, leakage-free test set.
- [ ] **T3.2 Preprocessing module (ML)** — shared train/inference pipeline.
      **AC:** matches training output on reference images (golden test). **Dep:** T3.1
- [ ] **T3.3 Predictor + Grad-CAM (ML)** — `BasePredictor`, `SkinPredictor`, top-3, probabilities, heatmap PNG, uncertainty and malignant-alert logic.
      **AC:** unit tests for thresholds; heatmap generated < 2 s CPU. **Dep:** T3.2
- [ ] **T3.4 OOD / non-skin guard (ML)** — reject non-lesion images.
      **AC:** sample non-skin images return “unsupported image.” **Dep:** T3.3
- [ ] **T3.5 Model registry (BE)** — `model_versions` table, SHA check at load, admin activate endpoint (audited).
      **Dep:** T3.1
- [ ] **T3.6 Celery inference task (BE)** — route by module to its own queue/worker pool; `predictions` table, `POST /cases/{id}/analyze`, queue, retries (3, backoff), failure handling, heatmap upload to storage.
      **AC:** failed job doesn’t consume quota; duplicate click doesn’t double-run. **Dep:** T3.3, T3.5, T2.5
- [ ] **T3.7 Status delivery (BE/FE)** — polling endpoint + SSE stream.
      **Dep:** T3.6
- [ ] **T3.8 Result screen (FE)** — photo viewer (zoom/pan; MRI viewer is T3.14), heatmap slider, top-3 bars, risk colors, specialist banner, disclaimer, model version.
      **AC:** disclaimer always visible; RTL OK. **Dep:** T3.7
- [ ] **T3.9 Performance test (QA)** — 50 concurrent analyses.
      **AC:** p95 < 5 s on target hardware, or documented scaling plan. **Dep:** T3.6

### Brain MRI module (launch)

- [ ] **T3.10 Brain model input contract + model card (ML)** — document the model's exact input (2D slices vs 3D volume, required sequences e.g. T1/T1c/T2/FLAIR, size/orientation/normalization), class list (EN/AR), thresholds, metrics, limitations; write `manifest.yaml` + `schema.json`.
      **AC:** model card reviewed; golden input/output pair saved. **Dep:** T3.0
- [ ] **T3.11 DICOM/NIfTI ingest (BE)** — direct-to-storage resumable upload (≤ 500 MB), `.dcm`/`.zip`/NIfTI parsing with pydicom, `Modality=MR` check, series grouping, **DICOM tag de-identification**, burned-in text warning, zip-bomb/path-traversal protection.
      **AC:** malicious zip and non-MR DICOM rejected; no patient identifiers remain in stored derived data or logs. **Dep:** T2.3
- [ ] **T3.12 Series selection + conversion (BE/ML)** — auto-select series, order slices, normalize orientation/spacing, convert to model input, generate preview thumbnails.
      **Dep:** T3.11, T3.10
- [ ] **T3.13 BrainMriPredictor (ML)** — implements `BasePredictor`; per-slice/volume aggregation, top-3, uncertainty, high-risk alert from manifest, overlay generation; wrong-input (non-brain/non-MRI) guard.
      **AC:** passes the module contract suite. **Dep:** T3.12, T3.0
- [ ] **T3.14 MRI viewer (FE)** — Cornerstone3D/Niivue: slice scrolling, window/level, zoom, overlay toggle, short-lived signed URLs.
      **AC:** smooth with a 200-slice series on a mid-range laptop; RTL OK. **Dep:** T3.13
- [ ] **T3.15 Brain report template (BE)** — PDF with key slices, overlay, classes, disclaimer (EN/AR).
      **Dep:** T3.13, T4.3
- [ ] **T3.16 GPU worker pool + performance (OPS/QA)** — dedicated queue, concurrency settings, p95 < 20 s test, fallback behavior when GPU unavailable.
      **Dep:** T3.13

## Phase 4 — Clinician Review and Reports

- [ ] **T4.1 Reviews API (BE)** — confirm/override/inconclusive, histopathology field, role check (Clinician+ only), never overwrites prediction.
      **AC:** Staff role gets 403. **Dep:** T3.6
- [ ] **T4.2 Review panel (FE)** — decision form, final diagnosis picker, comments, history.
      **Dep:** T4.1, T3.8
- [ ] **T4.3 PDF report (BE)** — EN/AR templates, Arabic shaping + RTL, images + heatmap, org logo, disclaimer, signature block.
      **AC:** Arabic renders correctly (visual check); file < 2 MB. **Dep:** T4.1
- [ ] **T4.4 CSV export (BE/FE)** — filtered case export (Clinic plan and above).
      **Dep:** T4.1
- [ ] **T4.5 Dashboard API + UI (BE/FE)** — KPIs, cases/day, class distribution, agreement rate, pending reviews, quota widget.
      **Dep:** T4.1
- [ ] **T4.6 Notifications (BE/FE)** — email + in-app “case ready for review,” bell UI.
      **Dep:** T3.6

## Phase 5 — Billing and Subscriptions (Local Gateway: Paymob, EGP)

- [ ] **T5.0 Gateway discovery + decision (Product/BIL)** — open a Paymob sandbox account; get written confirmation of: subscriptions module enabled, 3DS + MOTO integrations, EGP, fees/settlement, callback HMAC details, refund rules, sandbox test cards. Decide renewal mode (gateway-managed vs self-managed). Record in `docs/adr/billing-provider.md`.
      **AC:** ADR approved; sandbox credentials working.
- [ ] **T5.1 Payment abstraction (BIL)** — `PaymentProvider` protocol (create_checkout, verify_callback, inquire, charge_saved_method, refund, optional subscription ops, capabilities), `MockProvider`, `PaymobProvider`.
      **AC:** services depend only on the interface; the full billing flow runs end-to-end on `MockProvider`. **Dep:** T0.3, T5.0
- [ ] **T5.2 Plans + gateway setup (BIL)** — seed `plans` in EGP piastres (Starter/Clinic/Hospital, monthly/yearly) + add-on pack + module add-ons; create matching gateway plans if using gateway-managed subscriptions; document in `docs/billing.md`.
      **AC:** seed idempotent; IDs mapped. **Dep:** T5.1
- [ ] **T5.3 Models + token encryption (BIL)** — `plans`, `subscriptions`, `payment_methods`, `usage_records`, `invoices`, `payment_events`; Fernet encryption for card tokens with rotation support.
      **AC:** tokens never appear in logs or API responses (test). **Dep:** T1.1
- [ ] **T5.4 Checkout endpoint (BIL)** — `POST /billing/checkout`: create invoice + gateway order, return hosted-checkout URL, trial rules, Owner only.
      **AC:** non-owner gets 403; invoice created before redirect. **Dep:** T5.2, T5.3
- [ ] **T5.5 Callback handler (BIL)** — `POST /billing/webhook/{provider}`: constant-time HMAC verification, confirm via transaction inquiry, idempotent on transaction ID, single DB transaction; handle success, failure, refund/void, card-token-saved.
      **AC:** replayed callback is a no-op; bad HMAC → 400; recorded fixtures for each outcome. **Dep:** T5.3
- [ ] **T5.6 Card management (BIL/FE)** — change card via verification checkout, set default, delete; no token leaves the backend.
      **Dep:** T5.5
- [ ] **T5.7 Renewal engine (BIL)** — gateway-managed sync and/or self-managed scheduler (daily job, charge saved token, idempotency key per invoice, retry on day 0/+1/+3/+5, row locks).
      **AC:** two concurrent workers never double-charge; failure path sets `past_due`. **Dep:** T5.5, T5.6
- [ ] **T5.8 Manual / offline payment (BIL/BE)** — invoice + pay link/reference (bank transfer, Fawry reference, wallet), Super Admin “mark paid” with proof (audited), period extended on confirmation.
      **AC:** unpaid manual invoice never grants access beyond grace. **Dep:** T5.5
- [ ] **T5.9 Entitlements service (BIL)** — plan limits (seats, analyses, storage, features, modules), status → access rules (PRD §9.4), grace period, read-only mode.
      **AC:** table-driven tests for every status. **Dep:** T5.5
- [ ] **T5.10 Quota enforcement (BIL/BE)** — transactional check + increment on successful prediction; seat limit on invite; storage limit on upload; credits for add-ons; 80%/100% alerts.
      **AC:** concurrency test: 20 parallel requests at the limit never exceed it. **Dep:** T5.9, T3.6
- [ ] **T5.11 Free trial (BIL)** — 14 days, Starter limits, expiry job, reminder email.
      **Dep:** T5.9
- [ ] **T5.12 Plan change + cancellation (BIL)** — upgrade (charge prorated difference now), downgrade and cancel at period end.
      **AC:** proration math unit-tested. **Dep:** T5.7, T5.9
- [ ] **T5.13 Billing UI (FE)** — pricing page (monthly/yearly toggle, EGP), plan cards, current plan, usage meters, invoices (PDF), card management, upgrade/cancel, “Pay by bank transfer / Fawry” option, past-due banner, read-only messaging, AR/EN + RTL.
      **AC:** E2E in sandbox: success card activates the plan; declined card shows the failed state. **Dep:** T5.4, T5.6, T5.12
- [ ] **T5.14 Dunning (BIL)** — payment-failed emails/in-app alerts, 7-day grace, auto read-only, 90-day retention notice.
      **Dep:** T5.9
- [ ] **T5.15 Reconciliation job (BIL)** — nightly comparison of local state vs gateway transaction inquiry; alert on drift or missing callbacks.
      **Dep:** T5.5
- [ ] **T5.16 VAT + tax invoices (BIL/Product)** — VAT line items, sequential invoice numbers, Arabic/English invoice PDF, Egyptian e-invoicing requirements (**confirm with your accountant**).
      **Dep:** T5.4
- [ ] **T5.17 Module entitlements (BIL/BE)** — `org_modules` from plan + add-ons + pilot grants; backend checks module access on case creation and analysis; locked-module UX.
      **AC:** org without the module gets 403 on create/analyze; downgrade removes access at period end. **Dep:** T5.9, T3.0
- [ ] **T5.18 Module add-on billing (BIL)** — recurring price per module, `POST /billing/module-checkout`, callbacks sync `org_modules`, cancel handling.
      **Dep:** T5.17, T5.7
- [ ] **T5.19 Refunds (BIL/BE)** — Super Admin refund/void through the provider, invoice updated, audited.
      **Dep:** T5.5

## Phase 6 — Admin Console

- [ ] **T6.1 Super Admin auth + API (BE)** — separate role, org list/search, suspend/reactivate, usage view, plan override.
      **Dep:** T5.9
- [ ] **T6.2 Module & model management UI/API (BE/FE)** — enable/disable modules per org, upload model, view metrics, activate/rollback (audited).
      **Dep:** T3.5
- [ ] **T6.3 Read-only impersonation (BE/FE)** — time-limited, banner, fully audited.
      **Dep:** T6.1
- [ ] **T6.4 Platform metrics (BE/FE)** — orgs, MRR (from our invoices), analyses/day, error rate.
      **Dep:** T6.1

## Phase 7 — Hardening and Compliance

- [ ] **T7.1 Security review (QA)** — OWASP ASVS L2 checklist, authz test sweep, file-upload fuzzing, header hardening (CSP, HSTS, X-Frame-Options), rate limits.
- [ ] **T7.2 Encryption (OPS)** — DB and bucket encryption at rest, TLS everywhere, field-level encryption for TOTP secrets.
- [ ] **T7.3 Backups + restore drill (OPS)** — daily backups, documented and **tested** restore.
- [ ] **T7.4 Observability (OPS)** — Sentry (PHI scrubbing verified), Prometheus metrics, dashboards, alerts (error rate, queue depth, webhook failures).
- [ ] **T7.5 Data lifecycle (BE)** — retention policy, export-my-data, delete-org flow, anonymized dataset export for retraining (consent-gated).
- [ ] **T7.6 Legal pack (Product)** — Terms of Service, Privacy Policy, DPA, patient-consent template (Arabic + English), Egyptian PDPL review, SaMD applicability review **for each module**.
- [ ] **T7.7 Accessibility pass (FE)** — WCAG 2.1 AA audit, keyboard navigation, screen-reader checks, Arabic RTL review.
- [ ] **T7.8 Load + chaos test (QA)** — 100 concurrent users, worker crash, Redis restart, gateway callback delay/duplicates.

## Phase 8 — Launch

- [ ] **T8.1 Production infrastructure (OPS)** — region selected, managed Postgres, storage, reverse proxy, secrets manager, domain, TLS.
- [ ] **T8.2 CD pipeline (OPS)** — staging auto-deploy, prod with approval, DB migration step, rollback plan.
- [ ] **T8.3 Payment gateway live mode (BIL)** — live merchant credentials, live 3DS/MOTO integrations, live callback URL + HMAC secret, token-encryption key in the secret manager, real low-value charge + refund test, first settlement check.
- [ ] **T8.4 Marketing site (FE)** — landing, pricing, FAQ, contact, legal pages.
- [ ] **T8.5 Clinical pilot (Product/ML)** — one partner clinic, written protocol, local validation set, collect agreement + histopathology data, weekly review.
- [ ] **T8.6 Runbooks + support (OPS)** — incident runbook, on-call, support inbox, user guide with photo-capture guidelines (AR/EN).
- [ ] **T8.7 Go-live checklist** — all P0/P1 tasks done, legal sign-off, backup restore verified, monitoring alerts tested.

## Phase 9 — Additional Specialties (repeat per module)

Use this template for every new specialty. Core code must **not** change.

- [ ] **T9.1 Scope + feasibility (Product/ML)** — clinical need, intended-use statement, dataset availability, target metrics, input type.
- [ ] **T9.2 Model + model card (ML)** — train/validate on patient-level splits, calibrate, local validation set, `docs/models/<code>.md`.
- [ ] **T9.3 Module package (ML/BE)** — `manifest.yaml`, `schema.json`, `preprocess.py`, `predictor.py`, `report.py`, tests.
      **AC:** passes the module contract suite (T3.0).
- [ ] **T9.4 Input adapter (BE)** — only if the input type is new (e.g., `dicom_2d`, `signal`, `wsi`).
- [ ] **T9.5 Viewer (FE)** — only if the viewer type is new.
- [ ] **T9.6 Billing (BIL)** — module add-on price/plan, `modules.provider_plan_addon`, plan inclusion (`standard`/`premium`).
- [ ] **T9.7 Security/QA** — cross-tenant tests, upload abuse tests, performance test on the module's worker pool.
- [ ] **T9.8 Legal + regulatory review (Product)** — intended use, device classification, consent text.
- [ ] **T9.9 Pilot → GA** — enable for pilot orgs via `org_modules`, collect agreement/ground-truth data, then set `status=live`.

**Candidate modules (to evaluate, not commitments):**

| Candidate                             | Input type        | Effort vs. core platform            |
| ------------------------------------- | ----------------- | ----------------------------------- |
| Chest X-ray                           | 2D DICOM / image  | Low (reuses photo + DICOM pipeline) |
| Bone / fracture X-ray                 | 2D DICOM / image  | Low                                 |
| Dental X-ray                          | 2D image          | Low                                 |
| Retinal fundus (diabetic retinopathy) | Photo             | Low                                 |
| Mammography                           | 2D DICOM (large)  | Medium                              |
| Ultrasound                            | Image / video     | Medium                              |
| CT (head/chest)                       | DICOM series      | Medium–High (reuses MRI pipeline)   |
| ECG                                   | Signal            | Medium (new adapter + viewer)       |
| Pathology slides                      | Whole-slide image | High (huge files, tiling)           |

---

## Suggested Order and Milestones

| Milestone                 | Phases  | Outcome                                                                   |
| ------------------------- | ------- | ------------------------------------------------------------------------- |
| **M1 — Walking skeleton** | 0, 1    | Register, log in, invite team, audited                                    |
| **M2 — Core product**     | 2, 3, 4 | Skin photo and brain MRI → AI result → clinician review → PDF             |
| **M3 — Monetization**     | 5       | Local-gateway (Paymob) subscriptions + quotas + trial                     |
| **M4 — Operable**         | 6, 7    | Admin console, security, backups, legal                                   |
| **M5 — Launch**           | 8       | Pilot clinic live on production                                           |
| **M6 — More specialties** | 9       | New modules through the module template (chest X-ray, fracture, retinal…) |

**Parallel tracks:** ML (T3.1–T3.4) can start immediately alongside Phase 0–1; Billing (T5.1–T5.3) can start once Phase 1 models exist.
