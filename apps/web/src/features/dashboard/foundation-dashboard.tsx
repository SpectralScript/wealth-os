"use client";

import { useEffect, useMemo, useState } from "react";

import { AppShell } from "@/components/layout/app-shell";
import { PageStack } from "@/components/layout/page-layout";
import { PublicMarketPanel } from "@/features/market/public-market-panel";
import { Alert, AlertDescription } from "@/components/ui/alert";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { fetchHealth } from "@/lib/api/platform";
import { formatChinaDateTime } from "@/lib/time";
import type { HealthResponse, HealthStatus } from "@/types/health";

type HealthState =
  | { status: "loading"; data?: undefined; error?: undefined }
  | { status: "ready"; data: HealthResponse; error?: undefined }
  | { status: "error"; data?: undefined; error: string };

function toneForStatus(status: HealthStatus | "loading" | "unreachable"): StatusTone {
  if (status === "OK") {
    return "ok";
  }

  if (status === "FAILED" || status === "unreachable") {
    return "failed";
  }

  if (status === "DEGRADED") {
    return "degraded";
  }

  return "neutral";
}

function componentDisplayName(name: string, fallback: string) {
  const labels: Record<string, string> = {
    api: "服务连接",
    database: "投资记录",
    cache: "任务缓存",
    market_data: "行情读取",
    object_storage: "研究文件",
    scheduler: "提醒任务",
  };
  return labels[name] ?? fallback;
}

function componentSummary(component: HealthResponse["components"][number]) {
  const summaries: Record<string, string> = {
    database: "投资记录存储暂未确认；登录后可查看完整诊断。",
    cache: "任务缓存暂未确认；策略任务可能稍后刷新。",
    market_data: "行情读取暂未确认；请以公开市场概览和行情页状态为准。",
    object_storage: "研究文件存储暂未确认；附件与导出可能稍后可用。",
    scheduler: "提醒任务暂未确认；计划任务状态可在系统页查看。",
  };

  return summaries[component.name] ?? "该服务暂未确认；登录后可查看完整诊断。";
}

function formatCheckedAt(value: string) {
  return formatChinaDateTime(value);
}

function ServiceOverview({ health, serviceStatus }: { health: HealthState; serviceStatus: { label: string; tone: StatusTone } }) {
  return (
    <Card className="bg-card/90 shadow-panel">
      <CardHeader className="flex flex-row items-start justify-between gap-4">
        <div>
          <CardTitle asChild className="text-lg">
            <h2>运行概览</h2>
          </CardTitle>
        </div>
        <StatusPill tone={serviceStatus.tone}>{serviceStatus.label}</StatusPill>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {health.status === "ready" ? (
          <>
            <div className="grid gap-3 sm:grid-cols-2">
              <MetricBlock label="服务" value={health.data.service} />
              <MetricBlock label="版本" value={health.data.version} />
            </div>
            <p className="text-sm text-muted-foreground">
              最近检查：{formatCheckedAt(health.data.checked_at)}
            </p>
            <Separator />
            <div className="flex flex-col gap-3">
              {health.data.components.slice(0, 4).map((component) => (
                <div className="flex items-start justify-between gap-4" key={component.name}>
                  <div className="min-w-0">
                    <p className="text-sm font-medium text-foreground">
                      {componentDisplayName(component.name, component.display_name)}
                    </p>
                    {component.status === "OK" ? null : (
                      <p className="mt-1 text-xs leading-5 text-muted-foreground">{componentSummary(component)}</p>
                    )}
                  </div>
                  <StatusPill tone={toneForStatus(component.status)}>{component.status_text}</StatusPill>
                </div>
              ))}
            </div>
          </>
        ) : health.status === "loading" ? (
          <div className="flex flex-col gap-3">
            <Skeleton className="h-14 rounded-lg" />
            <Skeleton className="h-14 rounded-lg" />
            <Skeleton className="h-14 rounded-lg" />
          </div>
        ) : (
          <Alert variant="destructive">
            <AlertDescription>{health.error}</AlertDescription>
          </Alert>
        )}
      </CardContent>
    </Card>
  );
}

function MetricBlock({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className="mt-1 font-semibold text-foreground">{value}</p>
    </div>
  );
}

export function FoundationDashboard() {
  const [health, setHealth] = useState<HealthState>({ status: "loading" });

  useEffect(() => {
    let mounted = true;

    fetchHealth()
      .then((data) => {
        if (mounted) {
          setHealth({ status: "ready", data });
        }
      })
      .catch(() => {
        if (mounted) {
          setHealth({
            status: "error",
            error: "暂时无法确认服务可用性，请稍后重试。",
          });
        }
      });

    return () => {
      mounted = false;
    };
  }, []);

  const serviceStatus = useMemo(() => {
    if (health.status === "loading") {
      return { label: "正在同步", tone: toneForStatus("loading") };
    }

    if (health.status === "error") {
      return { label: "需要稍后重试", tone: toneForStatus("unreachable") };
    }

    return { label: health.data.status_text, tone: toneForStatus(health.data.status) };
  }, [health]);

  return (
    <AppShell>
      <PageStack>
        <header className="flex flex-col gap-1">
          <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">投资工作台</h1>
          <p className="text-sm leading-6 text-muted-foreground">面向个人投资研究、组合管理与决策复盘。</p>
        </header>
        <div className="grid min-w-0 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_22rem]">
          <PublicMarketPanel />
          <ServiceOverview health={health} serviceStatus={serviceStatus} />
        </div>
      </PageStack>
    </AppShell>
  );
}
