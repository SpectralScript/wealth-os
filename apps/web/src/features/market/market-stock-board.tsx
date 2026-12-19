"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { RotateCw } from "lucide-react";
import { useId, useRef, useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Tabs, TabsContent } from "@/components/ui/tabs";
import { StockList } from "@/features/market/stock-list";
import { useSession } from "@/features/auth/session-context";
import { DataPlatformErrorState } from "@/features/data-platform/data-platform-presenters";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import { MarketStockGroupActions } from "./market-add-to-stock-group";
import { MarketBoardControls, MarketBoardInfo, MarketBoardResultsBar } from "./market-board-controls";
import { MarketBoardHeader, MarketBoardName, MarketBoardNotice } from "./market-board-layout";
import { MarketBoardChange, type MarketBoardColumn } from "./market-board-table";
import { formatMarketNumber, readMarketStockBoard } from "./market-monitor-client";
import { MarketPageQuoteReadout, MarketPageQuotes, marketPageQuoteKey, pageQuoteTarget, type MarketPageQuote } from "./market-page-quotes";
import { MarketWorkspaceTabs, updateMarketQuery, useMarketQuery } from "./market-workspace-layout";
import { stockListingLabel } from "./stock-listing";

const views = [
  { value: "limit_up", label: "涨停榜" },
  { value: "limit_down", label: "跌停榜" },
  { value: "disclosures", label: "龙虎榜" },
  { value: "moves", label: "涨跌幅绝对值榜" },
  { value: "turnover", label: "成交额榜" },
] as const;
type Board = (typeof views)[number]["value"];
type Row = OpenApiSchemas["StockRankRowRead"];
type Snapshot = OpenApiSchemas["MarketStockBoardRead"];

function noteFor(board: Board, data?: Snapshot) {
  switch (board) {
    case "limit_up": return "收盘封涨停，按当日成交额排序。";
    case "limit_down": return "收盘封跌停，按当日成交额排序。";
    case "disclosures": return "按披露净买额绝对值排序。同一股票的不同上榜原因分列。";
    case "moves": return data?.quotes
      ? `收盘涨跌幅绝对值达到 ${Math.round(data.quotes.move_threshold * 100)}%，按幅度取前 ${data.quotes.move_size} 只。` : "按收盘涨跌幅排序。";
    case "turnover": return data?.quotes ? `按当日成交额取前 ${data.quotes.turnover_size} 只。` : "按当日成交额排序。";
  }
}

function formatAmount(value: number | null | undefined, signed = false) {
  if (value == null) return "—";
  const [unit, divisor] = Math.abs(value) >= 1e8 ? ["亿元", 1e8] : Math.abs(value) >= 1e4 ? ["万元", 1e4] : ["元", 1];
  return `${formatMarketNumber(value / divisor, signed)}${unit}`;
}

export function MarketStockBoard({ active }: { active: boolean }) {
  const { accessToken, user } = useSession();
  const client = useQueryClient();
  const dateId = useId();
  const searchField = useRef<HTMLInputElement>(null);
  const location = useMarketQuery();
  const board = views.find(({ value }) => value === location.get("board"))?.value ?? "limit_up";
  const linkedDate = location.get("day");
  const date = linkedDate && /^\d{4}-\d{2}-\d{2}$/.test(linkedDate) && Number.isFinite(Date.parse(linkedDate)) &&
    new Date(linkedDate).toISOString().slice(0, 10) === linkedDate ? linkedDate : undefined;
  const [search, setSearch] = useState("");
  const section = board === "disclosures" ? "disclosures" : "quotes";
  const query = useQuery({
    queryKey: ["market-stock-board", user?.id, section, date],
    queryFn: ({ signal }) => readMarketStockBoard(accessToken!, section, date, signal),
    enabled: active && Boolean(accessToken),
    placeholderData: keepPreviousData,
    staleTime: 60_000,
    refetchInterval: ({ state }) => active && state.data?.status === "pending" ? 60_000 : false,
  });
  const data = query.isPlaceholderData ? undefined : query.data;
  const rows = board === "disclosures" ? data?.disclosures : data?.quotes?.[board];
  const normalized = search.trim().toUpperCase();
  const filtered = rows?.flatMap((row, index) =>
    row.symbol.includes(normalized) || row.name?.toUpperCase().includes(normalized) ? [{ row, rank: index + 1 }] : [],
  ) ?? [];
  const count = filtered.length;
  const days = query.data?.trading_days ?? client.getQueryData<Snapshot>(["market-stock-board", user?.id, "quotes", undefined])?.trading_days ?? [];
  const limitBoard = board === "limit_up" || board === "limit_down";
  const missingLimits = limitBoard && data?.quotes?.unverified_limits ? data.quotes.unverified_limits : 0;
  const retry = <Button type="button" variant="outline" size="sm" disabled={query.isFetching}
    onClick={() => void query.refetch()}><RotateCw aria-hidden="true" />重新加载</Button>;

  const label = views.find((view) => view.value === board)?.label ?? "股票榜单";
  const summary = rows ? `显示 ${count.toLocaleString("zh-CN")} / ${rows.length.toLocaleString("zh-CN")} 条记录` : undefined;
  const info = <MarketBoardInfo label="榜单口径">{noteFor(board, data)}</MarketBoardInfo>;

  return <Card className="overflow-hidden">
    <MarketBoardHeader title="A 股收盘榜单" meta={[data?.trade_date ? `${data.trade_date} 收盘` : null, "TuShare"].filter(Boolean).join(" · ")} actions={
      <FieldGroup className="w-auto">
        <Field orientation="horizontal" className="w-auto items-center gap-2">
          <FieldLabel htmlFor={dateId} className="shrink-0 whitespace-nowrap text-xs text-muted-foreground">交易日</FieldLabel>
          <Select value={date ?? "latest"} disabled={!days.length} onValueChange={(value) => {
            updateMarketQuery({ day: value === "latest" ? undefined : value });
          }}>
            <SelectTrigger id={dateId} className="h-8 w-auto tabular-nums"><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>
              <SelectItem value="latest">{days[0] ? `${days[0]} · 最新` : "最新交易日"}</SelectItem>
              {date && !days.slice(1).includes(date) ? <SelectItem value={date}>{date}</SelectItem> : null}
              {days.slice(1).map((day) => <SelectItem key={day} value={day}>{day}</SelectItem>)}
            </SelectGroup></SelectContent>
          </Select>
        </Field>
      </FieldGroup>
    } />
    <Tabs value={board} activationMode="manual" onValueChange={(value) => {
      updateMarketQuery({ board: value });
    }} className="min-w-0">
      <div className="px-[var(--panel-inset)] pt-3"><MarketWorkspaceTabs label="榜单类型" views={views} level={2} /></div>
      <TabsContent value={board} className="mt-0 min-w-0">
        <MarketBoardControls search={{ label: "筛选代码或简称", placeholder: "股票名称或代码", value: search, onChange: setSearch, inputRef: searchField }} />
        {query.isPending || query.isPlaceholderData ? <CardContent><LoadingState>正在读取榜单…</LoadingState></CardContent> :
          query.isError && !data ? <CardContent><DataPlatformErrorState error={query.error} onRetry={() => void query.refetch()} /></CardContent> :
          data?.status === "unconfigured" ? <CardContent><EmptyState title="尚未启用股票榜单数据源"
            actionItems={[{ label: "查看数据源", href: "/data/sources" }]} /></CardContent> :
          data?.status === "pending" ? <CardContent><EmptyState title="榜单待更新" action={retry}>
            {board === "disclosures" ? "龙虎榜通常在交易日 20:00 后更新，可先切换至其他榜单。" : "榜单正在核验，请稍后重新加载。"}
          </EmptyState></CardContent> : data?.status === "out_of_range" ? <CardContent><EmptyState title="所选日期不在近 10 个交易日内"
            action={<Button variant="outline" size="sm" onClick={() => { updateMarketQuery({ day: undefined }); }}>返回最新交易日</Button>} /></CardContent> :
          rows == null ? <CardContent><EmptyState title="当前榜单暂不可用" action={retry}>请稍后重试，或切换至其他榜单。</EmptyState></CardContent> :
          <>
            {missingLimits > 0 ? <MarketBoardNotice>{missingLimits} 只股票的限价或日线未通过核验，已从该榜单排除。</MarketBoardNotice> : null}
            {count === 0 ? <>
              <MarketBoardResultsBar status={summary} actions={info} />
              <CardContent><EmptyState title={rows.length ? "没有匹配的股票" : "该交易日没有符合条件的记录"}
                action={rows.length ? <Button variant="outline" size="sm" onClick={() => {
                  setSearch(""); searchField.current?.focus();
                }}>清除筛选</Button> : undefined} /></CardContent>
            </> : <StockRankingTable tradeDate={data?.trade_date ?? null} label={label} board={board} entries={filtered} summary={summary} info={info}
              resetKey={`${board}:${date ?? ""}:${normalized}`} live={active && !date && board !== "disclosures"} />}
          </>}
      </TabsContent>
    </Tabs>
  </Card>;
}

type RankingEntry = { row: Row; rank: number; quote?: MarketPageQuote };

function StockRankingTable({ tradeDate, label, board, entries, resetKey, live, summary, info }: {
  tradeDate: string | null; label: string; board: Board; entries: RankingEntry[]; resetKey: string; live: boolean; summary?: string; info: ReactNode;
}) {
  const stockLabel = useStockLabel();
  const details = useInstrumentMarketDialog();
  const disclosure = board === "disclosures";
  const limit = board === "limit_up" || board === "limit_down";
  const columns: MarketBoardColumn<RankingEntry>[] = [
    { id: "stock", label: "股票", value: ({ row }) => row.name ?? row.symbol, render: ({ row }) => {
      const name = row.name || row.symbol;
      return <MarketBoardName name={name === row.symbol ? stockLabel(row.symbol) : name}
        context={[name !== row.symbol ? row.symbol : null, stockListingLabel(row.symbol, row.listing_board)].filter(Boolean).join(" · ")}
        onOpen={details ? () => details.open({ kind: "stock", symbol: row.symbol, name, listing_board: row.listing_board }) : undefined}
        actions={<MarketStockGroupActions symbol={row.symbol} name={name} iconOnly />} />;
    } },
    { id: "rank", label: "排名", numeric: true, value: ({ rank }) => rank, render: ({ rank }) => <span className="text-muted-foreground">{rank}</span> },
    { id: "change", label: disclosure ? "披露涨跌幅" : "涨跌幅", numeric: true, firstDirection: "descending",
      value: ({ row }) => row.change, render: ({ row }) => <MarketBoardChange value={row.change} /> },
    { id: "close", label: disclosure ? "披露收盘价" : "收盘价", numeric: true, detail: disclosure, firstDirection: "descending",
      value: ({ row }) => row.close, render: ({ row }) => formatMarketNumber(row.close) },
  ];
  if (disclosure) columns.push(
    { id: "net", label: "净买额", numeric: true, firstDirection: "descending", value: ({ row }) => row.net_amount_cny,
      render: ({ row }) => <MarketBoardChange value={row.net_amount_cny}>{formatAmount(row.net_amount_cny, true)}</MarketBoardChange> },
    { id: "reason", label: "上榜原因", value: ({ row }) => row.reason, cellClassName: "min-w-36 max-w-64 text-xs text-muted-foreground",
      render: ({ row }) => row.reason ?? "—" },
  );
  else columns.push({ id: "amount", label: "成交额", numeric: true, firstDirection: "descending", value: ({ row }) => row.amount_cny,
    render: ({ row }) => formatAmount(row.amount_cny) });
  if (live) columns.push({ id: "quote", label: "最新价 / 涨跌幅", numeric: true,
    render: ({ quote }) => <MarketPageQuoteReadout quote={quote} /> });
  if (limit) columns.push({ id: "band", label: "限幅", numeric: true, detail: true, value: ({ row }) => row.limit_band,
    render: ({ row }) => <>{row.limit_band ? `${row.limit_band}%` : "—"}
      {row.one_price ? <span className="ml-2 text-xs text-muted-foreground">一字板</span> : null}</> });

  return <StockList<RankingEntry> scope={`ranking-${board}`} symbol={({ row }) => row.symbol} tradeDate={tradeDate}
    board={({ row }) => row.listing_board} label={label} rows={entries} rowKey={({ row, rank }) => `${row.symbol}:${rank}`} columns={columns}
    summary={summary} info={info} pageSize={15} resetKey={resetKey} initialSort={{ column: "rank", direction: "ascending" }}
    renderPage={live ? (shown, renderRow) => <MarketPageQuotes targets={shown.map(({ row }) => pageQuoteTarget("stock", row.symbol))}>
      {quotes => shown.map((entry) => renderRow({ ...entry, quote: quotes[marketPageQuoteKey("stock", entry.row.symbol)] }))}
    </MarketPageQuotes> : undefined} />;
}
