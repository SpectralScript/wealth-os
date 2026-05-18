"use client";

import { useEffect, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import { DataSection, DataWorkspaceFrame } from "@/features/data/data-workspace-frame";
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
    manual_sync: "按需同步",
    scheduled_sync: "定时同步",
  };
  return labels[jobType] ?? jobType;
}

function jobStatusText(status: string) {
  const labels: Record<string, string> = {
    completed: "已完成",
    failed: "失败",
    running: "运行中",
  };
  return labels[status] ?? status;
}

function qualityCheckText(checkCode: string) {
  const labels: Record<string, string> = {
    MISSING_DAILY_BAR: "缺少开市日行情",
    STALE_DATA: "数据滞后",
  };
  return labels[checkCode] ?? checkCode;
}

function severityText(severity: string) {
  const labels: Record<string, string> = {
    error: "需处理",
    warning: "告警",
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
            error: error instanceof Error ? error.message : "行情质量数据加载失败。",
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
    <section className="flex flex-col gap-6">
      {state.status === "error" ? (
        <Alert variant="destructive">
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      ) : null}

      {state.status === "loading" ? (
        <LoadingState>正在加载行情质量数据...</LoadingState>
      ) : null}

      <DataWorkspaceFrame
        badge={showIntro ? <StatusPill tone="degraded">质量监控</StatusPill> : null}
        description="查看日 K 同步记录和质量检查结果，确保自选股、组合和策略页面读取可靠行情数据。"
        title="行情质量监控"
      >
        <div className="grid gap-6 xl:grid-cols-[0.9fr_1.3fr]">
          <DataSection title="同步记录">
            <div className="flex flex-col gap-3">
              {jobs.map((job) => (
                <Card className="shadow-none" key={job.id}>
                  <CardContent className="p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-medium text-foreground">{job.provider.name}</span>
                      <span className="text-sm text-muted-foreground">{jobStatusText(job.status)}</span>
                    </div>
                    <p className="mt-2 text-sm text-muted-foreground">{jobTypeText(job.job_type)}</p>
                    {job.message ? (
                      <p className="mt-2 text-sm text-muted-foreground">{job.message}</p>
                    ) : null}
                  </CardContent>
                </Card>
              ))}
              {state.status === "ready" && jobs.length === 0 ? (
                <EmptyState>暂无行情同步记录。</EmptyState>
              ) : null}
            </div>
          </DataSection>

          <DataSection title="日 K 查询">
            <EmptyState title="等待选择">选择证券后查看日 K 数据。</EmptyState>
          </DataSection>
        </div>

        <DataSection title="质量检查结果">
          <div className="flex flex-col gap-3">
            {qualityResults.map((result) => (
              <Card className="border-danger/20 bg-danger/5 shadow-none" key={result.id}>
                <CardContent className="p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium text-foreground">{qualityCheckText(result.check_code)}</span>
                    <span className="text-sm text-danger">{severityText(result.severity)}</span>
                  </div>
                  <p className="mt-2 text-sm text-muted-foreground">
                    {result.market ?? "-"} / {result.symbol ?? "-"} / {result.trade_date ?? "-"}
                  </p>
                  <p className="mt-2 text-sm text-foreground">{result.message}</p>
                </CardContent>
              </Card>
            ))}
            {state.status === "ready" && qualityResults.length === 0 ? (
              <EmptyState>暂无质量问题。</EmptyState>
            ) : null}
          </div>
        </DataSection>
      </DataWorkspaceFrame>
    </section>
  );
}
