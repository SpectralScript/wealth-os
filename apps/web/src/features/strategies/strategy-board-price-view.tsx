import { defaultMarketTrend, type MarketTrendSettings } from "@/features/market/market-trend-settings";
import type { StrategyWatchCode } from "@/lib/api/strategy-watch";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type PriceView = {
  title: string;
  ma?: readonly number[];
  acceleration?: boolean;
  previousHigh?: 5 | 20;
  comparison?: "session" | "momentum" | "relative";
};

export const strategyPriceViews: Record<StrategyWatchCode, PriceView> = {
  A1: { title: "隔夜与日内价格反馈", comparison: "session" },
  A2: { title: "中期趋势与均线", ma: [20, 60] },
  B1: { title: "ETF 涨幅与市场相对强度", ma: [20, 60], comparison: "momentum" },
  B2: { title: "ETF 中短期相对强度", ma: [20, 60], comparison: "relative" },
  C1: { title: "突破结构与 20 日前高", ma: [20], previousHigh: 20 },
  C2: { title: "回踩位置与中期趋势", ma: [20, 60] },
  C3: { title: "价格趋势与加速度", ma: [5, 20], acceleration: true },
  D1: { title: "回撤后的宽基 ETF 价格修复", previousHigh: 5 },
  D2: { title: "行业 ETF 反弹与短期前高", previousHigh: 5 },
  E1: { title: "异常偏离后的价格修复", previousHigh: 5 },
  E2: { title: "冲击后的隔夜与日内反馈", comparison: "session" },
  F1: { title: "短线情绪与价格反馈", comparison: "session" },
  F2: { title: "题材活跃期的价格与量能", comparison: "session" },
};

export function strategyTrendSettings(view: PriceView): MarketTrendSettings | undefined {
  if (!view.ma?.length && !view.acceleration) return undefined;
  return {
    ...defaultMarketTrend,
    ma: defaultMarketTrend.ma.map((spec) => ({ ...spec, visible: view.ma?.includes(spec.window) ?? false })),
    showSlopes: false,
    showAcc: view.acceleration ?? false,
    qualityPeriod: "off",
  };
}

export function strategyPriceComparison(view: PriceView, observation: OpenApiSchemas["MarketPriceObservationRead"]) {
  if (view.comparison === "session") return [
    { key: "gap", label: "隔夜", value: observation.overnight_log_return },
    { key: "intraday", label: "日内", value: observation.intraday_log_return, tone: "context" as const },
  ];
  if (view.comparison === "momentum") return [
    { key: "momentum20", label: "20 日绝对涨幅", value: observation.analytics.momentum_20 },
    { key: "relative20", label: "20 日相对沪深300", value: observation.relative_log_returns[20], tone: "context" as const },
  ];
  if (view.comparison === "relative") return [
    { key: "relative20", label: "20 日相对沪深300", value: observation.relative_log_returns[20] },
    { key: "relative60", label: "60 日相对沪深300", value: observation.relative_log_returns[60], tone: "context" as const },
  ];
  return [];
}
