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
