"use client";

import { ChartNoAxesCombined } from "lucide-react";
import dynamic from "next/dynamic";
import { createContext, useContext, useMemo, useRef, useState, type ReactNode } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Fact } from "@/components/ui/fact-grid";
import { ValueTrack } from "@/components/visualization/value-track";
import { DataTable } from "@/components/ui/data-table";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { TableCell, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useSession } from "@/features/auth/session-context";
import { marketAdjustmentLabels } from "@/features/market/market-chart-adjustment";
import { formatChinaDateTime, todayChinaIsoDate } from "@/lib/time";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import type { ChartDateRange } from "./chart-date-range";
import {
  dateCoveredByDataset, distinctMetricSeries, formatHistoryValue as display, historyUnits,
  metricSeriesId, metricSourceId, type HistoryMetric, type HistoryPoint as Point, type HistoryScope as Scope,
  type MetricSeries,
} from "./metric-series";
import { marketBreadthSeries, metricSeriesCatalog } from "./metric-series-catalog";
import { MetricSeriesChooser, MetricSeriesLibrary } from "./metric-series-controls";
import { firstIndicatorDate } from "./indicator-timeline";
import { useIndicatorSeriesTimeline } from "./use-indicator-series-timeline";

export type { HistoryMetric, HistoryUnit, HistorySubject, HistoryDataset } from "./metric-series";

type History = OpenApiSchemas["StrategyHistoryRead"];
type HistoryRequest = { initial: MetricSeries[]; choices?: MetricSeries[]; range?: ChartDateRange; title?: string };
type OpenHistory = (request: HistoryRequest, opener: HTMLButtonElement) => void;

const HistoryContext = createContext<OpenHistory | null>(null);
const HistoryChart = dynamic(() => import("./metric-series-chart").then((mod) => mod.MetricSeriesChart), {
  ssr: false,
  loading: () => <LoadingState>正在打开历史图表</LoadingState>,
});
const explanations: Record<Scope, string> = {
  price: "按原始日线或指数点位展示。证券除权除息需结合公司行动核对。",
  quotes: "按各交易日的行情快照读取估值和换手。",
  reports: "按实际公开日期展示，明细保留报告期或净值日。",
  residual: "按每个观察日可用的行业归属计算，模型窗口跨越行业变更时留空。",
  quarterly: "按正式披露日展示单季度 EPS。SUE 只使用该次披露前已公开的可比季度。",
  annual: "按年报首次正式披露日展示。预期取首个业绩信息日前 180 日内至少三家机构的预测中位数。",
  peers: "每个观察日使用当时有效的申万一级行业成分，同行范围和样本数可能变化。",
  events: "按原始公告披露日期统计。图表只画有披露记录的日期。",
  market: "按交易日显示已核验的市场数据。依赖全市场样本的指标受历史覆盖限制。",
  rotation: "按当期完整行业样本计算轮动及排名，缺少行业时保留空值。",
  sector: "行业收益与成分股指标使用各交易日的指数及当时有效成分。",
  theme: "题材数据使用每个交易日当时可取得的指数成分快照。",
  style: "以同一观察区间的两个风格基准累计收益之差展示。",
  sentiment: "按当时的涨跌停制度和有效股票池核对情绪指标。连板高度受历史样本覆盖限制，部分为下限。",
  recovery: "按各交易日收盘计算修复指标，历史分位仅使用当日之前的数据。成分股或风险数据缺失时保留空值。",
};
const statusText: Record<History["status"], string> = {
  ok: "已读取", partial: "部分日期或指标缺少可核验的数据",
  empty: "该时段暂无数据", unavailable: "历史数据暂不可用", permission: "数据源未开通历史数据权限",
  unconfigured: "行情数据源尚未配置",
};
export function MetricHistoryProvider({ children }: { children: ReactNode }) {
  const { accessToken, user } = useSession();
  const [selected, setSelected] = useState<HistoryRequest>();
  const [library, setLibrary] = useState<{ owner?: string; series: MetricSeries[] }>({ series: [] });
  const opener = useRef<HTMLButtonElement>(null);
  const owner = user?.id;
  const saved = library.owner === owner ? library.series : [];
  function toggle(series: MetricSeries) {
    const id = metricSeriesId(series);
    setLibrary((current) => {
      const existing = current.owner === owner ? current.series : [];
      return { owner, series: existing.some((item) => metricSeriesId(item) === id)
        ? existing.filter((item) => metricSeriesId(item) !== id) : [...existing, series] };
    });
  }
  return <HistoryContext.Provider value={(request, element) => { opener.current = element; setSelected(request); }}>
    <MetricSeriesLibrary.Provider value={{ saved, toggle }}>
      {children}
      <Dialog open={Boolean(selected)} onOpenChange={(open) => { if (!open) setSelected(undefined); }}>
        <DialogContent size="detail" className="grid-cols-[minmax(0,1fr)]"
          bodyClassName="grid-cols-[minmax(0,1fr)] overflow-x-hidden" onCloseAutoFocus={(event) => {
          event.preventDefault();
          opener.current?.focus();
        }}>
          {selected ? <HistoryPanel token={accessToken} owner={owner} request={selected} /> : null}
        </DialogContent>
      </Dialog>
    </MetricSeriesLibrary.Provider>
  </HistoryContext.Provider>;
}

export function MetricChartButton({ initial = [marketBreadthSeries], choices, range, children, title }: {
  initial?: MetricSeries[];
  choices?: MetricSeries[];
  range?: ChartDateRange;
  children: ReactNode;
  title?: string;
}) {
  const open = useContext(HistoryContext);
  if (!open) return null;
  return <Button type="button" variant="outline" size="sm"
    onClick={(event) => open({ initial, choices, range, title }, event.currentTarget)}>
    <ChartNoAxesCombined aria-hidden="true" />{children}
  </Button>;
}

export function MetricHistoryButton({ subject, metric, comparison, children, className }: {
  subject?: MetricSeries["subject"];
  metric: HistoryMetric;
  comparison?: HistoryMetric;
  children: ReactNode;
  className?: string;
}) {
  const open = useContext(HistoryContext);
  if (!open || !subject) return <>{children}</>;
  return <Button type="button" variant="ghost" size="sm" aria-label={`查看${subject.name}的${metric.label}历史`}
    className={cn("h-auto min-h-7 max-w-full justify-start gap-1 whitespace-normal px-1.5 py-1 text-left text-inherit underline decoration-dotted underline-offset-4 [font-size:inherit] [font-weight:inherit]", className)}
    onClick={(event) => open({ initial: comparison ? [{ subject, metric }, { subject, metric: comparison }] : [{ subject, metric }] }, event.currentTarget)}>
    <span className="min-w-0 break-words">{children}</span>
    <ChartNoAxesCombined className="size-3 shrink-0 text-primary" aria-hidden="true" />
  </Button>;
}

function HistoryPanel({ token, owner, request }: { token?: string | null; owner?: string; request: HistoryRequest }) {
  const [primary] = request.initial;
  const { subject, metric } = primary;
  const dataset = "points" in subject ? subject : undefined;
  const remote = "scope" in subject ? subject : undefined;
  const { saved, toggle } = useContext(MetricSeriesLibrary);
  const id = metricSeriesId(primary);
  const savedPrimary = saved.some((item) => metricSeriesId(item) === id);
  const [selection, setSelection] = useState(() => distinctMetricSeries(request.initial));
  const latest = (remote?.asOf ?? (dataset ? dateCoveredByDataset(dataset) : "source" in subject ? subject.end : "")) || todayChinaIsoDate();
  const sourceStart = selection.reduce((earliest, { subject }) => {
    if ("scope" in subject) return firstIndicatorDate;
    const start = "points" in subject ? subject.points.reduce((day, row) => row.date < day ? row.date : day, latest) : subject.start;
    return start < earliest ? start : earliest;
  }, latest);
  const timeline = useIndicatorSeriesTimeline(selection, request.range?.end ?? latest, token, owner, sourceStart);
  const { results, history } = timeline;
  const choices = useMemo(() => distinctMetricSeries([primary, ...(request.choices ?? []), ...request.initial,
    ...request.initial.flatMap((item) => metricSeriesCatalog(item.subject))]), [primary, request.choices, request.initial]);
  const plotted = results;
  const sources = new Map<string, typeof results>();
  for (const result of results) {
    const key = metricSourceId(result.item.subject);
    const existing = sources.get(key);
    if (existing) existing.push(result);
    else sources.set(key, [result]);
  }
  const events = [...new Map(results.flatMap((result) => result.events).map((event) => [event.id, event])).values()]
    .sort((a, b) => b.published_at.localeCompare(a.published_at));
  const [tab, setTab] = useState("plot");
  const plotNames = new Map<string, number>();
  plotted.forEach(({ plot }) => plotNames.set(plot.name, (plotNames.get(plot.name) ?? 0) + 1));
  const hasEvents = events.length > 0;
  return <>
    <DialogHeader>
      <DialogTitle>{request.title ?? `${metric.label} · 历史走势`}</DialogTitle>
      <DialogDescription className="break-words">
        {subject.name} · {dataset?.description ?? (remote?.adjustment && remote.adjustment !== "raw"
          ? `${marketAdjustmentLabels[remote.adjustment]}日线${remote.adjustmentAnchor ? `，基准日 ${remote.adjustmentAnchor}` : ""}` : remote?.trend
          ? "按当前技术指标的周期和参数重新读取行情历史。" : remote ? explanations[remote.scope] : "按固定数据集的原始因子单位与可知时间展示。")}
        {metric.description ? <span className="block">{metric.description}</span> : null}
      </DialogDescription>
    </DialogHeader>
    <InlineGroup align="start" justify="between">
      <MetricSeriesChooser choices={choices} selected={selection} onChange={setSelection} required={id} />
      <Button type="button" size="sm" variant="ghost" aria-pressed={savedPrimary} onClick={() => toggle(primary)}>
        {savedPrimary ? "移出图表备选" : "留作其他图表备选"}
      </Button>
    </InlineGroup>
    {results.some((result) => result.requiresLogin) ? <EmptyState title="请登录后查看历史行情" /> : null}
    <Tabs className="min-w-0" value={tab === "events" && !hasEvents ? "plot" : tab} onValueChange={setTab}>
      <TabsList aria-label="历史数据视图" level={1}>
        <TabsTrigger value="plot">历史图表</TabsTrigger>
        <TabsTrigger value="records">日期与数值</TabsTrigger>
        {hasEvents ? <TabsTrigger value="events">公告原文</TabsTrigger> : null}
      </TabsList>
      <TabsContent value="plot" className="min-w-0">
        {plotted.length ? <HistoryChart label={`${metric.label}历史图表`} range={timeline.extent} history={history}
          plots={plotted.map(({ plot, item }, index) => ({
            ...plot,
            name: (plotNames.get(plot.name) ?? 0) > 1 ? `${plot.name}（${"asOf" in item.subject && item.subject.asOf ? item.subject.asOf : index + 1}）` : plot.name,
          }))} /> : !results.some((result) => result.pending) ? <EmptyState title="当前窗口暂无可绘制数据">
          {hasEvents ? "可向左浏览更早的数据，或查看已读取的公告原文。" : "可向左浏览更早的数据或查看各序列的覆盖情况。"}
        </EmptyState> : null}
        <HistoryReadout results={results} />
      </TabsContent>
      <TabsContent value="records" className="grid gap-4">
        {[...sources.entries()].map(([key, group]) => {
          const [{ item, points }] = group;
          return <section key={key} className="min-w-0">
            {sources.size > 1 ? <h3 className="mb-2 text-sm font-semibold">{item.subject.name} · {item.metric.label}</h3> : null}
            <HistoryRecords points={points} metrics={group.map((result) => result.item.metric)} metric={item.metric}
              detailLabel={"scope" in item.subject && item.subject.scope !== "sentiment" ? "报告期或行业" : "说明"} />
          </section>;
        })}
      </TabsContent>
      {hasEvents ? <TabsContent value="events">
        <DataTable columns={[{ label: "披露时间" }, { label: "公司公告" }]} pageSize={12}
          rows={events} aria-label="历史公司公告">
          {(rows) => rows.map((event) => <TableRow key={event.id}>
            <TableCell className="whitespace-nowrap">{event.date_only ? todayChinaIsoDate(new Date(event.published_at)) : formatChinaDateTime(event.published_at)}</TableCell>
            <TableCell className="whitespace-normal">{event.source_url ? <a className="text-primary underline" href={event.source_url} target="_blank" rel="noreferrer">{event.title}</a> : event.title}</TableCell>
          </TableRow>)}
        </DataTable>
      </TabsContent> : null}
    </Tabs>
    {[...sources.values()].map(([result]) => result.error ? <ApiErrorAlert key={result.plot.id} error={result.error}
      onRetry={() => void result.refetch?.()} /> : null)}
  </>;
}

function HistoryReadout({ results }: { results: ReturnType<typeof useIndicatorSeriesTimeline>["results"] }) {
  return <Card variant="inset"><CardContent layout="grid" spacing="compact">
    {results.map(({ item, plot, points, validPoints, statuses, pending, error, interrupted, refetch }) => {
      const { key, unit } = item.metric;
      const latest = validPoints.at(-1);
      const bounds = validPoints.reduce<[number, number] | null>((previous, point) => {
        const value = point.values[key]!;
        return previous ? [Math.min(previous[0], value), Math.max(previous[1], value)] : [value, value];
      }, null);
      const status = interrupted ? "部分历史读取中断" : error ? "读取失败" : pending ? "正在读取"
        : statusText[statuses.find((value) => value !== "ok" && value !== "empty") ?? (latest ? "ok" : "empty")];
      return <div key={plot.id} className="grid gap-2">
        <div className="flex flex-wrap items-baseline justify-between gap-1">
          <p className="text-xs font-semibold">{plot.name}</p>
          <p className="text-xs text-muted-foreground">{status}
            {interrupted ? <Button type="button" size="sm" variant="ghost" onClick={() => void refetch?.()}>重试</Button> : null}
          </p>
        </div>
        <dl className="grid grid-cols-2 gap-x-3 gap-y-1 sm:grid-cols-3">
          <Fact label={latest ? `最新有效 · ${latest.date}` : "最新有效"}>{display(latest?.values[key], unit)}</Fact>
          <Fact label={unit === "rank" ? "已加载最好／最差名次" : "已加载最小／最大"}>
            {bounds ? `${display(bounds[0], unit)} ／ ${display(bounds[1], unit)}` : "—"}
          </Fact>
          <Fact label="已加载观测覆盖" className="col-span-2 sm:col-span-1">
            <span className="grid grid-cols-[auto_1fr] items-center gap-2">
              <span>{validPoints.length} / {points.length}</span>
              <ValueTrack value={validPoints.length} scale={points.length} />
            </span>
          </Fact>
        </dl>
      </div>;
    })}
  </CardContent></Card>;
}

function HistoryRecords({ points, metrics, metric, detailLabel }: {
  points: Point[]; metrics: HistoryMetric[]; metric: HistoryMetric; detailLabel: string;
}) {
  const hasDetail = points.some((row) => row.detail);
  const sampleKey = metric.key === "momentumRank" ? "momentumSamples" : metric.key === "reversalRank" ? "reversalSamples" : null;
  return <DataTable rows={points} aria-label="历史指标明细" pageSize={12} initialSort={{ column: 0, direction: "descending" }}
    columns={[{ label: "日期", value: (row) => row.date },
      ...metrics.map(({ label, key, unit, unitLabel }) => ({ label: `${label}（${unitLabel ?? historyUnits[unit]}）`, value: (row: Point) => row.values[key] })),
      ...(sampleKey ? [{ label: "有效同行样本" }] : []), ...(hasDetail ? [{ label: detailLabel }] : []),
    ]}>
    {(rows) => rows.map((row) => <TableRow key={`${row.date}:${row.detail ?? ""}`}>
      <TableCell className="tabular-nums">{row.date}</TableCell>
      {metrics.map(({ key, unit }) => <TableCell key={key} className="tabular-nums">{display(row.values[key], unit)}</TableCell>)}
      {sampleKey ? <TableCell className="tabular-nums">{display(row.values[sampleKey], "count")}</TableCell> : null}
      {hasDetail ? <TableCell>{row.detail ?? "—"}</TableCell> : null}
    </TableRow>)}
  </DataTable>;
}
