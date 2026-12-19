import { InlineGroup } from "@/components/layout/inline-group";
import { FactGrid } from "@/components/ui/fact-grid";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { MarketBoardInfo } from "./market-board-controls";
import { MarketBoardChange } from "./market-board-table";
import { formatMarketTurnover } from "./market-format";
import { formatMarketExcess, formatMarketNumber, formatMarketPercent } from "./market-monitor-client";
import { UptrendForecastEvidence, type UptrendForecast } from "./market-uptrend-evaluation";

export type AnomalyRow = OpenApiSchemas["MarketAnomalyRead"];
export type AnomalyRule = OpenApiSchemas["MarketAnomalyRuleRead"];
export type AnomalyProfile = AnomalyRule["profiles"][number];

export const anomalyPercent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const percent = anomalyPercent.format;
const precisePercent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 }).format;
const decimal = (value: number) => value.toFixed(2);
const multiple = (value: number) => `${decimal(value)} 倍`;
const preciseMultiple = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 }).format;
const uptrendStages = {
  confirmed: "稳涨确认",
  structure_watch: "结构待确认",
  pullback: "回踩观察",
};

function ma5Cross(row: AnomalyRow) {
  if (row.ma5_crossed_ma20 && row.ma5_crossed_ma10) return "MA5 上穿 MA10、MA20";
  if (row.ma5_crossed_ma20) return "MA5 上穿 MA20";
  if (row.ma5_crossed_ma10) return "MA5 上穿 MA10";
  return null;
}

function trendDuration(row: AnomalyRow) {
  return `${row.trend_days_is_minimum ? "至少 " : ""}${row.trend_days} 日`;
}

export function anomalyRuleDescription(rule: AnomalyRule | undefined, profile: AnomalyProfile | null) {
  return profile === "index" ? rule?.index_description ?? rule?.description : rule?.description;
}

export function anomalyEvidenceSummary(row: AnomalyRow, rule?: AnomalyRule) {
  if (row.weekly_pullback) {
    const weekly = row.weekly_pullback;
    return `日线 MA${weekly.support_period} · ${formatMarketPercent(weekly.close_to_support)}`;
  }
  if (row.rebound) {
    return `${reboundStageLabel(row.rebound)} · 离低 ${formatMarketPercent(row.rebound.recovery)}`;
  }
  if (row.box_breakout) {
    return `${boxBreakoutStage(row.box_breakout)} · 高于箱顶 ${formatMarketPercent(row.box_breakout.current_clearance)}`;
  }
  if (row.code === "early_steady_uptrend" && row.uptrend_max_drawdown != null) {
    return `启动后最大回撤 ${precisePercent(row.uptrend_max_drawdown)}`;
  }
  if (row.volume_ratio != null) return `成交量 ${multiple(row.volume_ratio)}`;
  if (row.uptrend_aligned_days != null && row.uptrend_daily_volatility != null) {
    return `日波动 ${precisePercent(row.uptrend_daily_volatility)} · 均线达标 ${row.uptrend_aligned_days}/${row.window} 日`;
  }
  if (row.trend_days != null) return row.uptrend_daily_volatility == null ? `趋势持续 ${trendDuration(row)}`
    : `日波动 ${precisePercent(row.uptrend_daily_volatility)} · 趋势 ${trendDuration(row)}`;
  if (row.code === "range_turn_up" || row.code === "downtrend_rebound") {
    return ma5Cross(row) ?? (row.window === 1 ? "单日大幅上涨" : `近 5 日有 ${row.rising_days} 日上涨`);
  }
  if (row.amount_ratio != null) return `成交额 ${row.amount_ratio.toFixed(2)} 倍`;
  if (row.volatility_now != null) return `10 日波动 ${percent(row.volatility_now)}`;
  if (row.intraday_excursion != null && row.recovered_fraction != null) {
    return `${row.code === "intraday_fade" ? "回吐" : "收回"} ${percent(row.recovered_fraction)}`;
  }
  if (row.opening_gap != null) return `开盘 ${formatMarketPercent(row.opening_gap)}`;
  if (row.market_residual != null) return `偏离模型预期 ${formatMarketPercent(row.market_residual)}`;
  if (row.code === "failed_break_up" || row.code === "failed_break_down") return `第 ${row.window} 日确认`;
  if (row.relative_return != null) return `${row.window} 日相对${row.scope === "stock" ? "沪深 A 股" : "全市场"} ${formatMarketPercent(row.relative_return)}`;
  if (row.code === "index_breadth_divergence" && row.constituent_up != null && row.constituent_down != null) {
    return `成分反向 ${percent((row.move ?? 0) > 0 ? row.constituent_down : row.constituent_up)}`;
  }
  if (row.volatility_multiple != null) return `${row.volatility_multiple.toFixed(2)} 倍波动`;
  if (row.fit != null) return `拟合优度 ${row.fit.toFixed(2)}`;
  return rule?.family === "limit" ? "收盘限价" : "—";
}

const boxBreakoutLabels = { first_close: "首日收盘突破", above_box: "箱顶上方观察", confirmed: "已站稳箱顶" };
const boxConfirmationLabels = {
  close_above_ma20: "收盘站上 MA20",
  ma5_crossed_both: "MA5 上穿 MA10 和 MA20",
  both: "收盘站上 MA20，且 MA5 上穿 MA10 和 MA20",
};

function boxBreakoutStage(box: NonNullable<AnomalyRow["box_breakout"]>) {
  return boxBreakoutLabels[box.stage];
}

function reboundStageLabel(rebound: NonNullable<AnomalyRow["rebound"]>) {
  return rebound.stage === "confirmed" ? "反弹确认" : "反弹观察";
}

type Reading = readonly [label: string, value: number | null | undefined, format: (value: number) => string];

function groupedFacts(readings: readonly Reading[]) {
  return readings.flatMap(([label, value, format]) => value == null ? [] : [{ label, value: format(value) }]);
}

export function MarketAnomalyEvidence({ row, rule, tradeDate, uptrendLabel, forecasts }: {
  row: AnomalyRow;
  rule?: AnomalyRule;
  tradeDate?: string | null;
  uptrendLabel?: string;
  forecasts?: readonly UptrendForecast[];
}) {
  const ruleLabel = rule?.label ?? row.code;
  const box = row.box_breakout;
  const rebound = row.rebound;
  const weekly = row.weekly_pullback;
  const primaryIndustry = row.volume_industry;
  const industry = row.volume_industry_level_two ?? primaryIndustry;
  const industryLevel = industry?.level === 2 ? "二级行业" : "一级行业";
  const early = row.code === "early_steady_uptrend";
  const uptrend = early || row.code === "sustained_uptrend";
  const pullback = row.uptrend_close_to_ma20 != null && row.uptrend_close_to_ma20 < 0;
  const stage = row.uptrend_stage ?? (pullback ? "pullback" : null);
  const label = weekly ? `${ruleLabel} · ${weekly.stage === "confirmed" ? "反弹确认" : "回踩观察"}`
    : rebound ? reboundStageLabel(rebound) : box ? boxBreakoutStage(box)
    : early && uptrendLabel ? `${uptrendLabel} · 初期`
    : stage && !early ? `${ruleLabel} · ${uptrendStages[stage]}` : ruleLabel;
  const description = anomalyRuleDescription(rule, row.scope === "stock" ? "stock" : "index");
  const cross = ma5Cross(row);
  const groups = [
    { title: "上行结构", readings: [
      ["相邻 5 日分段中位价抬升", row.uptrend_advancing_blocks, (value: number) => `${value} / 3 次`],
      [early ? "启动后上涨效率" : "近 21 日上涨效率", row.uptrend_path_efficiency, precisePercent],
      [early ? "启动后复合日涨速" : "近 21 日复合日涨速", row.uptrend_daily_rate, formatMarketPercent],
    ] },
    { title: "上涨平稳度", readings: [
      [early ? "启动后日波动" : "近 21 日日波动", row.uptrend_daily_volatility, precisePercent],
      ["近 10 日日波动", row.uptrend_recent_daily_volatility, precisePercent],
      [early ? "启动后最大回撤" : "近 21 日最大回撤", row.uptrend_max_drawdown, precisePercent],
      [early ? "启动后最大单日绝对涨跌" : "近 21 日最大单日绝对涨跌", row.uptrend_max_daily_move, precisePercent],
      [row.uptrend_top_two_gains_share_30 == null ? "涨幅最大两日占上涨日收益" : "近 21 日涨幅最大两日占比", row.uptrend_top_two_gains_share, precisePercent],
      ["近 30 日涨幅最大两日占比", row.uptrend_top_two_gains_share_30, precisePercent],
    ] },
    { title: "趋势与阈值", readings: [
      ["启动前 20 日累计涨跌", row.uptrend_prior_return_20, formatMarketPercent],
      ["启动前 40 日累计涨跌", row.uptrend_prior_return_40, formatMarketPercent],
      ["此前 60 日累计变动", rebound ? null : row.baseline_move, formatMarketPercent],
      ["此前 60 日最高收盘 / 最低收盘 − 1", box ? null : row.prior_range, percent],
      ["观察窗口上涨天数", row.rising_days, (value: number) => `${value} / ${row.window} 日`],
      ["近 30 日累计涨跌", row.uptrend_return_30, formatMarketPercent],
      ["收盘相对 MA20", row.uptrend_close_to_ma20, formatMarketPercent],
      ["均线条件达标日", row.uptrend_aligned_days, (value: number) => `${value} / ${row.window} 日`],
      [row.uptrend_aligned_days == null ? "趋势持续时间" : "均线条件连续达标", row.trend_days, () => trendDuration(row)],
      [row.fit != null ? "两侧较小实际价差" : "相对原区间边界偏离", row.distance, percent],
      ["拟合优度", row.fit, decimal],
      ["稳健波动倍数", row.volatility_multiple, multiple],
      ["历史日波动", row.daily_volatility, percent],
      ["近 10 日稳健波动", row.volatility_now, percent],
      ["独立 60 日稳健波动", row.volatility_reference, percent],
      ["绝对幅度门槛", box || rebound ? null : row.absolute_threshold, percent],
      [row.volatility_now != null ? "历史 10 日波动分位门槛" : "同方向历史尾部门槛", row.historical_cutoff,
        row.volatility_now != null ? percent : formatMarketPercent],
    ] },
    { title: "市场参照", readings: [
      [row.scope === "stock" ? "沪深 A 股等权收益（剔除该股）" : "同窗口全市场等权收益", row.market_return, formatMarketPercent],
      [row.scope === "stock" ? "单日相对市场收益" : `${row.window} 日相对市场收益`, row.relative_return, formatMarketPercent],
      ["估计市场敏感度 β", row.market_beta, decimal],
      ["模型预期收益", row.expected_return, formatMarketPercent],
      ["相对模型预期的偏离", row.market_residual, formatMarketPercent],
      ["当日同向股票占比", row.market_breadth, percent],
    ] },
    { title: "盘内与成交", readings: [
      ["开盘相对参考昨收", row.opening_gap, formatMarketPercent],
      ["盘中最大偏离", row.intraday_excursion, formatMarketPercent],
      [row.intraday_excursion == null ? "收盘保留跳空" : "收盘回吐或收回", row.recovered_fraction, percent],
      [row.window === 1 ? "当日成交额 / 历史中位数" : `近 ${row.window} 日平均成交额 / 历史中位数`, row.amount_ratio, multiple],
    ] },
  ] satisfies { title: string; readings: Reading[] }[];
  const volumeBaseline = row.volume_ma20 ?? row.volume_ma5;
  const volumeMA = row.volume_ma20 != null ? "MA20" : "MA5";
  const volumeFacts = groupedFacts([
    ["当日成交量", row.volume_shares, (value) => `${formatMarketTurnover(value)} 股`],
    [`放量基准（前一日 ${volumeMA}）`, volumeBaseline, (value) => `${formatMarketTurnover(value)} 股`],
    ["当日成交量 / 放量基准", row.volume_ratio, multiple],
    ["近 10 年价格位置", row.volume_price_range?.position, precisePercent],
    ["区间最低复权收盘", row.volume_price_range?.low, formatMarketNumber],
    ["区间最高复权收盘", row.volume_price_range?.high, formatMarketNumber],
  ]);
  const breadth = groupedFacts([
    ["当日成分上涨", row.constituent_up, percent],
    ["当日成分下跌", row.constituent_down, percent],
  ]);
  if (row.constituent_sample != null && row.constituent_total != null) {
    breadth.push({ label: "有效成分", value: `${row.constituent_sample} / ${row.constituent_total} 只` });
  }
  const industryFacts = industry ? [
    { label: `申万${industryLevel}`, value: industry.name },
    { label: `${industryLevel}量比`, value: multiple(industry.volume_ratio) },
    ...(row.volume_industry_level_two && primaryIndustry ? [
      { label: "申万一级行业", value: primaryIndustry.name },
      { label: "一级行业量比", value: multiple(primaryIndustry.volume_ratio) },
    ] : []),
    { label: `${industryLevel}放量占比`, value: percent(industry.breakout_ratio) },
    { label: "达到放量门槛", value: `${industry.breakout_members} / ${industry.analyzed_members} 只` },
    { label: "成交量覆盖", value: `${industry.analyzed_members} / ${industry.total_members} 只` },
  ] : [];
  const context = row.uptrend_context;
  const weeklyFacts = weekly ? [
    { label: `稳涨区间（${weekly.weeks} 周）`, value: `${weekly.week_from} 至 ${weekly.week_to}` },
    ...(weekly.long_trend_shape
      ? [{ label: "长期走势", value: weekly.long_trend_shape === "up" ? "上升" : "震荡" }] : []),
    ...(weekly.long_trend_from && weekly.long_trend_weeks
      ? [{ label: `${weekly.long_trend_weeks} 周趋势区间`, value: `${weekly.long_trend_from} 至 ${weekly.week_to}` }] : []),
    { label: "上涨周数", value: `${weekly.rising_weeks} / ${weekly.weeks} 周` },
    { label: "日线支撑", value: `MA${weekly.support_period}` },
    ...(row.weekly_touch_date ? [{ label: "日线回踩日", value: row.weekly_touch_date }] : []),
    ...groupedFacts([
      ["长期周线涨幅", weekly.long_trend_return, formatMarketPercent],
      ["后半段周收盘中位价较前半段", weekly.long_trend_median_gain, formatMarketPercent],
      ["周 MA5 高于周 MA10", weekly.weekly_ma5_to_ma10, formatMarketPercent],
      ["周 MA10 高于周 MA20", weekly.weekly_ma10_to_ma20, formatMarketPercent],
      ["周线最大回撤", weekly.weekly_drawdown, precisePercent],
      ["周线上涨效率", weekly.weekly_efficiency, precisePercent],
      ["信号日滚动市盈率（TTM）", weekly.pe_ttm, (value) => `${preciseMultiple(value)} 倍`],
      ["日线收盘距支撑", weekly.close_to_support, formatMarketPercent],
      ["日线较 20 日高点回落", weekly.pullback, precisePercent],
    ]),
  ] : [];
  const reboundFacts = rebound ? [
    ...(row.rebound_low_date ? [{ label: "原低点日期", value: row.rebound_low_date }] : []),
    ...(row.rebound_date ? [{ label: "首次转强日期", value: row.rebound_date }] : []),
    ...groupedFacts([
      ["反弹前低点（按当日收盘价折算）", rebound.low_price, formatMarketNumber],
      ["首次转强收盘（按当日收盘价折算）", rebound.trigger_price, formatMarketNumber],
      ["转强前 60 日跌幅", rebound.previous_return, formatMarketPercent],
      ["收盘较原低点", rebound.recovery, formatMarketPercent],
      ["离低涨幅门槛", rebound.minimum_recovery, precisePercent],
      ["首次转强后续涨", rebound.followthrough_return, formatMarketPercent],
      ["确认所需续涨", rebound.minimum_followthrough, precisePercent],
      ["反弹失效价（按当日收盘价折算）", rebound.invalidation_price, formatMarketNumber],
      ["收盘相对 MA10", rebound.close_to_ma10, formatMarketPercent],
      ["收盘相对 MA20", rebound.close_to_ma20, formatMarketPercent],
    ]),
  ] : [];
  const boxFacts = box ? [
    ...(box.ma_confirmation ? [{ label: "通过的均线条件", value: boxConfirmationLabels[box.ma_confirmation] }] : []),
    ...groupedFacts([["收盘相对 MA20", box.close_to_ma20, formatMarketPercent]]),
    ...(row.box_from && row.box_to ? [{ label: "箱体观察期", value: `${row.box_from} 至 ${row.box_to}` }] : []),
    ...(row.breakout_date ? [{ label: "首次收在箱顶上方", value: row.breakout_date }] : []),
    ...groupedFacts([
      ["箱顶（按当日收盘价折算）", box.box_top_price, formatMarketNumber],
      ["箱底（按当日收盘价折算）", box.box_bottom_price, formatMarketNumber],
      ["箱体振幅", box.box_width, precisePercent],
      ["连续收在箱顶上方", box.age, (value: number) => `${value} 日`],
      ["箱顶独立触及", box.top_visits, (value: number) => `${value} 次`],
      ["箱底独立触及", box.bottom_visits, (value: number) => `${value} 次`],
      ["当日收盘高于原箱顶", box.current_clearance, formatMarketPercent],
      ["首次收盘高于箱顶", box.first_clearance, formatMarketPercent],
      ["突破缓冲门槛", box.minimum_clearance, precisePercent],
      ["达到缓冲门槛", box.clearance_day, (value: number) => `第 ${value} 日`],
      ["首次出箱成交量 / 此前 5 日均量", box.breakout_volume_ratio, multiple],
    ]),
  ] : [];
  const uptrendFacts = [
    ...(context?.low_date ? [{ label: "前 60 日低点日期", value: context.low_date }] : []),
    ...groupedFacts([
      ["较前 60 日低点", context?.gain_since_low, formatMarketPercent],
      ["观察窗口个股收益", uptrend ? row.move : null, formatMarketPercent],
      ["同期沪深 A 股等权收益", context?.benchmark_return, formatMarketPercent],
      ["同期超额收益", context?.excess_return, formatMarketExcess],
    ]),
  ];

  return <MarketBoardInfo label={label} title={`${row.name}的异动依据`} wide align="start"
    triggerLabel={`${box || rebound ? ruleLabel + " · " : ""}${label} · ${row.name}的判定依据`}
    triggerClassName="h-auto min-h-8 justify-start whitespace-normal px-1.5 py-1 text-left text-foreground hover:text-primary">
    <div className="grid gap-1">
      <span className="text-xs text-muted-foreground">
        {row.name} · {weekly ? `${weekly.weeks} 周涨幅` : rebound ? `转强第 ${rebound.age} 日`
          : early ? `启动第 ${row.window} 日${row.uptrend_started_on ? ` · ${row.uptrend_started_on} 上穿` : ""}`
          : volumeBaseline != null && tradeDate ? `${tradeDate} 收盘` : `${row.window} 日观察窗口`}
      </span>
      <InlineGroup><h3 className="font-semibold text-foreground">{label}</h3>
        {row.move != null ? <MarketBoardChange value={row.move} /> : null}
      </InlineGroup>
    </div>
    {volumeFacts.length ? <section className="grid gap-2 border-t border-border pt-2">
      <h4 className="text-xs font-semibold text-muted-foreground">成交量</h4>
      <FactGrid facts={volumeFacts} className="grid-cols-2 gap-x-4 gap-y-2" />
      {volumeBaseline != null ? <p className="text-xs text-muted-foreground">
        放量基准截至信号日前一交易日。核对时选中日 K 中信号日前一根，打开成交量说明查看 {volumeMA} 的精确值。
      </p> : null}
    </section> : null}
    {!uptrend && !box && !rebound && !weekly && description ? <p className="text-sm text-muted-foreground">{description}</p> : null}
    {cross && !box?.ma_confirmation ? <p className="text-sm font-medium">近 5 日{cross}，目前仍在对应均线上方。</p> : null}
    {boxFacts.length ? <section className="grid gap-2 border-t border-border pt-2">
      <h4 className="text-xs font-semibold text-muted-foreground">固定箱体与突破跟踪</h4>
      <FactGrid facts={boxFacts} className="grid-cols-2 gap-x-4 gap-y-2" />
    </section> : null}
    {reboundFacts.length ? <section className="grid gap-2 border-t border-border pt-2">
      <h4 className="text-xs font-semibold text-muted-foreground">原低点与反弹跟踪</h4>
      <FactGrid facts={reboundFacts} className="grid-cols-2 gap-x-4 gap-y-2" />
    </section> : null}
    {uptrendFacts.length ? <section className="grid gap-2 border-t border-border pt-2">
      <h4 className="text-xs font-semibold text-muted-foreground">前低与同期表现</h4>
      <FactGrid facts={uptrendFacts} className="grid-cols-2 gap-x-4 gap-y-2" />
    </section> : null}
    {weeklyFacts.length ? <section className="grid gap-2 border-t border-border pt-2">
      <h4 className="text-xs font-semibold text-muted-foreground">周线趋势与日线回踩</h4>
      <FactGrid facts={weeklyFacts} className="grid-cols-2 gap-x-4 gap-y-2" />
    </section> : null}
    {forecasts && !weekly ? <UptrendForecastEvidence forecasts={forecasts} breakout={Boolean(box)} rebound={Boolean(rebound)} /> : null}
    {[{ title: "行业放量", facts: industryFacts },
      ...groups.map(({ title, readings }) => ({ title, facts: groupedFacts(readings) })),
      { title: "板块成分广度", facts: breadth }]
      .filter(({ facts }) => facts.length > 0).map(({ title, facts }) => <section key={title} className="grid gap-2 border-t border-border pt-2">
        <h4 className="text-xs font-semibold text-muted-foreground">{title}</h4>
        <FactGrid facts={facts} className="grid-cols-2 gap-x-4 gap-y-2 sm:grid-cols-2" />
      </section>)}
    {(uptrend || box || rebound || weekly) && description ? <section className="grid gap-2 border-t border-border pt-2">
      <h4 className="text-xs font-semibold text-muted-foreground">判断规则</h4>
      <p className="text-sm text-muted-foreground">{description}</p>
    </section> : null}
  </MarketBoardInfo>;
}

export function anomalyStage(row: AnomalyRow) {
  if (row.weekly_pullback) return row.weekly_pullback.stage === "confirmed" ? "反弹确认" : "回踩观察";
  if (row.box_breakout) return boxBreakoutStage(row.box_breakout);
  if (row.rebound) return reboundStageLabel(row.rebound);
  if (row.uptrend_stage) return uptrendStages[row.uptrend_stage];
  return row.code === "early_steady_uptrend" ? "稳涨初期" : "命中";
}
