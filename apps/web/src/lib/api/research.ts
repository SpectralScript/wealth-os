import type {
  BacktestCreate,
  BacktestEquityPointRead,
  BacktestRunRead,
  BacktestTradeRead,
  PythonBacktestCreate,
  PythonBacktestParameterScanCreate,
  PythonStrategyValidationCreate,
  PythonVectorizedParameterScanCreate,
  QlibWorkflowCreate,
} from "@/types/backtest";
import type { JobRunRead, JobStatus, JobType } from "@/types/job";
import type { NewsArticleRead } from "@/types/news";
import type {
  FactorModelReleaseCreate,
  FactorModelReleaseRead,
  ResearchDataContextRead,
  ResearchHistoryItemRead,
  ResearchOverviewRead,
  ResearchRunRead,
  ResearchRunReviewRequest,
  RunArtifactRead,
} from "@/types/research";
import type {
  PythonStrategyCreate,
  SignalRead,
  StrategyHealthCheckRead,
  StrategyRead,
  StrategyRunRead,
  StrategyVersionLifecycleUpdate,
  StrategyVersionPromotionCreate,
  StrategyVersionPromotionRead,
  StrategyVersionRead,
} from "@/types/strategy";
import type {
  WatchlistCreate,
  WatchlistItemCreate,
  WatchlistItemRead,
  WatchlistItemUpdate,
  WatchlistRead,
} from "@/types/watchlist";

import {
  authHeaders,
  createRequestId,
  getApiBaseUrl,
  getJson,
  ApiClientError,
  patchJson,
  postJson,
} from "./core";

type ResearchOverviewParams = {
  highlightedSignalId?: string | null;
};

export function fetchResearchOverview(
  accessToken: string,
  params: ResearchOverviewParams = {},
): Promise<ResearchOverviewRead> {
  const searchParams = new URLSearchParams();
  if (params.highlightedSignalId) {
    searchParams.set("highlighted_signal_id", params.highlightedSignalId);
  }
  const query = searchParams.size > 0 ? `?${searchParams.toString()}` : "";
  return getJson<ResearchOverviewRead>(`/api/v1/research/overview${query}`, accessToken);
}

export function fetchResearchDataContext(
  accessToken: string,
  params: {
    symbol?: string | null;
    asOf?: string | null;
  } = {},
): Promise<ResearchDataContextRead> {
  const searchParams = new URLSearchParams();
  if (params.symbol) {
    searchParams.set("symbol", params.symbol);
  }
  if (params.asOf) {
    searchParams.set("as_of", params.asOf);
  }
  const query = searchParams.size > 0 ? `?${searchParams.toString()}` : "";
  return getJson<ResearchDataContextRead>(
    `/api/v1/research/data-context${query}`,
    accessToken,
  );
}

export function fetchWatchlists(accessToken: string): Promise<WatchlistRead[]> {
  return getJson<WatchlistRead[]>("/api/v1/watchlists", accessToken);
}

export function fetchNewsArticles(
  accessToken: string | null | undefined,
  filters?: {
    market?: string;
    symbol?: string;
    eventType?: string;
    importanceMin?: number;
    limit?: number;
    offset?: number;
    q?: string;
  },
): Promise<NewsArticleRead[]> {
  const params = new URLSearchParams();
  if (filters?.market) {
    params.set("market", filters.market);
  }
  if (filters?.symbol) {
    params.set("symbol", filters.symbol);
  }
  if (filters?.eventType) {
    params.set("event_type", filters.eventType);
  }
  if (filters?.importanceMin !== undefined) {
    params.set("importance_min", String(filters.importanceMin));
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  if (filters?.q) {
    params.set("q", filters.q);
  }
  const query = params.toString();
  return getJson<NewsArticleRead[]>(`/api/v1/news/articles${query ? `?${query}` : ""}`, accessToken);
}

export function fetchStrategies(accessToken: string | null | undefined): Promise<StrategyRead[]> {
  return getJson<StrategyRead[]>("/api/v1/strategies", accessToken);
}

export function createPythonStrategy(
  accessToken: string,
  payload: PythonStrategyCreate,
): Promise<StrategyRead> {
  return postJson<StrategyRead, PythonStrategyCreate>(
    "/api/v1/strategies/python",
    payload,
    accessToken,
  );
}

export function fetchStrategyVersions(
  accessToken: string | null | undefined,
  strategyId: string,
): Promise<StrategyVersionRead[]> {
  return getJson<StrategyVersionRead[]>(
    `/api/v1/strategies/${encodeURIComponent(strategyId)}/versions`,
    accessToken,
  );
}

export function checkStrategyVersionHealth(
  accessToken: string,
  strategyId: string,
  strategyVersionId: string,
): Promise<StrategyVersionRead> {
  return postJson<StrategyVersionRead, Record<string, never>>(
    `/api/v1/strategies/${encodeURIComponent(strategyId)}/versions/${encodeURIComponent(strategyVersionId)}/health-check`,
    {},
    accessToken,
  );
}

export function fetchStrategyVersionHealthChecks(
  accessToken: string,
  strategyId: string,
  strategyVersionId: string,
  limit = 20,
): Promise<StrategyHealthCheckRead[]> {
  const params = new URLSearchParams({ limit: String(limit) });
  return getJson<StrategyHealthCheckRead[]>(
    `/api/v1/strategies/${encodeURIComponent(strategyId)}/versions/${encodeURIComponent(strategyVersionId)}/health-checks?${params.toString()}`,
    accessToken,
  );
}

export function updateStrategyVersionLifecycle(
  accessToken: string,
  strategyId: string,
  strategyVersionId: string,
  payload: StrategyVersionLifecycleUpdate,
): Promise<StrategyVersionRead> {
  return postJson<StrategyVersionRead, StrategyVersionLifecycleUpdate>(
    `/api/v1/strategies/${encodeURIComponent(strategyId)}/versions/${encodeURIComponent(strategyVersionId)}/lifecycle`,
    payload,
    accessToken,
  );
}

export function fetchSignals(
  accessToken: string | null | undefined,
  filters?: {
    id?: string;
    market?: string;
    symbol?: string;
    status?: string;
    direction?: string;
    strategyCode?: string;
    limit?: number;
    offset?: number;
  },
): Promise<SignalRead[]> {
  const params = new URLSearchParams();
  if (filters?.id) {
    params.set("id", filters.id);
  }
  if (filters?.market) {
    params.set("market", filters.market);
  }
  if (filters?.symbol) {
    params.set("symbol", filters.symbol);
  }
  if (filters?.status) {
    params.set("status", filters.status);
  }
  if (filters?.direction) {
    params.set("direction", filters.direction);
  }
  if (filters?.strategyCode) {
    params.set("strategy_code", filters.strategyCode);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  const query = params.toString();
  return getJson<SignalRead[]>(`/api/v1/signals${query ? `?${query}` : ""}`, accessToken);
}

export function fetchStrategyRuns(
  accessToken: string | null | undefined,
  filters?: { status?: string; strategyCode?: string; limit?: number; offset?: number },
): Promise<StrategyRunRead[]> {
  const params = new URLSearchParams();
  if (filters?.status) {
    params.set("status", filters.status);
  }
  if (filters?.strategyCode) {
    params.set("strategy_code", filters.strategyCode);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  const query = params.toString();
  return getJson<StrategyRunRead[]>(
    `/api/v1/strategy-runs${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function fetchBacktests(
  accessToken: string | null | undefined,
  filters?: { strategyCode?: string; status?: string; limit?: number; offset?: number },
): Promise<BacktestRunRead[]> {
  const params = new URLSearchParams();
  if (filters?.strategyCode) {
    params.set("strategy_code", filters.strategyCode);
  }
  if (filters?.status) {
    params.set("status", filters.status);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  const query = params.toString();
  return getJson<BacktestRunRead[]>(`/api/v1/backtests${query ? `?${query}` : ""}`, accessToken);
}

export function createBacktest(
  accessToken: string,
  payload: BacktestCreate,
): Promise<BacktestRunRead> {
  return postJson<BacktestRunRead, BacktestCreate>("/api/v1/backtests", payload, accessToken);
}

export function createPythonBacktestJob(
  accessToken: string,
  payload: PythonBacktestCreate,
): Promise<JobRunRead> {
  return postJson<JobRunRead, PythonBacktestCreate>(
    "/api/v1/backtests/python/runs",
    payload,
    accessToken,
    { "Idempotency-Key": createRequestId() },
  );
}

export function createPythonParameterScanJob(
  accessToken: string,
  payload: PythonBacktestParameterScanCreate,
): Promise<JobRunRead> {
  return postJson<JobRunRead, PythonBacktestParameterScanCreate>(
    "/api/v1/backtests/python/parameter-scans",
    payload,
    accessToken,
    { "Idempotency-Key": createRequestId() },
  );
}

export function createPythonVectorizedScanJob(
  accessToken: string,
  payload: PythonVectorizedParameterScanCreate,
): Promise<JobRunRead> {
  return postJson<JobRunRead, PythonVectorizedParameterScanCreate>(
    "/api/v1/backtests/python/vectorized-scans",
    payload,
    accessToken,
    { "Idempotency-Key": createRequestId() },
  );
}

export function createPythonStrategyValidationJob(
  accessToken: string,
  payload: PythonStrategyValidationCreate,
): Promise<JobRunRead> {
  return postJson<JobRunRead, PythonStrategyValidationCreate>(
    "/api/v1/backtests/python/strategy-validations",
    payload,
    accessToken,
    { "Idempotency-Key": createRequestId() },
  );
}

export function createQlibWorkflowJob(
  accessToken: string,
  payload: QlibWorkflowCreate,
): Promise<JobRunRead> {
  return postJson<JobRunRead, QlibWorkflowCreate>(
    "/api/v1/research/qlib/workflows",
    payload,
    accessToken,
    { "Idempotency-Key": createRequestId() },
  );
}

export function fetchJobs(
  accessToken: string,
  filters?: {
    jobType?: JobType;
    status?: JobStatus;
    limit?: number;
    offset?: number;
  },
): Promise<JobRunRead[]> {
  const params = new URLSearchParams();
  if (filters?.jobType) {
    params.set("job_type", filters.jobType);
  }
  if (filters?.status) {
    params.set("status", filters.status);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  const query = params.toString();
  return getJson<JobRunRead[]>(`/api/v1/jobs${query ? `?${query}` : ""}`, accessToken);
}

export function fetchJob(accessToken: string, jobId: string): Promise<JobRunRead> {
  return getJson<JobRunRead>(`/api/v1/jobs/${encodeURIComponent(jobId)}`, accessToken);
}

export function fetchResearchRun(
  accessToken: string,
  researchRunId: string,
): Promise<ResearchRunRead> {
  return getJson<ResearchRunRead>(
    `/api/v1/research/runs/${encodeURIComponent(researchRunId)}`,
    accessToken,
  );
}

export function fetchResearchRuns(
  accessToken: string,
  filters?: {
    runType?: string;
    reviewStatus?: ResearchRunRead["review_status"];
    limit?: number;
    offset?: number;
  },
): Promise<ResearchRunRead[]> {
  const params = new URLSearchParams();
  if (filters?.runType) {
    params.set("run_type", filters.runType);
  }
  if (filters?.reviewStatus) {
    params.set("review_status", filters.reviewStatus);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  const query = params.toString();
  return getJson<ResearchRunRead[]>(
    `/api/v1/research/runs${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function fetchResearchHistory(
  accessToken: string,
  filters?: {
    sourceType?: ResearchHistoryItemRead["source_type"];
    limit?: number;
    offset?: number;
  },
): Promise<ResearchHistoryItemRead[]> {
  const params = new URLSearchParams();
  if (filters?.sourceType) {
    params.set("source_type", filters.sourceType);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  const query = params.toString();
  return getJson<ResearchHistoryItemRead[]>(
    `/api/v1/research/history${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export async function fetchResearchArtifactJson<TResponse>(
  accessToken: string,
  artifact: Pick<RunArtifactRead, "id" | "sha256" | "content_encoding">,
): Promise<TResponse> {
  const response = await fetch(
    `${getApiBaseUrl()}/api/v1/research/artifacts/${encodeURIComponent(artifact.id)}/content`,
    {
      headers: authHeaders(accessToken),
      cache: "no-store",
    },
  );
  if (!response.ok) {
    throw await ApiClientError.fromResponse(response);
  }
  const responseSha256 = response.headers.get("etag")?.replaceAll('"', "");
  if (responseSha256 && responseSha256 !== artifact.sha256) {
    throw new Error("研究制品版本与元数据不一致，请刷新后重试。");
  }
  if (artifact.content_encoding !== "gzip") {
    return response.json() as Promise<TResponse>;
  }
  if (!response.body || typeof DecompressionStream === "undefined") {
    throw new Error("当前浏览器不支持读取 gzip 研究制品，请升级浏览器。");
  }
  const decompressed = response.body.pipeThrough(new DecompressionStream("gzip"));
  return new Response(decompressed).json() as Promise<TResponse>;
}

export function reviewResearchRun(
  accessToken: string,
  researchRunId: string,
  payload: ResearchRunReviewRequest,
): Promise<ResearchRunRead> {
  return patchJson<ResearchRunRead, ResearchRunReviewRequest>(
    `/api/v1/research/runs/${encodeURIComponent(researchRunId)}/review`,
    payload,
    accessToken,
  );
}

export function promoteStrategyVersion(
  accessToken: string,
  researchRunId: string,
  payload: StrategyVersionPromotionCreate,
): Promise<StrategyVersionPromotionRead> {
  return postJson<StrategyVersionPromotionRead, StrategyVersionPromotionCreate>(
    `/api/v1/research/runs/${encodeURIComponent(researchRunId)}/strategy-promotions`,
    payload,
    accessToken,
  );
}

export function fetchFactorModelReleases(
  accessToken: string,
): Promise<FactorModelReleaseRead[]> {
  return getJson<FactorModelReleaseRead[]>("/api/v1/research/factor-models", accessToken);
}

export function publishFactorModelRelease(
  accessToken: string,
  researchRunId: string,
  payload: FactorModelReleaseCreate,
): Promise<FactorModelReleaseRead> {
  return postJson<FactorModelReleaseRead, FactorModelReleaseCreate>(
    `/api/v1/research/runs/${encodeURIComponent(researchRunId)}/factor-model-release`,
    payload,
    accessToken,
  );
}

export function cancelJob(accessToken: string, jobId: string): Promise<JobRunRead> {
  return postJson<JobRunRead, Record<string, never>>(
    `/api/v1/jobs/${encodeURIComponent(jobId)}/cancel`,
    {},
    accessToken,
  );
}

export function fetchBacktestDetail(
  accessToken: string | null | undefined,
  backtestId: string,
): Promise<BacktestRunRead> {
  return getJson<BacktestRunRead>(
    `/api/v1/backtests/${encodeURIComponent(backtestId)}`,
    accessToken,
  );
}

export function fetchBacktestEquity(
  accessToken: string | null | undefined,
  backtestId: string,
): Promise<BacktestEquityPointRead[]> {
  return getJson<BacktestEquityPointRead[]>(
    `/api/v1/backtests/${encodeURIComponent(backtestId)}/equity`,
    accessToken,
  );
}

export function fetchBacktestTrades(
  accessToken: string | null | undefined,
  backtestId: string,
): Promise<BacktestTradeRead[]> {
  return getJson<BacktestTradeRead[]>(
    `/api/v1/backtests/${encodeURIComponent(backtestId)}/trades`,
    accessToken,
  );
}

export function createWatchlist(
  accessToken: string,
  payload: WatchlistCreate,
): Promise<WatchlistRead> {
  return postJson<WatchlistRead, WatchlistCreate>("/api/v1/watchlists", payload, accessToken);
}

export function addWatchlistItem(
  accessToken: string,
  watchlistId: string,
  payload: WatchlistItemCreate,
): Promise<WatchlistItemRead> {
  return postJson<WatchlistItemRead, WatchlistItemCreate>(
    `/api/v1/watchlists/${encodeURIComponent(watchlistId)}/items`,
    payload,
    accessToken,
  );
}

export function updateWatchlistItem(
  accessToken: string,
  watchlistId: string,
  itemId: string,
  payload: WatchlistItemUpdate,
): Promise<WatchlistItemRead> {
  return patchJson<WatchlistItemRead, WatchlistItemUpdate>(
    `/api/v1/watchlists/${encodeURIComponent(watchlistId)}/items/${encodeURIComponent(itemId)}`,
    payload,
    accessToken,
  );
}

export async function deleteWatchlistItem(
  accessToken: string,
  watchlistId: string,
  itemId: string,
): Promise<void> {
  const response = await fetch(
    `${getApiBaseUrl()}/api/v1/watchlists/${encodeURIComponent(
      watchlistId,
    )}/items/${encodeURIComponent(itemId)}`,
    {
      method: "DELETE",
      headers: {
        Authorization: `Bearer ${accessToken}`,
      },
    },
  );

  if (!response.ok) {
    throw await ApiClientError.fromResponse(response);
  }
}
