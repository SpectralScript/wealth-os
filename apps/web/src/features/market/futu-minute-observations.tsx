"use client";

import { useQueries, useQueryClient, type UseQueryResult } from "@tanstack/react-query";
import { Check, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Button } from "@/components/ui/button";
import { CommandGroup, CommandItem } from "@/components/ui/command";
import { marketObservationTrigger, MetricSeriesPicker } from "@/features/metrics/metric-series-controls";
import { getJson } from "@/lib/api/core";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import type { MarketIndicatorPlot } from "./market-indicator-plot";
import type { MarketChartDates } from "./wealth-market-chart-data";

type Baseline = OpenApiSchemas["FutuMinuteVolumeBaselineRead"];
type Bar = OpenApiSchemas["FutuMinuteChartBarRead"];
type Kind = NonNullable<OpenApiSchemas["FutuMinuteAvailability"]["kind"]>;
export type TimedMinuteBar = [time: string, bar: Bar];
const choices = [
  ["comparison", "成交对比"], ["volume", "成交量"], ["amount", "成交额"], ["cumulativeVolume", "累计成交量"],
  ["cumulativeAmount", "累计成交额"], ["averagePrice", "日内成交均价"], ["amplitude", "分钟振幅"],
  ["relativeActivity", "5 分钟量能对照"], ["volumePrice", "分钟量价"],
] as const;
type SelectionKey = (typeof choices)[number][0];
export type MinuteObservationSelection = Record<SelectionKey, boolean>;
export const defaultMinuteObservations: MinuteObservationSelection = {
  volume: true, amount: true, comparison: true, cumulativeVolume: false,
  cumulativeAmount: false, averagePrice: false, amplitude: false, relativeActivity: false, volumePrice: true,
};

type ObservationControlProps = {
  selection: MinuteObservationSelection;
  onChange: (key: SelectionKey) => void;
  kind: Kind;
};

export function FutuMinuteObservationControl({ selection, onChange, kind }: ObservationControlProps) {
  return <MetricSeriesPicker observation label="分钟行情观察序列" triggerClassName={marketObservationTrigger}>
    <CommandGroup heading="显示在下方副图">
      {choices.filter(([key]) => key !== "volumePrice" && (kind !== "index" || key !== "averagePrice")).map(([key, label]) => (
        <CommandItem key={key} value={key} keywords={[label]} onSelect={() => onChange(key)}>
          <span>{label}</span>
          {selection[key] ? <><span className="sr-only">已显示</span><Check aria-hidden="true" className="ml-auto" /></> : null}
        </CommandItem>
      ))}
    </CommandGroup>
    <CommandGroup heading="显示在主图">
      <CommandItem value="volumePrice" keywords={["分钟量价", "量价关系"]} onSelect={() => onChange("volumePrice")}>
        <span>分钟量价</span>
        {selection.volumePrice ? <><span className="sr-only">已显示</span><Check aria-hidden="true" className="ml-auto" /></> : null}
      </CommandItem>
    </CommandGroup>
  </MetricSeriesPicker>;
}

export function minuteObservationSelection({ selection, onChange, kind }: ObservationControlProps) {
  const selected = choices.filter(([key]) => selection[key] && key !== "volume" && key !== "amount" && key !== "volumePrice" &&
    (kind !== "index" || key !== "averagePrice"));
  if (!selected.length) return null;
  return <InlineGroup role="group" aria-label="已添加序列">
    {selected.map(([key, label]) => <Button key={key} type="button" size="sm" variant="secondary"
      aria-label={`移除${label}`} onClick={() => onChange(key)}>
      <span className="text-xs opacity-80">副图</span><span>{label}</span><X aria-hidden="true" />
    </Button>)}
  </InlineGroup>;
}

function summarizeBaselines(results: UseQueryResult<Baseline>[]) {
  return {
    data: results.flatMap(({ data }) => data ? [data] : []),
    pending: results.some((result) => result.isPending),
    loadingHistory: results.some((result) => result.data?.loading_history),
    delayed: results.some((result) => result.isError || result.data?.delayed),
  };
}

export function useFutuMinuteObservations({ bars, selection, visibleDates, latestDate, latestReceivedAt, latestMarketOpen, symbol, kind, accessToken,
  userId, version, active }: {
  bars: readonly TimedMinuteBar[];
  selection: MinuteObservationSelection;
  visibleDates: MarketChartDates | null;
  latestDate?: string | null;
  latestReceivedAt?: string;
  latestMarketOpen?: boolean;
  symbol: string;
  kind: Kind;
  accessToken: string | null;
  userId?: string;
  version?: string;
  active: boolean;
}) {
  const client = useQueryClient();
  const lastReceipt = useRef<string | undefined>(undefined);
  const needsBaseline = selection.comparison || selection.volumePrice || selection.relativeActivity;
  const dates = useMemo(() => {
    if (!needsBaseline) return [];
    if (!visibleDates) return latestDate ? [latestDate] : [];
    return [...new Set(bars.filter(([time]) => time >= visibleDates.start && time <= visibleDates.end)
      .map(([, bar]) => bar.trade_date))];
  }, [bars, latestDate, needsBaseline, visibleDates]);
  const dateKey = dates.join(",");
  const [settledDates, setSettledDates] = useState("");
  useEffect(() => {
    const timer = window.setTimeout(() => setSettledDates(dateKey), 250);
    return () => window.clearTimeout(timer);
  }, [dateKey]);

  const comparison = useQueries({
    queries: active && accessToken && version && dateKey === settledDates ? dates.map((day) => ({
      queryKey: ["futu-minute-volume-baseline", userId, symbol, kind, version, day],
      queryFn: async ({ signal }: { signal: AbortSignal }) => {
        const query = new URLSearchParams({ kind, day });
        const data = await getJson<Baseline>(
          `/api/v1/market-monitor/futu/minute-volume-baseline/${encodeURIComponent(symbol)}?${query}`,
          accessToken, signal,
        );
        if (`${data.source_id}:${data.source_revision}` !== version) throw new Error("富途行情配置已更新。");
        return data;
      },
      staleTime: (query: { state: { data?: Baseline } }) => query.state.data?.delayed ? 90_000
        : query.state.data?.loading_history ? 5_000 : 86_400_000,
      refetchInterval: (query: { state: { data?: Baseline } }) => query.state.data?.delayed ? 90_000
        : query.state.data?.loading_history ? 8_000 : false,
      gcTime: 30 * 60_000,
      retry: false,
      refetchOnMount: day === latestDate ? "always" as const : false,
      refetchOnWindowFocus: false,
    })) : [],
    combine: summarizeBaselines,
  });
  const compareLatest = Boolean(latestDate && dates.includes(latestDate) && active && accessToken && version && dateKey === settledDates);
  useEffect(() => {
    const previous = lastReceipt.current;
    const signature = compareLatest && latestReceivedAt ? `${latestReceivedAt}:${latestMarketOpen}` : undefined;
    lastReceipt.current = signature;
    if (previous && signature && previous !== signature) {
      void client.invalidateQueries({
        queryKey: ["futu-minute-volume-baseline", userId, symbol, kind, version, latestDate], exact: true,
      }, { cancelRefetch: false });
    }
  }, [client, compareLatest, kind, latestDate, latestMarketOpen, latestReceivedAt, symbol, userId, version]);
  const volumePrice = useMemo(() => new Map(
    comparison.data.map((day) => [day.trade_date, day.intraday_volume_price]),
  ), [comparison.data]);
  const plots = useMemo(() => {
    const baselines = new Map(comparison.data.map((data) => [data.trade_date, new Map(data.points.map((point) => [point.minute, point]))]));
    const plots: MarketIndicatorPlot[] = [];
    if (selection.comparison || selection.cumulativeVolume) {
      const pane = { id: "futu-minute-cumulative-volume", title: selection.comparison ? "成交对比" : "累计成交量",
        aboveBuiltIns: selection.comparison,
        unit: kind === "stock" ? "股" : kind === "fund" ? "份" : "来源单位" };
      const aligned = bars.map(([time, bar]) => {
        const baseline = baselines.get(bar.trade_date);
        return { time, point: baseline?.get(bar.minute_of_day), loaded: baseline !== undefined };
      });
      const config = { subjectName: "", unit: "volume" as const, chart: "line" as const, pane, breakAtMinuteGaps: true };
      plots.push({
        ...config, id: "futu-minute-observed-volume", name: "当日累计成交量", label: "当日累计", shortLabel: "累计", lineStyle: "solid",
        points: bars.map(([time, bar]) => [time, bar.cumulative_volume]),
        description: "从各交易日开盘累加到所选分钟。盘中行情存在缺口时，累计值留空。",
      });
      if (selection.comparison) plots.push({
        ...config, id: "futu-minute-average-volume", name: "累计成交量 MA5", label: "累计量 MA5", shortLabel: "MA5", lineStyle: "dashed",
        points: aligned.map(({ time, point }) => [time, point?.average_cumulative_volume ?? null]),
        sampleCounts: new Map(aligned.filter(({ loaded }) => loaded).map(({ time, point }) => [time, point?.sample_count ?? 0])),
        description: "按市场当地时间对齐此前 5 个交易日，将各日从开盘到同一时刻的累计成交量求算术平均。五日均有有效值才显示 MA5，来源实报的零成交量计入。",
      }, {
        ...config, id: "futu-minute-previous-volume", name: "前一交易日累计成交量", label: "前一日累计", shortLabel: "前一日", lineStyle: "dashed",
        points: aligned.map(({ time, point }) => [time, point?.previous_cumulative_volume ?? null]),
        description: "前一交易日从开盘到同一当地时刻的累计成交量。该时刻缺失则留空。",
      });
      if (selection.comparison) {
        const changePane = { id: "futu-minute-volume-changes", title: "累计量变化", unit: "%", aboveBuiltIns: true };
        const changeConfig = { ...config, unit: "percent" as const, pane: changePane, zeroBaseline: true };
        plots.push({
          ...changeConfig, id: "futu-minute-ma5-change", name: "较 MA5 变化", label: "较 MA5 变化", shortLabel: "较 MA5", lineStyle: "solid",
          points: aligned.map(({ time, point }) => [time, point?.change_vs_ma5 ?? null]),
          sampleCounts: new Map(aligned.filter(({ loaded }) => loaded).map(({ time, point }) => [time, point?.percentile_sample_count ?? 0])),
          supplementalReadings: [{ label: "较 MA5 变化的近 20 日分位", shortLabel: "20日分位", unit: "percent",
            values: new Map(aligned.flatMap(({ time, point }) => {
              const rank = point?.ma5_change_percentile;
              return rank == null ? [] : [[time, rank] as const];
            })) }],
          description: "当日累计成交量除以同刻累计量 MA5 再减 1。分位对照此前 20 个交易日同刻的变化率，各日使用各自之前 5 个交易日的 MA5，并列取中位秩。完整 20 个有效样本才显示分位。",
        }, {
          ...changeConfig, id: "futu-minute-previous-change", name: "较前一日变化", label: "较前一日变化", shortLabel: "较前一日", lineStyle: "dashed",
          points: aligned.map(({ time, point }) => [time, point?.change_vs_previous ?? null]),
          description: "当日累计成交量除以前一交易日同刻累计量再减 1。基准为零或缺失时留空。",
        });
      }
    }
    if (selection.relativeActivity) {
      const pane = { id: "futu-minute-relative-activity", title: "5 分钟量能对照", unit: "倍" };
      const common = { subjectName: "", unit: "number" as const, unitLabel: "倍", chart: "line" as const, pane, breakAtMinuteGaps: true };
      const aligned = bars.map(([time, bar]) => [time, volumePrice.get(bar.trade_date)?.[bar.minute_of_day]] as const);
      plots.push({
        ...common, id: "futu-minute-relative-volume-5", name: "同刻 MA5 量比", label: "同刻 MA5 量比", shortLabel: "同刻 MA5",
        points: aligned.map(([time, point]) => [time, point?.relative_volume_5 ?? null]),
        sampleCounts: new Map(aligned.flatMap(([time, point]) => point ? [[time, point.samples_5]] : [])),
        supplementalReadings: [{ label: "同刻 5 分钟成交量历史分位", shortLabel: "量分位", unit: "percent",
          values: new Map(aligned.flatMap(([time, point]) =>
            point?.volume_percentile_5 == null ? [] : [[time, point.volume_percentile_5]])) },
        { label: "5 分钟价格推进效率", shortLabel: "推进效率", unit: "percent",
          values: new Map(aligned.flatMap(([time, point]) =>
            point?.microstructure?.efficiency == null ? [] : [[time, point.microstructure.efficiency]])) }],
        description: "连续 5 分钟成交量除以前 5 个交易日同刻同窗口的算术均值。五日有效才显示 MA5 量比，历史成交量分位采用此前 20 个交易日的同刻样本。",
      }, {
        ...common, id: "futu-minute-relative-local-volume-5", name: "当天近邻量比", label: "当天近邻量比", shortLabel: "近邻量比", lineStyle: "dashed",
        points: aligned.map(([time, point]) => [time, point?.local_comparison?.relative_volume_5 ?? null]),
        supplementalReadings: [{ label: "当天近邻 5 分钟额比", shortLabel: "近邻额比", unit: "number",
          values: new Map(aligned.flatMap(([time, point]) => point?.local_comparison?.relative_amount_5 == null
            ? [] : [[time, point.local_comparison.relative_amount_5]])) }],
        description: "当前连续 5 分钟成交量除以前三个彼此不重叠的连续 5 分钟窗口成交量中位数。只使用当天同一连续交易时段。",
      }, {
        ...common, id: "futu-minute-relative-amount-5", name: "同刻 MA5 额比", label: "同刻 MA5 额比", shortLabel: "同刻额比", lineStyle: "dashed",
        points: aligned.map(([time, point]) => [time, point?.relative_amount_5 ?? null]),
        description: "连续 5 分钟原币成交额除以前 5 个交易日同刻同窗口的算术均值，五日有效才显示。",
      });
    }
    if (selection.cumulativeAmount) {
      const pane = { id: "futu-minute-cumulative-amount", title: "累计成交额", unit: "原币" };
      plots.push({
        id: pane.id, name: pane.title, label: pane.title, subjectName: "",
        unit: "money", unitLabel: "原币", chart: "line", pane, lineStyle: "solid", breakAtMinuteGaps: true,
        points: bars.map(([time, bar]) => [time, bar.cumulative_amount ?? null]),
        description: "从各交易日开盘累加到所选分钟，使用原报价币种。盘中行情存在缺口时，累计值留空。",
      });
    }
    if (selection.averagePrice && kind !== "index") {
      const pane = { id: "futu-minute-vwap", title: "日内成交均价", unit: "原币" };
      plots.push({
        id: pane.id, name: pane.title, label: pane.title, subjectName: "", unit: "price", unitLabel: "原币",
        chart: "line", pane, breakAtMinuteGaps: true,
        points: bars.map(([time, bar]) => [time, bar.traded_average_price]),
        description: "所选时刻的当日累计成交额除以累计成交量。使用原始成交价格口径，累计量为零或缺失时留空。",
      });
    }
    if (selection.amplitude) {
      const pane = { id: "futu-minute-amplitude", title: "分钟振幅", unit: "%" };
      plots.push({
        id: pane.id, name: pane.title, label: pane.title, subjectName: "", unit: "percent",
        chart: "bar", pane,
        points: bars.map(([time, bar]) => [time, bar.amplitude]),
        description: "当前分钟的最高价减最低价，再除以该分钟开盘价。沿用主图的复权口径。",
      });
    }

    return plots;
  }, [bars, comparison.data, kind, selection, volumePrice]);

  let status: string | null = null;
  if (needsBaseline && dates.length) {
    if (dateKey !== settledDates || comparison.pending) status = "正在读取同刻成交样本…";
    else if (comparison.delayed) status = "部分历史成交样本暂不可用。";
    else if (comparison.loadingHistory) status = "正在分批补齐同刻分钟历史…";
    else if (selection.comparison && comparison.data.length && comparison.data.every(({ points }) =>
      !points.some(({ average_cumulative_volume }) => average_cumulative_volume != null))) status = "同分钟累计成交量不足 5 个有效交易日，MA5 留空。";
  }
  return { plots, status, volumePrice };
}
