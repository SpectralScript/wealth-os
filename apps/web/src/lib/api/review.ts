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
  ReviewWorkspaceOverviewRead,
  TradeReviewCreate,
  TradeReviewRead,
} from "@/types/review";

import { getJson, postJson } from "./core";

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

export function fetchReviewWorkspaceOverview(
  accessToken: string | null | undefined,
  filters: {
    workspace: "overview" | "journal" | "trades" | "performance";
    portfolioId?: string;
    initialTradeId?: string;
    start: string;
    end: string;
    analyticsStart: string;
    analyticsEnd: string;
  },
): Promise<ReviewWorkspaceOverviewRead> {
  const params = new URLSearchParams({
    workspace: filters.workspace,
    start: filters.start,
    end: filters.end,
    analytics_start: filters.analyticsStart,
    analytics_end: filters.analyticsEnd,
  });
  if (filters.portfolioId) {
    params.set("portfolio_id", filters.portfolioId);
  }
  if (filters.initialTradeId) {
    params.set("initial_trade_id", filters.initialTradeId);
  }
  return getJson<ReviewWorkspaceOverviewRead>(
    `/api/v1/reviews/workspace-overview?${params.toString()}`,
    accessToken,
  );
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
