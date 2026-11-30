"use client";

import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { RotateCw } from "lucide-react";
import { useId, useRef, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { DataTable } from "@/components/ui/data-table";
import { TableCell, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent } from "@/components/ui/tabs";
import { useSession } from "@/features/auth/session-context";
import { DataPlatformErrorState } from "@/features/data-platform/data-platform-presenters";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import { MarketStockGroupActions } from "./market-add-to-stock-group";
import { formatMarketNumber, formatMarketPercent, marketTone, readMarketStockBoard } from "./market-monitor-client";
import { MarketWorkspaceTabs, updateMarketQuery, useMarketQuery } from "./market-workspace-layout";
import { stockListingLabel } from "./stock-listing";

const views = [
  { value: "limit_up", label: "涨停榜" },
  { value: "limit_down", label: "跌停榜" },
  { value: "disclosures", label: "龙虎榜" },
  { value: "moves", label: "异动榜" },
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
  const searchId = useId();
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

  return <Card variant="flat" className="min-w-0">
    <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-x-4 gap-y-2">
      <div className="grid gap-1">
        <CardTitle asChild className="text-base"><h2>A 股收盘榜单</h2></CardTitle>
        <p className="text-xs text-muted-foreground">沪深京 A 股 · TuShare</p>
      </div>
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
    </CardHeader>
    <Tabs value={board} activationMode="manual" onValueChange={(value) => {
      updateMarketQuery({ board: value });
    }} className="min-w-0">
      <div className="px-4 max-sm:[&_[role=tab]]:px-2 sm:px-6"><MarketWorkspaceTabs label="榜单类型" views={views} /></div>
      <TabsContent value={board} className="mt-0 min-w-0">
        <CardContent className="grid min-w-0 gap-4 pt-4">
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
            <p className="text-xs text-muted-foreground">{noteFor(board, data)}</p>
            <FieldGroup className="w-full sm:w-auto">
              <Field className="gap-1">
                <FieldLabel htmlFor={searchId} className="sr-only">筛选代码或简称</FieldLabel>
                <Input ref={searchField} id={searchId} type="search" placeholder="筛选代码或简称" className="h-8 sm:w-52"
                  value={search} onChange={(event) => { setSearch(event.target.value); }} />
              </Field>
            </FieldGroup>
          </div>
          {query.isPending || query.isPlaceholderData ? <LoadingState>正在读取榜单…</LoadingState> :
            query.isError && !data ? <DataPlatformErrorState error={query.error} onRetry={() => void query.refetch()} /> :
            data?.status === "unconfigured" ? <EmptyState title="尚未启用股票榜单数据源"
              actionItems={[{ label: "查看数据源", href: "/data/sources" }]} /> :
            data?.status === "pending" ? <EmptyState title="榜单待更新" action={retry}>
              {board === "disclosures" ? "龙虎榜通常在交易日 20:00 后更新，可先切换至其他榜单。" : "榜单正在核验，请稍后重新加载。"}
            </EmptyState> : data?.status === "out_of_range" ? <EmptyState title="所选日期不在近 10 个交易日内"
              action={<Button variant="outline" size="sm" onClick={() => { updateMarketQuery({ day: undefined }); }}>返回最新交易日</Button>} /> :
            rows == null ? <EmptyState title="当前榜单暂不可用" action={retry}>请稍后重试，或切换至其他榜单。</EmptyState> :
            <>
              {missingLimits > 0 ? <Alert><AlertDescription>{missingLimits} 只股票的限价或日线未通过核验，已从该榜单排除。</AlertDescription></Alert> : null}
              {count === 0 ? <EmptyState title={rows.length ? "没有匹配的股票" : "该交易日没有符合条件的记录"}
                action={rows.length ? <Button variant="outline" size="sm" onClick={() => {
                  setSearch(""); searchField.current?.focus();
                }}>清除筛选</Button> : undefined} /> :
                <StockRankingTable board={board} entries={filtered} resetKey={`${board}:${date ?? ""}:${normalized}`} />}
            </>}
        </CardContent>
      </TabsContent>
    </Tabs>
  </Card>;
}

function StockRankingTable({ board, entries, resetKey }: { board: Board; resetKey: string; entries: { row: Row; rank: number }[] }) {
  const details = useInstrumentMarketDialog();
  const disclosure = board === "disclosures";
  const limit = board === "limit_up" || board === "limit_down";
  return <DataTable aria-label={views.find((view) => view.value === board)?.label}
    rows={entries} pageSize={15} resetKey={resetKey} initialSort={{ column: 0, direction: "ascending" }}
    className="min-w-[30rem] max-sm:[&_td]:px-2 max-sm:[&_th]:px-2" headerClassName="[&_th]:whitespace-nowrap" bodyClassName="[&_td]:py-1.5"
    columns={[
      { label: "排名", value: r => r.rank, className: "w-12 text-right" },
      { label: "股票", value: r => r.row.name ?? r.row.symbol, className: "sticky left-0 z-[1] min-w-36 bg-muted" },
      { label: disclosure ? "净买额" : "收盘价", value: r => disclosure ? r.row.net_amount_cny : r.row.close, firstDirection: "descending", className: "text-right" },
      { label: disclosure ? "披露涨跌幅" : "涨跌幅", value: r => r.row.change, firstDirection: "descending", className: "text-right" },
      { label: disclosure ? "披露收盘价" : "成交额", value: r => disclosure ? r.row.close : r.row.amount_cny, firstDirection: "descending", className: "text-right" },
      ...(disclosure ? [{ label: "上榜原因", value: ({ row }: { row: Row }) => row.reason, className: "min-w-48" }] : []),
      ...(limit ? [{ label: "限幅", value: ({ row }: { row: Row }) => row.limit_band, className: "text-right" }] : []),
    ]}>
    {shown => shown.map(({ row, rank }) => <TableRow key={`${row.symbol}:${rank}`}>
      <TableCell className="text-right tabular-nums text-muted-foreground">{rank}</TableCell>
      <TableCell className="sticky left-0 z-[1] bg-card">
        <div className="flex items-center justify-between gap-1">
          <Button variant="ghost" size="sm" className="h-auto min-w-0 items-start px-1.5 py-1 text-left" disabled={!details}
          onClick={() => details?.open({ kind: "stock", symbol: row.symbol, name: row.name ?? row.symbol, listing_board: row.listing_board })}>
          <span className="flex flex-col items-start leading-4">
            <span>{row.name || row.symbol}</span>
            <span className="text-xs tabular-nums text-muted-foreground">
              {[row.name ? row.symbol : null, stockListingLabel(row.symbol, row.listing_board)].filter(Boolean).join(" · ")}
            </span>
          </span>
          </Button>
          <MarketStockGroupActions symbol={row.symbol} name={row.name ?? row.symbol} iconOnly />
        </div>
      </TableCell>
      <TableCell className={cn("whitespace-nowrap text-right tabular-nums", disclosure && marketTone(row.net_amount_cny ?? null))}>
        {disclosure ? formatAmount(row.net_amount_cny, true) : formatMarketNumber(row.close)}
      </TableCell>
      <TableCell className={cn("text-right font-medium tabular-nums", marketTone(row.change))}>{formatMarketPercent(row.change)}</TableCell>
      <TableCell className="whitespace-nowrap text-right tabular-nums">
        {disclosure ? formatMarketNumber(row.close) : formatAmount(row.amount_cny)}
      </TableCell>
      {disclosure ? <TableCell className="max-w-64 whitespace-normal text-xs leading-relaxed text-muted-foreground">{row.reason ?? "—"}</TableCell> : null}
      {limit ? <TableCell className="text-right tabular-nums">{row.limit_band ? `${row.limit_band}%` : "—"}
        {row.one_price ? <span className="ml-2 text-xs text-muted-foreground">一字板</span> : null}
      </TableCell> : null}
    </TableRow>)}
  </DataTable>;
}
