import { ContentLayout } from "@/components/ui/content-layout";
import { Info } from "lucide-react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { formatHistoryValue } from "@/features/metrics/metric-series";
import { cn } from "@/lib/utils";

import { formatMarketTurnover } from "./market-format";
import type { MarketIndicatorPlot } from "./market-indicator-plot";
import type { MarketVolumeForecast } from "./market-volume-forecast";
import {
  accStates, describeRegressionFit, formatTrendAcceleration, formatTrendQuality, formatTrendSlope, maStates, slopeStates,
} from "./market-trend-presentation";
import { finiteMarketValue, turnoverAverageTraces, type WealthMarketChartRow } from "./wealth-market-chart-data";
import type { MarketIndicatorPane, MarketTrendPlots } from "./wealth-market-trend-series";

const compactTurnover = new Intl.NumberFormat("zh-CN", { notation: "compact", maximumFractionDigits: 1 });
type Reading = { label: string; text: string; exactText?: string; color?: string; dashed?: boolean };
type IndicatorReadout = {
  title: string;
  unit?: string;
  readings: Reading[];
  details: string[];
  state?: string | null;
  missing?: string;
  context?: string;
  shortTitle?: string;
  inlineCurrent?: boolean;
};

function traceReadings(plots: MarketTrendPlots["ma"], row: WealthMarketChartRow, format: (value: number) => string) {
  return plots.map(({ label, color, value }) => {
    const number = value(row);
    return { label, color, text: finiteMarketValue(number) ? format(number) : "—" };
  });
}

function IndicatorValues({ label, readings }: { label: string; readings: Reading[] }) {
  return (
    <dl aria-label={label} className="flex flex-wrap items-baseline gap-x-2.5 gap-y-0.5">
      {readings.map((reading) => (
        <div key={reading.label} className="inline-flex min-w-0 items-baseline gap-1">
          <dt className="min-w-0 break-words text-muted-foreground">
            {reading.color ? <span aria-hidden="true" className={cn("mr-1 inline-block w-2 align-middle",
              reading.dashed ? "border-t border-dashed" : "h-0.5")}
              style={reading.dashed ? { borderColor: reading.color } : { backgroundColor: reading.color }} /> : null}
            {reading.label}
          </dt>
          <dd className="shrink-0 whitespace-nowrap font-medium text-foreground">{reading.text}</dd>
        </div>
      ))}
    </dl>
  );
}

export function MarketTrendReadout({ row, plots, formatPrice }: {
  row: WealthMarketChartRow;
  plots: MarketTrendPlots;
  formatPrice: (value: number) => string;
}) {
  if (!plots.ma.length) return null;
  const state = !row.trend?.ma_patterns && row.trend?.ma_alignment && maStates[row.trend.ma_alignment];
  return (
    <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-0.5 px-2 py-1 text-xs sm:px-3 tabular-nums">
      <span className="text-muted-foreground">均线</span>
      <IndicatorValues label="均线" readings={traceReadings(plots.ma, row, formatPrice)} />
      {state ? <span className="text-muted-foreground">{state}</span> : null}
      {!row.trend?.ma_patterns && row.trend?.ma_repair ? <span className="text-muted-foreground">短期修复</span> : null}
    </div>
  );
}

function paneReadout(
  pane: MarketIndicatorPane, row: WealthMarketChartRow, plots: MarketTrendPlots, daily: boolean,
  volumeUnit?: "股" | "份", amountUnit?: "元" | "原币", minute?: boolean,
): IndicatorReadout {
  const window = daily ? "交易日" : "期 K 线";
  const missing = `部分数值缺失时显示「—」，请查看有效${daily ? "日线" : "K 线"}是否满足对应窗口。`;
  switch (pane) {
    case "volume":
    case "amount": {
      const title = pane === "volume" ? "成交量" : "成交额";
      const unit = pane === "volume" ? volumeUnit : amountUnit;
      const value = row[pane];
      const current = finiteMarketValue(value) && value >= 0 ? value : null;
      return {
        title, unit, inlineCurrent: true,
        readings: [{ label: title, text: current === null ? "—" : compactTurnover.format(current) },
          ...turnoverAverageTraces.map(({ window, color }) => {
            const average = row.turnover_averages?.[pane][window];
            return { label: `MA${window}`, color: `hsl(var(${color}))`,
              text: finiteMarketValue(average) ? compactTurnover.format(average) : "—",
              exactText: finiteMarketValue(average) ? formatMarketTurnover(average) : undefined };
          })],
        state: current === null ? `所选周期暂无${title}` : `${title} ${formatMarketTurnover(current)}${unit ?? ""}`,
        details: [
          `每根柱表示该周期的${title}。收盘高于开盘为上涨色，低于开盘为下跌色。`,
          `MA5、MA10、MA20 分别是含当前在内的最近 5、10、20 根${minute ? "分钟 K 线" : "当前周期 K 线"}的${title}算术平均。明确记录的零成交计入平均。`,
          ...(pane === "volume" && daily && volumeUnit === "股"
            ? ["核对盘后放量信号时，请查看信号日前一交易日的成交量 MA20。第 47 版及更早的历史信号使用 MA5。"] : []),
        ],
        missing: "有效数据不足或窗口内有缺值时，对应均线显示「—」。",
      };
    }
    case "slopes":
      return {
        title: "回归斜率", unit: daily ? "%／日" : "%／期", readings: traceReadings(plots.slopes, row, formatTrendSlope),
        state: row.trend?.slope_regime && slopeStates[row.trend.slope_regime],
        details: [`Slope 后的数字是回归所用的${window}数。对收盘价取对数后拟合趋势，正值表示拟合方向向上，负值表示向下。数值表示拟合的${daily ? "日均" : "每期"}变化幅度。`],
        missing,
      };
    case "acceleration":
      return {
        title: "趋势加速度", unit: "百分点",
        readings: traceReadings(plots.acceleration ? [plots.acceleration] : [], row, formatTrendAcceleration)
          .map(({ label, text }) => ({ label, text })),
        state: row.trend?.acceleration_regime && accStates[row.trend.acceleration_regime],
        details: ["ACC 用短窗口的回归斜率减去较长窗口的斜率。正值表示短期趋势相对更强，负值表示短期趋势相对更弱。结合较长窗口的方向，可区分加速上涨与下跌减速。"],
        missing,
      };
    case "quality": {
      const fit = plots.quality[0]?.value(row);
      return {
        title: "趋势质量", unit: "0–1", readings: traceReadings(plots.quality, row, formatTrendQuality),
        state: finiteMarketValue(fit) ? `线性拟合${describeRegressionFit(fit)}` : null,
        details: [
          "R² 衡量对数收盘价贴合趋势线的程度。上涨和下跌都可能有较高的 R²，可结合回归斜率判断方向。",
          "ER 比较净价格位移与累计波动路径。越接近 1，价格越趋于单向运行。窗口内价格无变化时显示空值。",
        ],
        missing,
      };
    }
  }
}

export function MarketIndicatorLegend({ pane, row, plots, volumeUnit, amountUnit, forecast, minuteLabel, compact = false, daily = true }: {
  pane: MarketIndicatorPane;
  row: WealthMarketChartRow;
  plots: MarketTrendPlots;
  volumeUnit?: "股" | "份";
  amountUnit?: "元" | "原币";
  forecast?: MarketVolumeForecast;
  minuteLabel?: string;
  compact?: boolean;
  daily?: boolean;
}) {
  const readout = paneReadout(pane, row, plots, daily, volumeUnit, amountUnit, Boolean(minuteLabel));
  const forecastReading = pane === "volume" && forecast
    ? {
      label: "预计收盘量", text: compactTurnover.format(forecast.estimated_close_volume),
      color: "hsl(var(--primary))", dashed: true,
    } : undefined;
  if (forecast && forecastReading) {
    readout.readings.splice(1, 0, forecastReading);
    const progress = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
    readout.details.push(
      `虚线表示预计收盘量。用当日累计成交量除以前 ${forecast.sampled_dates.length} 个交易日同一时点的平均成交进度，当前基准为 ${progress.format(forecast.expected_progress)}。`,
    );
  }
  const keyReading = readout.readings[pane === "slopes" ? 1 : 0];
  const compactLabel = pane === "slopes" && keyReading ? `${keyReading.label.replace("Slope", "")}${daily ? "日" : "期"}` : pane === "quality" ? "R²" : null;
  return <MarketPaneLegend id={pane} date={minuteLabel ?? row.trade_date} readout={readout} showAll={readout.inlineCurrent}
    compact={compact} daily={daily} compactValue={keyReading?.text} compactLabel={compactLabel}
    compactReadings={forecastReading ? [forecastReading] : undefined} />;
}

export function AddedMarketIndicatorLegend({ pane, date, minuteLabel, series, compact, daily }: {
  pane: NonNullable<MarketIndicatorPlot["pane"]>;
  date: string;
  minuteLabel?: string;
  series: { plot: MarketIndicatorPlot; value?: number; color: string }[];
  compact: boolean;
  daily: boolean;
}) {
  const extra = series.flatMap(({ plot }) => plot.supplementalReadings ?? []);
  const readings = [
    ...series.map(({ plot, value, color }) => ({ label: plot.label, text: formatHistoryValue(value, plot.unit), color })),
    ...extra.map(({ label, unit, values }) => ({ label, text: formatHistoryValue(values.get(date), unit) })),
  ];
  const details = [...new Set(series.map(({ plot }) => plot.description))];
  const usesPeriodEnd = series.some(({ plot }) => plot.chart === "points" || plot.chart === "step");
  if (!minuteLabel && (usesPeriodEnd || !daily)) details.push(daily
    ? "观测日期落在非交易日时，显示在下一根 K 线上。"
    : "副图显示该根 K 线所覆盖期间的最后一笔观测。按日计算的序列沿用日线口径。");
  const sampleCount = series.find(({ plot }) => plot.sampleCounts)?.plot.sampleCounts?.get(date);
  const compactReadings = minuteLabel ? [
    ...series.map(({ plot, value, color }) => ({ label: plot.shortLabel ?? plot.label, text: formatHistoryValue(value, plot.unit, true), color })),
    ...extra.map(({ shortLabel, unit, values }) => ({ label: shortLabel, text: formatHistoryValue(values.get(date), unit, true) })),
  ] : undefined;
  return <MarketPaneLegend id={pane.id} date={minuteLabel ?? date} compact={compact} daily={daily}
    showAll={Boolean(minuteLabel && readings.length > 1)} compactReadings={compactReadings}
    compactValue={compactReadings?.[0]?.text ?? readings[0]?.text}
    readout={{ title: pane.title, shortTitle: pane.shortTitle, unit: pane.unit, readings, details, context: series[0]?.plot.subjectName,
      state: sampleCount === undefined ? undefined : `同分钟有效历史样本 ${sampleCount} 个交易日`,
      missing: `${minuteLabel ? "所选分钟" : "所选日期"}缺少可用观测时显示「—」。` }} />;
}

function MarketPaneLegend({ id, date, readout, compact, daily, compactLabel, compactValue, compactReadings, showAll }: {
  id: string;
  date: string;
  readout: IndicatorReadout;
  compact: boolean;
  daily: boolean;
  compactLabel?: string | null;
  compactValue?: string;
  compactReadings?: Reading[];
  showAll?: boolean;
}) {
  const { title, shortTitle, unit, readings, details, state, missing, context, inlineCurrent } = readout;
  const paneReadings = inlineCurrent ? readings.slice(1) : readings;
  return (
    <div aria-label={context ? `${title} · ${context}` : title} role="group" data-market-indicator={id}
      className={cn("flex min-w-0 max-w-full items-center gap-x-2 rounded bg-card/95 px-1.5 py-0.5 text-xs leading-4 tabular-nums",
        compact ? "flex-nowrap" : "flex-wrap gap-y-0.5")}>
      <div className={cn("flex min-w-0 items-center gap-1", showAll && "shrink-0")}>
        <span className="truncate font-semibold text-foreground" title={title}>{compact ? shortTitle ?? title : title}</span>
        {unit && !inlineCurrent && (!compact || id === "acceleration" || context) ? <span className="shrink-0 text-muted-foreground">{unit}</span> : null}
        {context && !compact ? <span className="truncate text-muted-foreground" title={context}>{context}</span> : null}
        {inlineCurrent ? <span className="ml-0.5 shrink-0 font-medium">{readings[0].text}{readings[0].text !== "—" ? unit : null}</span> : null}
        <Popover>
          <PopoverTrigger asChild>
            <Button type="button" variant="ghost" size="icon" className="pointer-events-auto size-6 shrink-0 text-muted-foreground"
              aria-label={`查看${title}说明`}>
              <Info className="size-3.5" aria-hidden="true" />
            </Button>
          </PopoverTrigger>
          <PopoverContent align="start" sideOffset={5} aria-label={`${title}说明`}
            className="w-80 max-w-[calc(100vw-1.5rem)] p-3 text-xs">
            <ContentLayout layout="grid" spacing="tight">
              <InlineGroup align="baseline" justify="between">
                <div className="flex min-w-0 flex-wrap items-baseline gap-1.5">
                  <h3 className="break-words text-sm font-semibold">{title}</h3>
                  {unit ? <span className="text-muted-foreground">{unit}</span> : null}
                </div>
                <span className="tabular-nums text-muted-foreground">{date}</span>
              </InlineGroup>
              {context ? <p className="break-words text-muted-foreground">{context}</p> : null}
              {state ? <p className="font-medium">{state}</p> : null}
              <IndicatorValues label={`${title}${daily ? "当日" : "本期"}数值`}
                readings={paneReadings.map((reading) => ({ ...reading, text: reading.exactText ?? reading.text }))} />
              <ul className="grid gap-1.5 leading-relaxed text-muted-foreground">
                {details.map((detail) => <li key={detail}>{detail}</li>)}
              </ul>
              {missing && readings.some(({ text }) => text === "—") ? <p className="text-muted-foreground">{missing}</p> : null}
            </ContentLayout>
          </PopoverContent>
        </Popover>
      </div>
      {!showAll && (compact || (context && readings.length === 1)) ? (
        <span className="shrink-0 whitespace-nowrap text-muted-foreground">
          {compactLabel ? `${compactLabel} ` : null}<span className="font-medium text-foreground">{compactValue}</span>
        </span>
      ) : <IndicatorValues label={inlineCurrent ? `${title}均线` : title} readings={compact && compactReadings ? compactReadings : paneReadings} />}
    </div>
  );
}
