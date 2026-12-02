"use client";

import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import type { MarketPriceAdjustment } from "./market-monitor-client";

export const marketAdjustmentLabels = {
  forward_adjusted: "前复权", backward_adjusted: "后复权", raw: "不复权",
} satisfies Record<MarketPriceAdjustment, string>;

export function defaultMarketAdjustment(kind: string): MarketPriceAdjustment {
  return kind === "stock" || kind === "fund" ? "forward_adjusted" : "raw";
}

export function MarketChartAdjustmentControl({ value, onChange, compact = false }: {
  value: MarketPriceAdjustment; onChange: (value: MarketPriceAdjustment) => void; compact?: boolean;
}) {
  return <Select value={value} onValueChange={(next) => {
    if (next === "raw" || next === "forward_adjusted" || next === "backward_adjusted") onChange(next);
  }}>
    <SelectTrigger aria-label="价格复权" className={cn("h-8 w-28", compact && "h-7 w-[5.5rem] px-2 text-xs")}><SelectValue /></SelectTrigger>
    <SelectContent><SelectGroup>
      <SelectItem value="forward_adjusted">前复权</SelectItem>
      <SelectItem value="backward_adjusted">后复权</SelectItem>
      <SelectItem value="raw">不复权</SelectItem>
    </SelectGroup></SelectContent>
  </Select>;
}

export function MarketAdjustmentNotice({ status, showRaw }: {
  status: OpenApiSchemas["MarketMonitorSeries"]["adjustment_status"]; showRaw: () => void;
}) {
  if (!status || status === "ok") return null;
  const message = {
    partial: "部分历史缺少复权因子，已显示连续覆盖的区间。",
    missing: "所选区间缺少可核验的复权因子。",
    unavailable: "复权因子暂不可用。",
    permission: "当前行情数据源未开通复权因子权限。",
  }[status];
  return <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground" role="status">
    <span>{message}</span>
    <Button type="button" variant="outline" size="sm" onClick={showRaw}>查看不复权行情</Button>
  </div>;
}
