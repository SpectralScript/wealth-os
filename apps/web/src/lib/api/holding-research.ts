import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson, putJson } from "./core";

export type HoldingCreate = OpenApiSchemas["HoldingCreate"];
export type HoldingPolicy = OpenApiSchemas["HoldingPolicyInput"];
export type HoldingCohort = OpenApiSchemas["HoldingCohortInput-Input"];
export type HoldingReplay = OpenApiSchemas["HoldingReplayInput-Input"];
export type HoldingStudy = OpenApiSchemas["HoldingStudyRead"];
export type HoldingDetail = OpenApiSchemas["HoldingStudyDetail"];
export type HoldingReport = OpenApiSchemas["HoldingReportRead"];

export const fetchHoldingPresets = (token: string, project: string, signal: AbortSignal) =>
  getJson<Record<string, HoldingPolicy>>(`/api/v1/research-projects/${encodeURIComponent(project)}/holding-presets`, token, signal);

export const fetchHoldingStudies = (token: string, project: string, cursor: string, signal: AbortSignal) =>
  getJson<OpenApiSchemas["HoldingStudyPage"]>(
    `/api/v1/research-projects/${encodeURIComponent(project)}/holding-studies${cursor ? `?cursor=${encodeURIComponent(cursor)}` : ""}`, token, signal,
  );

export const fetchHoldingStudy = (token: string, project: string, study: string, signal: AbortSignal) =>
  getJson<HoldingDetail>(`/api/v1/research-projects/${encodeURIComponent(project)}/holding-studies/${encodeURIComponent(study)}`, token, signal);

export const freezeHoldingStudy = (token: string, project: string, input: HoldingCreate, key: string) =>
  postJson<HoldingStudy, HoldingCreate>(
    `/api/v1/research-projects/${encodeURIComponent(project)}/holding-studies`, input, token, { "Idempotency-Key": key },
  );

export const registerHoldingCohort = (token: string, project: string, study: string, input: HoldingCohort) =>
  putJson<HoldingDetail, HoldingCohort>(
    `/api/v1/research-projects/${encodeURIComponent(project)}/holding-studies/${encodeURIComponent(study)}/cohort`, input, token,
  );

export const replayHoldingStudy = (token: string, project: string, study: string, input: HoldingReplay) =>
  putJson<HoldingDetail, HoldingReplay>(
    `/api/v1/research-projects/${encodeURIComponent(project)}/holding-studies/${encodeURIComponent(study)}/result`, input, token,
  );

export const recordHoldingObservation = (token: string, project: string, study: string, input: HoldingReplay) =>
  putJson<HoldingDetail, HoldingReplay>(
    `/api/v1/research-projects/${encodeURIComponent(project)}/holding-studies/${encodeURIComponent(study)}/observation`, input, token,
  );

export const fetchHoldingInputs = (token: string, project: string, study: string) =>
  getJson<OpenApiSchemas["HoldingInputs"]>(
    `/api/v1/research-projects/${encodeURIComponent(project)}/holding-studies/${encodeURIComponent(study)}/inputs`, token,
  );
