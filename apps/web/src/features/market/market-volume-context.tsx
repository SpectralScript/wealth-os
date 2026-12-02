"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useSession } from "@/features/auth/session-context";
import { getJson } from "@/lib/api/core";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { marketV5Names } from "./market-mechanisms";

type Context = OpenApiSchemas["VolumeContextRead"];
type Rules = OpenApiSchemas["VolumePriceContextRulesRead"];
type MarketBackground = OpenApiSchemas["VolumePriceMarketBackgroundRead"];

const regions = { low: "低位", middle: "中位", high: "高位" } as const;
const trends = { up: "上行", range: "震荡", down: "下行" } as const;
const risks = { low: "风险偏低", normal: "风险常态", high: "风险偏高", veto: "风险否决", unknown: "风险待核验" } as const;
export const volumeSetupStates = {
  forming: "形成中", watching: "待确认", confirmed: "已确认", failed: "已失效",
  expired: "未确认", interrupted: "走势中断",
} as const;
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const signed = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2, signDisplay: "exceptZero" });
const ratio = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const panelClass = "grid max-h-[var(--radix-popover-content-available-height)] w-96 max-w-[calc(100vw-2rem)] gap-3 overflow-y-auto p-3 text-xs";

function PricePosition({ analysis, price }: { analysis: Context; price: Intl.NumberFormat }) {
  const { range_low: low, range_high: high, location, region } = analysis;
  if (location == null || low == null || high == null || !region) {
    return <p className="text-muted-foreground">此前可比 K 线不足，价格位置暂缺。</p>;
  }
  return <div className="grid gap-1.5" aria-label="此前区间内的价格位置">
    <p className="flex flex-wrap items-baseline gap-x-1.5">
      <span className="font-medium">{regions[region]}</span>
      <span className="tabular-nums text-muted-foreground">区间位置 {percent.format(location)}</span>
    </p>
    <div aria-hidden="true" className="relative grid h-1.5 grid-cols-[1fr_3fr_1fr] gap-px rounded bg-muted">
      <div className="rounded-l bg-primary/15" /><div className="bg-primary/25" /><div className="rounded-r bg-primary/15" />
      <span className="absolute -top-0.5 h-2.5 w-0.5 rounded bg-primary"
        style={{ left: `${Math.max(0, Math.min(1, location)) * 100}%` }} />
    </div>
    <p className="flex justify-between tabular-nums text-muted-foreground">
      <span>区间下沿 {price.format(low)}</span><span>区间上沿 {price.format(high)}</span>
    </p>
  </div>;
}

function VolumeEvidence({ analysis, price }: { analysis: Context; price: Intl.NumberFormat }) {
  return <div className="grid gap-2.5">
    {analysis.interpretation ? <p>{analysis.interpretation}</p> : null}
    <PricePosition analysis={analysis} price={price} />
    <dl className="grid grid-cols-[auto_1fr] gap-x-2 gap-y-1 tabular-nums">
      <dt className="text-muted-foreground">价格变化</dt>
      <dd>{analysis.price_return == null ? "—" : signed.format(Math.expm1(analysis.price_return))}
        {analysis.return_basis ? `，较${analysis.return_basis === "open" ? "本根开盘" : "上一根收盘"}` : ""}
        {analysis.movement_in_ranges == null ? "" : `，常态振幅的 ${ratio.format(analysis.movement_in_ranges)} 倍`}</dd>
      <dt className="text-muted-foreground">此前趋势</dt>
      <dd>{analysis.trend ? trends[analysis.trend] : "样本不足"}
        {analysis.efficiency == null ? "" : `，方向效率 ${percent.format(analysis.efficiency)}`}</dd>
      {analysis.amount_agrees != null ? <>
        <dt className="text-muted-foreground">成交额</dt>
        <dd>{analysis.amount_agrees ? "与成交量同向异常" : "未达到同方向异常阈值"}</dd>
      </> : null}
    </dl>
  </div>;
}

export function MarketVolumeContext({ analysis, tradeDate, mainland, price, observing }: {
  analysis: Context;
  tradeDate: string;
  mainland: boolean;
  price: Intl.NumberFormat;
  observing: boolean;
}) {
  const { user, accessToken } = useSession();
  const [readRules, setReadRules] = useState(false);
  const [before, setBefore] = useState<string>();
  const rules = useQuery({
    queryKey: ["market-volume-price-context-rules", user?.id],
    queryFn: ({ signal }) => getJson<Rules>("/api/v1/market-monitor/volume-price-context-rules", accessToken, signal),
    enabled: readRules && Boolean(accessToken), staleTime: 30 * 60_000, retry: false,
  });
  const background = useQuery({
    queryKey: ["market-volume-price-background", user?.id, before],
    queryFn: ({ signal }) => getJson<MarketBackground | null>(
      `/api/v1/market-monitor/volume-price-market-background?before=${before}`, accessToken, signal,
    ),
    enabled: mainland && Boolean(before && accessToken), staleTime: 300_000, retry: false,
  });
  const selectedDay = tradeDate.slice(0, 10);
  const open = (isOpen: boolean) => {
    if (isOpen) {
      setReadRules(true);
      if (mainland) setBefore(selectedDay);
    }
  };
  const selected = rules.data?.combinations.find(({ code }) => code === analysis.combination);
  const market = before === selectedDay ? background.data : undefined;
  const backgroundText = mainland ? <div className="grid gap-1 rounded-md bg-muted/60 p-2 text-muted-foreground">
    <p className="font-medium text-foreground">A 股收盘背景</p>
    {market ? <div className="flex flex-wrap gap-x-2 gap-y-0.5">
      <time dateTime={market.trade_date}>{market.trade_date}</time>
      <span>{marketV5Names[market.market]}</span><span>{risks[market.risk]}</span>
      {market.breadth20 == null ? null : <span>20 日均线广度 {percent.format(market.breadth20)}</span>}
    </div> : <p>{before !== selectedDay ? "重新打开说明可读取所选日期的市场背景。"
      : background.isFetching ? "正在读取已收盘快照…" : "所选交易日之前暂无可用的收盘快照。"}</p>}
  </div> : null;
  const title = analysis.combination_label ?? "量价背景";

  return <>
    <Popover onOpenChange={open}>
      <PopoverTrigger asChild><Button variant={observing ? "outline" : "secondary"} size="sm" className="h-6 gap-1.5 rounded-full px-2 text-xs">
        {title}{analysis.region ? <span className="font-normal text-muted-foreground">{regions[analysis.region]}</span> : null}
      </Button></PopoverTrigger>
      <PopoverContent aria-label={title} align="start" collisionPadding={12} className={panelClass}>
        <p className="text-sm font-semibold">{title}</p>
        <VolumeEvidence analysis={analysis} price={price} />
        {backgroundText}
        {selected ? <dl className="grid grid-cols-[auto_1fr] gap-x-2 gap-y-1 border-t pt-2">
          {(["low", "middle", "high"] as const).map((key) => <div key={key} className="contents">
            <dt className={analysis.region === key ? "font-medium" : "text-muted-foreground"}>{regions[key]}</dt>
            <dd>{selected[key]}</dd>
          </div>)}
        </dl> : null}
        {rules.data ? <details className="border-t pt-2 text-muted-foreground">
          <summary className="cursor-pointer font-medium text-foreground">六种组合与量化口径</summary>
          <div className="mt-2 grid gap-2 leading-relaxed">
            <p>{rules.data.classification}</p><p>{rules.data.position}</p><p>{rules.data.trend}</p>
            <p>成交量衡量成交规模。判断净资金方向需要带方向的成交或订单数据。</p>
            {rules.data.combinations.map((rule) => <div key={rule.code} className="grid gap-1 border-t pt-2">
              <p className="font-medium text-foreground">{rule.label}</p>
              <dl className="grid grid-cols-[auto_1fr] gap-x-2">
                {(["low", "middle", "high"] as const).map((key) => <div key={key} className="contents">
                  <dt>{regions[key]}</dt><dd>{rule[key]}</dd>
                </div>)}
              </dl>
            </div>)}
          </div>
        </details> : rules.isError ? <Button variant="outline" size="sm" className="w-fit"
          onClick={() => void rules.refetch()}>重试读取口径</Button> : null}
      </PopoverContent>
    </Popover>
    {analysis.setups.map((setup) => {
      const rule = rules.data?.setups.find(({ code }) => code === setup.code);
      return <Popover key={setup.code} onOpenChange={open}>
        <PopoverTrigger asChild><Button variant={setup.status === "confirmed" ? "secondary" : "outline"} size="sm"
          className="h-6 gap-1 rounded-full px-2 text-xs">
          {setup.label}<span className="font-normal text-muted-foreground">{volumeSetupStates[setup.status]}</span>
        </Button></PopoverTrigger>
        <PopoverContent aria-label={setup.label} align="start" collisionPadding={12} className={panelClass}>
          <div className="flex flex-wrap items-baseline gap-x-2">
            <p className="text-sm font-semibold">{setup.label}</p>
            <span>{volumeSetupStates[setup.status]}{setup.resolved_after != null ? ` · 后第 ${setup.resolved_after} 根` : ""}</span>
          </div>
          {rule ? <div className="grid gap-1.5">
            <p>{rule.rule}</p><p>{rule.confirmation} 两根后仍无验证则结束观察。缺根、午休或跨日会中断确认。</p>
          </div> : <p>{rules.isFetching ? "正在读取确认规则…" : "确认规则暂不可用。"}</p>}
          <p className="tabular-nums">失效参考价 {price.format(setup.invalidation_price)}</p>
          <VolumeEvidence analysis={analysis} price={price} />
          {backgroundText}
        </PopoverContent>
      </Popover>;
    })}
  </>;
}
