"use client";

import { useSearchParams } from "next/navigation";

import { MainShell } from "@/components/layout/main-shell";
import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { StatusPill } from "@/components/ui/status-pill";
import { useSession } from "@/features/auth/session-context";
import { ReviewCenter } from "@/features/review/review-center";

export function ReviewsWorkflow() {
  const { accessToken } = useSession();
  const searchParams = useSearchParams();

  const items: WorkflowTabItem[] = [
    {
      value: "daily",
      label: "复盘记录",
      description: "每日复盘、单笔复盘和历史记录",
      content: <ReviewCenter accessToken={accessToken} />,
    },
    {
      value: "performance",
      label: "收益归因",
      description: "组合表现和交易结果归因",
      content: <ReviewCenter accessToken={accessToken} />,
    },
  ];

  return (
    <MainShell>
      <section className="mb-6 rounded-lg border border-border bg-white/90 p-6 shadow-panel">
        <StatusPill tone="ok">收盘复盘</StatusPill>
        <h1 className="mt-4 text-3xl font-semibold text-foreground">复盘中心</h1>
        <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
          将每日复盘、单笔交易复盘和收益归因放在同一个收盘后工作区中，便于沉淀交易判断。
        </p>
      </section>
      <WorkflowTabs activeTab={searchParams.get("tab")} defaultTab="daily" items={items} />
    </MainShell>
  );
}
