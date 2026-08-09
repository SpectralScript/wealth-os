import type {
  WorkflowApprovalRead,
  WorkflowCatalogItemRead,
  WorkflowRunCreate,
  WorkflowRunListItemRead,
  WorkflowRunRead,
  WorkflowRunSummaryRead,
  WorkflowRunStatus,
} from "@/types/workflow";

import { getJson, patchJson, postJson } from "./core";

export function fetchWorkflowCatalog(accessToken: string) {
  return getJson<WorkflowCatalogItemRead[]>("/api/v1/workflows/catalog", accessToken);
}

export function fetchWorkflowSummary(accessToken: string) {
  return getJson<WorkflowRunSummaryRead>("/api/v1/workflows/summary", accessToken);
}

export function fetchWorkflowRuns(accessToken: string, status?: WorkflowRunStatus | "ALL") {
  const query = status && status !== "ALL" ? `?status=${status}` : "";
  return getJson<WorkflowRunListItemRead[]>(`/api/v1/workflows/runs${query}`, accessToken);
}

export function fetchWorkflowRun(accessToken: string, runId: string) {
  return getJson<WorkflowRunRead>(`/api/v1/workflows/runs/${runId}`, accessToken);
}

export function createWorkflowRun(accessToken: string, payload: WorkflowRunCreate) {
  return postJson<WorkflowRunRead, WorkflowRunCreate>(
    "/api/v1/workflows/runs",
    payload,
    accessToken,
  );
}

export function startWorkflowRun(accessToken: string, runId: string, nextAction: string) {
  return patchJson<WorkflowRunRead, Record<string, string>>(
    `/api/v1/workflows/runs/${runId}/status`,
    {
      status: "IN_REVIEW",
      reason: "Human 已确认启动当前 WorkflowRun。",
      next_action: nextAction,
    },
    accessToken,
  );
}

export function decideWorkflowApproval(
  accessToken: string,
  runId: string,
  approvalId: string,
  decision: "APPROVED" | "REJECTED" | "REVISION_REQUIRED",
  nextAction: string,
) {
  return postJson<WorkflowApprovalRead, Record<string, unknown>>(
    `/api/v1/workflows/runs/${runId}/approvals/${approvalId}/decision`,
    {
      decision,
      decision_note:
        decision === "APPROVED" ? "已在工作流运行中心确认。" : "已在工作流运行中心退回处理。",
      conditions: [],
      next_action: nextAction,
    },
    accessToken,
  );
}
