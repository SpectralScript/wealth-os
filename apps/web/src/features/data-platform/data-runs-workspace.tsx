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
  dataPlatformValueLabel,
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
      description="这里跟踪数据资产的获取、分层物化、质量检查和发布。运行记录保存冻结定义、任务、分区、尝试与结果；RawObject 是否留存由许可和审计策略决定。"
      title="运行记录"
    >
      <Card>
        <CardHeader>
          <CardTitle>数据任务记录</CardTitle>
          <CardDescription>
            状态以系统记录为准；任务即使完成，也可能因部分数据异常被标记为降级。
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
                  <Link href="/data/automations">检查数据资产自动化</Link>
                </Button>
              }
              title="没有匹配的运行记录"
            >
              可调整筛选条件，或前往“数据资产自动化”检查并执行计划。
            </DataPlatformEmptyState>
          ) : null}
          {runsQuery.data && runsQuery.data.items.length > 0 ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>目标数据资产 / 任务</TableHead>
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
                        <p className="mt-1 text-xs text-amber-700">存在降级项</p>
                      ) : null}
                    </TableCell>
                    <TableCell>{dataPlatformValueLabel(run.trigger_origin)}</TableCell>
                    <TableCell>{dataPlatformValueLabel(run.selection_mode)}</TableCell>
                    <TableCell>{dataPlatformValueLabel(run.run_target)}</TableCell>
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
