"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRef } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/ui/feedback-state";
import { RunPhase } from "@/features/program-runs/run-presenters";
import { createRequestId } from "@/lib/api/core";
import { dispatchStrategy, fetchStrategyRuns, type StrategyApplication } from "@/lib/api/strategy-applications";

import { Pager, useCursorPager } from "@/components/ui/cursor-pager";

export function runHref(runId: string) {
  return `/tasks/runs?operation=strategy.run&runId=${encodeURIComponent(runId)}#run-detail`;
}

export function StrategyApplicationRuns({ token, owner, application, canDispatch }: {
  token: string;
  owner: string;
  application: StrategyApplication;
  canDispatch: boolean;
}) {
  const client = useQueryClient();
  const requestKey = useRef<string | null>(null);
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const key = ["strategy-application-runs", owner, application.id];
  const list = useQuery({
    queryKey: [...key, cursor],
    queryFn: ({ signal }) => fetchStrategyRuns(token, application.id, cursor, signal),
    retry: false,
    refetchInterval: (query) => query.state.data?.items.some(
      (item) => item.status === "QUEUED" || item.status === "RUNNING",
    ) ? 3000 : false,
  });
  const launch = useMutation({
    mutationFn: () => {
      requestKey.current ??= createRequestId();
      return dispatchStrategy(token, application.id, application.snapshot_hash, requestKey.current);
    },
    onSuccess: async () => {
      requestKey.current = null;
      setCursor("");
      await Promise.all([
        client.invalidateQueries({ queryKey: key }),
        client.invalidateQueries({ queryKey: ["program-runs", owner] }),
      ]);
    },
  });

  return <section aria-label="申请的策略运行" className="flex min-w-0 flex-col items-start gap-3">
    <h3 className="text-base font-semibold">申请的程序运行</h3>
    {canDispatch ? (
      <Button type="button" disabled={launch.isPending} onClick={() => launch.mutate()}>
        {launch.isPending ? "正在登记策略运行" : "执行固定申请"}
      </Button>
    ) : null}
    {launch.data ? <Button asChild variant="outline">
      <Link href={runHref(launch.data.run_id)}>查看本次策略运行</Link>
    </Button> : null}
    {launch.isError ? <ApiErrorAlert error={launch.error} /> : null}
    {list.isPending ? <LoadingState>正在读取申请的运行</LoadingState> : null}
    {list.isError ? <ApiErrorAlert error={list.error} onRetry={() => void list.refetch()} /> : null}
    {list.data?.items.length === 0 ? <p className="text-sm text-muted-foreground">暂无运行。</p> : null}
    {list.data?.items.length ? <ul className="flex min-w-0 flex-col gap-2">
      {list.data.items.map((run) => <li key={run.run_id} className="flex flex-wrap items-center gap-2">
        <RunPhase phase={run.phase} />
        <Button asChild variant="outline" size="sm" className="h-auto min-h-9 max-w-full whitespace-normal">
          <Link href={runHref(run.run_id)}>查看运行 {run.run_id.slice(0, 8)}</Link>
        </Button>
      </li>)}
    </ul> : null}
    {list.data && (cursor || list.data.next_cursor)
      ? <Pager label="策略运行" path={cursorPath} next={list.data.next_cursor} disabled={list.isFetching} onChange={setCursor} /> : null}
  </section>;
}
