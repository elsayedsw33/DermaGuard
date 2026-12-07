# DermaGuard local demo

[Open the running demo](http://127.0.0.1:4173/) · [Open a fresh local run](http://127.0.0.1:5173/)

Use the running demo link if the preview is already up. For a fresh run, make sure ports `5173` and `8000` are free. Use the bundled synthetic records.

## Start the demo

Start Docker Desktop and have Python 3.13 and Node.js 24 available. Obtain `benign_&_malignant_model.keras` and `best_model_final.keras` from the project owner and put them in the repository root. The model card lists their hashes. [Skin model card](../models/skin.md)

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

In a third PowerShell terminal at the repository root, start the frontend and open the fresh local run link above.

```powershell
Set-Location frontend
npm ci
npm run dev
```

## Sign in and run a case

| Role      | Demo email                        | Example password          |
| --------- | --------------------------------- | ------------------------- |
| Clinician | `clinician@demo.dermaguard.local` | `DemoClinician!ChangeMe1` |
| Staff     | `staff@demo.dermaguard.local`     | `DemoStaff!ChangeMe1`     |

Use your existing seeded password if it differs from the example. Sign in as the clinician, choose **Skin**, open **New case**, and select **Omar Selim**. Choose **Upload a photo** or **Sample 02**, add fictional visit details if needed, and save. Open the patient's name in **Case history** to see the visit and prediction. Local CPU inference can take a few minutes. Save a clinician review and find the case under **Reviewed**.

Use **All specialties** to switch workspaces. Each specialty has its own fictional patient directory and visit history. Skin supports photo prediction in this demo.

When presenting the result, describe the percentages as raw model scores on a synthetic image and the review as a practice decision. Clinical performance is unverified. The lesion-type label order awaits independent verification.

## Shut down

Sign out and press `Ctrl+C` in the frontend, worker, and API terminals. For a background launch, use the **Command line** column in Task Manager’s **Details** tab to identify this demo’s Vite, Uvicorn, and `app.workers.predictions` processes, then end their process trees. Run the command below from the repository root to stop the demo containers and keep the saved cases and images.

```powershell
docker compose stop
```
