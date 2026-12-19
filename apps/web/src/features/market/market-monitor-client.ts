import { getJson, postJson } from "@/lib/api/core";
import type { OpenApiSchemas } from "@/types/openapi.generated";

export type MarketBenchmark = OpenApiSchemas["MarketBenchmarkRead"];
export type MarketKind = OpenApiSchemas["MarketMonitorSeries"]["kind"];
export type MarketPriceAdjustment = NonNullable<OpenApiSchemas["MarketMonitorSeries"]["adjustment"]>;
export type MarketDetailSection = "profile" | "metrics" | "reports";
export type MarketSearchScope = "all" | MarketKind;
export type MarketInstrumentMatch = OpenApiSchemas["MarketInstrumentMatchRead"];
export type BoardIndexWeighting = NonNullable<OpenApiSchemas["StockGroupMarketRead"]["weighting"]>;

export function searchMarketInstruments(token: string, keyword: string, scope: MarketSearchScope, signal?: AbortSignal) {
  const query = new URLSearchParams({ q: keyword, scope });
  return getJson<OpenApiSchemas["MarketInstrumentSearchRead"]>(`/api/v1/market-monitor/instruments/search?${query}`, token, signal);
}

export function readSectorBoardConstituents(token: string, kind: "industry" | "theme", symbol: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["BoardConstituentsRead"]>(
    `/api/v1/market-monitor/boards/${kind}/${encodeURIComponent(symbol)}/constituents`, token, signal,
  );
}

export function readCalculatedBoardIndex(token: string, symbol: string,
  period: number, signal: AbortSignal | undefined, trend: Record<string, string>, barPeriod: string,
  weighting: BoardIndexWeighting, before?: string | null, asOf?: string | null) {
  const query = new URLSearchParams({ ...trend, period: String(period), bar_period: barPeriod,
    include_price_history: String(barPeriod === "day"), weighting });
  if (before) query.set("before", before);
  if (asOf) query.set("as_of", asOf);
  return getJson<OpenApiSchemas["StockGroupMarketRead"]>(
    `/api/v1/market-monitor/boards/industry/${encodeURIComponent(symbol)}/index?${query}`, token, signal,
  );
}

export function isMarketIndexSymbol(symbol: string) {
  return /^[0-9A-Z]{4,8}\.(SH|SZ|BJ|CSI|CNI|WI|SI)$/.test(symbol);
}

export function readMarketEnvironment(token: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["MarketEnvironmentRead"]>("/api/v1/market-monitor/environment", token, signal);
}

export function readRecoveryMarketContext(token: string, industry: string, signal?: AbortSignal) {
  const query = industry ? `?${new URLSearchParams({ industry })}` : "";
  return getJson<OpenApiSchemas["RecoveryMarketContextRead"]>(`/api/v1/market-monitor/environment/recovery${query}`, token, signal);
}

export function readRecoveryMonitor(token: string, symbol: string, signal?: AbortSignal, asOf?: string) {
  const query = asOf ? `?${new URLSearchParams({ as_of: asOf })}` : "";
  return getJson<OpenApiSchemas["RecoveryMonitorRead"]>(
    `/api/v1/market-monitor/recovery-monitor/${encodeURIComponent(symbol)}${query}`, token, signal,
  );
}

export function readMarketRecoveryEvents(token: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["MarketRecoveryEventsRead"]>(
    "/api/v1/market-monitor/recovery-market-events", token, signal,
  );
}

export function readLocalMarketRegime(token: string, symbol: string, signal?: AbortSignal, kind: "stock" | "fund" = "stock") {
  return getJson<OpenApiSchemas["LocalRegimeRead"]>(
    `/api/v1/market-monitor/environment/local/${encodeURIComponent(symbol)}?kind=${kind}`, token, signal,
  );
}

export const marketLongTermNames: Record<OpenApiSchemas["MarketEnvironmentStateRead"]["long_term"], string> = {
  up: "长期上涨", range: "长期震荡", down: "长期下跌", unknown: "方向未确认",
};

export const marketSentimentNames: Record<NonNullable<OpenApiSchemas["MarketEnvironmentStateRead"]["sentiment"]>, string> = {
  ice: "冰点", repair: "修复", ferment: "发酵", climax: "高潮", divergence: "分歧", retreat: "退潮", mixed: "阶段未确认",
};

export const marketRiskTriggerNames: Record<string, string> = {
  limit_down: "跌停比例触及阈值",
  extreme_down: "极端下跌范围触及阈值",
  gap_correlation: "向下跳空与个股相关性同时触及阈值",
  drawdown: "高波动下跌且 60 日回撤触及阈值",
  high_vol_down: "宽基处于高波动下跌",
  missing: "关键指标或样本覆盖不足",
};

export function readMarketEnvironmentExamples(token: string, signal?: AbortSignal) {
  return getJson<Array<OpenApiSchemas["MarketEnvironmentExampleRead"]>>(
    "/api/v1/market-monitor/environment/examples", token, signal,
  );
}

export function readMarketIntraday(token: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["MarketIntradayRead"]>("/api/v1/market-monitor/environment/intraday", token, signal);
}

export function readMarketOverview(token: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["MarketMonitorRead"]>("/api/v1/market-monitor", token, signal);
}

export function readMarketBroadIndices(token: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["MarketMonitorRead"]>("/api/v1/market-monitor/broad-indices", token, signal);
}

export function readMarketBreadth(token: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["MarketBreadthRead"]>("/api/v1/market-monitor/breadth", token, signal);
}

export function readMarketActivity(token: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["MarketActivityRead"]>("/api/v1/market-monitor/activity", token, signal);
}

export function readMarketIndustryDirectory(token: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["MarketIndustryDirectoryRead"]>("/api/v1/market-monitor/industry-directory", token, signal);
}

export function readMarketStockThemeDirectory(token: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["MarketStockThemeDirectoryRead"]>("/api/v1/market-monitor/stock-theme-directory", token, signal);
}

export function readMarketStructure(token: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["MarketStructureRead"]>("/api/v1/market-monitor/structure", token, signal);
}

export function readMarketCandlePatternRules(token: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["CandlePatternRuleRead"][]>("/api/v1/market-monitor/candle-pattern-rules", token, signal);
}

export function readMarketTrendStageRules(token: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["TrendStageRuleRead"][]>("/api/v1/market-monitor/trend-stage-rules", token, signal);
}

export function readMovingAveragePatternRules(token: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["MovingAveragePatternRuleRead"][]>("/api/v1/market-monitor/moving-average-pattern-rules", token, signal);
}

export function readPriceStructureRules(token: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["PriceStructureRuleRead"][]>("/api/v1/market-monitor/price-structure-rules", token, signal);
}

export function readMarketSentiment(token: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["MarketSentimentRead"]>("/api/v1/market-monitor/sentiment", token, signal);
}

export function readMarketStockBoard(token: string, section: "quotes" | "disclosures", date?: string, signal?: AbortSignal) {
  const query = new URLSearchParams({ section });
  if (date) query.set("trade_date", date);
  return getJson<OpenApiSchemas["MarketStockBoardRead"]>(`/api/v1/market-monitor/stock-board?${query}`, token, signal);
}

export function readMarketRisk(token: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["MarketRiskRead"]>("/api/v1/market-monitor/risk", token, signal);
}

export type BreadthBenchmarkSymbol = OpenApiSchemas["MarketBreadthHistoryRead"]["benchmark_symbol"];

export function readMarketBreadthHistory(token: string, symbol: BreadthBenchmarkSymbol, signal?: AbortSignal) {
  const query = new URLSearchParams({ symbol });
  return getJson<OpenApiSchemas["MarketBreadthHistoryRead"]>(`/api/v1/market-monitor/breadth/history?${query}`, token, signal);
}

export function readMarketDirection(token: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["MarketDirectionRead"]>("/api/v1/market-monitor/direction", token, signal);
}

export function readMarketEqualWeight(token: string, signal?: AbortSignal, trend?: Record<string, string>) {
  const query = trend ? `?${new URLSearchParams(trend)}` : "";
  return getJson<OpenApiSchemas["MarketEqualWeightRead"]>(`/api/v1/market-monitor/equal-weight${query}`, token, signal);
}

export function readMarketHistoryPage(token: string, kind: MarketKind, symbol: string, before: string | null,
  signal?: AbortSignal, trend?: Record<string, string>, period = "day",
  pricing?: {
    adjustment?: MarketPriceAdjustment; anchor?: string | null; liveDay?: boolean;
    summaryOnly?: boolean; includeVolumeForecast?: boolean;
  }) {
  const query = new URLSearchParams(trend);
  if (period !== "day") query.set("period", period);
  if (before) query.set("before", before);
  if (!before && pricing?.liveDay) query.set("live_day", "true");
  if (pricing?.summaryOnly) query.set("summary_only", "true");
  if (pricing?.includeVolumeForecast) query.set("include_volume_forecast", "true");
  if (pricing?.adjustment && pricing.adjustment !== "raw") {
    query.set("adjustment", pricing.adjustment);
    if (pricing.anchor) query.set("adjustment_anchor", pricing.anchor);
  }
  return getJson<OpenApiSchemas["MarketHistoryPageRead"]>(
    `/api/v1/market-monitor/series/${kind}/${encodeURIComponent(symbol)}/history?${query}`, token, signal,
  );
}

export function readMarketObservation(token: string, kind: "stock" | "fund", symbol: string, signal?: AbortSignal, instrumentId?: string) {
  const query = instrumentId ? `?${new URLSearchParams({ instrument_id: instrumentId })}` : "";
  return getJson<OpenApiSchemas["MarketObservationRead"]>(
    `/api/v1/market-monitor/series/${kind}/${encodeURIComponent(symbol)}/observation${query}`, token, signal,
  );
}

export function readStrategyBoardData(token: string, symbol: string, scope: "earnings" | "peers" | "events",
  signal?: AbortSignal, tradeDate?: string) {
  const query = tradeDate ? `?${new URLSearchParams({ trade_date: tradeDate })}` : "";
  return getJson<OpenApiSchemas["StrategyBoardDataRead"]>(
    `/api/v1/market-monitor/strategy-observations/${encodeURIComponent(symbol)}/${scope}${query}`, token, signal,
  );
}

export function readInstrumentMarketDetail(token: string, kind: MarketKind, symbol: string, section: MarketDetailSection, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["InstrumentMarketDetailRead"]>(
    `/api/v1/market-monitor/details/${kind}/${encodeURIComponent(symbol)}/${section}`, token, signal,
  );
}

export function readMarketEquitySnapshot(token: string, request: OpenApiSchemas["MarketEquitySnapshotRequest"], signal?: AbortSignal) {
  return postJson<OpenApiSchemas["MarketEquitySnapshotRead"], typeof request>(
    "/api/v1/market-monitor/equity-snapshot", request, token, undefined, signal,
  );
}

export function readMarketConstituents(token: string, symbol: string, tradeDate?: string, signal?: AbortSignal) {
  const query = tradeDate ? `?${new URLSearchParams({ trade_date: tradeDate })}` : "";
  return getJson<OpenApiSchemas["InstrumentMarketDetailRead"]>(
    `/api/v1/market-monitor/constituents/${encodeURIComponent(symbol)}${query}`, token, signal,
  );
}

export const marketNumber = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const signedNumber = new Intl.NumberFormat("zh-CN", {
  minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: "exceptZero",
});
const signedPercent = new Intl.NumberFormat("zh-CN", {
  style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2, signDisplay: "exceptZero",
});
export const formatMarketNumber = (value: number | null, signed = false) =>
  value === null ? "—" : (signed ? signedNumber : marketNumber).format(value);
const fundPrice = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 3, maximumFractionDigits: 3 });
export const formatInstrumentPrice = (value: number | null, fund: boolean) =>
  value !== null && fund ? fundPrice.format(value) : formatMarketNumber(value);
export const formatMarketPercent = (value: number | null) => value === null ? "—" : signedPercent.format(value);
export const formatMarketExcess = (value: number | null) =>
  value === null ? "—" : `${signedNumber.format(value * 100)} 个百分点`;
export const marketTone = (value: number | null) => value === null || value === 0
  ? "text-muted-foreground" : value > 0 ? "text-market-rise" : "text-market-fall";
export const marketChange = (close: number | null, previous: number | null) =>
  close !== null && previous !== null && previous > 0 ? close / previous - 1 : null;
