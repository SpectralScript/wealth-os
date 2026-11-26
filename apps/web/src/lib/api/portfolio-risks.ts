import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson } from "./core";

export type PortfolioRiskCreate = OpenApiSchemas["PortfolioRiskAssessmentCreate-Input"];
export type PortfolioRiskRead = OpenApiSchemas["PortfolioRiskRead"];
export type PortfolioRiskList = OpenApiSchemas["PortfolioRiskList"];
export type RiskExceptionCreate = OpenApiSchemas["RiskExceptionCreate"];

function scope(portfolio: string, account: string, cursor?: string | null) {
  const query = new URLSearchParams({ portfolio_id: portfolio, account_id: account });
  if (cursor) query.set("cursor", cursor);
  return query;
}

export function fetchPortfolioRisks(token: string, portfolio: string, account: string, cursor: string | null, signal: AbortSignal) {
  return getJson<PortfolioRiskList>(`/api/v1/portfolio-risks?${scope(portfolio, account, cursor)}`, token, signal);
}

export function fetchPortfolioRisk(token: string, portfolio: string, account: string, identity: string, signal: AbortSignal) {
  return getJson<PortfolioRiskRead>(
    `/api/v1/portfolio-risks/${encodeURIComponent(identity)}?${scope(portfolio, account)}`, token, signal,
  );
}

export function createPortfolioRisk(token: string, payload: PortfolioRiskCreate) {
  return postJson<PortfolioRiskRead, PortfolioRiskCreate>("/api/v1/portfolio-risks", payload, token);
}

export function approvePortfolioRiskException(token: string, portfolio: string, account: string, identity: string,
  payload: RiskExceptionCreate, key: string,
) {
  return postJson<PortfolioRiskRead, RiskExceptionCreate>(
    `/api/v1/portfolio-risks/${encodeURIComponent(identity)}/exceptions?${scope(portfolio, account)}`,
    payload, token, { "Idempotency-Key": key },
  );
}
