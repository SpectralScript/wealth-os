import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, putJson } from "./core";

export type StrategyComparisonRead = OpenApiSchemas["StrategyComparisonRead"];
export type StrategyReviewRead = OpenApiSchemas["StrategyReviewRead"];
export type StrategyReviewSave = OpenApiSchemas["StrategyReviewSave"];

export const fetchStrategyComparison = (token: string, baseline: string, variant: string, signal?: AbortSignal) =>
  getJson<StrategyComparisonRead>(
    `/api/v1/program-runs/${encodeURIComponent(baseline)}/strategy-comparison?${new URLSearchParams({variant_run_id: variant})}`,
    token,
    signal,
  );

export const saveStrategyReview = (token: string, baseline: string, variant: string, input: StrategyReviewSave) =>
  putJson<StrategyReviewRead, StrategyReviewSave>(
    `/api/v1/program-runs/${encodeURIComponent(baseline)}/strategy-comparison/review?${new URLSearchParams({variant_run_id: variant})}`,
    input,
    token,
  );
