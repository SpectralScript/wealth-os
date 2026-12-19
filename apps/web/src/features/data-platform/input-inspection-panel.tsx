"use client";

import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { PagedItems } from "@/components/ui/paged-items";
import { WorkspaceGroup } from "@/components/layout/page-layout";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useState } from "react";

import { FactGrid } from "@/components/ui/fact-grid";
import { InlineGroup } from "@/components/layout/inline-group";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardHeading, CardTitle } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import { DataPlatformErrorState } from "@/features/data-platform/data-platform-presenters";
import { InputLineage } from "@/features/data-platform/input-lineage";
import { ApiClientError } from "@/lib/api/core";
import type { DataPlatformClient } from "@/lib/api/data-platform";

const dependencyStatus = { bound: "数据集已使用该版本", frozen_not_built: "已锁定版本，尚未创建数据集", selected_source_only: "已选数据来源，尚未生成数据集", not_bound: "尚未指定数据版本" };
const runStatus: Record<string, string> = { QUEUED: "排队中", RUNNING: "执行中", SUCCEEDED: "已成功", FAILED: "已失败", CANCELLED: "已取消" };

export function InputInspectionPanel({ client, configurationId, cacheScope, onPrepare, onFreeze, onSelect }: {
  client: DataPlatformClient; configurationId: string; cacheScope: string;
  onPrepare: () => void; onFreeze: () => void; onSelect: (id: string) => void;
}) {
  const queryClient = useQueryClient();
  const [cursor, setCursor, cursorPath] = useCursorPager<string | null>(null);
  const [runCursor, setRunCursor, runCursorPath] = useCursorPager<string | null>(null);
  const [runId, setRunId] = useState("");
  const inspection = useQuery({
    queryKey: ["input-inspection", cacheScope, configurationId, cursor, runCursor],
    queryFn: ({ signal }) => client.inspectInputConfiguration(configurationId, cursor, signal, runCursor),
    staleTime: 0, retry: false,
  });
  const check = useMutation({ mutationFn: () => client.checkInputReadiness(configurationId, crypto.randomUUID()),
    onSuccess: (value) => { setRunId(value.run_id); void inspection.refetch(); }, retry: false });
  const run = useQuery({
    queryKey: ["input-readiness-run", cacheScope, runId],
    queryFn: ({ signal }) => client.getInputDatasetRun(runId, signal), enabled: Boolean(runId), retry: false,
    refetchInterval: (query) => query.state.error || ["SUCCEEDED", "FAILED", "CANCELLED"].includes(query.state.data?.run.status ?? "") ? false : 1500,
  });
  const status = run.data?.run.status;
  useEffect(() => {
    if (status && ["SUCCEEDED", "FAILED", "CANCELLED"].includes(status)) {
      void queryClient.invalidateQueries({ queryKey: ["input-inspection", cacheScope, configurationId] });
    }
  }, [status, queryClient, cacheScope, configurationId]);
  const retry = () => { check.reset(); void inspection.refetch(); };
  if (inspection.isFetching || inspection.isPending) return <section id="input-inspection" aria-label="输入检查"><LoadingState>正在重新授权并核对固定内容与来源链</LoadingState></section>;
  if (inspection.isError) {
    const archiveUnavailable = inspection.error instanceof ApiClientError
      && inspection.error.code === "fixed_data_invalid";
    return <section id="input-inspection" className="flex min-w-0 flex-col items-start gap-3" aria-label="输入检查">
      <DataPlatformErrorState error={inspection.error} onRetry={archiveUnavailable ? undefined : retry} />
      <p className="text-sm text-muted-foreground">本次检查未通过，不能沿用缓存结论。请恢复受管归档、来源授权或源码环境后重新核对。</p>
      {archiveUnavailable ? <Button variant="outline" onClick={retry}>恢复后重新检查</Button> : null}
    </section>;
  }
  const result = inspection.data;
  const dataset = result.dataset;
  const quality = result.readiness;
  const ready = quality.ready === true;
  const policy = dataset?.policy.policy as Record<string, unknown> | undefined;
  const waiting = check.isPending || Boolean(runId && (!run.data || ["QUEUED", "RUNNING"].includes(run.data.run.status)) && !run.isError);
  const labelColumns = Object.keys(dataset?.label_samples[0] ?? {}).slice(0, 16);
  return <WorkspaceGroup id="input-inspection" aria-label="输入检查" aria-live="polite">
    <Card>
      <CardHeader><InlineGroup><CardTitle>数据质量检查</CardTitle><Badge variant={ready ? "secondary" : "destructive"}>{ready ? "输入数据已通过检查" : "暂不能运行"}</Badge><Badge variant="outline">{quality.status === "evaluated" ? "已完成质量评估" : "质量未评估"}</Badge></InlineGroup><CardDescription>{quality.reason}</CardDescription></CardHeader>
      <CardContent layout="stack">
        <FactGrid columns={3} className="gap-3 text-sm"><div><dt className="text-muted-foreground">研究就绪</dt><dd>{ready ? "所选股票池与特征已就绪" : quality.ready === false ? "未通过公共策略" : "未评估"}</dd></div><div><dt className="text-muted-foreground">特征覆盖率</dt><dd>{quality.status === "evaluated" ? "见逐年逐特征检查，不合并" : "未评估"}</dd></div><div><dt className="text-muted-foreground">缺失样本数</dt><dd>{quality.status === "evaluated" ? "缺失与尚不可知分别展示" : "未评估"}</dd></div></FactGrid>
        {policy ? <FactGrid columns={3} className="gap-3 text-sm"><div><dt className="text-muted-foreground">最低覆盖率要求</dt><dd>{String(Number(policy.minimum_coverage) * 100)}%</dd></div><div><dt className="text-muted-foreground">每年最低合格样本</dt><dd>{String(policy.minimum_eligible_samples_per_year)}</dd></div><div><dt className="text-muted-foreground">完整历史要求</dt><dd>{policy.require_complete_history ? "要求" : "允许使用当前修订数据，保留提示"}</dd></div></FactGrid> : null}
        {quality.policy_hash ? <p className="break-all font-mono text-xs">冻结策略：{quality.policy_hash}</p> : null}
        {quality.checks?.length ? <div className="overflow-x-auto"><PagedItems items={quality.checks} label="逐年质量检查">{(visible) => (
          <Table className="min-w-[42rem]"><TableColumns columns={["年份 / 特征", "应有", "可用", "缺失", "尚不可知", "重复", "覆盖率"]} /><TableBody>{visible.map((item) => <TableRow key={`${item.year}:${item.feature}`}><TableCell className="break-words text-xs">{item.year} · {item.feature}</TableCell><TableCell>{item.expected}</TableCell><TableCell>{item.available}</TableCell><TableCell>{item.missing}</TableCell><TableCell>{item.not_known}</TableCell><TableCell>{item.duplicate}</TableCell><TableCell>{(item.coverage * 100).toFixed(2)}%</TableCell></TableRow>)}</TableBody></Table>
        )}</PagedItems></div> : null}
        {quality.blockers?.length ? <Alert variant="destructive"><AlertTitle>公共质量阻断</AlertTitle><AlertDescription><ul className="flex list-disc flex-col gap-2 pl-4">{quality.blockers.map((message) => <li className="break-words" key={message}>{message}</li>)}</ul></AlertDescription></Alert> : null}
        {quality.warnings?.length ? <Alert><AlertTitle>历史与质量警告</AlertTitle><AlertDescription><ul className="flex list-disc flex-col gap-2 pl-4">{quality.warnings.map((message) => <li className="break-words" key={message}>{message}</li>)}</ul></AlertDescription></Alert> : null}
        {Object.keys(quality.exclusion_counts ?? {}).length ? <p className="break-words text-sm">公共排除原因：{Object.entries(quality.exclusion_counts ?? {}).map(([name, count]) => `${name}：${count}`).join("；")}</p> : null}
        <p className="text-sm">{result.history_notice}</p>
        <Alert><AlertTitle>{dataset ? "数据集组成项已通过校验" : "已读取指定版本，仍需检查使用条件"}</AlertTitle><AlertDescription>{dataset ? "已校验并读取指定版本的组成项，来源依据为数据清单。上游文件内容、标签成熟度、全市场覆盖和历史时点适用性均需另行验证。" : `已校验当前版本的 ${result.source.verified_rows} 条记录和来源信息。上游文件、交易日历和样本覆盖情况需另行核对。做历史研究时，请以当时可获取数据的时间为准。`}</AlertDescription></Alert>
        <details><summary className="cursor-pointer text-sm">查看所选定义的输入绑定</summary><div className="mt-3 overflow-x-auto"><PagedItems items={result.dependencies} label="输入绑定">{(visible) => (
          <Table className="min-w-[36rem]"><TableColumns columns={["所选定义", "公共依赖", "固定输入绑定"]} /><TableBody>{visible.map((item) => <TableRow key={`${item.kind}:${item.definition}:${item.asset}`}><TableCell className="break-all text-xs">{item.definition}</TableCell><TableCell className="break-all text-xs">{item.asset}</TableCell><TableCell>{dependencyStatus[item.status]}{item.version_id ? <p className="max-w-72 break-all font-mono text-xs">{item.version_id}</p> : null}</TableCell></TableRow>)}</TableBody></Table>
        )}</PagedItems></div></details>
        {dataset ? <details><summary className="cursor-pointer text-sm">查看数据集组成和标签示例</summary><p className="mt-3 break-all font-mono text-xs">数据集：{dataset.dataset_id}<br />来源快照：{dataset.snapshot_id}</p><ul className="my-3 list-disc pl-4 text-sm">{dataset.components.map((part) => <li key={part.component}>{part.component}：{part.rows} 行</li>)}</ul><p className="text-sm">下方展示标签的原始值和状态。本次输入检查未将标签纳入检查范围。</p>{dataset.label_samples.length ? <div className="mt-3 overflow-x-auto"><PagedItems items={dataset.label_samples} label="标签示例">{(visible) => (
          <Table className="min-w-[42rem]"><TableColumns columns={labelColumns} /><TableBody>{visible.map((row, i) => <TableRow key={i}>{labelColumns.map((column) => <TableCell key={column} className="break-words text-xs">{row[column] == null ? "缺失" : String(row[column])}</TableCell>)}</TableRow>)}</TableBody></Table>
        )}</PagedItems></div> : null}</details> : null}
      </CardContent>
      <CardFooter className="flex flex-wrap gap-3">
        {result.recovery.can_check ? <Button disabled={waiting} onClick={() => check.mutate()}>{waiting ? "正在验证固定输入…" : "验证固定输入"}</Button> : null}
        <p className="text-sm text-muted-foreground">输入检查由后台完成，只保存检查结果。模型训练和策略运行需另行发起。</p>
        {check.isError ? <DataPlatformErrorState error={check.error} /> : null}
        {run.isError ? <DataPlatformErrorState error={run.error} onRetry={() => void run.refetch()} /> : null}
        {runId ? <Button variant="outline" size="sm" asChild><Link href={`/tasks/runs?runId=${encodeURIComponent(runId)}#run-detail`}>查看输入验证运行{run.data ? ` · ${runStatus[run.data.run.status] ?? run.data.run.status}` : ""}</Link></Button> : null}
      </CardFooter>
    </Card>
    <Card>
      <CardHeading title="数据来源与版本"
        description={<>{dataset ? `该数据集包含 ${dataset.versions.length} 个版本、${dataset.sources.length} 条采集记录；这些记录对应实际使用的标准数据版本。` : `共 ${result.source.versions.length} 个版本、${result.source.sources.length} 条采集记录。这里只展示当前有权查看的来源。`}查看上游数据仍需相应权限。</>} />
      <CardContent><InputLineage versions={dataset?.versions ?? result.source.versions} sources={dataset?.sources ?? result.source.sources} /><p className="mt-3 break-all font-mono text-xs">来源验真查询：{result.source.verification_query_hash}</p></CardContent>
    </Card>
    <Card>
      <CardHeading title="相关配置与运行"
        description={<>你有 {result.impact.total_configurations} 份相关配置和 {result.impact.total_runs ?? 0} 条使用过该数据的运行。这里只统计所选授权范围内的版本或输入。</>} />
      <CardContent layout="stack">
        <p className="text-sm">{result.impact.reason}</p>
        <div className="overflow-x-auto"><PagedItems items={result.impact.configurations} label="受影响配置">{(visible) => (
          <Table className="min-w-[28rem]"><TableColumns columns={["本人配置", "配置校验值"]} /><TableBody>{visible.map((item) => <TableRow key={item.id}><TableCell><Button variant="outline" size="sm" disabled={item.id === configurationId} onClick={() => onSelect(item.id)}>{item.name}</Button></TableCell><TableCell className="max-w-56 break-all font-mono text-xs">{item.configuration_hash}</TableCell></TableRow>)}</TableBody></Table>
        )}</PagedItems></div>
        <Pager label="影响配置" path={cursorPath} next={result.impact.next_cursor} disabled={inspection.isFetching}
          previousLabel="上一组影响配置" nextLabel="下一组影响配置" onChange={setCursor} />
        {(result.impact.runs?.length ?? 0) > 0 ? <div className="overflow-x-auto"><Table className="min-w-[36rem]"><TableColumns columns={["使用该数据的运行", "状态", "固定输入"]} /><TableBody>{result.impact.runs?.map((item) => <TableRow key={item.run_id}><TableCell><Button variant="outline" size="sm" asChild><Link href={`/tasks/runs?runId=${encodeURIComponent(item.run_id)}#run-detail`}>{item.operation === "dataset.check" ? "输入数据检查" : "创建数据集"} · {item.run_id.slice(0, 8)}</Link></Button></TableCell><TableCell>{runStatus[item.status] ?? item.status}</TableCell><TableCell className="max-w-64 break-all font-mono text-xs">{item.dataset_id ?? "本次尚未保存数据集"}</TableCell></TableRow>)}</TableBody></Table></div> : <p className="text-sm text-muted-foreground">暂无使用过该数据的运行。</p>}
        <Pager label="消费运行" path={runCursorPath} next={result.impact.runs_next_cursor} disabled={inspection.isFetching}
          previousLabel="上一页运行" nextLabel="下一页运行" onChange={setRunCursor} />
        {result.impact.producer_run ? <Button variant="outline" size="sm" className="w-fit" asChild><Link href={`/tasks/runs?runId=${encodeURIComponent(result.impact.producer_run.run_id)}#run-detail`}>查看本人来源准备运行</Link></Button> : <p className="text-sm text-muted-foreground">没有可展示的本人来源准备运行；共享来源不会共享运行详情。</p>}
        <p className="text-sm">{result.recovery.notice}</p>
      </CardContent>
      <CardFooter className="flex-wrap gap-2">{result.recovery.can_prepare ? <Button onClick={onPrepare}>准备新来源版本</Button> : null}{result.recovery.can_freeze ? <Button variant="outline" onClick={onFreeze}>另冻新输入配置</Button> : null}<Button variant="ghost" onClick={retry}>重新检查输入</Button></CardFooter>
    </Card>
  </WorkspaceGroup>;
}
