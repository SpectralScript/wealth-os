"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useRef } from "react";

import { FactGrid } from "@/components/ui/fact-grid";
import { InlineGroup } from "@/components/layout/inline-group";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { useNotifications } from "@/components/ui/notification";
import { duration, failureMessage } from "@/features/program-runs/run-presenters";
import { fetchAutomationNotices, type AutomationNotice } from "@/lib/api/automation-plans";

import { runHref } from "./strategy-application-runs";

export const automationNoticeTitles: Record<AutomationNotice["kind"], string> = {
  data_stale: "固定输入过期",
  input_not_ready: "固定输入未就绪",
  missed: "错过计划触发",
  consecutive_failures: "连续执行失败",
  result_unavailable: "结果不可用",
};

export function AutomationNotices({ token, owner, planId, onOccurrence }: {
  token: string;
  owner: string;
  planId: string;
  onOccurrence: (id: string) => void;
}) {
  const query = useQuery({
    queryKey: ["automation-notices", owner, planId],
    queryFn: ({ signal }) => fetchAutomationNotices(token, planId, signal),
    refetchInterval: 30_000,
    retry: false,
  });
  const { notify } = useNotifications();
  const seen = useRef<Set<string> | null>(null);
  useEffect(() => {
    if (!query.data) return;
    const ids = query.data.items.map((notice) => notice.id);
    const baseline = seen.current;
    if (baseline && ids.some((id) => !baseline.has(id))) {
      notify({ variant: "info", message: "该运行计划有新的周期异常。" });
    }
    seen.current = new Set([...(baseline ?? []), ...ids]);
  }, [query.data, notify]);

  const timing = query.data?.latest_timing;
  return <ContentLayout spacing="compact">
    <InlineGroup justify="between">
      <h4 className="text-base font-semibold">周期异常通知</h4>
      <Button type="button" size="sm" variant="outline" disabled={query.isFetching}
        onClick={() => void query.refetch()}>刷新通知</Button>
    </InlineGroup>
    {query.isPending ? <LoadingState>正在核对周期异常</LoadingState> : null}
    {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
    {query.data && !query.data.items.length && !query.isError ? (
      <EmptyState title="近期暂无待处理的周期异常">覆盖最近 20 次触发。</EmptyState>
    ) : null}
    {!query.isError ? query.data?.items.map((notice) => (
      <Alert key={notice.id} variant={notice.kind === "result_unavailable" ? "destructive" : "default"}>
        <AlertTitle>{automationNoticeTitles[notice.kind]} · {notice.scheduled_date}</AlertTitle>
        <AlertDescription className="flex min-w-0 flex-col gap-2">
          <p>{notice.message}</p>
          {notice.kind === "consecutive_failures" ? <p>{failureMessage(notice.reason_code)}</p> : null}
          <InlineGroup align="stretch">
            <Button type="button" size="sm" variant="outline" onClick={() => onOccurrence(notice.occurrence_id)}>
              定位触发记录
            </Button>
            {notice.run_id && notice.reason_code !== "source_access_unavailable" ? (
              <Button asChild size="sm" variant="outline">
                <Link href={runHref(notice.run_id)}>
                  {notice.kind === "result_unavailable" ? "查看结果与修复" : "查看失败与重试"}
                </Link>
              </Button>
            ) : null}
            {notice.kind === "data_stale" || notice.kind === "input_not_ready" || notice.reason_code === "source_access_unavailable" ? (
              <Button asChild size="sm" variant="outline">
                <Link href="/data/assets?item=cn_a_daily_bars&feature=inputs">核对固定输入</Link>
              </Button>
            ) : null}
          </InlineGroup>
        </AlertDescription>
      </Alert>
    )) : null}
    {timing && !query.isError ? (
      <FactGrid columns={3} className="gap-2 text-sm">
        <div><dt className="text-muted-foreground">{timing.mode === "backfill" ? "补跑登记间隔" : "登记延迟"}</dt><dd>{duration(timing.trigger_delay_ms)}</dd></div>
        <div><dt className="text-muted-foreground">累计排队</dt><dd>{duration(timing.queue_ms)}</dd></div>
        <div><dt className="text-muted-foreground">累计执行</dt><dd>{duration(timing.execution_ms)}</dd></div>
      </FactGrid>
    ) : null}
  </ContentLayout>;
}
