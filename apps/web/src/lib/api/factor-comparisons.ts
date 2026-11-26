import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, putJson } from "./core";

export type FactorComparison = OpenApiSchemas["FactorComparisonRead"];
export type ComparisonView = OpenApiSchemas["FactorComparisonViewRead"];
export type ComparisonSave = OpenApiSchemas["FactorComparisonSave"];

function pair(left: string, right: string) {
  return new URLSearchParams({ left, right });
}

export const factorComparisonHref = (left?: string, right?: string) => {
  const params = new URLSearchParams();
  if (left) params.set("left", left);
  if (right) params.set("right", right);
  return `/quant/factors/compare${params.size ? `?${params}` : ""}`;
};

export const fetchComparison = (token: string, left: string, right: string, signal?: AbortSignal) =>
  getJson<FactorComparison>(`/api/v1/factor-comparisons?${pair(left, right)}`, token, signal);

export const fetchComparisonViews = (token: string, signal?: AbortSignal) =>
  getJson<ComparisonView[]>("/api/v1/factor-comparisons/views", token, signal);

export const saveComparisonView = (token: string, left: string, right: string, body: ComparisonSave) =>
  putJson<ComparisonView, ComparisonSave>(`/api/v1/factor-comparisons/view?${pair(left, right)}`, body, token);
