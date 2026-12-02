"use client";

import { useInfiniteQuery, useQuery, useQueryClient, type InfiniteData, type QueryKey } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo } from "react";

import { chartHeadRefreshAt, marketRefreshDelay, type MarketSessionTiming } from "./market-session-refresh";

type HistoryPage = {
  rows: { trade_date: string }[]; next_before?: string | null;
  adjustment_anchor?: string | null; adjustment_basis?: number | null;
  live_refresh_at?: string | null;
};
type HistoryCursor = { before: string | null; anchor?: string | null; basis?: number | null };

export function useMarketChartHistory<Page extends HistoryPage>({ queryKey, enabled, prefetch, staleTime = 60_000, refreshLive = false, refreshHead = false, visibleThrough, session, fetchPage }: {
  queryKey: QueryKey;
  enabled: boolean;
  prefetch: boolean;
  staleTime?: number;
  refreshLive?: boolean;
  refreshHead?: boolean;
  visibleThrough?: string;
  session?: MarketSessionTiming;
  fetchPage: (before: string | null, signal: AbortSignal, anchor?: string | null) => Promise<Page>;
}) {
  const client = useQueryClient();
  const query = useInfiniteQuery({
    queryKey,
    queryFn: async ({ pageParam, signal }) => {
      const page = await fetchPage(pageParam.before, signal, pageParam.anchor);
      if (pageParam.anchor && page.rows.length && (
        page.adjustment_anchor !== pageParam.anchor || page.adjustment_basis !== pageParam.basis
      )) throw new Error("复权基准已更新，请重新读取行情。");
      return page;
    },
    initialPageParam: { before: null } as HistoryCursor,
    getNextPageParam: (last, [head], cursor) => last.next_before && (!cursor.before || last.next_before < cursor.before)
      ? { before: last.next_before, anchor: head.adjustment_anchor, basis: head.adjustment_basis } : undefined,
    enabled,
    staleTime,
    gcTime: 30 * 60_000,
    refetchOnMount: !refreshHead,
    refetchOnWindowFocus: refreshLive && !refreshHead,
    refetchInterval: refreshLive && !refreshHead ? 300_000 : false,
    retry: false,
  });
  const { fetchNextPage, hasNextPage, isFetching, isFetchNextPageError } = query;
  const pages = query.data?.pages;
  const head = pages?.[0];
  const nearLatest = !visibleThrough || !head?.rows.at(-2) || visibleThrough >= head.rows.at(-2)!.trade_date;
  const nextRefreshAt = chartHeadRefreshAt(head?.live_refresh_at, session, query.dataUpdatedAt);
  const headRefresh = useQuery({
    queryKey: [...queryKey, "refresh-head"],
    enabled: Boolean(enabled && refreshHead && nearLatest && head && !isFetching),
    initialData: true,
    staleTime({ state }) {
      return Number.isFinite(nextRefreshAt) ? Math.max(0, nextRefreshAt - state.dataUpdatedAt) : 300_000;
    },
    refetchOnWindowFocus: true,
    refetchIntervalInBackground: false,
    refetchInterval({ state }) {
      const fallback = Math.max(query.dataUpdatedAt, state.dataUpdatedAt) + 300_000;
      return marketRefreshDelay(Number.isFinite(nextRefreshAt) ? nextRefreshAt : fallback, state.status === "error");
    },
    async queryFn({ signal }) {
      const page = await fetchPage(null, signal);
      const previous = client.getQueryData<InfiniteData<Page, HistoryCursor>>(queryKey);
      const current = previous?.pages[0];
      if (signal.aborted || !previous || !current || client.getQueryState(queryKey)?.fetchStatus !== "idle") return true;
      if (previous.pages.length > 1 && (page.adjustment_anchor !== current.adjustment_anchor ||
          page.adjustment_basis !== current.adjustment_basis || page.next_before !== current.next_before)) {
        // 历史页沿用头页的复权基准与日期边界，只在这些口径改变时重新读取。
        await client.invalidateQueries({ queryKey, exact: true });
      } else {
        client.setQueryData(queryKey, { ...previous, pages: [page, ...previous.pages.slice(1)] });
      }
      return true;
    },
    retry: false,
  });
  const rows = useMemo(() => {
    const byDay = new Map<string, Page["rows"][number]>();
    // 跨页同日数据优先采用较新窗口的响应。
    for (const page of [...(pages ?? [])].reverse()) {
      for (const row of page.rows) byDay.set(row.trade_date, row);
    }
    return [...byDay.values()].sort((a, b) => a.trade_date.localeCompare(b.trade_date));
  }, [pages]);
  const loadOlder = useCallback(() => {
    if (enabled && hasNextPage && !isFetching) void fetchNextPage({ cancelRefetch: false });
  }, [enabled, fetchNextPage, hasNextPage, isFetching]);

  const canPrefetch = prefetch && pages?.length === 1 &&
    hasNextPage && !isFetching && !isFetchNextPageError;
  useEffect(() => {
    if (!canPrefetch) return;
    const timer = window.setTimeout(loadOlder, 500);
    return () => window.clearTimeout(timer);
  }, [canPrefetch, loadOlder]);

  return {
    ...query,
    head,
    liveRefreshFailed: refreshHead && headRefresh.isError,
    rows,
    controls: {
      pending: query.isFetchingNextPage,
      failed: isFetchNextPageError,
      hasMore: hasNextPage,
      loadOlder,
      nextBefore: pages?.at(-1)?.next_before,
    },
  };
}
