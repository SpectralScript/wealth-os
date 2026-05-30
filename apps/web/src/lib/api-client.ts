import type { HealthResponse } from "@/types/health";
import type {
  DailyBarRead,
  DataQualityResultRead,
  IngestionJobRead,
} from "@/types/market-data";
import type {
  LoginRequest,
  LogoutRequest,
  LogoutResponse,
  RefreshRequest,
  RegisterRequest,
  SessionRead,
  TokenResponse,
  UserRead,
} from "@/types/auth";
import type {
  BacktestCreate,
  BacktestEquityPointRead,
  BacktestRunRead,
  BacktestTradeRead,
} from "@/types/backtest";
import type { BrokerStatusRead } from "@/types/broker";
import type {
  AshareBootstrapRunRead,
  AshareBootstrapRunRequest,
  AshareBootstrapStatusRead,
  DataItemRecordListRead,
  DataJobRead,
  DataJobRunRequest,
  DataJobWorkbenchRead,
  DataDimensionSourceSelectionUpdate,
  DataOverviewRead,
  DataProviderCatalogRead,
  DataProviderConfigUpdate,
  DataProviderHealthRead,
  DataProviderWithHealthRead,
  DataQualityIssueRead,
  DataDimensionCatalogRead,
  DataSourceSelectionBulkRead,
} from "@/types/datahub";
import type {
  InstrumentListResponse,
  InstrumentProfileRead,
  InstrumentRead,
  MarketCalendarRead,
  MarketRead,
  MarketRuleRead,
  MarketSessionRead,
} from "@/types/market";
import type { NewsArticleRead } from "@/types/news";
import type {
  OrderPlanApproveRequest,
  OrderPlanCreate,
  OrderPlanRead,
  OrderPlanRejectRequest,
  OrderPlanRiskCheckRequest,
  OrderRead,
  TradeRead,
} from "@/types/order";
import type { PortfolioRead, PortfolioSummaryRead, PositionRead } from "@/types/portfolio";
import type { PublicMarketOverview } from "@/types/public-market";
import type { RiskCheckCreate, RiskCheckResultRead } from "@/types/risk";
import type {
  DailyReviewCreate,
  DailyReviewRead,
  MistakeReviewRead,
  MonthlyReviewGenerate,
  MonthlyReviewRead,
  PerformanceDailyRead,
  ReviewOverviewRead,
  TradeReviewCreate,
  TradeReviewRead,
} from "@/types/review";
import type { SignalRead, StrategyRead, StrategyRunRead, StrategyVersionRead } from "@/types/strategy";
import type { SettingsOverviewRead } from "@/types/settings";
import type { SystemStatusResponse } from "@/types/system";
import type { TradingOverviewFilters, TradingOverviewRead } from "@/types/trading";
import type {
  WatchlistCreate,
  WatchlistItemCreate,
  WatchlistItemRead,
  WatchlistItemUpdate,
  WatchlistRead,
} from "@/types/watchlist";

const DEFAULT_API_BASE_URL = "http://localhost:8000";

const errorMessages: Record<string, string> = {
  "Email is already registered.": "该邮箱已注册。",
  "Email already registered.": "该邮箱已注册。",
  "Invalid email or password.": "邮箱或密码不正确。",
  "Invalid refresh token.": "刷新会话已失效，请重新登录。",
  "Invalid token.": "登录状态已失效，请重新登录。",
  "Session not found.": "未找到该登录会话。",
  "无效的访问令牌。": "登录状态已失效，请重新登录。",
  "无效的刷新令牌。": "刷新会话已失效，请重新登录。",
};

export function getApiBaseUrl() {
  return process.env.NEXT_PUBLIC_API_BASE_URL || DEFAULT_API_BASE_URL;
}

export async function fetchHealth(): Promise<HealthResponse> {
  const response = await fetch(`${getApiBaseUrl()}/health`, {
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(`健康检查失败，状态码 ${response.status}`);
  }

  return response.json() as Promise<HealthResponse>;
}

export async function fetchPublicMarketOverview(): Promise<PublicMarketOverview> {
  const response = await fetch("/api/public-market", {
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(`公开行情加载失败，状态码 ${response.status}`);
  }

  return response.json() as Promise<PublicMarketOverview>;
}

export function fetchSystemStatus(accessToken: string): Promise<SystemStatusResponse> {
  return getJson<SystemStatusResponse>("/api/v1/system/status", accessToken);
}

export function fetchBrokerStatus(accessToken: string): Promise<BrokerStatusRead> {
  return getJson<BrokerStatusRead>("/api/v1/brokers/status", accessToken);
}

export function fetchSettingsOverview(accessToken: string): Promise<SettingsOverviewRead> {
  return getJson<SettingsOverviewRead>("/api/v1/settings/overview", accessToken);
}

async function parseError(response: Response) {
  const payload = (await response.json().catch(() => null)) as { detail?: string } | null;
  const detail = payload?.detail;
  return detail ? (errorMessages[detail] ?? detail) : `请求失败，状态码 ${response.status}`;
}

function authHeaders(accessToken?: string | null): HeadersInit {
  return accessToken ? { Authorization: `Bearer ${accessToken}` } : {};
}

async function getJson<TResponse>(
  path: string,
  accessToken?: string | null,
): Promise<TResponse> {
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    headers: authHeaders(accessToken),
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(await parseError(response));
  }

  return response.json() as Promise<TResponse>;
}

async function postJson<TResponse, TBody>(
  path: string,
  body: TBody,
  accessToken?: string,
): Promise<TResponse> {
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
    },
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    throw new Error(await parseError(response));
  }

  return response.json() as Promise<TResponse>;
}

async function putJson<TResponse, TBody>(
  path: string,
  body: TBody,
  accessToken?: string,
): Promise<TResponse> {
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    method: "PUT",
    headers: {
      "Content-Type": "application/json",
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
    },
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    throw new Error(await parseError(response));
  }

  return response.json() as Promise<TResponse>;
}

async function patchJson<TResponse, TBody>(
  path: string,
  body: TBody,
  accessToken?: string,
): Promise<TResponse> {
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
    },
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    throw new Error(await parseError(response));
  }

  return response.json() as Promise<TResponse>;
}

export function register(payload: RegisterRequest): Promise<TokenResponse> {
  return postJson<TokenResponse, RegisterRequest>("/api/v1/auth/register", payload);
}

export function login(payload: LoginRequest): Promise<TokenResponse> {
  return postJson<TokenResponse, LoginRequest>("/api/v1/auth/login", payload);
}

export function refreshSession(payload: RefreshRequest): Promise<TokenResponse> {
  return postJson<TokenResponse, RefreshRequest>("/api/v1/auth/refresh", payload);
}

export function logout(payload: LogoutRequest, accessToken: string): Promise<LogoutResponse> {
  return postJson<LogoutResponse, LogoutRequest>("/api/v1/auth/logout", payload, accessToken);
}

export async function fetchMe(accessToken: string): Promise<UserRead> {
  const response = await fetch(`${getApiBaseUrl()}/api/v1/auth/me`, {
    headers: {
      Authorization: `Bearer ${accessToken}`,
    },
    cache: "no-store",
  });

  if (!response.ok) {
    throw new Error(`获取当前用户失败，状态码 ${response.status}`);
  }

  return response.json() as Promise<UserRead>;
}

export async function fetchSessions(accessToken: string): Promise<SessionRead[]> {
  return getJson<SessionRead[]>("/api/v1/auth/sessions", accessToken);
}

export async function revokeSession(accessToken: string, sessionId: string): Promise<void> {
  const response = await fetch(`${getApiBaseUrl()}/api/v1/auth/sessions/${sessionId}`, {
    method: "DELETE",
    headers: {
      Authorization: `Bearer ${accessToken}`,
    },
  });

  if (!response.ok) {
    throw new Error(await parseError(response));
  }
}

export function fetchMarkets(accessToken?: string | null): Promise<MarketRead[]> {
  return getJson<MarketRead[]>("/api/v1/markets", accessToken);
}

export function fetchMarketCalendar(
  accessToken: string | null | undefined,
  marketCode: string,
  range?: { start?: string; end?: string; month?: string },
): Promise<MarketCalendarRead[]> {
  const params = new URLSearchParams();
  if (range?.month) {
    params.set("month", range.month);
  }
  if (range?.start) {
    params.set("start", range.start);
  }
  if (range?.end) {
    params.set("end", range.end);
  }
  const query = params.toString();
  return getJson<MarketCalendarRead[]>(
    `/api/v1/markets/${marketCode}/calendar${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function fetchMarketRules(
  accessToken: string | null | undefined,
  marketCode: string,
  filters?: string | { tradeDate?: string; ruleCode?: string; exchange?: string },
): Promise<MarketRuleRead[]> {
  const normalizedFilters = typeof filters === "string" ? { tradeDate: filters } : filters;
  const params = new URLSearchParams();
  if (normalizedFilters?.tradeDate) {
    params.set("trade_date", normalizedFilters.tradeDate);
  }
  if (normalizedFilters?.ruleCode) {
    params.set("rule_code", normalizedFilters.ruleCode);
  }
  if (normalizedFilters?.exchange) {
    params.set("exchange", normalizedFilters.exchange);
  }
  const query = params.toString();
  return getJson<MarketRuleRead[]>(
    `/api/v1/markets/${marketCode}/rules${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function fetchMarketSessions(
  accessToken: string | null | undefined,
  marketCode: string,
): Promise<MarketSessionRead[]> {
  return getJson<MarketSessionRead[]>(`/api/v1/markets/${marketCode}/sessions`, accessToken);
}

export function fetchInstruments(
  accessToken?: string | null,
  filters?: {
    market?: string;
    q?: string;
    limit?: number;
    offset?: number;
    sort?: "market" | "-market" | "symbol" | "-symbol" | "name" | "-name";
  },
): Promise<InstrumentListResponse> {
  const params = new URLSearchParams();
  if (filters?.market) {
    params.set("market", filters.market);
  }
  if (filters?.q) {
    params.set("q", filters.q);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  if (filters?.sort) {
    params.set("sort", filters.sort);
  }
  const query = params.toString();
  return getJson<InstrumentListResponse>(
    `/api/v1/instruments${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function fetchInstrument(
  accessToken: string | null | undefined,
  marketCode: string,
  symbol: string,
): Promise<InstrumentRead> {
  return getJson<InstrumentRead>(
    `/api/v1/instruments/${encodeURIComponent(marketCode)}/${encodeURIComponent(symbol)}`,
    accessToken,
  );
}

export function fetchInstrumentProfile(
  accessToken: string | null | undefined,
  marketCode: string,
  symbol: string,
): Promise<InstrumentProfileRead> {
  return getJson<InstrumentProfileRead>(
    `/api/v1/instruments/${encodeURIComponent(marketCode)}/${encodeURIComponent(symbol)}/profile`,
    accessToken,
  );
}

export function fetchDailyBars(
  accessToken: string | null | undefined,
  filters: {
    market: string;
    symbol: string;
    start?: string;
    end?: string;
    limit?: number;
  },
): Promise<DailyBarRead[]> {
  const params = new URLSearchParams();
  params.set("market", filters.market);
  params.set("symbol", filters.symbol);
  if (filters.start) {
    params.set("start", filters.start);
  }
  if (filters.end) {
    params.set("end", filters.end);
  }
  if (filters.limit) {
    params.set("limit", String(filters.limit));
  }
  return getJson<DailyBarRead[]>(`/api/v1/market-data/daily-bars?${params}`, accessToken);
}

export function fetchIngestionJobs(
  accessToken: string | null | undefined,
  filters?: { status?: string; limit?: number },
): Promise<IngestionJobRead[]> {
  const params = new URLSearchParams();
  if (filters?.status) {
    params.set("status", filters.status);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  const query = params.toString();
  return getJson<IngestionJobRead[]>(
    `/api/v1/market-data/ingestion-jobs${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function fetchQualityResults(
  accessToken: string | null | undefined,
  filters?: { severity?: string; checkCode?: string; limit?: number },
): Promise<DataQualityResultRead[]> {
  const params = new URLSearchParams();
  if (filters?.severity) {
    params.set("severity", filters.severity);
  }
  if (filters?.checkCode) {
    params.set("check_code", filters.checkCode);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  const query = params.toString();
  return getJson<DataQualityResultRead[]>(
    `/api/v1/market-data/quality-results${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function fetchDataProviders(
  accessToken: string | null | undefined,
  filters?: { enabled?: boolean },
): Promise<DataProviderWithHealthRead[]> {
  const params = new URLSearchParams();
  if (filters?.enabled !== undefined) {
    params.set("enabled", String(filters.enabled));
  }
  const query = params.toString();
  return getJson<DataProviderWithHealthRead[]>(
    `/api/v1/data/providers${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function fetchDataProviderCatalog(
  accessToken: string | null | undefined,
): Promise<DataProviderCatalogRead> {
  return getJson<DataProviderCatalogRead>("/api/v1/data/provider-catalog", accessToken);
}

export function fetchDataOverview(
  accessToken: string | null | undefined,
): Promise<DataOverviewRead> {
  return getJson<DataOverviewRead>("/api/v1/data/overview", accessToken);
}

export function fetchDataDimensions(
  accessToken: string | null | undefined,
  filters?: {
    q?: string;
    category?: string;
    statusFilter?: string;
    importance?: string;
    qualityStatus?: string;
    issueType?: string;
  },
): Promise<DataDimensionCatalogRead> {
  const params = new URLSearchParams();
  if (filters?.q) {
    params.set("q", filters.q);
  }
  if (filters?.category) {
    params.set("category", filters.category);
  }
  if (filters?.statusFilter) {
    params.set("status_filter", filters.statusFilter);
  }
  if (filters?.importance) {
    params.set("importance", filters.importance);
  }
  if (filters?.qualityStatus) {
    params.set("quality_status", filters.qualityStatus);
  }
  if (filters?.issueType) {
    params.set("issue_type", filters.issueType);
  }
  const query = params.toString();
  return getJson<DataDimensionCatalogRead>(
    `/api/v1/data/dimensions${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function saveDataProviderConfig(
  accessToken: string,
  code: string,
  payload: DataProviderConfigUpdate,
): Promise<DataProviderWithHealthRead> {
  return putJson<DataProviderWithHealthRead, DataProviderConfigUpdate>(
    `/api/v1/data/providers/${code}/config`,
    payload,
    accessToken,
  );
}

export function testDataProviderConnection(
  accessToken: string,
  code: string,
): Promise<DataProviderHealthRead> {
  return postJson<DataProviderHealthRead, Record<string, never>>(
    `/api/v1/data/providers/${code}/health-check`,
    {},
    accessToken,
  );
}

export function testAllDataProviderConnections(
  accessToken: string,
): Promise<DataProviderHealthRead[]> {
  return postJson<DataProviderHealthRead[], Record<string, never>>(
    "/api/v1/data/providers/health-checks",
    {},
    accessToken,
  );
}

export function saveDataDimensionSourceSelections(
  accessToken: string,
  dimensionCode: string,
  payload: DataDimensionSourceSelectionUpdate,
): Promise<DataSourceSelectionBulkRead> {
  return putJson<DataSourceSelectionBulkRead, DataDimensionSourceSelectionUpdate>(
    `/api/v1/data/dimensions/${encodeURIComponent(dimensionCode)}/source-selections`,
    payload,
    accessToken,
  );
}

export function fetchDataJobs(
  accessToken: string | null | undefined,
  filters?: {
    providerCode?: string;
    dataset?: string;
    statusFilter?: string;
    limit?: number;
  },
): Promise<DataJobRead[]> {
  const params = new URLSearchParams();
  if (filters?.providerCode) {
    params.set("provider_code", filters.providerCode);
  }
  if (filters?.dataset) {
    params.set("dataset", filters.dataset);
  }
  if (filters?.statusFilter) {
    params.set("status_filter", filters.statusFilter);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  const query = params.toString();
  return getJson<DataJobRead[]>(`/api/v1/data/jobs${query ? `?${query}` : ""}`, accessToken);
}

export function fetchDataJobWorkbench(
  accessToken: string | null | undefined,
  filters?: {
    providerCode?: string;
    dataset?: string;
    statusFilter?: string;
    jobType?: string;
    search?: string;
    limit?: number;
    offset?: number;
  },
): Promise<DataJobWorkbenchRead> {
  const params = new URLSearchParams();
  if (filters?.providerCode) {
    params.set("provider_code", filters.providerCode);
  }
  if (filters?.dataset) {
    params.set("dataset", filters.dataset);
  }
  if (filters?.statusFilter) {
    params.set("status_filter", filters.statusFilter);
  }
  if (filters?.jobType) {
    params.set("job_type", filters.jobType);
  }
  if (filters?.search) {
    params.set("search", filters.search);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset != null) {
    params.set("offset", String(filters.offset));
  }
  const query = params.toString();
  return getJson<DataJobWorkbenchRead>(
    `/api/v1/data/jobs/workbench${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function fetchDataItemRecords(
  accessToken: string | null | undefined,
  dataItemCode: string,
  filters?: {
    providerCode?: string;
    key?: Record<string, string>;
    limit?: number;
    offset?: number;
  },
): Promise<DataItemRecordListRead> {
  const params = new URLSearchParams();
  if (filters?.providerCode) {
    params.set("provider_code", filters.providerCode);
  }
  if (filters?.key) {
    for (const [field, value] of Object.entries(filters.key)) {
      params.append("key", `${field}=${value}`);
    }
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset != null) {
    params.set("offset", String(filters.offset));
  }
  const query = params.toString();
  return getJson<DataItemRecordListRead>(
    `/api/v1/data/items/${encodeURIComponent(dataItemCode)}/records${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function runDataJob(
  accessToken: string,
  payload: DataJobRunRequest,
): Promise<DataJobRead> {
  return postJson<DataJobRead, DataJobRunRequest>("/api/v1/data/jobs/run", payload, accessToken);
}

export function fetchAshareBootstrapStatus(
  accessToken: string,
): Promise<AshareBootstrapStatusRead> {
  return getJson<AshareBootstrapStatusRead>("/api/v1/data/bootstrap/ashare", accessToken);
}

export function runAshareBootstrap(
  accessToken: string,
  payload: AshareBootstrapRunRequest,
): Promise<AshareBootstrapRunRead> {
  return postJson<AshareBootstrapRunRead, AshareBootstrapRunRequest>(
    "/api/v1/data/bootstrap/ashare/run",
    payload,
    accessToken,
  );
}

export function fetchDataQualityIssues(
  accessToken: string | null | undefined,
  filters?: {
    statusFilter?: string;
    severity?: string;
    dataset?: string;
    symbol?: string;
    limit?: number;
  },
): Promise<DataQualityIssueRead[]> {
  const params = new URLSearchParams();
  if (filters?.statusFilter) {
    params.set("status_filter", filters.statusFilter);
  }
  if (filters?.severity) {
    params.set("severity", filters.severity);
  }
  if (filters?.dataset) {
    params.set("dataset", filters.dataset);
  }
  if (filters?.symbol) {
    params.set("symbol", filters.symbol);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  const query = params.toString();
  return getJson<DataQualityIssueRead[]>(
    `/api/v1/data/quality/issues${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function resolveDataQualityIssue(
  accessToken: string,
  issueId: string,
): Promise<DataQualityIssueRead> {
  return postJson<DataQualityIssueRead, Record<string, never>>(
    `/api/v1/data/quality/issues/${encodeURIComponent(issueId)}/resolve`,
    {},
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
  const query = params.toString();
  return getJson<NewsArticleRead[]>(`/api/v1/news/articles${query ? `?${query}` : ""}`, accessToken);
}

export function fetchStrategies(accessToken: string | null | undefined): Promise<StrategyRead[]> {
  return getJson<StrategyRead[]>("/api/v1/strategies", accessToken);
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

export function fetchSignals(
  accessToken: string | null | undefined,
  filters?: {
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

export function fetchPortfolios(accessToken: string | null | undefined): Promise<PortfolioRead[]> {
  return getJson<PortfolioRead[]>("/api/v1/portfolios", accessToken);
}

export function fetchPortfolioSummary(
  accessToken: string | null | undefined,
  portfolioId: string,
): Promise<PortfolioSummaryRead> {
  return getJson<PortfolioSummaryRead>(
    `/api/v1/portfolios/${encodeURIComponent(portfolioId)}/summary`,
    accessToken,
  );
}

export function fetchPortfolioPositions(
  accessToken: string | null | undefined,
  portfolioId: string,
): Promise<PositionRead[]> {
  return getJson<PositionRead[]>(
    `/api/v1/portfolios/${encodeURIComponent(portfolioId)}/positions`,
    accessToken,
  );
}

export function createRiskCheck(
  accessToken: string,
  payload: RiskCheckCreate,
): Promise<RiskCheckResultRead> {
  return postJson<RiskCheckResultRead, RiskCheckCreate>("/api/v1/risk/checks", payload, accessToken);
}

export function fetchRiskChecks(
  accessToken: string | null | undefined,
  filters?: { portfolioId?: string; status?: string; limit?: number; offset?: number },
): Promise<RiskCheckResultRead[]> {
  const params = new URLSearchParams();
  if (filters?.portfolioId) {
    params.set("portfolio_id", filters.portfolioId);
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
  return getJson<RiskCheckResultRead[]>(`/api/v1/risk/checks${query ? `?${query}` : ""}`, accessToken);
}

export function createOrderPlan(
  accessToken: string,
  payload: OrderPlanCreate,
): Promise<OrderPlanRead> {
  return postJson<OrderPlanRead, OrderPlanCreate>("/api/v1/orders/plans", payload, accessToken);
}

export function fetchOrderPlans(
  accessToken: string | null | undefined,
  filters?: { limit?: number; offset?: number },
): Promise<OrderPlanRead[]> {
  const params = new URLSearchParams();
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  const query = params.toString();
  return getJson<OrderPlanRead[]>(`/api/v1/orders/plans${query ? `?${query}` : ""}`, accessToken);
}

export function fetchOrders(
  accessToken: string | null | undefined,
  filters?: { limit?: number; offset?: number },
): Promise<OrderRead[]> {
  const params = new URLSearchParams();
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  const query = params.toString();
  return getJson<OrderRead[]>(`/api/v1/orders${query ? `?${query}` : ""}`, accessToken);
}

export function fetchTrades(
  accessToken: string | null | undefined,
  filters?: { limit?: number; offset?: number },
): Promise<TradeRead[]> {
  const params = new URLSearchParams();
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  const query = params.toString();
  return getJson<TradeRead[]>(`/api/v1/orders/trades${query ? `?${query}` : ""}`, accessToken);
}

export function runOrderPlanRiskCheck(
  accessToken: string,
  planId: string,
  payload: OrderPlanRiskCheckRequest,
): Promise<OrderPlanRead> {
  return postJson<OrderPlanRead, OrderPlanRiskCheckRequest>(
    `/api/v1/orders/plans/${encodeURIComponent(planId)}/risk-check`,
    payload,
    accessToken,
  );
}

export function approveOrderPlan(
  accessToken: string,
  planId: string,
  payload: OrderPlanApproveRequest,
): Promise<OrderRead> {
  return postJson<OrderRead, OrderPlanApproveRequest>(
    `/api/v1/orders/plans/${encodeURIComponent(planId)}/approve`,
    payload,
    accessToken,
  );
}

export function rejectOrderPlan(
  accessToken: string,
  planId: string,
  payload: OrderPlanRejectRequest,
): Promise<OrderPlanRead> {
  return postJson<OrderPlanRead, OrderPlanRejectRequest>(
    `/api/v1/orders/plans/${encodeURIComponent(planId)}/reject`,
    payload,
    accessToken,
  );
}

export function simulateFillOrder(accessToken: string, orderId: string): Promise<TradeRead> {
  return postJson<TradeRead, Record<string, never>>(
    `/api/v1/orders/${encodeURIComponent(orderId)}/simulate-fill`,
    {},
    accessToken,
  );
}

export function fetchTradingOverview(
  accessToken: string | null | undefined,
  filters: TradingOverviewFilters = {},
): Promise<TradingOverviewRead> {
  const params = new URLSearchParams();
  if (filters.portfolioId) {
    params.set("portfolio_id", filters.portfolioId);
  }
  if (filters.accountId) {
    params.set("account_id", filters.accountId);
  }
  if (filters.tradeDate) {
    params.set("trade_date", filters.tradeDate);
  }
  if (filters.brokerType) {
    params.set("broker_type", filters.brokerType);
  }
  if (filters.environment) {
    params.set("environment", filters.environment);
  }
  const query = params.toString();
  return getJson<TradingOverviewRead>(
    `/api/v1/trading/overview${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function fetchDailyReviews(
  accessToken: string | null | undefined,
  filters?: { portfolioId?: string; limit?: number; offset?: number },
): Promise<DailyReviewRead[]> {
  const params = new URLSearchParams();
  if (filters?.portfolioId) {
    params.set("portfolio_id", filters.portfolioId);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  const query = params.toString();
  return getJson<DailyReviewRead[]>(`/api/v1/reviews/daily${query ? `?${query}` : ""}`, accessToken);
}

export function createDailyReview(
  accessToken: string,
  payload: DailyReviewCreate,
): Promise<DailyReviewRead> {
  return postJson<DailyReviewRead, DailyReviewCreate>("/api/v1/reviews/daily", payload, accessToken);
}

export function fetchReviewOverview(
  accessToken: string | null | undefined,
  filters: { portfolioId: string; start: string; end: string },
): Promise<ReviewOverviewRead> {
  const params = new URLSearchParams();
  params.set("portfolio_id", filters.portfolioId);
  params.set("start", filters.start);
  params.set("end", filters.end);
  return getJson<ReviewOverviewRead>(`/api/v1/reviews/overview?${params}`, accessToken);
}

export function fetchTradeReviews(
  accessToken: string | null | undefined,
  filters?: { tradeId?: string; limit?: number; offset?: number },
): Promise<TradeReviewRead[]> {
  const params = new URLSearchParams();
  if (filters?.tradeId) {
    params.set("trade_id", filters.tradeId);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  const query = params.toString();
  return getJson<TradeReviewRead[]>(`/api/v1/reviews/trades${query ? `?${query}` : ""}`, accessToken);
}

export function createTradeReview(
  accessToken: string,
  payload: TradeReviewCreate,
): Promise<TradeReviewRead> {
  return postJson<TradeReviewRead, TradeReviewCreate>("/api/v1/reviews/trades", payload, accessToken);
}

export function fetchMistakeReviews(
  accessToken: string | null | undefined,
  filters?: { portfolioId?: string; limit?: number; offset?: number },
): Promise<MistakeReviewRead[]> {
  const params = new URLSearchParams();
  if (filters?.portfolioId) {
    params.set("portfolio_id", filters.portfolioId);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  const query = params.toString();
  return getJson<MistakeReviewRead[]>(`/api/v1/reviews/mistakes${query ? `?${query}` : ""}`, accessToken);
}

export function fetchPerformanceDaily(
  accessToken: string | null | undefined,
  filters: {
    portfolioId: string;
    start?: string;
    end?: string;
    attributionType?: string;
    limit?: number;
    offset?: number;
  },
): Promise<PerformanceDailyRead[]> {
  const params = new URLSearchParams();
  params.set("portfolio_id", filters.portfolioId);
  if (filters.start) {
    params.set("start", filters.start);
  }
  if (filters.end) {
    params.set("end", filters.end);
  }
  if (filters.attributionType) {
    params.set("attribution_type", filters.attributionType);
  }
  if (filters.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters.offset) {
    params.set("offset", String(filters.offset));
  }
  return getJson<PerformanceDailyRead[]>(`/api/v1/reviews/performance?${params}`, accessToken);
}

export function fetchMonthlyReviews(
  accessToken: string | null | undefined,
  filters?: { portfolioId?: string; limit?: number; offset?: number },
): Promise<MonthlyReviewRead[]> {
  const params = new URLSearchParams();
  if (filters?.portfolioId) {
    params.set("portfolio_id", filters.portfolioId);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters?.offset) {
    params.set("offset", String(filters.offset));
  }
  const query = params.toString();
  return getJson<MonthlyReviewRead[]>(`/api/v1/reviews/monthly${query ? `?${query}` : ""}`, accessToken);
}

export function generateMonthlyReview(
  accessToken: string,
  payload: MonthlyReviewGenerate,
): Promise<MonthlyReviewRead> {
  return postJson<MonthlyReviewRead, MonthlyReviewGenerate>(
    "/api/v1/reviews/monthly",
    payload,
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
    throw new Error(await parseError(response));
  }
}
