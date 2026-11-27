import { finiteMarketValue, type WealthMarketChartRow } from "./wealth-market-chart-data";
import { accStates, formatTrendAcceleration, formatTrendQuality, formatTrendSlope, maStates, slopeStates } from "./market-trend-presentation";
import type { MarketTrendPlots } from "./wealth-market-trend-series";

export function MarketTrendReadout({ row, plots, formatPrice }: {
  row: WealthMarketChartRow;
  plots: MarketTrendPlots;
  formatPrice: (value: number) => string;
}) {
  const groups = [
    {
      name: "均线", plots: plots.ma, format: formatPrice,
      state: row.trend?.ma_alignment && maStates[row.trend.ma_alignment],
      note: row.trend?.ma_repair ? "短期修复" : null,
    },
    {
      name: "斜率（%／日）", plots: plots.slopes, format: formatTrendSlope,
      state: row.trend?.slope_regime && slopeStates[row.trend.slope_regime],
      note: null,
    },
    { name: "趋势质量（0–1）", plots: plots.quality, format: formatTrendQuality, state: null, note: null },
    {
      name: "加速度（百分点）", plots: plots.acceleration ? [plots.acceleration] : [], format: formatTrendAcceleration,
      state: row.trend?.acceleration_regime && accStates[row.trend.acceleration_regime],
      note: null,
    },
  ].filter((group) => group.plots.length > 0);
  if (!groups.length) return null;
  return <div className="grid gap-1 px-3 pb-1 pt-2">
    {groups.map((group) => (
      <div key={group.name} className="flex flex-wrap items-baseline gap-x-3 gap-y-1 text-xs tabular-nums">
        <span className="text-muted-foreground">{group.name}</span>
        <dl aria-label={group.name} className="flex flex-wrap gap-x-3 gap-y-1">
          {group.plots.map((series) => {
            const value = series.value(row);
            return <div key={series.label} className="flex items-center gap-1.5">
              <dt className="font-medium" style={{ color: series.color }}>{series.label}</dt>
              <dd>{finiteMarketValue(value) ? group.format(value) : "—"}</dd>
            </div>;
          })}
        </dl>
        {group.state ? <span className="rounded bg-muted px-1.5 py-0.5 font-medium">{group.state}</span> : null}
        {group.note ? <span className="rounded bg-muted px-1.5 py-0.5 font-medium">{group.note}</span> : null}
      </div>
    ))}
    {groups.some((group) => group.plots.some((series) => !finiteMarketValue(series.value(row)))) ? (
      <p className="text-xs text-muted-foreground">有效日线不足或趋势质量窗口内价格不变时，对应指标留空。</p>
    ) : null}
  </div>;
}
