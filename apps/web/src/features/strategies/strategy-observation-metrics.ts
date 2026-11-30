import type { StrategyWatchCode, StrategyWatchTarget } from "@/lib/api/strategy-watch";
import type { OpenApiSchemas } from "@/types/openapi.generated";
import { marketAmount } from "@/features/market/instrument-market-panels";

import { formatBoardValue } from "./strategy-board-market";
import type { HistorySubject } from "@/features/metrics/metric-history";

type Observation = OpenApiSchemas["MarketPriceObservationRead"];
type Residual = OpenApiSchemas["MarketResidualObservationRead"];
type Quote = OpenApiSchemas["MarketEquitySnapshotRow"];
export type ObservationUnit = "percent" | "number" | "amount";
type Inputs = { observation?: Observation | null; residual?: Residual | null; quote?: Quote };
type Measure = [label: string, unit: ObservationUnit, value: (input: Inputs) => number | null | undefined];

const measures = {
  close: ["收盘价", "number", ({ observation, quote }) => observation?.close ?? quote?.close],
  change: ["涨跌幅", "percent", ({ observation, quote }) => observation?.latest_return ?? quote?.return_ratio],
  turnover: ["换手率", "percent", ({ quote }) => quote?.turnover_rate],
  amount: ["成交额", "amount", ({ observation, quote }) => observation?.amount ?? quote?.amount_cny],
  amountRatio: ["成交额／前20日均值", "number", ({ observation }) => observation?.amount_ratio20],
  volumeRatio: ["量比", "number", ({ quote }) => quote?.volume_ratio],
  pe: ["市盈率 TTM（倍）", "number", ({ quote }) => quote?.pe_ttm],
  pb: ["市净率（倍）", "number", ({ quote }) => quote?.pb],
  ps: ["市销率 TTM（倍）", "number", ({ quote }) => quote?.ps_ttm],
  momentum5: ["5 日动量", "percent", ({ observation }) => observation?.analytics.momentum_5],
  momentum20: ["20 日动量", "percent", ({ observation }) => observation?.analytics.momentum_20],
  momentum60: ["60 日动量", "percent", ({ observation }) => observation?.analytics.momentum_60],
  relative5: ["5 日相对沪深300", "percent", ({ observation }) => observation?.relative_log_returns[5]],
  relative20: ["20 日相对沪深300", "percent", ({ observation }) => observation?.relative_log_returns[20]],
  relative60: ["60 日相对沪深300", "percent", ({ observation }) => observation?.relative_log_returns[60]],
  gap: ["隔夜对数收益", "percent", ({ observation }) => observation?.overnight_log_return],
  intraday: ["日内对数收益", "percent", ({ observation }) => observation?.intraday_log_return],
  drawdown: ["距 60 日收盘峰值回撤", "percent", ({ observation }) => observation?.peak_drawdown60],
  maximumDrawdown: ["60 日最大回撤", "percent", ({ observation }) => observation?.analytics.maximum_drawdown_60],
  volatility: ["20 日年化波动率", "percent", ({ observation }) => observation?.analytics.volatility_20],
  ma20: ["20 日均线", "number", ({ observation }) => observation?.trend.moving_averages[20]],
  slope5: ["5 日趋势（日变化）", "percent", ({ observation }) => observation?.trend.slopes[5]],
  slope20: ["20 日趋势（日变化）", "percent", ({ observation }) => observation?.trend.slopes[20]],
  slope60: ["60 日趋势（日变化）", "percent", ({ observation }) => observation?.trend.slopes[60]],
  fit20: ["20 日趋势拟合度 R²", "number", ({ observation }) => observation?.trend.regression_r2[20]],
  acceleration: ["趋势加速度", "percent", ({ observation }) => observation?.trend.acceleration],
  atr20: ["20 日平均真实波幅", "number", ({ observation }) => observation?.atr20],
  extension: ["距均线（ATR 倍数）", "number", ({ observation }) => observation?.extension_atr20],
  high5: ["此前 5 日最高价", "number", ({ observation }) => observation?.prior_high5],
  high20: ["此前 20 日最高价", "number", ({ observation }) => observation?.prior_high20],
  breakout5: ["距此前 5 日最高价", "percent", ({ observation }) => observation?.distance_to_high5],
  breakout20: ["距此前 20 日最高价", "percent", ({ observation }) => observation?.distance_to_high20],
  rm20: ["20 日标准化残差动量", "number", ({ residual }) => residual?.momentum20],
  rm5: ["近 5 日标准化残差", "number", ({ residual }) => residual?.momentum5],
  previousRm5: ["滞后一日的 5 日标准化残差", "number", ({ residual }) => residual?.previous_momentum5],
  residualAcceleration: ["残差加速度（日均差）", "percent", ({ residual }) => residual?.daily_acceleration],
  rr10: ["10 日标准化残差反转", "number", ({ residual }) => residual?.reversal10],
} satisfies Record<string, Measure>;

export type MeasureKey = keyof typeof measures;
type StrategyObservation = { primary: [MeasureKey, MeasureKey, MeasureKey]; extra: MeasureKey[]; inputs: string };

export const strategyObservations = {
  A1: { primary: ["pe", "gap", "relative5"], extra: ["intraday", "momentum20", "amountRatio", "turnover"],
    inputs: "盈利预期差和单季 SUE 见专项数据。公告后异常收益还需要同一时点的行业序列，可先观察下方隔夜涨跌。" },
  A2: { primary: ["pe", "momentum60", "slope60"], extra: ["pb", "ps", "relative60", "maximumDrawdown", "amount"],
    inputs: "结合下方财务指标和估值跟踪经营兑现。订单、产能、渗透率和盈利预期修正需要带日期的公司或行业来源。" },
  B1: { primary: ["momentum20", "relative20", "slope20"], extra: ["momentum60", "relative60", "amount", "volatility", "maximumDrawdown"],
    inputs: "这里比较 ETF 本身的历史表现。行业绝对与相对排名见市场区。跟踪误差和折溢价需要已核对的跟踪指数及同日净值。" },
  B2: { primary: ["relative20", "relative60", "slope20"], extra: ["momentum20", "gap", "intraday", "amountRatio", "volatility"],
    inputs: "行业景气、盈利预测修正与风格因子需要同期行业截面。ETF 净值日期和公告日期见下方资料。" },
  C1: { primary: ["breakout20", "rm20", "extension"], extra: ["high20", "slope20", "fit20", "atr20", "amountRatio", "relative20"],
    inputs: "20 日前高排除了当天。同行排名使用专项数据中实际纳入的行业样本。" },
  C2: { primary: ["momentum5", "rm5", "drawdown"], extra: ["slope60", "ma20", "previousRm5", "relative5", "slope5", "extension", "amountRatio"],
    inputs: "结合中期趋势、回踩幅度及最近残差变化观察修复。同行排名及覆盖率见专项数据。" },
  C3: { primary: ["acceleration", "residualAcceleration", "extension"], extra: ["rm20", "slope5", "slope20", "fit20", "amountRatio", "volatility"],
    inputs: "残差加速度比较近 5 日和近 20 日的日均残差，同时结合右侧市场区的行业状态。" },
  D1: { primary: ["drawdown", "breakout5", "momentum5"], extra: ["high5", "slope5", "volatility", "maximumDrawdown", "amountRatio"],
    inputs: "ETF 价格反馈用于观察载体。宽基回撤分位、广度和创新低比例见市场区。从超跌形成到修复延续的完整判定依赖对应指数的连续历史资料。" },
  D2: { primary: ["drawdown", "breakout5", "relative5"], extra: ["high5", "slope5", "volatility", "maximumDrawdown", "amountRatio"],
    inputs: "行业广度、历史回撤分位和修复阶段需要对应行业的成分股及指数时间序列。沪深300对照用于观察市场相对表现。" },
  E1: { primary: ["rr10", "breakout5", "drawdown"], extra: ["rm5", "momentum5", "relative5", "high5", "amountRatio", "volatility"],
    inputs: "标准化残差反转值越高，历史负残差偏离越大。同行排名和实际样本见专项数据。" },
  E2: { primary: ["gap", "rr10", "drawdown"], extra: ["intraday", "relative5", "amountRatio", "turnover", "volatility"],
    inputs: "事件影响和有效期以可核验的披露时间线及经营资料为准。" },
  F1: { primary: ["change", "gap", "amountRatio"], extra: ["intraday", "turnover", "volumeRatio", "amount", "relative5"],
    inputs: "结合市场区的涨跌停、连板和昨日涨停股反馈观察情绪修复。订单排队及盘中可成交性依赖更细的行情。" },
  F2: { primary: ["amountRatio", "intraday", "relative5"], extra: ["gap", "turnover", "volumeRatio", "amount", "change"],
    inputs: "结合公告披露时间和题材成分股表现观察扩散。公告影响和首次价格反应仍需单独复核。" },
} satisfies Record<StrategyWatchCode, StrategyObservation>;

export function marketMeasures(keys: readonly MeasureKey[], input: Inputs) {
  return keys.map((key) => {
    const [label, unit, read] = measures[key];
    return { key, label, unit, value: read(input) };
  });
}

export const summaryMeasures = (code: StrategyWatchCode, input: Inputs) => marketMeasures(strategyObservations[code].primary, input);
export const detailMeasures = (code: StrategyWatchCode, input: Inputs) => marketMeasures(
  [...new Set<MeasureKey>(["close", "change", ...strategyObservations[code].primary, ...strategyObservations[code].extra])], input,
);

export const observationStatus = {
  ok: "已更新", delayed: "数据延迟", empty: "暂无行情", unavailable: "行情暂不可用", unconfigured: "行情源未配置",
} satisfies Record<OpenApiSchemas["MarketObservationRead"]["status"], string>;

export const residualStatus = {
  ok: "已按形成窗前 120 个交易日估计",
  missing_industry: "缺少可用于计算的申万一级行业归属",
  insufficient_history: "市场、行业或个股的同日样本不足",
} satisfies Record<Residual["status"], string>;

export const usesResidual = (code: StrategyWatchCode) => code.startsWith("C") || code === "E1" || code === "E2";

export function formatObservation(value: number | null | undefined, unit: ObservationUnit) {
  return unit === "amount" ? marketAmount(value) : formatBoardValue(value, unit);
}

const residualKeys: ReadonlySet<MeasureKey> = new Set(["rm20", "rm5", "previousRm5", "residualAcceleration", "rr10"]);
const quoteKeys: ReadonlySet<MeasureKey> = new Set(["pe", "pb", "ps", "turnover", "volumeRatio"]);

export function instrumentHistorySubject(target: StrategyWatchTarget, kind: "stock" | "fund", key: MeasureKey): HistorySubject | undefined {
  if (!target.eligible || !target.quote_symbol) return undefined;
  const scope = residualKeys.has(key) ? "residual" : quoteKeys.has(key) ? "quotes" : "price";
  return {
    scope, kind, name: target.name, symbol: target.quote_symbol,
    instrumentId: scope === "residual" ? target.instrument_id : undefined,
  };
}
