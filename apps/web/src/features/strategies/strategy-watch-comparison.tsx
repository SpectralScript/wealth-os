"use client";

import { instrumentLink } from "@/features/market/instrument-link";
import { ContentLayout } from "@/components/ui/content-layout";
import { useQueries } from "@tanstack/react-query";
import { X } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useId, useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectTrigger, SelectValue } from "@/components/ui/select";
import { ValueTrack } from "@/components/visualization/value-track";
import { readStrategyBoardData } from "@/features/market/market-monitor-client";
import { MetricChartButton, MetricHistoryButton, type HistorySubject } from "@/features/metrics/metric-history";
import type { MetricHistoryPage } from "@/features/metrics/metric-history-query";
import { useIndicatorSeriesTimeline } from "@/features/metrics/use-indicator-series-timeline";
import type { StrategyWatchCode, StrategyWatchTarget } from "@/lib/api/strategy-watch";
import { todayChinaIsoDate } from "@/lib/time";
import { cn } from "@/lib/utils";

import { strategyResearchProjectPath } from "./strategy-board-config";
import { compareHistory, strategyComparisonLimit } from "./strategy-comparison-data";
import { boardComparisonMetrics, comparisonSubject, type BoardMetric } from "./strategy-comparison-metrics";
import { formatObservation } from "./strategy-observation-metrics";
import type { BoardAccess } from "./strategy-board-watch";

const ComparisonChart = dynamic(() => import("@/features/metrics/metric-series-chart").then((module) => module.MetricSeriesChart), {
  ssr: false, loading: () => <LoadingState>正在打开比较图表</LoadingState>,
});
const roles = ["信号", "佐证", "风险"] as const;
const statusLabels: Record<MetricHistoryPage["status"], string> = {
  ok: "已读取", partial: "来源部分可用", empty: "区间暂无记录",
  unavailable: "来源暂不可用", unconfigured: "行情源未配置", permission: "数据源权限不足",
};
type ComparisonEntry = { subject: HistorySubject; subtitle: string; instrumentId?: string };

export function StrategyWatchComparison({ code, access, targets, selectedIds, onChange, kind }: {
  code: StrategyWatchCode; access: BoardAccess; targets: StrategyWatchTarget[]; selectedIds: string[];
  onChange: (ids: string[]) => void; kind: "stock" | "fund";
}) {
  const uid = useId();
  const metrics = boardComparisonMetrics(code);
  const [key, setKey] = useState(metrics[0].key);
  const [themeSymbol, setThemeSymbol] = useState("");
  const metric = metrics.find((item) => item.key === key) ?? metrics[0];
  const themeMode = metric.source === "theme";
  const selected = selectedIds.flatMap((id) => targets.filter((target) => target.instrument_id === id));
  const remaining = targets.filter((target) => !selectedIds.includes(target.instrument_id));
  const themeQueries = useQueries({ queries: themeMode ? selected.map((target) => ({
    queryKey: ["strategy-special-data", access.owner, target.quote_symbol, "events", undefined],
    queryFn: ({ signal }) => readStrategyBoardData(access.token, target.quote_symbol!, "events", signal),
    staleTime: 2 * 60_000,
    retry: false,
  })) : [] });

  const themes = new Map<string, { name: string; related: string[] }>();
  themeQueries.forEach((query, index) => {
    query.data?.events?.themes?.forEach(({ theme }) => {
      const group = themes.get(theme.symbol) ?? { name: theme.name, related: [] };
      group.related.push(selected[index].name);
      themes.set(theme.symbol, group);
    });
  });
  const themeOptions = [...themes].sort(([symbol, a], [otherSymbol, b]) => b.related.length - a.related.length || symbol.localeCompare(otherSymbol));
  const singleTheme = themes.has(themeSymbol) ? themeSymbol : "";
  const entries: ComparisonEntry[] = themeMode
    ? (singleTheme ? themeOptions.filter(([symbol]) => symbol === singleTheme) : themeOptions.slice(0, strategyComparisonLimit))
      .map(([symbol, { name, related }]) => ({
        subject: { name, scope: "theme", symbol }, subtitle: `关联标的 ${related.join("、")}`,
      }))
    : selected.flatMap((target) => {
      const subject = comparisonSubject(metric, target, kind);
      return subject ? [{ subject, subtitle: subject.symbol, instrumentId: target.instrument_id }] : [];
    });
  return <Card id="strategy-comparison" className="min-w-0 scroll-mt-24">
    <CardHeading level={2} title="历史比较与数据覆盖"
      description={<>选择最多 {strategyComparisonLimit} 个跟踪标的，比较本策略的信号、佐证和风险指标。</>} />
    <CardContent layout="stack">
      <InlineGroup role="group" aria-label="参与比较的标的">
        {selected.map((target) => <Button type="button" key={target.instrument_id} size="sm" variant="secondary"
          onClick={() => onChange(selectedIds.filter((id) => id !== target.instrument_id))}
          aria-label={`将${target.name}移出比较`}>
          <span className="max-w-40 truncate">{target.name}</span><X data-icon="inline-end" />
        </Button>)}
        {selected.length < strategyComparisonLimit && remaining.length ? <Select value="" onValueChange={(id) => onChange([...selectedIds, id])}>
          <SelectTrigger className="h-8 w-auto max-w-full" aria-label="选择比较标的"><SelectValue placeholder="加入比较" /></SelectTrigger>
          <SelectContent>{remaining.map((target) => <SelectItem key={target.instrument_id} value={target.instrument_id}>
            {target.name} · {target.quote_symbol}
          </SelectItem>)}</SelectContent>
        </Select> : null}
        <span className="text-xs text-muted-foreground">{selected.length} / {strategyComparisonLimit}</span>
      </InlineGroup>
      {selected.length === 0 ? <EmptyState title="请选择比较标的">从跟踪列表中加入标的后即可查看历史图表。</EmptyState> : <>
        <InlineGroup align="end" spacing="default">
          <Field className="min-w-0 flex-1 gap-1.5 sm:max-w-xs">
            <FieldLabel htmlFor={`${uid}-metric`}>比较指标</FieldLabel>
            <Select value={metric.key} onValueChange={setKey}>
              <SelectTrigger id={`${uid}-metric`}><SelectValue /></SelectTrigger>
              <SelectContent>{roles.map((role) => <SelectGroup key={role}>
                <SelectLabel>{role}</SelectLabel>
                {metrics.filter((item) => item.role === role).map((item) => <SelectItem key={item.key} value={item.key}>{item.label}</SelectItem>)}
              </SelectGroup>)}</SelectContent>
            </Select>
          </Field>
        </InlineGroup>
        {themeMode ? <InlineGroup>
          {themeOptions.length > 1 ? <Select value={singleTheme || "related"} onValueChange={(value) => setThemeSymbol(value === "related" ? "" : value)}>
            <SelectTrigger aria-label="选择关联题材" className="w-full sm:max-w-xs"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="related">按关联标的数量选取前 {strategyComparisonLimit} 个题材</SelectItem>
              {themeOptions.map(([symbol, item]) => <SelectItem key={symbol} value={symbol}>{item.name} · {symbol}</SelectItem>)}
            </SelectContent>
          </Select> : null}
          <p role="status" className="text-xs text-muted-foreground">
            已取得 {themeQueries.filter((query) => query.data?.events && ["ok", "partial", "empty"].includes(query.data.events.theme_status)).length} / {selected.length} 只标的的题材核对结果
            {themeQueries.some((query) => query.data?.events?.theme_status === "partial") ? " · 部分题材成分待核对" : ""}
          </p>
          {themeQueries.some((query) => query.isError) ? <Button type="button" size="sm" variant="outline"
            onClick={() => themeQueries.filter((query) => query.isError).forEach((query) => void query.refetch())}>重试题材关联</Button> : null}
        </InlineGroup> : null}
        {entries.length ? <ComparisonHistory key={metric.key} metric={metric} entries={entries} access={access} code={code}
          alternatives={metrics.flatMap((candidate) => selected.flatMap((target) => {
            const subject = comparisonSubject(candidate, target, kind);
            return subject ? [{ subject, metric: candidate }] : [];
          }))} />
          : themeQueries.some((query) => query.isPending) ? <LoadingState>正在匹配关联题材</LoadingState>
            : <EmptyState title="暂无可比较题材">所选标的需要与已配置的题材指数成分匹配。</EmptyState>}
      </>}
    </CardContent>
  </Card>;
}

function ComparisonHistory({ metric, entries, access, code, alternatives }: {
  metric: BoardMetric; entries: ComparisonEntry[]; access: BoardAccess; code: StrategyWatchCode;
  alternatives: { subject: HistorySubject; metric: BoardMetric }[];
}) {
  const eventDates = ["annual", "quarterly", "events"].includes(metric.source ?? "");
  const timeline = useIndicatorSeriesTimeline(entries.map(({ subject }) => ({ subject, metric })), todayChinaIsoDate(), access.token, access.owner);
  const { results: queries, history } = timeline;
  const dates = [...new Set(queries.flatMap((query) => query.points.map((point) => point.date)))].sort();
  const results = entries.map((entry, index) => {
    const points = queries[index].points;
    const rowDates = eventDates && metric.chart === "points" ? undefined : dates;
    const { count, latest, line } = compareHistory(points, rowDates, metric.key, entry.subject.scope === "residual");
    return { ...entry, count, latest, line, total: eventDates ? points.length : dates.length };
  });
  const formatValue = (value: number) => metric.unit === "rank" ? `第 ${value} 名`
    : metric.unit === "eps" ? `${formatObservation(value, "number")} 元／股`
      : formatObservation(value, metric.unit === "percent" || metric.unit === "amount" ? metric.unit : "number");
  return <>
    <div>
      <MetricChartButton initial={entries.map(({ subject }) => ({ subject, metric }))}
        choices={alternatives} range={timeline.latest} title="策略指标同图比较">同图比较其他指标</MetricChartButton>
    </div>
    <Card asChild variant="inset" density="compact"><figure><CardContent>
      <figcaption className="mb-2 flex flex-wrap items-center gap-2">
        <span className="text-sm font-semibold">{metric.label}</span>
        <Badge variant="outline">{metric.role}</Badge>
      </figcaption>
      <ComparisonChart label={`${metric.label}跨标的历史图`} range={timeline.extent} history={history} reference={metric.reference}
        plots={results.map(({ subject, line }, index) => ({
          ...queries[index].plot, name: `${subject.name} · ${subject.symbol}`, points: line,
        }))} />
      {metric.note ? <p className="text-xs leading-relaxed text-muted-foreground">{metric.note}</p> : null}
    </CardContent></figure></Card>
    <ContentLayout spacing="tight">
      <div className="flex flex-wrap items-baseline justify-between gap-1">
        <h3 className="text-sm font-semibold">最新值与已加载数据覆盖</h3>
        <p className="text-xs text-muted-foreground">{eventDates ? "有值观测 / 各自返回的披露记录" : "有值交易日 / 至少一个序列返回记录的交易日"}</p>
      </div>
      <div className={cn("grid min-w-0 gap-2", results.length > 1 && "sm:grid-cols-2",
        results.length === 3 && "xl:grid-cols-3", results.length >= 4 && "xl:grid-cols-4")}>
        {results.map(({ subject, subtitle, instrumentId, latest, count, total }, index) => {
          const query = queries[index];
          const retry = query.error || query.interrupted;
          const status = query.statuses.find((item) => item !== "ok" && item !== "empty" && item !== "partial")
            ?? (query.statuses.includes("partial") ? "partial" : count || query.points.length ? "ok" : "empty");
          const value = latest?.values[metric.key];
          const sample = metric.sampleKey ? latest?.values[metric.sampleKey] : undefined;
          return <Card key={instrumentId ?? subject.symbol} variant="flat" density="compact"><CardContent className="flex flex-col gap-2 text-sm">
            <div>
              <p className="break-words font-medium">{instrumentId ? instrumentLink(subject.symbol, subject.name) : subject.name}</p>
              {!instrumentId && <p className="break-words text-xs text-muted-foreground">{subtitle}</p>}
            </div>
            <div className="tabular-nums">
              <MetricHistoryButton subject={{ ...subject, asOf: timeline.latest.end }} metric={metric} className="-ml-1.5 text-base font-semibold">
                {value == null ? "暂无有效值" : formatValue(value)}
              </MetricHistoryButton>
              {latest ? <p className="break-words text-xs text-muted-foreground">
                {latest.date}{latest.detail ? ` · ${latest.detail}` : ""}{sample != null ? ` · 样本 ${sample}` : ""}
              </p> : null}
            </div>
            <div className="mt-auto flex flex-col gap-1">
              <ValueTrack value={total ? count / total : null} />
              <p className="flex flex-wrap gap-x-2 text-xs tabular-nums text-muted-foreground">
                <span>{query.pending ? "正在读取" : query.error ? "读取失败" : query.interrupted ? "区间读取中断"
                  : status === "ok" && !count ? "指标缺值" : statusLabels[status]}</span>
                {!query.pending ? <span>{count} / {total} {eventDates ? "条" : "日"}</span> : null}
              </p>
            </div>
            <div className="flex flex-wrap gap-1">
              {retry ? <Button size="sm" variant="ghost" type="button" disabled={query.fetching} onClick={() => void query.refetch?.()}>重试历史</Button> : null}
              {access.canResearch && instrumentId ? <Button asChild size="sm" variant="ghost" className="-ml-2">
                <Link aria-label={`为${subject.name}发起研究`} href={strategyResearchProjectPath(code, instrumentId)}>发起研究</Link>
              </Button> : null}
            </div>
          </CardContent></Card>;
        })}
      </div>
    </ContentLayout>
  </>;
}
