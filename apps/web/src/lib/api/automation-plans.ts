import type { OpenApiSchemas } from "@/types/openapi.generated";

import { getJson, postJson, putJson } from "./core";

export type AutomationPlan = OpenApiSchemas["AutomationPlanRead"];
export type AutomationSpec = OpenApiSchemas["AutomationPlanSpec"];
export type AutomationPreview = OpenApiSchemas["AutomationPreview"];

export function fetchAutomationPlans(
  token: string, cursor: string, signal: AbortSignal, filters?: { limit: number; enabled: boolean },
) {
  const query = new URLSearchParams();
  if (cursor) query.set("cursor", cursor);
  if (filters) {
    query.set("limit", String(filters.limit));
    query.set("enabled", String(filters.enabled));
  }
  return getJson<OpenApiSchemas["AutomationPlanPage"]>(
    `/api/v1/automation-plans${query.size ? `?${query}` : ""}`,
    token, signal,
  );
}

export function fetchAutomationPlan(token: string, id: string, signal: AbortSignal) {
  return getJson<AutomationPlan>(`/api/v1/automation-plans/${encodeURIComponent(id)}`, token, signal);
}

export function createAutomationPlan(token: string, spec: AutomationSpec) {
  return postJson<AutomationPlan, AutomationSpec>("/api/v1/automation-plans", spec, token);
}

export function changeAutomationAvailability(token: string, plan: AutomationPlan) {
  return putJson<AutomationPlan, OpenApiSchemas["AutomationAvailability"]>(
    `/api/v1/automation-plans/${encodeURIComponent(plan.id)}/availability`,
    { enabled: !plan.enabled, revision: plan.revision }, token,
  );
}

export function previewAutomationPlan(token: string, id: string, at: string) {
  return postJson<AutomationPreview, OpenApiSchemas["AutomationPreviewRequest"]>(
    `/api/v1/automation-plans/${encodeURIComponent(id)}/preview`, { at }, token,
  );
}

export type AutomationOccurrence = OpenApiSchemas["AutomationOccurrenceRead"];
export type AutomationNotice = OpenApiSchemas["AutomationNotice"];

export function fetchAutomationNotices(token: string, planId: string, signal: AbortSignal) {
  return getJson<OpenApiSchemas["AutomationNotices"]>(
    `/api/v1/automation-plans/${encodeURIComponent(planId)}/notices`, token, signal,
  );
}

export function fetchAutomationOccurrences(token: string, planId: string, before: string, signal: AbortSignal) {
  return getJson<OpenApiSchemas["AutomationOccurrencePage"]>(
    `/api/v1/automation-plans/${encodeURIComponent(planId)}/occurrences${before ? `?before=${encodeURIComponent(before)}` : ""}`,
    token, signal,
  );
}

export function backfillAutomationOccurrence(token: string, planId: string, occurrenceId: string) {
  return postJson<AutomationOccurrence, Record<string, never>>(
    `/api/v1/automation-plans/${encodeURIComponent(planId)}/occurrences/${encodeURIComponent(occurrenceId)}/backfill`,
    {}, token,
  );
}
