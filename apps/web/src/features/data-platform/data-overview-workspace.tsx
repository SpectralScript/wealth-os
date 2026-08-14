"use client";

import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  CircleAlert,
  Database,
  FileCheck2,
  Layers3,
  RadioTower,
  ShieldCheck,
} from "lucide-react";
import Link from "next/link";

import { PageStack } from "@/components/layout/page-layout";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import {
  DataPlatformEmptyState,
  DataPlatformErrorState,
  DataPlatformStatus,
  dataPlatformValueLabel,
  formatDataPlatformDateTime,
} from "@/features/data-platform/data-platform-presenters";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";

const OVERVIEW_LIMIT = 5;
const assetQuery = { limit: OVERVIEW_LIMIT } as const;
const sourceQuery = { limit: OVERVIEW_LIMIT } as const;
const runQuery = { limit: OVERVIEW_LIMIT } as const;
const issueQuery = { issueStatus: "open", limit: OVERVIEW_LIMIT } as const;
const snapshotQuery = { limit: 1 } as const;
const releaseQuery = { limit: OVERVIEW_LIMIT } as const;

type PipelineStep = {
  description: string;
  href: string;
  icon: typeof Database;
  label: string;
  status: string;
  tone: StatusTone;
};

export function DataOverviewWorkspace() {
  const { client, isAuthenticated } = useDataPlatformClient();
  const assets = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listAssets(assetQuery, signal),
    queryKey: dataPlatformQueryKeys.assets.list(assetQuery),
  });
  const sources = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listSources(sourceQuery, signal),
    queryKey: dataPlatformQueryKeys.sources.list(sourceQuery),
  });
  const runs = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listRuns(runQuery, signal),
    queryKey: dataPlatformQueryKeys.runs.list(runQuery),
  });
  const issues = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listQualityIssues(issueQuery, signal),
    queryKey: dataPlatformQueryKeys.qualityIssues.list(issueQuery),
  });
  const snapshots = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listSnapshots(snapshotQuery, signal),
    queryKey: dataPlatformQueryKeys.snapshots.list(snapshotQuery),
  });
  const releases = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listReleases(releaseQuery, signal),
    queryKey: dataPlatformQueryKeys.releases.list(releaseQuery),
  });

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能查看数据管理总览。</LoginRequiredState>;
  }

  const pending = [assets, sources, runs, issues, snapshots, releases].some(
    (query) => query.isPending,
  );
  const failed = [assets, sources, runs, issues, snapshots, releases].filter(
    (query) => query.isError,
  );
  const unhealthySourceCount =
    sources.data?.items.filter(({ source }) => source.health_status === "unhealthy").length ?? 0;
  const pipeline: PipelineStep[] = [
    {
      description: `${sources.data?.total ?? 0} 份已配置连接器`,
      href: "/data/sources",
      icon: RadioTower,
      label: "来源配置",
      status: unhealthySourceCount > 0 ? `${unhealthySourceCount} 个异常` : "连接状态",
      tone: unhealthySourceCount > 0 ? "failed" : sources.data?.total ? "ok" : "neutral",
    },
    {
      description: `${assets.data?.total ?? 0} 项资产`,
      href: "/data/assets",
      icon: Database,
      label: "数据资产",
      status: assets.data?.total ? "目录已建立" : "等待数据",
      tone: assets.data?.total ? "ok" : "neutral",
    },
    {
      description: `${issues.data?.total ?? 0} 个待处理`,
      href: "/data/quality",
      icon: ShieldCheck,
      label: "质量",
      status: issues.data?.total ? "需要复核" : "没有阻断",
      tone: issues.data?.total ? "degraded" : "ok",
    },
    {
      description: `${snapshots.data?.total ?? 0} 个快照`,
      href: "/data/snapshots",
      icon: Layers3,
      label: "治理快照",
      status: snapshots.data?.total ? "可追溯" : "尚未冻结",
      tone: snapshots.data?.total ? "ok" : "neutral",
    },
    {
      description: `${releases.data?.total ?? 0} 个发布`,
      href: "/data/snapshots",
      icon: FileCheck2,
      label: "发布",
      status: releases.data?.total ? "已有可用版本" : "尚未发布",
      tone: releases.data?.total ? "ok" : "neutral",
    },
  ];

  return (
    <PageStack>
      <header className="flex flex-col gap-5 border-b border-border pb-6 lg:flex-row lg:items-end lg:justify-between">
        <div className="flex max-w-3xl flex-col gap-2">
          <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">数据管理</h1>
          <p className="max-w-2xl text-sm leading-6 text-muted-foreground sm:text-base">
            从固定来源配置、L1 来源副本、L2 标准数据到质量、快照和发布，沿可追溯链路准备投资计算输入；L3/L4 接入后继续复用同一治理体系。
          </p>
        </div>
        <div className="flex flex-col gap-2 sm:flex-row">
          <Button asChild>
            <Link href="/data/sources">管理外部数据源</Link>
          </Button>
          <Button asChild variant="outline">
            <Link href="/data/assets">查看标准数据</Link>
          </Button>
        </div>
      </header>

      {pending ? <LoadingState>正在汇总数据管线状态…</LoadingState> : null}
      {failed.length === 6 ? (
        <DataPlatformErrorState
          error={assets.error}
          onRetry={() => {
            void Promise.all([
              assets.refetch(),
              sources.refetch(),
              runs.refetch(),
              issues.refetch(),
              snapshots.refetch(),
              releases.refetch(),
            ]);
          }}
        />
      ) : null}

      <AttentionRail
        issueCount={issues.data?.total ?? 0}
        issueTitle={issues.data?.items[0]?.title}
        sourceCount={unhealthySourceCount}
      />

      <section aria-labelledby="data-pipeline-title" className="flex flex-col gap-3">
        <div className="flex items-center justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold" id="data-pipeline-title">数据管线</h2>
            <p className="text-sm text-muted-foreground">每一步都读取服务端事实，不生成前端推测状态。</p>
          </div>
          <Button asChild size="sm" variant="ghost">
            <Link href="/data/runs">查看运行记录<ArrowRight /></Link>
          </Button>
        </div>
        <div className="grid gap-3 lg:grid-cols-5">
          {pipeline.map((step, index) => (
            <PipelineCard isLast={index === pipeline.length - 1} key={step.label} step={step} />
          ))}
        </div>
      </section>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.08fr)_minmax(0,0.92fr)]">
        <Card>
          <CardHeader className="flex-row items-start justify-between gap-4">
            <div className="flex flex-col gap-1">
              <CardTitle>来源配置与数据资产</CardTitle>
              <CardDescription>先核对固定连接配置，再查看服务端登记的数据资产与契约。</CardDescription>
            </div>
            <Badge variant="outline">{sources.data?.total ?? 0} 来源 · {assets.data?.total ?? 0} 资产</Badge>
          </CardHeader>
          <CardContent className="flex flex-col gap-5">
            <OverviewList
              empty="尚未配置外部数据源。"
              items={sources.data?.items.map(({ source }) => ({
                href: "/data/sources",
                meta: `${source.connector_code} · ${formatDataPlatformDateTime(source.last_checked_at)}`,
                status: source.health_status,
                title: source.name,
              })) ?? []}
              label="外部数据源"
            />
            <OverviewList
              empty="尚未登记数据资产。"
              items={assets.data?.items.map((asset) => ({
                href: `/data/assets/${encodeURIComponent(asset.asset_key)}`,
                meta: `${dataPlatformValueLabel(asset.data_layer)} · ${asset.domain} · ${asset.owner}`,
                status: asset.lifecycle_status,
                title: asset.name,
              })) ?? []}
              label="数据资产"
            />
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-start justify-between gap-4">
            <div className="flex flex-col gap-1">
              <CardTitle>最近运行</CardTitle>
              <CardDescription>追踪失败、降级和最近完成的数据任务。</CardDescription>
            </div>
            <Badge variant="outline">{runs.data?.total ?? 0} 条记录</Badge>
          </CardHeader>
          <CardContent>
            {runs.data?.items.length ? (
              <div className="divide-y divide-border">
                {runs.data.items.map((run) => (
                  <Link
                    className="flex items-center justify-between gap-4 py-3 first:pt-0 last:pb-0 hover:text-primary"
                    href={`/data/runs/${encodeURIComponent(run.id)}`}
                    key={run.id}
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium">{run.asset_key}</p>
                      <p className="truncate text-xs text-muted-foreground">
                        {run.run_target} · {formatDataPlatformDateTime(run.created_at)}
                      </p>
                    </div>
                    <DataPlatformStatus status={run.degraded ? "degraded" : run.status} />
                  </Link>
                ))}
              </div>
            ) : (
              <DataPlatformEmptyState title="尚无数据运行">
                配置来源并物化数据资产后，运行证据会显示在这里。
              </DataPlatformEmptyState>
            )}
          </CardContent>
        </Card>
      </div>

      <Card className="border-primary/20 bg-primary/[0.03]">
        <CardContent className="flex flex-col gap-4 p-5 sm:flex-row sm:items-center sm:justify-between sm:p-6">
          <div className="flex items-start gap-3">
            <div className="rounded-md bg-primary/10 p-2 text-primary"><FileCheck2 className="size-5" /></div>
            <div>
              <h2 className="font-semibold">正式发布</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                {releases.data?.items[0]
                  ? `最近发布：${releases.data.items[0].channel} · 第 ${releases.data.items[0].generation} 代 · ${formatDataPlatformDateTime(releases.data.items[0].published_at)}`
                  : "当前没有已发布的数据版本。只有通过质量门禁的固定快照才能进入正式读取链路。"}
              </p>
            </div>
          </div>
          <Button asChild size="sm" variant="outline">
            <Link href="/data/snapshots">查看快照与发布<ArrowRight /></Link>
          </Button>
        </CardContent>
      </Card>
    </PageStack>
  );
}

function AttentionRail({
  issueCount,
  issueTitle,
  sourceCount,
}: {
  issueCount: number;
  issueTitle?: string;
  sourceCount: number;
}) {
  const needsAttention = issueCount > 0 || sourceCount > 0;
  return (
    <section
      aria-labelledby="attention-title"
      className="flex flex-col gap-4 rounded-lg border border-border bg-card px-4 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-5"
    >
      <div className="flex items-start gap-3">
        <div className={needsAttention ? "text-warning" : "text-success"}>
          {needsAttention ? <CircleAlert className="size-5" /> : <ShieldCheck className="size-5" />}
        </div>
        <div>
          <h2 className="text-sm font-semibold" id="attention-title">
            {needsAttention ? "需要先处理" : "当前没有数据阻断"}
          </h2>
          <p className="mt-1 text-sm text-muted-foreground">
            {needsAttention
              ? `${issueCount} 个质量问题、${sourceCount} 个异常来源。${issueTitle ? ` 首项：${issueTitle}` : ""}`
              : "来源与质量检查未返回待处理项，可继续核对快照和发布证据。"}
          </p>
        </div>
      </div>
      <Button asChild size="sm" variant={needsAttention ? "outline" : "ghost"}>
        <Link href={issueCount > 0 ? "/data/quality" : "/data/sources"}>
          {needsAttention ? "查看处理项" : "核对来源"}<ArrowRight />
        </Link>
      </Button>
    </section>
  );
}

function PipelineCard({ isLast, step }: { isLast: boolean; step: PipelineStep }) {
  const Icon = step.icon;
  return (
    <Link
      className="group relative flex min-w-0 gap-3 rounded-lg border border-border bg-card p-4 transition-colors hover:border-primary/40 hover:bg-primary/[0.02] lg:flex-col"
      href={step.href}
    >
      <div className="flex size-9 shrink-0 items-center justify-center rounded-md bg-muted text-foreground">
        <Icon className="size-4" />
      </div>
      <div className="min-w-0">
        <div className="flex items-center gap-2">
          <h3 className="text-sm font-semibold">{step.label}</h3>
          <StatusPill tone={step.tone}>{step.status}</StatusPill>
        </div>
        <p className="mt-2 text-xs text-muted-foreground">{step.description}</p>
      </div>
      {!isLast ? (
        <ArrowRight className="absolute -right-2.5 top-1/2 z-10 hidden size-5 -translate-y-1/2 rounded-full bg-background p-1 text-muted-foreground lg:block" />
      ) : null}
    </Link>
  );
}

function OverviewList({
  empty,
  items,
  label,
}: {
  empty: string;
  items: Array<{ href: string; meta: string; status: string; title: string }>;
  label: string;
}) {
  return (
    <section aria-label={label} className="flex flex-col gap-2">
      <h3 className="text-xs font-semibold uppercase tracking-[0.12em] text-muted-foreground">{label}</h3>
      {items.length ? (
        <div className="divide-y divide-border rounded-md border border-border">
          {items.slice(0, 3).map((item) => (
            <Link
              className="flex items-center justify-between gap-4 px-3 py-3 hover:bg-muted/40"
              href={item.href}
              key={item.href}
            >
              <div className="min-w-0">
                <p className="truncate text-sm font-medium">{item.title}</p>
                <p className="truncate text-xs text-muted-foreground">{item.meta}</p>
              </div>
              <DataPlatformStatus status={item.status} />
            </Link>
          ))}
        </div>
      ) : (
        <p className="rounded-md border border-dashed border-border px-3 py-4 text-sm text-muted-foreground">{empty}</p>
      )}
    </section>
  );
}
