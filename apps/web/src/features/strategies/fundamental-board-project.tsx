"use client";

import { ActionLink } from "@/components/layout/action-link";
import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { InlineGroup } from "@/components/layout/inline-group";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { fetchResearchHypotheses } from "@/lib/api/research-judgments";

import type { BoardAccess } from "./strategy-board-watch";

const statuses = { collecting: "待补充证据", contested: "反方证据待复核", paper_tracking: "纸面跟踪", research_review: "待人工复核", risk_warning: "利润保护复核", exit_review: "退出复核" };

export function FundamentalBoardProject({ access, code, id }: { access: BoardAccess; code: "A1" | "A2"; id: string }) {
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const result = useQuery({
    queryKey: ["research-hypotheses", access.owner, id, "page", cursor],
    queryFn: ({ signal }) => fetchResearchHypotheses(access.token, id, cursor, signal),
    retry: false,
  });
  if (result.isPending) return <LoadingState>正在读取固定研究假设</LoadingState>;
  if (result.isError) return <ApiErrorAlert error={result.error} onRetry={() => void result.refetch()} />;
  const items = result.data.items.filter((item) => item.status === "active" && item.fundamental_plan?.mode === code);
  return <ContentLayout spacing="tight">
    {items.length ? <ul className="divide-y">{items.map((item) => <li key={item.id} className="flex flex-col gap-1 py-2">
      <InlineGroup>
        <Link href={`/research/projects/${id}?hypothesis=${item.id}#hypotheses`} className="font-medium underline underline-offset-4">{item.title}</Link>
        {item.fundamental_review ? <Badge variant={item.fundamental_review.state === "contested" ? "destructive" : "outline"}>{statuses[item.fundamental_review.state]}</Badge> : null}
      </InlineGroup>
      {item.fundamental_review?.blockers[0] ? <p className="text-sm text-muted-foreground">{item.fundamental_review.blockers[0]}</p> : null}
      {item.earnings_event?.first_disclosure_id ? <p className="text-sm text-muted-foreground">首次实质披露 {item.earnings_event.first_disclosure_id}</p> : null}
      {item.fundamental_plan?.mode === "A2" && item.fundamental_plan.assessment?.stage ? <p className="text-sm text-muted-foreground">产业阶段 {item.fundamental_plan.assessment.stage}</p> : null}
    </li>)}</ul> : <EmptyState title="当前页暂无有效的本策略假设"><ActionLink href={`/research/projects/${id}#hypotheses`}>打开项目研究假设</ActionLink></EmptyState>}
    {cursor || result.data.next_cursor ? <Pager label="研究假设" path={cursorPath} next={result.data.next_cursor} onChange={setCursor} disabled={result.isFetching} /> : null}
  </ContentLayout>;
}
