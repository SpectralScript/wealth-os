"use client";

import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useMemo, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import { useSession } from "@/features/auth/session-context";
import { ApiClientError, getJson } from "@/lib/api/core";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import {
  defaultMinuteObservations, FutuMinuteObservationControl, minuteObservationSelection, useFutuMinuteObservations,
  type MinuteObservationSelection, type TimedMinuteBar,
} from "./futu-minute-observations";
import type { MarketChartDates, MarketChartViewport } from "./wealth-market-chart-data";
import type { MarketMinutePeriod } from "./market-chart-period";
import { MarketQuoteChart } from "./market-quote-chart";
import { marketTrendQuery, type MarketTrendSettings } from "./market-trend-settings";
import { chartHeadRefreshAt, marketRefreshDelay, observeMarketSession, type MarketSessionTiming } from "./market-session-refresh";

type Availability = OpenApiSchemas["FutuMinuteAvailability"];
type WatchedAvailability = Availability & { session?: MarketSessionTiming };
type Page = OpenApiSchemas["FutuMinuteBarsRead"];
type Head = { latest: Page; previous: Page[] };
type Kind = NonNullable<Availability["kind"]>;
const prefix = "/api/v1/market-monitor/futu";

export function useFutuMinuteAvailability(symbol: string, kind?: Kind, { enabled = true } = {}) {
  const { user, accessToken } = useSession();
  const client = useQueryClient();
  return useQuery({
    queryKey: ["futu-minute-availability", user?.id, symbol, kind],
    enabled: Boolean(enabled && accessToken && user?.id && symbol),
    async queryFn({ signal, queryKey }): Promise<WatchedAvailability> {
      const availability = await getJson<Availability>(
        `${prefix}/minute-availability/${encodeURIComponent(symbol)}${kind ? `?kind=${kind}` : ""}`,
        accessToken, signal,
      );
      const previous = client.getQueryData<WatchedAvailability>(queryKey)?.session;
      const session = availability.market_open == null ? previous : observeMarketSession(
        previous, availability.market_open, availability.next_session_change_at,
      );
      return { ...availability, session };
    },
    staleTime({ state }) {
      const at = state.data?.session?.nextChangeAt ?? Infinity;
      return Math.max(0, Math.min(5 * 60_000, at - state.dataUpdatedAt));
    },
    refetchInterval({ state }) {
      if (state.data?.status === "unsupported") return false;
      if (state.status === "error") return 60_000;
      const at = state.data?.market_open == null ? undefined : state.data.session?.nextChangeAt;
      const unknown = state.data?.status === "source_unavailable" ? 300_000 : 60_000;
      return marketRefreshDelay(at ?? Date.now() + unknown, false);
    },
    refetchOnWindowFocus: true,
    refetchIntervalInBackground: false,
    retry: false,
  });
}

export function FutuMarketSessionBadge({ availability }: { availability: ReturnType<typeof useFutuMinuteAvailability> }) {
  const marketOpen = availability.data?.market_open;
  const pending = availability.isError || marketOpen == null;
  if (pending && !availability.data?.session) return null;
  return <span role="status" aria-label="市场交易状态" className="inline-flex shrink-0">
    <StatusPill tone={!pending && marketOpen ? "ok" : "neutral"}>
      {pending ? "交易状态待更新" : marketOpen ? "交易中" : "休市"}
    </StatusPill>
  </span>;
}

export function FutuMinuteAvailabilityNote({ availability }: { availability: ReturnType<typeof useFutuMinuteAvailability> }) {
  if (availability.data?.symbol && availability.data.kind) return null;
  const error = availability.error;
  const retryable = availability.isError || availability.data?.status === "source_unavailable";
  const message = availability.isFetching ? "正在核验富途分钟行情…"
    : error instanceof ApiClientError && error.isPermissionDenied ? "分钟行情权限不足"
      : availability.isError ? "暂时无法核验富途分钟行情"
        : availability.data?.status === "source_unavailable" ? "富途分钟行情来源未启用或不可用"
          : availability.isSuccess ? "该标的暂无富途分钟行情" : null;
  if (!message) return null;
  return <div className="flex flex-wrap items-center gap-x-1">
    <span role="status" className="text-xs text-muted-foreground">{message}</span>
    {retryable && !availability.isFetching ? <Button type="button" size="sm" variant="ghost" className="h-7 px-2 text-xs"
      onClick={() => void availability.refetch()}>重新核验</Button> : null}
  </div>;
}

function readMinutes(token: string | null, symbol: string, kind: Kind, adjustment: Page["adjustment"], before: string | null,
  signal: AbortSignal, trend: Record<string, string>) {
  const params = new URLSearchParams({ kind, adjustment, ...trend });
  if (before) params.set("before", before);
  else params.set("live", "true");
  return getJson<Page>(`${prefix}/minute-bars/${encodeURIComponent(symbol)}?${params}`, token, signal);
}

function sourceVersion(page: Page) {
  return `${page.observation.source_id}:${page.observation.source_revision}`;
}

function priceVersion(page: Page) {
  return `${sourceVersion(page)}:${page.adjustment}:${page.adjustment_anchor ?? ""}`;
}

export function useFutuMinuteChartPreferences() {
  const viewport = useRef<MarketChartViewport | null>(null);
  const [selection, setSelection] = useState(defaultMinuteObservations);
  const [historyStart, setHistoryStart] = useState<{ before: string; version: string }>();
  return { viewport, selection, setSelection, historyStart, setHistoryStart };
}

export function FutuMinuteChart({ symbol, kind, mode, onModeChange, adjustment, showRaw, trend, onTrendChange, preferences,
  details, fitViewport = false, active = true, session }: {
  symbol: string;
  kind: Kind;
  mode: MarketMinutePeriod;
  onModeChange: (mode: MarketMinutePeriod) => void;
  adjustment: Page["adjustment"];
  showRaw: () => void;
  trend: MarketTrendSettings;
  onTrendChange: (trend: MarketTrendSettings) => void;
  preferences: ReturnType<typeof useFutuMinuteChartPreferences>;
  details?: { open: boolean; onOpenChange: (open: boolean) => void };
  fitViewport?: boolean;
  active?: boolean;
  session?: MarketSessionTiming;
}) {
  const { user, accessToken } = useSession();
  const client = useQueryClient();
  const { viewport, selection, setSelection, historyStart, setHistoryStart } = preferences;
  const trendQuery = { trend_ma: marketTrendQuery(trend).trend_ma };
  const [visibleDates, setVisibleDates] = useState<MarketChartDates | null>(null);
  const observeDates = useCallback((dates: MarketChartDates) => {
    setVisibleDates((previous) => previous?.start === dates.start && previous.end === dates.end ? previous : dates);
  }, []);
  function nearLatest(page?: Page) {
    const before = page?.rows.at(-2)?.bar_time;
    return !visibleDates || !before || Date.parse(visibleDates.end) >= Date.parse(before);
  }
  const head = useQuery({
    queryKey: ["futu-minute-head", user?.id, symbol, kind, adjustment, trendQuery],
    enabled: Boolean(active && accessToken),
    async queryFn({ queryKey, signal }): Promise<Head> {
      const latest = await readMinutes(accessToken, symbol, kind, adjustment, null, signal, trendQuery);
      const cached = client.getQueryData<Head>(queryKey);
      if (!cached || priceVersion(cached.latest) !== priceVersion(latest)) return { latest, previous: [] };
      const previous = cached.latest.trade_date === latest.trade_date
        ? cached.previous : [cached.latest, ...cached.previous].slice(0, 3);
      return { latest, previous };
    },
    staleTime({ state }) {
      const at = chartHeadRefreshAt(state.data?.latest.refresh_at, session, state.dataUpdatedAt);
      return Math.max(0, Math.min(20_000, at - state.dataUpdatedAt));
    },
    refetchOnWindowFocus: ({ state }) => nearLatest(state.data?.latest),
    refetchInterval({ state }) {
      const latest = state.data?.latest;
      if (!nearLatest(latest)) return false;
      const at = chartHeadRefreshAt(latest?.refresh_at, session, state.dataUpdatedAt);
      return marketRefreshDelay(Number.isFinite(at) ? at : Date.now() + 60_000, state.status === "error");
    },
    refetchIntervalInBackground: false,
    retry: false,
  });

  const latest = head.data?.latest;
  const version = latest ? priceVersion(latest) : undefined;
  const start = historyStart?.version === version ? historyStart?.before ?? null : null;
  const older = useInfiniteQuery({
    queryKey: ["futu-minute-history", user?.id, symbol, kind, version, start, trendQuery],
    initialPageParam: start,
    enabled: Boolean(active && accessToken && start),
    queryFn: async ({ pageParam, signal }) => {
      if (!pageParam) throw new Error("缺少历史分钟行情游标。");
      const page = await readMinutes(accessToken, symbol, kind, adjustment, pageParam, signal, trendQuery);
      if (page.delayed || priceVersion(page) !== version) throw new Error("历史分钟行情暂不可用。");
      return page;
    },
    getNextPageParam: (page, _pages, cursor) => page.next_before && cursor && page.next_before < cursor
      ? page.next_before : undefined,
    staleTime: Infinity,
    retry: false,
    refetchOnWindowFocus: false,
  });

  const bars = useMemo(() => {
    const byTime = new Map<string, TimedMinuteBar[1]>();
    for (const page of [...(head.data?.previous ?? []), ...(older.data?.pages ?? []), ...(latest ? [latest] : [])]) {
      for (const row of page.rows) {
        const stamp = new Date(row.bar_time).toISOString();
        byTime.set(stamp, row);
      }
    }
    return [...byTime.entries()].sort(([left], [right]) => left.localeCompare(right));
  }, [head.data?.previous, older.data?.pages, latest]);
  const observations = useFutuMinuteObservations({
    bars, selection, visibleDates, latestDate: latest?.trade_date,
    latestReceivedAt: latest?.rows.at(-1)?.received_at,
    latestMarketOpen: latest?.market_open && !latest.live_permission_denied,
    symbol, kind, accessToken, userId: user?.id, version: latest ? sourceVersion(latest) : undefined, active,
  });
  const rows = useMemo(() => bars.map(([time, row]) => ({
    ...row, trade_date: time, intraday_volume_price: observations.volumePrice.get(row.trade_date)?.[row.minute_of_day],
  })), [bars, observations.volumePrice]);
  function toggleSeries(key: keyof MinuteObservationSelection) {
    setSelection((previous) => ({ ...previous, [key]: !previous[key] }));
  }
  const hasMore = start ? older.isError || Boolean(older.hasNextPage) : Boolean(latest?.next_before);
  const history = {
    hasMore, pending: Boolean(start && older.isFetching), failed: older.isError,
    loadOlder() {
      if (!active || !accessToken || !hasMore || older.isFetching) return;
      if (!start && latest?.next_before && version) setHistoryStart({ before: latest.next_before, version });
      else if (older.isError && !older.data) void older.refetch();
      else void older.fetchNextPage({ cancelRefetch: false });
    },
  };

  if (head.isPending) return <LoadingState>正在读取行情…</LoadingState>;
  const priceDecimals = symbol.startsWith("US.") ? 4 : kind === "fund" || symbol.startsWith("HK.") ? 3 : 2;
  const permissionDenied = head.error instanceof ApiClientError && head.error.isPermissionDenied;
  const emptyTitle = latest?.live_permission_denied ? "富途实时分钟行情权限不足"
    : permissionDenied ? "富途分钟行情权限不足"
      : head.isError ? "富途分钟行情暂不可用" : "所选交易日暂无分钟行情";
  return <div className="flex min-w-0 flex-1 flex-col gap-2">
    {latest && rows.length > 0 && (head.isError || latest.delayed) ? <p className="text-xs text-muted-foreground" role="status">
      {latest.live_permission_denied
        ? `富途实时分钟行情权限不足，当前显示 ${latest.trade_date} 已取得的分钟行情。`
        : "分钟行情更新暂缓，显示已取得的数据。"}
    </p> : null}
    {observations.status ? <p role="status" className="text-xs text-muted-foreground">{observations.status}</p> : null}
    {rows.length > 0 && latest ? <MarketQuoteChart rows={rows} mode={mode === "intraday" ? "close" : "price"}
      onModeChange={(view) => onModeChange(view === "close" ? "intraday" : "minute")}
      trendSettings={trend} onTrendChange={onTrendChange}
      minuteTimeZone={latest.time_zone} priceDecimals={priceDecimals} volumeVisible={selection.volume} amountVisible={selection.amount} viewport={viewport}
      volumePriceVisible={selection.volumePrice}
      additionalPlots={observations.plots} onVisibleDatesChange={observeDates}
      seriesControls={<FutuMinuteObservationControl selection={selection} onChange={toggleSeries} kind={kind} />}
      seriesSelection={minuteObservationSelection({ selection, onChange: toggleSeries, kind })}
      volumeUnit={kind === "fund" ? "份" : kind === "stock" ? "股" : undefined} history={history} fitViewport={fitViewport}
      details={{ label: "分钟明细", originalCurrency: true, ...details }} /> :
      <EmptyState title={emptyTitle}
        action={adjustment !== "raw" && head.isError && !permissionDenied
          ? <Button type="button" size="sm" variant="outline"
          onClick={showRaw}>查看不复权行情</Button> : undefined} />}
    {head.isError || latest?.delayed ? <Button type="button" size="sm" variant="outline" className="self-start"
      disabled={head.isFetching} onClick={() => void head.refetch()}>重新读取</Button> : null}
    {!rows.length && hasMore ? <Button type="button" size="sm" variant="outline" className="self-start"
      disabled={history.pending} onClick={history.loadOlder}>{history.pending ? "正在读取" : "加载更早行情"}</Button> : null}
  </div>;
}
