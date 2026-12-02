"use client";

import dynamic from "next/dynamic";
import { useMemo, useState } from "react";

import { DataTable } from "@/components/ui/data-table";
import { LoadingState } from "@/components/ui/feedback-state";
import { TableCell, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";

import { marketAmount } from "./instrument-market-panels";
import { formatMarketNumber } from "./market-monitor-client";
import type { MarketChartProps } from "./wealth-market-chart";

const Chart = dynamic(() => import("./wealth-market-chart").then(({ WealthMarketChart }) => WealthMarketChart), {
  ssr: false,
  loading: () => <LoadingState>正在打开行情图…</LoadingState>,
});

export function MarketQuoteChart({ details, ...props }: MarketChartProps & {
  details?: { label: string; open?: boolean; onOpenChange?: (open: boolean) => void; originalCurrency?: boolean };
}) {
  const [localDetailsOpen, setLocalDetailsOpen] = useState(false);
  const detailsOpen = details?.open ?? localDetailsOpen;
  const price = useMemo(() => new Intl.NumberFormat("zh-CN", {
    minimumFractionDigits: props.priceDecimals ?? 2,
    maximumFractionDigits: props.priceDecimals ?? 2,
  }), [props.priceDecimals]);
  const minuteTime = useMemo(() => props.minuteTimeZone ? new Intl.DateTimeFormat("zh-CN", {
    timeZone: props.minuteTimeZone, year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  }) : undefined, [props.minuteTimeZone]);
  const quotePrice = (value: number | null | undefined) => value == null ? "—" : price.format(value);
  const volumeLabel = props.volumeUnit ? `成交量（${props.volumeUnit}）` : "成交量";
  return <div className={cn("flex min-w-0 flex-col gap-2", props.fitViewport && "flex-1")}>
    <Chart {...props} amountUnit={details?.originalCurrency ? "原币" : props.amountUnit} />
    {details && props.rows.length ? <details className="min-w-0 shrink-0 border-t pt-1.5 text-xs" open={detailsOpen}
      onToggle={(event) => (details.onOpenChange ?? setLocalDetailsOpen)(event.currentTarget.open)}>
      <summary className="cursor-pointer font-medium">{details.label}</summary>
      {detailsOpen ? <DataTable aria-label={details.label} className="whitespace-nowrap"
        containerClassName="mt-2 max-h-[min(45dvh,26rem)]" headerClassName="sticky top-0 z-10 bg-muted"
        rows={props.rows} pageSize={15} initialSort={{ column: 0, direction: "descending" }} columns={[
          { label: minuteTime ? "时间" : "日期", value: row => row.trade_date },
          { label: "开盘", value: row => row.open, className: "text-right" },
          { label: "最高", value: row => row.high, className: "text-right" },
          { label: "最低", value: row => row.low, className: "text-right" },
          { label: "收盘", value: row => row.close, className: "text-right" },
          { label: volumeLabel, value: row => row.volume, className: "text-right" },
          { label: details.originalCurrency ? "成交额（原币）" : "成交额", value: row => row.amount, className: "text-right" },
        ]}>
        {shown => shown.map(row => <TableRow key={row.trade_date}>
          <TableCell><time dateTime={row.trade_date}>{minuteTime?.format(new Date(row.trade_date)) ?? row.trade_date}</time></TableCell>
          <TableCell numeric>{quotePrice(row.open)}</TableCell>
          <TableCell numeric>{quotePrice(row.high)}</TableCell>
          <TableCell numeric>{quotePrice(row.low)}</TableCell>
          <TableCell numeric>{quotePrice(row.close)}</TableCell>
          <TableCell numeric>{row.volume?.toLocaleString("zh-CN") ?? "—"}</TableCell>
          <TableCell numeric>{details.originalCurrency ? formatMarketNumber(row.amount ?? null) : marketAmount(row.amount)}</TableCell>
        </TableRow>)}
      </DataTable> : null}
    </details> : null}
  </div>;
}
