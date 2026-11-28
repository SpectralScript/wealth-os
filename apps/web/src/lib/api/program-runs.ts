import type {
  BacktestDetailsRead,
  BacktestDetailSection,
  BacktestOverviewRead,
  ExecutionRead,
  FixedBacktestSubmission,
  RunDetail,
  RunEnvironment,
  RunEvents,
  RunPage,
  RunSubmission,
  SavedResult,
  DataPreparationOptions,
  DataPreparationSubmission,
} from "@/types/program-run";
import type { OpenApiSchemas } from "@/types/openapi.generated";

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
  operation?: "factor.evaluate" | "strategy.run" | "backtest.fixed" | "model.baseline" | "model.validate",
  readableResults = false,
) {
  const query = new URLSearchParams({ limit: "20" });
  if (status !== "all") query.set("status", status);
  if (operation) query.set("operation", operation);
  if (before) query.set("before", before);
  if (readableResults) query.set("readable_results", "true");
  return getJson<RunPage>(`/api/v1/program-runs?${query}`, token, signal);
}

export function fetchTaskRuns(token: string, filters: {
  scope: "attention" | "search";
  before?: string;
  operation?: string;
  status?: string;
  term?: string;
  savedOnly?: boolean;
}, signal: AbortSignal) {
  const query = new URLSearchParams({ scope: filters.scope, limit: "20" });
  if (filters.before) query.set("before", filters.before);
  if (filters.operation) query.set("operation", filters.operation);
  if (filters.status) query.set("status", filters.status);
  if (filters.term) query.set("q", filters.term);
  if (filters.savedOnly) query.set("readable_results", "true");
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

export const fetchFixedBacktestMarketOptions = (token: string, sourceRunId: string, signal?: AbortSignal) =>
  getJson<OpenApiSchemas["RealMarketOption"][]>(
    `/api/v1/program-runs/${encodeURIComponent(sourceRunId)}/fixed-backtest-markets`, token, signal,
  );

export const submitFixedBacktest = (
  token: string,
  sourceRunId: string,
  body: FixedBacktestSubmission,
  key: string,
) =>
  postJson<ExecutionRead, FixedBacktestSubmission>(
    `/api/v1/program-runs/${encodeURIComponent(sourceRunId)}/fixed-backtests`,
    body,
    token,
    { "Idempotency-Key": key },
  );

export const fetchBacktestOverview = (token: string, runId: string, signal?: AbortSignal) =>
  getJson<BacktestOverviewRead>(
    `/api/v1/program-runs/${encodeURIComponent(runId)}/backtest-overview`,
    token,
    signal,
  );

export const fetchBacktestProvenance = (token: string, runId: string, signal?: AbortSignal) =>
  getJson<OpenApiSchemas["BacktestProvenanceRead"]>(
    `/api/v1/program-runs/${encodeURIComponent(runId)}/backtest-provenance`, token, signal,
  );

export function fetchBacktestDetails(
  token: string, runId: string, section: BacktestDetailSection, page: number, signal?: AbortSignal,
) {
  const search = new URLSearchParams({ section, page: String(page) });
  return getJson<BacktestDetailsRead>(
    `/api/v1/program-runs/${encodeURIComponent(runId)}/backtest-details?${search}`,
    token, signal,
  );
}

export function fetchModelValidations(token: string, runId: string, before: string, signal?: AbortSignal) {
  const query = new URLSearchParams();
  if (before) query.set("before", before);
  return getJson<RunPage>(
    `/api/v1/program-runs/${encodeURIComponent(runId)}/model-validations?${query}`, token, signal,
  );
}

export function submitModelValidation(token: string, runId: string, artifactHash: string, key: string) {
  return postJson<ExecutionRead, OpenApiSchemas["ModelValidationCreate"]>(
    `/api/v1/program-runs/${encodeURIComponent(runId)}/model-validations`,
    { baseline_artifact_hash: artifactHash },
    token,
    { "Idempotency-Key": key },
  );
}
