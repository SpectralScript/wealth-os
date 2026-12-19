"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import type { SeriesMarker, Time } from "lightweight-charts";
import { useState, type ReactNode } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { LoadingState } from "@/components/ui/feedback-state";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { useSession } from "@/features/auth/session-context";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { MarketAnalysisRow } from "./market-analysis-row";
import type { MarketIndicatorPlot } from "./market-indicator-plot";
import { formatMarketPercent, readPriceStructureRules } from "./market-monitor-client";
import type { WealthMarketChartRow } from "./wealth-market-chart-data";

type Structure = OpenApiSchemas["PriceStructurePointRead"];
type PriceRule = OpenApiSchemas["PriceStructureRuleRead"];
type LevelEvent = OpenApiSchemas["PriceLevelEventRead"];
export type MidpointSource = "large" | "selected";
export type MidpointBasis = "body" | "full_range";
export type KeyPriceLine = {
  labels: string[];
  price: number;
  originOn: string;
  value: string;
  tone: "support" | "resistance" | "midpoint" | "event" | "swing";
};

const levelFields = [
  ["support", "支撑", "support"], ["resistance", "压力", "resistance"],
  ["previous_high", "前高", "swing_high"], ["previous_low", "前低", "swing_low"],
] as const;
const eventLabels: Record<LevelEvent["code"], string> = {
  breakout: "压力突破", breakdown: "支撑破位", retest: "突破回踩", throwback: "破位反抽",
};

export function chartMidpoint(structure: Structure | null | undefined, source: MidpointSource) {
  return source === "large" ? structure?.bullish_midpoint : structure?.midpoint;
}

export function keyPriceLines(
  structure: Structure | null | undefined, source: MidpointSource, basis: MidpointBasis, digits: number,
): KeyPriceLine[] {
  if (!structure) return [];
  const candidates: (Pick<KeyPriceLine, "price" | "originOn" | "tone"> & { label: string })[] = structure.events.map(({ code, level }) => ({
    label: eventLabels[code], price: level.price, originOn: level.origin_on, tone: "event",
  }));
  const midpoint = chartMidpoint(structure, source);
  if (midpoint) candidates.push({
    label: basis === "body" ? "实体半分位" : "全幅半分位", price: midpoint[basis], originOn: midpoint.origin_on, tone: "midpoint",
  });
  for (const [field, label] of levelFields) {
    const level = structure[field];
    if (level) candidates.push({
      label, price: level.price, originOn: level.origin_on, tone: field === "support" || field === "resistance" ? field : "swing",
    });
  }
  const unique = new Map<number, KeyPriceLine>();
  for (const { label, ...line } of candidates) {
    const existing = unique.get(line.price);
    if (existing) {
      existing.labels.push(label);
      if (line.originOn < existing.originOn) existing.originOn = line.originOn;
    } else unique.set(line.price, { ...line, labels: [label], value: "" });
  }
  const lines = [...unique.values()];
  return lines.map((line) => {
    let precision = digits;
    while (precision < 10 && lines.some(({ price }) => price !== line.price &&
      price.toFixed(precision) === line.price.toFixed(precision))) precision++;
    return { ...line, value: line.price.toFixed(precision) };
  });
}

function levelPriceSource(kind: LevelEvent["level"]["kind"]) {
  return kind === "swing_high" ? "摆动高点的最高价" : "摆动低点的最低价";
}

export function priceBiasPlot(rows: readonly WealthMarketChartRow[], window: number): MarketIndicatorPlot | null {
  const label = `乖离率 MA${window}`;
  const points = rows.map(({ trade_date, price_structure }): [string, number | null] =>
    [trade_date, price_structure?.bias[window] ?? null],
  );
  if (!points.some(([, value]) => value !== null)) return null;
  return {
    id: `price-bias-${window}`, name: label, label: "偏离", unit: "percent", chart: "line",
    subjectName: "", pane: { id: "price-bias", title: label, unit: "%" }, points, zeroBaseline: true,
    description: "收盘价相对所选简单均线的偏离。零轴对应收盘价等于均线，使用当前 K 线周期与复权口径。",
  };
}

export function priceEventMarkers(
  rows: readonly WealthMarketChartRow[], rise: string, fall: string,
): SeriesMarker<Time>[] {
  return rows.flatMap(({ trade_date, price_structure }) => (price_structure?.events ?? [])
    .filter(({ status }) => status === "confirmed")
    .map(({ code }): SeriesMarker<Time> => {
      const up = code === "breakout" || code === "retest";
      return {
        time: trade_date, color: up ? rise : fall, position: up ? "belowBar" : "aboveBar",
        shape: code === "breakout" ? "arrowUp" : code === "breakdown" ? "arrowDown" : "circle",
        text: eventLabels[code], size: 1,
      };
    }));
}

function StructureBubble({ code, title, text, definition, onOpen, fallback, children }: {
  code: string;
  title: string;
  text: ReactNode;
  definition?: PriceRule;
  onOpen: (open: boolean) => void;
  fallback: ReactNode;
  children?: ReactNode;
}) {
  return <Popover onOpenChange={onOpen}>
    <PopoverTrigger asChild>
      <Button type="button" variant="outline" size="sm" data-price-structure={code}
        className="h-6 gap-1 rounded-full px-2.5 text-xs font-normal">{text}</Button>
    </PopoverTrigger>
    <PopoverContent aria-label={title} align="start" sideOffset={6} collisionPadding={12}
      className="grid max-h-[var(--radix-popover-content-available-height)] w-80 max-w-[calc(100vw-2rem)] gap-2.5 overflow-y-auto p-3 text-sm">
      <p className="font-semibold">{title}</p>
      {children}
      {definition ? <dl className="grid gap-1 border-t pt-2">
        <dt className="font-medium">量化规则</dt><dd>{definition.rule}</dd>
      </dl> : fallback}
    </PopoverContent>
  </Popover>;
}

export function MarketPriceStructure({
  row, formatPrice, source, basis, onSource, onBasis, lines, onLines, windows, biasWindow, onBiasWindow,
  biasVisible, onBiasVisible, biasAvailable,
}: {
  row: WealthMarketChartRow;
  formatPrice: (value: number) => string;
  source: MidpointSource;
  basis: MidpointBasis;
  onSource: (value: MidpointSource) => void;
  onBasis: (value: MidpointBasis) => void;
  lines: boolean;
  onLines: (value: boolean) => void;
  windows: readonly number[];
  biasWindow: number | undefined;
  onBiasWindow: (value: number) => void;
  biasVisible: boolean;
  onBiasVisible: (value: boolean) => void;
  biasAvailable: boolean;
}) {
  const { accessToken, user } = useSession();
  const [requested, setRequested] = useState(false);
  const rules = useQuery({
    queryKey: ["market-price-structure-rules", "v3", user?.id],
    queryFn: ({ signal }) => readPriceStructureRules(accessToken!, signal),
    enabled: requested && Boolean(accessToken),
    staleTime: 30 * 60_000,
    retry: false,
  });
  const structure = row.price_structure;
  const midpoint = chartMidpoint(structure, source);
  const bias = biasWindow === undefined ? null : structure?.bias[biasWindow];
  const load = (open: boolean) => { if (open) setRequested(true); };
  const fallback = rules.isPending && accessToken ? <LoadingState inline>正在读取价位规则…</LoadingState> : (
    <ContentLayout layout="grid" spacing="tight">
      <p className="text-muted-foreground">暂时无法读取价位规则。</p>
      {accessToken ? <Button type="button" variant="outline" size="sm" className="w-fit"
        onClick={() => void rules.refetch()}>重试</Button> : null}
    </ContentLayout>
  );
  const rule = (code: string) => rules.data?.find((item) => item.code === code);

  return <MarketAnalysisRow label="关键价位">
    {levelFields.map(([field, label, code]) => {
      const level = structure?.[field];
      if (!level) return null;
      return <StructureBubble key={field} code={field} title={label} text={`${label} ${formatPrice(level.price)}`}
        onOpen={load} definition={rule(code)} fallback={fallback}>
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs tabular-nums">
          <dt>取价字段</dt><dd>{levelPriceSource(level.kind)}</dd>
          <dt>原始 K 线</dt><dd>{level.origin_on}</dd>
          <dt>摆动确立</dt><dd>{level.known_on}</dd>
          {level.role_changed_on ? <><dt>角色互换确认</dt><dd>{level.role_changed_on} · 次根生效</dd></> : null}
        </dl>
      </StructureBubble>;
    })}
    <StructureBubble code="midpoint" title="半分位"
      text={`半分位 ${midpoint ? formatPrice(midpoint[basis]) : "—"}`} onOpen={load} definition={rule("midpoint")} fallback={fallback}>
      <div className="grid grid-cols-2 gap-2">
        <Select value={source} onValueChange={(value: MidpointSource) => onSource(value)}>
          <SelectTrigger aria-label="半分位来源"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup><SelectItem value="large">最近大阳线</SelectItem><SelectItem value="selected">所选 K 线</SelectItem></SelectGroup></SelectContent>
        </Select>
        <Select value={basis} onValueChange={(value: MidpointBasis) => onBasis(value)}>
          <SelectTrigger aria-label="半分位口径"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup><SelectItem value="body">实体中点</SelectItem><SelectItem value="full_range">全幅中点</SelectItem></SelectGroup></SelectContent>
        </Select>
      </div>
      {midpoint ? <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs tabular-nums">
        <dt>基准 K 线</dt><dd>{midpoint.origin_on}</dd>
        <dt>实体中点</dt><dd>{formatPrice(midpoint.body)} · 开盘价与收盘价的平均</dd>
        <dt>全幅中点</dt><dd>{formatPrice(midpoint.full_range)} · 最高价与最低价的平均</dd>
      </dl> : <p className="text-xs text-muted-foreground">{source === "large" ? "近 60 根暂无已收盘的大阳线，可查看所选 K 线。" : "所选 K 线的开高低收不完整。"}</p>}
    </StructureBubble>
    {biasWindow !== undefined ? <StructureBubble code="bias" title="乖离率"
      text={`乖离率 MA${biasWindow} ${formatMarketPercent(bias ?? null)}`} onOpen={load} definition={rule("bias")} fallback={fallback}>
      <InlineGroup>
        <Select value={String(biasWindow)} onValueChange={(value) => onBiasWindow(Number(value))}>
          <SelectTrigger aria-label="乖离率均线" className="w-28"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{windows.map((window) => <SelectItem key={window} value={String(window)}>MA{window}</SelectItem>)}</SelectGroup></SelectContent>
        </Select>
        <Button type="button" variant="secondary" size="sm" disabled={!biasAvailable && !biasVisible}
          onClick={() => onBiasVisible(!biasVisible)}>{biasVisible ? "隐藏乖离率副图" : "显示乖离率副图"}</Button>
      </InlineGroup>
      <p className="text-xs text-muted-foreground">{bias == null ? "所选日期的均线样本不足。" : `所选日期 ${row.trade_date} · ${formatMarketPercent(bias)}`}</p>
    </StructureBubble> : null}
    {structure?.events.map(({ code, level, status, confirmed_on, breakout_on, buffer }) => {
      const label = eventLabels[code];
      const state = status === "observing" ? "观察中" : "已确认";
      return <StructureBubble key={code} code={code} title={label} text={`${label} ${state}`}
        onOpen={load} definition={rule(code)} fallback={fallback}>
        <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs tabular-nums">
          <dt>原价位</dt><dd>{formatPrice(level.price)} · {levelPriceSource(level.kind)}</dd>
          <dt>原始 K 线</dt><dd>{level.origin_on}</dd>
          <dt>摆动确立</dt><dd>{level.known_on}</dd>
          {buffer > 0 ? <><dt>触发缓冲</dt><dd>±{formatPrice(buffer)}</dd></> : null}
          {breakout_on ? <><dt>原突破日期</dt><dd>{breakout_on}</dd></> : null}
          <dt>确认日期</dt><dd>{confirmed_on ?? "等待下一根 K 线收盘"}</dd>
        </dl>
      </StructureBubble>;
    })}
    <Button type="button" variant={lines ? "secondary" : "ghost"} size="sm" aria-pressed={lines}
      aria-label="主图价位与事件" className="h-6 px-2 text-xs" onClick={() => onLines(!lines)}>主图标注</Button>
    <Dialog onOpenChange={load}>
      <DialogTrigger asChild><Button type="button" variant="outline" size="sm" className="px-2">价位规则</Button></DialogTrigger>
      <DialogContent size="detail">
        <DialogHeader><DialogTitle>关键价位量化规则</DialogTitle>
          <DialogDescription>摆动价位取原 K 线的最高价或最低价。收盘价用于选择附近价位和判断突破。所有价格沿用当前周期和复权口径，事件标在触发当天。</DialogDescription>
        </DialogHeader>
        {rules.data ? <dl className="divide-y text-sm">
          {rules.data.map(({ code, label, description, rule: text }) => (
            <div key={code} className="grid gap-1 py-2 sm:grid-cols-[7rem_minmax(0,1fr)] sm:gap-3">
              <dt className="font-medium">{label}</dt><dd><p className="text-muted-foreground">{description}</p><p>{text}</p></dd>
            </div>
          ))}
        </dl> : fallback}
      </DialogContent>
    </Dialog>
  </MarketAnalysisRow>;
}
