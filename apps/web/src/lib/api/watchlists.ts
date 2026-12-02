import type { OpenApiSchemas } from "@/types/openapi.generated";

import { ApiClientError, authHeaders, getApiBaseUrl, getJson, patchJson, postJson, putJson } from "./core";

export type StockWatchlist = OpenApiSchemas["WatchlistRead"];
export type StockWatchlistMember = StockWatchlist["items"][number];
export type MarketFavorite = OpenApiSchemas["MarketFavoriteRead"];
export type MarketFavoriteTarget = Pick<MarketFavorite, "kind" | "symbol" | "name">;

const groupPath = (id: string) => `/api/v1/watchlists/${encodeURIComponent(id)}`;
const marketFavoritesPath = "/api/v1/watchlists/market-favorites";
const favoritePath = ({ kind, symbol }: MarketFavoriteTarget) =>
  `${marketFavoritesPath}/${kind}/${encodeURIComponent(symbol)}`;

export function readMarketFavorites(token: string, signal?: AbortSignal) {
  return getJson<MarketFavorite[]>(marketFavoritesPath, token, signal);
}

export function putMarketFavorite(token: string, target: MarketFavoriteTarget) {
  return putJson<MarketFavorite, OpenApiSchemas["MarketFavoriteCreate"]>(favoritePath(target), { name: target.name }, token);
}

export async function deleteMarketFavorite(token: string, target: MarketFavoriteTarget) {
  const response = await fetch(`${getApiBaseUrl()}${favoritePath(target)}`, {
    method: "DELETE", headers: authHeaders(token),
  });
  if (!response.ok) throw await ApiClientError.fromResponse(response);
}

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

export function readWatchlistMarket(token: string, id: string, period: number, signal?: AbortSignal,
  trend?: Record<string, string>, barPeriod = "day", includePriceHistory = false,
  page?: { before?: string | null; asOf?: string | null; weighting?: OpenApiSchemas["StockGroupMarketRead"]["weighting"] }) {
  const query = new URLSearchParams({ ...trend, period: String(period), bar_period: barPeriod,
    include_price_history: String(includePriceHistory) });
  if (page?.before) query.set("before", page.before);
  if (page?.asOf) query.set("as_of", page.asOf);
  if (page?.weighting === "price") query.set("weighting", page.weighting);
  return getJson<OpenApiSchemas["StockGroupMarketRead"]>(`/api/v1/watchlists/${encodeURIComponent(id)}/market?${query}`, token, signal);
}

export function readWatchlistMarketStructure(token: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["StockGroupStructureRead"]>("/api/v1/watchlists/market-structure", token, signal);
}

export function readWatchlistConstituents(token: string, id: string, signal?: AbortSignal) {
  return getJson<OpenApiSchemas["InstrumentMarketDetailRead"]>(`/api/v1/watchlists/${encodeURIComponent(id)}/constituents`, token, signal);
}

export function watchlistStockSymbol(item: Pick<StockWatchlistMember, "market" | "symbol">) {
  const symbol = item.symbol.trim().toUpperCase().replace(/\.SS$/, ".SH");
  return ["CN", "CN_A"].includes(item.market.toUpperCase()) && /^\d{6}\.(SH|SZ|BJ)$/.test(symbol) ? symbol : undefined;
}
