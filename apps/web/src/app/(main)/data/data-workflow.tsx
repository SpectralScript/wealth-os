"use client";

import { usePathname, useSearchParams } from "next/navigation";

import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { getDataWorkflowPathState } from "@/components/layout/workflow-routing";
import { workflowDefinitions } from "@/components/layout/workflow-definitions";
import { useSession } from "@/features/auth/session-context";
import { DataCenter, type DataHubWorkspace } from "@/features/data/data-center";

export function DataWorkflow() {
  const { accessToken } = useSession();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const { initialItemCode, initialProviderCode, workspace } = getDataWorkflowPathState(pathname);
  const initialDatasetCode = workspace === "items" ? searchParams.get("dataset") : null;
  const activeTab = workspace;

  const items: WorkflowTabItem[] = workflowDefinitions.data.workspaces.map((workspace) => ({
    ...workspace,
    content: (
      <DataCenter
        accessToken={accessToken}
        initialDatasetCode={initialDatasetCode}
        initialItemCode={initialItemCode}
        initialProviderCode={initialProviderCode}
        showIntro={false}
        workspace={workspace.value as DataHubWorkspace}
      />
    ),
  }));

  return (
    <WorkflowTabs
      activeTab={activeTab}
      defaultTab={workflowDefinitions.data.defaultWorkspace}
      header={{
        description: workflowDefinitions.data.description,
        title: workflowDefinitions.data.title,
      }}
      items={items}
    />
  );
}
