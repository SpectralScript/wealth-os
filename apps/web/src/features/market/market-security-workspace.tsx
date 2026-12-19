import { useStockLabel } from "@/features/market/stock-label";
import { ChartCandlestick } from "lucide-react";

import { WorkspaceSplit } from "@/components/layout/page-layout";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { EmptyState } from "@/components/ui/feedback-state";
import { cn } from "@/lib/utils";

import { InlineInstrumentMarket } from "./instrument-market-dialog";
import type { MarketInstrumentTarget } from "./instrument-market-panels";
import { MarketBoardHeader } from "./market-board-layout";
import { MarketInstrumentSearch } from "./market-instrument-search";
import { beijingStockMessage } from "./stock-listing";

export function MarketSecurityWorkspace({ kind, example, recent, selected, onSelect, lookup, unsupportedSymbol }: {
  kind: "stock" | "fund";
  example: string;
  recent: readonly MarketInstrumentTarget[];
  selected?: MarketInstrumentTarget;
  onSelect: (item: MarketInstrumentTarget) => void;
  lookup?: string;
  unsupportedSymbol?: string;
}) {
  const stockLabel = useStockLabel();
  const fund = kind === "fund";
  return <WorkspaceSplit columns="single" className={selected
    ? "2xl:grid-cols-[minmax(14rem,17rem)_minmax(0,1fr)]" : "lg:grid-cols-[minmax(17rem,2fr)_minmax(0,3fr)] lg:items-stretch"}>
    <Card className={cn(selected && "2xl:sticky 2xl:top-24")}>
      <MarketBoardHeader title={fund ? "ETF 与场内基金查询" : "股票查询"} />
      <CardContent className={cn("grid min-w-0 content-start gap-4", selected && recent.length > 1 && "lg:grid-cols-[minmax(14rem,2fr)_minmax(0,3fr)] 2xl:grid-cols-1")}>
        <div className="min-w-0 max-w-xl 2xl:max-w-none">
          <MarketInstrumentSearch scope={kind} label={fund ? "搜索 ETF 或场内基金" : "搜索股票"}
            initialValue={selected?.symbol ?? lookup ?? ""} searchOnMount={!selected && Boolean(lookup)}
            onSelect={onSelect} stockGroupActions />
        </div>
        {selected && recent.length > 1 ? <RecentSecurities items={recent} selected={selected.symbol} onSelect={onSelect} /> : null}
      </CardContent>
    </Card>
    {selected ? <Card className="overflow-hidden">
      <InlineInstrumentMarket key={`${kind}:${selected.symbol}`} target={selected} />
    </Card> : unsupportedSymbol ? <Card><CardContent>
      <EmptyState title={beijingStockMessage}>{unsupportedSymbol}</EmptyState>
    </CardContent></Card> : <Card variant="inset">
      <Empty className="min-h-40 gap-4 px-4 py-6 sm:py-8">
        <EmptyHeader>
          <EmptyMedia variant="icon" className="mb-0 bg-accent text-primary"><ChartCandlestick aria-hidden="true" /></EmptyMedia>
          <EmptyTitle>{fund ? "选择基金查看行情" : "选择股票查看行情"}</EmptyTitle>
          <EmptyDescription>{fund ? "查看 K 线、基金资料、技术指标和可用因子。" : "查看 K 线、所属板块、公司资料和技术指标。"}</EmptyDescription>
        </EmptyHeader>
        <EmptyContent><Button type="button" variant="outline" size="sm" className="tabular-nums"
          onClick={() => onSelect({ kind, name: example, symbol: example })}>查看示例 {kind === "stock" ? stockLabel(example) : example}</Button></EmptyContent>
      </Empty>
    </Card>}
  </WorkspaceSplit>;
}

function RecentSecurities({ items, selected, onSelect }: {
  items: readonly MarketInstrumentTarget[];
  selected: string;
  onSelect: (target: MarketInstrumentTarget) => void;
}) {
  const stockLabel = useStockLabel();
  return <nav aria-label="最近查看" className="grid min-w-0 gap-2 border-t border-border pt-3 lg:border-l lg:border-t-0 lg:pl-4 lg:pt-0 2xl:border-l-0 2xl:border-t 2xl:pl-0 2xl:pt-3">
    <h3 className="text-xs font-semibold text-muted-foreground">最近查看</h3>
    <ul className="flex min-w-0 gap-1.5 overflow-auto p-0.5 2xl:max-h-72 2xl:flex-col">
      {items.map((item) => {
        const current = item.symbol === selected;
        return <li key={item.symbol} className="min-w-0 shrink-0">
          <Button type="button" size="sm" variant={current ? "secondary" : "ghost"} aria-current={current ? "true" : undefined}
            className="h-auto min-h-9 max-w-48 justify-start gap-2 px-2 py-1.5 text-left aria-[current=true]:bg-accent aria-[current=true]:text-primary 2xl:w-full 2xl:max-w-none"
            onClick={() => onSelect(item)}>
            <ChartCandlestick aria-hidden="true" className={cn("size-4", !current && "text-muted-foreground")} />
            <span className="grid min-w-0 gap-0.5">
              <span className="truncate" title={item.name}>{item.kind === "stock" && item.name === item.symbol ? stockLabel(item.symbol) : item.name}</span>
              {item.name !== item.symbol ? <span className="text-xs tabular-nums text-muted-foreground">{item.symbol}</span> : null}
            </span>
          </Button>
        </li>;
      })}
    </ul>
  </nav>;
}
