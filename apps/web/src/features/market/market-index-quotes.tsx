"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import { ChartCandlestick } from "lucide-react";
import Link from "next/link";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { useSession } from "@/features/auth/session-context";
import { cn } from "@/lib/utils";

import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import { SeriesTrend } from "./series-trend";
import { MarketBenchmarkBoard } from "./market-benchmark-board";
import { MarketBoardHeader } from "./market-board-layout";
import { formatMarketNumber, formatMarketPercent, marketTone, readMarketBroadIndices, readMarketEqualWeight } from "./market-monitor-client";
import { isBeijingExchangeIndex } from "./stock-listing";

export function MarketIndexQuotes({ symbol, active }: { symbol: string; active: boolean }) {
  const { accessToken, user } = useSession();
  const details = useInstrumentMarketDialog();
  const enabled = active && Boolean(accessToken);
  const quotes = useQuery({
    queryKey: ["market-monitor-broad-indices", user?.id],
    queryFn: ({ signal }) => readMarketBroadIndices(accessToken!, signal),
    enabled, staleTime: 60_000, refetchInterval: 300_000, retry: false,
  });
  const equal = useQuery({
    queryKey: ["market-monitor-equal", user?.id],
    queryFn: ({ signal }) => readMarketEqualWeight(accessToken!, signal),
    enabled, staleTime: 20_000, retry: false,
    refetchInterval: (query) => query.state.data?.status === "loading" ? 2_000 : 300_000,
  });
  const items = quotes.data?.items.filter((item) => !isBeijingExchangeIndex(item.symbol)) ?? [];
  const sourceMissing = items.length && items.every((item) => item.status === "unconfigured" || item.symbol === "881001.WI");
  const latest = equal.data?.rows.at(-1);
  const status = equal.isPending || equal.data?.status === "loading" ? "正在核验交易日行情" :
    equal.data?.status === "unconfigured" ? "待配置 TuShare" :
      equal.isError || !equal.data || equal.data.status === "incomplete" ? "部分交易日尚未核齐" : "WealthQuant · TuShare";

  return <ContentLayout layout="grid">
    {sourceMissing ? <Alert>
      <AlertDescription className="flex flex-wrap items-center gap-2">
        TuShare 数据源尚未启用或凭据无法读取。
        <Button asChild variant="outline" size="sm" className="h-auto min-h-9 max-w-full whitespace-normal"><Link href="/data/sources">查看数据源</Link></Button>
      </AlertDescription>
    </Alert> : null}
    <MarketBenchmarkBoard items={items} pending={quotes.isPending} error={quotes.isError} live={enabled}
      retry={() => void quotes.refetch()} allowLookup initialSymbol={symbol} />
    <Card>
      <MarketBoardHeader title="全市场等权指数" meta="系统计算" actions={
        <Button variant="ghost" size="sm" disabled={!details} onClick={() => details?.open({
          kind: "equal-weight", symbol: "CN-A-EW", name: "全市场等权指数",
        })}><ChartCandlestick aria-hidden="true" />查看走势</Button>
      } />
      <CardContent className="grid items-center gap-4 md:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-2 tabular-nums">
          <strong className="text-2xl">{formatMarketNumber(latest?.close ?? null)}</strong>
          <span className={cn("font-semibold", marketTone(latest?.return_ratio ?? null))}>
            {formatMarketPercent(latest?.return_ratio ?? null)}
          </span>
          {latest ? <span className="text-sm text-muted-foreground">{latest.constituents.toLocaleString("zh-CN")} 只有效样本</span> : null}
          <span className="basis-full text-xs text-muted-foreground">{latest ? `${latest.trade_date} 收盘 · ` : ""}{status}</span>
        </div>
        <SeriesTrend wide values={equal.data?.rows.slice(-30).map((row) => row.close) ?? []} className="h-14 w-full text-primary md:h-16" />
      </CardContent>
    </Card>
  </ContentLayout>;
}
