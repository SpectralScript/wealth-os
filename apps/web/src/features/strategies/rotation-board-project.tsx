"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Pager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { SectorRotationSummary } from "@/features/research/rotation-plan-summary";
import { fetchResearchHypotheses } from "@/lib/api/research-judgments";

import type { BoardAccess } from "./strategy-board-watch";

export function RotationBoardProject({ access, id }: { access: BoardAccess; id: string }) {
  const [cursor, setCursor] = useState("");
  const page = useQuery({
    queryKey: ["research-hypotheses", access.owner, id, "page", cursor],
    queryFn: ({ signal }) => fetchResearchHypotheses(access.token, id, cursor, signal),
    retry: false,
  });
  if (page.isPending) return <LoadingState>正在读取轮动截面</LoadingState>;
  if (page.isError) return <ApiErrorAlert error={page.error} onRetry={() => void page.refetch()} />;

  const items = page.data.items.filter((item) => item.status === "active" && item.rotation_review);
  return <div className="flex min-w-0 flex-col gap-3">
    {items.length ? <ul className="flex flex-col gap-4">{items.map((item) => item.rotation_review ? (
      <li key={item.id} className="flex min-w-0 flex-col gap-2">
        <Link href={`/research/projects/${id}?hypothesis=${item.id}#hypotheses`}
          className="w-fit text-sm font-medium underline underline-offset-4">{item.title}</Link>
        <SectorRotationSummary access={{ ...access, id, canManage: false }} versionId={item.id} review={item.rotation_review} />
      </li>
    ) : null)}</ul> : <EmptyState title="当前页暂无轮动截面">
      <Link className="underline" href={`/research/projects/${id}#hypotheses`}>进入研究项目登记截面</Link>
    </EmptyState>}
    {cursor || page.data.next_cursor ? <Pager cursor={cursor} next={page.data.next_cursor}
      onChange={setCursor} disabled={page.isFetching} /> : null}
  </div>;
}
