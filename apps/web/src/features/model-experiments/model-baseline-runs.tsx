"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { InlineGroup } from "@/components/layout/inline-group";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { RunPhase } from "@/features/program-runs/run-presenters";
import { fetchBaselineRuns } from "@/lib/api/model-experiments";
import { formatChinaDateTime } from "@/lib/time";

function runHref(id: string) {
  return `/tasks/runs?operation=model.baseline&runId=${encodeURIComponent(id)}#run-detail`;
}

export function ModelBaselineRuns({ token, owner, experimentId }: {
  token: string;
  owner: string;
  experimentId: string;
}) {
  const [before, setBefore, beforePath] = useCursorPager();
  const list = useQuery({
    queryKey: ["model-baseline-runs", owner, experimentId, before],
    queryFn: ({ signal }) => fetchBaselineRuns(token, experimentId, before, signal),
    retry: false,
    refetchInterval: (query) => query.state.data?.items.some(
      (run) => run.status === "QUEUED" || run.status === "RUNNING",
    ) ? 3000 : false,
  });
  return (
    <Card>
      <CardHeading title="基线训练与预测" />
      <CardContent layout="stack" spacing="compact">
        {list.isPending ? <LoadingState>正在读取基线运行</LoadingState> : null}
        {list.isError ? <ApiErrorAlert error={list.error} onRetry={() => void list.refetch()} /> : null}
        {list.data ? (
          list.data.items.length ? (
            <ul className="divide-y divide-border">
              {list.data.items.map((run) => (
                <li key={run.run_id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                  <InlineGroup>
                    <RunPhase phase={run.phase} />
                    <time className="text-sm text-muted-foreground" dateTime={run.created_at}>
                      {formatChinaDateTime(run.created_at)}
                    </time>
                  </InlineGroup>
                  <Button asChild size="sm" variant="outline">
                    <Link href={runHref(run.run_id)}>查看运行</Link>
                  </Button>
                </li>
              ))}
            </ul>
          ) : <EmptyState title="暂无已保存的基线训练">已发布模型与评估可在预测研究查看。</EmptyState>
        ) : null}
        {list.data && (before || list.data.next_cursor) ? (
          <Pager label="基准运行" path={beforePath} next={list.data.next_cursor} disabled={list.isFetching} onChange={setBefore} />
        ) : null}
      </CardContent>
    </Card>
  );
}
