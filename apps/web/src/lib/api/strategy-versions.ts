import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson, putJson } from "./core";

export type StrategyDirectory = OpenApiSchemas["StrategyDirectoryRead"];
export type StrategyVersion = OpenApiSchemas["StrategyVersionRead"];

export function fetchStrategyDirectory(token: string, offset: number, signal?: AbortSignal) {
  return getJson<StrategyDirectory>(`/api/v1/strategy-versions?offset=${offset}`, token, signal);
}

export function registerStrategyVersion(token: string, artifactId: string) {
  return postJson<StrategyVersion, OpenApiSchemas["StrategyRegistration"]>(
    "/api/v1/strategy-versions", { artifact_id: artifactId }, token,
  );
}

export function setStrategyAvailability(token: string, version: StrategyVersion) {
  return putJson<StrategyVersion, OpenApiSchemas["StrategyAvailabilityUpdate"]>(
    `/api/v1/strategy-versions/${encodeURIComponent(version.id)}/availability`,
    { enabled: !version.enabled, revision: version.revision }, token,
  );
}

export type ModelDecision = OpenApiSchemas["ModelDecisionRead"];
export type ModelDecisionCommand = OpenApiSchemas["ModelDecisionCommand"];

export function fetchModelDecisions(token: string, id: string, before: string, signal: AbortSignal) {
  return getJson<OpenApiSchemas["ModelDecisionPage"]>(
    `/api/v1/strategy-versions/${encodeURIComponent(id)}/model-decisions?${before ? `before=${encodeURIComponent(before)}` : ""}`,
    token, signal,
  );
}

export function saveModelDecision(token: string, id: string, body: ModelDecisionCommand) {
  return postJson<ModelDecision, ModelDecisionCommand>(
    `/api/v1/strategy-versions/${encodeURIComponent(id)}/model-decisions`, body, token,
  );
}

export type StrategyEvidence = OpenApiSchemas["StrategyEvidenceRead"];
export type StrategyEvidenceCommand = OpenApiSchemas["StrategyEvidenceCommand"];
export type StrategyResearchRoute = OpenApiSchemas["StrategyResearchRoute"];

export function fetchStrategyResearchRoute(token: string, signal?: AbortSignal) {
  return getJson<StrategyResearchRoute>("/api/v1/strategy-versions/research-route", token, signal);
}

export function fetchStrategyEvidence(token: string, id: string, before: string, signal: AbortSignal) {
  return getJson<StrategyEvidence>(
    `/api/v1/strategy-versions/${encodeURIComponent(id)}/evidence-review${before ? `?before=${encodeURIComponent(before)}` : ""}`,
    token, signal,
  );
}

export function saveStrategyEvidence(token: string, id: string, body: StrategyEvidenceCommand) {
  return putJson<StrategyEvidence, StrategyEvidenceCommand>(
    `/api/v1/strategy-versions/${encodeURIComponent(id)}/evidence-review`, body, token,
  );
}

export type CertificationPlan = OpenApiSchemas["CertificationPlan"];
export type CertificationRegistration = OpenApiSchemas["CertificationRegistration"];
export type CertificationSubmission = OpenApiSchemas["CertificationSubmission"];
export type CertificationFinding = OpenApiSchemas["CertificationFinding"];

export function fetchCertificationExample(token: string, id: string) {
  return getJson<CertificationFinding>(
    `/api/v1/strategy-versions/${encodeURIComponent(id)}/certification/example`, token,
  );
}

export function registerCertification(token: string, id: string, plan: CertificationPlan) {
  return putJson<CertificationRegistration, CertificationPlan>(
    `/api/v1/strategy-versions/${encodeURIComponent(id)}/certification/plan`, plan, token,
  );
}

export function submitCertification(token: string, id: string, packet: CertificationSubmission) {
  return postJson<CertificationFinding, CertificationSubmission>(
    `/api/v1/strategy-versions/${encodeURIComponent(id)}/certification/result`, packet, token,
  );
}


export function fetchCertificationExport(token: string, id: string) {
  return getJson<OpenApiSchemas["CertificationExport"]>(
    `/api/v1/strategy-versions/${encodeURIComponent(id)}/certification/export`, token,
  );
}
