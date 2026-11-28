"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { marketWorkspaces } from "@/components/layout/main-navigation";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { TableCell, TableRow } from "@/components/ui/table";
import { DataTable } from "@/components/ui/data-table";
import { fetchPublicMarketOverview } from "@/lib/api/platform";
import { formatChinaDateTime } from "@/lib/time";
import { cn } from "@/lib/utils";
import type { PublicMarketItem, PublicMarketOverview } from "@/types/public-market";

const indexCodes: Record<string, string> = {
  sh000300: "000300.SH",
  sh000905: "000905.SH",
};

type MarketState =
  | { status: "loading"; data?: undefined; error?: undefined }
  | { status: "ready"; data: PublicMarketOverview; error?: undefined }
  | { status: "error"; data?: undefined; error: string };

const MARKET_REFRESH_INTERVAL = 60_000;

function formatMarketTime(value: string | null | undefined) {
  if (!value) {
    return "暂无时间";
  }

  return formatChinaDateTime(value);
}

function formatNumber(value: number | null, digits = 2) {
  if (value === null) {
    return "--";
  }

  return value.toLocaleString("zh-CN", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

function formatPrice(item: PublicMarketItem) {
  return formatNumber(item.price, item.price !== null && item.price < 20 ? 4 : 2);
}

function formatSignedNumber(value: number | null, digits = 2) {
  if (value === null) {
    return "--";
  }

  const prefix = value > 0 ? "+" : "";
  return `${prefix}${formatNumber(value, digits)}`;
}

function formatSignedPercent(value: number | null) {
  if (value === null) {
    return "--";
  }

  const prefix = value > 0 ? "+" : "";
  return `${prefix}${formatNumber(value, 2)}%`;
}

function changeTone(value: number | null) {
  if (value === null || value === 0) {
    return "text-muted-foreground";
  }

  return value > 0 ? "text-success" : "text-danger";
}

function buildSparklinePath(points: number[], width: number, height: number) {
  if (points.length < 2) {
    return "";
  }

  const min = Math.min(...points);
  const max = Math.max(...points);
  const range = max - min || 1;

  return points
    .map((point, index) => {
      const x = (index / (points.length - 1)) * width;
      const y = height - ((point - min) / range) * height;
      return `${index === 0 ? "M" : "L"} ${x.toFixed(2)} ${y.toFixed(2)}`;
    })
    .join(" ");
}

function MarketSparkline({ item }: { item: PublicMarketItem }) {
  const width = 148;
  const height = 44;
  const path = buildSparklinePath(item.points, width, height);
  const strokeClass = item.change_percent !== null && item.change_percent < 0 ? "stroke-danger" : "stroke-success";
  if (!path) return <span className="text-muted-foreground" aria-label="暂无走势">—</span>;

  return (
    <svg
      aria-label={`${item.name} ${item.points.length > 2 ? "盘中走势" : "两个报价点"}`}
      className="h-12 w-full sm:min-w-32"
      role="img"
      viewBox={`0 0 ${width} ${height}`}
    >
      <line className="stroke-border" strokeDasharray="3 4" x1="0" x2={width} y1={height / 2} y2={height / 2} />
      <path className={strokeClass} d={path} fill="none" strokeLinecap="round" strokeLinejoin="round" strokeWidth="2.4" />
    </svg>
  );
}

export function PublicMarketPanel({ linkToIndex = false, overseasOnly = false }: {
  linkToIndex?: boolean;
  overseasOnly?: boolean;
}) {
  const [market, setMarket] = useState<MarketState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let mounted = true;

    const loadMarket = () => {
      fetchPublicMarketOverview()
        .then((data) => {
          if (mounted) {
            setMarket({ status: "ready", data });
          }
        })
        .catch(() => {
          if (mounted) {
            setMarket({
              status: "error",
              error: "公开行情暂不可用，请稍后刷新。",
            });
          }
        });
    };

    loadMarket();
    const timer = window.setInterval(loadMarket, MARKET_REFRESH_INTERVAL);

    return () => {
      mounted = false;
      window.clearInterval(timer);
    };
  }, [attempt]);
  return (
    <Card className="bg-card/90 shadow-panel">
      <CardHeader className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <div>
          <CardTitle asChild className="text-lg">
            <h2>{overseasOnly ? "海外市场参考" : "公开市场概览"}</h2>
          </CardTitle>
        </div>
        {market.status === "ready" ? (
          <div className="text-sm leading-6 text-muted-foreground lg:text-right">
            <p>{market.data.source} · 每分钟刷新</p>
            <p>更新时间：{formatMarketTime(market.data.updated_at)}</p>
          </div>
        ) : null}
      </CardHeader>
      <CardContent>
        {market.status === "ready" ? (
          <DataTable aria-label="公开基准行情" className="min-w-[34rem]" rows={market.data.items.filter((item) => !overseasOnly || !indexCodes[item.symbol])} headerRowClassName="bg-muted/35"
            columns={[
              { label: "公开基准", value: r => r.name, className: "sticky left-0 z-[1] bg-muted" },
              { label: "市场", value: r => r.market },
              { label: "现价", value: r => r.price },
              { label: "涨跌幅", value: r => r.change_percent },
              { label: "走势" },
            ]}>
            {(shown) => shown.map((item) => (
                  <TableRow key={item.symbol}>
                    <TableCell className="sticky left-0 z-[1] bg-card px-2 py-1 sm:p-4">
                      {linkToIndex && indexCodes[item.symbol] ? (
                        <Link className="font-semibold text-primary underline-offset-4 hover:underline" href={`${marketWorkspaces.indices.href}?symbol=${indexCodes[item.symbol]}`}>
                          {item.name}
                        </Link>
                      ) : <p className="font-semibold text-foreground">{item.name}</p>}
                      <p className="mt-1 text-xs text-muted-foreground">{formatMarketTime(item.updated_at)}</p>
                    </TableCell>
                    <TableCell className="px-2 py-1 text-muted-foreground sm:p-4">{item.market}</TableCell>
                    <TableCell className="px-2 py-1 font-semibold tabular-nums text-foreground sm:p-4 sm:text-lg">
                      {formatPrice(item)}
                    </TableCell>
                    <TableCell className={cn("px-2 py-1 font-semibold tabular-nums sm:p-4", changeTone(item.change_percent))}>
                      <p>{formatSignedPercent(item.change_percent)}</p>
                      <p className="mt-1 text-xs">{formatSignedNumber(item.change, item.price !== null && item.price < 20 ? 4 : 2)}</p>
                    </TableCell>
                    <TableCell className="px-2 py-1 sm:p-4">
                      <MarketSparkline item={item} />
                    </TableCell>
                  </TableRow>
                ))}
          </DataTable>
        ) : market.status === "loading" ? (
          <div className="flex flex-col gap-3">
            <Skeleton className="h-12 rounded-lg" />
            <Skeleton className="h-12 rounded-lg" />
            <Skeleton className="h-12 rounded-lg" />
          </div>
        ) : (
          <Alert variant="destructive">
            <AlertDescription className="flex flex-wrap items-center gap-3">
              <span>{market.error}</span>
              <Button size="sm" type="button" variant="outline" onClick={() => {
                setMarket({ status: "loading" });
                setAttempt((value) => value + 1);
              }}>重新读取</Button>
            </AlertDescription>
          </Alert>
        )}
      </CardContent>
    </Card>
  );
}
