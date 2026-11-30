import type { HistoryMetric } from "@/features/metrics/metric-history";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type Regime = OpenApiSchemas["MarketRegimeV5Read"];
type Readings = OpenApiSchemas["RegimeIndicatorReadings"];
export type RegimeMetric = HistoryMetric & { value: number | null | undefined; detail?: string };

export const trendReadings = {
  steady_up: "上行且路径较平稳", uneven_up: "上行但趋势拟合偏弱", flat: "方向较弱，斜率接近零",
  steady_down: "下行且路径较平稳", uneven_down: "下行但趋势拟合偏弱", unknown: "趋势证据待齐",
} satisfies Record<Readings["trend20"], string>;
export const participationReadings = {
  broad_up: "指数与多数个股同涨", broad_down: "指数与多数个股同跌", narrow_up: "指数上涨，个股参与偏弱",
  resilient_down: "指数下跌，个股表现相对坚挺", mixed: "指数与个股表现分化", unknown: "参与度证据待齐",
} satisfies Record<Readings["participation"], string>;
export const repairReadings = {
  repair: "创新低减少，广度和价格同步改善", easing: "抛压减轻，短期价格尚未转强",
  deteriorating: "创新低增加，广度收缩", mixed: "修复指标尚未同向", unknown: "修复证据待齐",
} satisfies Record<Readings["repair"], string>;
export const stressReadings = {
  both: "波动和回撤均处于历史高位", volatility: "波动处于历史高位", drawdown: "回撤严重度处于历史高位",
  none: "波动和回撤均低于高位阈值", unknown: "历史分位证据待齐",
} satisfies Record<Readings["stress"], string>;
export const returnReadings = {
  offsetting: "隔夜与日内相互抵消", overnight: "隔夜贡献的绝对值较大", intraday: "日内贡献的绝对值较大",
  balanced: "隔夜与日内贡献相同", unknown: "20 日区间证据待齐",
} satisfies Record<Readings["return_structure"], string>;
export const strengthReadings = {
  up_and_leading: "上涨且跑赢", up_but_lagging: "上涨但跑输", down_but_leading: "下跌但相对抗跌",
  down_and_lagging: "下跌且跑输", flat: "绝对或相对收益持平", unknown: "强度证据待齐",
} satisfies Record<NonNullable<OpenApiSchemas["ScopedRegimeRead"]["strength_reading"]>, string>;

export function metric(key: string, label: string, value: RegimeMetric["value"], description: string,
  options: Pick<RegimeMetric, "unit" | "unitLabel" | "chart" | "detail" | "bounds"> = { unit: "percent" }): RegimeMetric {
  return { key, label, value, description, ...options };
}

export function formatRegimeMetric({ value, unit, unitLabel }: RegimeMetric, showSign = false) {
  if (value == null) return "待齐";
  const formatter = new Intl.NumberFormat("zh-CN", {
    maximumFractionDigits: unitLabel === "对数斜率 β" ? 6 : 2, style: unit === "percent" ? "percent" : "decimal",
    signDisplay: showSign || unit === "points" ? "exceptZero" : "auto",
  });
  return unit === "points" ? `${formatter.format(value * 100)} 个百分点` : formatter.format(value);
}

export function regimeMeasurements({ measurements: m, rotation: r }: Regime) {
  const breadth = (window: number) => {
    const sample = m.breadth[window];
    const horizons: Record<number, string> = {5: "短期反馈", 20: "月度参与", 60: "季度趋势", 120: "中长期结构"};
    return metric(`breadth${window}`, `高于 ${window} 日均线`, sample?.ratio,
      `收盘高于该均线的有效股票比例，观察${horizons[window]}。`,
      { unit: "percent", bounds: [0, 1], detail: sample ? `${sample.eligible} 只有效` : undefined });
  };
  const rate = (window: number, value: RegimeMetric["value"]) => metric(
    `trend${window}`, `${window} 日趋势变化率`, value, "对完整窗口的对数收盘价做线性回归，再将斜率按 exp(β) − 1 折算为每日变化率。",
    { unit: "percent", unitLabel: "%／交易日", detail: value == null ? undefined : "每日" },
  );
  const fit = (window: number, value: RegimeMetric["value"]) => metric(
    window === 20 ? "r2" : "r2_60", `${window} 日趋势拟合优度 R²`, value, "对数价格变异中可由线性趋势解释的比例。值越高，窗内走势越接近回归线。",
    { unit: "number", unitLabel: "拟合优度 R²", bounds: [0, 1] },
  );
  const slope = (window: number, value: RegimeMetric["value"]) => metric(`logTrend${window}`, `${window} 日对数斜率`, value,
    "对数收盘价回归线的斜率 β，衡量每交易日的方向和速度。", { unit: "number", unitLabel: "对数斜率 β" });
  return {
    direction: [rate(20, m.trend_rate20), fit(20, m.r2_20), rate(60, m.trend_rate60), fit(60, m.r2_60),
      slope(20, m.log_slope20), slope(60, m.log_slope60)],
    breadth: [breadth(20), metric("advance", "当日上涨股票占比", m.advance_ratio,
      "上涨家数除以当日有有效收益的样本数，平盘计入分母。",
      { unit: "percent", detail: m.advance_eligible == null ? undefined : `${m.advance_eligible} 只有效` }),
      breadth(5), breadth(60), breadth(120), metric("medianReturn", "个股收益中位数", m.median_return,
        "有效个股日收益从小到大排列后取中位数，反映典型股票的表现。"),
      metric("breadthChange5", "20 日均线广度近五日变化", m.breadth_change5,
        "当前广度减去五个交易日前的广度。", { unit: "points" })],
    dispersion: [metric("dispersion", "行业 20 日收益离散度", r.dispersion20,
      "申万一级行业 20 日绝对收益的总体标准差。数值越高，行业间收益差距越大。"),
    metric("positive", "20 日正收益行业占比", r.positive_ratio, "完整行业样本中，20 日累计收益大于零的行业比例。")],
    persistence: [
      metric("retention", `前 ${r.top_k} 行业五日留存率`, r.top_k_retention,
        "当前和五个交易日前的前排行业重合数除以前排席位数。按五日累计收益排名。"),
      metric("rankCorrelation", "五日行业排名 Spearman 相关", r.rank_spearman,
        "比较两期全体行业的排名，取值为 −1 到 1。相同收益使用平均秩。",
        { unit: "number", unitLabel: "排名相关系数", bounds: [-1, 1] }),
    ],
    risk: [
      metric("limitDown", "跌停股票占比", m.limit_down_ratio, "收盘跌停家数除以当日可核验涨跌停规则的股票数。"),
      metric("volatilityPercentile", "宽基波动历史分位", m.volatility_percentile, "中证全指 20 日波动率在此前 120 个交易日的经验分位。",
        { unit: "percent", bounds: [0, 1] }),
      metric("drawdownPercentile", "宽基回撤严重度分位", m.drawdown_percentile, "当前距 60 日高点的跌幅与此前 120 个交易日比较。",
        { unit: "percent", bounds: [0, 1] }),
      metric("volumeBalance", "上涨／下跌证券成交量比", m.up_down_volume_ratio,
        "上涨股成交股数合计除以下跌股合计。下跌组没有有效成交量时留空。", { unit: "number", unitLabel: "倍" }),
      metric("correlation20", "20 日个股收益相关性", m.correlation20, "共同交易日样本的收益相关性，用于观察集中波动。",
        { unit: "number", unitLabel: "相关系数" }),
    ],
    repair: [
      metric("newLowChange5", "创新低比例近五日变化", m.new_low_change5, "当前创新低比例减去五个交易日前的比例。", { unit: "points" }),
      metric("breadthChange5", "20 日均线广度近五日变化", m.breadth_change5, "当前站上 20 日均线比例减去五个交易日前的比例。", { unit: "points" }),
      metric("newLow", "创 20 日新低股票占比", m.new_low_ratio20, "收盘低于此前 20 个交易日最低收盘价的股票占有效样本的比例。",
        { unit: "percent", detail: m.new_low_eligible20 == null ? undefined : `${m.new_low_eligible20} 只有效` }),
      metric("drawdown", "宽基距 60 日高点", m.drawdown60, "中证全指收盘相对含当日在内的 60 日最高收盘价的变动。−8% 表示低于高点 8%。",
        { unit: "percent", chart: "area", unitLabel: "距高点（%）" }),
      metric("priorDrawdown", "此前等权序列回撤", m.prior_drawdown, "截至前一交易日，取等权序列 20 日和 60 日窗口中较深的最大回撤。",
        { unit: "percent", chart: "area", unitLabel: "距高点（%）" }),
      rate(5, m.trend_rate5),
    ],
  };
}

export const breadthSampleDescription = "按各交易日上市区间核验样本。上市首日及全天停牌剔除，均线要求完整有效窗口。当日行情与名单无法对齐时留空。";
