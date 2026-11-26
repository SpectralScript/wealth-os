import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson } from "./core";

export type DecisionSources = OpenApiSchemas["DecisionSources"];
export type DecisionPreview = OpenApiSchemas["DecisionPreview"];
export type DecisionRead = OpenApiSchemas["DecisionRead"];
export type DecisionCreate = OpenApiSchemas["DecisionCreate"];
export type DecisionWithdraw = OpenApiSchemas["DecisionWithdraw"];
export type DecisionSummary = OpenApiSchemas["DecisionSummary"];

function scope(portfolio: string, account: string, cursor?: string) {
  const query = new URLSearchParams({ portfolio_id: portfolio, account_id: account });
  if (cursor) query.set("cursor", cursor);
  return query;
}

export function fetchDecisions(token: string, portfolio: string, account: string, cursor: string, signal: AbortSignal) {
  return getJson<OpenApiSchemas["DecisionPage"]>(`/api/v1/investment-decisions?${scope(portfolio, account, cursor)}`, token, signal);
}

export function fetchDecision(token: string, portfolio: string, account: string, id: string, signal: AbortSignal) {
  return getJson<DecisionRead>(`/api/v1/investment-decisions/${encodeURIComponent(id)}?${scope(portfolio, account)}`, token, signal);
}

export function previewDecision(token: string, payload: DecisionSources) {
  return postJson<DecisionPreview, DecisionSources>("/api/v1/investment-decisions/preview", payload, token);
}

export function confirmDecision(token: string, payload: DecisionCreate, key: string) {
  return postJson<DecisionRead, DecisionCreate>("/api/v1/investment-decisions", payload, token, { "Idempotency-Key": key });
}

export function withdrawDecision(token: string, portfolio: string, account: string, id: string, payload: DecisionWithdraw, key: string) {
  return postJson<DecisionRead, DecisionWithdraw>(
    `/api/v1/investment-decisions/${encodeURIComponent(id)}/withdrawal?${scope(portfolio, account)}`, payload, token, { "Idempotency-Key": key },
  );
}
