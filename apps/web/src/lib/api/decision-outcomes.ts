import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson } from "./core";

export type OutcomeSources = OpenApiSchemas["OutcomeSources"];
export type OutcomeCreate = OpenApiSchemas["OutcomeCreate"];
export type OutcomeRead = OpenApiSchemas["OutcomeRead"];
export type OutcomeSummary = OpenApiSchemas["OutcomeSummary"];
export type OutcomePreview = OpenApiSchemas["OutcomePreview"];
export type ReviewTradeRef = OpenApiSchemas["ReviewTradeRef"];

function scope(portfolio: string, account: string) {
  return new URLSearchParams({ portfolio_id: portfolio, account_id: account });
}

export function fetchOutcomes(token: string, portfolio: string, account: string, decision: string, cursor: string, signal: AbortSignal) {
  const params = scope(portfolio, account);
  params.set("decision_id", decision);
  if (cursor) params.set("cursor", cursor);
  return getJson<OpenApiSchemas["OutcomePage"]>(`/api/v1/decision-outcomes?${params}`, token, signal);
}

export function fetchOutcome(token: string, portfolio: string, account: string, id: string, signal: AbortSignal) {
  return getJson<OutcomeRead>(`/api/v1/decision-outcomes/${encodeURIComponent(id)}?${scope(portfolio, account)}`, token, signal);
}

export function previewOutcome(token: string, payload: OutcomeSources) {
  return postJson<OutcomePreview, OutcomeSources>("/api/v1/decision-outcomes/preview", payload, token);
}

export function recordOutcome(token: string, payload: OutcomeCreate, key: string) {
  return postJson<OutcomeRead, OutcomeCreate>("/api/v1/decision-outcomes", payload, token, { "Idempotency-Key": key });
}
