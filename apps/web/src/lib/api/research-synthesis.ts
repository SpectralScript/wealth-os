import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson, putJson } from "./core";

export type Conclusion = OpenApiSchemas["ResearchConclusionRead"];
export type ConclusionDetail = OpenApiSchemas["ResearchConclusionDetail"];
export type ConclusionInput = OpenApiSchemas["ResearchConclusionCreate"];
export type EventCandidate = OpenApiSchemas["ResearchEventRead"];
export type EventDetail = OpenApiSchemas["ResearchEventDetail"];
export type EventInput = OpenApiSchemas["ResearchEventCreate"];
export type ResearchReview = OpenApiSchemas["ResearchReviewCommand"];
export type EvidenceLocator = OpenApiSchemas["ResearchEvidenceLocator"];

const headers = (key: string) => ({ "Idempotency-Key": key });

export type EvidenceLevelFilter = NonNullable<Conclusion["evidence_level"]> | "unclassified";

export function fetchConclusions(token: string, id: string, cursor: string, signal: AbortSignal, level?: EvidenceLevelFilter) {
  const params = new URLSearchParams();
  if (cursor) params.set("cursor", cursor);
  if (level) params.set("evidence_level", level);
  return getJson<OpenApiSchemas["ResearchConclusionPage"]>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/conclusions${params.size ? `?${params}` : ""}`, token, signal,
  );
}

export const fetchConclusion = (token: string, id: string, item: string, signal: AbortSignal) =>
  getJson<ConclusionDetail>(`/api/v1/research-projects/${encodeURIComponent(id)}/conclusions/${encodeURIComponent(item)}`, token, signal);

export const addConclusion = (token: string, id: string, input: ConclusionInput, key: string) =>
  postJson<ConclusionDetail, ConclusionInput>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/conclusions`, input, token, headers(key),
  );

export const reviewConclusion = (token: string, id: string, item: string, input: ResearchReview) =>
  putJson<ConclusionDetail, ResearchReview>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/conclusions/${encodeURIComponent(item)}/review`, input, token,
  );

export const invalidateConclusion = (token: string, id: string, item: string, reason: string) =>
  putJson<ConclusionDetail, OpenApiSchemas["ResearchInvalidation"]>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/conclusions/${encodeURIComponent(item)}/invalidation`, { reason }, token,
  );

export const fetchEvents = (token: string, id: string, cursor: string, signal: AbortSignal) =>
  getJson<OpenApiSchemas["ResearchEventPage"]>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/event-candidates${cursor ? `?cursor=${encodeURIComponent(cursor)}` : ""}`, token, signal,
  );

export const fetchEvent = (token: string, id: string, item: string, signal: AbortSignal) =>
  getJson<EventDetail>(`/api/v1/research-projects/${encodeURIComponent(id)}/event-candidates/${encodeURIComponent(item)}`, token, signal);

export const addEvent = (token: string, id: string, input: EventInput, key: string) =>
  postJson<EventDetail, EventInput>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/event-candidates`, input, token, headers(key),
  );

export const reviewEvent = (token: string, id: string, item: string, input: ResearchReview) =>
  putJson<EventDetail, ResearchReview>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/event-candidates/${encodeURIComponent(item)}/review`, input, token,
  );
