"use client";

import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { InstrumentProfilePanel, marketAmount, useInstrumentMarketDetail, type MarketInstrumentTarget } from "@/features/market/instrument-market-panels";
import { readLocalMarketRegime, readMarketHistoryPage } from "@/features/market/market-monitor-client";
import type { StrategyWatchCode, StrategyWatchTarget } from "@/lib/api/strategy-watch";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { instrumentPath, isEtfBoard } from "./strategy-board-config";
import { BoardMetrics, formatBoardValue } from "./strategy-board-market";
import type { BoardAccess } from "./strategy-board-watch";

type Quote = OpenApiSchemas["MarketEquitySnapshotRow"];
const PriceChart = dynamic(() => import("@/features/market/wealth-market-chart").then((module) => module.WealthMarketChart), {
  ssr: false,
  loading: () => <LoadingState>正在加载日线图</LoadingState>,
});

export function StrategyBoardInstrument({ access, code, target, quote }: {
  access: BoardAccess; code: StrategyWatchCode; target: StrategyWatchTarget; quote?: Quote;
}) {
  const fund = isEtfBoard(code);
  const live = Boolean(target.eligible && target.quote_symbol);
  const selectedMarket: MarketInstrumentTarget = { kind: fund ? "fund" : "stock", symbol: target.quote_symbol ?? "", name: target.name };
  const history = useQuery({
    queryKey: ["strategy-board-instrument", access.owner, selectedMarket.kind, selectedMarket.symbol],
    queryFn: ({ signal }) => readMarketHistoryPage(access.token, fund ? "fund" : "stock", selectedMarket.symbol, null, signal),
    enabled: live, staleTime: 60_000,
  });
  const residualBoard = code.startsWith("C") || code === "E1";
  const local = useQuery({
    queryKey: ["strategy-board-local-state", access.owner, selectedMarket.symbol],
    queryFn: ({ signal }) => readLocalMarketRegime(access.token, selectedMarket.symbol, signal),
    enabled: live && residualBoard, staleTime: 60_000,
  });
  const showProfile = live && (fund || code.startsWith("A") || code === "E2");
  const profile = useInstrumentMarketDetail(selectedMarket, "profile", showProfile);
  const rows = history.data?.rows ?? [];
  const latest = rows.at(-1);
  const analytics = history.data?.analytics;
  const marketHref = `/market/instruments?kind=${fund ? "fund" : "stock"}&symbol=${encodeURIComponent(selectedMarket.symbol)}`;
  const brokerHref = `/decisions/external-facts?${new URLSearchParams({ market: target.market, symbol: target.symbol })}`;

  return <>
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle asChild><h2>{target.name} · 跟踪指标</h2></CardTitle>
          <div className="flex flex-wrap gap-2">
            <Button asChild variant="outline" size="sm"><Link href={live ? marketHref : instrumentPath(target)}>查看完整行情</Link></Button>
            <Button asChild variant="outline" size="sm"><Link href={brokerHref}>记录该标的成交</Link></Button>
          </div>
        </div>
        {latest ? <CardDescription>{latest.trade_date} 收盘 · {history.data?.source}
          {history.data?.status === "delayed" ? " · 行情延迟" : ""}</CardDescription> : null}
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {!live ? <EmptyState title="请先核对证券登记状态" />
          : history.isPending ? <LoadingState>正在读取日线和技术指标</LoadingState>
          : history.isError ? <ApiErrorAlert error={history.error} onRetry={() => void history.refetch()} />
          : !latest ? <EmptyState title="暂无可用的日线行情">证券已保留在跟踪列表中。</EmptyState>
          : <>
            <BoardMetrics metrics={[
              ["收盘价", latest.close, "number"],
              ["5 日动量", analytics?.momentum_5, "percent"],
              ["20 日动量", analytics?.momentum_20, "percent"],
              code === "C3" ? ["趋势加速度", latest.trend?.acceleration, "percent"]
                : code.startsWith("D") || code.startsWith("E") ? ["60 日最大回撤", analytics?.maximum_drawdown_60, "percent"]
                : code.startsWith("F") ? ["20 日波动率", analytics?.volatility_20, "percent"]
                : ["60 日动量", analytics?.momentum_60, "percent"],
            ]} />
            {!code.startsWith("F") ? <BoardMetrics metrics={[
              ["20 日趋势斜率（每日）", latest.trend?.slopes[20], "percent"],
              ["20 日趋势拟合度", latest.trend?.regression_r2[20], "number"],
            ]} /> : null}
            {code.startsWith("A") && quote ? <BoardMetrics metrics={[
              ["市盈率 TTM（倍）", quote.pe_ttm, "number"], ["市净率（倍）", quote.pb, "number"],
            ]} /> : null}
            {local.data?.state ? <div className="flex flex-wrap gap-x-3 gap-y-1 text-sm text-muted-foreground">
              <span>局部状态 {local.data.state.labels.join("、") || "未知"}</span>
              <span>20 日相对对数收益 {formatBoardValue(local.data.state.relative_log_return20, "percent")}</span>
              {local.data.trade_date ? <span>{local.data.trade_date}</span> : null}
            </div> : null}
            {residualBoard ? <p className="text-sm text-muted-foreground">残差强度和截面排名使用研究项目中冻结的市场、行业与个股资料。</p> : null}
            <PriceChart rows={rows} mode="price" priceDecimals={fund ? 3 : 2} volumeUnit={fund ? "份" : "股"} />
            <Table aria-label="最近收盘行情">
              <TableHeader><TableRow><TableHead>交易日</TableHead><TableHead>收盘价</TableHead>
                <TableHead>最高 / 最低</TableHead><TableHead>成交额</TableHead></TableRow></TableHeader>
              <TableBody>{rows.slice(-5).reverse().map((row) => <TableRow key={row.trade_date}>
                <TableCell>{row.trade_date}</TableCell><TableCell className="tabular-nums">{formatBoardValue(row.close)}</TableCell>
                <TableCell className="whitespace-nowrap tabular-nums">{formatBoardValue(row.high)} / {formatBoardValue(row.low)}</TableCell>
                <TableCell className="tabular-nums">{marketAmount(row.amount)}</TableCell>
              </TableRow>)}</TableBody>
            </Table>
          </>}
      </CardContent>
    </Card>
    {showProfile ? <InstrumentProfilePanel target={selectedMarket} profile={profile} quote={latest} /> : null}
  </>;
}
