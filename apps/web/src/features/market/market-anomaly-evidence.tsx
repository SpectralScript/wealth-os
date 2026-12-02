import { FactGrid } from "@/components/ui/fact-grid";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { MarketBoardInfo } from "./market-board-controls";
import { MarketBoardChange } from "./market-board-table";
import { formatMarketPercent } from "./market-monitor-client";

export type AnomalyRow = OpenApiSchemas["MarketAnomalyRead"];
export type AnomalyRule = OpenApiSchemas["MarketAnomalyRuleRead"];
export type AnomalyProfile = AnomalyRule["profiles"][number];

export const anomalyPercent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const percent = anomalyPercent.format;

export function anomalyRuleDescription(rule: AnomalyRule | undefined, profile: AnomalyProfile | null) {
  return profile === "index" ? rule?.index_description ?? rule?.description : rule?.description;
}

export function anomalyEvidenceSummary(row: AnomalyRow, rule?: AnomalyRule) {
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

type Reading = readonly [label: string, value: number | null | undefined, format: (value: number) => string];
const decimal = (value: number) => value.toFixed(2);
const multiple = (value: number) => `${decimal(value)} 倍`;

function groupedFacts(readings: readonly Reading[]) {
  return readings.flatMap(([label, value, format]) => value == null ? [] : [{ label, value: format(value) }]);
}

export function MarketAnomalyEvidence({ row, rule }: { row: AnomalyRow; rule?: AnomalyRule }) {
  const label = rule?.label ?? row.code;
  const description = anomalyRuleDescription(rule, row.scope === "stock" ? "stock" : "index");
  const groups = [
    { title: "趋势与阈值", readings: [
      ["此前 60 日累计变动", row.baseline_move, formatMarketPercent],
      [row.fit != null ? "两侧较小实际价差" : "相对原区间边界偏离", row.distance, percent],
      ["拟合优度", row.fit, decimal],
      ["稳健波动倍数", row.volatility_multiple, multiple],
      ["历史日波动", row.daily_volatility, percent],
      ["近 10 日稳健波动", row.volatility_now, percent],
      ["独立 60 日稳健波动", row.volatility_reference, percent],
      ["绝对幅度门槛", row.absolute_threshold, percent],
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
  const breadth = groupedFacts([
    ["当日成分上涨", row.constituent_up, percent],
    ["当日成分下跌", row.constituent_down, percent],
  ]);
  if (row.constituent_sample != null && row.constituent_total != null) {
    breadth.push({ label: "有效成分", value: `${row.constituent_sample} / ${row.constituent_total} 只` });
  }

  return <MarketBoardInfo label={label} title={`${row.name}的异动依据`} wide align="start"
    triggerLabel={`${label} · ${row.name}的判定依据`}
    triggerClassName="h-auto min-h-8 justify-start whitespace-normal px-1.5 py-1 text-left text-foreground hover:text-primary">
    <div className="grid gap-1">
      <span className="text-xs text-muted-foreground">{row.name} · {row.window} 日观察窗口</span>
      <div className="flex flex-wrap items-center gap-2"><h3 className="font-semibold text-foreground">{label}</h3>
        {row.move != null ? <MarketBoardChange value={row.move} /> : null}
      </div>
    </div>
    {description ? <p className="text-sm text-muted-foreground">{description}</p> : null}
    {[...groups.map(({ title, readings }) => ({ title, facts: groupedFacts(readings) })), { title: "板块成分广度", facts: breadth }]
      .filter(({ facts }) => facts.length > 0).map(({ title, facts }) => <section key={title} className="grid gap-2 border-t border-border pt-2">
        <h4 className="text-xs font-semibold text-muted-foreground">{title}</h4>
        <FactGrid facts={facts} className="grid-cols-2 gap-x-4 gap-y-2 sm:grid-cols-2" />
      </section>)}
  </MarketBoardInfo>;
}
