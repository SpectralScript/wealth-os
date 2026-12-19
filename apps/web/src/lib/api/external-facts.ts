import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson, putJson } from "./core";

export type Batch = OpenApiSchemas["FactImportRead"];
export type BatchDetail = OpenApiSchemas["FactImportDetail"];
export type FactRow = OpenApiSchemas["FactRow"];
export type FactUpload = OpenApiSchemas["StatementUpload"];
export type FactDecision = OpenApiSchemas["FactDecision"];
export type ManualFactBatch = OpenApiSchemas["ManualFactBatch"];

function scope(portfolio: string, account: string) {
  return new URLSearchParams({ portfolio_id: portfolio, account_id: account }).toString();
}

export function fetchExternalFacts(token: string, portfolio: string, account: string, cursor: string, signal: AbortSignal) {
  const params = new URLSearchParams(scope(portfolio, account));
  if (cursor) params.set("cursor", cursor);
  return getJson<OpenApiSchemas["FactImportPage"]>(`/api/v1/external-facts?${params}`, token, signal);
}

export const fetchExternalFact = (token: string, portfolio: string, account: string, id: string, signal: AbortSignal) =>
  getJson<BatchDetail>(`/api/v1/external-facts/${encodeURIComponent(id)}?${scope(portfolio, account)}`, token, signal);

export const uploadStatement = (token: string, input: FactUpload, key: string) =>
  postJson<BatchDetail, FactUpload>("/api/v1/external-facts", input, token, { "Idempotency-Key": key });

export const recordManualFacts = (token: string, input: ManualFactBatch, key: string) =>
  postJson<BatchDetail, ManualFactBatch>("/api/v1/external-facts/manual", input, token, { "Idempotency-Key": key });

export const recheckStatement = (token: string, batch: Batch) =>
  putJson<BatchDetail, OpenApiSchemas["FactReviewVersion"]>(
    `/api/v1/external-facts/${encodeURIComponent(batch.id)}/recheck?${scope(batch.portfolio_id, batch.account_id)}`,
    { expected_version: batch.review_version }, token,
  );

export const confirmStatement = (token: string, batch: Batch, decision: FactDecision) =>
  putJson<BatchDetail, FactDecision>(
    `/api/v1/external-facts/${encodeURIComponent(batch.id)}/confirmation?${scope(batch.portfolio_id, batch.account_id)}`, decision, token,
  );

export const reverseStatement = (token: string, batch: Batch, decision: FactDecision) =>
  putJson<BatchDetail, FactDecision>(
    `/api/v1/external-facts/${encodeURIComponent(batch.id)}/reversal?${scope(batch.portfolio_id, batch.account_id)}`, decision, token,
  );
export const withdrawStatement = (token: string, batch: Batch) =>
  putJson<BatchDetail, OpenApiSchemas["FactReviewVersion"]>(
    `/api/v1/external-facts/${encodeURIComponent(batch.id)}/withdraw?${scope(batch.portfolio_id, batch.account_id)}`,
    { expected_version: batch.review_version }, token,
  );
