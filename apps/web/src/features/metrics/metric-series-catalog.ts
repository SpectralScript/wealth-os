import { distinctMetricSeries, type HistoryMetric, type HistorySubject, type MetricSeries } from "./metric-series";

const percent = "percent" as const;
const number = "number" as const;
const market: HistorySubject = { scope: "market", symbol: "all", name: "A 股市场" };
export const marketBreadthSeries: MetricSeries = {
  subject: market, metric: { key: "breadth20", label: "20 日均线广度 B20", unit: percent, description: "收盘价高于各自 20 日均线的股票占有效样本的比例。" },
};
const marketMetrics = [
  marketBreadthSeries.metric,
  { key: "breadth60", label: "60 日均线广度 B60", unit: percent, description: "收盘价高于各自 60 日均线的股票占有效样本的比例。" },
  { key: "advance", label: "当日上涨股票比例", unit: percent, description: "当日上涨股票占当日有效股票样本的比例。" },
  { key: "trend20", label: "市场 20 日趋势折算日变化", unit: percent, description: "将 20 日对数价格回归斜率折算成每日变化率。" },
  { key: "newLow", label: "创新低比例", unit: percent, description: "收盘价触及或跌破此前观察窗口最低收盘价的股票占有效样本的比例。" },
  { key: "drawdown", label: "60 日市场回撤", unit: percent, chart: "area", description: "衡量市场基准当前点位较最近 60 日高点的回落幅度。" },
  { key: "limitDown", label: "跌停比例", unit: percent, description: "按历史交易制度识别收盘跌停，计算其占适用股票样本的比例。" },
] satisfies HistoryMetric[];

export function technicalPriceMetrics(priceUnit: "price" | "index") {
  const macdUnit = priceUnit === "index" ? "MACD（点）" : "MACD（元）";
  return {
    macd: [
      { key: "macdDif", label: "MACD 快线 DIF", unit: priceUnit, unitLabel: macdUnit, description: "DIF 是 12 日与 26 日收盘价指数移动平均之差。" },
      { key: "macdDea", label: "MACD 慢线 DEA", unit: priceUnit, unitLabel: macdUnit, description: "DEA 是 DIF 的 9 日指数移动平均。" },
      { key: "macdHistogram", label: "MACD 柱", unit: priceUnit, unitLabel: macdUnit, chart: "bar", description: "柱值为 DIF 减 DEA，沿用一次差值口径。" },
    ],
    atr: { key: "atr20", label: "20 日平均真实波幅 ATR20", unit: priceUnit, description: "以最近 20 个交易日的真实波幅衡量波动大小，包含相对昨收的跳空变化。" },
    priorHigh: { key: "high20", label: "此前 20 日最高价", unit: priceUnit, description: "取当前交易日之前 20 个交易日的最高价，可与当前收盘价比较。" },
    breakout: { key: "breakout20", label: "距此前 20 日最高价", unit: percent, description: "以当前收盘价除以前 20 日最高价再减 1。正值表示收盘高于该区间高点。" },
    relative: [5, 20, 60].map((days) => ({ key: `relative${days}`, label: `${days} 日相对沪深 300 收益`, unit: "points" as const,
      description: `标的与沪深 300 在最近 ${days} 个交易日的累计对数收益之差。正值表示标的相对跑赢。` })),
    volume: { key: "volume", label: "成交量", unit: "volume", chart: "bar", description: "每根柱表示该交易日的成交数量。" },
  } satisfies {
    macd: HistoryMetric[];
    atr: HistoryMetric;
    priorHigh: HistoryMetric;
    breakout: HistoryMetric;
    relative: HistoryMetric[];
    volume: HistoryMetric;
  };
}

export function quoteHistoryMetrics(priceUnit: "price" | "index"): HistoryMetric[] {
  const technical = technicalPriceMetrics(priceUnit);
  return [
    { key: "close", label: "收盘", unit: priceUnit, description: "每个交易日的收盘价格或收盘点位。" },
    ...[5, 20, 60, 120].map((days) => ({ key: `ma${days}`, label: `${days} 日均线 MA${days}`, unit: priceUnit,
      description: `最近 ${days} 个交易日有效收盘价的简单移动平均。` })),
    { key: "change", label: "日涨跌幅", unit: percent, description: "当日收盘价相对行情昨收的涨跌比例。" },
    { key: "rsi", label: "相对强弱指标 RSI20", unit: number, description: "比较最近 20 个交易日的上涨和下跌幅度，取值介于 0 与 100。" },
    ...[5, 20, 60].map((days) => ({ key: `momentum${days}`, label: `${days} 日价格动量`, unit: percent,
      description: `收盘价较 ${days} 个交易日前的变化比例。` })),
    ...technical.relative,
    { key: "gap", label: "隔夜对数收益", unit: percent, description: "对当日开盘价与昨收之比取自然对数。" },
    { key: "intraday", label: "日内对数收益", unit: percent, description: "对当日收盘价与开盘价之比取自然对数。" },
    { key: "volatility", label: "20 日波动率", unit: percent, description: "以近 20 日收益的标准差估计年化波动率。" },
    { key: "maximumDrawdown", label: "60 日最大回撤", unit: percent, chart: "area", description: "最近 60 个交易日内从峰值到随后低点的最大跌幅。" },
    technical.atr, technical.priorHigh, technical.breakout, ...technical.macd,
    { key: "extension", label: "标准化价格偏离", unit: number, description: "以收盘价减 20 日均线，再除以 20 日平均真实波幅；读数是波幅的倍数。" },
    ...[5, 20, 60].flatMap((days): HistoryMetric[] => [
      { key: `slope${days}`, label: `${days} 日趋势斜率`, unit: percent, unitLabel: "%／日", description: `拟合最近 ${days} 个交易日的对数收盘价，斜率刻画趋势方向和速度。` },
      { key: `fit${days}`, label: `${days} 日趋势拟合度 R²`, unit: number, description: `衡量最近 ${days} 个交易日的对数收盘价贴合线性趋势的程度。` },
    ]),
    { key: "amount", label: "成交额", unit: "amount", chart: "bar", description: "每个交易日的实际成交金额，纵轴以亿元计。" },
    technical.volume,
  ];
}

const quarter = [
  { key: "quarterEps", label: "单季度每股收益 EPS", unit: "eps", description: "按正式财报公开日展示单季度每股收益。" },
  { key: "sue", label: "标准化盈余惊喜 SUE", unit: number, chart: "points", description: "用此前已披露的可比季度数据，衡量单季度每股收益同比变化相对其历史波动的偏离。" },
] satisfies HistoryMetric[];
const annual = [
  { key: "annualEps", label: "实际基本 EPS", unit: "eps", description: "按年报首次正式披露日展示当年基本每股收益。" },
  { key: "expectedEps", label: "卖方预测 EPS 中位数", unit: "eps", description: "使用首次业绩信息公开前 180 日内至少三家机构对同一财年的每股收益预测。" },
  { key: "surprise", label: "盈利预期差", unit: percent, description: "比较实际基本每股收益与当时可知的卖方预测中位数。缺少足够同口径预测时留空。" },
] satisfies HistoryMetric[];

export function metricSeriesCatalog(subject?: MetricSeries["subject"], includeMarket = true) {
  const items: MetricSeries[] = includeMarket ? marketMetrics.map((metric) => ({ subject: market, metric })) : [];
  if (!subject) return items;
  if ("points" in subject) return [...(subject.metrics ?? []).map((metric) => ({ subject, metric })), ...items];

  if ("source" in subject) return items;

  const add = (scope: HistorySubject["scope"], metrics: readonly HistoryMetric[]) => {
    const base = { ...subject, scope, trend: undefined };
    items.unshift(...metrics.map((metric) => ({ subject: base, metric })));
  };
  const financialScopes: HistorySubject["scope"][] = ["price", "quotes", "reports", "residual", "quarterly", "annual", "peers", "events"];
  if (!financialScopes.includes(subject.scope)) {
    if (subject.scope === "sector" || subject.scope === "rotation" || subject.scope === "theme") {
      const measures: HistoryMetric[] = [
        { key: "absolute20", label: "20 日绝对收益", unit: percent },
        { key: "relative20", label: "20 日相对收益", unit: percent },
      ];
      if (subject.symbol !== "all") add(subject.scope, measures);
    }
    return distinctMetricSeries(items);
  }
  const stock = subject.kind === "stock" || (!subject.kind && subject.scope !== "reports");
  if (stock) {
    if (subject.instrumentId) add("residual", [
      ...[20, 5].map((days) => ({ key: `rm${days}`, label: `${days} 日残差动量`, unit: number,
        description: `以观察日可知的行业归属为准，剥离市场和行业共同收益后，衡量最近 ${days} 日的标准化残差收益。` })),
    ]);
    add("events", [{ key: "announcements", label: "公司公告数", unit: "count", chart: "bar", description: "按公司公告实际公开日统计对应日的披露数量。" }]);
    add("annual", annual);
    add("quarterly", quarter);
  }
  if (subject.kind === "stock" || subject.kind === "index") {
    add("quotes", [{ key: "turnover_rate", label: "日换手率", unit: percent,
      description: "采用已核验的日线换手率，衡量日成交量相对于参考流通股本的比例。" }]);
  }
  add("price", quoteHistoryMetrics(subject.kind === "index" ? "index" : "price"));
  return distinctMetricSeries(items);
}
