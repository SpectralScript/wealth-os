import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson, putJson } from "./core";

export type ResearchEvidence = OpenApiSchemas["ResearchEvidenceRead"];
export type EvidenceInput = OpenApiSchemas["ResearchEvidenceCreate"];
export type ResearchHypothesis = OpenApiSchemas["ResearchHypothesisRead"];
export type HypothesisInput = OpenApiSchemas["ResearchHypothesisCreate"];
export type SuccessorInput = OpenApiSchemas["ResearchHypothesisSupersede"];
export type FalsificationInput = OpenApiSchemas["ResearchHypothesisFalsify"];

const requestHeaders = (key: string) => ({ "Idempotency-Key": key });

export const fetchResearchEvidencePage = (token: string, id: string, cursor: string, signal: AbortSignal) =>
  getJson<OpenApiSchemas["ResearchEvidencePage"]>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/evidence${cursor ? `?cursor=${encodeURIComponent(cursor)}` : ""}`,
    token, signal,
  );

export const fetchResearchEvidence = (token: string, id: string, evidence: string, signal: AbortSignal) =>
  getJson<ResearchEvidence>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/evidence/${encodeURIComponent(evidence)}`, token, signal,
  );

export const addResearchEvidence = (token: string, id: string, input: EvidenceInput, key: string) =>
  postJson<ResearchEvidence, EvidenceInput>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/evidence`, input, token, requestHeaders(key),
  );

export const fetchResearchHypotheses = (token: string, id: string, cursor: string, signal: AbortSignal) =>
  getJson<OpenApiSchemas["ResearchHypothesisPage"]>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/hypotheses${cursor ? `?cursor=${encodeURIComponent(cursor)}` : ""}`,
    token, signal,
  );

export const fetchResearchHypothesis = (token: string, id: string, version: string, signal: AbortSignal) =>
  getJson<ResearchHypothesis>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/hypotheses/${encodeURIComponent(version)}`, token, signal,
  );

export const createResearchHypothesis = (token: string, id: string, input: HypothesisInput, key: string) =>
  postJson<ResearchHypothesis, HypothesisInput>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/hypotheses`, input, token, requestHeaders(key),
  );

export const supersedeResearchHypothesis = (token: string, id: string, version: string, input: SuccessorInput, key: string) =>
  postJson<ResearchHypothesis, SuccessorInput>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/hypotheses/${encodeURIComponent(version)}/successor`,
    input, token, requestHeaders(key),
  );

export const falsifyResearchHypothesis = (token: string, id: string, version: string, input: FalsificationInput) =>
  putJson<ResearchHypothesis, FalsificationInput>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/hypotheses/${encodeURIComponent(version)}/falsification`,
    input, token,
  );
