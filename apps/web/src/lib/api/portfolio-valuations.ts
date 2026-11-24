import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson } from "./core";

export type ValuationCreate = OpenApiSchemas["ValuationCreate"];
export type ValuationDetails = OpenApiSchemas["ValuationDetails"];
export type ValuationHistory = OpenApiSchemas["ValuationHistory"];

function accountScope(portfolio: string, account: string, cursor?: string | null) {
  const params = new URLSearchParams({ portfolio_id: portfolio, account_id: account });
  if (cursor) params.set("cursor", cursor);
  return params;
}

export function fetchValuations(token: string, portfolio: string, account: string, cursor: string | null, signal: AbortSignal) {
  return getJson<ValuationHistory>(`/api/v1/portfolio-valuations?${accountScope(portfolio, account, cursor)}`, token, signal);
}

export function fetchValuation(token: string, portfolio: string, account: string, identity: string, signal: AbortSignal) {
  return getJson<ValuationDetails>(
    `/api/v1/portfolio-valuations/${encodeURIComponent(identity)}?${accountScope(portfolio, account)}`, token, signal,
  );
}

export function freezeValuation(token: string, payload: ValuationCreate) {
  return postJson<ValuationDetails, ValuationCreate>("/api/v1/portfolio-valuations", payload, token);
}
