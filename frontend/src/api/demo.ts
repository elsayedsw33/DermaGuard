import type { components, paths } from "./generated";

type Schemas = components["schemas"];
export type CaseDetail = Schemas["CaseDetail"];
export type CaseHistoryEntry = Schemas["CaseHistoryEntry"];
export type CaseImageUrl = Schemas["CaseImageUrl"];
export type CaseSummary = Schemas["CaseSummary"];
export type DemoCaseOptions = Schemas["DemoCaseOptions"];
export type DemoCaseSubmission = Schemas["DemoCaseSubmission"];
export type DemoSpecialty =
  paths["/api/v1/demo/specialties/{specialty}/patients"]["post"]["parameters"]["path"]["specialty"];
export type DemoPatientCreate = Schemas["DemoPatientCreate"];
export type PatientSummary = Schemas["PatientSummary"];
export type DemoCaseInput =
  | DemoCaseSubmission
  | (Schemas["DemoCaseIntake"] & { photo: File })
  | Schemas["DemoCaseIntake"];
export type DemoMetadataField = Schemas["DemoMetadataField"];
export type LoginRequest = Schemas["LoginRequest"];
export type PredictionSummary = Schemas["PredictionSummary"];
export type ReviewCreate = Schemas["ReviewCreate"];
export type ReviewSummary = Schemas["ReviewSummary"];
export type TokenResponse = Schemas["TokenResponse"];

const apiBase = (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "");
const apiRoot = apiBase.endsWith("/api/v1") ? apiBase : `${apiBase}/api/v1`;

export class ApiError extends Error {
  constructor(readonly status: number) {
    super(`Request failed (${status})`);
  }
}

async function request(path: string, options?: RequestInit) {
  const response = await fetch(`${apiRoot}${path}`, {
    credentials: "include",
    cache: "no-store",
    ...options,
  });
  if (!response.ok) throw new ApiError(response.status);
  return response;
}

function postJson(body: object, token?: string): RequestInit {
  return {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token && { Authorization: `Bearer ${token}` }),
    },
    body: JSON.stringify(body),
  };
}

export async function signIn(
  credentials: LoginRequest,
): Promise<TokenResponse> {
  return (await request("/auth/login", postJson(credentials))).json();
}

export async function signOut(session: TokenResponse) {
  const response = await request("/auth/logout", {
    method: "POST",
    headers: { "X-CSRF-Token": session.csrf_token },
  });
  if (response.status !== 204) throw new ApiError(response.status);
}

export async function getCaseOptions(
  token: string,
  specialty: DemoSpecialty,
  signal: AbortSignal,
): Promise<DemoCaseOptions> {
  return (
    await request(`/demo/cases/options?specialty=${specialty}`, {
      headers: { Authorization: `Bearer ${token}` },
      signal,
    })
  ).json();
}

export async function getCaseHistory(
  token: string,
  specialty: DemoSpecialty,
  signal: AbortSignal,
): Promise<CaseHistoryEntry[]> {
  return (
    await request(`/demo/cases/history?specialty=${specialty}`, {
      headers: { Authorization: `Bearer ${token}` },
      signal,
    })
  ).json();
}

export async function submitCase(
  token: string,
  specialty: DemoSpecialty,
  body: DemoCaseInput,
): Promise<CaseSummary> {
  if ("photo" in body) {
    const { photo, ...submission } = body;
    const form = new FormData();
    form.set("submission", JSON.stringify(submission));
    form.set("photo", photo);
    return (
      await request("/demo/cases/photo", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      })
    ).json();
  }
  const path =
    "sample_id" in body
      ? "/demo/cases"
      : `/demo/specialties/${specialty}/cases`;
  return (await request(path, postJson(body, token))).json();
}

export async function createDemoPatient(
  token: string,
  specialty: DemoSpecialty,
  body: DemoPatientCreate,
): Promise<PatientSummary> {
  return (
    await request(
      `/demo/specialties/${specialty}/patients`,
      postJson(body, token),
    )
  ).json();
}

function casePath(caseId: string) {
  return `/cases/${encodeURIComponent(caseId)}`;
}

export async function getCaseDetail(
  token: string,
  caseId: string,
  specialty: DemoSpecialty,
  signal: AbortSignal,
): Promise<CaseDetail> {
  return (
    await request(`${casePath(caseId)}?specialty=${specialty}`, {
      headers: { Authorization: `Bearer ${token}` },
      signal,
    })
  ).json();
}

export async function getCaseImageUrl(
  token: string,
  caseId: string,
  imageId: string,
  signal: AbortSignal,
): Promise<CaseImageUrl> {
  return (
    await request(
      `${casePath(caseId)}/images/${encodeURIComponent(imageId)}/url`,
      {
        headers: { Authorization: `Bearer ${token}` },
        signal,
      },
    )
  ).json();
}

export async function submitReview(
  token: string,
  caseId: string,
  body: ReviewCreate,
): Promise<ReviewSummary> {
  return (
    await request(`${casePath(caseId)}/review`, postJson(body, token))
  ).json();
}
