"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { InlineGroup } from "@/components/layout/inline-group";
import { CardGrid } from "@/components/layout/page-layout";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { coreRunLabels, failureMessage, RunPhase } from "@/features/program-runs/run-presenters";
import { fetchHealth } from "@/lib/api/platform";
import { fetchRuns } from "@/lib/api/program-runs";
import { formatChinaDateTime } from "@/lib/time";
import type { HealthStatus } from "@/types/health";
import type { RunSummary } from "@/types/program-run";

const healthTones: Record<HealthStatus, StatusTone> = {
  OK: "ok", DEGRADED: "degraded", FAILED: "failed",
};
type Access = { token: string; owner: string };
type ResultOperation = "factor.evaluate" | "strategy.run" | "backtest.fixed";

function RunLink({ run, label }: { run: RunSummary; label: string }) {
  const params = new URLSearchParams({ runId: run.run_id });
  if (run.operation === "factor.evaluate" || run.operation === "strategy.run" || run.operation === "backtest.fixed") {
    params.set("operation", run.operation);
  }
  return <Button variant="outline" size="sm" asChild>
    <Link href={`/tasks/runs?${params}#run-detail`}>{label}</Link>
  </Button>;
}

export function RunWorkbench() {
  const { status, accessToken, user } = useSession();
  if (status === "loading") return <LoadingState>正在恢复登录状态</LoadingState>;
  if (!accessToken || !user) return <LoginRequiredState>登录后查阅本人运行和结果。</LoginRequiredState>;
  const scope = JSON.stringify([user.id, [...user.roles].sort()]);
  return <Workbench key={scope} token={accessToken} owner={scope} />;
}

function Workbench(access: Access) {
  const { token, owner } = access;
  const recent = useQuery({
    queryKey: ["run-workbench", owner, "recent"],
    queryFn: ({ signal }) => fetchRuns(token, "all", undefined, signal),
    retry: false,
  });
  const runs = recent.isSuccess ? recent.data.items.filter((run) => Object.hasOwn(coreRunLabels, run.operation)) : [];
  const running = runs.filter((run) => run.status === "RUNNING");
  const queued = runs.filter((run) => run.status === "QUEUED");
  const failures = runs.filter((run) => run.status === "FAILED").slice(0, 3);
  return <>
    <CardGrid aria-label="运行状态与异常" layout="summary">
      <HealthCard running={running.length} queued={queued.length} sampled={recent.isSuccess} />
      <Card className="min-w-0">
        <CardHeading level={2} title="近期失败运行"
          description="从本人最近 20 条运行中查看核心流程的失败记录。" />
        <CardContent className="flex min-w-0 flex-col items-start gap-3">
          {recent.isPending ? <LoadingState>正在读取本人运行</LoadingState> : null}
          {recent.isError ? <ApiErrorAlert error={recent.error} onRetry={() => void recent.refetch()} /> : null}
          {recent.isSuccess && !failures.length ? <EmptyState title="近期没有失败任务">可从运行控制台查找更早的记录。</EmptyState> : null}
          {failures.length > 0 ? <ul className="flex w-full min-w-0 flex-col gap-3">
            {failures.map((run) => <li key={run.run_id} className="flex flex-wrap items-center justify-between gap-3 border-b pb-3 last:border-b-0">
              <div className="min-w-0">
                <p className="text-sm font-medium">{coreRunLabels[run.operation]} · {run.run_id.slice(0, 8)}</p>
                <p className="text-sm text-muted-foreground">
                  {failureMessage(run.failure_code) ?? formatChinaDateTime(run.updated_at)}
                </p>
              </div>
              <RunLink run={run} label="查看失败详情" />
            </li>)}
          </ul> : null}
          <Button asChild variant="outline" size="sm"><Link href="/tasks/attention">查看全部失败与计划异常</Link></Button>
        </CardContent>
      </Card>
    </CardGrid>
    <CardGrid aria-label="研究结果" layout="pair">
      <Card className="min-w-0">
        <CardHeading level={2} title="因子结果" />
        <CardContent>
          <ResultSummary {...access} operation="factor.evaluate" />
        </CardContent>
      </Card>
      <Card className="min-w-0">
        <CardHeading level={2} title="策略结果" />
        <CardContent layout="stack">
          <ResultSummary {...access} operation="strategy.run" />
          <ResultSummary {...access} operation="backtest.fixed" />
        </CardContent>
      </Card>
    </CardGrid>
  </>;
}

function HealthCard({ running, queued, sampled }: { running: number; queued: number; sampled: boolean }) {
  const query = useQuery({
    queryKey: ["platform-health"],
    queryFn: ({ signal }) => fetchHealth(signal),
    retry: false,
  });
  return <Card id="runtime-health" className="min-w-0 scroll-mt-24">
    <CardHeading level={2} title="运行健康" />
    <CardContent className="flex min-w-0 flex-col items-start gap-3">
      {query.isPending ? <LoadingState>正在检查运行健康</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {query.isSuccess ? <>
        <InlineGroup>
          <StatusPill tone={healthTones[query.data.status]}>{query.data.status_text}</StatusPill>
          <span className="text-xs text-muted-foreground">检查于 {formatChinaDateTime(query.data.checked_at)}</span>
        </InlineGroup>
        {query.data.components.filter((item) => item.status !== "OK").map((item) => (
          <p key={item.name} className="break-words text-sm text-muted-foreground">{item.display_name} · {item.status_text}</p>
        ))}
      </> : null}
      {sampled ? <span className="text-sm">最近 20 条运行中 · 排队 {queued} · 运行与重试 {running}</span> : null}
    </CardContent>
  </Card>;
}

function ResultSummary({ token, owner, operation }: Access & { operation: ResultOperation }) {
  const query = useQuery({
    queryKey: ["run-workbench", owner, operation],
    queryFn: ({ signal }) => fetchRuns(token, "SUCCEEDED", undefined, signal, operation, true),
    retry: false,
  });
  const run = query.isSuccess ? query.data.items[0] : undefined;
  const label = coreRunLabels[operation];
  const title = run?.factor_evaluation
    ? `${run.factor_evaluation.factor} · ${run.factor_evaluation.horizon} 日`
    : run?.fixed_strategy ? `${run.fixed_strategy.name} · ${run.fixed_strategy.version}` : label;
  return <section aria-label={label} className="flex min-w-0 flex-col items-start gap-2">
    {query.isPending ? <LoadingState>正在读取{label}</LoadingState> : null}
    {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
    {query.isSuccess && !run ? <EmptyState title={`近期暂无可查看的${label}结果`}>
      结果将在运行成功并保存后显示。
    </EmptyState> : null}
    {run ? <>
      <InlineGroup>
        <p className="break-all text-sm font-medium">{title}</p>
        <RunPhase phase={run.phase} />
      </InlineGroup>
      <p className="text-xs text-muted-foreground">{formatChinaDateTime(run.finished_at)} · {run.run_id.slice(0, 8)}</p>
      <RunLink run={run} label={`查看${label}结果`} />
    </> : null}
    {!run ? <Button asChild variant="outline" size="sm">
      <Link href={operation === "factor.evaluate" ? "/quant/factors" : operation === "strategy.run" ? "/quant/strategies" : "/tasks/runs?operation=backtest.fixed"}>
        {operation === "factor.evaluate" ? "前往因子目录" : operation === "strategy.run" ? "前往策略目录" : "浏览回测运行"}
      </Link>
    </Button> : null}
  </section>;
}
