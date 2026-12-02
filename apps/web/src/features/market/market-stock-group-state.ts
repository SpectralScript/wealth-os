"use client";

import { useQuery, type QueryClient } from "@tanstack/react-query";

import { useSession } from "@/features/auth/session-context";
import { readWatchlists, type StockWatchlist } from "@/lib/api/watchlists";

export const maxStockGroupSize = 50;
export const stockGroupKey = (account: string) => ["market-stock-groups", account] as const;

export function useStockGroups(active: boolean) {
  const { accessToken, user } = useSession();
  return useQuery({
    queryKey: stockGroupKey(user?.id ?? "anonymous"),
    queryFn: ({ signal }) => readWatchlists(accessToken!, signal),
    enabled: active && Boolean(accessToken),
    staleTime: 30_000,
  });
}

export function cacheStockGroup(client: QueryClient, account: string, group: StockWatchlist) {
  const key = stockGroupKey(account);
  client.setQueryData<StockWatchlist[]>(key, (items) => items?.some((item) => item.id === group.id)
    ? items.map((item) => item.id === group.id ? group : item) : [...(items ?? []), group]);
  void client.invalidateQueries({ queryKey: key });
  invalidateStockGroupMarket(client, account, group.id);
}

export function invalidateStockGroupMarket(client: QueryClient, account: string, id: string) {
  void client.invalidateQueries({ queryKey: ["market-stock-group-index", account, id] });
  void client.invalidateQueries({ queryKey: ["market-stock-group-constituents", account, id] });
}
