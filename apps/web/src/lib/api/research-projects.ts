import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson, putJson } from "./core";

export type ResearchProject = OpenApiSchemas["ResearchProjectRead"];
export type ResearchProjectInput = OpenApiSchemas["ResearchProjectCreate"];
export type ResearchReference = OpenApiSchemas["ResearchReferenceRead"];
export type ReferenceInput = OpenApiSchemas["ResearchMaterialCreate"] | OpenApiSchemas["ResearchQuantCreate"];
export type ResearchOperation = NonNullable<ResearchReference["operation"]>;

export const fetchResearchProjects = (token: string, cursor: string, signal: AbortSignal) =>
  getJson<OpenApiSchemas["ResearchProjectPage"]>(
    `/api/v1/research-projects${cursor ? `?cursor=${encodeURIComponent(cursor)}` : ""}`, token, signal,
  );

export const fetchResearchProject = (token: string, id: string, signal: AbortSignal) =>
  getJson<ResearchProject>(`/api/v1/research-projects/${encodeURIComponent(id)}`, token, signal);

export const createResearchProject = (token: string, input: ResearchProjectInput, key: string) =>
  postJson<ResearchProject, ResearchProjectInput>("/api/v1/research-projects", input, token, { "Idempotency-Key": key });

export const fetchResearchReferences = (token: string, id: string, cursor: string, signal: AbortSignal) =>
  getJson<OpenApiSchemas["ResearchReferencePage"]>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/references${cursor ? `?cursor=${encodeURIComponent(cursor)}` : ""}`,
    token, signal,
  );

export const addResearchReference = (token: string, id: string, input: ReferenceInput) =>
  postJson<ResearchReference, ReferenceInput>(`/api/v1/research-projects/${encodeURIComponent(id)}/references`, input, token);

export const setMaterialAvailability = (token: string, id: string, reference: string, available: boolean) =>
  putJson<ResearchReference, OpenApiSchemas["ResearchMaterialAvailability"]>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/references/${encodeURIComponent(reference)}/availability`,
    { available }, token,
  );

export const withdrawResearchReference = (token: string, id: string, reference: string) =>
  putJson<ResearchReference, Record<string, never>>(
    `/api/v1/research-projects/${encodeURIComponent(id)}/references/${encodeURIComponent(reference)}/withdrawal`,
    {}, token,
  );
