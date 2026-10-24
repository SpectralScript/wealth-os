"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { DataPlatformErrorState } from "@/features/data-platform/data-platform-presenters";
import type { DataPlatformClient } from "@/lib/api/data-platform";

export function InputInspectionPanel({ client, configurationId, cacheScope, onPrepare, onFreeze, onSelect }: {
  client: DataPlatformClient; configurationId: string; cacheScope: string;
  onPrepare: () => void; onFreeze: () => void; onSelect: (id: string) => void;
}) {
  const [cursors, setCursors] = useState<(string | null)[]>([null]);
  const inspection = useQuery({
    queryKey: ["input-inspection", cacheScope, configurationId, cursors.at(-1)],
    queryFn: ({ signal }) => client.inspectInputConfiguration(configurationId, cursors.at(-1), signal),
    staleTime: 0, retry: false,
  });
  const retry = () => { void inspection.refetch(); };
  if (inspection.isFetching || inspection.isPending) return <section id="input-inspection" aria-label="输入检查"><LoadingState>正在重新授权并核对固定内容与来源链</LoadingState></section>;
  if (inspection.isError) return <section id="input-inspection" aria-label="输入检查"><DataPlatformErrorState error={inspection.error} onRetry={retry} /><p className="mt-3 text-sm text-muted-foreground">本次检查未通过，不能沿用缓存结论。请恢复受管归档、来源授权或源码环境后重新核对。</p></section>;
  const result = inspection.data;
  const source = result.source;
  return <section id="input-inspection" className="flex min-w-0 flex-col gap-4" aria-label="输入检查" aria-live="polite">
    <Card>
      <CardHeader><div className="flex flex-wrap items-center gap-2"><CardTitle>就绪与质量</CardTitle><Badge variant="destructive">执行受阻</Badge><Badge variant="outline">质量未评估</Badge></div><CardDescription>{result.readiness.reason}</CardDescription></CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-4">
        <dl className="grid gap-3 text-sm sm:grid-cols-3"><div><dt className="text-muted-foreground">研究就绪</dt><dd>未评估</dd></div><div><dt className="text-muted-foreground">特征覆盖率</dt><dd>未评估</dd></div><div><dt className="text-muted-foreground">缺失样本数</dt><dd>未评估</dd></div></dl>
        <p className="text-sm">{result.history_notice}</p>
        <Alert><AlertTitle>固定内容已回读，质量门禁仍保留</AlertTitle><AlertDescription>公共查询已校验根版本的 {source.verified_rows} 条物理记录与血缘元信息；未检查上游正文，也未证明完整交易日历、样本覆盖或 PIT 可用性。采集时间不等于历史可知时间。</AlertDescription></Alert>
        <p className="break-all font-mono text-xs">验真查询：{source.verification_query_hash}</p>
        <details><summary className="cursor-pointer text-sm">查看所选定义的输入绑定</summary><div className="mt-3 overflow-x-auto"><Table><TableHeader><TableRow><TableHead>所选定义</TableHead><TableHead>公共依赖</TableHead><TableHead>固定输入绑定</TableHead></TableRow></TableHeader><TableBody>{result.dependencies.map((item) => <TableRow key={`${item.kind}:${item.definition}:${item.asset}`}><TableCell className="break-all text-xs">{item.definition}</TableCell><TableCell className="break-all text-xs">{item.asset}</TableCell><TableCell>{item.status === "selected_source_only" ? "已选来源；Dataset 尚未消费" : "未绑定精确版本"}</TableCell></TableRow>)}</TableBody></Table></div></details>
      </CardContent>
    </Card>
    <Card>
      <CardHeader><CardTitle>固定来源血缘</CardTitle><CardDescription>公共 API 解析的 {source.versions.length} 个版本、{source.sources.length} 条采集记录。范围限当前授权引用的受管目录，技术身份不自动授予上游数据读取权。</CardDescription></CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-4">
        {source.versions.map((version) => <details key={version.version_id} className="min-w-0 text-sm"><summary className="cursor-pointer break-words">{version.data_name} · {version.kind} · {version.version_id === source.version_id ? "所选根版本" : "上游版本"}</summary><dl className="mt-3 flex min-w-0 flex-col gap-2 break-all text-xs"><dt className="text-muted-foreground">版本身份</dt><dd className="font-mono">{version.version_id}</dd><dt className="text-muted-foreground">规格历史声明</dt><dd>{version.declared_history_mode}</dd><dt className="text-muted-foreground">配方身份</dt><dd className="font-mono">{version.recipe_hash}</dd><dt className="text-muted-foreground">直接上游版本</dt><dd className="font-mono">{version.upstream_versions.join("、") || "无版本边"}</dd><dt className="text-muted-foreground">直接采集记录</dt><dd className="font-mono">{version.source_snapshot_ids.join("、") || "无采集边"}</dd></dl></details>)}
        {source.sources.map((item) => <details key={item.snapshot_id} className="min-w-0 text-sm"><summary className="cursor-pointer">{item.source_name} · 来源采集记录</summary><dl className="mt-3 flex flex-col gap-2 break-all text-xs"><dt className="text-muted-foreground">采集身份与原始版本</dt><dd className="font-mono">{item.snapshot_id}<br />{item.raw_version_id}</dd><dt className="text-muted-foreground">采集时刻与原始物理行</dt><dd>{item.retrieved_at} · {item.row_count} 行</dd></dl></details>)}
      </CardContent>
    </Card>
    <Card>
      <CardHeader><CardTitle>影响绑定与恢复</CardTitle><CardDescription>本引用下本人共有 {result.impact.total_configurations} 个冻结配置。此列表是宿主绑定索引，不是全局血缘或下游运行数量。</CardDescription></CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-4">
        <p className="text-sm">{result.impact.reason}</p>
        <div className="overflow-x-auto"><Table><TableHeader><TableRow><TableHead>本人配置</TableHead><TableHead>冻结身份</TableHead></TableRow></TableHeader><TableBody>{result.impact.configurations.map((item) => <TableRow key={item.id}><TableCell><Button variant="link" disabled={item.id === configurationId} onClick={() => onSelect(item.id)}>{item.name}</Button></TableCell><TableCell className="max-w-56 break-all font-mono text-xs">{item.configuration_hash}</TableCell></TableRow>)}</TableBody></Table></div>
        <div className="flex flex-wrap gap-2"><Button variant="outline" disabled={cursors.length === 1} onClick={() => setCursors(cursors.slice(0, -1))}>上一组影响配置</Button><Button variant="outline" disabled={!result.impact.next_cursor} onClick={() => setCursors([...cursors, result.impact.next_cursor])}>下一组影响配置</Button></div>
        {result.impact.producer_run ? <Button variant="link" className="w-fit" asChild><Link href={`/tasks/runs?runId=${encodeURIComponent(result.impact.producer_run.run_id)}#run-detail`}>查看本人来源准备运行</Link></Button> : <p className="text-sm text-muted-foreground">没有可展示的本人来源准备运行；共享来源不会共享运行详情。</p>}
        <p className="text-sm">{result.recovery.notice}</p>
      </CardContent>
      <CardFooter className="flex-wrap gap-2">{result.recovery.can_prepare ? <Button onClick={onPrepare}>准备新来源版本</Button> : null}{result.recovery.can_freeze ? <Button variant="outline" onClick={onFreeze}>另冻新输入配置</Button> : null}<Button variant="ghost" onClick={retry}>重新检查输入</Button></CardFooter>
    </Card>
  </section>;
}
