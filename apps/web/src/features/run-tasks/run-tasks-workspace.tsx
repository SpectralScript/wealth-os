"use client";

import { useQueries, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Pager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { failureMessage, RunPhase, statusLabels } from "@/features/program-runs/run-presenters";
import { automationNoticeTitles } from "@/features/strategies/automation-notices";
import { fetchAutomationNotices, fetchAutomationPlans } from "@/lib/api/automation-plans";
import { fetchTaskRuns } from "@/lib/api/program-runs";
import { formatChinaDateTime } from "@/lib/time";
import type { RunSummary } from "@/types/program-run";

type Workspace = "attention" | "notifications" | "search";
type Access = { token: string; userId: string; roleKey: string };
type Filters = { term: string; operation: string; status: string };

const views = {
  attention: { title: "运行待办", description: "检查需要处理的失败和周期异常，回到原记录继续处理。" },
  notifications: { title: "周期通知", description: "查看启用计划的异常并打开原触发记录。" },
  search: { title: "运行与结果检索", description: "按运行编号、操作代码、因子代码或策略名称查找本人有权查看的运行。" },
} satisfies Record<Workspace, { title: string; description: string }>;

const operationLabels: Record<string, string> = {
  "risk.calculate": "风险计算",
  "data.prepare": "数据准备",
  "dataset.create": "Dataset 构建",
  "dataset.check": "输入就绪验证",
  "factor.evaluate": "固定因子评估",
  "strategy.run": "策略执行",
  "backtest.fixed": "固定回测",
};
const initialFilters: Filters = { term: "", operation: "all", status: "all" };
const planLimit = 4;
const plansHref = "/quant/strategies?automation=1#automation-plans";

export function RunTasksWorkspace({ workspace }: { workspace: Workspace }) {
  const { status, accessToken, user } = useSession();
  const access = user && accessToken ? {
    token: accessToken,
    userId: user.id,
    roleKey: [...user.roles].sort().join(","),
  } : undefined;

  return <PageStack>
    <PageIntroCard {...views[workspace]} actionItems={[
      ...(workspace === "attention" ? [] : [{ href: "/tasks/attention", label: "运行待办" }]),
      ...(workspace === "search" ? [] : [{ href: "/tasks/search", label: "检索运行" }]),
      ...(workspace === "notifications" ? [] : [{ href: "/tasks/notifications", label: "周期通知" }]),
      { href: "/tasks/runs", label: "运行控制台", variant: "outline" },
    ]} />
    {status === "loading" ? <LoadingState>正在恢复登录状态</LoadingState> : access ? (
      <TaskView key={`${access.userId}:${access.roleKey}:${workspace}`} access={access} workspace={workspace} />
    ) : <LoginRequiredState>登录后查看本人运行与周期通知。</LoginRequiredState>}
  </PageStack>;
}

function TaskView({ access, workspace }: { access: Access; workspace: Workspace }) {
  if (workspace === "search") return <SearchRuns access={access} />;
  if (workspace === "notifications") return <NoticeIndex access={access} />;
  return <div className="grid min-w-0 items-start gap-4 xl:grid-cols-2">
    <RunIndex access={access} scope="attention" filters={initialFilters} />
    <NoticeIndex access={access} />
  </div>;
}

function SearchRuns({ access }: { access: Access }) {
  const [draft, setDraft] = useState(initialFilters);
  const [applied, setApplied] = useState(initialFilters);
  return <>
    <Card>
      <CardContent className="pt-6">
        <form role="search" aria-label="检索本人运行" className="flex flex-col items-start gap-3"
          onSubmit={(event) => { event.preventDefault(); setApplied({ ...draft, term: draft.term.trim() }); }}>
          <FieldGroup className="grid gap-4 md:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)]">
            <Field>
              <FieldLabel htmlFor="task-run-term">运行检索词</FieldLabel>
              <Input id="task-run-term" type="search" maxLength={96} value={draft.term}
                onChange={(event) => setDraft({ ...draft, term: event.target.value })} />
            </Field>
            <Field>
              <FieldLabel htmlFor="task-run-operation">操作类型</FieldLabel>
              <Select value={draft.operation} onValueChange={(operation) => setDraft({ ...draft, operation })}>
                <SelectTrigger id="task-run-operation" className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent><SelectGroup>
                  <SelectItem value="all">全部核心操作</SelectItem>
                  {Object.entries(operationLabels).map(([key, label]) => <SelectItem key={key} value={key}>{label}</SelectItem>)}
                </SelectGroup></SelectContent>
              </Select>
            </Field>
            <Field>
              <FieldLabel htmlFor="task-run-status">运行状态或结果</FieldLabel>
              <Select value={draft.status} onValueChange={(status) => setDraft({ ...draft, status })}>
                <SelectTrigger id="task-run-status" className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent><SelectGroup>
                  {Object.entries(statusLabels).map(([key, label]) => <SelectItem key={key} value={key}>{label}</SelectItem>)}
                  <SelectItem value="saved">已保存的授权结果</SelectItem>
                </SelectGroup></SelectContent>
              </Select>
            </Field>
          </FieldGroup>
          <Button type="submit" size="lg">检索</Button>
        </form>
      </CardContent>
    </Card>
    <RunIndex key={JSON.stringify(applied)} access={access} scope="search" filters={applied} />
  </>;
}

function RunIndex({ access, scope, filters }: { access: Access; scope: "attention" | "search"; filters: Filters }) {
  const [cursor, setCursor] = useState("");
  const { token, userId, roleKey } = access;
  const query = useQuery({
    queryKey: ["program-runs", userId, "task-index", roleKey, scope, filters, cursor],
    queryFn: ({ signal }) => fetchTaskRuns(token, {
      scope,
      before: cursor,
      operation: filters.operation === "all" ? undefined : filters.operation,
      status: ["all", "saved"].includes(filters.status) ? undefined : filters.status,
      savedOnly: filters.status === "saved",
      term: filters.term,
    }, signal),
    retry: false,
  });
  const search = scope === "search";

  return <Card className="min-w-0">
    <CardHeader>
      <CardTitle asChild><h2>{search ? "检索结果" : "待处理失败"}</h2></CardTitle>
      {search && filters.term ? <CardDescription className="break-all">检索词 · {filters.term}</CardDescription> : null}
    </CardHeader>
    <CardContent className="flex min-w-0 flex-col gap-3">
      {query.isPending ? <LoadingState>正在读取本人运行</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {query.isSuccess && query.data.items.length ? <ul className="flex min-w-0 flex-col gap-3">
        {query.data.items.map((run) => <RunItem key={run.run_id} run={run} />)}
      </ul> : null}
      {query.isSuccess && !query.data.items.length ? <EmptyState
        title={query.data.next_cursor ? "本页暂无可见记录" : search ? "暂无匹配的运行" : "暂无待处理的失败运行"}
        actionItems={[{ href: "/tasks/runs", label: "查看运行控制台" }]}
      >
        {query.data.next_cursor ? "可继续翻页。" : search ? "可调整检索词或筛选条件。" : "原失败和重试记录可在控制台查阅。"}
      </EmptyState> : null}
      {query.isSuccess && (cursor || query.data.next_cursor) ? (
        <Pager cursor={cursor} next={query.data.next_cursor} disabled={query.isFetching} onChange={setCursor} />
      ) : null}
    </CardContent>
  </Card>;
}

function RunItem({ run }: { run: RunSummary }) {
  const operation = operationLabels[run.operation] ?? "程序运行";
  const title = run.factor_evaluation
    ? `${run.factor_evaluation.factor} · ${run.factor_evaluation.horizon} 日`
    : run.fixed_strategy ? `${run.fixed_strategy.name} · ${run.fixed_strategy.version}` : operation;
  const href = `/tasks/runs?runId=${encodeURIComponent(run.run_id)}#run-detail`;
  const label = run.status === "FAILED" ? "查看失败详情" : run.has_result ? "查看保存结果" : "查看运行详情";
  return <li className="flex min-w-0 flex-wrap items-center justify-between gap-3 border-b pb-3 last:border-b-0">
    <div className="min-w-0">
      <div className="flex flex-wrap items-center gap-2">
        <p className="break-words text-sm font-medium">{title}</p><RunPhase phase={run.phase} />
      </div>
      <p className="break-words text-xs text-muted-foreground">
        {run.run_id.slice(0, 8)} · {formatChinaDateTime(run.updated_at)}
      </p>
      {run.failure_code ? <p className="text-sm text-muted-foreground">{failureMessage(run.failure_code)}</p> : null}
      {run.retry_of_run_id ? <p className="text-xs text-muted-foreground">重试自 {run.retry_of_run_id.slice(0, 8)}</p> : null}
    </div>
    <Button variant="outline" size="lg" asChild><Link href={href}>{label}</Link></Button>
  </li>;
}

function NoticeIndex({ access }: { access: Access }) {
  const [cursor, setCursor] = useState("");
  const { token, userId, roleKey } = access;
  const plans = useQuery({
    queryKey: ["automation-plans", userId, "task-notices", roleKey, cursor],
    queryFn: ({ signal }) => fetchAutomationPlans(token, cursor, signal, { limit: planLimit, enabled: true }),
    retry: false,
  });
  const page = plans.isSuccess ? plans.data : undefined;
  const visible = page?.items ?? [];
  const notices = useQueries({
    queries: visible.map((plan) => ({
      queryKey: ["automation-notices", userId, plan.id, roleKey],
      queryFn: ({ signal }: { signal: AbortSignal }) => fetchAutomationNotices(token, plan.id, signal),
      retry: false,
    })),
  });
  const items = notices.flatMap((query, index) => query.isSuccess
    ? query.data.items.map((notice) => ({ notice, plan: visible[index] })) : []
  ).sort((left, right) => Date.parse(right.notice.occurred_at) - Date.parse(left.notice.occurred_at));
  const complete = plans.isSuccess && notices.every((query) => query.isSuccess);

  return <Card className="min-w-0">
    <CardHeader>
      <CardTitle asChild><h2>周期异常</h2></CardTitle>
      <CardDescription>每页最多 {planLimit} 份启用计划，覆盖每份计划最近 20 次触发。</CardDescription>
    </CardHeader>
    <CardContent className="flex min-w-0 flex-col gap-3">
      {plans.isPending || notices.some((query) => query.isPending) ? <LoadingState>正在核对周期异常</LoadingState> : null}
      {plans.isError ? <ApiErrorAlert error={plans.error} onRetry={() => void plans.refetch()} /> : null}
      {notices.map((query, index) => query.isError ? <div key={visible[index].id}>
        <p className="break-words text-sm font-medium">{visible[index].spec.name}</p>
        <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
      </div> : null)}
      {complete && !items.length ? <EmptyState title={visible.length ? "本页暂无周期异常" : "暂无启用的运行计划"}>
        可在原计划中查阅完整触发记录。
      </EmptyState> : null}
      {items.length ? <ul className="flex min-w-0 flex-col gap-3">
        {items.map(({ notice, plan }) => <li key={notice.id} className="flex min-w-0 flex-wrap items-center justify-between gap-3 border-b pb-3 last:border-b-0">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <p className="break-words text-sm font-medium">{plan.spec.name}</p>
              <Badge variant="secondary">{automationNoticeTitles[notice.kind]}</Badge>
            </div>
            <p className="break-words text-sm text-muted-foreground">{notice.scheduled_date} · {notice.message}</p>
          </div>
          <Button variant="outline" size="lg" asChild>
            <Link href={`/quant/strategies?plan=${encodeURIComponent(plan.id)}#automation-plans`}>查看计划通知</Link>
          </Button>
        </li>)}
      </ul> : null}
      {page && (cursor || page.next_cursor) ? (
        <Pager cursor={cursor} next={page.next_cursor ?? null} disabled={plans.isFetching} onChange={setCursor} />
      ) : null}
      <Button variant="outline" size="lg" className="self-start" asChild><Link href={plansHref}>查看全部运行计划</Link></Button>
    </CardContent>
  </Card>;
}
