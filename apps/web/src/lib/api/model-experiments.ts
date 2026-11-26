import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson } from "./core";

export type ExperimentPlan = OpenApiSchemas["ModelExperimentPlan"];
export type ExperimentPreview = OpenApiSchemas["ModelExperimentPreview"];
export type ExperimentDataset = OpenApiSchemas["ExperimentDatasetOption"];
export const EXPERIMENTS_PATH = "/quant/experiments";

function cursorQuery(cursor: string) {
  return cursor ? `cursor=${encodeURIComponent(cursor)}` : "";
}

export function fetchExperiments(token: string, cursor: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["ModelExperimentPage"]>(`/api/v1/model-experiments?${cursorQuery(cursor)}`, token, signal);
}

export function fetchExperiment(token: string, id: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["ModelExperimentRead"]>(`/api/v1/model-experiments/${encodeURIComponent(id)}`, token, signal);
}

export function fetchExperimentDatasets(token: string, cursor: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["ExperimentDatasetPage"]>(`/api/v1/model-experiments/datasets?${cursorQuery(cursor)}`, token, signal);
}

export function preflightExperiment(token: string, plan: ExperimentPlan) {
  return postJson<ExperimentPreview, ExperimentPlan>("/api/v1/model-experiments/preflight", plan, token);
}

export function saveExperiment(token: string, preview: ExperimentPreview) {
  return postJson<OpenApiSchemas["ModelExperimentRead"], OpenApiSchemas["ModelExperimentCreate"]>(
    "/api/v1/model-experiments", { plan: preview.plan, expected_snapshot_hash: preview.snapshot_hash }, token,
  );
}

export function fetchBaselineRuns(token: string, experimentId: string, before: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["RunConsolePage"]>(
    `/api/v1/model-experiments/${encodeURIComponent(experimentId)}/runs?${before ? `before=${encodeURIComponent(before)}` : ""}`,
    token,
    signal,
  );
}

export function startModelBaseline(token: string, experimentId: string, snapshotHash: string) {
  return postJson<OpenApiSchemas["ModelBaselineDispatchRead"], OpenApiSchemas["ModelBaselineCreate"]>(
    `/api/v1/model-experiments/${encodeURIComponent(experimentId)}/runs`,
    { expected_snapshot_hash: snapshotHash },
    token,
    { "Idempotency-Key": `model-baseline-${experimentId}` },
  );
}
