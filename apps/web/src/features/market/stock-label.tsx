"use client";

import { useQuery } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { fetchRegisteredStockNames, fetchSecurityNames } from "@/lib/api/market";
import type { OpenApiSchemas } from "@/types/openapi.generated";
import { useSession } from "@/features/auth/session-context";

type Stocks = Record<string, { name: string } | string>;
type Registered = OpenApiSchemas["RegisteredStockNameRead"];
export type StockLabel = (
  symbol: string,
  name?: string | null,
  market?: string,
  format?: "full" | "name",
) => string;

function canonical(symbol: string) {
  return symbol
    .trim()
    .toUpperCase()
    .replace(/^(SH|SZ|BJ)\.?(\d{6})$/, "$2.$1")
    .replace(/^(\d{6})\.?(SH|SZ|BJ)$/, "$1.$2")
    .replace(/\.(SS|XSHG)$/, ".SH")
    .replace(/\.XSHE$/, ".SZ");
}

export function createSecurityDirectory(
  stocks: Stocks,
  registered: readonly Registered[] = [],
  funds: readonly string[] = [],
) {
  const registry = new Map<string, Registered | null>();
  const exact = new Map<string, Registered>();
  const fundCodes = new Set(funds);
  const catalog = new Map<string, string>();
  const names = new Map<string, string>();
  const aliases = new Map<string, string | null>();
  const assign = (alias: string, id: string) => {
    // 未提供市场时只接受唯一匹配，带交易所的代码不退回裸代码。
    aliases.set(alias, aliases.has(alias) && aliases.get(alias) !== id ? null : id);
  };
  function add(market: string, key: string, name: string) {
    const id = market + ":" + key;
    const short = key.replace(/^(\d{6})\.(SH|SZ|BJ)$/, "$1");
    for (const code of [key, short]) {
      assign(code, id);
      assign(market + ":" + code, id);
    }
    if (name.trim() && canonical(name) !== key && name.trim() !== short) names.set(id, name.trim());
  }
  for (const row of registered) {
    const code = canonical(row.symbol).replace(/^(US|HK)\.(.+)$/, "$2");
    const suffix = row.exchange === "SSE" ? ".SH" : row.exchange === "SZSE" ? ".SZ" : "";
    const market = row.market.toUpperCase().replace(/^CN_A$/, "CN");
    const key = /^\d{6}$/.test(code) ? code + suffix : code;
    add(market, key, row.name);
    const id = market + ":" + key;
    registry.set(id, registry.has(id) ? null : row);
    exact.set(row.market.toUpperCase() + ":" + row.symbol.toUpperCase(), row);
  }
  for (const [symbol, row] of Object.entries(stocks)) {
    const code = canonical(symbol);
    const name = typeof row === "string" ? row : row.name;
    if (/^\d{6}\.(SH|SZ)$/.test(code) && name) {
      add("CN", code, name);
      catalog.set("CN:" + code, code);
    }
  }
  function resolve(symbol: string, market: string) {
    const venue = market.toUpperCase().replace(/^CN_A$/, "CN");
    const raw = canonical(symbol);
    const key = raw.startsWith(venue + ".") ? raw.slice(venue.length + 1) : raw;
    const id = aliases.get(venue + ":" + key);
    const record =
      exact.get(market.toUpperCase() + ":" + symbol.trim().toUpperCase()) ?? (id ? registry.get(id) : undefined);
    const code = id ? catalog.get(id) : undefined;
    const target =
      code && id
        ? {
            symbol: code,
            name: names.get(id) ?? code,
            kind: fundCodes.has(code) ? ("fund" as const) : ("stock" as const),
          }
        : undefined;
    return { market: record?.market ?? market, symbol: record?.symbol ?? (record === null ? symbol : code ?? symbol), target };
  }
  const label: StockLabel = (symbol, supplied, market, format) => {
    if (!symbol) return symbol;
    const raw = canonical(symbol);
    const prefix = /^(US|HK)\.(.+)$/.exec(raw);
    const venue = market?.toUpperCase().replace(/^CN_A$/, "CN") || prefix?.[1];
    if (prefix && prefix[1] !== venue) return symbol;
    const key = prefix?.[2] ?? raw;
    const id = aliases.get(venue ? venue + ":" + key : key);
    const name = supplied?.trim();
    const candidate = name && canonical(name);
    const isCode =
      candidate === raw ||
      candidate === key ||
      candidate === key.split(".")[0] ||
      (/^\d{6}$/.test(key) && candidate?.split(".")[0] === key);
    const display = name && !isCode ? name : names.get(id ?? "");
    if (format === "name") return display || symbol;
    return display ? `${display} · ${symbol}` : symbol;
  };
  return { label, resolve };
}

export function createStockLabel(stocks: Stocks, registered: readonly Registered[] = []): StockLabel {
  return createSecurityDirectory(stocks, registered).label;
}

const fallback = createSecurityDirectory({});
const StockLabels = createContext(fallback);
const RequestDirectory = createContext<(() => void) | null>(null);

export function StockLabelProvider({ children }: { children: ReactNode }) {
  const { accessToken, user } = useSession();
  const [requested, setRequested] = useState(false);
  const request = useMemo(() => () => setRequested(true), []);
  const enabled = Boolean(requested && accessToken && user?.id);
  const registry = useQuery({
    queryKey: ["registered-stock-names", user?.id],
    queryFn: ({ signal }) => fetchRegisteredStockNames(accessToken!, signal),
    enabled,
    staleTime: 300_000,
    retry: false,
  });
  const directory = useQuery({
    queryKey: ["security-names", user?.id],
    queryFn: ({ signal }) => fetchSecurityNames(accessToken!, signal),
    enabled,
    staleTime: 300_000,
    retry: false,
    refetchInterval: ({ state }) =>
      state.data?.status === "partial" || state.data?.status === "unavailable" ? 30_000 : 300_000,
  });
  const stocks = enabled && !directory.isError ? directory.data?.names : undefined;
  const registered = enabled && !registry.isError && Array.isArray(registry.data) ? registry.data : undefined;
  const funds = enabled && !directory.isError ? directory.data?.fund_symbols : undefined;
  const label = useMemo(
    () => createSecurityDirectory(stocks ?? {}, registered, funds),
    [stocks, registered, funds],
  );
  return (
    <RequestDirectory.Provider value={requested ? null : request}>
      <StockLabels.Provider value={label}>{children}</StockLabels.Provider>
    </RequestDirectory.Provider>
  );
}

export function useSecurityDirectory() {
  const request = useContext(RequestDirectory);
  useEffect(() => {
    request?.();
  }, [request]);
  return useContext(StockLabels);
}

export function useStockLabel() {
  return useSecurityDirectory().label;
}

export function useSecurityLabel() {
  const label = useStockLabel();
  return useMemo<StockLabel>(
    () =>
      (symbol, name, market = "CN", format) => {
        const text = label(symbol, name, market, format);
        if (text !== symbol || !symbol || symbol === "—") return text;
        return format === "name" ? "名称待核对" : "名称待核对 · " + symbol;
      },
    [label],
  );
}
