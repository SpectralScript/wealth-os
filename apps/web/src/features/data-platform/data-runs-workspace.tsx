"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import {
  DataPlatformEmptyState,
  DataPlatformErrorState,
  DataPlatformStatus,
  formatDataPlatformDateTime,
} from "@/features/data-platform/data-platform-presenters";
import { DataPlatformWorkspaceFrame } from "@/features/data-platform/data-platform-workspace-frame";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import type { RunListQuery } from "@/lib/api/data-platform";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";

export function DataRunsWorkspace() {
  const searchParams = useSearchParams();
  const { client, isAuthenticated } = useDataPlatformClient();
  const query: RunListQuery = {
    assetKey: searchParams.get("asset"),
    limit: 100,
    runStatus: searchParams.get("status"),
    triggerOrigin: searchParams.get("trigger"),
  };
  const runsQuery = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listRuns(query, signal),
    queryKey: dataPlatformQueryKeys.runs.list(query),
  });

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能查看数据运行。</LoginRequiredState>;
  }

  return (
    <DataPlatformWorkspaceFrame
      actions={
        <Button asChild size="sm" variant="outline">
          <Link href="/data/automations">管理自动化</Link>
        </Button>
      }
      description="查看服务端 Run 事实；触发来源、选择范围和执行目标分别呈现。"
      title="运行"
    >
      <Card>
        <CardHeader>
          <CardTitle>Run 目录</CardTitle>
          <CardDescription>
            本页不根据任务数量推导 Run 状态，只显示服务端返回的正式状态与降级证据。
          </CardDescription>
        </CardHeader>
        <CardContent>
          {runsQuery.isPending ? <LoadingState>正在加载运行记录…</LoadingState> : null}
          {runsQuery.isError ? (
            <DataPlatformErrorState
              error={runsQuery.error}
              onRetry={() => void runsQuery.refetch()}
            />
          ) : null}
          {runsQuery.data?.items.length === 0 ? (
            <DataPlatformEmptyState
              action={
                <Button asChild size="sm">
                  <Link href="/data/automations">检查自动化政策</Link>
                </Button>
              }
              title="没有匹配的 Run"
            >
              可调整筛选，或从允许触发的 AutomationPolicy 创建运行。
            </DataPlatformEmptyState>
          ) : null}
          {runsQuery.data && runsQuery.data.items.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Run</TableHead>
                  <TableHead>状态</TableHead>
                  <TableHead>触发来源</TableHead>
                  <TableHead>范围选择</TableHead>
                  <TableHead>执行目标</TableHead>
                  <TableHead>开始 / 完成</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {runsQuery.data.items.map((run) => (
                  <TableRow key={run.id}>
                    <TableCell>
                      <Button asChild className="h-auto justify-start p-0" variant="link">
                        <Link href={`/data/runs/${encodeURIComponent(run.id)}`}>
                          {run.asset_key}
                        </Link>
                      </Button>
                      <p className="font-mono text-xs text-muted-foreground">{run.id}</p>
                    </TableCell>
                    <TableCell>
                      <DataPlatformStatus status={run.status} />
                      {run.degraded ? (
                        <p className="mt-1 text-xs text-amber-700">degraded</p>
                      ) : null}
                    </TableCell>
                    <TableCell>{run.trigger_origin}</TableCell>
                    <TableCell>{run.selection_mode}</TableCell>
                    <TableCell>{run.run_target}</TableCell>
                    <TableCell className="text-xs">
                      <p>{formatDataPlatformDateTime(run.started_at)}</p>
                      <p>{formatDataPlatformDateTime(run.finished_at)}</p>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : null}
        </CardContent>
      </Card>
    </DataPlatformWorkspaceFrame>
  );
}
