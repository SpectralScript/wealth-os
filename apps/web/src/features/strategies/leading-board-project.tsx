"use client";

import { ActionLink } from "@/components/layout/action-link";
import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { LeadingMomentumSummary } from "@/features/research/leading-plan-summary";
import { fetchResearchHypotheses, type LeadingReview } from "@/lib/api/research-judgments";

import type { BoardAccess } from "./strategy-board-watch";

export function LeadingBoardProject({ access, id, shape }: { access: BoardAccess; id: string; shape: LeadingReview["shape"] }) {
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const page = useQuery({
    queryKey: ["research-hypotheses", access.owner, id, "page", cursor],
    queryFn: ({ signal }) => fetchResearchHypotheses(access.token, id, cursor, signal),
    retry: false,
  });
  if (page.isPending) return <LoadingState>正在读取主线研究</LoadingState>;
  if (page.isError) return <ApiErrorAlert error={page.error} onRetry={() => void page.refetch()} />;

  const active = page.data.items.filter((item) => item.status === "active" && item.leading_review?.shape === shape);
  return <ContentLayout spacing="compact">
    {active.length ? <ul className="flex min-w-0 flex-col gap-4">{active.map((item) => item.leading_review ? (
      <li key={item.id} className="flex min-w-0 flex-col gap-2">
        <Link href={`/research/projects/${id}?hypothesis=${item.id}#hypotheses`}
          className="w-fit text-sm font-medium underline underline-offset-4">{item.title}</Link>
        <LeadingMomentumSummary access={{ ...access, id, canManage: false }} versionId={item.id} review={item.leading_review} />
      </li>
    ) : null)}</ul> : <EmptyState title="暂无该形态的已保存研究">
      <ActionLink href={`/research/projects/${id}#hypotheses`}>进入研究项目登记截面</ActionLink>
    </EmptyState>}
    {cursor || page.data.next_cursor ? <Pager label="研究假设" path={cursorPath} next={page.data.next_cursor}
      onChange={setCursor} disabled={page.isFetching} /> : null}
  </ContentLayout>;
}
