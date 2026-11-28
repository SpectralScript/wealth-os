import type { OpenApiSchemas } from "@/types/openapi.generated";

import { ApiClientError, authHeaders, getApiBaseUrl, getJson, patchJson, postJson } from "./core";

export type StockWatchlist = OpenApiSchemas["WatchlistRead"];
export type StockWatchlistMember = StockWatchlist["items"][number];

const groupPath = (id: string) => `/api/v1/watchlists/${encodeURIComponent(id)}`;

export function readWatchlists(token: string, signal?: AbortSignal) {
  return getJson<StockWatchlist[]>("/api/v1/watchlists", token, signal);
}

export function createWatchlist(token: string, payload: OpenApiSchemas["WatchlistCreate"]) {
  return postJson<StockWatchlist, typeof payload>("/api/v1/watchlists", payload, token);
}

export function updateWatchlist(token: string, id: string, payload: OpenApiSchemas["WatchlistUpdate"]) {
  return patchJson<StockWatchlist, typeof payload>(`/api/v1/watchlists/${encodeURIComponent(id)}`, payload, token);
}

export async function deleteWatchlist(token: string, id: string) {
  const response = await fetch(`${getApiBaseUrl()}${groupPath(id)}`, { method: "DELETE", headers: authHeaders(token) });
  if (!response.ok) throw await ApiClientError.fromResponse(response);
}

export function readWatchlistMarket(token: string, id: string, period: number, signal?: AbortSignal, trend?: Record<string, string>) {
  const query = new URLSearchParams({ ...trend, period: String(period) });
  return getJson<OpenApiSchemas["StockGroupMarketRead"]>(`/api/v1/watchlists/${encodeURIComponent(id)}/market?${query}`, token, signal);
}

export function watchlistStockSymbol(item: Pick<StockWatchlistMember, "market" | "symbol">) {
  const symbol = item.symbol.trim().toUpperCase().replace(/\.SS$/, ".SH");
  return ["CN", "CN_A"].includes(item.market.toUpperCase()) && /^\d{6}\.(SH|SZ|BJ)$/.test(symbol) ? symbol : undefined;
}
