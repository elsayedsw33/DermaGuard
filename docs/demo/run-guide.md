# DermaGuard local demo

[Open the running demo](http://127.0.0.1:4173/) · [Open a fresh local run](http://127.0.0.1:5173/)

For a hosted synthetic walkthrough with both models, see the [Railway demo setup](railway.md).

For a temporary team walkthrough from this PC, use a Cloudflare Quick Tunnel pointed at the loopback listener for the password-protected demo. Use a separate database and image bucket with synthetic records. The proxy in `deploy/cloudflare/Caddyfile` forwards only signed image reads to storage. Set the API's `S3_SIGNED_READ_ENDPOINT` to the tunnel's HTTPS origin and use path-style addressing so the browser can load saved images. Stop the tunnel to take the link offline.

Use the running demo link if the preview is already up. For a fresh run, make sure ports `5173` and `8000` are free. Use the bundled synthetic records.

## Start the demo

Start Docker Desktop and have Python 3.13 and Node.js 24 available. Obtain `new_skin.2.keras` and `best_model_final.keras` from the project owner and put them in the repository root. The model card lists their hashes. [Skin model card](../models/skin.md)

Before starting the API and worker, copy `backend/.env.example` to `backend/.env` if needed and set the options for the models you have. Both prediction workflows use `DEMO_ACCESS_PLAN=paid_demo`.

- Skin v2 runs first with the default settings and sends its top Benign or Malignant group to the lesion-type model. [Skin model card](../models/skin.md)
- For Brain MRI, place `mri.keras` in the repository root and set `DEMO_MRI_ENABLED=true`. [Brain MRI model card](../models/brain_mri.md)

From the repository root in PowerShell, start Docker, initialize the database, and launch the API. Leave the terminal open.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up -d --wait
Set-Location backend
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt -r requirements-ml.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.seed_demo
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second PowerShell terminal at the repository root, start the prediction worker. Wait for `demo_prediction_worker_ready` before submitting a case.

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m app.workers.predictions
```

On Windows the local worker defaults to a single-threaded CPU configuration with oneDNN disabled. Environment overrides are available for benchmarking a different runtime.

In a third PowerShell terminal at the repository root, start the frontend and open the fresh local run link above.

```powershell
Set-Location frontend
npm ci
npm run dev
```

## Sign in and run a case

Choose **Sign up** on the sign-in page to open the clinic registration preview. The preview uses fictional details. Select **Sign in** to return to the seeded demo accounts below.

| Role      | Demo email                        | Example password          |
| --------- | --------------------------------- | ------------------------- |
| Clinician | `clinician@demo.dermaguard.local` | `DemoClinician!ChangeMe1` |
| Staff     | `staff@demo.dermaguard.local`     | `DemoStaff!ChangeMe1`     |
| Clinic admin | `admin@demo.dermaguard.local` | `DemoClinicAdmin!ChangeMe1` |
| Second clinician | `clinician2@demo.dermaguard.local` | `DemoClinician2!ChangeMe1` |

Use your existing seeded password if it differs from the example. Sign in as the clinician, choose **Skin**, open **New case**, and select **Omar Selim**. Choose **Upload a photo**, attach a synthetic image, add fictional visit details if needed, and save. Open the patient's name in **Case history** to see the visit and prediction. Local CPU inference can take a few minutes. Save a clinician review and find the case under **Reviewed**.

Use **All specialties** to switch workspaces. Each specialty has its own fictional patient directory and visit history. In **Brain MRI**, open **New case**, add a fictional patient, and select **Upload an MRI slice** to choose a synthetic or public-dataset JPEG or PNG slice. Assign the reviewing doctor to Brain MRI in **Clinic administration**. A visit can also be saved without an image.

To save a visit for a new fictional patient, open **New case** and choose **Add patient** beside **Patient name**. Enter the name and select **Add patient** again. The new record is selected for the visit.

Under **Visit details**, enter a short **Visit summary** and the **Doctor’s prescription** if available. Use fictional text. After saving, open the case to read the notes, or expand **Visit notes** on the patient's timeline.

On a saved case, a doctor assigned to that specialty can select **Edit visit notes** to add or revise the summary and prescription. Select **Save visit notes** to record the changes separately from the clinician decision. Clinic staff can read the saved case and its notes from the case history or patient timeline.

Open **Patients** from the clinic sidebar to find all fictional patients in the clinic. Select a name to see visits from every specialty, ordered by visit date when recorded. Choose a specialty on the timeline to start a case with that same patient selected. **Add patient** warns when a name matches an existing clinic patient, ignoring capitalization and extra spaces. Patients who share a name can still have separate records and individual references. On desktop, use the menu button to switch between full labels and the compact icon rail. On narrow screens, select **Clinic menu** to open the navigation.

Sign in with the clinic admin account and open **Clinic administration** to assign doctors. Choose a specialty and check one or more doctors. Only those doctors can save reviews, including **Accept case** and **Decline case** for record-only visits. The initial seed assigns the first demo clinician to Skin. To add the admin and second clinician to an existing local demo, add their `DEMO_CLINIC_ADMIN_*` and `DEMO_SECOND_CLINICIAN_*` settings from `.env.example`, then run `alembic upgrade head` and `python -m app.seed_demo` again.

Under **Clinic administration → Specialty visibility**, check the specialty cards you want to show and select **Save specialties**. This setting applies to the clinic home screen. Historical cases and clinician assignments remain accessible.

To move a case out of the active list, sign in with the main clinic account, open the case, and confirm **Delete case**. Wait for any model processing to finish before archiving. Select **Archived** in Case history to reopen the case. The original visit, images, model result, and review remain available, and the audit log records who archived the case and when.

When presenting the result, describe the percentages as raw model scores on a synthetic image and the review as a practice decision. Clinical performance is unverified. The lesion-type label order awaits independent verification.

## Shut down

Select **Sign out** at the bottom of the clinic sidebar. On mobile, open the clinic menu first. Press `Ctrl+C` in the frontend, worker, and API terminals. For a background launch, use the **Command line** column in Task Manager’s **Details** tab to identify this demo’s Vite, Uvicorn, and `app.workers.predictions` processes, then end their process trees. Run the command below from the repository root to stop the demo containers and keep the saved cases and images.

```powershell
docker compose stop
```
