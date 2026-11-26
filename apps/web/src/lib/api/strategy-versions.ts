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
