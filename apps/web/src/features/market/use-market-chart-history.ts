"use client";

import { useInfiniteQuery, type QueryKey } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo } from "react";

type HistoryPage = { rows: { trade_date: string }[]; next_before?: string | null };

export function useMarketChartHistory<Page extends HistoryPage>({ queryKey, enabled, prefetch, staleTime = 60_000, fetchPage }: {
  queryKey: QueryKey;
  enabled: boolean;
  prefetch: boolean;
  staleTime?: number;
  fetchPage: (before: string | null, signal: AbortSignal) => Promise<Page>;
}) {
  const query = useInfiniteQuery({
    queryKey,
    queryFn: ({ pageParam, signal }) => fetchPage(pageParam, signal),
    initialPageParam: null as string | null,
    getNextPageParam: (last, _pages, before) => last.next_before && (!before || last.next_before < before)
      ? last.next_before : undefined,
    enabled,
    staleTime,
    gcTime: 30 * 60_000,
    refetchOnWindowFocus: false,
    retry: false,
  });
  const { fetchNextPage, hasNextPage, isFetching, isFetchNextPageError } = query;
  const pages = query.data?.pages;
  const head = pages?.[0];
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
    rows,
    controls: {
      pending: query.isFetchingNextPage,
      failed: isFetchNextPageError,
      hasMore: hasNextPage,
      loadOlder,
    },
  };
}
