"use client";

import { instrumentLink } from "@/features/market/instrument-link";
import { PagedItems } from "@/components/ui/paged-items";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { strategyLabel } from "@/features/strategies/strategy-board-config";
import { fetchEarningsRanking } from "@/lib/api/research-projects";
import { formatChinaDateTime } from "@/lib/time";

import type { BoardAccess } from "./strategy-board-watch";

const formats = { es: new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 }), sue: new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3 }) };
const labels = { es: "一致预期惊喜 ES", sue: "历史盈余惊喜 SUE" } as const;

export function EarningsBoardRanking({ access }: { access: BoardAccess }) {
  const [metric, setMetric] = useState<keyof typeof labels>("es");
  const query = useQuery({
    queryKey: ["earnings-research-ranking", access.owner],
    queryFn: ({ signal }) => fetchEarningsRanking(access.token, signal),
    retry: false,
  });
  const rows = query.data?.[metric] ?? [];
  return <Card>
    <CardHeading level={2} title="已研究的盈余事件排行"
      description={<>比较本人的 {strategyLabel("A1")} 项目中同一报告期的冻结事件，分别按盈利预期差（ES）与标准化盈余惊喜（SUE）排序。</>} />
    <CardContent>
      {query.isPending ? <LoadingState>正在核对固定事件及证据来源</LoadingState>
        : query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
        : !query.data.report_period ? <EmptyState title="暂无已冻结的首次实质披露">从跟踪标的发起研究，并记录盈余公告和财务依据。</EmptyState>
        : <Tabs value={metric} onValueChange={(value) => setMetric(value as keyof typeof labels)} className="flex flex-col gap-3">
          <p className="text-sm text-muted-foreground">报告期 {query.data.report_period} · {query.data.events} 个事件
            {query.data.excluded_unavailable ? ` · ${query.data.excluded_unavailable} 个来源不可用` : ""}
            {query.data.truncated ? " · 按最近 100 份有效假设读取" : ""}</p>
          <TabsList aria-label="盈余惊喜指标">
            <TabsTrigger value="es">{labels.es}（{query.data.es_coverage}）</TabsTrigger>
            <TabsTrigger value="sue">{labels.sue}（{query.data.sue_coverage}）</TabsTrigger>
          </TabsList>
          <TabsContent value={metric}>
            {rows.length ? <PagedItems items={rows} label="业绩排行">{(visible) => (
              <Table aria-label={labels[metric]}>
                <TableHeader><TableRow><TableHead>证券</TableHead><TableHead>{labels[metric]}</TableHead><TableHead>首次披露可知时间</TableHead></TableRow></TableHeader>
                <TableBody>{visible.map((row) => <TableRow key={row.symbol}>
                  <TableCell>{instrumentLink(row.symbol)}<Link className="block underline underline-offset-4" href={`/research/projects/${row.project_id}?hypothesis=${row.hypothesis_id}#hypotheses`}>查看研究假设</Link></TableCell>
                  <TableCell className="tabular-nums">{formats[metric].format(Number(row.value))}</TableCell>
                  <TableCell>{formatChinaDateTime(row.event_available_at)}</TableCell>
                </TableRow>)}</TableBody>
              </Table>
            )}</PagedItems> : <EmptyState title={`本期暂无可比的 ${metric.toUpperCase()} 数值`} />}
          </TabsContent>
        </Tabs>}
    </CardContent>
  </Card>;
}
