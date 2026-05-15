"use client";

import { useEffect, useState } from "react";

import { StatusPill } from "@/components/ui/status-pill";
import { fetchDailyBars, fetchIngestionJobs, fetchQualityResults } from "@/lib/api-client";
import type {
  DailyBarRead,
  DataQualityResultRead,
  IngestionJobRead,
} from "@/types/market-data";

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type MarketDataOverviewProps = {
  accessToken: string | null;
};

const DEFAULT_FILTERS = {
  end: "2026-05-15",
  market: "CN",
  start: "2026-05-14",
  symbol: "600000.SS",
};

export function MarketDataOverview({ accessToken }: MarketDataOverviewProps) {
  const [jobs, setJobs] = useState<IngestionJobRead[]>([]);
  const [dailyBars, setDailyBars] = useState<DailyBarRead[]>([]);
  const [qualityResults, setQualityResults] = useState<DataQualityResultRead[]>([]);
  const [state, setState] = useState<LoadState>({ status: "loading" });

  useEffect(() => {
    let mounted = true;

    async function loadMarketData() {
      if (!accessToken) {
        return;
      }

      setState({ status: "loading" });
      try {
        const [nextJobs, nextDailyBars, nextQualityResults] = await Promise.all([
          fetchIngestionJobs(accessToken),
          fetchDailyBars(accessToken, DEFAULT_FILTERS),
          fetchQualityResults(accessToken, { severity: "error" }),
        ]);
        if (mounted) {
          setJobs(nextJobs);
          setDailyBars(nextDailyBars);
          setQualityResults(nextQualityResults);
          setState({ status: "ready" });
        }
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "行情数据加载失败。",
          });
        }
      }
    }

    void loadMarketData();

    return () => {
      mounted = false;
    };
  }, [accessToken]);

  return (
    <section className="space-y-6">
      <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <StatusPill tone="degraded">里程碑 3</StatusPill>
            <h1 className="mt-4 text-3xl font-semibold text-foreground">行情数据</h1>
            <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
              查看日 K 导入任务、固定样本行情和数据质量问题。当前使用 PostgreSQL 开发存储，后续可切换到 ClickHouse。
            </p>
          </div>
          <div className="text-right text-sm text-muted-foreground">
            <p className="font-medium text-foreground">默认样本</p>
            <p className="mt-1">
              {DEFAULT_FILTERS.market} / {DEFAULT_FILTERS.symbol}
            </p>
            <p className="mt-1">
              {DEFAULT_FILTERS.start} 至 {DEFAULT_FILTERS.end}
            </p>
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
          正在加载行情数据...
        </div>
      ) : null}

      <div className="grid gap-5 xl:grid-cols-[0.9fr_1.3fr]">
        <section className="rounded-lg border border-border bg-white p-5 shadow-sm">
          <h2 className="text-lg font-semibold text-foreground">采集任务</h2>
          <div className="mt-4 space-y-3">
            {jobs.map((job) => (
              <article className="rounded-md border border-border p-4" key={job.id}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium text-foreground">{job.provider.code}</span>
                  <span className="text-sm text-muted-foreground">{job.status}</span>
                </div>
                <p className="mt-2 text-sm text-muted-foreground">{job.job_type}</p>
                {job.message ? (
                  <p className="mt-2 text-sm text-muted-foreground">{job.message}</p>
                ) : null}
              </article>
            ))}
            {state.status === "ready" && jobs.length === 0 ? (
              <p className="text-sm text-muted-foreground">暂无采集任务。</p>
            ) : null}
          </div>
        </section>

        <section className="overflow-hidden rounded-lg border border-border bg-white shadow-sm">
          <div className="border-b border-border p-5">
            <h2 className="text-lg font-semibold text-foreground">日 K 样本</h2>
          </div>
          <div className="grid grid-cols-[1fr_1fr_0.8fr_0.8fr_0.8fr_0.8fr] gap-3 border-b border-border bg-muted/45 px-4 py-3 text-xs font-semibold text-muted-foreground max-lg:hidden">
            <span>日期</span>
            <span>代码</span>
            <span>开盘</span>
            <span>最高</span>
            <span>最低</span>
            <span>收盘</span>
          </div>
          {dailyBars.map((bar) => (
            <div
              className="grid gap-2 border-b border-border px-4 py-4 text-sm last:border-b-0 lg:grid-cols-[1fr_1fr_0.8fr_0.8fr_0.8fr_0.8fr] lg:gap-3"
              key={bar.id}
            >
              <span className="font-medium text-foreground">{bar.trade_date}</span>
              <span className="text-primary">{bar.symbol}</span>
              <span className="text-muted-foreground">{bar.open}</span>
              <span className="text-muted-foreground">{bar.high}</span>
              <span className="text-muted-foreground">{bar.low}</span>
              <span className="font-medium text-foreground">{bar.close}</span>
            </div>
          ))}
          {state.status === "ready" && dailyBars.length === 0 ? (
            <p className="p-5 text-sm text-muted-foreground">暂无日 K 数据。</p>
          ) : null}
        </section>
      </div>

      <section className="rounded-lg border border-border bg-white p-5 shadow-sm">
        <h2 className="text-lg font-semibold text-foreground">质量结果</h2>
        <div className="mt-4 space-y-3">
          {qualityResults.map((result) => (
            <article className="rounded-md border border-danger/20 bg-danger/5 p-4" key={result.id}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-medium text-foreground">{result.check_code}</span>
                <span className="text-sm text-danger">{result.severity}</span>
              </div>
              <p className="mt-2 text-sm text-muted-foreground">
                {result.market ?? "-"} / {result.symbol ?? "-"} / {result.trade_date ?? "-"}
              </p>
              <p className="mt-2 text-sm text-foreground">{result.message}</p>
            </article>
          ))}
          {state.status === "ready" && qualityResults.length === 0 ? (
            <p className="text-sm text-muted-foreground">暂无质量问题。</p>
          ) : null}
        </div>
      </section>
    </section>
  );
}
