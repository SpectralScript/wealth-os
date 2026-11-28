import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson, putJson } from "./core";

export type ProtectionPlan = OpenApiSchemas["ProtectionCreate"];
export type ProtectionPolicy = OpenApiSchemas["ProtectionPolicy"];
export type ProtectionDetail = OpenApiSchemas["ProtectionDetail"];
export type ProtectionReplay = OpenApiSchemas["ProtectionReplay-Input"];
export type ProtectionReport = OpenApiSchemas["ProtectionReportRead"];
export type ReentryInput = OpenApiSchemas["ReentryCreate"];
export type PreviewInput = OpenApiSchemas["ProtectionPreviewRequest"];
export type Preview = OpenApiSchemas["ProtectionPreviewRead"];

export const previewProfit = (token: string, project: string, input: PreviewInput) =>
  postJson<Preview, PreviewInput>(`/api/v1/research-projects/${encodeURIComponent(project)}/protection-preview`, input, token);

export const fetchProtectionPreset = (token: string, project: string, holding: string, signal: AbortSignal) =>
  getJson<OpenApiSchemas["ProtectionPreset"]>(
    `/api/v1/research-projects/${encodeURIComponent(project)}/holding-studies/${encodeURIComponent(holding)}/protection-preset`, token, signal,
  );

export const fetchProtectionStudies = (token: string, project: string, holding: string, cursor: string, signal: AbortSignal) =>
  getJson<OpenApiSchemas["ProtectionPage"]>(
    `/api/v1/research-projects/${encodeURIComponent(project)}/holding-studies/${encodeURIComponent(holding)}/exit-studies${cursor ? `?cursor=${encodeURIComponent(cursor)}` : ""}`, token, signal,
  );

export const freezeProtectionStudy = (token: string, project: string, holding: string, input: ProtectionPlan, key: string) =>
  postJson<OpenApiSchemas["ProtectionStudyRead"], ProtectionPlan>(
    `/api/v1/research-projects/${encodeURIComponent(project)}/holding-studies/${encodeURIComponent(holding)}/exit-studies`, input, token, { "Idempotency-Key": key },
  );

export const fetchProtectionStudy = (token: string, project: string, holding: string, study: string, signal: AbortSignal) =>
  getJson<ProtectionDetail>(
    `/api/v1/research-projects/${encodeURIComponent(project)}/holding-studies/${encodeURIComponent(holding)}/exit-studies/${encodeURIComponent(study)}`, token, signal,
  );

export const runProtectionStudy = (token: string, project: string, holding: string, study: string, input: ProtectionReplay) =>
  putJson<ProtectionDetail, ProtectionReplay>(
    `/api/v1/research-projects/${encodeURIComponent(project)}/holding-studies/${encodeURIComponent(holding)}/exit-studies/${encodeURIComponent(study)}/result`, input, token,
  );

export const fetchProtectionInputs = (token: string, project: string, holding: string, study: string) =>
  getJson<OpenApiSchemas["ProtectionReplay-Output"]>(
    `/api/v1/research-projects/${encodeURIComponent(project)}/holding-studies/${encodeURIComponent(holding)}/exit-studies/${encodeURIComponent(study)}/inputs`, token,
  );

export const registerReentry = (token: string, project: string, holding: string, study: string, input: ReentryInput) =>
  postJson<OpenApiSchemas["ReentryRead"], ReentryInput>(
    `/api/v1/research-projects/${encodeURIComponent(project)}/holding-studies/${encodeURIComponent(holding)}/exit-studies/${encodeURIComponent(study)}/reentries`, input, token,
  );
