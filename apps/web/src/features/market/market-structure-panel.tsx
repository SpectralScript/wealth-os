"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import dynamic from "next/dynamic";
import { useQuery } from "@tanstack/react-query";
import { ArrowDownWideNarrow, ArrowUpNarrowWide } from "lucide-react";
import Link from "next/link";
import { useId, useState, type ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { sortTableRows, type TableSort, useTablePager } from "@/components/ui/data-table";
import { TablePagination } from "@/components/ui/table-pagination";
import { Tabs, TabsContent } from "@/components/ui/tabs";
import { useSession } from "@/features/auth/session-context";
import { MetricHistoryButton, type HistoryDataset, type HistoryMetric, type HistorySubject } from "@/features/metrics/metric-history";
import { metricPoints } from "@/features/metrics/metric-history-data";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { MarketStockIndustryDirectory } from "./market-stock-industry-directory";
import { MarketFavoriteButton } from "./market-favorite-action";
import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import { MarketBoardControls, MarketBoardInfo } from "./market-board-controls";
import { MarketBoardBreadth, MarketBoardHeader, MarketBoardName, MarketBoardNotice } from "./market-board-layout";
import { MarketBoardChange, MarketBoardTable, type MarketBoardColumn } from "./market-board-table";
import { MarketMovementTiles, MarketScanViewSwitch, type MarketScanView } from "./market-scan-view";
import { MarketWorkspaceTabs } from "./market-workspace-layout";
import { formatMarketNumber, formatMarketPercent, marketTone, readMarketStructure } from "./market-monitor-client";
import { MarketPageQuoteReadout, MarketPageQuotes, marketPageQuoteKey, pageQuoteTarget, quoteSourceLabel, useMarketPageQuotes, type MarketPageQuote } from "./market-page-quotes";
import { SectorRotationComparison } from "./sector-rotation-comparison";

const SectorStrengthMap = dynamic(() => import("./sector-strength-map").then((module) => module.SectorStrengthMap), {
  ssr: false, loading: () => <div className="h-56 p-4"><LoadingState>正在打开收益分布…</LoadingState></div>,
});

type Group = OpenApiSchemas["SectorGroupRead"];
type Sector = OpenApiSchemas["SectorStructureRead"];
type Style = OpenApiSchemas["MarketStyleRead"];
const sectionTitles = { industries: "申万行业板块", themes: "题材板块", styles: "风格比较" } as const;
const industryViews = [
  { value: "level-one", label: "一级行业" },
  { value: "level-two", label: "二级行业" },
  { value: "stocks", label: "股票行业归属" },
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

export function MarketStructurePanel({ section, active = true }: { section: keyof typeof sectionTitles; active?: boolean }) {
  const id = useId();
  const { accessToken, user } = useSession();
  const details = useInstrumentMarketDialog();
  const [period, setPeriod] = useState("20");
  const [industryView, setIndustryView] = useState<string>("level-one");
  const query = useQuery({
    queryKey: ["market-monitor-structure", user?.id],
    queryFn: ({ signal }) => readMarketStructure(accessToken!, signal),
    enabled: active && !!accessToken, retry: false, staleTime: 60_000,
    refetchInterval: (query) => query.state.data?.status === "loading"
      ? (query.state.data.trade_date ? 20_000 : 4_000) : 300_000,
  });
  const data = query.data;
  const available = !!data?.trade_date;
  const pending = query.isPending || data?.status === "loading";
  const open = (row: { name: string; symbol: string }) => details?.open({
    kind: row.symbol === "CN-A-EW" ? "equal-weight" : "index", name: row.name, symbol: row.symbol,
  });
  const boardKind = section === "themes" ? "theme" : "industry";
  const openBoard = (row: Sector) => details?.open({
    kind: "board", boardKind, name: row.name, symbol: row.symbol, index: row.board_index,
  });
  const industry = section === "industries";
  const rotation = industry ? data?.industries : section === "themes" ? data?.themes : undefined;
  const [showRotation, setShowRotation] = useState(false);
  const canCompare = Boolean(rotation?.rows.length && (!industry || industryView === "level-one"));
  const comparing = canCompare && showRotation;
  const panel = <ContentLayout layout="grid">
    <section aria-labelledby={`${id}-title`} className="min-w-0">
    <Card>
      <MarketBoardHeader id={`${id}-title`} title={industry && industryView === "stocks" ? "股票行业归属" : sectionTitles[section]}
        meta={data?.trade_date && !(industry && industryView === "stocks") ? `${data.trade_date} 收盘` : undefined}
        actions={available && !(industry && industryView === "stocks") ? <>
          <SectorPeriodSelect value={period} onChange={setPeriod} />
          {canCompare && <Button type="button" variant="outline" size="sm" aria-pressed={comparing}
            onClick={() => setShowRotation(!comparing)}>{comparing ? "返回板块列表" : "查看轮动对比"}</Button>}
        </> : undefined} />
      {!available || !data ? <>
        <CardContent>
          {pending ? <LoadingState>正在核验板块行情与历史成分…</LoadingState> :
            data?.status === "unconfigured" ? <EmptyState title="TuShare 数据源尚未启用"
              action={<Button asChild variant="outline" size="sm"><Link href="/data/sources">查看数据源</Link></Button>} /> :
              <EmptyState title={`暂无可用的${sectionTitles[section]}行情`}
                action={<Button variant="outline" size="sm" onClick={() => void query.refetch()}>重试</Button>} />}
        </CardContent>
      </> : <>
        {pending || query.isError || data.status === "incomplete" ? <MarketBoardNotice tone={pending && !query.isError ? "info" : "warning"}
            action={query.isError ? <Button variant="outline" size="sm" onClick={() => void query.refetch()}>重试</Button> : undefined}>
            {query.isError ? "板块数据更新失败，显示上次结果。" :
              pending ? "正在更新板块数据，先显示已核验结果。" : "部分日线或成分尚未核齐，缺失指标留空。"}
          </MarketBoardNotice> : null}
        <div hidden={comparing}>
        {industry ? <>
            <TabsContent value="level-one" forceMount className="mt-0 data-[state=inactive]:hidden">
              <SectorTable active={active && industryView === "level-one"} group={data.industries} period={period} dates={data.rank_dates} tradeDate={data.trade_date ?? ""}
                reference={data.reference_returns[period]} onOpen={openBoard} />
            </TabsContent>
            <TabsContent value="level-two" forceMount className="mt-0 data-[state=inactive]:hidden">
              {data.industry_level_two ? <SectorTable active={active && industryView === "level-two"} group={data.industry_level_two} period={period}
                dates={data.rank_dates} tradeDate={data.trade_date ?? ""} reference={data.reference_returns[period]}
                parentNames={Object.fromEntries(data.industries.rows.map(row => [row.symbol, row.name]))}
                onOpen={openBoard} /> : <CardContent>
                {pending ? <LoadingState>正在读取申万二级行业…</LoadingState> : <EmptyState title="暂无可用的二级行业目录"
                  action={<Button variant="outline" size="sm" onClick={() => void query.refetch()}>重试</Button>} />}
              </CardContent>}
            </TabsContent>
            <TabsContent value="stocks" className="mt-0">
              <MarketStockIndustryDirectory active={active} />
            </TabsContent>
          </> : null}
        {section === "themes" ? <SectorTable active={active} group={data.themes} period={period}
          dates={data.rank_dates} tradeDate={data.trade_date ?? ""} reference={data.reference_returns[period]} themes onOpen={openBoard} /> : null}
        {section === "styles" ?
          <StyleTable active={active} rows={data.styles} tradeDate={data.trade_date} period={period} onOpen={open} />
        : null}
        </div>
      </>}
    </Card>
    </section>
    {comparing && data?.trade_date && rotation ? <div>
      <SectorRotationComparison group={rotation} period={period} themes={!industry}
        tradeDate={data.trade_date} rankDates={data.rank_dates} comparisonDates={data.comparison_dates ?? []}
        reference={data.reference_returns[period]} />
    </div> : null}
  </ContentLayout>;
  return industry
    ? <Tabs value={industryView} onValueChange={(value) => { setIndustryView(value); setShowRotation(false); }} activationMode="manual" className="grid min-w-0 gap-4">
      <MarketWorkspaceTabs label="申万行业目录" views={industryViews} level={2} />
      {panel}
    </Tabs>
    : panel;
}

export function SectorPeriodSelect({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const id = useId();
  return <FieldGroup className="w-auto"><Field orientation="horizontal" className="w-auto gap-2">
    <FieldLabel htmlFor={id} className="shrink-0">收益周期</FieldLabel>
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger id={id} className="h-9 w-auto"><SelectValue /></SelectTrigger>
      <SelectContent><SelectGroup>
        {["5", "20", "60"].map((days) => <SelectItem key={days} value={days}>{days} 日</SelectItem>)}
      </SelectGroup></SelectContent>
    </Select>
  </Field></FieldGroup>;
}

export function SectorTable({ group, period, dates, tradeDate, reference, themes = false, parentNames, onOpen, custom, active = true }: {
  group: Group; period: string; dates: string[]; tradeDate: string; reference?: number | null;
  themes?: boolean; parentNames?: Record<string, string>; onOpen: (row: Sector) => void;
  custom?: { history: (row: Sector) => HistoryDataset; actions: (row: Sector) => ReactNode };
  active?: boolean;
}) {
  const id = useId();
  const [order, setOrder] = useState<TableSort<SortMetric>>({ column: "absolute", direction: "descending" });
  const { column: sort, direction } = order;
  const ascending = direction === "ascending";
  const [positive, setPositive] = useState(false);
  const [keyword, setKeyword] = useState("");
  const [parent, setParent] = useState("all");
  const [display, setDisplay] = useState<MarketScanView | "scatter">("table");
  const [expandedColumns, setExpandedColumns] = useState(false);
  const search = keyword.trim().toUpperCase();
  const noun = custom ? "分组" : themes ? "题材" : "行业";
  const label = parentNames ? "二级行业指数目录" : `${custom ? "股票分组" : noun}强度与内部广度`;
  const displayMetric = sort === "name" ? "absolute" : sort;
  const [size, setSize] = useState(15);
  function value(row: Sector, metric: Exclude<SortMetric, "name">) {
    return {
      absolute: row.strengths[period]?.absolute_return,
      relative: row.strengths[period]?.relative_return,
      breadth: row.internals?.above_ma20,
      advance: row.internals?.advance_ratio,
      breadthChange: row.internals?.above_ma20_change_5,
      persistence: row.persistence.ratio,
      amount: row.internals?.amount_cny,
    }[metric];
  }
  const matching = group.rows
    .filter((row) => parent === "all" || row.parent_code === parent)
    .filter((row) => !search || row.name.toUpperCase().includes(search) || row.symbol.toUpperCase().includes(search))
    .filter((row) => !positive || ((row.strengths[period]?.absolute_return ?? 0) > 0 &&
      (row.strengths[period]?.relative_return ?? 0) > 0));
  const rows = display === "table" ? matching : sortTableRows(matching, row => sort === "name" ? row.name : value(row, sort), direction);
  const pager = useTablePager(rows.length, size, `${search}:${parent}:${positive}:${sort}:${ascending}:${period}`);
  const shown = rows.slice(pager.start, pager.start + size);
  function quoteSymbol(row: Sector) {
    return row.board_index?.kind === "published" ? row.board_index.symbol : undefined;
  }
  const quoteTargets = (items: readonly Sector[]) => !custom && active
    ? items.flatMap(row => { const symbol = quoteSymbol(row); return symbol ? [pageQuoteTarget("index", symbol)] : []; }) : [];
  const quotes = useMarketPageQuotes(display === "tiles" ? quoteTargets(shown) : [], active);
  const summary = <>
    <span>显示 {rows.length} / {group.rows.length} 个{noun}</span>
    <span>{custom ? "自编等权指数" : themes ? "TuShare Pro" : parentNames ? "申万 2021 二级行业" : "申万 2021 一级行业"}</span>
    <span>中证全指同期 {formatMarketPercent(reference ?? null)}</span>
    {themes && group.catalog_complete === false ? <span>部分市场目录待核对</span> : null}
  </>;
  type BoardRow = Sector & { quote?: MarketPageQuote };
  type ColumnId = SortMetric | "quote";
  function subject(row: Sector): HistorySubject | HistoryDataset {
    return custom ? custom.history(row) : { scope: themes ? "theme" : "sector", symbol: row.symbol, name: row.name, asOf: tradeDate || undefined };
  }
  const history = (row: Sector, key: string, label: string, unit: HistoryMetric["unit"], value: string) =>
    <MetricHistoryButton subject={subject(row)} metric={{ key, label, unit }}
      className="whitespace-nowrap px-0.5 [&>svg]:text-muted-foreground hover:[&>svg]:text-primary">{value}</MetricHistoryButton>;
  function metricColumn(metric: Exclude<SortMetric, "name">, label: string, render: (row: BoardRow) => ReactNode,
    detail = false): MarketBoardColumn<BoardRow, ColumnId> {
    return { id: metric, label, detail, numeric: true, firstDirection: "descending", value: (row) => value(row, metric), render,
      cellClassName: sortDisplay[metric].directional ? (row) => marketTone(value(row, metric) ?? null) : undefined };
  }
  const quoteColumn: MarketBoardColumn<BoardRow, ColumnId> = { id: "quote", label: "发布指数行情", numeric: true,
    render: (row) => <MarketPageQuoteReadout quote={row.quote} /> };
  const columns: MarketBoardColumn<BoardRow, ColumnId>[] = [
    { id: "name", label: noun, value: (row) => row.name, render: (row) => <MarketBoardName name={row.name} onOpen={() => onOpen(row)}
      actions={custom ? custom.actions(row) : active ? <MarketFavoriteButton target={{
        kind: themes ? "theme" : "industry", symbol: row.symbol, name: row.name,
      }} iconOnly /> : null} context={[
        parentNames && row.parent_code ? parentNames[row.parent_code] ?? row.parent_code : null,
        row.board_index?.relationship === "defines_membership" ? "成分来自指数" : null,
        row.board_index?.kind === "calculated" ? "自编指数" : null,
        row.board_index?.kind !== "calculated" && (!row.trade_date || row.trade_date !== tradeDate)
          ? row.trade_date ? `${row.trade_date} 延迟` : "暂无指数行情" : null,
        themes && row.membership_date ? `成分 ${row.membership_date}` : null,
      ].filter(Boolean).join(" · ")} /> },
    metricColumn("absolute", `近 ${period} 日涨跌幅`, (row) => <MarketBoardChange value={value(row, "absolute")}>
      {history(row, `absolute${period}`, `${period} 日绝对收益`, "percent", formatMarketPercent(value(row, "absolute") ?? null))}
    </MarketBoardChange>),
    metricColumn("relative", "超额（百分点）", (row) => history(row, `relative${period}`, `${period} 日相对中证全指收益`, "points", pointsText(value(row, "relative")))),
    metricColumn("advance", "上涨占比", (row) => <>
      {history(row, "advance", "上涨家数占比", "percent", progressText(value(row, "advance")))}
      {row.internals?.advance_eligible ? <span className="block text-xs text-muted-foreground">{counts.format(row.internals.advance_eligible)} 只有效</span> : null}
    </>),
    metricColumn("breadth", "MA20 以上", (row) => <>
      {history(row, "aboveMa20", "站上 20 日均线的比例", "percent", progressText(value(row, "breadth")))}
      {row.internals?.ma20_eligible ? <span className="block text-xs text-muted-foreground">{counts.format(row.internals.ma20_eligible)} 只有效</span> : null}
    </>),
    ...(!custom ? [quoteColumn] : []),
    metricColumn("breadthChange", "广度五日变化", (row) => <>
      {history(row, "breadthChange5", "20 日均线广度五日变化", "points", pointsText(value(row, "breadthChange")))}
      {row.breadth_weakening ? <Badge variant="secondary" className="ml-2">指数涨、广度降</Badge> : null}
    </>, true),
    metricColumn("amount", "成交额", (row) => history(row, "amount", "成分股成交额", "amount", amountText(value(row, "amount"))), true),
    metricColumn("persistence", `近 10 日前 ${group.top_k}`, (row) => <RankStrip subject={subject(row)} ranks={row.persistence.ranks}
      days={dates} top={group.top_k} ratio={row.persistence.ratio} />, true),
  ];
  const methodology = <MarketBoardInfo label="指标口径">
    <p>{custom ? "收益和广度按当前成分回看。修改成分后，历史结果随之重算。" : themes ?
      "题材采用各观察日最近可用的成分权重快照，题材间可有重叠。" : "行业广度按当日生效的申万成分及有效日线计算。"}</p>
    <p>超额收益以中证全指为基准，与广度变化均用百分点表示。</p>
    <p>近 10 个交易日逐日按 5 日收益排名。深色代表进入组内前 {group.top_k}，持续率为进入组内前 {group.top_k} 的交易日占比。</p>
  </MarketBoardInfo>;
  return <>
    <MarketBoardBreadth label={`当前结果 · 近 ${period} 日收益分布`}
      changes={matching.map((row) => row.trade_date === tradeDate ? row.strengths[period]?.absolute_return : null)} />
    <MarketBoardControls
      search={{ label: `筛选${noun}`, placeholder: custom ? "分组名称" : "名称或代码", value: keyword, onChange: setKeyword }}
      status={display !== "table" || !rows.length ? summary : undefined}
      statusActions={display !== "table" || !rows.length ? methodology : undefined}
      actions={<MarketScanViewSwitch value={display === "scatter" ? undefined : display} onChange={setDisplay}
        scatter={{ active: display === "scatter", onSelect: () => setDisplay("scatter") }} />}
      filters={{
        active: [
          ...(parentNames && parent !== "all" ? [{ id: "parent", label: parentNames[parent] ?? parent, remove: () => setParent("all") }] : []),
          ...(positive ? [{ id: "positive", label: "绝对与相对收益均为正", remove: () => setPositive(false) }] : []),
        ],
        clear: () => { setPositive(false); setParent("all"); },
        content: <FieldGroup layout="toolbar">
          {parentNames ? <Field orientation="horizontal" className="w-auto gap-2">
            <FieldLabel htmlFor={`${id}-parent`}>一级行业</FieldLabel>
            <Select value={parent} onValueChange={setParent}>
              <SelectTrigger id={`${id}-parent`} className="h-9"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>
                <SelectItem value="all">全部一级行业</SelectItem>
                {Object.entries(parentNames).map(([code, name]) => <SelectItem key={code} value={code}>{name}</SelectItem>)}
              </SelectGroup></SelectContent>
            </Select>
          </Field> : null}
          <Field orientation="horizontal" className="w-auto gap-2">
            <FieldLabel htmlFor={`${id}-sort`}>排序</FieldLabel>
            <Select value={sort} onValueChange={(value: SortMetric) => setOrder({ column: value, direction: value === "name" ? "ascending" : "descending" })}>
              <SelectTrigger className="h-9 w-auto" id={`${id}-sort`}><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>{Object.entries(sortOptions).map(([key, label]) => (
                <SelectItem key={key} value={key}>{label}</SelectItem>
              ))}</SelectGroup></SelectContent>
            </Select>
            <Button type="button" variant="outline" size="icon" className="size-9" onClick={() => setOrder({ column: sort, direction: ascending ? "descending" : "ascending" })}
              aria-label={ascending ? "当前升序，切换为降序" : "当前降序，切换为升序"}>
              {ascending ? <ArrowUpNarrowWide aria-hidden="true" /> : <ArrowDownWideNarrow aria-hidden="true" />}
            </Button>
          </Field>
          <Field orientation="horizontal" className="w-auto gap-2">
            <Checkbox id={`${id}-positive`} checked={positive} onCheckedChange={(state) => setPositive(state === true)} />
            <FieldLabel htmlFor={`${id}-positive`}>仅看绝对与相对收益均为正</FieldLabel>
          </Field>
        </FieldGroup>,
      }} />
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
      items={(custom ? rows : shown).map((row) => {
        const strength = row.strengths[period];
        const metricValue = value(row, displayMetric) ?? null;
        const symbol = quoteSymbol(row);
        const quote = symbol ? quotes[marketPageQuoteKey("index", symbol)] : undefined;
        return {
          id: row.symbol,
          name: row.name,
          value: metricValue,
          display: sortDisplay[displayMetric].format(metricValue),
          secondary: quote ? `${formatMarketNumber(quote.close ?? null)} · ${formatMarketPercent(quote.return_ratio ?? null)} · ${quoteSourceLabel(quote)}`
            : displayMetric === "absolute" ? (strength?.relative_return == null ? undefined : `超额 ${pointsText(strength.relative_return)} 个百分点`) :
            `绝对 ${formatMarketPercent(strength?.absolute_return ?? null)}`,
          note: row.board_index?.kind === "calculated" ? "自编指数" : row.trade_date !== tradeDate ? (row.trade_date ? `${row.trade_date} · 延迟` : "暂无指数行情") :
            `B20 ${progressText(row.internals?.above_ma20)} · 持续率 ${progressText(row.persistence.ratio)}`,
          open: () => onOpen(row),
        };
      })} /> : rows.length ? <MarketBoardTable<BoardRow, ColumnId> label={label} rows={rows} columns={columns} rowKey={(row) => row.symbol}
        summary={summary} info={methodology} columnView={{ expanded: expandedColumns, onChange: setExpandedColumns }}
        controlledSort={{ value: order, onChange: (next) => {
          if (next.column !== "quote") setOrder({ column: next.column, direction: next.direction });
        } }} pageSize={15} controlledPageSize={size} pageIndex={pager.index} onPageChange={pager.setPage}
        onPageSizeChange={(next) => { setSize(next); pager.setPage(0); }}
        renderPage={!custom ? (pageRows, renderRow) => <MarketPageQuotes targets={quoteTargets(pageRows)}>
          {(pageQuotes) => pageRows.map((row) => {
            const symbol = quoteSymbol(row);
            return renderRow({ ...row, quote: symbol ? pageQuotes[marketPageQuoteKey("index", symbol)] : undefined });
          })}
        </MarketPageQuotes> : undefined} /> : <CardContent>
      <EmptyState title={group.rows.length ? "没有条件匹配的板块" : "暂无可用的板块数据"}
        action={search || positive || parent !== "all" ? <Button variant="outline" size="sm" onClick={() => { setKeyword(""); setPositive(false); setParent("all"); }}>
          清除筛选
        </Button> : undefined} />
    </CardContent>}
    {rows.length > 15 && display === "tiles" && !custom
      ? <TablePagination label={label} page={pager.index} pageCount={pager.pages} pageSize={size}
        total={rows.length} onPageChange={pager.setPage} onPageSizeChange={next => { setSize(next); pager.setPage(0); }} /> : null}
  </>;
}

function RankStrip({ subject, ranks, days, top, ratio }: {
  subject: HistorySubject | HistoryDataset;
  ranks: readonly (number | null)[]; days: readonly string[]; top: number; ratio: number | null;
}) {
  const names = ranks.map((rank, index) => `${days[index]} ${rank == null ? "缺失" : `第 ${rank} 名`}`);
  const industry = "scope" in subject && subject.scope === "sector";
  const history: HistorySubject | HistoryDataset = industry ? { ...subject, scope: "rotation" } : "points" in subject ? subject : {
    name: subject.name, description: "最近十个交易日的组内名次", frequency: "日线",
    points: metricPoints(days, (day) => day, (day) => ({ rank: ranks[days.indexOf(day)] })),
  };
  return <div className="flex items-center gap-2">
    <div role="img" aria-label={names.join("，")} className="flex gap-0.5">
      {ranks.map((rank, index) => <span key={days[index]} title={names[index]} aria-hidden="true"
        className={cn("h-3 w-2 rounded-sm", rank == null ? "border border-dashed border-border" :
          rank <= top ? "bg-primary/85" : "bg-muted-foreground/20")} />)}
    </div>
    <MetricHistoryButton className="text-xs tabular-nums" subject={history} metric={industry ? {
      key: "persistence", label: `进入前 ${top} 名的持续率`, unit: "percent",
    } : { key: "rank", label: "组内名次", unit: "rank" }}
      comparison={industry ? { key: "rank", label: "组内名次", unit: "rank" } : undefined}>
      {progressText(ratio)}
    </MetricHistoryButton>
  </div>;
}

function StyleTable({ rows, period, tradeDate, onOpen, active }: {
  rows: readonly Style[]; period: string; tradeDate?: string | null; onOpen: (row: { name: string; symbol: string }) => void; active: boolean;
}) {
  const quotes = useMarketPageQuotes(rows.flatMap(row => [pageQuoteTarget("index", row.first_symbol),
    pageQuoteTarget("index", row.second_symbol)]), active);
  function latest(symbol: string) {
    const quote = quotes[marketPageQuoteKey("index", symbol)];
    return quote ? <span className="block whitespace-nowrap text-xs text-muted-foreground">
      {formatMarketNumber(quote.close ?? null)} · {formatMarketPercent(quote.return_ratio ?? null)} · {quoteSourceLabel(quote)}
    </span> : null;
  }
  function history(row: Style, key: string, label: string, unit: HistoryMetric["unit"], value: string) {
    const subject: HistorySubject = { scope: "style", symbol: row.key, name: row.name, asOf: tradeDate ?? undefined };
    return <MetricHistoryButton subject={subject} metric={{ key: `${key}${period}`, label: `${period} 日${label}`, unit }}>{value}</MetricHistoryButton>;
  }
  function benchmark(row: Style, position: "first" | "second") {
    const name = row[`${position}_name`];
    const symbol = row[`${position}_symbol`];
    const change = row.windows[period]?.[`${position}_return`] ?? null;
    return <>
      <Button size="sm" variant="link" className="h-auto p-0 text-foreground"
        onClick={() => onOpen({ name, symbol })}>{name}</Button>
      <span className={cn("block", marketTone(change))}>{history(row, position, `${name}收益`, "percent", formatMarketPercent(change))}</span>
      {latest(symbol)}
    </>;
  }
  return <>
    <MarketBoardTable label="市场风格同期收益对照" rows={rows} rowKey={(row) => row.key} columns={[
      { id: "style", label: "风格", value: row => row.name, render: (row) => row.name },
      { id: "first", label: "第一基准", value: row => row.windows[period]?.first_return, render: (row) => benchmark(row, "first") },
      { id: "second", label: "第二基准", value: row => row.windows[period]?.second_return, render: (row) => benchmark(row, "second") },
      { id: "spread", label: "第一减第二（百分点）", numeric: true, value: row => row.windows[period]?.spread,
        cellClassName: (row) => marketTone(row.windows[period]?.spread ?? null),
        render: (row) => history(row, "spread", "风格收益差", "points", pointsText(row.windows[period]?.spread)) },
    ]} />
    <p className="px-4 py-3 text-xs text-muted-foreground">每组使用固定基准和相同交易日区间。</p>
  </>;
}
