import type { HealthResponse } from "@/types/health";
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
  PythonBacktestCreate,
  PythonBacktestParameterScanCreate,
  QlibWorkflowCreate,
  PythonStrategyValidationCreate,
  PythonVectorizedParameterScanCreate,
} from "@/types/backtest";
import type {
  BrokerCredentialRead,
  BrokerCredentialRewrapRead,
  BrokerCredentialWrite,
  BrokerLiveAdmissionCreate,
  BrokerLiveAdmissionRead,
  BrokerShadowObservationRead,
  BrokerShadowReadinessRead,
  ReconciliationIssueRead,
  ReconciliationIssueResolve,
} from "@/types/broker";
import type {
  BrokerStatementImportCreate,
  BrokerStatementImportDecision,
  BrokerStatementImportDetailRead,
  BrokerStatementImportRead,
  BrokerStatementTemplateRead,
  FutuOpenDCashDividendImportCreate,
  FutuOpenDCashFlowPreviewCreate,
  FutuOpenDCashFlowPreviewRead,
  IbkrFlexCorporateActionImportCreate,
} from "@/types/broker-statement";
import type { JobRunRead, JobStatus, JobType } from "@/types/job";
import type {
  FxConversionExecutionResult,
  FxConversionPlanRead,
  FxConversionSubmissionRead,
} from "@/types/fx-conversion";
import type {
  FactorModelReleaseCreate,
  FactorModelReleaseRead,
  ResearchHistoryItemRead,
  ResearchRunRead,
  ResearchRunReviewRequest,
  RunArtifactRead,
} from "@/types/research";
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
  EtfHoldingSnapshotImportRequest,
  EtfHoldingSnapshotRead,
  GicsClassificationImportRead,
  GicsClassificationImportRequest,
} from "@/types/datahub";
import type {
  CorporateActionRead,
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
  OrderCancelRequest,
  OrderPlanApproveRequest,
  OrderPlanCreate,
  OrderPlanRead,
  OrderPlanRejectRequest,
  OrderPlanRiskCheckRequest,
  OrderRead,
  SimulatedFillRequest,
  TradeRead,
} from "@/types/order";
import type {
  PortfolioOptimizationAdoptRequest,
  PortfolioOptimizationCreate,
  PortfolioOptimizationRejectRequest,
  PortfolioOptimizationRunRead,
} from "@/types/optimization";
import type {
  PortfolioAccountCreate,
  PortfolioAccountRead,
  PortfolioRead,
  PortfolioSetupCreate,
  PortfolioSetupRead,
} from "@/types/portfolio";
import type {
  FxRateCreate,
  FxRateRead,
  FxRateSyncRead,
  FxRateSyncRequest,
} from "@/types/market-data";
import type { PublicMarketOverview } from "@/types/public-market";
import type {
  InvestmentPolicyCreate,
  InvestmentPolicyRead,
  MultiStrategyTargetCreate,
  RebalanceAdjustRequest,
  RebalanceApproveRequest,
  RebalanceBatchApproveRequest,
  RebalanceCalculateRequest,
  RebalanceProposalRead,
  RebalanceRejectRequest,
  RiskBudgetCreate,
  RiskBudgetRead,
  TargetPortfolioCreate,
  TargetPortfolioRead,
} from "@/types/rebalance";
import type { RiskSnapshotCreate, RiskSnapshotRead } from "@/types/risk";
import type {
  DailyReviewCreate,
  DailyReviewRead,
  LedgerSnapshotCapture,
  LedgerSnapshotRead,
  MistakeReviewCreate,
  MistakeReviewRead,
  MonthlyReviewGenerate,
  MonthlyReviewRead,
  PerformanceAnalyticsRead,
  PerformanceDailyRead,
  PerformanceDailyRebuild,
  ReviewOverviewRead,
  TradeReviewCreate,
  TradeReviewRead,
} from "@/types/review";
import type {
  CorporateActionBrokerSettlementRead,
  CorporateActionBrokerSettlementResolve,
  CorporateActionEntitlementRead,
  CorporateActionSymbolChangeCreate,
  CorporateActionTerminalSettlementCreate,
  InstrumentLifecycleEventApplicationRead,
} from "@/types/corporate-action";
import type {
  PythonStrategyCreate,
  SignalRead,
  StrategyHealthCheckRead,
  StrategyRead,
  StrategyRunRead,
  StrategyVersionRead,
  StrategyVersionLifecycleUpdate,
  StrategyVersionPromotionCreate,
  StrategyVersionPromotionRead,
} from "@/types/strategy";
import type { SettingsOverviewRead } from "@/types/settings";
import type { TradingOverviewFilters, TradingOverviewRead } from "@/types/trading";
import type {
  WatchlistCreate,
  WatchlistItemCreate,
  WatchlistItemRead,
  WatchlistItemUpdate,
  WatchlistRead,
} from "@/types/watchlist";

const DEFAULT_API_BASE_URL = "http://localhost:8000";

function createRequestId(): string {
  if (typeof globalThis.crypto?.randomUUID === "function") {
    return globalThis.crypto.randomUUID();
  }
  return `web-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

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

export function fetchSettingsOverview(accessToken: string): Promise<SettingsOverviewRead> {
  return getJson<SettingsOverviewRead>("/api/v1/settings/overview", accessToken);
}

export function fetchBrokerCredentials(
  accessToken: string,
  connectionId: string,
): Promise<BrokerCredentialRead[]> {
  return getJson<BrokerCredentialRead[]>(
    `/api/v1/brokers/connections/${encodeURIComponent(connectionId)}/credentials`,
    accessToken,
  );
}

export function saveBrokerCredential(
  accessToken: string,
  connectionId: string,
  payload: BrokerCredentialWrite,
): Promise<BrokerCredentialRead> {
  return postJson<BrokerCredentialRead, BrokerCredentialWrite>(
    `/api/v1/brokers/connections/${encodeURIComponent(connectionId)}/credentials`,
    payload,
    accessToken,
  );
}

export function rewrapBrokerCredentials(
  accessToken: string,
  connectionId: string,
): Promise<BrokerCredentialRewrapRead> {
  return postJson<BrokerCredentialRewrapRead, Record<string, never>>(
    `/api/v1/brokers/connections/${encodeURIComponent(connectionId)}/credentials/rewrap`,
    {},
    accessToken,
  );
}

export async function revokeBrokerCredential(
  accessToken: string,
  connectionId: string,
  credentialId: string,
): Promise<BrokerCredentialRead> {
  const response = await fetch(
    `${getApiBaseUrl()}/api/v1/brokers/connections/${encodeURIComponent(
      connectionId,
    )}/credentials/${encodeURIComponent(credentialId)}`,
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
  return response.json() as Promise<BrokerCredentialRead>;
}

export function fetchBrokerShadowObservations(
  accessToken: string,
  bindingId: string,
  limit = 100,
): Promise<BrokerShadowObservationRead[]> {
  return getJson<BrokerShadowObservationRead[]>(
    `/api/v1/brokers/account-bindings/${encodeURIComponent(
      bindingId,
    )}/shadow-observations?limit=${limit}`,
    accessToken,
  );
}

export function fetchBrokerShadowReadiness(
  accessToken: string,
  bindingId: string,
  market: "CN" | "HK" | "US",
): Promise<BrokerShadowReadinessRead> {
  return getJson<BrokerShadowReadinessRead>(
    `/api/v1/brokers/account-bindings/${encodeURIComponent(
      bindingId,
    )}/shadow-readiness?market=${market}&minimum_shadow_days=20`,
    accessToken,
  );
}

export function fetchBrokerLiveAdmissions(
  accessToken: string,
): Promise<BrokerLiveAdmissionRead[]> {
  return getJson<BrokerLiveAdmissionRead[]>(
    "/api/v1/brokers/live-admissions",
    accessToken,
  );
}

export function approveBrokerLiveAdmission(
  accessToken: string,
  payload: BrokerLiveAdmissionCreate,
): Promise<BrokerLiveAdmissionRead> {
  return postJson<BrokerLiveAdmissionRead, BrokerLiveAdmissionCreate>(
    "/api/v1/brokers/live-admissions",
    payload,
    accessToken,
  );
}

export function revokeBrokerLiveAdmission(
  accessToken: string,
  admissionId: string,
  reason: string,
): Promise<BrokerLiveAdmissionRead> {
  return postJson<BrokerLiveAdmissionRead, { reason: string }>(
    `/api/v1/brokers/live-admissions/${encodeURIComponent(admissionId)}/revoke`,
    { reason },
    accessToken,
  );
}

export function fetchBrokerStatementTemplate(
  accessToken: string,
): Promise<BrokerStatementTemplateRead> {
  return getJson<BrokerStatementTemplateRead>(
    "/api/v1/broker-statement-imports/template",
    accessToken,
  );
}

export function fetchBrokerStatementImports(
  accessToken: string,
  portfolioId?: string,
): Promise<BrokerStatementImportRead[]> {
  const query = portfolioId
    ? `?portfolio_id=${encodeURIComponent(portfolioId)}`
    : "";
  return getJson<BrokerStatementImportRead[]>(
    `/api/v1/broker-statement-imports${query}`,
    accessToken,
  );
}

export function fetchBrokerStatementImport(
  accessToken: string,
  statementImportId: string,
): Promise<BrokerStatementImportDetailRead> {
  return getJson<BrokerStatementImportDetailRead>(
    `/api/v1/broker-statement-imports/${encodeURIComponent(statementImportId)}`,
    accessToken,
  );
}

export function createBrokerStatementImport(
  accessToken: string,
  payload: BrokerStatementImportCreate,
): Promise<BrokerStatementImportDetailRead> {
  return postJson<BrokerStatementImportDetailRead, BrokerStatementImportCreate>(
    "/api/v1/broker-statement-imports",
    payload,
    accessToken,
  );
}

export function createIbkrFlexCorporateActionImport(
  accessToken: string,
  payload: IbkrFlexCorporateActionImportCreate,
): Promise<BrokerStatementImportDetailRead> {
  return postJson<
    BrokerStatementImportDetailRead,
    IbkrFlexCorporateActionImportCreate
  >(
    "/api/v1/broker-statement-imports/ibkr-flex-corporate-actions",
    payload,
    accessToken,
  );
}

export function previewFutuOpenDCashFlow(
  accessToken: string,
  payload: FutuOpenDCashFlowPreviewCreate,
): Promise<FutuOpenDCashFlowPreviewRead> {
  return postJson<
    FutuOpenDCashFlowPreviewRead,
    FutuOpenDCashFlowPreviewCreate
  >(
    "/api/v1/broker-statement-imports/futu-opend-cash-flow/preview",
    payload,
    accessToken,
  );
}

export function createFutuOpenDCashDividendImport(
  accessToken: string,
  payload: FutuOpenDCashDividendImportCreate,
): Promise<BrokerStatementImportDetailRead> {
  return postJson<
    BrokerStatementImportDetailRead,
    FutuOpenDCashDividendImportCreate
  >(
    "/api/v1/broker-statement-imports/futu-opend-cash-dividends",
    payload,
    accessToken,
  );
}

export function applyBrokerStatementImport(
  accessToken: string,
  statementImportId: string,
  payload: BrokerStatementImportDecision,
): Promise<BrokerStatementImportRead> {
  return postJson<BrokerStatementImportRead, BrokerStatementImportDecision>(
    `/api/v1/broker-statement-imports/${encodeURIComponent(
      statementImportId,
    )}/apply`,
    payload,
    accessToken,
  );
}

export function rejectBrokerStatementImport(
  accessToken: string,
  statementImportId: string,
  payload: BrokerStatementImportDecision,
): Promise<BrokerStatementImportRead> {
  return postJson<BrokerStatementImportRead, BrokerStatementImportDecision>(
    `/api/v1/broker-statement-imports/${encodeURIComponent(
      statementImportId,
    )}/reject`,
    payload,
    accessToken,
  );
}

async function parseError(response: Response) {
  const payload = (await response.json().catch(() => null)) as Record<string, unknown> | null;
  const detail = formatApiErrorDetail(payload?.detail);
  if (detail) {
    return errorMessages[detail] ?? detail;
  }
  const message = typeof payload?.message === "string" ? payload.message : null;
  return message ? (errorMessages[message] ?? message) : `请求失败，状态码 ${response.status}`;
}

function formatApiErrorDetail(detail: unknown): string | null {
  if (typeof detail === "string") {
    return detail;
  }
  if (Array.isArray(detail)) {
    const messages = detail.map(formatValidationIssue).filter(Boolean);
    return messages.length ? messages.join("；") : null;
  }
  const issue = formatValidationIssue(detail);
  return issue || null;
}

function formatValidationIssue(issue: unknown): string {
  if (!isRecord(issue)) {
    return "";
  }
  const message = typeof issue.msg === "string" ? issue.msg : null;
  if (!message) {
    return "";
  }
  const field = formatValidationLocation(issue.loc);
  return field ? `${field}：${message}` : message;
}

function formatValidationLocation(location: unknown): string {
  if (!Array.isArray(location)) {
    return "";
  }
  return location
    .filter((part) => part !== "body" && part !== "query" && part !== "path")
    .map((part) => String(part))
    .join(".");
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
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
  extraHeaders?: Record<string, string>,
): Promise<TResponse> {
  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...extraHeaders,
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

export function fetchGicsClassificationImports(
  accessToken: string,
  limit = 20,
): Promise<GicsClassificationImportRead[]> {
  const params = new URLSearchParams({ limit: String(limit) });
  return getJson<GicsClassificationImportRead[]>(
    `/api/v1/data/gics/imports?${params.toString()}`,
    accessToken,
  );
}

export function importGicsClassifications(
  accessToken: string,
  payload: GicsClassificationImportRequest,
): Promise<GicsClassificationImportRead> {
  return postJson<GicsClassificationImportRead, GicsClassificationImportRequest>(
    "/api/v1/data/gics/imports",
    payload,
    accessToken,
  );
}

export function fetchEtfHoldingSnapshots(
  accessToken: string,
  limit = 20,
): Promise<EtfHoldingSnapshotRead[]> {
  const params = new URLSearchParams({ limit: String(limit) });
  return getJson<EtfHoldingSnapshotRead[]>(
    `/api/v1/data/etf-holdings/snapshots?${params.toString()}`,
    accessToken,
  );
}

export function importEtfHoldingSnapshot(
  accessToken: string,
  payload: EtfHoldingSnapshotImportRequest,
): Promise<EtfHoldingSnapshotRead> {
  return postJson<EtfHoldingSnapshotRead, EtfHoldingSnapshotImportRequest>(
    "/api/v1/data/etf-holdings/snapshots",
    payload,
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
    throw new Error(await parseError(response));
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
  return getJson<FactorModelReleaseRead[]>(
    "/api/v1/research/factor-models",
    accessToken,
  );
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

export function fetchPortfolios(accessToken: string | null | undefined): Promise<PortfolioRead[]> {
  return getJson<PortfolioRead[]>("/api/v1/portfolios", accessToken);
}

export function createPortfolioSetup(
  accessToken: string,
  payload: PortfolioSetupCreate,
): Promise<PortfolioSetupRead> {
  return postJson<PortfolioSetupRead, PortfolioSetupCreate>(
    "/api/v1/portfolios",
    payload,
    accessToken,
  );
}

export function createPortfolioAccount(
  accessToken: string,
  portfolioId: string,
  payload: PortfolioAccountCreate,
): Promise<PortfolioAccountRead> {
  return postJson<PortfolioAccountRead, PortfolioAccountCreate>(
    `/api/v1/portfolios/${encodeURIComponent(portfolioId)}/accounts`,
    payload,
    accessToken,
  );
}

export function fetchFxRates(
  accessToken: string,
  filters?: {
    baseCurrency?: string;
    quoteCurrency?: string;
    limit?: number;
  },
): Promise<FxRateRead[]> {
  const params = new URLSearchParams();
  if (filters?.baseCurrency) {
    params.set("base_currency", filters.baseCurrency);
  }
  if (filters?.quoteCurrency) {
    params.set("quote_currency", filters.quoteCurrency);
  }
  if (filters?.limit) {
    params.set("limit", String(filters.limit));
  }
  const query = params.toString();
  return getJson<FxRateRead[]>(
    `/api/v1/market-data/fx-rates${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function createFxRate(
  accessToken: string,
  payload: FxRateCreate,
): Promise<FxRateRead> {
  return postJson<FxRateRead, FxRateCreate>(
    "/api/v1/market-data/fx-rates",
    payload,
    accessToken,
  );
}

export function syncFxRates(
  accessToken: string,
  payload: FxRateSyncRequest,
): Promise<FxRateSyncRead> {
  return postJson<FxRateSyncRead, FxRateSyncRequest>(
    "/api/v1/market-data/fx-rates/sync",
    payload,
    accessToken,
  );
}

export function createOrderPlan(
  accessToken: string,
  payload: OrderPlanCreate,
): Promise<OrderPlanRead> {
  return postJson<OrderPlanRead, OrderPlanCreate>("/api/v1/orders/plans", payload, accessToken);
}

export function fetchTrades(
  accessToken: string | null | undefined,
  filters?: { id?: string; limit?: number; offset?: number },
): Promise<TradeRead[]> {
  const params = new URLSearchParams();
  if (filters?.id) {
    params.set("id", filters.id);
  }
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

export function simulateFillOrder(
  accessToken: string,
  orderId: string,
  payload: SimulatedFillRequest = {},
): Promise<TradeRead> {
  return postJson<TradeRead, SimulatedFillRequest>(
    `/api/v1/orders/${encodeURIComponent(orderId)}/simulate-fill`,
    payload,
    accessToken,
  );
}

export function cancelOrder(
  accessToken: string,
  orderId: string,
  payload: OrderCancelRequest,
): Promise<OrderRead> {
  return postJson<OrderRead, OrderCancelRequest>(
    `/api/v1/orders/${encodeURIComponent(orderId)}/cancel`,
    payload,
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

export function fetchCorporateActionEntitlements(
  accessToken: string,
  portfolioId: string,
  filters: { accountId?: string; status?: string; limit?: number } = {},
): Promise<CorporateActionEntitlementRead[]> {
  const params = new URLSearchParams();
  if (filters.accountId) {
    params.set("account_id", filters.accountId);
  }
  if (filters.status) {
    params.set("status", filters.status);
  }
  if (filters.limit) {
    params.set("limit", String(filters.limit));
  }
  const query = params.toString();
  return getJson<CorporateActionEntitlementRead[]>(
    `/api/v1/portfolios/${encodeURIComponent(
      portfolioId,
    )}/corporate-actions/entitlements${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function processCorporateActions(
  accessToken: string,
  portfolioId: string,
  asOf: string,
): Promise<CorporateActionEntitlementRead[]> {
  return postJson<CorporateActionEntitlementRead[], { as_of: string }>(
    `/api/v1/portfolios/${encodeURIComponent(
      portfolioId,
    )}/corporate-actions/process`,
    { as_of: asOf },
    accessToken,
  );
}

export function createTerminalCashSettlement(
  accessToken: string,
  payload: CorporateActionTerminalSettlementCreate,
): Promise<CorporateActionRead> {
  return postJson<CorporateActionRead, CorporateActionTerminalSettlementCreate>(
    "/api/v1/corporate-actions/terminal-cash-settlements",
    payload,
    accessToken,
  );
}

export function createCorporateActionSymbolChange(
  accessToken: string,
  payload: CorporateActionSymbolChangeCreate,
): Promise<InstrumentLifecycleEventApplicationRead> {
  return postJson<
    InstrumentLifecycleEventApplicationRead,
    CorporateActionSymbolChangeCreate
  >(
    "/api/v1/corporate-actions/symbol-changes",
    payload,
    accessToken,
  );
}

export function fetchInstrumentLifecycleEvents(
  accessToken: string,
  filters: {
    status?: "scheduled" | "blocked" | "applied";
    limit?: number;
  } = {},
): Promise<InstrumentLifecycleEventApplicationRead[]> {
  const params = new URLSearchParams();
  if (filters.status) {
    params.set("status", filters.status);
  }
  if (filters.limit) {
    params.set("limit", String(filters.limit));
  }
  const query = params.toString();
  return getJson<InstrumentLifecycleEventApplicationRead[]>(
    `/api/v1/corporate-actions/instrument-lifecycle-events${
      query ? `?${query}` : ""
    }`,
    accessToken,
  );
}

export function processInstrumentLifecycleEvents(
  accessToken: string,
  asOf: string,
): Promise<InstrumentLifecycleEventApplicationRead[]> {
  return postJson<
    InstrumentLifecycleEventApplicationRead[],
    { as_of: string }
  >(
    "/api/v1/corporate-actions/instrument-lifecycle-events/process",
    { as_of: asOf },
    accessToken,
  );
}

export function resolveCorporateActionBrokerSettlement(
  accessToken: string,
  settlementId: string,
  payload: CorporateActionBrokerSettlementResolve,
): Promise<CorporateActionBrokerSettlementRead> {
  return postJson<
    CorporateActionBrokerSettlementRead,
    CorporateActionBrokerSettlementResolve
  >(
    `/api/v1/corporate-actions/broker-settlements/${encodeURIComponent(
      settlementId,
    )}/resolve`,
    payload,
    accessToken,
  );
}

export function createRiskSnapshot(
  accessToken: string,
  payload: RiskSnapshotCreate,
): Promise<RiskSnapshotRead> {
  return postJson<RiskSnapshotRead, RiskSnapshotCreate>(
    "/api/v1/risk/snapshots",
    payload,
    accessToken,
  );
}

export function fetchPortfolioOptimizations(
  accessToken: string | null | undefined,
  portfolioId?: string,
): Promise<PortfolioOptimizationRunRead[]> {
  const params = new URLSearchParams();
  if (portfolioId) {
    params.set("portfolio_id", portfolioId);
  }
  const query = params.toString();
  return getJson<PortfolioOptimizationRunRead[]>(
    `/api/v1/portfolio-optimizations${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function createPortfolioOptimization(
  accessToken: string,
  payload: PortfolioOptimizationCreate,
): Promise<PortfolioOptimizationRunRead> {
  return postJson<PortfolioOptimizationRunRead, PortfolioOptimizationCreate>(
    "/api/v1/portfolio-optimizations",
    payload,
    accessToken,
  );
}

export function adoptPortfolioOptimization(
  accessToken: string,
  runId: string,
  payload: PortfolioOptimizationAdoptRequest,
): Promise<PortfolioOptimizationRunRead> {
  return postJson<
    PortfolioOptimizationRunRead,
    PortfolioOptimizationAdoptRequest
  >(
    `/api/v1/portfolio-optimizations/${encodeURIComponent(runId)}/adopt`,
    payload,
    accessToken,
  );
}

export function rejectPortfolioOptimization(
  accessToken: string,
  runId: string,
  payload: PortfolioOptimizationRejectRequest,
): Promise<PortfolioOptimizationRunRead> {
  return postJson<
    PortfolioOptimizationRunRead,
    PortfolioOptimizationRejectRequest
  >(
    `/api/v1/portfolio-optimizations/${encodeURIComponent(runId)}/reject`,
    payload,
    accessToken,
  );
}

export function resolveReconciliationIssue(
  accessToken: string,
  issueId: string,
  payload: ReconciliationIssueResolve,
): Promise<ReconciliationIssueRead> {
  return patchJson<ReconciliationIssueRead, ReconciliationIssueResolve>(
    `/api/v1/brokers/reconciliation-issues/${encodeURIComponent(issueId)}`,
    payload,
    accessToken,
  );
}

export function fetchTargetPortfolios(
  accessToken: string | null | undefined,
  portfolioId?: string,
): Promise<TargetPortfolioRead[]> {
  const params = new URLSearchParams();
  if (portfolioId) {
    params.set("portfolio_id", portfolioId);
  }
  const query = params.toString();
  return getJson<TargetPortfolioRead[]>(
    `/api/v1/rebalance/targets${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function fetchInvestmentPolicies(
  accessToken: string | null | undefined,
  portfolioId?: string,
): Promise<InvestmentPolicyRead[]> {
  const params = new URLSearchParams();
  if (portfolioId) {
    params.set("portfolio_id", portfolioId);
  }
  const query = params.toString();
  return getJson<InvestmentPolicyRead[]>(
    `/api/v1/investment-policies${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function createInvestmentPolicy(
  accessToken: string,
  payload: InvestmentPolicyCreate,
): Promise<InvestmentPolicyRead> {
  return postJson<InvestmentPolicyRead, InvestmentPolicyCreate>(
    "/api/v1/investment-policies",
    payload,
    accessToken,
  );
}

export function fetchRiskBudgets(
  accessToken: string | null | undefined,
  portfolioId?: string,
): Promise<RiskBudgetRead[]> {
  const params = new URLSearchParams();
  if (portfolioId) {
    params.set("portfolio_id", portfolioId);
  }
  const query = params.toString();
  return getJson<RiskBudgetRead[]>(
    `/api/v1/risk-budgets${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function createRiskBudget(
  accessToken: string,
  payload: RiskBudgetCreate,
): Promise<RiskBudgetRead> {
  return postJson<RiskBudgetRead, RiskBudgetCreate>(
    "/api/v1/risk-budgets",
    payload,
    accessToken,
  );
}

export function createTargetPortfolio(
  accessToken: string,
  payload: TargetPortfolioCreate,
): Promise<TargetPortfolioRead> {
  return postJson<TargetPortfolioRead, TargetPortfolioCreate>(
    "/api/v1/rebalance/targets",
    payload,
    accessToken,
  );
}

export function createMultiStrategyTarget(
  accessToken: string,
  payload: MultiStrategyTargetCreate,
): Promise<TargetPortfolioRead> {
  return postJson<TargetPortfolioRead, MultiStrategyTargetCreate>(
    "/api/v1/rebalance/targets/compose",
    payload,
    accessToken,
  );
}

export function fetchRebalanceProposals(
  accessToken: string | null | undefined,
  portfolioId?: string,
): Promise<RebalanceProposalRead[]> {
  const params = new URLSearchParams();
  if (portfolioId) {
    params.set("portfolio_id", portfolioId);
  }
  const query = params.toString();
  return getJson<RebalanceProposalRead[]>(
    `/api/v1/rebalance/proposals${query ? `?${query}` : ""}`,
    accessToken,
  );
}

export function calculateRebalanceProposal(
  accessToken: string,
  targetPortfolioId: string,
  payload: RebalanceCalculateRequest,
): Promise<RebalanceProposalRead> {
  return postJson<RebalanceProposalRead, RebalanceCalculateRequest>(
    `/api/v1/rebalance/targets/${encodeURIComponent(targetPortfolioId)}/proposals`,
    payload,
    accessToken,
  );
}

export function approveRebalanceProposal(
  accessToken: string,
  proposalId: string,
  payload: RebalanceApproveRequest,
): Promise<RebalanceProposalRead> {
  return postJson<RebalanceProposalRead, RebalanceApproveRequest>(
    `/api/v1/rebalance/proposals/${encodeURIComponent(proposalId)}/approve`,
    payload,
    accessToken,
  );
}

export function batchApproveRebalanceProposals(
  accessToken: string,
  payload: RebalanceBatchApproveRequest,
): Promise<RebalanceProposalRead[]> {
  return postJson<RebalanceProposalRead[], RebalanceBatchApproveRequest>(
    "/api/v1/rebalance/proposals/batch-approve",
    payload,
    accessToken,
  );
}

export function adjustRebalanceProposal(
  accessToken: string,
  proposalId: string,
  payload: RebalanceAdjustRequest,
): Promise<RebalanceProposalRead> {
  return postJson<RebalanceProposalRead, RebalanceAdjustRequest>(
    `/api/v1/rebalance/proposals/${encodeURIComponent(proposalId)}/adjust`,
    payload,
    accessToken,
  );
}

export function rejectRebalanceProposal(
  accessToken: string,
  proposalId: string,
  payload: RebalanceRejectRequest,
): Promise<RebalanceProposalRead> {
  return postJson<RebalanceProposalRead, RebalanceRejectRequest>(
    `/api/v1/rebalance/proposals/${encodeURIComponent(proposalId)}/reject`,
    payload,
    accessToken,
  );
}

export function convertRebalanceProposal(
  accessToken: string,
  proposalId: string,
): Promise<RebalanceProposalRead> {
  return postJson<RebalanceProposalRead, Record<string, never>>(
    `/api/v1/rebalance/proposals/${encodeURIComponent(proposalId)}/convert`,
    {},
    accessToken,
  );
}

export function createRebalanceFxConversionPlan(
  accessToken: string,
  proposalId: string,
  requirementId: string,
  payload: { reason: string; idempotency_key: string },
): Promise<FxConversionPlanRead> {
  return postJson<
    FxConversionPlanRead,
    { reason: string; idempotency_key: string }
  >(
    `/api/v1/rebalance/proposals/${encodeURIComponent(
      proposalId,
    )}/fx-requirements/${encodeURIComponent(requirementId)}/plan`,
    payload,
    accessToken,
  );
}

export function fetchFxConversionPlans(
  accessToken: string,
  portfolioId: string,
): Promise<FxConversionPlanRead[]> {
  return getJson<FxConversionPlanRead[]>(
    `/api/v1/portfolios/${encodeURIComponent(portfolioId)}/fx-conversions`,
    accessToken,
  );
}

export function approveFxConversionPlan(
  accessToken: string,
  portfolioId: string,
  planId: string,
  payload: { expected_version: number; reason: string },
): Promise<FxConversionPlanRead> {
  return postJson<
    FxConversionPlanRead,
    { expected_version: number; reason: string }
  >(
    `/api/v1/portfolios/${encodeURIComponent(
      portfolioId,
    )}/fx-conversions/${encodeURIComponent(planId)}/approve`,
    payload,
    accessToken,
  );
}

export function executeFxConversionPlan(
  accessToken: string,
  portfolioId: string,
  planId: string,
  payload: { expected_version: number; idempotency_key: string },
): Promise<FxConversionExecutionResult> {
  return postJson<
    FxConversionExecutionResult,
    { expected_version: number; idempotency_key: string }
  >(
    `/api/v1/portfolios/${encodeURIComponent(
      portfolioId,
    )}/fx-conversions/${encodeURIComponent(planId)}/execute`,
    payload,
    accessToken,
  );
}

export function submitBrokerFxConversionPlan(
  accessToken: string,
  portfolioId: string,
  planId: string,
  payload: { expected_version: number; idempotency_key: string },
): Promise<FxConversionSubmissionRead> {
  return postJson<
    FxConversionSubmissionRead,
    { expected_version: number; idempotency_key: string }
  >(
    `/api/v1/portfolios/${encodeURIComponent(
      portfolioId,
    )}/fx-conversions/${encodeURIComponent(planId)}/broker-submissions`,
    payload,
    accessToken,
  );
}

export function confirmBrokerFxConversionSubmission(
  accessToken: string,
  portfolioId: string,
  submissionId: string,
  payload: {
    expected_version: number;
    confirmation_id: string;
    confirmed: true;
  },
): Promise<FxConversionSubmissionRead> {
  return postJson<
    FxConversionSubmissionRead,
    {
      expected_version: number;
      confirmation_id: string;
      confirmed: true;
    }
  >(
    `/api/v1/portfolios/${encodeURIComponent(
      portfolioId,
    )}/fx-conversions/broker-submissions/${encodeURIComponent(
      submissionId,
    )}/confirm`,
    payload,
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

export function createMistakeReview(
  accessToken: string,
  payload: MistakeReviewCreate,
): Promise<MistakeReviewRead> {
  return postJson<MistakeReviewRead, MistakeReviewCreate>(
    "/api/v1/reviews/mistakes",
    payload,
    accessToken,
  );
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

export function fetchPerformanceAnalytics(
  accessToken: string | null | undefined,
  filters: {
    portfolioId: string;
    start: string;
    end: string;
  },
): Promise<PerformanceAnalyticsRead> {
  const params = new URLSearchParams({
    portfolio_id: filters.portfolioId,
    start: filters.start,
    end: filters.end,
  });
  return getJson<PerformanceAnalyticsRead>(
    `/api/v1/reviews/performance/analytics?${params}`,
    accessToken,
  );
}

export function rebuildPerformanceDaily(
  accessToken: string,
  payload: PerformanceDailyRebuild,
): Promise<PerformanceDailyRead> {
  return postJson<PerformanceDailyRead, PerformanceDailyRebuild>(
    "/api/v1/reviews/performance/rebuild",
    payload,
    accessToken,
  );
}

export function fetchLedgerSnapshots(
  accessToken: string,
  filters: { portfolioId: string; limit?: number; offset?: number },
): Promise<LedgerSnapshotRead[]> {
  const params = new URLSearchParams({
    portfolio_id: filters.portfolioId,
  });
  if (filters.limit) {
    params.set("limit", String(filters.limit));
  }
  if (filters.offset) {
    params.set("offset", String(filters.offset));
  }
  return getJson<LedgerSnapshotRead[]>(
    `/api/v1/reviews/performance/ledger-snapshots?${params}`,
    accessToken,
  );
}

export function captureLedgerSnapshot(
  accessToken: string,
  payload: LedgerSnapshotCapture,
): Promise<LedgerSnapshotRead> {
  return postJson<LedgerSnapshotRead, LedgerSnapshotCapture>(
    "/api/v1/reviews/performance/ledger-snapshots/capture",
    payload,
    accessToken,
  );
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
