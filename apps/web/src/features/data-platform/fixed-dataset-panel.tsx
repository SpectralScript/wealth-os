"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { PagedItems } from "@/components/ui/paged-items";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import { DataPlatformErrorState } from "@/features/data-platform/data-platform-presenters";
import type { DataPlatformClient } from "@/lib/api/data-platform";
import type { InputConfigurationRead } from "@/types/data-platform";

export function FixedDatasetPanel({ result, client, cacheScope, canBuild }: {
  result: InputConfigurationRead; client: DataPlatformClient; cacheScope: string; canBuild: boolean;
}) {
  const stockLabel = useStockLabel();
  const queryClient = useQueryClient();
  const [runId, setRunId] = useState(result.dataset_run_id ?? "");
  const build = useMutation({
    mutationFn: () => client.materializeInputConfiguration(result.id, crypto.randomUUID()),
    onSuccess: (value) => setRunId(value.run_id),
  });
  const run = useQuery({
    queryKey: ["input-dataset-run", cacheScope, runId],
    queryFn: ({ signal }) => client.getInputDatasetRun(runId, signal),
    enabled: Boolean(runId && !result.dataset_id),
    retry: false,
    refetchInterval: (query) => query.state.error || ["SUCCEEDED", "FAILED", "CANCELLED"].includes(query.state.data?.run.status ?? "") ? false : 1500,
  });
  const status = run.data?.run.status;
  useEffect(() => {
    if (status && ["SUCCEEDED", "FAILED", "CANCELLED"].includes(status) && !result.dataset_id) {
      void queryClient.invalidateQueries({ queryKey: ["frozen-input", cacheScope, result.id] });
    }
  }, [status, result.dataset_id, result.id, cacheScope, queryClient]);
  const waiting = build.isPending || Boolean(runId && !result.dataset_id && (!status || ["QUEUED", "RUNNING"].includes(status)));
  const data = result.dataset;
  const rows = data?.rows ?? [];
  const columns = Object.keys(rows[0] ?? {}).slice(0, 16);
  return <Card>
    <CardHeading title={result.dataset_id ? "数据集已保存" : "创建数据集"}
      description="模型和策略可引用同一份数据集。创建完成后，仍需核对数据质量及历史时点适用性。" />
    <CardContent layout="stack">
      {result.snapshot.input_bindings?.length ? <details><summary className="cursor-pointer text-sm">查看使用的数据版本</summary><PagedItems items={result.snapshot.input_bindings} label="固定输入绑定">{(visible) => (
        <Table className="min-w-[36rem]"><TableColumns columns={["输入数据", "数据版本"]} /><TableBody>{visible.map((binding, index) => <TableRow key={index}><TableCell>{String(binding.data_name)}</TableCell><TableCell className="max-w-96 break-all font-mono text-xs">{String(binding.version_id)}</TableCell></TableRow>)}</TableBody></Table>
      )}</PagedItems></details> : null}
      {build.isError ? <DataPlatformErrorState error={build.error} /> : null}
      {run.isError ? <DataPlatformErrorState error={run.error} onRetry={() => void run.refetch()} /> : null}
      {waiting ? <LoadingState>后台正在创建并保存数据集</LoadingState> : null}
      {status === "FAILED" || status === "CANCELLED" ? <Alert variant="destructive"><AlertTitle>未能创建数据集</AlertTitle><AlertDescription>请在运行详情查看原因。修复数据来源或运行环境后，可重新提交。原运行和输入仍可追溯。</AlertDescription></Alert> : null}
      {result.dataset_id ? <>
        <p className="break-all font-mono text-xs">数据集：{result.dataset_id}</p>
        <p className="text-sm">输入范围：{data?.start} 至 {data?.end} · {data?.symbols.map((code) => stockLabel(code)).join("、")} · 历史模式：{data?.history_mode}</p>
        <Alert>
          <AlertTitle>因子评估使用条件</AlertTitle>
          <AlertDescription>
            <p>在因子详情选择此配置。评估时需明确选择两只证券，并提供所选因子和对应周期的复权远期收益标签。运行前会检查数据是否齐全、标签是否完整。</p>
            <Button asChild variant="outline" size="sm" className="h-auto min-h-9 max-w-full whitespace-normal"><Link href="/quant/factors">前往因子目录</Link></Button>
          </AlertDescription>
        </Alert>
        {rows.length ? <details><summary className="cursor-pointer text-sm">查看固定样本预览（{rows.length} 行）</summary><Table className="min-w-[48rem]"><TableColumns columns={columns} /><TableBody>{rows.map((row, index) => <TableRow key={index}>{columns.map((column) => <TableCell key={column} className="max-w-64 break-words text-xs">{row[column] == null ? "缺失" : typeof row[column] === "object" ? JSON.stringify(row[column]) : String(row[column])}</TableCell>)}</TableRow>)}</TableBody></Table></details> : null}
      </> : canBuild ? <Button className="w-fit" disabled={waiting || result.dataset_status !== "ready_to_build"} onClick={() => build.mutate()}>{waiting ? "正在创建…" : "创建并保存数据集"}</Button> : <p className="text-sm text-muted-foreground">当前账号可查看自己的输入配置。创建数据集需要研究员、操作员或管理员权限。</p>}
      {runId ? <Button variant="outline" size="sm" className="w-fit" asChild><Link href={`/tasks/runs?runId=${encodeURIComponent(runId)}#run-detail`}>查看数据集创建记录</Link></Button> : null}
    </CardContent>
  </Card>;
}
