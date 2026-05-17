"use client";

import { useSearchParams } from "next/navigation";

import { MainShell } from "@/components/layout/main-shell";
import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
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
      content: <ReviewCenter accessToken={accessToken} showIntro={false} />,
    },
    {
      value: "performance",
      label: "收益归因",
      description: "组合表现和交易结果归因",
      content: <ReviewCenter accessToken={accessToken} showIntro={false} />,
    },
  ];

  return (
    <MainShell>
      <WorkflowTabs
        activeTab={searchParams.get("tab")}
        defaultTab="daily"
        header={{
          badge: "收盘复盘",
          description: "将每日复盘、单笔交易复盘和收益归因放在同一个收盘后工作区中，便于沉淀交易判断。",
          title: "复盘中心",
          tone: "ok",
        }}
        items={items}
      />
    </MainShell>
  );
}
