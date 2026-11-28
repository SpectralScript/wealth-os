import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson } from "./core";

export type ResearchDesk = OpenApiSchemas["ResearchDesk"];
export type OpportunityState = OpenApiSchemas["OpportunitySummary"]["state"];
export type Opportunity = OpenApiSchemas["OpportunityRead"];
export type OpportunityCreate = OpenApiSchemas["OpportunityCreate"];
export type OpportunityDraft = OpenApiSchemas["OpportunityDisposition"];
export type RoutinePhase = OpenApiSchemas["DailyRoutine"]["phase"];

export function readResearchDesk(token: string, signal: AbortSignal) {
  return getJson<ResearchDesk>("/api/v1/research-opportunities/desk", token, signal);
}

export function readOpportunityQueue(token: string, project: string, state: string, cursor: string, signal: AbortSignal) {
  const query = new URLSearchParams();
  if (project) query.set("project_id", project);
  if (state) query.set("state", state);
  if (cursor) query.set("cursor", cursor);
  return getJson<OpenApiSchemas["OpportunityPage"]>(`/api/v1/research-opportunities?${query}`, token, signal);
}

export function readOpportunity(token: string, id: string, before: number | null, signal: AbortSignal) {
  const query = before ? `?before=${before}` : "";
  return getJson<Opportunity>(`/api/v1/research-opportunities/${encodeURIComponent(id)}${query}`, token, signal);
}

export function createOpportunity(token: string, request: OpportunityCreate, key: string) {
  return postJson<Opportunity, OpportunityCreate>(
    "/api/v1/research-opportunities", request, token, { "Idempotency-Key": key },
  );
}

export function transitionOpportunity(token: string, id: string, request: OpportunityDraft, key: string) {
  return postJson<Opportunity, OpportunityDraft>(
    `/api/v1/research-opportunities/${encodeURIComponent(id)}/transitions`, request, token, { "Idempotency-Key": key },
  );
}

export function readRoutineHistory(token: string, phase: RoutinePhase, cursor: string, signal: AbortSignal) {
  const query = new URLSearchParams({ phase });
  if (cursor) query.set("cursor", cursor);
  return getJson<OpenApiSchemas["DailyRoutinePage"]>(`/api/v1/research-opportunities/routine?${query}`, token, signal);
}

export function recordRoutine(token: string, request: OpenApiSchemas["DailyRoutineCreate"], key: string) {
  return postJson<OpenApiSchemas["DailyRoutineRead"], OpenApiSchemas["DailyRoutineCreate"]>(
    "/api/v1/research-opportunities/routine", request, token, { "Idempotency-Key": key },
  );
}
