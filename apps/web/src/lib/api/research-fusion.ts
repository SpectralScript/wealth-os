import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson, putJson } from "./core";

export type FusionPlan = OpenApiSchemas["FusionCreate"];
export type FusionBatch = OpenApiSchemas["FusionBatch"];
export type FusionReplay = OpenApiSchemas["FusionReplay"];
export type FusionJudgment = OpenApiSchemas["FusionJudgment"];
export type FusionStudy = OpenApiSchemas["FusionStudyRead"];
export type FusionDetail = OpenApiSchemas["FusionStudyDetail"];
export type FusionCase = OpenApiSchemas["FusionCaseRead"];

export const fetchFusionStudies = (token: string, project: string, cursor: string, signal: AbortSignal) =>
  getJson<OpenApiSchemas["FusionStudyPage"]>(
    `/api/v1/research-projects/${encodeURIComponent(project)}/fusion-studies${cursor ? `?cursor=${encodeURIComponent(cursor)}` : ""}`, token, signal,
  );

export const fetchFusionStudy = (token: string, project: string, study: string, signal: AbortSignal) =>
  getJson<FusionDetail>(`/api/v1/research-projects/${encodeURIComponent(project)}/fusion-studies/${encodeURIComponent(study)}`, token, signal);

export const createFusionStudy = (token: string, project: string, plan: FusionPlan, key: string) =>
  postJson<FusionStudy, FusionPlan>(
    `/api/v1/research-projects/${encodeURIComponent(project)}/fusion-studies`, plan, token, { "Idempotency-Key": key },
  );

export const registerFusionCases = (token: string, project: string, study: string, input: FusionBatch) =>
  postJson<FusionDetail, FusionBatch>(
    `/api/v1/research-projects/${encodeURIComponent(project)}/fusion-studies/${encodeURIComponent(study)}/cases`, input, token,
  );

export const judgeFusionCase = (token: string, project: string, study: string, id: string, input: FusionJudgment) =>
  putJson<FusionDetail, FusionJudgment>(
    `/api/v1/research-projects/${encodeURIComponent(project)}/fusion-studies/${encodeURIComponent(study)}/cases/${encodeURIComponent(id)}/judgment`, input, token,
  );

export const sealFusionStudy = (token: string, project: string, study: string) =>
  putJson<FusionDetail, null>(
    `/api/v1/research-projects/${encodeURIComponent(project)}/fusion-studies/${encodeURIComponent(study)}/seal`, null, token,
  );

export const replayFusionStudy = (token: string, project: string, study: string, input: FusionReplay) =>
  putJson<FusionDetail, FusionReplay>(
    `/api/v1/research-projects/${encodeURIComponent(project)}/fusion-studies/${encodeURIComponent(study)}/result`, input, token,
  );

export const fetchFusionInputs = (token: string, project: string, study: string) =>
  getJson<FusionReplay>(
    `/api/v1/research-projects/${encodeURIComponent(project)}/fusion-studies/${encodeURIComponent(study)}/inputs`, token,
  );
