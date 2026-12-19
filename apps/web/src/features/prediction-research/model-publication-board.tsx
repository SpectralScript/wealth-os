"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import {
  fetchModelPublications, INDUSTRY_STOCK_RANKING_PATH, STOCK_RANKING_PATH,
  STOCK_RETURN_FORECAST_PATH, STOCK_RISK_FORECAST_PATH, type ModelPublication, type PredictionTask,
} from "@/lib/api/prediction-research";

const reportLinks: Record<string, string> = {
  M01: "#market-return-forecast",
  M02: "#market-direction-forecast",
  M03: "#market-risk-forecast",
  G01: "#industry-forecast",
  G02: "#industry-ranking",
  S01: STOCK_RANKING_PATH,
  S02: INDUSTRY_STOCK_RANKING_PATH,
  S03: STOCK_RETURN_FORECAST_PATH,
  R01: STOCK_RISK_FORECAST_PATH,
};

export function ModelReportLink({ code, name }: Pick<PredictionTask, "code" | "name">) {
  const href = reportLinks[code];
  if (!href) return null;
  const label = `查看 ${name} 评估`;
  return <Button variant="outline" size="sm" asChild>
    {href.startsWith("#")
      ? <a href={href} aria-label={label}>查看评估</a>
      : <Link href={href} aria-label={label}>查看评估</Link>}
  </Button>;
}

export function ModelPublicationBoard({ token, owner, tasks }: {
  token: string;
  owner: string;
  tasks: PredictionTask[];
}) {
  const query = useQuery({
    queryKey: ["model-publications", owner],
    queryFn: ({ signal }) => fetchModelPublications(token, signal),
    retry: false,
  });
  const byTask = new Map<string, ModelPublication[]>();
  for (const item of query.data ?? []) {
    const items = byTask.get(item.task) ?? [];
    items.push(item);
    byTask.set(item.task, items);
  }
  const rows = tasks.filter((task) => reportLinks[task.code]).map((task) => {
    const published = byTask.get(task.code) ?? [];
    return {
      code: task.code, name: task.name, published,
      horizons: [...new Set(published.map((item) => item.horizon))].sort((a, b) => a - b),
    };
  });

  return <Card id="model-publications">
    <CardHeader layout="toolbar">
      <CardTitle asChild><h2>已发布模型与评估</h2></CardTitle>
      <Button variant="outline" size="sm" onClick={() => void query.refetch()} disabled={query.isFetching}>刷新目录</Button>
    </CardHeader>
    <CardContent layout="grid" spacing="compact">
      {query.isPending ? <LoadingState>正在读取模型发布记录</LoadingState>
        : query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
          : rows.length ? <WorkspaceBoardTable label="模型版本概览" rows={rows} rowKey={(row) => row.code} columns={[
            { id: "task", label: "模型任务", render: (row) => `${row.code} · ${row.name}` },
            { id: "date", label: "最近结果截至", render: (row) => row.published[0]?.sample_date ?? "待发布" },
            { id: "version", label: "最新报告版本", render: (row) => row.published[0]
              ? <span title={row.published[0].id}>{row.published[0].id.slice(7, 17)}</span> : "—" },
            { id: "periods", label: "已发布周期（交易日）", render: (row) => row.horizons.join("、") || "—" },
            { id: "versions", label: "发布记录", numeric: true, render: (row) => row.published.length || "—" },
            { id: "report", label: "报告", render: (row) => (
              <ModelReportLink code={row.code} name={row.name} />
            ) },
          ]} /> : <EmptyState title="暂无已发布模型">研究完成后的版本和评估会显示在这里。</EmptyState>}
    </CardContent>
  </Card>;
}
