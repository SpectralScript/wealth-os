import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson, putJson } from "./core";

export type TrainingOverview = OpenApiSchemas["TrainingOverview"];
export type TrainingAttempt = OpenApiSchemas["TrainingAttemptRead"];
export type AttemptSummary = OpenApiSchemas["TrainingAttemptSummary"];
export type TrainingStart = OpenApiSchemas["TrainingStart"];
export type TrainingJudgment = OpenApiSchemas["TrainingJudgment"];
export type TrainingReview = OpenApiSchemas["TrainingReview"];
export type TrainingImport = OpenApiSchemas["TrainingImport"];
export type TrainingMilestone = OpenApiSchemas["TrainingMilestoneSubmit"];
export type TrainingStage = OpenApiSchemas["TrainingStageRead"];
export type TrainingTrack = OpenApiSchemas["TrainingTrackRead"];

export const readTrainingOverview = (token: string, signal: AbortSignal) =>
  getJson<TrainingOverview>("/api/v1/research-training", token, signal);

export function readTrainingAttempts(token: string, filters: {
  strategy?: string; state?: string; origin?: string; case_type?: string; error_code?: string; cursor?: string;
}, signal: AbortSignal) {
  const query = new URLSearchParams();
  Object.entries(filters).forEach(([name, value]) => { if (value) query.set(name, value); });
  return getJson<OpenApiSchemas["TrainingAttemptPage"]>(`/api/v1/research-training/attempts?${query}`, token, signal);
}

export const readTrainingAttempt = (token: string, id: string, signal: AbortSignal) =>
  getJson<TrainingAttempt>(`/api/v1/research-training/attempts/${encodeURIComponent(id)}`, token, signal);

export const startTrainingAttempt = (token: string, input: TrainingStart, key: string) =>
  postJson<TrainingAttempt, TrainingStart>(`/api/v1/research-training/attempts`, input, token, { "Idempotency-Key": key });

export const importTrainingCases = (token: string, input: TrainingImport) =>
  postJson<OpenApiSchemas["TrainingImportRead"], TrainingImport>(`/api/v1/research-training/library`, input, token);

export const sealTrainingJudgment = (token: string, id: string, input: TrainingJudgment) =>
  putJson<TrainingAttempt, TrainingJudgment>(`/api/v1/research-training/attempts/${encodeURIComponent(id)}/judgment`, input, token);

export const revealTrainingResult = (token: string, id: string) =>
  putJson<TrainingAttempt, Record<string, never>>(`/api/v1/research-training/attempts/${encodeURIComponent(id)}/reveal`, {}, token);

export const recordTrainingReview = (token: string, id: string, input: TrainingReview) =>
  putJson<TrainingAttempt, TrainingReview>(`/api/v1/research-training/attempts/${encodeURIComponent(id)}/review`, input, token);

export const completeTrainingMilestone = (token: string, input: TrainingMilestone) =>
  postJson<OpenApiSchemas["TrainingMilestoneRead"], TrainingMilestone>(`/api/v1/research-training/milestones`, input, token);
