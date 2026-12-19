"use client";

import { useQuery } from "@tanstack/react-query";
import type { SeriesMarker, Time } from "lightweight-charts";
import { useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useSession } from "@/features/auth/session-context";
import { getJson } from "@/lib/api/core";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { MarketAnalysisRow } from "./market-analysis-row";
import type { WealthMarketChartRow } from "./wealth-market-chart-data";

type Rule = OpenApiSchemas["PricePhaseRuleRead"];
type Event = OpenApiSchemas["PricePhaseEventRead"];
type Phase = OpenApiSchemas["PricePhasePointRead"];

const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const descriptions = {
  insufficient: "有效样本不足", unclassified: "暂无明确阶段", conflict: "证据冲突，未归类",
} as const;
const states = {
  observing: "待收盘验证", confirmed: "已确认", failed: "已失效", expired: "观察期满", interrupted: "样本中断",
} as const;
const panel = "grid max-h-[var(--radix-popover-content-available-height)] w-96 max-w-[calc(100vw-1.5rem)] gap-2.5 overflow-y-auto p-3 text-xs";

export function pricePhaseLabels(phase: Phase) {
  return [phase.active ? `${phase.active.short_label}已确认` : undefined,
    ...phase.events
      .filter(({ code }) => code !== phase.active?.code)
      .map(({ short_label, status }) => `${short_label}${states[status]}`),
  ].filter((label): label is string => Boolean(label));
}

function Evidence({ event, price }: { event: Event; price: Intl.NumberFormat }) {
  return <dl aria-label="量化证据" className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 gap-y-1 tabular-nums">
    {event.evidence.map(({ label, value, unit }) => <div key={label} className="contents">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="text-right font-medium">{unit === "percent" ? percent.format(value)
        : unit === "price" ? price.format(value)
          : `${number.format(value)}${unit === "atr" ? " ATR" : unit === "ratio" ? " 倍" : " 日"}`}</dd>
    </div>)}
  </dl>;
}

function Rule({ rule }: { rule: Rule }) {
  return <div className="grid gap-1 leading-relaxed">
    <strong>{rule.label}</strong>
    <p>{rule.setup}</p>
    <p>{rule.confirmation}</p>
    <p className="text-muted-foreground">确认后最多跟踪 {rule.holding_limit} 个交易日，触及失效价可提前结束。</p>
  </div>;
}

export function MarketPricePhases({ phase, price }: { phase: Phase; price: Intl.NumberFormat }) {
  const { accessToken, user } = useSession();
  const [requested, setRequested] = useState(false);
  const catalog = useQuery({
    queryKey: ["market-price-phase-rules", user?.id],
    queryFn: ({ signal }) => getJson<Rule[]>("/api/v1/market-monitor/price-phase-rules", accessToken, signal),
    enabled: requested && Boolean(accessToken), staleTime: 30 * 60_000, retry: false,
  });
  const open = (value: boolean) => { if (value) setRequested(true); };
  const events = [
    ...(phase.active ? [phase.active] : []),
    ...phase.events.filter(({ code }) => code !== phase.active?.code),
  ];
  return <MarketAnalysisRow label="四阶段">
    {phase.state === "conflict" || !events.length ? <span className="text-muted-foreground">
      {phase.state === "active" ? descriptions.unclassified : descriptions[phase.state]}
    </span> : null}
    {events.map((event) => {
      const rule = catalog.data?.find(({ code }) => code === event.code);
      return <Popover key={`${event.code}:${event.origin_on}`} onOpenChange={open}>
        <PopoverTrigger asChild>
          <Button variant={event.status === "confirmed" ? "secondary" : "outline"} size="sm"
            className="h-6 gap-1 rounded-full px-2 text-xs font-normal">
            {event.label}<span className="text-muted-foreground">{states[event.status]}</span>
          </Button>
        </PopoverTrigger>
        <PopoverContent aria-label={event.label} align="start" collisionPadding={12} className={panel}>
          <InlineGroup align="baseline">
            <h3 className="text-sm font-semibold">{event.label}</h3><span>{states[event.status]}</span>
          </InlineGroup>
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 tabular-nums">
            <dt className="text-muted-foreground">原始观察日</dt><dd>{event.origin_on}</dd>
            <dt className="text-muted-foreground">{event.status === "confirmed" ? "确认日" : "判定日"}</dt>
            <dd>{event.resolved_on ?? "等待后续已收盘日线"}</dd>
            <dt className="text-muted-foreground">确认参考价</dt><dd>{price.format(event.confirmation_price)}</dd>
            <dt className="text-muted-foreground">失效参考价</dt><dd>{price.format(event.invalidation_price)}</dd>
          </dl>
          <div className="border-y py-2"><Evidence event={event} price={price} /></div>
          {rule ? <Rule rule={rule} /> : catalog.isFetching ? <p>正在读取量化规则…</p> : null}
        </PopoverContent>
      </Popover>;
    })}
    <Popover onOpenChange={open}>
      <PopoverTrigger asChild><Button variant="outline" size="sm" className="px-2"
        aria-label="查看四阶段规则">四阶段规则</Button></PopoverTrigger>
      <PopoverContent aria-label="四阶段量化规则" align="start" collisionPadding={12} className={panel}>
        <h3 className="text-sm font-semibold">个股日线的四阶段观察</h3>
        <p className="text-muted-foreground">阶段名称描述可见的价格与成交特征。持仓归属、锁仓或资金意图需要另有数据核实。</p>
        <p className="text-muted-foreground">使用至少 61 根有效日线。ATR 采用信号前 20 日的平均真实波幅，量比对照此前的成交量中位数。未复权窗口遇昨收参考价与前一根实际收盘价相差至少 2% 时重新积累样本。</p>
        <p className="text-muted-foreground">主图标记放在实际确认日。出现确认冲突时不归类，个股也可以只出现部分阶段。</p>
        {catalog.data?.map((rule) => <div key={rule.code} className="border-t pt-2"><Rule rule={rule} /></div>)}
        {catalog.isFetching ? <p>正在读取量化规则…</p> : null}
        {catalog.isError ? <Button variant="outline" size="sm" className="w-fit"
          onClick={() => void catalog.refetch()}>重试读取规则</Button> : null}
      </PopoverContent>
    </Popover>
  </MarketAnalysisRow>;
}

export function pricePhaseMarkers(
  rows: readonly WealthMarketChartRow[], colors: Record<Rule["code"], string>,
): SeriesMarker<Time>[] {
  let previous: Rule["code"] | undefined;
  const markers: SeriesMarker<Time>[] = [];
  for (const row of rows) {
    const active = row.price_phase?.active;
    if (active?.resolved_on === row.trade_date && active.code !== previous) {
      const above = active.code === "distribution";
      markers.push({
        time: row.trade_date, text: active.short_label, color: colors[active.code],
        position: above ? "aboveBar" : "belowBar",
        shape: above ? "arrowDown" : active.code === "advance" ? "arrowUp" : "circle",
        size: 0.8,
      });
    }
    previous = active?.code;
  }
  return markers;
}
