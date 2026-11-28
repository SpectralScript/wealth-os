import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson, putJson } from "./core";

export type FactorResearchCard = OpenApiSchemas["AtlasFactorCardRead"];
export type AdvantageStudy = OpenApiSchemas["AdvantageStudyRead"];
export type AdvantageDetail = OpenApiSchemas["AdvantageStudyDetail"];
export type AdvantageCreate = OpenApiSchemas["AdvantageStudyCreate"];
export type AdvantageInputs = OpenApiSchemas["AdvantageStudyRunInput"];
export type AdvantageReport = OpenApiSchemas["AdvantageReportRead"];

export const fetchFactorResearchCards = (token: string, signal?: AbortSignal) =>
  getJson<FactorResearchCard[]>("/api/v1/quant/factor-research-cards", token, signal);

export const fetchAdvantageStudies = (token: string, project: string, cursor: string, signal: AbortSignal) =>
  getJson<OpenApiSchemas["AdvantageStudyPage"]>(`/api/v1/research-projects/${encodeURIComponent(project)}/advantage-studies${cursor ? `?cursor=${encodeURIComponent(cursor)}` : ""}`, token, signal);

export const fetchAdvantageStudy = (token: string, project: string, study: string, signal: AbortSignal) =>
  getJson<AdvantageDetail>(`/api/v1/research-projects/${encodeURIComponent(project)}/advantage-studies/${encodeURIComponent(study)}`, token, signal);

export const freezeAdvantageStudy = (token: string, project: string, request: AdvantageCreate, key: string) =>
  postJson<AdvantageStudy, AdvantageCreate>(`/api/v1/research-projects/${encodeURIComponent(project)}/advantage-studies`, request, token, { "Idempotency-Key": key });

export const runAdvantageStudy = (token: string, project: string, study: string, request: AdvantageInputs) =>
  putJson<AdvantageDetail, AdvantageInputs>(`/api/v1/research-projects/${encodeURIComponent(project)}/advantage-studies/${encodeURIComponent(study)}/result`, request, token);

export const fetchAdvantageInput = (token: string, project: string, study: string) =>
  getJson<AdvantageInputs>(`/api/v1/research-projects/${encodeURIComponent(project)}/advantage-studies/${encodeURIComponent(study)}/inputs`, token);
