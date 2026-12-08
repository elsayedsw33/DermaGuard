import {
  bucket,
  defineRailway,
  github,
  postgres,
  preserve,
  project,
  service,
  volume,
} from "railway/iac";

export default defineRailway(() => {
  const database = postgres("postgres");
  const images = bucket("images", { region: "ams" });
  const models = volume("demo-models", { sizeMB: 1536 });
  const source = github("elsayedsw33/DermaGuard", { branch: "main" });
  const modelDemo = {
    APP_ENV: "development",
    DEMO_ACCESS_PLAN: "paid_demo",
    DEMO_PREDICTION_PROFILE: "disease_first",
    DEMO_MRI_ENABLED: "true",
    DEMO_ORG_SLUG: "demo-clinic",
    S3_ENDPOINT: "${{images.ENDPOINT}}",
    S3_BUCKET: "${{images.BUCKET}}",
    S3_REGION: "${{images.REGION}}",
    S3_ADDRESSING_STYLE: "virtual",
    S3_ACCESS_KEY: "${{images.ACCESS_KEY_ID}}",
    S3_SECRET_KEY: "${{images.SECRET_ACCESS_KEY}}",
  };

  const api = service("api", {
    source,
    healthcheck: "/health",
    healthcheckTimeout: 60,
    env: {
      ...modelDemo,
      RAILWAY_DOCKERFILE_PATH: "deploy/railway/api.Dockerfile",
      PORT: "8000",
      SECURE_COOKIES: "true",
      DATABASE_URL: preserve(),
      SECRET_KEY: preserve(),
      CORS_ORIGINS: preserve(),
    },
  });

  const worker = service("worker", {
    source,
    volumeMounts: { "/models": models },
    env: {
      ...modelDemo,
      RAILWAY_DOCKERFILE_PATH: "deploy/railway/worker.Dockerfile",
      DATABASE_URL: preserve(),
    },
  });

  const web = service("web", {
    source,
    healthcheck: "/healthz",
    healthcheckTimeout: 60,
    env: {
      RAILWAY_DOCKERFILE_PATH: "deploy/railway/web.Dockerfile",
      PORT: "8080",
      DEMO_GATE_USERNAME: preserve(),
      DEMO_GATE_PASSWORD_HASH: preserve(),
    },
  });

  return project("dermaguard-demo", {
    resources: [database, images, models, api, worker, web],
  });
});
