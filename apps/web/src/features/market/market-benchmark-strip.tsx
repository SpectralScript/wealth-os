"use client";

import { ChartLine, ChevronRight } from "lucide-react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { InlineGroup } from "@/components/layout/inline-group";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/ui/feedback-state";
import { useSession } from "@/features/auth/session-context";
import { cn } from "@/lib/utils";
import { SeriesTrend } from "./series-trend";
import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import {
  formatMarketNumber,
  formatMarketPercent,
  marketChange,
  marketTone,
  type MarketBenchmark,
  readMarketOverview,
} from "./market-monitor-client";

export function selectBenchmarks(items: MarketBenchmark[]) {
  return ["000001.SH", "000300.SH", "000905.SH", "000852.SH"].flatMap((symbol) => {
    const item = items.find((candidate) => candidate.symbol === symbol && candidate.close !== null);
    return item ? [item] : [];
  });
}

export function HomeMarket() {
  const { accessToken, user } = useSession();
  const details = useInstrumentMarketDialog();
  const overview = useQuery({
    queryKey: ["market-monitor-overview", user?.id],
    queryFn: ({ signal }) => readMarketOverview(accessToken!, signal),
    enabled: Boolean(accessToken),
    staleTime: 60000,
    retry: false,
  });
  const items = selectBenchmarks(overview.data?.items ?? []);
  if (overview.isPending) return <LoadingState>读取指数收盘数据</LoadingState>;
  if (!items.length)
    return (
      <Card density="compact">
        <CardContent>
          <InlineGroup>
            <span role="status" className="text-sm text-muted-foreground">
              {overview.isError ? "指数快照读取失败" : "暂无指数收盘数据"}
            </span>
            {overview.isError && (
              <Button variant="outline" size="sm" disabled={overview.isFetching} onClick={() => void overview.refetch()}>重试</Button>
            )}
            <Button asChild variant="outline" size="sm">
              <Link href="/market/overview">查看市场驾驶舱</Link>
            </Button>
          </InlineGroup>
        </CardContent>
      </Card>
    );
  return (
    <MarketBenchmarkStrip
      items={items}
      refreshFailed={overview.isError}
      open={(item) => details?.open({ kind: "index", name: item.name, symbol: item.symbol })}
    />
  );
}

export function MarketBenchmarkStrip({
  items,
  summaryDate,
  refreshFailed,
  open,
}: {
  items: MarketBenchmark[];
  summaryDate?: string | null;
  refreshFailed: boolean;
  open: (item: MarketBenchmark) => void;
}) {
  const trends = items.map(({ recent_closes: closes }) =>
    closes?.length >= 2 && closes.every(value => Number.isFinite(value) && value > 0)
      ? closes.map(value => value / closes[0] - 1) : []);
  const extent = trends.reduce((peak, values) => Math.max(peak, ...values.map(Math.abs)), 0);
  return (
    <Card density="compact">
      <CardHeader layout="toolbar">
        <InlineGroup align="baseline">
          <CardTitle asChild>
            <h2 className="flex items-center gap-2 sm:text-lg"><ChartLine aria-hidden className="size-5 text-primary" />宽基收盘快照</h2>
          </CardTitle>
          {trends.some(values => values.length > 0) && <span className="text-xs font-normal text-muted-foreground">
            相对各自首期收盘 · 统一纵轴 · 虚线为零
          </span>}
          {refreshFailed ? (
            <span role="status" className="text-xs text-muted-foreground">
              更新失败 · 显示上次报价
            </span>
          ) : null}
        </InlineGroup>
        <Button asChild size="sm" variant="ghost">
          <Link href="/market/indices#quotes">全部指数<ChevronRight aria-hidden /></Link>
        </Button>
      </CardHeader>
      <CardContent className="grid grid-cols-2 gap-px overflow-hidden rounded-b-lg bg-muted/40 p-0 lg:grid-cols-4">
        {items.map((item, index) => {
          const trend = trends[index];
          const showTrend = trend.length > 0;
          const periodChange = trend.at(-1) ?? null;
          const change = marketChange(item.close, item.previous_close);
          return (
            <Button
              key={item.symbol}
              variant="ghost"
              onClick={() => open(item)}
              className="flex h-auto min-w-0 flex-col items-stretch justify-start gap-1.5 focus-visible:ring-inset whitespace-normal rounded-none bg-card p-3 sm:p-4 xl:px-6 text-left tabular-nums"
            >
              <span className="flex flex-wrap items-baseline justify-between gap-x-1 text-sm font-semibold">
                {item.name}<span className="text-xs font-normal text-muted-foreground">{item.symbol}</span>
              </span>
              <span className="flex flex-wrap items-baseline justify-between gap-x-2 gap-y-0.5">
                <span className="text-lg font-semibold tracking-tight xl:text-2xl">{formatMarketNumber(item.close)}</span>
                <span className={cn("text-sm font-medium", marketTone(change))}>{formatMarketPercent(change)}</span>
              </span>
              {showTrend && <SeriesTrend values={trend} extent={extent} wide area className="!h-14 !w-full text-primary" />}
              <span className="mt-auto flex flex-wrap justify-between gap-1 text-xs font-normal text-muted-foreground">
                <span>
                {item.trade_date ?? "—"}
                {item.status === "delayed"
                  ? " · 上次可用"
                  : summaryDate && item.trade_date !== summaryDate
                    ? " · 与总览日期不同"
                    : ""}
                </span>
                {showTrend && <span>近 {trend.length} 期 <span className={marketTone(periodChange)}>{formatMarketPercent(periodChange)}</span></span>}
              </span>
            </Button>
          );
        })}
      </CardContent>
    </Card>
  );
}
