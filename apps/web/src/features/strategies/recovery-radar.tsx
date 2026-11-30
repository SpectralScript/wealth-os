"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { recoveryPhaseLabel } from "@/features/research/recovery-labels";
import { fetchRecoveryRadar } from "@/lib/api/research-projects";

import { strategyLabel } from "./strategy-board-config";
import type { BoardAccess } from "./strategy-board-watch";

const status = { cash: "现金观察", observe: "条件观察", research: "研究候选", source_unavailable: "来源当前不可用" };
const ratio = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2, signDisplay: "exceptZero" });
const decimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });

export function RecoveryRadar({ access, scope }: { access: BoardAccess; scope: "D1" | "D2" }) {
  const query = useQuery({
    queryKey: ["market-recovery-radar", access.owner, scope],
    queryFn: ({ signal }) => fetchRecoveryRadar(access.token, scope, signal),
    retry: false,
  });
  const rows = query.data?.items ?? [];
  return <Card>
    <CardHeader><CardTitle asChild><h2>{scope === "D1" ? "按指数保存的研究快照" : "超跌修复雷达"}</h2></CardTitle>
      <CardDescription>各指数显示其最近一次已保存的研究快照，观察日期可能不同。</CardDescription>
    </CardHeader>
    <CardContent>
      {query.isPending ? <LoadingState>正在读取研究快照</LoadingState>
        : query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
        : rows.length ? <>
          <Table aria-label={`${strategyLabel(scope)} · 修复雷达`}>
            <TableHeader><TableRow>{["指数与观察日", "阶段", "60 日回撤", "五日广度变化", ...(scope === "D2" ? ["确认时三日残差"] : []), "剩余空间 / 风险"].map((label) =>
              <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
            <TableBody>{rows.map(({ project_id, version_id, review }) => <TableRow key={version_id}>
              <TableCell><Link className="font-medium underline underline-offset-4" href={`/research/projects/${project_id}?hypothesis=${version_id}#hypotheses`}>{review.name}</Link>
                <span className="block text-muted-foreground">{review.index} · {review.observed_on}</span></TableCell>
              <TableCell><Badge variant={review.state === "source_unavailable" ? "destructive" : "outline"}>
                {review.phase && review.state !== "source_unavailable" ? recoveryPhaseLabel(review.phase) : status[review.state]}
              </Badge></TableCell>
              <TableCell className="tabular-nums">{review.signed_drawdown60 == null ? "—" : ratio.format(review.signed_drawdown60)}</TableCell>
              <TableCell className="tabular-nums">{review.breadth_change5 == null ? "—" : `${number.format(review.breadth_change5 * 100)} 个百分点`}</TableCell>
              {scope === "D2" ? <TableCell className="tabular-nums">{review.residual3 == null ? "—" : ratio.format(review.residual3)}</TableCell> : null}
              <TableCell className="tabular-nums">{review.reward_risk == null ? "—" : decimal.format(review.reward_risk)}</TableCell>
            </TableRow>)}</TableBody>
          </Table>
          {query.data?.truncated ? <p className="text-sm text-muted-foreground">显示最近 100 份有效假设覆盖的指数。</p> : null}
        </> : <EmptyState title="暂无已保存的修复研究快照">从下方的跟踪标的发起研究，记录当时可获取的资料。</EmptyState>}
    </CardContent>
  </Card>;
}
