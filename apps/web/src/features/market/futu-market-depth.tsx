"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import { useState, useSyncExternalStore, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useSession } from "@/features/auth/session-context";
import { getJson } from "@/lib/api/core";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { chartHeadRefreshAt, marketRefreshDelay, type MarketSessionTiming } from "./market-session-refresh";

type Depth = OpenApiSchemas["FutuMarketDepthRead"];
type Book = OpenApiSchemas["FutuOrderBookRead"];
type Tick = OpenApiSchemas["FutuTickRead"];
type Kind = NonNullable<OpenApiSchemas["FutuMinuteAvailability"]["kind"]>;
const wideLayout = "(min-width: 1280px)";
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 6 });
const compact = new Intl.NumberFormat("zh-CN", { notation: "compact", maximumFractionDigits: 2 });
const sides = { buy: "买盘", sell: "卖盘", neutral: "中性", unknown: "未标记" };
const statusText = {
  ready: "暂无记录", unavailable: "暂不可用", permission: "行情权限不足",
  limited: "刷新受限", not_loaded: "等待读取行情", unsupported: "指数不设买卖盘",
};

function depthStatus(status: Depth["order_book"]["status"], hasRows: boolean, currentSession: boolean) {
  if (!currentSession && (status === "permission" || status === "limited")) {
    return hasRows ? "ready" : "not_loaded";
  }
  return status ?? "not_loaded";
}

function subscribeLayout(update: () => void) {
  const media = window.matchMedia(wideLayout);
  media.addEventListener("change", update);
  return () => media.removeEventListener("change", update);
}

function useFutuMarketDepth({ symbol, kind, active, session }: {
  symbol?: string; kind?: Kind; active: boolean; session?: MarketSessionTiming;
}) {
  const { accessToken, user } = useSession();
  return useQuery({
    queryKey: ["futu-market-depth", user?.id, symbol, kind],
    enabled: Boolean(active && accessToken && user?.id && symbol && kind),
    queryFn: ({ signal }) => getJson<Depth>(
      `/api/v1/market-monitor/futu/market-depth/${encodeURIComponent(symbol ?? "")}?${new URLSearchParams({ kind: kind ?? "" })}`,
      accessToken, signal,
    ),
    staleTime({ state }) {
      const at = chartHeadRefreshAt(state.data?.refresh_at, session, state.dataUpdatedAt);
      return Number.isFinite(at) ? Math.max(0, at - state.dataUpdatedAt) : 60_000;
    },
    refetchInterval({ state }) {
      const at = chartHeadRefreshAt(state.data?.refresh_at, session, state.dataUpdatedAt);
      if (!Number.isFinite(at) && state.data?.market_open === false && session?.open === false) return false;
      return marketRefreshDelay(Number.isFinite(at) ? at : Date.now() + 60_000, state.status === "error");
    },
    refetchOnWindowFocus: true,
    refetchIntervalInBackground: false,
    retry: false,
  });
}

function formatTime(zone: string, includeDate: boolean) {
  return new Intl.DateTimeFormat("zh-CN", {
    timeZone: zone, hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
    ...(includeDate ? { month: "2-digit", day: "2-digit" } : {}),
  });
}

function BookTable({ book }: { book: Book }) {
  const asks = book.asks.map((level, index) => ({ ...level, name: `卖${index + 1}` })).reverse();
  const bids = book.bids.map((level, index) => ({ ...level, name: `买${index + 1}` }));
  const max = Math.max(1, ...book.asks.map(({ quantity }) => quantity), ...book.bids.map(({ quantity }) => quantity));
  return <Table aria-label="买卖盘档位" className="text-xs tabular-nums whitespace-nowrap">
    <TableHeader><TableRow>
      <TableHead className="h-6 px-2">档位</TableHead><TableHead className="h-6 px-2 text-right">价格</TableHead>
      <TableHead className="h-6 px-2 text-right">数量</TableHead><TableHead className="h-6 px-2 text-right">笔数</TableHead>
    </TableRow></TableHeader>
    {[{ rows: asks, sell: true }, { rows: bids, sell: false }].map(({ rows, sell }) => <TableBody key={String(sell)}>
      {rows.map((level) => <TableRow key={level.name} className="border-0">
        <TableCell className={cn("px-2 py-0.5", sell ? "text-market-fall" : "text-market-rise")}>{level.name}</TableCell>
        <TableCell className="px-2 py-0.5 text-right">{number.format(level.price)}</TableCell>
        <TableCell className="relative px-2 py-0.5 text-right">
          <span aria-hidden="true" className={cn("absolute inset-y-0 right-0 rounded-sm",
            sell ? "bg-market-fall/15" : "bg-market-rise/15")} style={{ width: `${100 * level.quantity / max}%` }} />
          <span className="relative">{number.format(level.quantity)}</span>
        </TableCell>
        <TableCell className="px-2 py-0.5 text-right text-muted-foreground">
          {level.order_count == null ? "—" : number.format(level.order_count)}
        </TableCell>
      </TableRow>)}
    </TableBody>)}
  </Table>;
}

function TradesTable({ rows, zone }: { rows: readonly Tick[]; zone: string }) {
  const clock = formatTime(zone, false);
  return <div className="max-h-52 overflow-y-auto overscroll-contain" tabIndex={0} aria-label="逐笔成交列表">
    <Table aria-label="最近逐笔成交" className="text-xs tabular-nums whitespace-nowrap">
      <TableHeader><TableRow>
        <TableHead className="h-6 px-1.5">时间</TableHead><TableHead className="h-6 px-1.5 text-right">价格</TableHead>
        <TableHead className="h-6 px-1.5 text-right">数量</TableHead><TableHead className="h-6 px-1.5 text-right">成交额</TableHead>
        <TableHead className="h-6 px-1.5 text-right">方向</TableHead>
      </TableRow></TableHeader>
      <TableBody>{rows.map((tick) => <TableRow key={tick.sequence} className="border-0">
        <TableCell className="px-1.5 py-0.5"><time dateTime={tick.traded_at}>{clock.format(new Date(tick.traded_at))}</time></TableCell>
        <TableCell className="px-1.5 py-0.5 text-right">{number.format(tick.price)}</TableCell>
        <TableCell className="px-1.5 py-0.5 text-right">{number.format(tick.quantity)}</TableCell>
        <TableCell className="px-1.5 py-0.5 text-right" title={tick.amount == null ? undefined : number.format(tick.amount)}>
          {tick.amount == null ? "—" : compact.format(tick.amount)}
        </TableCell>
        <TableCell className={cn("px-1.5 py-0.5 text-right", tick.side === "buy" && "text-market-rise", tick.side === "sell" && "text-market-fall")}>
          {sides[tick.side]}
        </TableCell>
      </TableRow>)}</TableBody>
    </Table>
  </div>;
}

function DepthContent({ query, session }: { query: ReturnType<typeof useFutuMarketDepth>; session?: MarketSessionTiming }) {
  const [chosen, setChosen] = useState("");
  const { data } = query;
  if (!data) return <p role="status" className="px-2 py-3 text-xs text-muted-foreground">
    {query.isError ? "盘口暂不可用" : "正在读取买卖盘和逐笔成交…"}
  </p>;
  const marketOpen = session?.open ?? data.market_open;
  const { order_book: bookPart, recent_trades: tradesPart, time_zone: zone } = data;
  const books = bookPart.rows ?? [];
  const trades = tradesPart.rows ?? [];
  const currentSession = marketOpen && data.market_open && query.dataUpdatedAt >= (session?.changedAt ?? 0);
  const bookStatus = depthStatus(bookPart.status, books.length > 0, currentSession);
  const tapeStatus = depthStatus(tradesPart.status, trades.length > 0, currentSession);
  const message = (status: keyof typeof statusText) => !marketOpen && status === "not_loaded"
    ? "开市后自动更新" : statusText[status];
  const hasSnapshots = books.length > 0 || trades.length > 0;
  const book = books.find((row) => row.exchange === chosen) ?? books[0];
  const clock = formatTime(zone, true);
  const observation = (source: string | null | undefined) => source ? clock.format(new Date(source)) : null;
  const bookTime = observation(book?.observed_at ?? bookPart.received_at);
  const tapeTime = observation(tradesPart.received_at);
  return <ContentLayout layout="grid" spacing="compact">
    <p className="flex flex-wrap gap-x-1.5 px-2 text-xs text-muted-foreground">
      <span>富途 · 原始报价</span>
      <span>{marketOpen ? "每分钟更新" : hasSnapshots ? "休市 · 最近记录" : "休市"}</span>
      {query.isError ? <span>更新暂缓</span> : null}
    </p>
    <section aria-label="买卖盘" className="grid gap-1">
      <div className="flex flex-wrap items-center justify-between gap-1 px-2">
        <h3 className="text-xs font-semibold">买卖盘</h3>
        {books.length > 1 ? <Select value={book?.exchange || "_"} onValueChange={(value) => setChosen(value === "_" ? "" : value)}>
          <SelectTrigger aria-label="盘口交易所" className="h-7 w-auto px-2 text-xs"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{books.map(({ exchange }) =>
            <SelectItem key={exchange || "_"} value={exchange || "_"}>{exchange || "合单盘口"}</SelectItem>
          )}</SelectGroup></SelectContent>
        </Select> : book?.exchange ? <span className="text-xs text-muted-foreground">{book.exchange}</span> : null}
        {bookTime ? <span className="text-xs tabular-nums text-muted-foreground">{book?.observed_at ? "报价" : "读取"} {bookTime}</span> : null}
      </div>
      {book ? <BookTable book={book} /> : null}
      {!book || bookStatus !== "ready" ? <p className="px-2 text-xs text-muted-foreground">
        {message(bookStatus)}{book ? " · 显示最近记录" : ""}
      </p> : null}
    </section>
    <section aria-label="逐笔成交" className="grid gap-1 border-t pt-2">
      <div className="flex justify-between gap-1 px-2">
        <h3 className="text-xs font-semibold">逐笔成交</h3>
        {tapeTime ? <span className="text-xs tabular-nums text-muted-foreground">更新 {tapeTime}</span> : null}
      </div>
      {trades.length ? <TradesTable rows={trades} zone={zone} /> : null}
      {!trades.length || tapeStatus !== "ready" ? <p className="px-2 text-xs text-muted-foreground">
        {message(tapeStatus)}{trades.length ? " · 显示最近记录" : ""}
      </p> : null}
    </section>
  </ContentLayout>;
}

export function FutuMarketDepthLayout({ symbol, kind, active, session, children }: {
  symbol?: string; kind?: Kind; active: boolean; session?: MarketSessionTiming; children: ReactNode;
}) {
  const stockLabel = useStockLabel();
  const wide = useSyncExternalStore(subscribeLayout, () => window.matchMedia(wideLayout).matches, () => false);
  const [open, setOpen] = useState(false);
  const supported = Boolean(symbol && kind);
  const query = useFutuMarketDepth({ symbol, kind, active: active && (wide || open), session });
  return <div className={cn("grid min-h-0 min-w-0 flex-1 gap-3", supported && "xl:grid-cols-[minmax(0,1fr)_18rem]")}>
    <ContentLayout spacing="tight">
      {supported ? <Dialog open={open && !wide} onOpenChange={setOpen}>
        <DialogTrigger asChild>
          <Button type="button" variant="outline" size="sm" className="self-end xl:hidden">买卖盘与逐笔成交</Button>
        </DialogTrigger>
        <DialogContent size="compact">
          <DialogHeader><DialogTitle>买卖盘与逐笔成交</DialogTitle>
            <DialogDescription>{symbol && stockLabel(symbol)} 的富途盘口和最近成交</DialogDescription></DialogHeader>
          <DepthContent key={symbol} query={query} session={session} />
        </DialogContent>
      </Dialog> : null}
      {children}
    </ContentLayout>
    {supported && wide ? <aside aria-label="买卖盘与逐笔成交" className="min-w-0 self-start">
      <Card density="compact"><CardContent className="py-2">
        <DepthContent key={symbol} query={query} session={session} />
      </CardContent></Card>
    </aside> : null}
  </div>;
}
