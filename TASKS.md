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
- [x] **D5.4 Skin disease group classifier (ML/FE/QA)** — Review the supplied six-class artifact and add an opt-in disease-first profile for the synthetic demo.
      **AC:** The broad model runs at 512 × 512. A top malignant result triggers the existing 300 × 300 malignancy model, and agreement triggers the lesion-type model. Scores, versions, and skipped stages appear in saved results. The default profile and previous predictions keep their behavior.
- [x] **D5.5 Specialty chooser polish and patient creation during case intake (FE)** — Feature Skin with a dermatology icon and make patient creation available inside New case.
      **AC:** All specialty links work in the responsive layout. A newly added patient is selected in New case, and the other case fields retain their values.
- [x] **D5.6 Consistent specialty cards (FE)** — Give all 16 specialties equal-sized cards in a single grid. Keep Skin's photo-prediction label and dermatology icon.
- [x] **D5.7 Clinic doctor assignments and case decisions (FE/BE)** — Let the clinic administrator assign multiple doctors to a specialty. Assigned clinicians can accept or decline cases in that specialty.
      **AC:** The API rejects non-admin assignment changes and reviews by unassigned clinicians. Revocation takes effect for existing sessions. Both decisions persist, including for cases without model predictions.
- [x] **D5.8 Pricing, subscription preview, and Free access (BIL/FE/BE)** — Compare draft EGP plans and show current demo access separately from plan previews. Enforce the configurable provisional Free allowance for saved photos with model execution reserved for paid access.
      **AC:** Monthly and yearly plan choices persist through sign-in. Free saves photos without queuing predictions, rejects additions over its allowance, and accepts cases without photos. Paid demo access can queue predictions.
- [x] **D5.9 Skin v2 replacement check (ML/QA)** — Pin and verify the supplied six-class artifact in the disease-first demo profile.
      **AC:** Skin v2 runs with notebook preprocessing, saves its model version, and retains the previous malignancy and lesion-type routing rules.
- [x] **D5.10 Brain MRI slice demo (ML/BE/FE/QA)** — Wire the supplied 2D slice classifier into the Brain MRI workspace.
      **AC:** Private JPEG and PNG intake, paid prediction, versioned results, and assigned clinician review work locally. Records can still be saved without an image.
- [x] **D5.11 Connected clinic patient directory and specialty visibility (BE/FE/QA)** — Reuse clinic patient identities across specialty visits and let the clinic administrator choose which home-screen specialty cards are visible.
      **AC:** A patient's timeline includes their visits across specialties. Staff can reuse that patient in a new specialty. Visibility is saved per clinic by an administrator, and hidden cards do not filter historical visits. Existing patient IDs and case links remain valid.
- [x] **D5.12 Clinic navigation sidebar (FE/QA)** — Move the clinic links into a signed-in sidebar with shortcuts for authorized administrators.
      **AC:** Patients, specialties, and subscription are available from the sidebar. Administrators can jump to specialty visibility and doctor assignments. The menu collapses on narrow screens and works in English and Arabic.
- [x] **D5.13 Expandable desktop sidebar (FE/QA)** — Give the signed-in workspace a desktop sidebar toggle.
      **AC:** Collapsing the sidebar widens the workspace, and the keyboard-accessible toggle reopens it. The narrow-screen menu works independently in English and Arabic.
- [x] **D5.14 Dark clinic navigation rail (FE/QA)** — Restyle the sidebar with grouped icon navigation and a distinct active state.
      **AC:** Expanded rows show icons and labels. The collapsed rail keeps all authorized shortcuts clickable, and the mobile menu works independently in English and Arabic.
- [x] **D5.15 Sidebar sign out (FE/QA)** — Move the sign-out action to the bottom of the navigation rail.
      **AC:** Sign out appears only in the sidebar and works in the expanded view, icon-only rail, and mobile menu.
- [x] **D5.16 Visit summaries and prescriptions (BE/FE/QA)** — Save an optional visit summary and doctor's prescription on each demo case.
      **AC:** Saved notes appear in case details and the clinic patient timeline. The intake fields work with or without photo input, in English and Arabic. Earlier visits remain readable, and notes stay out of model inputs.
- [x] **D5.17 Edit visit notes on saved cases (BE/FE/QA)** — Allow assigned doctors to edit the summary and prescription on a saved case.
      **AC:** Staff can view all cases in their clinic. Only currently assigned clinicians can change saved notes or submit a review. Changes appear on the patient timeline, are audited, and preserve the clinical review and model output. Stale edits cannot overwrite newer notes.
- [x] **D5.18 Sign-up page preview (FE/QA)** — Show the proposed clinic-owner registration form as a public preview.
      **AC:** Sign-in links to `/register`, and the preview links back to sign-in. Fictional fields and the disabled submission are clearly labeled in English and Arabic on desktop and mobile.
- [x] **D5.19 Pre-push cleanup and defensive review (FE/BE/QA)** — Remove retired design-gallery files and local test output, keep fixtures and current workflow tests, and verify the source and dependency checks.
- [x] **D5.20 Railway synthetic demo packaging (OPS/QA)** — Package the protected web service, private API and model worker. Verify the case page updates in place when inference completes.
- [x] **D5.21 Audited case archive (BE/FE/QA)** — Let the main clinic account move saved cases into Archived history with confirmation. Preserve the case, linked images, model output, visit details, and review. Record one `case.archive` event and reject unauthorized or cross-clinic requests.
- [x] **D5.22 Direct Skin v2 lesion typing (ML/QA)** — Run Skin v2 for each skin photo. Route its top Benign or Malignant group directly to the lesion-type model and preserve the stored results from earlier predictions.
- [x] **D5.23 Remove sample-image choices (FE/QA)** — Remove the two Skin sample options from case intake and keep photo upload available.

- [x] **D5.25 Scan bundle pricing (BIL/FE/QA)** — Show the five EGP scan bundles and per-scan prices, the annual 10% increase, and the planned one-time trial of two scans per verified clinic.
      **AC:** The English and Arabic pricing pages use the same catalog, and selected bundle details persist through demo sign-in.
- [x] **D5.26 Scan bundle features (BIL/FE/QA)** — Show bundle totals, scan counts, storage, user seats where specified, and clinic features on both pricing views. Remove the per-scan prices and pricing notes from these views.

- [x] **D5.27 Patient data in API error logs (BE)** — Redact exception messages and tracebacks from Uvicorn exception records.
      **AC:** Unexpected API errors produce a generic response and a request ID for log correlation. Neither application nor Uvicorn logs include the fictional clinical values carried by a test exception or its cause.

## Deferred until after the demo

Full Brain MRI study ingestion and viewing, live checkout and renewals, multi-clinic administration, self-service account flows, advanced reports, production deployment, regulatory review, and prediction for additional specialties remain in the long-term roadmap.
