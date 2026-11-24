"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { DataPlatformErrorState } from "@/features/data-platform/data-platform-presenters";
import type { DataPlatformClient } from "@/lib/api/data-platform";
import type { InputConfigurationRead } from "@/types/data-platform";

export function FixedDatasetPanel({ result, client, cacheScope, canBuild }: {
  result: InputConfigurationRead; client: DataPlatformClient; cacheScope: string; canBuild: boolean;
}) {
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
    <CardHeader><CardTitle>{result.dataset_id ? "固定 Dataset 已保存" : "构建固定 Dataset"}</CardTitle><CardDescription>模型与策略共用这个固定输入编号。构建经平台 Worker 执行；保存成功后仍须检查研究质量与历史限制。</CardDescription></CardHeader>
    <CardContent className="flex min-w-0 flex-col gap-4">
      {result.snapshot.input_bindings?.length ? <details><summary className="cursor-pointer text-sm">查看已冻结的标准依赖</summary><Table className="min-w-[36rem]"><TableHeader><TableRow><TableHead>输入资产</TableHead><TableHead>精确版本</TableHead></TableRow></TableHeader><TableBody>{result.snapshot.input_bindings.map((binding, index) => <TableRow key={index}><TableCell>{String(binding.data_name)}</TableCell><TableCell className="max-w-96 break-all font-mono text-xs">{String(binding.version_id)}</TableCell></TableRow>)}</TableBody></Table></details> : null}
      {build.isError ? <DataPlatformErrorState error={build.error} /> : null}
      {run.isError ? <DataPlatformErrorState error={run.error} onRetry={() => void run.refetch()} /> : null}
      {waiting ? <LoadingState>正在等待 Worker 构建和保存固定输入</LoadingState> : null}
      {status === "FAILED" || status === "CANCELLED" ? <Alert variant="destructive"><AlertTitle>本次构建未完成</AlertTitle><AlertDescription>请从运行详情核对原因。修复来源或运行环境后，可明确重新提交；旧运行和旧输入保持原身份。</AlertDescription></Alert> : null}
      {result.dataset_id ? <>
        <p className="break-all font-mono text-xs">Dataset：{result.dataset_id}</p>
        <p className="text-sm">输入范围：{data?.start} 至 {data?.end} · {data?.symbols.join("、")} · 历史模式：{data?.history_mode}</p>
        <Alert>
          <AlertTitle>因子评估使用条件</AlertTitle>
          <AlertDescription>
            <p>在因子详情选择此配置。固定评估需要二证券显式股票池、所选因子及相应周期的复权远期收益标签。执行会核对数据就绪状态和标签成熟度。</p>
            <Button asChild variant="link" size="sm" className="h-auto px-0"><Link href="/quant/factors">前往因子目录</Link></Button>
          </AlertDescription>
        </Alert>
        {rows.length ? <details><summary className="cursor-pointer text-sm">查看固定样本预览（{rows.length} 行）</summary><Table className="min-w-[48rem]"><TableHeader><TableRow>{columns.map((column) => <TableHead key={column}>{column}</TableHead>)}</TableRow></TableHeader><TableBody>{rows.map((row, index) => <TableRow key={index}>{columns.map((column) => <TableCell key={column} className="max-w-64 break-words text-xs">{row[column] == null ? "缺失" : typeof row[column] === "object" ? JSON.stringify(row[column]) : String(row[column])}</TableCell>)}</TableRow>)}</TableBody></Table></details> : null}
      </> : canBuild ? <Button className="w-fit" disabled={waiting || result.dataset_status !== "ready_to_build"} onClick={() => build.mutate()}>{waiting ? "正在构建…" : "构建并保存 Dataset"}</Button> : <p className="text-sm text-muted-foreground">当前角色可回读本人输入，构建需研究员、操作员或管理员权限。</p>}
      {runId ? <Button variant="link" className="w-fit" asChild><Link href={`/tasks/runs?runId=${encodeURIComponent(runId)}#run-detail`}>查看 Dataset 构建运行</Link></Button> : null}
    </CardContent>
  </Card>;
}
