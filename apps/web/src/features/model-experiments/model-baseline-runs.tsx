"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Pager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { RunPhase } from "@/features/program-runs/run-presenters";
import { fetchBaselineRuns, startModelBaseline } from "@/lib/api/model-experiments";
import { formatChinaDateTime } from "@/lib/time";

function runHref(id: string) {
  return `/tasks/runs?operation=model.baseline&runId=${encodeURIComponent(id)}#run-detail`;
}

export function ModelBaselineRuns({ token, owner, experimentId, snapshotHash, canManage }: {
  token: string;
  owner: string;
  experimentId: string;
  snapshotHash: string;
  canManage: boolean;
}) {
  const router = useRouter();
  const [before, setBefore] = useState("");
  const list = useQuery({
    queryKey: ["model-baseline-runs", owner, experimentId, before],
    queryFn: ({ signal }) => fetchBaselineRuns(token, experimentId, before, signal),
    retry: false,
    refetchInterval: (query) => query.state.data?.items.some(
      (run) => run.status === "QUEUED" || run.status === "RUNNING",
    ) ? 3000 : false,
  });
  const dispatch = useMutation({
    mutationFn: () => startModelBaseline(token, experimentId, snapshotHash),
    onSuccess: (run) => router.push(runHref(run.run_id)),
  });

  return (
    <Card>
      <CardHeader><CardTitle>基线训练与预测</CardTitle></CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-3">
        {list.isPending ? <LoadingState>正在读取基线运行</LoadingState> : null}
        {list.isError ? <ApiErrorAlert error={list.error} onRetry={() => void list.refetch()} /> : null}
        {dispatch.isError ? <ApiErrorAlert error={dispatch.error} onRetry={() => dispatch.mutate()} /> : null}
        {list.data ? (
          list.data.items.length ? (
            <ul className="divide-y divide-border">
              {list.data.items.map((run) => (
                <li key={run.run_id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <RunPhase phase={run.phase} />
                    <time className="text-sm text-muted-foreground" dateTime={run.created_at}>
                      {formatChinaDateTime(run.created_at)}
                    </time>
                  </div>
                  <Button asChild size="sm" variant="outline">
                    <Link href={runHref(run.run_id)}>查看运行</Link>
                  </Button>
                </li>
              ))}
            </ul>
          ) : <EmptyState title="暂无基线运行" action={!canManage || before ? undefined : (
            <Button type="button" onClick={() => dispatch.mutate()} disabled={dispatch.isPending || dispatch.isSuccess}>
              {dispatch.isPending ? "正在登记…" : "运行基线训练"}
            </Button>
          )}>模型使用训练样本拟合，在验证区间生成预测。</EmptyState>
        ) : null}
        {list.data && (before || list.data.next_cursor) ? (
          <Pager cursor={before} next={list.data.next_cursor} onChange={setBefore} />
        ) : null}
      </CardContent>
    </Card>
  );
}
