"use client";

import { usePathname, useSearchParams } from "next/navigation";

import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { getWorkflowWorkspace } from "@/components/layout/workflow-routing";
import { workflowDefinitions } from "@/components/layout/workflow-definitions";
import { useSession } from "@/features/auth/session-context";
import { ResearchCenter, type ResearchWorkspace } from "@/features/research/research-center";

const legacyResearchTabs: Record<string, ResearchWorkspace> = {
  backtests: "strategy-validation",
  instruments: "instrument-pool",
  markets: "market-rules",
  news: "event-radar",
  securities: "instrument-pool",
  strategies: "strategy-validation",
  watchlists: "instrument-pool",
};

export function ResearchWorkflow() {
  const { accessToken } = useSession();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const initialSignalId = searchParams.get("signal_id");
  const activeTab = getWorkflowWorkspace<ResearchWorkspace>(
    pathname,
    "research",
    legacyResearchTabs,
  );

  const items: WorkflowTabItem[] = workflowDefinitions.research.workspaces.map(
    (workspace) => ({
      ...workspace,
      content: (
        <ResearchCenter
          accessToken={accessToken}
          initialSignalId={initialSignalId}
          showIntro={false}
          workspace={workspace.value as ResearchWorkspace}
        />
      ),
    }),
  );

  return (
    <WorkflowTabs
      activeTab={activeTab}
      defaultTab={workflowDefinitions.research.defaultWorkspace}
      header={{
        description: workflowDefinitions.research.description,
        title: workflowDefinitions.research.title,
      }}
      items={items}
    />
  );
}
