"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { boards, sentimentArms, sentimentModules } from "@/features/research/sentiment-plan-fields";
import { sentimentCycleLabel, phases } from "@/features/research/sentiment-results";
import { strategyDisplayCode } from "@/features/strategies/strategy-display";
import { fetchSentimentBoard } from "@/lib/api/research-projects";

import type { BoardAccess } from "./strategy-board-watch";

const states = { cash: "现金观察", observe: "条件观察", research: "收盘候选", source_unavailable: "来源不可用" };
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });

export function SentimentBoardResearch({ access, scope }: { access: BoardAccess; scope: "F1" | "F2" }) {
  const query = useQuery({
    queryKey: ["sentiment-board", access.owner, scope],
    queryFn: ({ signal }) => fetchSentimentBoard(access.token, scope, signal),
    retry: false,
  });
  const rows = query.data?.items ?? [];
  const codes = sentimentArms[scope];
  return <Card>
    <CardHeader>
      <CardTitle asChild><h2>短线研究截面</h2></CardTitle>
      <CardDescription>查看本策略下已保存的历史情绪、候选标的和事件证据，并进入项目核对盘中确认和分钟行情。</CardDescription>
    </CardHeader>
    <CardContent className="flex min-w-0 flex-col gap-3">
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted-foreground">
        {codes.map((code) => <li key={code}>{strategyDisplayCode(code)} · {sentimentModules[code]}</li>)}
      </ul>
      {query.isPending ? <LoadingState>正在读取冻结的短线研究</LoadingState>
        : query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
        : rows.length ? <>
          <Table aria-label={`${strategyDisplayCode(scope)} · 短线冻结截面`}>
            <TableHeader><TableRow>{["研究与分组", "情绪状态 / SES", "有效覆盖", ...codes,
              ...(scope === "F2" ? ["符合强度门槛的事件"] : []), "研究状态"].map((label) => <TableHead key={label}>{label}</TableHead>)}</TableRow></TableHeader>
            <TableBody>{rows.map(({ project_id, version_id, title, review }) => <TableRow key={version_id}>
              <TableCell><Link className="font-medium underline underline-offset-4"
                href={`/research/projects/${project_id}?hypothesis=${version_id}#hypotheses`}>{title}</Link>
                <span className="block text-muted-foreground">{review.formed_on}{review.segment ?
                  ` · ${boards[review.segment.board]} ${review.segment.band}% · ${review.segment.rule_period}` : ""}</span>
              </TableCell>
              <TableCell>{review.cycle_state ? sentimentCycleLabel(review.cycle_state) : review.phase ? phases[review.phase] : "待齐"} / {review.cycle_score?.toFixed(1) ?? "—"}</TableCell>
              <TableCell>{review.coverage == null ? "—" : percent.format(review.coverage)}</TableCell>
              {codes.map((code) => <TableCell key={code}>{review.module_counts?.[code] ?? "—"}</TableCell>)}
              {scope === "F2" ? <TableCell>{review.verified_events ?? "—"}</TableCell> : null}
              <TableCell><Badge variant={review.state === "source_unavailable" ? "destructive" : "outline"}>{states[review.state]}</Badge></TableCell>
            </TableRow>)}</TableBody>
          </Table>
          {query.data?.truncated ? <p className="text-sm text-muted-foreground">展示最近 24 份有效研究。</p> : null}
        </> : <EmptyState title="暂无已冻结的短线截面">从跟踪标的发起研究，再登记行情分组、题材证据和规则版本。</EmptyState>}
    </CardContent>
  </Card>;
}
