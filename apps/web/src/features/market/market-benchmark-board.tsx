"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { sortTableRows, type TableSort } from "@/components/ui/data-table";
import { cn } from "@/lib/utils";

import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import { MarketBoardControls } from "./market-board-controls";
import { MarketBoardBreadth, MarketBoardHeader, MarketBoardName, MarketBoardNotice } from "./market-board-layout";
import { MarketBoardChange, MarketBoardTable, type MarketBoardColumn } from "./market-board-table";
import { isBeijingExchangeIndex } from "./stock-listing";
import { formatMarketNumber, formatMarketPercent, isMarketIndexSymbol, marketChange, marketTone, type MarketBenchmark } from "./market-monitor-client";
import { MarketMovementTiles, MarketScanViewSwitch, type MarketScanView } from "./market-scan-view";
import { MarketPageQuotes, marketPageQuoteKey, pageQuoteTarget, quoteSourceLabel, type MarketPageQuoteItems } from "./market-page-quotes";

const groups = { all: "全部宽基", market: "综合与大盘基准", size: "跨市场宽基", exchange: "交易所与板块宽基" } as const;
const statuses = { delayed: "延迟", empty: "暂无行情", unavailable: "暂不可用", unconfigured: "待配置", ok: "" } as const;
const comparable = {
  name: (item: MarketBenchmark) => item.name,
  publisher: (item: MarketBenchmark) => item.publisher_type,
  date: (item: MarketBenchmark) => item.trade_date,
  trend: (item: MarketBenchmark) => {
    const first = item.recent_closes[0];
    const last = item.recent_closes.at(-1);
    return item.recent_closes.length >= 2 && first > 0 && last != null ? last / first - 1 : null;
  },
  close: (item: MarketBenchmark) => item.close,
  difference: (item: MarketBenchmark) => item.close !== null && item.previous_close !== null ? item.close - item.previous_close : null,
  change: (item: MarketBenchmark) => marketChange(item.close, item.previous_close),
};
type SortKey = keyof typeof comparable;
const indexSearchText = (value: string) => value.replace(/\s+/g, "").toUpperCase();

export function SeriesTrend({ values, className, wide = false }: { values: number[]; className?: string; wide?: boolean }) {
  if (values.length < 2) return null;
  const min = Math.min(...values);
  const span = Math.max(...values) - min;
  const coordinates = values.map((value, i) =>
    `${i * 92 / (values.length - 1) + 2},${span === 0 ? 16 : 28 - (value - min) * 24 / span}`).join(" ");
  return <svg aria-hidden="true" viewBox="0 0 96 32" preserveAspectRatio={wide ? "none" : undefined}
    className={cn("h-7 w-20 max-w-full", className)}>
    <polyline points={coordinates} stroke="currentColor" strokeWidth="1.5" vectorEffect="non-scaling-stroke" strokeLinejoin="round" fill="none" />
  </svg>;
}

export function MarketBenchmarkBoard({ items, pending, error, retry, allowLookup = false, initialSymbol = "", live = false }: {
  items: MarketBenchmark[]; pending: boolean; error: boolean; retry: () => void;
  allowLookup?: boolean; initialSymbol?: string; live?: boolean;
}) {
  const details = useInstrumentMarketDialog();
  const [filter, setFilter] = useState(initialSymbol);
  const [group, setGroup] = useState<keyof typeof groups>("all");
  const [sort, setSort] = useState<TableSort<SortKey>>();
  const [display, setDisplay] = useState<MarketScanView>("table");
  const [expandedColumns, setExpandedColumns] = useState(false);
  const keyword = indexSearchText(filter);
  const canLookUp = allowLookup && isMarketIndexSymbol(keyword) && !isBeijingExchangeIndex(keyword);
  const matching = items.filter((item) =>
    (group === "all" || item.group === group) &&
    (!keyword || [item.name, item.symbol, item.focus].some((text) => indexSearchText(text).includes(keyword))),
  );
  function openIndex(symbol: string, name: string) {
    details?.open({ kind: "index", symbol, name });
  }

  const renderBoard = (quotes: MarketPageQuoteItems) => {
    const current = matching.map((item) => {
      const quote = quotes[marketPageQuoteKey("index", item.symbol)];
      if (!quote || (item.trade_date && quote.trade_date < item.trade_date)) return item;
      const recentCloses = quote.close == null ? item.recent_closes : [
        ...(item.trade_date === quote.trade_date ? item.recent_closes.slice(0, -1) : item.recent_closes.slice(-13)),
        quote.close,
      ];
      return { ...item, close: quote.close ?? null, previous_close: quote.previous_close ?? null,
        trade_date: quote.trade_date, recent_closes: recentCloses, status: "ok" as const };
    });
    const visible = display === "tiles" && sort ? sortTableRows(current, comparable[sort.column], sort.direction) : current;
    const summary = items.length ? `显示 ${visible.length} / ${items.length} 只指数` : undefined;
    const source = (item: MarketBenchmark) => {
      const quote = quotes[marketPageQuoteKey("index", item.symbol)];
      return quote && quote.trade_date === item.trade_date ? quoteSourceLabel(quote) : item.source;
    };
    const columns: MarketBoardColumn<MarketBenchmark, SortKey>[] = [
      { id: "name", label: "指数", value: comparable.name, render: (item) => <MarketBoardName name={item.name}
        onOpen={() => openIndex(item.symbol, item.name)} context={[item.symbol, item.trade_date, source(item), statuses[item.status]].filter(Boolean).join(" · ")} /> },
      { id: "change", label: "涨跌幅", value: comparable.change, numeric: true, firstDirection: "descending",
        render: (item) => <MarketBoardChange value={comparable.change(item)} /> },
      { id: "close", label: live ? "最新点位" : "收盘", value: comparable.close, numeric: true, firstDirection: "descending",
        render: (item) => formatMarketNumber(item.close) },
      { id: "trend", label: "近 14 日", value: comparable.trend, numeric: true, firstDirection: "descending",
        render: (item) => <SeriesTrend values={item.recent_closes} className={cn("ml-auto w-16", marketTone(comparable.trend(item)))} /> },
      { id: "difference", label: "涨跌点数", value: comparable.difference, numeric: true, detail: true, firstDirection: "descending",
        render: (item) => <MarketBoardChange value={comparable.difference(item)}>{formatMarketNumber(comparable.difference(item), true)}</MarketBoardChange> },
      { id: "date", label: live ? "行情日期 / 来源" : "收盘日期 / 来源", value: comparable.date, detail: true, firstDirection: "descending", numeric: true,
        render: (item) => <span className="text-xs text-muted-foreground">{item.trade_date ?? "—"}
          <span className="block">{source(item)}{statuses[item.status] ? ` · ${statuses[item.status]}` : ""}</span></span> },
      { id: "publisher", label: "编制机构 / 定位", value: comparable.publisher, detail: true, render: (item) => <span className="text-xs text-muted-foreground">
        {item.publisher_type === "third_party" ? "第三方编制" : item.publisher_type ? "交易所或指数机构编制" : "—"}
        {item.focus ? <span className="block">{item.focus}</span> : null}</span> },
    ];
    return <Card className="overflow-hidden">
    <MarketBoardHeader title="主要宽基指数" id="market-benchmark-title" />
    {visible.length ? <MarketBoardBreadth label={live ? "当前结果涨跌分布" : "当前结果收盘涨跌分布"}
      changes={visible.map(comparable.change)} /> : null}
    <MarketBoardControls status={display !== "table" || !visible.length ? summary : undefined}
      search={{ label: "筛选指数", placeholder: "名称或代码", value: filter, onChange: setFilter,
        lookup: canLookUp ? () => openIndex(keyword, items.find((item) => item.symbol === keyword)?.name ?? keyword) : undefined }}
      filters={{ content: <FieldGroup layout="filters">
        <SelectField label="指数分类" options={groups} value={group} onChange={(value) => setGroup(value as keyof typeof groups)} />
      </FieldGroup>, active: group === "all" ? [] : [{ id: "group", label: groups[group], remove: () => setGroup("all") }],
      clear: () => setGroup("all") }}
      actions={items.length ? <MarketScanViewSwitch value={display} onChange={setDisplay} /> : undefined} />
    {error ? <MarketBoardNotice action={<Button variant="outline" size="sm" onClick={retry}>重试</Button>}>
      {items.length ? "行情更新失败，显示上次读取结果。" : "暂时无法读取指数行情。"}
    </MarketBoardNotice> : null}
    {pending ? <CardContent><LoadingState>正在读取指数行情…</LoadingState></CardContent> : visible.length && display === "tiles" ? (
      <MarketMovementTiles metric={live ? "涨跌幅" : "收盘涨跌幅"} items={visible.map((item) => {
        const ratio = comparable.change(item);
        return {
          id: item.symbol,
          name: item.name,
          value: ratio,
          display: formatMarketPercent(ratio),
          secondary: formatMarketNumber(item.close),
          note: [item.symbol, item.trade_date, source(item), statuses[item.status]].filter(Boolean).join(" · "),
          preview: <SeriesTrend values={item.recent_closes} className={marketTone(ratio)} />,
          open: () => openIndex(item.symbol, item.name),
        };
      })} />
    ) : visible.length ? (
      <MarketBoardTable label="主要指数行情" rows={visible} columns={columns} rowKey={(item) => item.symbol}
        summary={summary} columnView={{ expanded: expandedColumns, onChange: setExpandedColumns }} controlledSort={{ value: sort, onChange: setSort }} />
    ) : !error ? <CardContent><EmptyState title={items.length ? "没有匹配的指数" : "暂无指数行情"}
      action={items.length ? <Button type="button" variant="outline" size="sm"
        onClick={() => { setFilter(""); setGroup("all"); }}>清除筛选</Button> : undefined}>
      {canLookUp ? "可按完整代码打开指数详情。" : undefined}
    </EmptyState></CardContent> : null}
    </Card>;
  };
  return live ? <MarketPageQuotes targets={matching.map((item) => pageQuoteTarget("index", item.symbol))}>
    {renderBoard}
  </MarketPageQuotes> : renderBoard({});
}
