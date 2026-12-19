"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { fetchStrategyApplication, fetchStrategyApplications } from "@/lib/api/strategy-applications";

import { StrategyApplicationRuns } from "./strategy-application-runs";
import { StrategySnapshot } from "./strategy-execution-panel";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";

export function StrategyApplicationHistory({ token, owner, canDispatch }: {
  token: string; owner: string; canDispatch: boolean;
}) {
  const [expanded, setExpanded] = useState(false);
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const [selected, setSelected] = useState("");
  const applications = useQuery({
    queryKey: ["strategy-applications", owner, cursor],
    queryFn: ({ signal }) => fetchStrategyApplications(token, cursor, signal),
    enabled: expanded,
    retry: false,
  });
  const application = useQuery({
    queryKey: ["strategy-application", owner, selected],
    queryFn: ({ signal }) => fetchStrategyApplication(token, selected, signal),
    enabled: expanded && Boolean(selected),
    retry: false,
  });

  return <Card id="strategy-application-history">
    <CardHeader className="flex flex-wrap items-center justify-between gap-2">
      <CardTitle>我的策略执行申请</CardTitle>
      <Button type="button" variant="outline" aria-expanded={expanded} aria-controls="strategy-application-history-content"
        onClick={() => setExpanded(!expanded)}>
        {expanded ? "收起申请列表" : "查看申请列表"}
      </Button>
    </CardHeader>
    <CardContent id="strategy-application-history-content" hidden={!expanded} className={expanded ? "flex min-w-0 flex-col gap-4" : undefined}>
      {expanded && applications.isPending ? <LoadingState>正在读取策略申请</LoadingState> : null}
      {applications.isError ? <ApiErrorAlert error={applications.error} onRetry={() => void applications.refetch()} /> : null}
      {applications.data && !applications.data.items.length ? (
        <EmptyState title="暂无策略执行申请">从可用的策略版本开始配置。</EmptyState>
      ) : null}
      {applications.data?.items.length ? <ul className="flex flex-col items-start gap-2">
        {applications.data.items.map((item) => (
          <li key={item.id}>
            <Button type="button" variant="outline" aria-pressed={selected === item.id} onClick={() => setSelected(item.id)}>
              查看申请 {item.snapshot_hash.slice(7, 19)}
            </Button>
          </li>
        ))}
      </ul> : null}
      {applications.data && (cursor || applications.data.next_cursor)
        ? <Pager label="策略应用" path={cursorPath} next={applications.data.next_cursor} disabled={applications.isFetching} onChange={setCursor} /> : null}
      {selected && application.isPending ? <LoadingState>正在验真申请</LoadingState> : null}
      {application.isError ? <ApiErrorAlert error={application.error} onRetry={() => void application.refetch()} /> : null}
      {application.data ? <>
        <StrategyApplicationRuns key={application.data.id} token={token} owner={owner}
          application={application.data} canDispatch={canDispatch} />
        <StrategySnapshot result={application.data} />
      </> : null}
    </CardContent>
  </Card>;
}
