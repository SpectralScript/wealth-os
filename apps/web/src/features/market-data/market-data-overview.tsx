"use client";

import { useEffect, useState } from "react";

import { StatusPill } from "@/components/ui/status-pill";
import { fetchIngestionJobs, fetchQualityResults } from "@/lib/api-client";
import type { DataQualityResultRead, IngestionJobRead } from "@/types/market-data";

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type MarketDataOverviewProps = {
  accessToken: string | null;
  showIntro?: boolean;
};

function jobTypeText(jobType: string) {
  const labels: Record<string, string> = {
    daily_bars: "日 K 更新",
    manual_sync: "手动同步",
    scheduled_sync: "定时同步",
  };
  return labels[jobType] ?? jobType;
}

function jobStatusText(status: string) {
  const labels: Record<string, string> = {
    completed: "已完成",
    failed: "失败",
    running: "同步中",
  };
  return labels[status] ?? status;
}

function qualityCheckText(checkCode: string) {
  const labels: Record<string, string> = {
    MISSING_DAILY_BAR: "缺少开市日行情",
    STALE_DATA: "行情滞后",
  };
  return labels[checkCode] ?? checkCode;
}

function severityText(severity: string) {
  const labels: Record<string, string> = {
    error: "需处理",
    warning: "需关注",
  };
  return labels[severity] ?? severity;
}

export function MarketDataOverview({ accessToken, showIntro = true }: MarketDataOverviewProps) {
  const [jobs, setJobs] = useState<IngestionJobRead[]>([]);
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
        const [nextJobs, nextQualityResults] = await Promise.all([
          fetchIngestionJobs(accessToken),
          fetchQualityResults(accessToken, { severity: "error" }),
        ]);
        if (mounted) {
          setJobs(nextJobs);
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
      {showIntro ? (
        <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <StatusPill tone="degraded">行情维护</StatusPill>
              <h1 className="mt-4 text-3xl font-semibold text-foreground">行情维护</h1>
              <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
                查看日 K 更新记录和质量提醒，确保自选股、组合和策略页面读取到可靠行情。
              </p>
            </div>
            <div className="text-right text-sm text-muted-foreground">
              <p className="font-medium text-foreground">质量优先</p>
              <p className="mt-1">异常数据会进入风控输入</p>
            </div>
          </div>
        </div>
      ) : null}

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
          <h2 className="text-lg font-semibold text-foreground">最近更新</h2>
          <div className="mt-4 space-y-3">
            {jobs.map((job) => (
              <article className="rounded-md border border-border p-4" key={job.id}>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium text-foreground">{job.provider.name}</span>
                  <span className="text-sm text-muted-foreground">{jobStatusText(job.status)}</span>
                </div>
                <p className="mt-2 text-sm text-muted-foreground">{jobTypeText(job.job_type)}</p>
                {job.message ? (
                  <p className="mt-2 text-sm text-muted-foreground">{job.message}</p>
                ) : null}
              </article>
            ))}
            {state.status === "ready" && jobs.length === 0 ? (
              <p className="text-sm text-muted-foreground">暂无行情更新记录。</p>
            ) : null}
          </div>
        </section>

        <section className="overflow-hidden rounded-lg border border-border bg-white shadow-sm">
          <div className="border-b border-border p-5">
            <h2 className="text-lg font-semibold text-foreground">日 K 查询</h2>
          </div>
          <p className="p-5 text-sm text-muted-foreground">选择证券后查看日 K 数据。</p>
        </section>
      </div>

      <section className="rounded-lg border border-border bg-white p-5 shadow-sm">
        <h2 className="text-lg font-semibold text-foreground">质量结果</h2>
        <div className="mt-4 space-y-3">
          {qualityResults.map((result) => (
            <article className="rounded-md border border-danger/20 bg-danger/5 p-4" key={result.id}>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-medium text-foreground">{qualityCheckText(result.check_code)}</span>
                <span className="text-sm text-danger">{severityText(result.severity)}</span>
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
