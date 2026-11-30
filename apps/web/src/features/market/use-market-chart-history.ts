"use client";

import { useInfiniteQuery, type QueryKey } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo } from "react";

type HistoryPage = {
  rows: { trade_date: string }[]; next_before?: string | null;
  adjustment_anchor?: string | null; adjustment_basis?: number | null;
};
type HistoryCursor = { before: string | null; anchor?: string | null; basis?: number | null };

export function useMarketChartHistory<Page extends HistoryPage>({ queryKey, enabled, prefetch, staleTime = 60_000, fetchPage }: {
  queryKey: QueryKey;
  enabled: boolean;
  prefetch: boolean;
  staleTime?: number;
  fetchPage: (before: string | null, signal: AbortSignal, anchor?: string | null) => Promise<Page>;
}) {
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
      nextBefore: pages?.at(-1)?.next_before,
    },
  };
}
