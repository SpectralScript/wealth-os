import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson } from "./core";
import { EXPERIMENTS_PATH } from "./model-experiments";

type Pair = OpenApiSchemas["ModelComparisonPair"];
export type ComparisonPreview = OpenApiSchemas["ModelComparisonPreview"];
export type ComparisonRun = OpenApiSchemas["ModelComparisonRunOption"];
export const COMPARISONS_PATH = `${EXPERIMENTS_PATH}?view=compare`;

const cursorQuery = (cursor: string) => cursor ? `cursor=${encodeURIComponent(cursor)}` : "";

export function fetchComparisonRuns(token: string, cursor: string, signal: AbortSignal) {
  return getJson<OpenApiSchemas["ModelComparisonRunPage"]>(`/api/v1/model-comparisons/runs?${cursorQuery(cursor)}`, token, signal);
}

export function fetchComparisons(token: string, cursor: string, signal: AbortSignal) {
  return getJson<OpenApiSchemas["ModelComparisonPage"]>(`/api/v1/model-comparisons?${cursorQuery(cursor)}`, token, signal);
}

export function fetchComparison(token: string, id: string, signal: AbortSignal) {
  return getJson<OpenApiSchemas["ModelComparisonRead"]>(`/api/v1/model-comparisons/${encodeURIComponent(id)}`, token, signal);
}

export function previewComparison(token: string, pair: Pair) {
  return postJson<ComparisonPreview, Pair>(`/api/v1/model-comparisons/preview`, pair, token);
}

export function saveComparison(token: string, preview: ComparisonPreview) {
  return postJson<OpenApiSchemas["ModelComparisonRead"], OpenApiSchemas["ModelComparisonCreate"]>(
    "/api/v1/model-comparisons", {
      baseline_validation_id: preview.baseline.validation_run_id,
      candidate_validation_id: preview.candidate.validation_run_id,
      expected_comparison_hash: preview.comparison_hash,
    }, token,
  );
}
