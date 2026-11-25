"use client";

import { useQueries, useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { failureMessage, RunPhase } from "@/features/program-runs/run-presenters";
import { automationNoticeTitles } from "@/features/strategies/automation-notices";
import { fetchAutomationNotices, fetchAutomationPlans } from "@/lib/api/automation-plans";
import { fetchHealth } from "@/lib/api/platform";
import { fetchRuns } from "@/lib/api/program-runs";
import { formatChinaDateTime } from "@/lib/time";
import type { HealthStatus } from "@/types/health";
import type { RunSummary } from "@/types/program-run";

const runLabels: Record<string, string> = {
  "data.prepare": "数据准备",
  "dataset.create": "Dataset 构建",
  "dataset.check": "输入就绪验证",
  "factor.evaluate": "固定因子评估",
  "strategy.run": "策略执行",
  "backtest.fixed": "固定回测",
  "risk.calculate": "风险计算",
};
const healthTones: Record<HealthStatus, StatusTone> = {
  OK: "ok", DEGRADED: "degraded", FAILED: "failed",
};
const plansHref = "/quant/strategies?automation=1#automation-plans";
const planLimit = 4;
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
  if (!accessToken || !user) return <LoginRequiredState>登录后查阅本人运行、结果和周期异常。</LoginRequiredState>;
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
  const runs = recent.isSuccess ? recent.data.items.filter((run) => Object.hasOwn(runLabels, run.operation)) : [];
  const running = runs.filter((run) => run.status === "RUNNING");
  const queued = runs.filter((run) => run.status === "QUEUED");
  const failures = runs.filter((run) => run.status === "FAILED").slice(0, 3);
  return <>
    <div className="grid min-w-0 items-start gap-4 lg:grid-cols-3" id="investment-workflow">
      <HealthCard running={running.length} queued={queued.length} sampled={recent.isSuccess} />
      <Card className="min-w-0">
        <CardHeader><CardTitle asChild><h2>因子结果</h2></CardTitle></CardHeader>
        <CardContent>
          <ResultSummary {...access} operation="factor.evaluate" />
        </CardContent>
      </Card>
      <Card className="min-w-0">
        <CardHeader><CardTitle asChild><h2>策略结果</h2></CardTitle></CardHeader>
        <CardContent className="flex min-w-0 flex-col gap-4">
          <ResultSummary {...access} operation="strategy.run" />
          <ResultSummary {...access} operation="backtest.fixed" />
        </CardContent>
      </Card>
    </div>
    <div className="grid min-w-0 items-start gap-4 lg:grid-cols-2">
      <Card className="min-w-0">
        <CardHeader>
          <CardTitle asChild><h2>近期失败运行</h2></CardTitle>
          <CardDescription>从本人最近 20 条运行中查看核心流程的失败记录。</CardDescription>
        </CardHeader>
        <CardContent className="flex min-w-0 flex-col items-start gap-3">
          {recent.isPending ? <LoadingState>正在读取本人运行</LoadingState> : null}
          {recent.isError ? <ApiErrorAlert error={recent.error} onRetry={() => void recent.refetch()} /> : null}
          {recent.isSuccess && !failures.length ? <EmptyState title="本批运行暂无失败">可从运行控制台查找更早的记录。</EmptyState> : null}
          {failures.length > 0 ? <ul className="flex w-full min-w-0 flex-col gap-3">
            {failures.map((run) => <li key={run.run_id} className="flex flex-wrap items-center justify-between gap-3 border-b pb-3 last:border-b-0">
              <div className="min-w-0">
                <p className="text-sm font-medium">{runLabels[run.operation]} · {run.run_id.slice(0, 8)}</p>
                <p className="text-sm text-muted-foreground">
                  {failureMessage(run.failure_code) ?? formatChinaDateTime(run.updated_at)}
                </p>
              </div>
              <RunLink run={run} label="查看失败详情" />
            </li>)}
          </ul> : null}
          <Button asChild variant="outline" size="sm"><Link href="/tasks/attention">查看运行待办</Link></Button>
        </CardContent>
      </Card>
      <PeriodNotices {...access} />
    </div>
  </>;
}

function HealthCard({ running, queued, sampled }: { running: number; queued: number; sampled: boolean }) {
  const query = useQuery({
    queryKey: ["platform-health"],
    queryFn: ({ signal }) => fetchHealth(signal),
    retry: false,
  });
  return <Card className="min-w-0">
    <CardHeader><CardTitle asChild><h2>运行健康</h2></CardTitle></CardHeader>
    <CardContent className="flex min-w-0 flex-col items-start gap-3">
      {query.isPending ? <LoadingState>正在检查运行健康</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {query.isSuccess ? <>
        <div className="flex flex-wrap items-center gap-2">
          <StatusPill tone={healthTones[query.data.status]}>{query.data.status_text}</StatusPill>
          <span className="text-xs text-muted-foreground">检查于 {formatChinaDateTime(query.data.checked_at)}</span>
        </div>
        {query.data.components.filter((item) => item.status !== "OK").map((item) => (
          <p key={item.name} className="break-words text-sm text-muted-foreground">{item.display_name} · {item.status_text}</p>
        ))}
      </> : null}
      {sampled ? <span className="text-sm">最近 20 条运行中 · 排队 {queued} · 运行与重试 {running}</span> : null}
      <Button asChild variant="outline" size="sm"><Link href="/settings/system">系统诊断</Link></Button>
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
  const label = runLabels[operation];
  const title = run?.factor_evaluation
    ? `${run.factor_evaluation.factor} · ${run.factor_evaluation.horizon} 日`
    : run?.fixed_strategy ? `${run.fixed_strategy.name} · ${run.fixed_strategy.version}` : label;
  return <section aria-label={label} className="flex min-w-0 flex-col items-start gap-2">
    {query.isPending ? <LoadingState>正在读取{label}</LoadingState> : null}
    {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
    {query.isSuccess && !run ? <EmptyState title={`本批暂无可查看的${label}结果`}>
      结果将在运行成功并保存后显示。
    </EmptyState> : null}
    {run ? <>
      <div className="flex min-w-0 flex-wrap items-center gap-2">
        <p className="break-all text-sm font-medium">{title}</p>
        <RunPhase phase={run.phase} />
      </div>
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

function PeriodNotices({ token, owner }: Access) {
  const plans = useQuery({
    queryKey: ["automation-plans", owner, "workbench"],
    queryFn: ({ signal }) => fetchAutomationPlans(token, "", signal, { enabled: true, limit: planLimit }),
    retry: false,
  });
  const visible = plans.isSuccess ? plans.data.items : [];
  const notices = useQueries({
    queries: visible.map((plan) => ({
      queryKey: ["automation-notices", owner, plan.id],
      queryFn: ({ signal }: { signal: AbortSignal }) => fetchAutomationNotices(token, plan.id, signal),
      retry: false,
    })),
  });
  const items = notices.flatMap((query, index) => query.isSuccess
    ? query.data.items.map((notice) => ({ notice, plan: visible[index] })) : []
  ).sort((left, right) => Date.parse(right.notice.occurred_at) - Date.parse(left.notice.occurred_at)).slice(0, 4);
  const complete = plans.isSuccess && notices.every((query) => query.isSuccess);

  return <Card className="min-w-0">
    <CardHeader>
      <CardTitle asChild><h2>周期异常</h2></CardTitle>
      <CardDescription>查看首批最多 {planLimit} 份启用计划各自最近 20 次触发的异常。</CardDescription>
    </CardHeader>
    <CardContent className="flex min-w-0 flex-col items-start gap-3">
      {plans.isPending || notices.some((query) => query.isPending) ? <LoadingState>正在核对周期异常</LoadingState> : null}
      {plans.isError ? <ApiErrorAlert error={plans.error} onRetry={() => void plans.refetch()} /> : null}
      {notices.map((query, index) => query.isError ? <div key={visible[index].id} className="w-full min-w-0">
        <p className="break-words text-sm font-medium">{visible[index].spec.name}</p>
        <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
      </div> : null)}
      {complete && !items.length ? <EmptyState title={visible.length ? "本批计划近期暂无异常" : "暂无启用的运行计划"}>
        各计划的完整触发记录可在原计划查看。
      </EmptyState> : null}
      {items.length ? <ul className="flex w-full min-w-0 flex-col gap-3">
        {items.map(({ notice, plan }) => <li key={notice.id} className="flex flex-wrap items-center justify-between gap-3 border-b pb-3 last:border-b-0">
          <div className="min-w-0">
            <p className="break-words text-sm font-medium">{automationNoticeTitles[notice.kind]} · {notice.scheduled_date}</p>
            <p className="break-words text-sm text-muted-foreground">{plan.spec.name}</p>
          </div>
          <Button asChild size="sm" variant="outline">
            <Link href={`/quant/strategies?plan=${encodeURIComponent(plan.id)}#automation-plans`}>处理计划异常</Link>
          </Button>
        </li>)}
      </ul> : null}
      <div className="flex flex-wrap gap-2">
        <Button asChild variant="outline" size="sm"><Link href="/tasks/notifications">查看周期通知</Link></Button>
        <Button asChild variant="outline" size="sm"><Link href={plansHref}>查看全部运行计划</Link></Button>
      </div>
    </CardContent>
  </Card>;
}
