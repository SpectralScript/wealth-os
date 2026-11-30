"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { reversalGradeLabel, reversalNumber, reversalPhaseLabel } from "@/features/research/reversal-core-result";
import { reversalPct } from "@/features/research/reversal-result";
import { strategyLabel } from "@/features/strategies/strategy-board-config";
import { fetchReversalRadar } from "@/lib/api/research-projects";

import type { BoardAccess } from "./strategy-board-watch";

export function ReversalRadar({ access }: { access: BoardAccess }) {
  const query = useQuery({
    queryKey: ["residual-reversal-radar", access.owner],
    queryFn: ({ signal }) => fetchReversalRadar(access.token, signal),
    retry: false,
  });
  const rows = query.data?.items ?? [];
  return <Card>
    <CardHeader><CardTitle asChild><h2>残差异常排行</h2></CardTitle>
      <CardDescription>各证券显示其最新研究快照，按观察日和最近 10 日标准化残差排序。</CardDescription></CardHeader>
    <CardContent>
      {query.isPending ? <LoadingState>正在读取 {strategyLabel("E1")} 研究快照</LoadingState>
        : query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
        : rows.length ? <>
          <Table aria-label={`${strategyLabel("E1")} · 残差异常排行`} className="min-w-[36rem]">
            <TableHeader><TableRow>{["证券与观察日", "残差 Z", "修复比例", "阶段", "事前证据"].map((label) =>
              <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
            <TableBody>{rows.map((row) => <TableRow key={row.symbol}>
              <TableCell><Link className="font-medium underline underline-offset-4" href={`/research/projects/${row.project_id}?hypothesis=${row.version_id}#hypotheses`}>{row.name}</Link>
                <span className="block text-muted-foreground">{row.symbol} · {row.observed_on}</span></TableCell>
              <TableCell>{reversalNumber(row.z10)}</TableCell><TableCell>{reversalPct(row.recovery)}</TableCell>
              <TableCell><Badge variant={["source_unavailable", "blocked"].includes(row.state) ? "destructive" : "outline"}>
                {row.state === "source_unavailable" ? "来源不可用" : row.state === "blocked" ? "风险阻断" : reversalPhaseLabel(row.phase)}
              </Badge></TableCell>
              <TableCell>{reversalGradeLabel(row.event_grade)}{row.event_tag ? ` · ${row.event_tag}` : ""}</TableCell>
            </TableRow>)}</TableBody>
          </Table>
          {query.data?.truncated ? <p className="text-sm text-muted-foreground">最多展示最近 30 份有效研究覆盖的 25 只证券。</p> : null}
        </> : <EmptyState title="暂无已冻结的负残差截面">从跟踪标的发起研究并登记当时可知的量价资料。</EmptyState>}
    </CardContent>
  </Card>;
}
