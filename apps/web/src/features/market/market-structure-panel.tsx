"use client";

import dynamic from "next/dynamic";
import { useQuery } from "@tanstack/react-query";
import { ArrowDownWideNarrow, ArrowUpNarrowWide } from "lucide-react";
import Link from "next/link";
import { useId, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { DataTable, sortTableRows, TableSortHead, useTablePager } from "@/components/ui/data-table";
import { TablePagination } from "@/components/ui/table-pagination";
import { Tabs, TabsContent } from "@/components/ui/tabs";
import { useSession } from "@/features/auth/session-context";
import { MetricHistoryButton, type HistoryMetric, type HistorySubject } from "@/features/metrics/metric-history";
import { metricPoints } from "@/features/metrics/metric-history-data";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import { MarketMovementTiles, MarketScanViewSwitch, type MarketScanView } from "./market-scan-view";
import { MarketWorkspaceTabs } from "./market-workspace-layout";
import { formatMarketNumber, formatMarketPercent, marketTone, readMarketStructure } from "./market-monitor-client";
import { SectorRotationComparison } from "./sector-rotation-comparison";

const SectorStrengthMap = dynamic(() => import("./sector-strength-map").then((module) => module.SectorStrengthMap), {
  ssr: false, loading: () => <div className="h-56 p-4"><LoadingState>正在打开收益分布…</LoadingState></div>,
});

type Group = OpenApiSchemas["SectorGroupRead"];
type Sector = OpenApiSchemas["SectorStructureRead"];
type Style = OpenApiSchemas["MarketStyleRead"];
const sectorViews = [
  { value: "industries", label: "行业主线" },
  { value: "themes", label: "题材观察" },
  { value: "styles", label: "风格对照" },
] as const;
const sortOptions = {
  name: "名称", advance: "上涨占比", breadthChange: "广度五日变化",
  absolute: "绝对收益", relative: "相对收益", breadth: "MA20 以上占比",
  persistence: "强势持续率", amount: "成交额",
} as const;
type SortMetric = keyof typeof sortOptions;
const counts = new Intl.NumberFormat("zh-CN");
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const progressText = (value?: number | null) => value == null ? "—" : percent.format(value);
const pointsText = (value?: number | null) => value == null ? "—" : formatMarketNumber(value * 100, true);
const amountText = (value?: number | null) => value == null ? "—" : `${formatMarketNumber(value / 1e8)} 亿`;
const sortDisplay = {
  absolute: { format: (value?: number | null) => formatMarketPercent(value ?? null), directional: true },
  relative: { format: pointsText, directional: true },
  advance: { format: progressText, directional: false },
  breadthChange: { format: pointsText, directional: true },
  breadth: { format: progressText, directional: false },
  persistence: { format: progressText, directional: false },
  amount: { format: amountText, directional: false },
} satisfies Record<Exclude<SortMetric, "name">, { format: (value?: number | null) => string; directional: boolean }>;

export function MarketStructurePanel({ active = true }: { active?: boolean }) {
  const id = useId();
  const { accessToken, user } = useSession();
  const details = useInstrumentMarketDialog();
  const [period, setPeriod] = useState("20");
  const query = useQuery({
    queryKey: ["market-monitor-structure", user?.id],
    queryFn: ({ signal }) => readMarketStructure(accessToken!, signal),
    enabled: active && !!accessToken, retry: false, staleTime: 60_000,
    refetchInterval: (query) => query.state.data?.status === "loading" ? 4_000 : 300_000,
  });
  const data = query.data;
  const available = !!data?.trade_date;
  const pending = query.isPending || data?.status === "loading";
  const open = (row: { name: string; symbol: string }) => details?.open({
    kind: row.symbol === "CN-A-EW" ? "equal-weight" : "index", name: row.name, symbol: row.symbol,
  });
  const openMembers = (row: Sector) => details?.open({ kind: "index", name: row.name, symbol: row.symbol }, "constituents");
  return <section id="market-structure" aria-labelledby={`${id}-title`} className="grid min-w-0 scroll-mt-24 gap-3">
    <Card variant="flat" className="min-w-0">
      {!available || !data ? <>
        <CardHeader className="px-4 py-3"><CardTitle asChild className="text-base"><h2 id={`${id}-title`}>行业与题材观察</h2></CardTitle></CardHeader>
        <CardContent className="px-4 pb-4">
          {pending ? <LoadingState>正在核验板块行情与历史成分…</LoadingState> :
            data?.status === "unconfigured" ? <EmptyState title="TuShare 数据源尚未启用"
              action={<Button asChild variant="outline" size="sm"><Link href="/data/sources">查看数据源</Link></Button>} /> :
              <EmptyState title="暂无可用的集合行情"
                action={<Button variant="outline" size="sm" onClick={() => void query.refetch()}>重试</Button>} />}
        </CardContent>
      </> : <Tabs defaultValue="industries" activationMode="manual" className="min-w-0">
        <CardHeader className="gap-3 px-4 py-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <CardTitle asChild className="text-base"><h2 id={`${id}-title`}>行业与题材观察</h2></CardTitle>
              <p className="text-xs text-muted-foreground">{data.trade_date} 收盘</p>
            </div>
            <FieldGroup className="w-auto">
              <Field orientation="horizontal" className="w-auto gap-2">
                <FieldLabel htmlFor={`${id}-period`} className="shrink-0">收益周期</FieldLabel>
                <Select value={period} onValueChange={setPeriod}>
                  <SelectTrigger id={`${id}-period`} className="h-8 w-auto"><SelectValue /></SelectTrigger>
                  <SelectContent><SelectGroup>
                    {["5", "20", "60"].map((value) => <SelectItem key={value} value={value}>{value} 日</SelectItem>)}
                  </SelectGroup></SelectContent>
                </Select>
              </Field>
            </FieldGroup>
          </div>
          {pending || query.isError || data.status === "incomplete" ? <div
            className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground" role="status">
            {query.isError ? "板块数据更新失败，显示上次结果。" :
              pending ? "正在更新板块数据，先显示已核验结果。" : "部分日线或成分尚未核齐，缺失指标留空。"}
            {query.isError ? <Button variant="outline" size="sm" onClick={() => void query.refetch()}>重试</Button> : null}
          </div> : null}
        </CardHeader>
        <div className="px-4"><MarketWorkspaceTabs label="集合分类" views={sectorViews} /></div>
        <TabsContent value="industries" forceMount className="mt-0 data-[state=inactive]:hidden">
          {data.industries.rows.length ? <SectorRotationComparison group={data.industries} period={period}
            tradeDate={data.trade_date ?? ""} rankDates={data.rank_dates} comparisonDates={data.comparison_dates ?? []}
            reference={data.reference_returns[period]} /> : null}
          <SectorTable group={data.industries} period={period} dates={data.rank_dates} tradeDate={data.trade_date ?? ""}
            reference={data.reference_returns[period]} onOpen={open} onOpenMembers={openMembers} />
        </TabsContent>
        <TabsContent value="themes" forceMount className="mt-0 data-[state=inactive]:hidden">
          {data.themes.rows.length ? <SectorRotationComparison group={data.themes} period={period} themes
            tradeDate={data.trade_date ?? ""} rankDates={data.rank_dates} comparisonDates={data.comparison_dates ?? []}
            reference={data.reference_returns[period]} /> : null}
          <SectorTable group={data.themes} period={period} dates={data.rank_dates} tradeDate={data.trade_date ?? ""}
            reference={data.reference_returns[period]} themes onOpen={open} onOpenMembers={openMembers} />
        </TabsContent>
        <TabsContent value="styles" className="mt-0">
          <StyleTable rows={data.styles} tradeDate={data.trade_date} period={period} onOpen={open} />
        </TabsContent>
      </Tabs>}
    </Card>
  </section>;
}

function SectorTable({ group, period, dates, tradeDate, reference, themes = false, onOpen, onOpenMembers }: {
  group: Group; period: string; dates: string[]; tradeDate: string; reference?: number | null;
  themes?: boolean; onOpen: (row: Sector) => void; onOpenMembers: (row: Sector) => void;
}) {
  const id = useId();
  const [sort, setSort] = useState<SortMetric>("absolute");
  const [ascending, setAscending] = useState(false);
  const [positive, setPositive] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [display, setDisplay] = useState<MarketScanView | "scatter">("table");
  const search = keyword.trim().toUpperCase();
  const label = themes ? "主题强度与内部广度" : "行业强度与内部广度";
  const displayMetric = sort === "name" ? "absolute" : sort;
  const [size, setSize] = useState(15);
  const changeByHeader = (metric: SortMetric) => {
    if (metric === sort) setAscending(!ascending);
    else { setSort(metric); setAscending(metric === "name"); }
  };
  const column = (metric: SortMetric, title: string = sortOptions[metric], className = "text-right") => (
    <TableSortHead className={className} direction={sort === metric ? (ascending ? "ascending" : "descending") : undefined}
      onSort={() => changeByHeader(metric)}>{title}</TableSortHead>
  );
  function value(row: Sector) {
    return {
      absolute: row.strengths[period]?.absolute_return,
      relative: row.strengths[period]?.relative_return,
      breadth: row.internals?.above_ma20,
      advance: row.internals?.advance_ratio,
      breadthChange: row.internals?.above_ma20_change_5,
      persistence: row.persistence.ratio,
      amount: row.internals?.amount_cny,
    }[displayMetric];
  }
  const matching = group.rows
    .filter((row) => !search || row.name.toUpperCase().includes(search) || row.symbol.toUpperCase().includes(search))
    .filter((row) => !positive || ((row.strengths[period]?.absolute_return ?? 0) > 0 &&
      (row.strengths[period]?.relative_return ?? 0) > 0));
  const rows = sortTableRows(matching, row => sort === "name" ? row.name : value(row), ascending ? "ascending" : "descending");
  const pager = useTablePager(rows.length, size, `${search}:${positive}:${sort}:${ascending}:${period}`);
  return <>
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-4 py-3">
      <div className="grid min-w-0 gap-1 text-xs text-muted-foreground">
        <p>{themes ? "中证主题观察组" : "申万 2021 一级行业"} · 中证全指同期 {formatMarketPercent(reference ?? null)}</p>
        <p role="status" className="tabular-nums">{rows.length} / {group.rows.length} 个{themes ? "主题" : "行业"}</p>
      </div>
      <FieldGroup className="w-auto flex-row flex-wrap items-center gap-x-3 gap-y-2">
        <Input type="search" aria-label={themes ? "筛选主题" : "筛选行业"} placeholder="名称或代码"
          className="h-8 w-40" value={keyword} onChange={(event) => setKeyword(event.target.value)} />
        <Field orientation="horizontal" className="w-auto gap-2">
          <FieldLabel htmlFor={`${id}-sort`}>排序</FieldLabel>
            <Select value={sort} onValueChange={(value: SortMetric) => { setSort(value); setAscending(value === "name"); }}>
            <SelectTrigger className="h-8 w-auto" id={`${id}-sort`}><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>{Object.entries(sortOptions).map(([key, label]) => (
              <SelectItem key={key} value={key}>{label}</SelectItem>
            ))}</SelectGroup></SelectContent>
          </Select>
          <Button type="button" variant="outline" size="icon" className="size-8" onClick={() => setAscending(!ascending)}
            aria-label={ascending ? "当前升序，切换为降序" : "当前降序，切换为升序"}>
            {ascending ? <ArrowUpNarrowWide aria-hidden="true" /> : <ArrowDownWideNarrow aria-hidden="true" />}
          </Button>
        </Field>
        <Field orientation="horizontal" className="w-auto gap-2">
          <Checkbox id={`${id}-positive`} checked={positive} onCheckedChange={(state) => setPositive(state === true)} />
          <FieldLabel htmlFor={`${id}-positive`}>仅看绝对与相对均为正</FieldLabel>
        </Field>
        <MarketScanViewSwitch value={display === "scatter" ? undefined : display} onChange={setDisplay} />
        <Button type="button" size="sm" variant={display === "scatter" ? "secondary" : "outline"}
          aria-pressed={display === "scatter"} onClick={() => setDisplay("scatter")}>收益分布</Button>
      </FieldGroup>
    </div>
    {display === "scatter" ? <SectorStrengthMap
      period={period} tradeDate={tradeDate} total={rows.length}
      points={rows.flatMap((row) => {
        const strength = row.strengths[period];
        return row.trade_date === tradeDate && strength?.absolute_return != null && strength.relative_return != null
          ? [{ id: row.symbol, name: row.name, absolute: strength.absolute_return, excess: strength.relative_return }] : [];
      })}
      onOpen={(id) => {
        const row = rows.find((item) => item.symbol === id);
        if (row) onOpen(row);
      }} /> : rows.length && display === "tiles" ? <MarketMovementTiles
      metric={displayMetric === "absolute" || displayMetric === "relative"
        ? `近 ${period} 日${sortOptions[displayMetric]}${displayMetric === "relative" ? "（百分点）" : ""}` : sortOptions[displayMetric]}
      directional={sortDisplay[displayMetric].directional}
      items={rows.map((row) => {
        const strength = row.strengths[period];
        const metricValue = value(row) ?? null;
        return {
          id: row.symbol,
          name: row.name,
          value: metricValue,
          display: sortDisplay[displayMetric].format(metricValue),
          secondary: displayMetric === "absolute" ? (strength?.relative_return == null ? undefined : `超额 ${pointsText(strength.relative_return)} 个百分点`) :
            `绝对 ${formatMarketPercent(strength?.absolute_return ?? null)}`,
          note: row.trade_date !== tradeDate ? (row.trade_date ? `${row.trade_date} · 延迟` : "暂无指数行情") :
            `B20 ${progressText(row.internals?.above_ma20)} · 持续率 ${progressText(row.persistence.ratio)}`,
          open: () => onOpen(row),
        };
      })} /> : rows.length ? <div className="min-w-0 [&>div]:max-h-[35rem]">
      <Table aria-label={label}
        className="min-w-[54rem] [&_td]:px-3 [&_td]:py-2 [&_th]:h-9 [&_th]:whitespace-nowrap [&_th]:px-3">
        <TableHeader className="sticky top-0 z-10 bg-muted"><TableRow>
          {column("name", themes ? "主题" : "行业", "sticky left-0 z-[1] border-r bg-muted pl-4")}
          {column("absolute")}
          {column("relative", "相对收益（百分点）")}
          {column("advance")}
          {column("breadth", "MA20 以上")}
          {column("breadthChange")}
          {column("amount")}
          {column("persistence", `近 10 日前 ${group.top_k}`)}
        </TableRow></TableHeader>
        <TableBody>{rows.slice(pager.start, pager.start + size).map((row) => {
          const result = row.strengths[period];
          const details = row.internals;
          const subject: HistorySubject = { scope: themes ? "theme" : "sector", symbol: row.symbol, name: row.name, asOf: tradeDate ?? undefined };
          const history = (key: string, label: string, unit: HistoryMetric["unit"], value: string) =>
            <MetricHistoryButton subject={subject} metric={{ key, label, unit }}>{value}</MetricHistoryButton>;
          return <TableRow key={row.symbol} className="tabular-nums">
            <TableHead scope="row" className="sticky left-0 z-[1] min-w-28 border-r bg-card pl-4">
              <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                <Button size="sm" variant="link" className="h-7 whitespace-normal p-0 text-left text-foreground"
                  onClick={() => onOpen(row)}>{row.name}</Button>
                <Button size="sm" variant="ghost" className="h-7 px-1.5 text-xs text-muted-foreground" aria-label={`查看${row.name}成分`}
                  onClick={() => onOpenMembers(row)}>成分</Button>
              </div>
              {row.trade_date !== tradeDate ? <span className="block text-xs text-muted-foreground">
                {row.trade_date ? `${row.trade_date} · 延迟` : "暂无指数行情"}
              </span> : null}
              {themes && row.membership_date ? <span className="block text-xs text-muted-foreground">成分 {row.membership_date}</span> : null}
            </TableHead>
            <TableCell className={cn("text-right font-medium", marketTone(result?.absolute_return ?? null))}>
              {history(`absolute${period}`, `${period} 日绝对收益`, "percent", formatMarketPercent(result?.absolute_return ?? null))}
            </TableCell>
            <TableCell className={cn("text-right", marketTone(result?.relative_return ?? null))}>{history(`relative${period}`, `${period} 日相对中证全指收益`, "points", pointsText(result?.relative_return))}</TableCell>
            <TableCell className="text-right">{history("advance", "上涨家数占比", "percent", progressText(details?.advance_ratio))}
              {details?.advance_eligible ? <span className="block text-xs text-muted-foreground">{counts.format(details.advance_eligible)} 只有效</span> : null}
            </TableCell>
            <TableCell className="text-right">{history("aboveMa20", "站上 20 日均线的比例", "percent", progressText(details?.above_ma20))}
              {details?.ma20_eligible ? <span className="block text-xs text-muted-foreground">{counts.format(details.ma20_eligible)} 只有效</span> : null}
            </TableCell>
            <TableCell className={cn("text-right", marketTone(details?.above_ma20_change_5 ?? null))}>
              {history("breadthChange5", "20 日均线广度五日变化", "points", pointsText(details?.above_ma20_change_5))}
              {row.breadth_weakening ? <Badge variant="secondary" className="ml-2">指数涨、广度降</Badge> : null}
            </TableCell>
            <TableCell className="text-right">{history("amount", "成分股成交额", "amount", amountText(details?.amount_cny))}</TableCell>
            <TableCell className="pr-4"><RankStrip subject={subject} ranks={row.persistence.ranks} days={dates} top={group.top_k} ratio={row.persistence.ratio} /></TableCell>
          </TableRow>;
        })}</TableBody>
      </Table>
      {rows.length > 15 ? <TablePagination label={label} page={pager.index} pageCount={pager.pages} pageSize={size}
        total={rows.length} onPageChange={pager.setPage} onPageSizeChange={next => { setSize(next); pager.setPage(0); }} /> : null}
    </div> : <CardContent className="p-4">
      <EmptyState title={group.rows.length ? "没有条件匹配的板块" : "暂无可用的板块数据"}
        action={search || positive ? <Button variant="outline" size="sm" onClick={() => { setKeyword(""); setPositive(false); }}>
          清除筛选
        </Button> : undefined} />
    </CardContent>}
    <p className="px-4 py-3 text-xs leading-relaxed text-muted-foreground">
      {display === "table" ? <>
      近 10 个交易日逐日按 5 日收益排名，深色代表进入组内前 {group.top_k}。广度变化以百分点计。
      </> : display === "tiles" ? <>持续率为近 10 日进入组内前 {group.top_k} 的比例。 </> : null}
      {themes ? " 主题采用各观察日最近可用的成分权重快照，主题间可有重叠。" : " 行业广度按当日生效的申万成分及有效日线计算。"}
    </p>
  </>;
}

function RankStrip({ subject, ranks, days, top, ratio }: {
  subject: HistorySubject;
  ranks: readonly (number | null)[]; days: readonly string[]; top: number; ratio: number | null;
}) {
  const names = ranks.map((rank, index) => `${days[index]} ${rank == null ? "缺失" : `第 ${rank} 名`}`);
  return <div className="flex items-center gap-2">
    <div role="img" aria-label={names.join("，")} className="flex gap-0.5">
      {ranks.map((rank, index) => <span key={days[index]} title={names[index]} aria-hidden="true"
        className={cn("h-3 w-2 rounded-sm", rank == null ? "border border-dashed border-border" :
          rank <= top ? "bg-primary/85" : "bg-muted-foreground/20")} />)}
    </div>
    <MetricHistoryButton className="text-xs tabular-nums" subject={subject.scope === "sector" ? { ...subject, scope: "rotation" } : {
      name: subject.name, description: "最近十个交易日的组内名次", frequency: "日线",
      points: metricPoints(days, (day) => day, (day) => ({ rank: ranks[days.indexOf(day)] })),
    }} metric={subject.scope === "sector" ? {
      key: "persistence", label: `进入前 ${top} 名的持续率`, unit: "percent",
    } : { key: "rank", label: "主题组内名次", unit: "rank" }}
      comparison={subject.scope === "sector" ? { key: "rank", label: "组内名次", unit: "rank" } : undefined}>
      {progressText(ratio)}
    </MetricHistoryButton>
  </div>;
}

function StyleTable({ rows, period, tradeDate, onOpen }: {
  rows: readonly Style[]; period: string; tradeDate?: string | null; onOpen: (row: { name: string; symbol: string }) => void;
}) {
  return <>
    <DataTable aria-label="市场风格同期收益对照" className="min-w-[36rem] [&_td]:px-3 [&_td]:py-2 [&_th]:h-9" rows={rows}
      columns={[
        { label: "风格", value: r => r.name, className: "sticky left-0 z-[1] border-r bg-muted pl-4" },
        { label: "第一基准", value: r => r.windows[period]?.first_return },
        { label: "第二基准", value: r => r.windows[period]?.second_return },
        { label: "第一减第二（百分点）", value: r => r.windows[period]?.spread, className: "pr-4 text-right" },
      ]}>
      {(shown) => shown.map((row) => {
          const outcome = row.windows[period];
          const subject: HistorySubject = { scope: "style", symbol: row.key, name: row.name, asOf: tradeDate ?? undefined };
          const history = (key: string, label: string, unit: HistoryMetric["unit"], value: string) =>
            <MetricHistoryButton subject={subject} metric={{ key: `${key}${period}`, label: `${period} 日${label}`, unit }}>{value}</MetricHistoryButton>;
          return <TableRow key={row.key} className="tabular-nums">
            <TableHead scope="row" className="sticky left-0 z-[1] w-28 border-r bg-card pl-4 sm:w-36">{row.name}</TableHead>
            <TableCell>
              <Button size="sm" variant="link" className="h-auto p-0 text-foreground"
                onClick={() => onOpen({ name: row.first_name, symbol: row.first_symbol })}>{row.first_name}</Button>
              <span className={cn("block", marketTone(outcome?.first_return ?? null))}>{history("first", `${row.first_name}收益`, "percent", formatMarketPercent(outcome?.first_return ?? null))}</span>
            </TableCell>
            <TableCell>
              <Button size="sm" variant="link" className="h-auto p-0 text-foreground"
                onClick={() => onOpen({ name: row.second_name, symbol: row.second_symbol })}>{row.second_name}</Button>
              <span className={cn("block", marketTone(outcome?.second_return ?? null))}>{history("second", `${row.second_name}收益`, "percent", formatMarketPercent(outcome?.second_return ?? null))}</span>
            </TableCell>
            <TableCell className={cn("pr-4 text-right font-medium", marketTone(outcome?.spread ?? null))}>{history("spread", "风格收益差", "points", pointsText(outcome?.spread))}</TableCell>
          </TableRow>;
        })}
    </DataTable>
    <p className="px-4 py-3 text-xs text-muted-foreground">每组使用固定基准和相同交易日区间。</p>
  </>;
}
