"use client";

import { useQuery } from "@tanstack/react-query";
import type { SeriesMarker, Time } from "lightweight-charts";
import { useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useSession } from "@/features/auth/session-context";
import { getJson } from "@/lib/api/core";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { MarketAnalysisRow } from "./market-analysis-row";
import { marketChartTime, type WealthMarketChartRow } from "./wealth-market-chart-data";

type Point = OpenApiSchemas["MinuteVolumePricePointRead"];
type Signal = OpenApiSchemas["MinuteVolumePriceSignalRead"];
type Rules = OpenApiSchemas["MinuteVolumePriceRulesRead"];
const ratio = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const signed = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 3, signDisplay: "exceptZero" });
const rawPrice = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 6 });
const phases = { opening: "开盘时段", continuous: "连续交易", closing: "收盘时段" };
const volumes = { active: "成交活跃", normal: "量能常态", quiet: "成交清淡" };
const directions = { up: "显著上行", flat: "常态波动", down: "显著下行" };
const states = { watching: "待确认", confirmed: "已确认", failed: "已失效", expired: "未确认", interrupted: "走势中断" };
const markerLabels = {
  range_breakout: "突破", range_breakdown: "破位", failed_breakdown: "回收",
  failed_breakout: "回落", vwap_reclaim: "收复均价", vwap_loss: "跌破均价",
  breakout_retest: "回踩守稳", breakdown_retest: "反抽受阻",
};
const participation = { pulse: "单分钟放量脉冲", persistent: "多分钟放量", mixed: "放量分布混合" };
const pricePaths = { directional: "方向推进", choppy: "放量反复" };
const vwapLocations = { above: "连续在均价上方", below: "连续在均价下方", near_or_crossing: "均价附近或来回穿越" };

function structureLabel(point: Point | undefined) {
  const structure = point?.microstructure;
  if (!structure) return null;
  const { participation: mode, price_path: path, vwap_location: location } = structure;
  const observed = [mode && mode !== "mixed" && participation[mode], path && pricePaths[path]].filter(Boolean);
  return observed.join(" · ") || (location && location !== "near_or_crossing" ? vwapLocations[location] : null);
}

const alignments = { both_active: "双基准放量", both_quiet: "双基准缩量", opposed: "量能基准分歧" };
const nearVolume = { active: "近邻放量", quiet: "近邻缩量", normal: "近邻量能常态" };

function comparisonLabel(point: Point | undefined) {
  const comparison = point?.local_comparison;
  if (comparison?.agreement) return alignments[comparison.agreement];
  if (comparison?.volume_state) return nearVolume[comparison.volume_state];
  return "双时间基准";
}

function ratioText(value: number | null | undefined) {
  return value == null ? "—" : `${ratio.format(value)}×`;
}

function ComparisonSide({ title, state, data }: {
  title: string;
  state?: string;
  data?: { relative_volume_1?: number | null; relative_volume_5?: number | null; relative_amount_5?: number | null;
    typical_return_5?: number | null; direction?: Point["direction"] } | null;
}) {
  return <section aria-label={title} className="grid min-w-0 gap-1">
    <p className="font-medium">{title}</p>
    <dl className="grid grid-cols-[auto_1fr] gap-x-2 gap-y-0.5 tabular-nums">
      <dt className="text-muted-foreground">1 分钟量比</dt><dd>{ratioText(data?.relative_volume_1)}</dd>
      <dt className="text-muted-foreground">5 分钟量比</dt><dd>{ratioText(data?.relative_volume_5)}</dd>
      <dt className="text-muted-foreground">5 分钟额比</dt><dd>{ratioText(data?.relative_amount_5)}</dd>
      <dt className="text-muted-foreground">量能</dt><dd>{state ?? "—"}</dd>
      <dt className="text-muted-foreground">价格</dt><dd>{data?.direction ? directions[data.direction] : "—"}</dd>
      <dt className="text-muted-foreground">常态幅度</dt>
      <dd>{data?.typical_return_5 == null ? "—" : percent.format(data.typical_return_5)}</dd>
    </dl>
  </section>;
}

function activity(point: Point | undefined) {
  if (!point) return "待取得分钟量价";
  if (!point.complete) return "本分钟形成中";
  const labels = [point.volume_state && volumes[point.volume_state], point.direction && directions[point.direction]].filter(Boolean);
  return labels.join(" · ") || "5 分钟证据不足";
}

export function minuteVolumePriceLabels(point: Point | undefined) {
  if (!point) return [];
  const structure = structureLabel(point);
  return [activity(point), comparisonLabel(point), ...(structure ? [structure] : []), ...point.signals.map((signal) => `${signal.label}${states[signal.status]}`)];
}

function Evidence({ point, compact = false }: { point?: Point; compact?: boolean }) {
  const value = (raw: number | null | undefined, formatter = ratio, suffix = "") => raw == null ? "—" : formatter.format(raw) + suffix;
  const structure = point?.microstructure;
  const readings = [
    ["1 分钟量比", value(point?.relative_volume_1, ratio, "×")],
    ["5 分钟量比", value(point?.relative_volume_5, ratio, "×")],
    ["5 分钟量分位", value(point?.volume_percentile_5, percent)],
    ["5 分钟额比", value(point?.relative_amount_5, ratio, "×")],
    ["5 分钟涨跌", value(point?.return_5, signed)],
    ["偏离日内均价", value(point?.vwap_deviation, signed)],
    ...(compact ? [] : [
      ["常态 5 分钟幅度", value(point?.typical_return_5, signed)],
      ["同刻 MA5 样本", point ? `1 分钟 ${point.samples_1}/5 日 · 5 分钟 ${point.samples_5}/5 日` : "—"],
      ["量分位样本", point ? `${point.volume_percentile_samples_5}/20 日` : "—"],
      ["日内均价（原价）", value(point?.vwap, rawPrice)],
      ...(structure ? [
        ["放量分钟数", structure.elevated_minutes == null ? "—" : `${structure.elevated_minutes} / 5`],
        ["峰值量占比", value(structure.peak_volume_share, percent)],
        ["价格推进效率", value(structure.efficiency, percent)],
        ["近三分钟均价位置", structure.vwap_location ? vwapLocations[structure.vwap_location] : "—"],
      ] : []),
      ["前 15 分钟区间（原价）", point?.range_low != null && point.range_high != null
        ? `${rawPrice.format(point.range_low)} 至 ${rawPrice.format(point.range_high)}` : "—"],
    ]),
  ];
  return <dl aria-label="所选分钟量价证据" className={compact
    ? "flex items-baseline gap-2 tabular-nums" : "grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 tabular-nums"}>
    {(compact ? [
      ["同刻 MA5 量比", ratioText(point?.relative_volume_5)],
      ["近邻量比", ratioText(point?.local_comparison?.relative_volume_5)],
      readings[4],
    ] : readings).map(([label, text]) =>
      <div key={label} className={compact ? "inline-flex gap-1" : "contents"}>
        <dt className="text-muted-foreground">{label}</dt><dd className="font-medium">{text}</dd>
      </div>)}
  </dl>;
}

function RuleBubble({ label, tone, onOpen, children }: {
  label: string; tone: "secondary" | "outline" | "ghost"; onOpen: (open: boolean) => void; children: ReactNode;
}) {
  return <Popover onOpenChange={onOpen}>
    <PopoverTrigger asChild><Button variant={tone} size="sm" className="h-6 shrink-0 rounded-full px-2 text-xs">
      {label}
    </Button></PopoverTrigger>
    <PopoverContent aria-label={label} align="start" collisionPadding={12}
      className="grid max-h-[var(--radix-popover-content-available-height)] w-96 max-w-[calc(100vw-1.5rem)] gap-2 overflow-y-auto p-3 text-xs leading-relaxed">
      {children}
    </PopoverContent>
  </Popover>;
}

function SignalEvidence({ signal, timeZone }: { signal: Signal; timeZone: string }) {
  const format = new Intl.DateTimeFormat("zh-CN", { timeZone, hour: "2-digit", minute: "2-digit" });
  return <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 tabular-nums">
    {signal.parent_observed_at && signal.parent_confirmed_at ? <>
      <dt className="text-muted-foreground">原事件触发</dt><dd>{format.format(new Date(signal.parent_observed_at))}</dd>
      <dt className="text-muted-foreground">原事件确认</dt><dd>{format.format(new Date(signal.parent_confirmed_at))}</dd>
    </> : null}
    <dt className="text-muted-foreground">触发分钟</dt><dd>{format.format(new Date(signal.observed_at))}</dd>
    {signal.resolved_at ? <>
      <dt className="text-muted-foreground">{states[signal.status]}分钟</dt><dd>{format.format(new Date(signal.resolved_at))}</dd>
    </> : null}
    <dt className="text-muted-foreground">确认价（原价）</dt><dd>{rawPrice.format(signal.confirmation_price)}</dd>
    <dt className="text-muted-foreground">失效价（原价）</dt><dd>{rawPrice.format(signal.invalidation_price)}</dd>
    {signal.origin_local_volume_ratio_5 != null ? <>
      <dt className="text-muted-foreground">触发时近邻量比</dt><dd>{ratioText(signal.origin_local_volume_ratio_5)}</dd>
    </> : null}
    {signal.observed_volume_ratio != null ? <>
      <dt className="text-muted-foreground">触发分钟量比</dt><dd>{ratio.format(signal.observed_volume_ratio)}×</dd>
    </> : null}
    {signal.confirmed_volume_ratio != null ? <>
      <dt className="text-muted-foreground">{signal.pulse_confirmation ? "连续确认最高量比" : "确认分钟量比"}</dt>
      <dd>{ratio.format(signal.confirmed_volume_ratio)}×</dd>
    </> : null}
  </dl>;
}

export function MarketIntradayVolumePrice({ point, timeZone }: { point?: Point; timeZone: string }) {
  const { accessToken, user } = useSession();
  const [requested, setRequested] = useState(false);
  const query = useQuery({
    queryKey: ["futu-minute-volume-price-rules", user?.id],
    queryFn: ({ signal }) => getJson<Rules>("/api/v1/market-monitor/futu/minute-volume-price-rules", accessToken, signal),
    enabled: requested && Boolean(accessToken),
    staleTime: 30 * 60_000,
    retry: false,
  });
  const rules = query.data;
  const structure = structureLabel(point);
  const near = point?.local_comparison;
  const onOpen = (open: boolean) => { if (open) setRequested(true); };
  const ruleStatus = query.isError ? <Button size="sm" variant="outline" className="w-fit"
    onClick={() => void query.refetch()}>重新读取规则</Button> : <p role="status">正在读取分钟量价规则…</p>;

  return <MarketAnalysisRow label="分钟量价">
    {point?.signals.map((signal) => {
      const definition = rules?.signals.find(({ code }) => code === signal.code);
      return <RuleBubble key={signal.code + signal.observed_at}
        label={`${signal.label} · ${states[signal.status]}`} tone={signal.status === "confirmed" ? "secondary" : "outline"} onOpen={onOpen}>
        <SignalEvidence signal={signal} timeZone={timeZone} />
        {rules ? <>
          <p>{definition?.rule}</p>
          <p>{definition?.confirmation ? rules.retest : rules.confirmation}</p>
        </> : ruleStatus}
      </RuleBubble>;
    })}
    {structure ? <RuleBubble label={structure} tone="outline" onOpen={onOpen}>
      <Evidence point={point} />
      {rules ? <p>{rules.microstructure}</p> : ruleStatus}
    </RuleBubble> : null}
    <RuleBubble label={activity(point)} tone={point?.complete ? "secondary" : "outline"} onOpen={onOpen}>
      {point ? <p className="font-medium">{phases[point.phase]}</p> : null}
      <Evidence point={point} />
      {rules ? <p>{rules.classification}</p> : ruleStatus}
    </RuleBubble>
    <RuleBubble label={comparisonLabel(point)} tone={near?.agreement === "opposed" ? "outline" : "secondary"} onOpen={onOpen}>
      <div className="grid grid-cols-2 gap-x-3">
        <ComparisonSide title="当天近邻" state={near?.volume_state ? nearVolume[near.volume_state] : undefined} data={near} />
        <ComparisonSide title="历史同刻 MA5" state={point?.volume_state ? volumes[point.volume_state] : undefined} data={point} />
      </div>
      <p className="text-muted-foreground">5 分钟 MA5 样本 {point?.samples_5 ?? 0}/5 日 · 历史量分位样本 {point?.volume_percentile_samples_5 ?? 0}/20 日</p>
      {rules ? <><p>{rules.local_basis}</p><p>{rules.basis}</p><p>{rules.dual_basis}</p></> : ruleStatus}
    </RuleBubble>
    <Evidence point={point} compact />
    <RuleBubble label="分钟量价规则" tone="ghost" onOpen={onOpen}>
      {rules ? <>
        <p>{rules.basis}</p><p>{rules.local_basis}</p><p>{rules.dual_basis}</p>
        <p>{rules.classification}</p><p>{rules.microstructure}</p>
        <p>{rules.vwap}</p><p>{rules.confirmation}</p><p>{rules.retest}</p>
        <dl className="grid gap-1.5 border-t pt-2">
          {rules.signals.map(({ code, label, rule }) => <div key={code}>
            <dt className="font-medium">{label}</dt><dd>{rule}</dd>
          </div>)}
        </dl>
      </> : ruleStatus}
    </RuleBubble>
  </MarketAnalysisRow>;
}

export function minuteVolumePriceMarkers(rows: readonly WealthMarketChartRow[], rise: string, fall: string): SeriesMarker<Time>[] {
  const markers: SeriesMarker<Time>[] = [];
  for (const row of rows) {
    const time = marketChartTime(row.trade_date);
    const sides = new Set<Signal["direction"]>();
    for (const signal of row.intraday_volume_price?.signals ?? []) {
      if (signal.status !== "confirmed" || Date.parse(signal.resolved_at ?? "") !== Date.parse(row.trade_date) ||
        sides.has(signal.direction)) continue;
      sides.add(signal.direction);
      const rising = signal.direction === "up";
      const retest = Boolean(signal.parent_observed_at);
      markers.push({ time, position: rising ? "belowBar" : "aboveBar", shape: retest ? "circle" : rising ? "arrowUp" : "arrowDown",
        color: rising ? rise : fall, size: 0.85, text: markerLabels[signal.code] });
    }
  }
  return markers;
}
