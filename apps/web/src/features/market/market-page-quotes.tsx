"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useState, useSyncExternalStore, type ReactNode } from "react";

import { TableCell } from "@/components/ui/table";
import { useSession } from "@/features/auth/session-context";
import { postJson } from "@/lib/api/core";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { marketRefreshDelay } from "./market-session-refresh";
import { formatInstrumentPrice, formatMarketPercent, marketTone } from "./market-monitor-client";

type Page = OpenApiSchemas["MarketPageQuotesRead"];
type Request = OpenApiSchemas["MarketPageQuotesRequest"];
export type MarketPageQuote = OpenApiSchemas["MarketPageQuoteRead"];
export type MarketPageQuoteTarget = OpenApiSchemas["MarketPageQuoteTarget"];
export type MarketPageQuoteItems = NonNullable<Page["items"]>;
const empty: MarketPageQuoteItems = {};

export function marketPageQuoteKey(kind: MarketPageQuoteTarget["kind"], symbol: string) {
  return `${kind}:${symbol}`;
}

export function pageQuoteTarget(kind: MarketPageQuoteTarget["kind"], symbol: string): MarketPageQuoteTarget {
  return { kind, symbol };
}

function watchVisibility(update: () => void) {
  document.addEventListener("visibilitychange", update);
  return () => document.removeEventListener("visibilitychange", update);
}

const isVisible = () => document.visibilityState === "visible";
const serverVisibility = () => false;
const validSymbol = /^[0-9A-Z]{4,8}\.(SH|SZ|BJ|CSI|CNI|SI)$/;

export function useMarketPageQuotes(targets: readonly MarketPageQuoteTarget[], active = true) {
  const { accessToken, user } = useSession();
  const visible = useSyncExternalStore(watchVisibility, isVisible, serverVisibility);
  const unique = [...new Map(targets.filter(({ symbol }) => validSymbol.test(symbol))
    .map((target) => [marketPageQuoteKey(target.kind, target.symbol), target])).entries()]
    .sort(([left], [right]) => left.localeCompare(right)).map(([, target]) => target);
  const pageKey = unique.map(({ kind, symbol }) => marketPageQuoteKey(kind, symbol)).join(",");
  const [settledPage, setSettledPage] = useState(pageKey);
  useEffect(() => {
    if (settledPage === pageKey) return;
    const pending = window.setTimeout(() => setSettledPage(pageKey), 180);
    return () => window.clearTimeout(pending);
  }, [pageKey, settledPage]);
  const query = useQuery({
    queryKey: ["market-page-quotes", user?.id, unique],
    enabled: Boolean(active && visible && accessToken && unique.length && settledPage === pageKey),
    queryFn: ({ signal }) => postJson<Page, Request>(
      "/api/v1/market-monitor/page-quotes", { targets: unique }, accessToken!, undefined, signal,
    ),
    staleTime: ({ state }) => state.data?.refresh_at
      ? Math.max(0, Date.parse(state.data.refresh_at) - state.dataUpdatedAt) : state.data ? Infinity : 0,
    refetchInterval: ({ state }) => {
      if (!active || !visible) return false;
      if (state.status === "error") return 60_000;
      return state.data?.refresh_at ? marketRefreshDelay(Date.parse(state.data.refresh_at), false) : false;
    },
    refetchIntervalInBackground: false,
    retry: false,
  });
  return active ? query.data?.items ?? empty : empty;
}

export function MarketPageQuotes({ targets, children }: {
  targets: readonly MarketPageQuoteTarget[]; children: (items: MarketPageQuoteItems) => ReactNode;
}) {
  return children(useMarketPageQuotes(targets));
}

export function quoteSourceLabel(quote: MarketPageQuote) {
  return quote.source === "Futu" ? "富途" : "TuShare";
}

export function MarketPageQuoteCell({ quote, fund = false }: { quote?: MarketPageQuote; fund?: boolean }) {
  return <TableCell numeric><MarketPageQuoteReadout quote={quote} fund={fund} /></TableCell>;
}

export function MarketPageQuoteReadout({ quote, fund = false }: { quote?: MarketPageQuote; fund?: boolean }) {
  const change = quote?.return_ratio ?? null;
  return <>
    {formatInstrumentPrice(quote?.close ?? null, fund)}
    {quote ? <>
      <span className={`ml-1 ${marketTone(change)}`}>{formatMarketPercent(change)}</span>
      <span className="block text-xs text-muted-foreground">{quote.trade_date} · {quoteSourceLabel(quote)}</span>
    </> : null}
  </>;
}
