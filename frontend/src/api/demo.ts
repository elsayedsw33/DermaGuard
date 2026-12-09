import type { components, paths } from "./generated";

type Schemas = components["schemas"];
export type CaseDetail = Schemas["CaseDetail"];
export type CaseHistoryEntry = Schemas["CaseHistoryEntry"];
export type CaseImageUrl = Schemas["CaseImageUrl"];
export type CaseSummary = Schemas["CaseSummary"];
export type DemoCaseOptions = Schemas["DemoCaseOptions"];
export type DemoVisitDetails = Schemas["DemoVisitDetails"];
export type VisitNotes = Schemas["VisitNotes"];
export type VisitNotesUpdate = Schemas["VisitNotesUpdate"];
export type DemoSpecialty =
  paths["/api/v1/demo/specialties/{specialty}/patients"]["post"]["parameters"]["path"]["specialty"];
export type DemoPatientCreate = Schemas["DemoPatientCreate"];
export type PatientSummary = Schemas["PatientSummary"];
export type PatientTimeline = Schemas["PatientTimeline"];
export type SpecialtyVisibility = Schemas["SpecialtyVisibility"];
export type DemoCaseInput = Schemas["DemoCaseIntake"] & { photo?: File };
export type DemoMetadataField = Schemas["DemoMetadataField"];
export type LoginRequest = Schemas["LoginRequest"];
export type PredictionSummary = Schemas["PredictionSummary"];
export type ReviewCreate = Schemas["ReviewCreate"];
export type ReviewSummary = Schemas["ReviewSummary"];
export type TokenResponse = Schemas["TokenResponse"];
export type ClinicDoctor = Schemas["ClinicDoctor"];
export type PricingPlan = Schemas["PricingPlan"];

const apiBase = (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "");
const apiRoot = apiBase.endsWith("/api/v1") ? apiBase : `${apiBase}/api/v1`;

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly problemType?: string,
  ) {
    super(`Request failed (${status})`);
  }
}

async function request(path: string, options?: RequestInit) {
  const response = await fetch(`${apiRoot}${path}`, {
    credentials: "include",
    cache: "no-store",
    ...options,
  });
  if (!response.ok) {
    const problem: unknown = response.headers
      .get("content-type")
      ?.includes("application/problem+json")
      ? await response.json().catch(() => null)
      : null;
    const problemType =
      problem &&
      typeof problem === "object" &&
      "type" in problem &&
      typeof problem.type === "string"
        ? problem.type
        : undefined;
    throw new ApiError(response.status, problemType);
  }
  return response;
}

export async function getPricingCatalog(
  signal?: AbortSignal,
): Promise<Schemas["PricingCatalog"]> {
  return (await request("/billing/plans", { signal })).json();
}

export async function getBillingPreview(
  token: string,
  signal?: AbortSignal,
): Promise<Schemas["BillingPreview"]> {
  return (
    await request("/billing/status", {
      headers: { Authorization: `Bearer ${token}` },
      signal,
    })
  ).json();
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

export async function getClinicPatients(
  token: string,
  signal: AbortSignal,
): Promise<PatientSummary[]> {
  return (
    await request("/demo/patients", {
      headers: { Authorization: `Bearer ${token}` },
      signal,
    })
  ).json();
}

export async function addClinicPatient(
  token: string,
  patient: DemoPatientCreate,
): Promise<PatientSummary> {
  return (await request("/demo/patients", postJson(patient, token))).json();
}

export async function getPatientTimeline(
  token: string,
  patientId: string,
  signal: AbortSignal,
): Promise<PatientTimeline> {
  return (
    await request(`/demo/patients/${encodeURIComponent(patientId)}/timeline`, {
      headers: { Authorization: `Bearer ${token}` },
      signal,
    })
  ).json();
}

export async function getSpecialtyVisibility(
  token: string,
  signal: AbortSignal,
): Promise<SpecialtyVisibility> {
  return (
    await request("/demo/specialty-visibility", {
      headers: { Authorization: `Bearer ${token}` },
      signal,
    })
  ).json();
}

export async function saveSpecialtyVisibility(
  token: string,
  value: SpecialtyVisibility,
): Promise<SpecialtyVisibility> {
  return (
    await request("/demo/specialty-visibility", {
      ...postJson(value, token),
      method: "PUT",
    })
  ).json();
}

const clinicAdminPath = "/clinic/review-admin";

export async function getReviewAdminAccess(
  token: string,
  signal?: AbortSignal,
): Promise<Schemas["ReviewAdminAccess"]> {
  return (
    await request(`${clinicAdminPath}/access`, {
      headers: { Authorization: `Bearer ${token}` },
      signal,
    })
  ).json();
}

export async function getClinicDoctors(
  token: string,
  signal?: AbortSignal,
): Promise<ClinicDoctor[]> {
  return (
    await request(`${clinicAdminPath}/doctors`, {
      headers: { Authorization: `Bearer ${token}` },
      signal,
    })
  ).json();
}

export async function setDoctorAssignment(
  token: string,
  doctorId: string,
  specialty: DemoSpecialty,
  assigned: boolean,
): Promise<Schemas["AssignmentStatus"]> {
  return (
    await request(
      `${clinicAdminPath}/doctors/${encodeURIComponent(doctorId)}/specialties/${specialty}`,
      { ...postJson({ assigned }, token), method: "PUT" },
    )
  ).json();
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
  const { photo, ...submission } = body;
  if (photo) {
    const form = new FormData();
    form.set("submission", JSON.stringify(submission));
    form.set("photo", photo);
    return (
      await request(`/demo/cases/photo?specialty=${specialty}`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        body: form,
      })
    ).json();
  }
  return (
    await request(
      `/demo/specialties/${specialty}/cases`,
      postJson(submission, token),
    )
  ).json();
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

export async function archiveCase(
  token: string,
  caseId: string,
): Promise<void> {
  await request(`/cases/${encodeURIComponent(caseId)}`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` },
  });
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

export async function updateCaseVisitNotes(
  token: string,
  caseId: string,
  body: VisitNotesUpdate,
): Promise<VisitNotes> {
  return (
    await request(`${casePath(caseId)}/visit-notes`, {
      ...postJson(body, token),
      method: "PUT",
    })
  ).json();
}
