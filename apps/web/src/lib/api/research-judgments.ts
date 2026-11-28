import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson, putJson } from "./core";

export type ResearchEvidence = OpenApiSchemas["ResearchEvidenceRead"];
export type EvidenceInput = OpenApiSchemas["ResearchEvidenceCreate"];
export type ResearchHypothesis = OpenApiSchemas["ResearchHypothesisRead"];
export type HypothesisInput = OpenApiSchemas["ResearchHypothesisCreate"];
export type SuccessorInput = OpenApiSchemas["ResearchHypothesisSupersede"];
export type FalsificationInput = OpenApiSchemas["ResearchHypothesisFalsify"];
export type RotationPlan = NonNullable<HypothesisInput["rotation_plan"]>;
export type RotationReview = NonNullable<ResearchHypothesis["rotation_review"]>;
export type RotationStudyDetail = OpenApiSchemas["RotationStudyDetail"];
export type RotationReplayInput = OpenApiSchemas["RotationReplayInput"];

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

export const fetchRotationStudy = (token: string, id: string, version: string, signal: AbortSignal) =>
  getJson<RotationStudyDetail>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/hypotheses/${encodeURIComponent(version)}/sector-rotation`, token, signal,
  );

export const replaySectorRotation = (token: string, id: string, version: string, input: RotationReplayInput) =>
  postJson<OpenApiSchemas["RotationReplayRead"], RotationReplayInput>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/hypotheses/${encodeURIComponent(version)}/sector-rotation/replay`, input, token,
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

export type LeadingPlan = NonNullable<HypothesisInput["leading_plan"]>;
export type LeadingReview = NonNullable<ResearchHypothesis["leading_review"]>;
export type LeadingStudyDetail = OpenApiSchemas["LeadingStudyDetail"];
export type LeadingReplayInput = OpenApiSchemas["LeadingReplayInput"];
export type LeadingReplayRead = OpenApiSchemas["LeadingReplayRead"];

export const fetchLeadingStudy = (token: string, id: string, version: string, signal: AbortSignal) =>
  getJson<LeadingStudyDetail>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/hypotheses/${encodeURIComponent(version)}/leading-momentum`, token, signal,
  );

export const replayLeadingStudy = (token: string, id: string, version: string, input: LeadingReplayInput) =>
  postJson<LeadingReplayRead, LeadingReplayInput>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/hypotheses/${encodeURIComponent(version)}/leading-momentum/replay`, input, token,
  );

export type RecoveryPlan = NonNullable<HypothesisInput["recovery_plan"]>;
export type RecoveryReview = NonNullable<ResearchHypothesis["recovery_review"]>;
export type RecoveryStudyDetail = OpenApiSchemas["RecoveryStudyDetail"];
export type RecoveryReplayInput = OpenApiSchemas["RecoveryReplayInput"];
export type RecoveryReplayRead = OpenApiSchemas["RecoveryReplayRead"];

export const fetchRecoveryStudy = (token: string, id: string, version: string, signal: AbortSignal) =>
  getJson<RecoveryStudyDetail>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/hypotheses/${encodeURIComponent(version)}/market-recovery`, token, signal,
  );

export const replayRecoveryStudy = (token: string, id: string, version: string, input: RecoveryReplayInput) =>
  postJson<RecoveryReplayRead, RecoveryReplayInput>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/hypotheses/${encodeURIComponent(version)}/market-recovery/replay`, input, token,
  );

export type ReversalPlan = NonNullable<HypothesisInput["reversal_plan"]>;
export type ReversalReview = NonNullable<ResearchHypothesis["reversal_review"]>;
export type ReversalStudyDetail = OpenApiSchemas["ReversalStudyDetail"];
export type ReversalReplayInput = OpenApiSchemas["ReversalReplayInput"];
export type ReversalReplayRead = OpenApiSchemas["ReversalReplayRead"];

export const fetchReversalStudy = (token: string, id: string, version: string, signal: AbortSignal) =>
  getJson<ReversalStudyDetail>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/hypotheses/${encodeURIComponent(version)}/residual-reversal`, token, signal,
  );

export const replayReversalStudy = (token: string, id: string, version: string, input: ReversalReplayInput) =>
  postJson<ReversalReplayRead, ReversalReplayInput>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/hypotheses/${encodeURIComponent(version)}/residual-reversal/replay`, input, token,
  );

export type SentimentPlan = NonNullable<HypothesisInput["sentiment_plan"]>;
export type SentimentReview = NonNullable<ResearchHypothesis["sentiment_review"]>;
export type SentimentStudyDetail = OpenApiSchemas["SentimentStudyDetail"];
export type SentimentReplayInput = OpenApiSchemas["SentimentReplayInput"];
export type SentimentReplayRead = OpenApiSchemas["SentimentReplayRead"];

export const fetchSentimentStudy = (token: string, id: string, version: string, signal: AbortSignal) =>
  getJson<SentimentStudyDetail>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/hypotheses/${encodeURIComponent(version)}/sentiment-events`, token, signal,
  );

export const replaySentimentStudy = (token: string, id: string, version: string, input: SentimentReplayInput) =>
  postJson<SentimentReplayRead, SentimentReplayInput>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/hypotheses/${encodeURIComponent(version)}/sentiment-events/replay`, input, token,
  );
