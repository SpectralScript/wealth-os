"use client";

import { usePathname, useSearchParams } from "next/navigation";

import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { getWorkflowWorkspace } from "@/components/layout/workflow-routing";
import { useSession } from "@/features/auth/session-context";
import { ReviewCenter, type ReviewWorkspace } from "@/features/review/review-center";

export function ReviewsWorkflow() {
  const { accessToken } = useSession();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const workspaces: Array<{
    value: ReviewWorkspace;
    label: string;
    description: string;
  }> = [
    {
      value: "overview",
      label: "复盘总览",
      description: "覆盖情况、绩效摘要和待闭环事项",
    },
    {
      value: "journal",
      label: "每日复盘",
      description: "市场判断、执行纪律和改进动作",
    },
    {
      value: "trades",
      label: "交易归因",
      description: "成交复盘、执行偏差和错误沉淀",
    },
    {
      value: "performance",
      label: "绩效分析",
      description: "绩效归因、费用拆解和周期总结",
    },
  ];

  const items: WorkflowTabItem[] = workspaces.map((workspace) => ({
    ...workspace,
    content: (
      <ReviewCenter
        accessToken={accessToken}
        initialTradeId={workspace.value === "trades" ? searchParams.get("trade_id") : null}
        showIntro={false}
        workspace={workspace.value}
      />
    ),
  }));

  return (
    <WorkflowTabs
      activeTab={getWorkflowWorkspace<ReviewWorkspace>(pathname, "reviews")}
      defaultTab="overview"
      header={{
        description:
          "统一管理每日复盘、交易归因、绩效分析和周期总结，让收益结果、行为证据和改进动作能够闭环。",
        title: "复盘",
      }}
      items={items}
    />
  );
}
