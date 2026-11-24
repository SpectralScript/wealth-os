import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson } from "./core";

export type PerformanceRead = OpenApiSchemas["PerformanceRead"];
export type PerformanceQuery = OpenApiSchemas["PerformanceQuery"];

export function fetchPortfolioPerformance(token: string, query: PerformanceQuery) {
  return getJson<PerformanceRead>(`/api/v1/portfolio-performance?${new URLSearchParams(query)}`, token);
}
