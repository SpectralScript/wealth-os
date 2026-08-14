"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { LoadingState } from "@/components/ui/feedback-state";
import { Input } from "@/components/ui/input";
import { useNotifications } from "@/components/ui/notification";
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
  JsonEvidence,
} from "@/features/data-platform/data-platform-presenters";
import { DataPlatformWorkspaceFrame } from "@/features/data-platform/data-platform-workspace-frame";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";

export function DataRunDetailWorkspace({ runId }: { runId: string }) {
  const { notify } = useNotifications();
  const queryClient = useQueryClient();
  const { client, isAuthenticated } = useDataPlatformClient();
  const [reason, setReason] = useState("");
  const runQuery = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.getRun(runId, signal),
    queryKey: dataPlatformQueryKeys.runs.detail(runId),
  });
  const cancelMutation = useMutation({
    mutationFn: () => client!.cancelRun(runId, { reason: reason.trim() }),
    onSuccess: (updated) => {
      queryClient.setQueryData(dataPlatformQueryKeys.runs.detail(runId), updated);
      void queryClient.invalidateQueries({ queryKey: dataPlatformQueryKeys.runs.all() });
      notify({ message: "取消请求已由服务端接受。", variant: "success" });
    },
  });
  const retryMutation = useMutation({
    mutationFn: () => client!.retryRun(runId, { reason: reason.trim() }),
    onSuccess: (accepted) => {
      void queryClient.invalidateQueries({ queryKey: dataPlatformQueryKeys.runs.all() });
      notify({
        message: accepted.reused ? "已返回既有等价重跑。" : "新的重跑已受理。",
        variant: "success",
      });
    },
  });

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能查看运行详情。</LoginRequiredState>;
  }

  const detail = runQuery.data;

  return (
    <DataPlatformWorkspaceFrame
      actions={
        <Button asChild size="sm" variant="outline">
          <Link href="/data/runs">返回运行记录</Link>
        </Button>
      }
      description="这里查看数据资产是否完成获取、分层物化、检查和提交。传输正文仅在许可与审计策略允许时保存为 RawObject 证据，不属于 L1/L2 业务载荷。"
      title={detail ? `${detail.run.asset_key} · ${detail.run.status}` : runId}
    >
      {runQuery.isPending ? <LoadingState>正在加载运行详情…</LoadingState> : null}
      {runQuery.isError ? (
        <DataPlatformErrorState error={runQuery.error} onRetry={() => void runQuery.refetch()} />
      ) : null}
      {detail ? (
        <>
          <div className="grid gap-4 lg:grid-cols-4">
            <FactCard label="正式状态">
              <DataPlatformStatus status={detail.run.status} />
            </FactCard>
            <FactCard label="触发来源">
              {dataPlatformValueLabel(detail.run.trigger_origin)}
            </FactCard>
            <FactCard label="处理范围">
              {dataPlatformValueLabel(detail.run.selection_mode)}
            </FactCard>
            <FactCard label="执行目标">
              {dataPlatformValueLabel(detail.run.run_target)}
            </FactCard>
          </div>
          <Card>
            <CardHeader>
              <CardTitle>运行范围与摘要</CardTitle>
              <CardDescription>
                创建：{formatDataPlatformDateTime(detail.run.created_at)}；开始：
                {formatDataPlatformDateTime(detail.run.started_at)}；完成：
                {formatDataPlatformDateTime(detail.run.finished_at)}
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-4 lg:grid-cols-2">
              <JsonEvidence value={detail.run.scope} />
              <JsonEvidence value={detail.run.summary} />
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>取消或重试</CardTitle>
              <CardDescription>
                页面只显示当前状态允许的操作；提交后系统会再次核对，避免重复取消或重试。
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              {(cancelMutation.isError || retryMutation.isError) ? (
                <DataPlatformErrorState
                  error={cancelMutation.error ?? retryMutation.error}
                />
              ) : null}
              <Field>
                <FieldLabel htmlFor="run-action-reason">操作原因</FieldLabel>
                <FieldDescription>操作原因将写入控制审计。</FieldDescription>
                <Input
                  id="run-action-reason"
                  onChange={(event) => setReason(event.target.value)}
                  value={reason}
                />
              </Field>
              <div className="flex flex-wrap gap-2">
                {detail.run.allowed_actions.includes("cancel") ? (
                  <Button
                    disabled={!reason.trim() || cancelMutation.isPending}
                    onClick={() => cancelMutation.mutate()}
                    type="button"
                    variant="destructive"
                  >
                    取消运行
                  </Button>
                ) : null}
                {detail.run.allowed_actions.includes("retry") ? (
                  <Button
                    disabled={!reason.trim() || retryMutation.isPending}
                    onClick={() => retryMutation.mutate()}
                    type="button"
                  >
                    重跑
                  </Button>
                ) : null}
                {!detail.run.allowed_actions.some((action) =>
                  ["cancel", "retry"].includes(action),
                ) ? (
                  <p className="text-sm text-muted-foreground">当前没有可执行的恢复动作。</p>
                ) : null}
              </div>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>步骤时间线</CardTitle>
              <CardDescription>
                按处理步骤展示每次执行尝试，方便定位失败发生在哪一步、哪一次尝试。
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              {detail.tasks.length === 0 ? (
                <DataPlatformEmptyState title="尚无处理步骤">
                  运行记录已经创建，但执行节点尚未登记具体步骤。
                </DataPlatformEmptyState>
              ) : (
                detail.tasks.map((task) => (
                  <div className="rounded-lg border p-4" key={task.id}>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="font-medium">
                          {task.sequence}. {task.task_key}
                        </p>
                        <p className="text-xs text-muted-foreground">{task.task_kind}</p>
                      </div>
                      <DataPlatformStatus status={task.status} />
                    </div>
                    <div className="mt-3 flex flex-col gap-2">
                      {(task.attempts ?? []).map((attempt) => (
                        <div
                          className="flex flex-wrap items-center gap-2 rounded-md bg-muted/40 p-2 text-xs"
                          key={attempt.id}
                        >
                          <Badge variant="outline">第 {attempt.attempt_number} 次尝试</Badge>
                          <DataPlatformStatus status={attempt.status} />
                          <span>执行节点：{attempt.worker_id}</span>
                          <span>心跳：{formatDataPlatformDateTime(attempt.heartbeat_at)}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>处理分区</CardTitle>
              <CardDescription>每个分区保留外部来源、结果行数、字节数、RawObject 证据数、尝试和错误事实。</CardDescription>
            </CardHeader>
            <CardContent>
              {detail.partitions.length === 0 ? (
                <DataPlatformEmptyState title="此次运行没有分区记录">
                  本次任务无需分区，或尚未完成分区规划。
                </DataPlatformEmptyState>
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>逻辑分区</TableHead>
                      <TableHead>状态</TableHead>
                      <TableHead>外部数据源</TableHead>
                      <TableHead>结果行数 / 字节 / RawObject 证据数</TableHead>
                      <TableHead>尝试</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {detail.partitions.map((partition) => (
                      <TableRow key={partition.id}>
                        <TableCell>
                          <p>{partition.logical_partition_key}</p>
                          <JsonEvidence value={partition.partition_key} />
                        </TableCell>
                        <TableCell>
                          <DataPlatformStatus status={partition.status} />
                        </TableCell>
                        <TableCell>{partition.source_id ?? "—"}</TableCell>
                        <TableCell>
                          {partition.row_count} / {partition.byte_count} / {partition.raw_count}
                        </TableCell>
                        <TableCell>{partition.attempt_count}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>控制审计</CardTitle>
            </CardHeader>
            <CardContent>
              <JsonEvidence value={detail.recent_audits} />
            </CardContent>
          </Card>
        </>
      ) : null}
    </DataPlatformWorkspaceFrame>
  );
}

function FactCard({ children, label }: { children: React.ReactNode; label: string }) {
  return (
    <Card>
      <CardHeader>
        <CardDescription>{label}</CardDescription>
      </CardHeader>
      <CardContent>{children}</CardContent>
    </Card>
  );
}
