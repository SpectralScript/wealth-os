"use client";

import { ActionLink } from "@/components/layout/action-link";
import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, RotateCw } from "lucide-react";
import dynamic from "next/dynamic";
import { useId, useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { WorkspaceGroup, WorkspaceSplit } from "@/components/layout/page-layout";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { DataTable } from "@/components/ui/data-table";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { TableCell, TableRow } from "@/components/ui/table";
import { useSession } from "@/features/auth/session-context";
import { DataPlatformErrorState } from "@/features/data-platform/data-platform-presenters";
import { MetricHistoryButton, type HistoryDataset, type HistoryMetric } from "@/features/metrics/metric-history";
import { metricPoints } from "@/features/metrics/metric-history-data";
import { getJson } from "@/lib/api/core";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { marketTone } from "./market-monitor-client";
import { MarketBoardControls } from "./market-board-controls";
import { MarketBoardHeader, MarketBoardHighlights } from "./market-board-layout";
import { MarketBoardChange, MarketBoardTable } from "./market-board-table";
import { updateMarketQuery, useMarketQuery } from "./market-workspace-layout";

const MacroTimeChart = dynamic(() => import("@/features/metrics/metric-series-chart").then((module) => module.MetricSeriesChart), {
  ssr: false, loading: () => <LoadingState>正在打开指标走势</LoadingState>,
});
const GlobalMacroChart = dynamic(() => import("./global-macro-chart").then((module) => module.GlobalMacroChart), {
  ssr: false, loading: () => <LoadingState>正在打开宏观图表…</LoadingState>,
});

const sections = [
  { value: "assets", label: "全球股债汇与商品" },
  { value: "rates", label: "利率与收益率曲线" },
  { value: "futures", label: "国债期现" },
  { value: "balance", label: "央行资产负债表" },
] as const;
type Section = (typeof sections)[number]["value"];
type Macro = OpenApiSchemas["GlobalMacroRead"];
type Series = OpenApiSchemas["MacroSeriesRead"];
type Curve = OpenApiSchemas["SovereignCurveRead"];
type Quote = OpenApiSchemas["GlobalQuoteRead"];
type Structure = OpenApiSchemas["TreasuryStructureRead"];

const decimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const signed = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3, signDisplay: "exceptZero" });
const quoteFilters = [
  { value: "all", label: "全部报价" }, { value: "equity", label: "股票与股指" },
  { value: "fx", label: "外汇" }, { value: "commodity", label: "黄金与原油" },
] as const;

function format(value: number | undefined | null, unit = "", sign = false) {
  return value == null ? "—" : `${(sign ? signed : decimal).format(value)}${unit === "%" ? unit : unit ? ` ${unit}` : ""}`;
}

function observation(series: Series) {
  return series.points.at(-1);
}

function maturity(months: number) {
  return months < 12 ? `${months} 月` : `${months / 12} 年`;
}

function macroQuery(token: string, section: Section, signal: AbortSignal) {
  return getJson<Macro>(`/api/v1/market-monitor/global-macro/${section}`, token, signal);
}

export function GlobalMacroWorkspace() {
  const { accessToken, user } = useSession();
  const categoryId = useId();
  const location = useMarketQuery();
  const tab = sections.find(({ value }) => value === location.get("macro"))?.value ?? "assets";
  const query = useQuery({
    queryKey: ["market-global-macro", user?.id, tab],
    queryFn: ({ signal }) => macroQuery(accessToken!, tab, signal),
    enabled: Boolean(accessToken),
    staleTime: tab === "assets" ? 60_000 : 300_000,
    retry: false,
  });
  const data = query.data;
  const retry = () => void query.refetch();

  return <ContentLayout layout="grid">
    <Card>
      <MarketBoardHeader title="全球市场数据" />
      <MarketBoardControls actions={<Button type="button" variant="outline" size="sm" onClick={retry}
        aria-label="刷新全球市场" disabled={query.isFetching}><RotateCw aria-hidden="true" />刷新</Button>}
        scope={<FieldGroup layout="toolbar" className="w-auto">
          <Field orientation="horizontal" className="w-auto min-w-0 gap-2">
            <FieldLabel htmlFor={categoryId} className="shrink-0">数据类别</FieldLabel>
            <Select value={tab} onValueChange={(value) => updateMarketQuery({ macro: value === "assets" ? undefined : value })}>
              <SelectTrigger id={categoryId} className="h-9 w-auto min-w-0"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>
                {sections.map(({ value, label }) => <SelectItem key={value} value={value}>{label}</SelectItem>)}
              </SelectGroup></SelectContent>
            </Select>
          </Field>
        </FieldGroup>} />
    </Card>
    <ContentLayout layout="grid">
      {query.isPending ? <LoadingState>正在读取全球市场数据…</LoadingState> : null}
      {query.isError ? <DataPlatformErrorState error={query.error} onRetry={retry} /> : null}
      {data?.issues?.length ? <Alert><AlertDescription className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
        {data.issues.map(({ source, status }) => <span key={source}>{source} · {
          status === "unconfigured" ? "来源尚未启用" : status === "delayed" ? "上次可用数据" : "暂不可用"
        }</span>)}
        {data.issues.some((item) => item.status === "unconfigured") ?
          <ActionLink href="/data/sources">查看数据源</ActionLink> : null}
      </AlertDescription></Alert> : null}
      {data?.status === "unavailable" ? <EmptyState title="暂无可用的宏观数据"
        action={<Button variant="outline" size="sm" onClick={retry}>重新加载</Button>} /> : null}
      {data && data.status !== "unavailable" ? <>
        {tab === "assets" ? <>
          <AssetOverview quotes={data.quotes ?? []} series={data.series ?? []} />
          <SeriesPanel title="参考汇率、债券与能源历史" series={data.series ?? []} />
        </> : null}
        {tab === "rates" ? <>
          {data.curves?.length ? <CurvePanel curves={data.curves} /> : null}
          <SeriesPanel title="政策利率、资金利率与利差" series={data.series ?? []} />
        </> : null}
        {tab === "futures" ? <FuturesPanel data={data} /> : null}
        {tab === "balance" ? <SeriesPanel title="央行资产与负债" series={data.series ?? []} /> : null}
      </> : null}
    </ContentLayout>
  </ContentLayout>;
}

function macroHistory(series: Series, value: string) {
  const percent = series.unit === "%";
  const source: HistoryDataset = {
    name: series.name, description: `${series.source} · ${series.frequency}${percent ? "" : ` · ${series.unit}`}`,
    points: metricPoints(series.points, (point) => point.date, (point) => ({ value: percent ? point.value / 100 : point.value })),
  };
  const chart: HistoryMetric["chart"] = series.frequency === "调整日" ? "step" : "line";
  return <MetricHistoryButton subject={source} metric={{ key: "value", label: series.name, unit: percent ? "percent" : "number", chart }}>{value}</MetricHistoryButton>;
}

function AssetOverview({ quotes, series }: { quotes: Quote[]; series: Series[] }) {
  const [asset, setAsset] = useState("all");
  const rows = asset === "all" ? quotes : quotes.filter((quote) => quote.asset === asset);
  const usd = series.find((item) => item.code === "USD/CNY");
  const treasury = series.find((item) => item.code === "US10Y");
  const headline = [
    { name: "标普 500", quote: quotes.find((item) => item.code === "SPX") },
    { name: "美国国债 10 年期", series: treasury },
    { name: "美元兑在岸人民币", series: usd },
    { name: "纽约黄金期货", quote: quotes.find((item) => item.code === "GC") },
    { name: "WTI 原油期货", quote: quotes.find((item) => item.code === "CL") },
  ];
  return <WorkspaceGroup aria-label="全球资产行情">
    <Card className="overflow-hidden">
      <MarketBoardHeader title="主要资产速览" />
      <MarketBoardHighlights className="sm:grid-cols-5" items={headline.map(({ name, quote, series: item }) => ({
        label: name,
        value: item ? macroHistory(item, format(observation(item)?.value, item.unit)) : format(quote?.price, quote?.unit),
        detail: <span className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 tabular-nums">
          {quote?.change_pct != null ? <strong className={marketTone(quote.change_pct)}>{format(quote.change_pct, "%", true)}</strong> : null}
          <span>{item ? observation(item)?.date ?? "暂无读数" : quote?.observed_at ?? quote?.code ?? "暂无报价"}</span>
        </span>,
      }))} />
    </Card>
    {quotes.length ? <Card>
      <MarketBoardHeader title="海外股票、外汇与商品报价"
        meta={<SourceLink href="https://finance.sina.com.cn/" label="新浪财经公开行情" />} actions={
        <Select value={asset} onValueChange={setAsset}>
          <SelectTrigger aria-label="报价类别" className="w-auto"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{quoteFilters.map((item) =>
            <SelectItem key={item.value} value={item.value}>{item.label}</SelectItem>,
          )}</SelectGroup></SelectContent>
        </Select>
      } />
        <MarketBoardTable label="全球市场报价" rows={rows} rowKey={(row) => row.code} pageSize={10} resetKey={asset}
          summary={`${rows.length} 个标的`} columns={[
            { id: "name", label: "标的", value: (row) => row.name, render: (row) => <span className="grid gap-0.5">
              <span className="text-sm font-medium text-foreground">{row.name}</span><span className="font-normal text-muted-foreground">{row.code}</span>
            </span> },
            { id: "change", label: "涨跌幅", value: (row) => row.change_pct, numeric: true, firstDirection: "descending",
              render: (row) => <MarketBoardChange value={row.change_pct}>{format(row.change_pct, "%", true)}</MarketBoardChange> },
            { id: "price", label: "最新报价", value: (row) => row.price, numeric: true, firstDirection: "descending", render: (row) => format(row.price, row.unit) },
            { id: "time", label: "来源所报时间", value: (row) => row.observed_at, render: (row) => row.observed_at ?? "—",
              cellClassName: "whitespace-nowrap tabular-nums text-muted-foreground" },
            { id: "code", label: "代码", value: (row) => row.code, detail: true, render: (row) => row.code },
          ]} />
    </Card> : null}
  </WorkspaceGroup>;
}

function SourceLink({ href, label }: { href: string; label: string }) {
  return <a href={href} target="_blank" rel="noreferrer" className="inline-flex w-fit items-center gap-1 text-xs text-muted-foreground hover:underline">
    {label}<ArrowUpRight aria-hidden="true" className="size-3" />
  </a>;
}

function SeriesPanel({ title, series }: { title: string; series: Series[] }) {
  const [selected, setSelected] = useState("");
  const current = series.find((row) => row.code === selected && row.points.length) ??
    series.find((row) => row.points.length);
  if (!series.length) return null;
  const latest = current && observation(current);
  return <Card>
    <MarketBoardHeader title={title} />
    <WorkspaceSplit asChild columns="balanced"><CardContent>
      <div className="min-w-0">
        <DataTable rows={series} aria-label={title} density="compact" scrollLabel={`滚动查看${title}`} pageSize={10} columns={[
          { label: "指标", value: (row) => row.name },
          { label: "最新值", value: (row) => observation(row)?.value, className: "text-right" },
          { label: "观察日", value: (row) => observation(row)?.date },
        ]}>
          {(items) => items.map((row) => <TableRow key={row.code} data-state={row === current ? "selected" : undefined}>
            <TableCell className="py-1">
              <Button type="button" variant="ghost" size="sm" disabled={!row.points.length} aria-pressed={row === current}
                className="h-auto min-h-8 whitespace-normal px-1.5 text-left" onClick={() => setSelected(row.code)}>{row.name}</Button>
            </TableCell>
            <TableCell className="whitespace-nowrap text-right tabular-nums">{macroHistory(row, format(observation(row)?.value, row.unit))}</TableCell>
            <TableCell className="whitespace-nowrap tabular-nums text-muted-foreground">{observation(row)?.date ?? "—"}</TableCell>
          </TableRow>)}
        </DataTable>
      </div>
      {current && latest ? <section className="grid min-w-0 gap-2 border-t pt-3 lg:border-l lg:border-t-0 lg:pl-4 lg:pt-0">
        <InlineGroup justify="between">
          <h3 className="text-sm font-semibold">{current.name}</h3>
          <SourceLink href={current.source_url} label={`${current.source} · ${current.frequency}`} />
        </InlineGroup>
        <p className="text-sm tabular-nums">
          <strong>{macroHistory(current, format(latest.value, current.unit))}</strong>
          <time className="ml-2 text-xs text-muted-foreground" dateTime={latest.date}>{latest.date}</time>
        </p>
        <MacroTimeChart key={current.code} label={`${current.name}历史走势`} compact
          range={{ start: current.points.reduce((earliest, { date }) => date < earliest ? date : earliest, latest.date), end: latest.date }}
          plots={[{ id: current.code, name: current.name, unit: current.unit === "%" ? "percent" : "number",
            unitLabel: current.unit || undefined, chart: current.frequency === "调整日" ? "step" : "line",
            points: current.points.map(({ date, value }) => [date, current.unit === "%" ? value / 100 : value]) }]} />
      </section> : <EmptyState title="暂无可绘制的观察值" />}
    </CardContent></WorkspaceSplit>
  </Card>;
}

function CurvePanel({ curves }: { curves: Curve[] }) {
  const [country, setCountry] = useState<string>("");
  const curve = curves.find((item) => item.market === country) ?? curves[0];
  return <CurveChart key={curve.market} curve={curve} curves={curves} setCountry={setCountry} />;
}

function CurveChart({ curve, curves, setCountry }: { curve: Curve; curves: Curve[]; setCountry: (value: string) => void }) {
  const [selected, setSelected] = useState("");
  const [compare, setCompare] = useState("");
  const frames = curve.frames;
  const current = frames.find((frame) => frame.date === selected) ?? frames.at(-1);
  if (!current) return null;
  const earlier = frames.filter((frame) => frame.date < current.date);
  const reference = compare === "none" ? undefined : earlier.find((frame) => frame.date === compare) ?? earlier.at(-6) ?? earlier[0];
  const terms = [...new Set([...current.points, ...(reference?.points ?? [])].map((point) => point.months))]
    .sort((a, b) => a - b);
  const rows = terms.map((term) => ({
    term, value: current.points.find((point) => point.months === term)?.value,
    reference: reference?.points.find((point) => point.months === term)?.value,
  }));
  return <Card>
    <MarketBoardHeader title="国债收益率曲线" meta={<SourceLink href={curve.source_url} label={curve.source} />} actions={<>
        {curves.length > 1 ? <Select value={curve.market} onValueChange={setCountry}>
          <SelectTrigger aria-label="国债市场" className="w-auto"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{curves.map((item) =>
            <SelectItem key={item.market} value={item.market}>{item.name}</SelectItem>,
          )}</SelectGroup></SelectContent>
        </Select> : null}
        <Select value={current.date} onValueChange={setSelected}>
          <SelectTrigger aria-label="曲线观察日" className="w-auto tabular-nums"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{frames.toReversed().map(({ date }) => <SelectItem key={date} value={date}>{date}</SelectItem>)}</SelectGroup></SelectContent>
        </Select>
        {earlier.length ? <Select value={reference?.date ?? "none"} onValueChange={setCompare}>
          <SelectTrigger aria-label="曲线对照日" className="w-auto tabular-nums"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>
            <SelectItem value="none">无对照</SelectItem>
            {earlier.toReversed().map(({ date }) => <SelectItem key={date} value={date}>对照 {date}</SelectItem>)}
          </SelectGroup></SelectContent>
        </Select> : null}
    </>} />
    <CardContent className="grid min-w-0 items-start gap-4 lg:grid-cols-[minmax(0,5fr)_minmax(15rem,2fr)]">
      <GlobalMacroChart label={`${curve.name}期限收益率曲线`} unit="%" categories={terms.map(maturity)}
        lines={[
          { name: current.date, points: rows.map((row) => row.value ?? null) },
          ...(reference ? [{ name: reference.date, points: rows.map((row) => row.reference ?? null) }] : []),
        ]} />
      <DataTable rows={rows} aria-label="收益率曲线期限数据" containerClassName="max-h-72"
        headerClassName="sticky top-0 z-[1] bg-card" columns={[
          { label: "期限", value: (row) => row.term },
          { label: "观察日", value: (row) => row.value, className: "text-right" },
          ...(reference ? [{ label: "对照日", value: (row: (typeof rows)[number]) => row.reference, className: "text-right" }] : []),
        ]}>
        {(items) => items.map((row) => {
          const subject: HistoryDataset = {
            name: curve.name, description: `同一期限的已载入收益率 · ${curve.source}`, frequency: "日线",
            points: metricPoints(frames, (frame) => frame.date, (frame) => {
              const value = frame.points.find((point) => point.months === row.term)?.value;
              return { yield: value == null ? null : value / 100 };
            }),
          };
          const view = (value?: number) => <MetricHistoryButton subject={subject}
            metric={{ key: "yield", label: `${maturity(row.term)}国债收益率`, unit: "percent" }}>{format(value, "%")}</MetricHistoryButton>;
          return <TableRow key={row.term}>
            <TableCell className="whitespace-nowrap py-1.5">{maturity(row.term)}</TableCell>
            <TableCell className="text-right tabular-nums">{view(row.value)}</TableCell>
            {reference ? <TableCell className="text-right tabular-nums">{view(row.reference)}</TableCell> : null}
          </TableRow>;
        })}
      </DataTable>
    </CardContent>
  </Card>;
}

function FuturesPanel({ data }: { data: Macro }) {
  const structure = data.treasury;
  return <>
    {structure ? <TreasuryTable structure={structure} /> : <EmptyState title="暂无国债期货结算数据" />}
    {data.curves?.length ? <CurvePanel curves={data.curves} /> : null}
  </>;
}

function TreasuryTable({ structure }: { structure: Structure }) {
  return <WorkspaceGroup aria-label="国债期现与合约">
    <Card>
      <MarketBoardHeader title="中金所国债期现结构" meta={structure.date}
        description="现券采用同日中债收益率，期货采用结算价。跨期价差为次近月减近月。" />
      <CardContent>
        <DataTable rows={structure.rows} aria-label="国债期现结构" density="compact" scrollLabel="滚动查看国债期现结构"
          headerClassName="[&_th]:whitespace-nowrap" columns={[
          { label: "品种期限", value: (row) => row.tenor_years },
          { label: "现券收益率", value: (row) => row.cash_yield, className: "text-right" },
          { label: "近月结算价", value: (row) => row.near?.settlement, className: "text-right" },
          { label: "次近月结算价", value: (row) => row.next?.settlement, className: "text-right" },
          { label: "跨期价差（点）", value: (row) => row.calendar_spread, className: "text-right" },
        ]}>
          {(items) => items.map((row) => <TableRow key={row.tenor_years}>
            <TableCell className="whitespace-nowrap font-medium">{row.tenor_years} 年</TableCell>
            <TableCell className="text-right tabular-nums">{format(row.cash_yield, "%")}</TableCell>
            {[row.near, row.next].map((contract, index) => <TableCell key={index} className="text-right tabular-nums">
              {format(contract?.settlement, "点")}
              {contract ? <span className="block text-xs text-muted-foreground">{contract.symbol}</span> : null}
            </TableCell>)}
            <TableCell className="text-right tabular-nums">{format(row.calendar_spread, "", true)}</TableCell>
          </TableRow>)}
        </DataTable>
      </CardContent>
    </Card>
    <Card>
      <MarketBoardHeader title="各交割月合约" meta={<SourceLink href="https://tushare.pro/document/2?doc_id=138" label="TuShare · 中金所日行情" />} />
      <CardContent>
        <DataTable rows={structure.contracts} aria-label="国债期货合约" pageSize={12} density="compact" scrollLabel="滚动查看国债期货合约"
          headerClassName="[&_th]:whitespace-nowrap" columns={[
            { label: "合约", value: (row) => row.symbol },
            { label: "品种期限", value: (row) => row.tenor_years },
            { label: "交割月", value: (row) => row.delivery },
            { label: "结算价（点）", value: (row) => row.settlement, className: "text-right" },
            { label: "持仓量（手）", value: (row) => row.open_interest, className: "text-right" },
          ]}>
          {(items) => items.map((row) => <TableRow key={row.symbol}>
            <TableCell className="font-medium tabular-nums">{row.symbol}</TableCell>
            <TableCell>{row.tenor_years} 年</TableCell>
            <TableCell className="tabular-nums">{row.delivery}</TableCell>
            <TableCell className="text-right tabular-nums">{format(row.settlement)}</TableCell>
            <TableCell className="text-right tabular-nums">{format(row.open_interest)}</TableCell>
          </TableRow>)}
        </DataTable>
      </CardContent>
    </Card>
  </WorkspaceGroup>;
}
