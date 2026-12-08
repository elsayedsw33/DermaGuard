# DermaGuard on Railway

This setup is for a private demonstration with synthetic records and images. It uses a new demo database and an image bucket. Production use requires separate security, privacy, and clinical validation.

## Services

Link the Railway CLI to a dedicated new demo project. From the repo root, run `npm ci` to install the Infrastructure as Code SDK and preview with `railway config plan`. Apply the reviewed configuration with `railway config apply`. The project configuration is in `.railway/railway.ts`. It provisions PostgreSQL, a private image bucket, and a 1.5 GB worker volume. Preview a plan only against the dedicated demo project. On Windows, put the Railway CLI on `PATH` so the SDK can check its version during planning and applying.

| Service | Dockerfile | Network |
| --- | --- | --- |
| `api` | `deploy/railway/api.Dockerfile` | Private, port `8000` |
| `worker` | `deploy/railway/worker.Dockerfile` | Private, one replica |
| `web` | `deploy/railway/web.Dockerfile` | HTTPS domain through Railway |

The web service serves the built React app and proxies `/api/v1/*` to the private API. The proxy preserves the same browser origin for demo API requests and cookies. The web page has a separate presentation password. The application still checks the demo account login and role for clinic records.

## Initialize the fresh database

1. Use a temporary private setup service built from `deploy/railway/api.Dockerfile`. Give it the PostgreSQL setup connection URL in `DATABASE_URL`, using the `postgresql+asyncpg://` scheme. Set `APP_ENV=development` and fresh values for the `DEMO_*_EMAIL` and `DEMO_*_PASSWORD` accounts you want to seed.
2. On that setup service, run `python -m alembic upgrade head`, followed by `python -m app.seed_demo`. For the full presentation, seed the clinician, staff, and clinic admin accounts. Use the Clinic administration screen to assign a clinician to Brain MRI if you want to demonstrate MRI review.
3. After the migration, run `deploy/railway/runtime-roles.sql` with `psql` over a private connection as the setup role. Supply two different generated passwords in `DG_API_DB_PASSWORD` and `DG_WORKER_DB_PASSWORD` to that process. This creates and grants the restricted `dermaguard_api` and `dermaguard_worker` logins. Keep the setup credentials in the temporary setup service.
4. Set `DATABASE_URL` for each runtime service with its own restricted login on the private PostgreSQL host. The API and worker reject bootstrap and `BYPASSRLS` roles. Keep the setup service private and idle once initialization is complete.

## Runtime variables

The project configuration sets the model modes and connects the image bucket. Preserve the variables below when supplying service secrets in Railway.

| Variable | Value |
| --- | --- |
| `APP_ENV` | `development` for the synthetic demo endpoints |
| `DEMO_ACCESS_PLAN` | `paid_demo` |
| `DEMO_PREDICTION_PROFILE` | `disease_first` |
| `DEMO_MRI_ENABLED` | `true` |
| `DEMO_ORG_SLUG` | Match the synthetic clinic seeded in the setup service |
| `DATABASE_URL` | Restricted PostgreSQL connection URL for that service |
| `S3_ENDPOINT` | Private bucket's HTTPS endpoint |
| `S3_BUCKET` | Actual S3 bucket name |
| `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_REGION` | Bucket credentials and region |
| `S3_ADDRESSING_STYLE` | `virtual` for new Railway buckets |

Set `PORT=8000`, `SECURE_COOKIES=true`, and a generated `SECRET_KEY` of at least 32 characters on `api`. Set `CORS_ORIGINS` to the web service’s HTTPS origin. Set `DEMO_GATE_USERNAME` and `DEMO_GATE_PASSWORD_HASH` on `web`. Generate the bcrypt hash interactively with Caddy so the presentation password stays out of the repo. The default proxy target is `http://api.railway.internal:8000`.

## Private model files

Mount a volume at `/models` on `worker`. Upload the four files to that volume over the authenticated Railway CLI or another private transfer authorized by the project owner. The worker runs as UID `10001`, which needs read access to the files and execute access to the directory.

- `new_skin.2.keras`
- `benign_&_malignant_model.keras`
- `best_model_final.keras`
- `mri.keras`

The worker checks the model hashes and fails startup if a selected model cannot load. Wait for `demo_prediction_worker_ready` in the worker log. The model weights and training notebooks belong outside Git and the Docker build context.

The four files occupy about 938 MiB, and the local model process peaked at about 3.1 GiB of resident memory. Allow about 4 GiB for the worker initially and verify its actual memory use on Railway. Before provisioning, check the workspace's effective limits for four services, a 1.5 GB worker volume in addition to the database volume, and at least 4 GiB of worker memory. Railway's `subscriptionPlanLimit` workspace API field reports these limits. The full stack exceeds the Free tier's limits, and the workspace's effective limits may differ from those listed for its plan. [Railway Free plan limits](https://docs.railway.com/pricing/free-plan)

## Share and verify

Generate a domain for `web` in Railway Networking. Open it in a fresh browser session and complete the presentation gate and app sign-in. Save a synthetic Skin case, open it while the prediction is queued, and wait for the result on the same page. Repeat in Brain MRI with a synthetic or approved public-dataset slice. Open the patient history after clinician review to verify persistence. Share the web URL and pass the demo credentials to your teammate privately.

[Railway Infrastructure as Code](https://docs.railway.com/infrastructure-as-code) · [Railway variables](https://docs.railway.com/variables) · [Railway volumes](https://docs.railway.com/volumes)
