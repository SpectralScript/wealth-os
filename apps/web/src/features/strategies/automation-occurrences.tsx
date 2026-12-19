"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import {
  backfillAutomationOccurrence,
  fetchAutomationOccurrences,
  type AutomationOccurrence,
  type AutomationPlan,
} from "@/lib/api/automation-plans";
import { formatChinaDateTime } from "@/lib/time";

import { runHref } from "./strategy-application-runs";

const phases: Record<AutomationOccurrence["phase"], string> = {
  waiting: "等待条件",
  skipped: "已跳过",
  missed: "已错过",
  submitted: "已登记运行",
};

const missedReasons: Record<string, string> = {
  deadline_passed: "到达截止时间",
  calendar_unavailable: "日历证据不足",
  input_not_ready: "固定输入未就绪",
  data_stale: "固定输入过期",
  environment_unavailable: "执行环境不可用",
  plan_busy: "已有运行进行中",
  owner_unavailable: "账号权限不可用",
  dispatch_unavailable: "派发不可用",
};

export function AutomationOccurrences({ token, owner, plan, canManage, focusOccurrence }: {
  token: string; owner: string; plan: AutomationPlan; canManage: boolean; focusOccurrence?: string;
}) {
  const [before, setBefore, beforePath] = useCursorPager();
  const client = useQueryClient();
  const key = ["automation-occurrences", owner, plan.id];
  const query = useQuery({
    queryKey: [...key, before],
    queryFn: ({ signal }) => fetchAutomationOccurrences(token, plan.id, before, signal),
    retry: false,
  });
  const hasFocusTarget = query.data?.items.some((item) => item.id === focusOccurrence);
  useEffect(() => {
    if (hasFocusTarget) document.getElementById(`occurrence-${focusOccurrence}`)?.focus();
  }, [hasFocusTarget, focusOccurrence]);
  const backfill = useMutation({
    mutationFn: (item: AutomationOccurrence) => backfillAutomationOccurrence(token, plan.id, item.id),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: key }),
        client.invalidateQueries({ queryKey: ["automation-notices", owner, plan.id] }),
        client.invalidateQueries({ queryKey: ["program-runs", owner] }),
      ]);
    },
  });

  return <section aria-label="计划触发记录" className="flex min-w-0 flex-col gap-3">
    <InlineGroup justify="between">
      <h4 className="text-base font-semibold">计划触发记录</h4>
      <Button type="button" size="sm" variant="outline" disabled={query.isFetching}
        onClick={() => void query.refetch()}>刷新记录</Button>
    </InlineGroup>
    {query.isPending ? <LoadingState>正在读取触发记录</LoadingState> : null}
    {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
    {query.data?.items.length === 0 && !before ? <EmptyState title="暂无计划触发记录">到达计划时刻后可在此查看。</EmptyState> : null}
    {backfill.isError ? <ApiErrorAlert error={backfill.error} /> : null}
    {backfill.isSuccess ? <p role="status" className="text-sm">已按当前时点登记补跑。</p> : null}
    {query.data?.items.length ? <ul className="flex flex-col gap-3">
      {query.data.items.map((item) => (
        <li key={item.id} id={`occurrence-${item.id}`} tabIndex={-1}
          className="flex min-w-0 flex-wrap items-start justify-between gap-3 border-b pb-3 focus-visible:outline-ring">
          <div className="flex min-w-0 flex-col gap-1">
            <InlineGroup>
              <span className="font-medium">{formatChinaDateTime(item.scheduled_at)}</span>
              <Badge variant={item.phase === "submitted" ? "default" : "secondary"}>
                {item.mode === "backfill" ? "已补跑" : phases[item.phase]}
              </Badge>
            </InlineGroup>
            <p className="text-sm text-muted-foreground">截止 {formatChinaDateTime(item.deadline_at)}</p>
            <p className="text-sm text-muted-foreground">{item.message}</p>
            {item.missed_at ? <p className="text-sm">
              错过于 {formatChinaDateTime(item.missed_at)}
              {item.missed_outcome ? ` · ${missedReasons[item.missed_outcome] ?? "截止前未登记"}` : null}
            </p> : null}
            {item.submitted_at ? <p className="text-sm">实际登记 {formatChinaDateTime(item.submitted_at)}</p> : null}
          </div>
          {item.run_id ? <Button asChild size="sm" variant="outline"><Link href={runHref(item.run_id)}>查看运行</Link></Button> : null}
          {item.phase === "missed" && canManage && plan.enabled ? (
            <Button type="button" size="sm" variant="outline" disabled={backfill.isPending}
              aria-label={`补跑 ${item.scheduled_date}`} onClick={() => backfill.mutate(item)}>
              {backfill.isPending && backfill.variables?.id === item.id ? "正在登记" : "补跑"}
            </Button>
          ) : null}
        </li>
      ))}
    </ul> : null}
    {query.data && (before || query.data.next_before) ? (
      <Pager label="触发记录" path={beforePath} next={query.data.next_before} disabled={query.isFetching} onChange={setBefore} />
    ) : null}
  </section>;
}
