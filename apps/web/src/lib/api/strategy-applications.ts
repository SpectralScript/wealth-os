import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson } from "./core";

export type StrategyPlan = OpenApiSchemas["StrategyExecutionPlan"];
export type StrategyPreflight = OpenApiSchemas["StrategyPreflight"];
export type StrategyApplication = OpenApiSchemas["StrategyApplicationRead"];
export type StrategyDatasetOption = OpenApiSchemas["StrategyDatasetOption"];
export type StrategyDatasetSnapshot = OpenApiSchemas["StrategyDatasetSnapshot"];

export function fetchStrategyDatasets(token: string, cursor: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["StrategyDatasetOptions"]>(
    `/api/v1/strategy-applications/datasets${cursor ? `?cursor=${encodeURIComponent(cursor)}` : ""}`,
    token,
    signal,
  );
}

export function preflightStrategy(token: string, plan: StrategyPlan) {
  return postJson<StrategyPreflight, StrategyPlan>("/api/v1/strategy-applications/preflight", plan, token);
}

export function saveStrategyApplication(token: string, preview: StrategyPreflight) {
  return postJson<StrategyApplication, OpenApiSchemas["StrategyApplicationCreate"]>(
    "/api/v1/strategy-applications",
    { plan: preview.plan, expected_snapshot_hash: preview.snapshot_hash },
    token,
  );
}

export function fetchStrategyApplications(token: string, cursor: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["StrategyApplicationPage"]>(
    `/api/v1/strategy-applications${cursor ? `?cursor=${encodeURIComponent(cursor)}` : ""}`,
    token,
    signal,
  );
}

export function fetchStrategyApplication(token: string, id: string, signal?: AbortSignal) {
  return getJson<StrategyApplication>(`/api/v1/strategy-applications/${encodeURIComponent(id)}`, token, signal);
}

export function fetchStrategyRuns(token: string, id: string, before: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["RunConsolePage"]>(
    `/api/v1/strategy-applications/${encodeURIComponent(id)}/runs${before ? `?before=${encodeURIComponent(before)}` : ""}`,
    token,
    signal,
  );
}

export function dispatchStrategy(
  token: string, id: string, snapshotHash: string, key: string,
) {
  return postJson<OpenApiSchemas["StrategyDispatchRead"], OpenApiSchemas["StrategyDispatchCreate"]>(
    `/api/v1/strategy-applications/${encodeURIComponent(id)}/runs`,
    { expected_snapshot_hash: snapshotHash },
    token,
    { "Idempotency-Key": key },
  );
}
