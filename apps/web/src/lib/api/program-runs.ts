import type {
  ExecutionRead,
  RunDetail,
  RunEnvironment,
  RunEvents,
  RunPage,
  RunSubmission,
  SavedResult,
  DataPreparationOptions,
  DataPreparationSubmission,
} from "@/types/program-run";

import { getJson, postJson } from "./core";

export const fetchDataPreparationOptions = (token: string, signal?: AbortSignal) =>
  getJson<DataPreparationOptions>("/api/v1/program-runs/data-preparations/options", token, signal);
export const submitDataPreparation = (token: string, body: DataPreparationSubmission, key: string) =>
  postJson<ExecutionRead, DataPreparationSubmission>("/api/v1/program-runs/data-preparations", body, token, { "Idempotency-Key": key });

export const fetchRunEnvironments = (token: string, signal?: AbortSignal) =>
  getJson<RunEnvironment[]>(`/api/v1/program-runs/environments`, token, signal);
export function fetchRuns(
  token: string,
  status: string,
  before?: string,
  signal?: AbortSignal,
  operation?: "factor.evaluate",
) {
  const query = new URLSearchParams({ limit: "20" });
  if (status !== "all") query.set("status", status);
  if (operation) query.set("operation", operation);
  if (before) query.set("before", before);
  return getJson<RunPage>(`/api/v1/program-runs?${query}`, token, signal);
}
export const fetchRunDetail = (
  token: string,
  id: string,
  signal?: AbortSignal,
) =>
  getJson<RunDetail>(
    `/api/v1/program-runs/${encodeURIComponent(id)}/console`,
    token,
    signal,
  );
export function fetchRunEvents(
  token: string,
  id: string,
  before?: string,
  signal?: AbortSignal,
) {
  const query = new URLSearchParams({ limit: "30" });
  if (before) query.set("before", before);
  return getJson<RunEvents>(
    `/api/v1/program-runs/${encodeURIComponent(id)}/events?${query}`,
    token,
    signal,
  );
}
export const submitRun = (token: string, body: RunSubmission, key: string) =>
  postJson<ExecutionRead, RunSubmission>("/api/v1/program-runs", body, token, {
    "Idempotency-Key": key,
  });
export const cancelRun = (
  token: string,
  id: string,
  version: number,
  requestId: string,
) =>
  postJson<
    ExecutionRead,
    { expected_version: number; request_id: string; reason: string }
  >(
    `/api/v1/program-runs/${encodeURIComponent(id)}/cancel`,
    {
      expected_version: version,
      request_id: requestId,
      reason: "用户通过运行控制台取消。",
    },
    token,
  );
export const retryRun = (
  token: string,
  id: string,
  version: number,
  key: string,
) =>
  postJson<ExecutionRead, { expected_version: number }>(
    `/api/v1/program-runs/${encodeURIComponent(id)}/retry`,
    { expected_version: version },
    token,
    { "Idempotency-Key": key },
  );
export const restoreRunResult = (token: string, id: string, version: number) =>
  postJson<ExecutionRead, { expected_version: number }>(
    `/api/v1/program-runs/${encodeURIComponent(id)}/restore-result`,
    { expected_version: version },
    token,
  );
export const readRunResult = (token: string, id: string, signal?: AbortSignal) =>
  getJson<SavedResult>(
    `/api/v1/program-runs/${encodeURIComponent(id)}/result?max_bytes=32768`,
    token,
    signal,
  );
