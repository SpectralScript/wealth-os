import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson } from "./core";

export type AdmissionRequest = OpenApiSchemas["AdmissionStudyRequest-Input"];
export type AdmissionRead = OpenApiSchemas["AdmissionStudyRead"];
export type AdmissionBase = OpenApiSchemas["AdmissionBase"];
export type AdmissionValuationSeed = OpenApiSchemas["AdmissionValuationSeed"];

export function fetchAdmissionExample(token: string) {
  return getJson<OpenApiSchemas["AdmissionStudyRequest-Output"]>("/api/v1/portfolio-risks/simulations/example", token);
}

export function fetchAdmissionSeed(token: string, base: AdmissionBase, signal: AbortSignal) {
  const query = new URLSearchParams(base);
  return getJson<AdmissionValuationSeed>(`/api/v1/portfolio-risks/simulations/valuation?${query}`, token, signal);
}

export function submitAdmission(token: string, payload: AdmissionRequest) {
  return postJson<AdmissionRead, AdmissionRequest>("/api/v1/portfolio-risks/simulations", payload, token);
}
