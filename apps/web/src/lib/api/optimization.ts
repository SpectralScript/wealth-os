import type {
  PortfolioOptimizationAdoptRequest,
  PortfolioOptimizationCreate,
  PortfolioOptimizationRejectRequest,
  PortfolioOptimizationRunRead,
} from "@/types/optimization";

import { getJson, postJson } from "./core";

export function fetchPortfolioOptimizations(
  accessToken: string | null | undefined,
  portfolioId?: string,
): Promise<PortfolioOptimizationRunRead[]> {
  const params = new URLSearchParams();
  if (portfolioId) {
    params.set("portfolio_id", portfolioId);
  }
  const query = params.toString();
  return getJson<PortfolioOptimizationRunRead[]>(
    `/api/v1/portfolio-optimizations${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function createPortfolioOptimization(
  accessToken: string,
  payload: PortfolioOptimizationCreate,
): Promise<PortfolioOptimizationRunRead> {
  return postJson<PortfolioOptimizationRunRead, PortfolioOptimizationCreate>(
    "/api/v1/portfolio-optimizations",
    payload,
    accessToken,
  );
}

export function adoptPortfolioOptimization(
  accessToken: string,
  runId: string,
  payload: PortfolioOptimizationAdoptRequest,
): Promise<PortfolioOptimizationRunRead> {
  return postJson<PortfolioOptimizationRunRead, PortfolioOptimizationAdoptRequest>(
    `/api/v1/portfolio-optimizations/${encodeURIComponent(runId)}/adopt`,
    payload,
    accessToken,
  );
}

export function rejectPortfolioOptimization(
  accessToken: string,
  runId: string,
  payload: PortfolioOptimizationRejectRequest,
): Promise<PortfolioOptimizationRunRead> {
  return postJson<PortfolioOptimizationRunRead, PortfolioOptimizationRejectRequest>(
    `/api/v1/portfolio-optimizations/${encodeURIComponent(runId)}/reject`,
    payload,
    accessToken,
  );
}
