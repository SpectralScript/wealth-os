import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson } from "./core";

export type ProposalCreate = OpenApiSchemas["AdjustmentProposalCreate"];
export type ProposalRead = OpenApiSchemas["AdjustmentProposalRead"];
type ProposalList = OpenApiSchemas["AdjustmentProposalList"];

function scope(portfolio: string, account: string, cursor?: string | null) {
  const query = new URLSearchParams({ portfolio_id: portfolio, account_id: account });
  if (cursor) query.set("cursor", cursor);
  return query;
}

export function fetchProposals(token: string, portfolio: string, account: string, cursor: string | null, signal: AbortSignal) {
  return getJson<ProposalList>(`/api/v1/adjustment-proposals?${scope(portfolio, account, cursor)}`, token, signal);
}

export function fetchProposal(token: string, portfolio: string, account: string, identity: string, signal: AbortSignal) {
  return getJson<ProposalRead>(`/api/v1/adjustment-proposals/${encodeURIComponent(identity)}?${scope(portfolio, account)}`, token, signal);
}

export function createProposal(token: string, payload: ProposalCreate) {
  return postJson<ProposalRead, ProposalCreate>("/api/v1/adjustment-proposals", payload, token);
}
