# TASKS.md — DermaGuard Demo Build

This is the active plan for a single-clinic skin demo. The longer platform backlog is preserved in [docs/long-term-roadmap.md](docs/long-term-roadmap.md); the broader product requirements remain in PRD.md.

## Demo scope

- One seeded clinic; login, role checks, saved cases, and clinician review remain in scope.
- Skin only for this demo. The two existing classifiers run in sequence after their class labels and preprocessing are validated.
- Use synthetic examples only. Do not use real patient images or identifying details.
- Keep security, file validation, and the “AI suggestion — requires clinician confirmation” wording.
- Defer billing, Paymob, self-service registration, invitations, email flows, MFA, multi-clinic admin, PDF/CSV exports, MRI, and other specialties.

## Phase 0 — Foundation

- [x] **T0.1 Repo + tooling (OPS)** — Monorepo layout, ignore rules, pre-commit, README, and one-command checks.
- [x] **T0.2 Docker Compose (OPS)** — Local Postgres, Redis, S3-compatible storage, and Mailpit.
- [x] **T0.3 Backend skeleton (BE)** — FastAPI app, settings, safe logging, request IDs, problem responses, health and readiness.
- [x] **T0.4 Database base (BE)** — Async SQLAlchemy, Alembic, UUID and UTC timestamp base.
- [x] **T0.5 Frontend shell (FE)** — Vite, React, TypeScript, Tailwind, shadcn-ready components, router, query client, theme toggle, and ten UI concepts.
- [x] **T0.6 English/Arabic UI (FE)** — i18next, language switch, RTL direction, and logical spacing.
- [x] **T0.7 CI checks (OPS)** — Backend/frontend lint, types, tests, build, and dependency audits.
- [x] **T0.8 API types (FE/BE)** — Generate TypeScript declarations from FastAPI OpenAPI.

## Phase D1 — Demo login and saved records

- [x] **D1.1 Demo login + roles (BE)** — Seed one clinic and demo users; implement login/logout and clinician/staff permissions. Hash passwords and keep tokens in the approved cookie/memory flow. No public registration or invite system.
      **AC:** Demo clinician can log in; unauthorized users cannot access saved cases or submit a review.
- [x] **D1.2 Minimal case records (BE)** — Add reversible models/migration for case, image metadata, prediction, and clinician review, scoped to the seeded clinic with tenant ownership checks.
      **AC:** Cases persist; a clinician decision is stored separately and never overwrites the model result.
- [x] **D1.3 Synthetic demo data (BE/QA)** — Provide fake account details and clearly fictional sample cases/images.
      **AC:** Fresh setup can be demonstrated without real patient data.

## Phase D2 — Skin model flow

- [x] **D2.1 Validate both model artifacts (ML)** — Confirm artifact-to-stage mapping, input size/color/scaling, class order, and output shape; write the model card and limitations. Do not claim unverified metrics.
      **AC:** Each model passes a synthetic/public-sample reference test; mapping and preprocessing are documented.
- [x] **D2.2 Skin inference module (ML/BE)** — Load both models once, run the benign/malignant stage then the cancer-type stage as appropriate, and return class probabilities and model versions. Run inference off the event loop and apply documented uncertainty handling.
      **AC:** Valid probabilities; safe failure path; output is always an AI suggestion requiring clinician confirmation.
- [x] **D2.3 Safe image intake (BE)** — Validate image bytes and dimensions, strip metadata, assign random storage keys, and use private local S3-compatible storage.
      **AC:** Reject malformed, oversized, and unsupported images; no user image is served from the frontend build/static directory.

## Phase D3 — Demo workflow UI

- [x] **D3.0 Interactive design gallery (FE)** — Replace the scaffolded UI with ten distinct workspaces using bundled synthetic records.
      **AC:** Every design has a direct URL, works on desktop and mobile, and supports English and Arabic. The gallery previews remain independent of the authenticated case workflow.
- [x] **D3.1 Case creation (FE/BE)** — Sign in, select a bundled synthetic skin image, enter only the demo metadata, and save the case to the clinic with its private image and queued prediction.
      **AC:** A submitted case appears in the saved case list with processing state.
- [x] **D3.2 Results + clinician review (FE/BE)** — Show both model stages, uncertainty state, model versions, and required disclaimer; add a separate clinician decision form.
      **AC:** Staff cannot review; clinician decisions are saved and shown separately from AI output.
- [x] **D3.3 Case history + dashboard (FE/BE)** — List/search the demo clinic’s saved cases and show review state with a lightweight overview.
      **AC:** Only the signed-in clinic can access its cases; no fabricated model performance metrics appear.

## Phase D4 — Demo-ready checks

- [x] **D4.1 End-to-end demo path (QA)** — Cover login → synthetic image upload → result → clinician review → saved history.
      **AC:** Playwright path passes using synthetic assets and the seeded demo account.
- [x] **D4.2 One-page run guide (OPS)** — Document Docker startup, backend/frontend startup, demo credentials, UI choice link, and shutdown steps.
      **AC:** A fresh developer can run the demo by following the guide.
- [x] **D4.3 Demo review (Product/ML/QA)** — Review wording, limitations, synthetic data labeling, and known model gaps before showing the demo.
      **AC:** No claim of diagnosis, clinical validation, regulatory approval, or unsupported accuracy is shown.

## Demo intake follow-up

- [x] **D5.1 Device photo and visit details (FE/BE)** — Upload a synthetic photo from the device, save the optional visit date and examining doctor per case, and open the clinic workspace directly.
      **AC:** Uploaded samples use private storage and the existing prediction queue. Visit details persist in the case, and old Designs links redirect to the workspace.
- [x] **D5.2 Specialty chooser and named patient records (FE/BE)** — Open the demo with an icon for each of 16 specialties, each with its own patient directory and case history.
      **AC:** Users add and select fictional patients by name and view their saved cases within the chosen specialty. Skin retains photo prediction. Other specialties save visit details. Existing synthetic Skin history stays accessible.
- [x] **D5.3 Sign-in before specialty selection (FE)** — Show the specialty chooser after sign-in from the demo home page.
      **AC:** The chooser appears after successful sign-in and closes on sign-out. Bookmarked specialty and case links still open their requested workspace after sign-in.

## Deferred until after the demo

Brain MRI prediction waits for the model artifact. Billing and Paymob, multi-clinic administration, self-service account flows, advanced reports, production deployment, regulatory review, and prediction for additional specialties remain in the long-term roadmap.
