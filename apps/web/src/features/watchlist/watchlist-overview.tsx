"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { StatusPill } from "@/components/ui/status-pill";
import { fetchWatchlists } from "@/lib/api-client";
import type { WatchlistRead } from "@/types/watchlist";

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type WatchlistOverviewProps = {
  accessToken: string | null;
};

export function WatchlistOverview({ accessToken }: WatchlistOverviewProps) {
  const [watchlists, setWatchlists] = useState<WatchlistRead[]>([]);
  const [state, setState] = useState<LoadState>({ status: "loading" });

  useEffect(() => {
    let mounted = true;

    async function loadWatchlists() {
      if (!accessToken) {
        return;
      }

      setState({ status: "loading" });
      try {
        const nextWatchlists = await fetchWatchlists(accessToken);
        if (mounted) {
          setWatchlists(nextWatchlists);
          setState({ status: "ready" });
        }
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "自选股加载失败。",
          });
        }
      }
    }

    void loadWatchlists();

    return () => {
      mounted = false;
    };
  }, [accessToken]);

  return (
    <section className="space-y-6">
      <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <StatusPill tone="degraded">里程碑 4</StatusPill>
            <h1 className="mt-4 text-3xl font-semibold text-foreground">自选股</h1>
            <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
              管理认证用户自己的跟踪列表，查看条目备注、价格阈值，并从列表进入证券画像。
            </p>
          </div>
          <div className="text-right text-sm text-muted-foreground">
            <p className="font-medium text-foreground">当前范围</p>
            <p className="mt-1">用户隔离列表</p>
            <p className="mt-1">证券画像入口</p>
          </div>
        </div>
      </div>

      {state.status === "error" ? (
        <div className="rounded-lg border border-danger/25 bg-white p-5 text-sm text-danger shadow-sm">
          {state.error}
        </div>
      ) : null}

      {state.status === "loading" ? (
        <div className="rounded-lg border border-border bg-white p-5 text-sm text-muted-foreground shadow-sm">
          正在加载自选股...
        </div>
      ) : null}

      <div className="space-y-5">
        {watchlists.map((watchlist) => (
          <section
            className="overflow-hidden rounded-lg border border-border bg-white shadow-sm"
            key={watchlist.id}
          >
            <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border p-5">
              <div>
                <h2 className="text-lg font-semibold text-foreground">{watchlist.name}</h2>
                {watchlist.description ? (
                  <p className="mt-2 text-sm text-muted-foreground">{watchlist.description}</p>
                ) : null}
              </div>
              <span className="text-sm text-muted-foreground">{watchlist.items.length} 个标的</span>
            </div>

            {watchlist.items.map((item) => (
              <article
                className="grid gap-3 border-b border-border px-5 py-4 text-sm last:border-b-0 lg:grid-cols-[1fr_1.2fr_0.8fr_auto] lg:items-center"
                key={item.id}
              >
                <div>
                  <p className="font-medium text-foreground">
                    {item.market} / {item.symbol}
                  </p>
                  {item.note ? (
                    <p className="mt-1 text-muted-foreground">{item.note}</p>
                  ) : null}
                </div>
                <div className="text-muted-foreground">
                  <p>目标价：{item.target_price ?? "-"}</p>
                  <p className="mt-1">止损价：{item.stop_loss_price ?? "-"}</p>
                </div>
                <div className="text-muted-foreground">优先级 {item.priority}</div>
                <Link
                  className="inline-flex rounded-md border border-border px-3 py-2 font-medium text-primary hover:bg-muted"
                  href={`/instruments/${encodeURIComponent(item.market)}/${encodeURIComponent(
                    item.symbol,
                  )}`}
                >
                  查看画像
                </Link>
              </article>
            ))}

            {state.status === "ready" && watchlist.items.length === 0 ? (
              <p className="p-5 text-sm text-muted-foreground">该列表暂无标的。</p>
            ) : null}
          </section>
        ))}

        {state.status === "ready" && watchlists.length === 0 ? (
          <div className="rounded-lg border border-border bg-white p-5 text-sm text-muted-foreground shadow-sm">
            暂无自选股列表。
          </div>
        ) : null}
      </div>
    </section>
  );
}
