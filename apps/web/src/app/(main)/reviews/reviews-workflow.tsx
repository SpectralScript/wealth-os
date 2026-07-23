"use client";

import { usePathname, useSearchParams } from "next/navigation";

import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { getWorkflowWorkspace } from "@/components/layout/workflow-routing";
import { workflowDefinitions } from "@/components/layout/workflow-definitions";
import { useSession } from "@/features/auth/session-context";
import { ReviewCenter, type ReviewWorkspace } from "@/features/review/review-center";

export function ReviewsWorkflow() {
  const { accessToken } = useSession();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const items: WorkflowTabItem[] = workflowDefinitions.reviews.workspaces.map((workspace) => ({
    ...workspace,
    content: (
      <ReviewCenter
        accessToken={accessToken}
        initialTradeId={workspace.value === "trades" ? searchParams.get("trade_id") : null}
        showIntro={false}
        workspace={workspace.value as ReviewWorkspace}
      />
    ),
  }));

  return (
    <WorkflowTabs
      activeTab={getWorkflowWorkspace<ReviewWorkspace>(pathname, "reviews")}
      defaultTab={workflowDefinitions.reviews.defaultWorkspace}
      header={{
        description: workflowDefinitions.reviews.description,
        title: workflowDefinitions.reviews.title,
      }}
      items={items}
    />
  );
}
