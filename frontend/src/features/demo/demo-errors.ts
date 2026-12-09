import { ApiError } from "../../api/demo";

export function errorKey(error: unknown, signingIn = false) {
  if (error instanceof ApiError) {
    if (error.problemType === "urn:dermaguard:photo-limit")
      return "demo.billing.noMorePhotos";
    if (error.problemType === "urn:dermaguard:visit-notes-conflict")
      return "demo.visit.conflict";
    if (error.problemType === "urn:dermaguard:case-processing")
      return "demo.archive.processing";
    if (error.status === 401 && signingIn) return "demo.invalidLogin";
    if (error.status === 404) return "demo.unavailable";
    if (error.status === 409) return "demo.conflict";
    if (error.status === 413) return "demo.photoTooLarge";
    if (error.status === 415) return "demo.invalidPhoto";
    if (error.status === 422) return "demo.invalidSubmission";
    if (error.status === 429) return "demo.rateLimited";
  }
  return "demo.requestFailed";
}
