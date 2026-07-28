"use client";

import { usePathname } from "next/navigation";

import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { getDataWorkflowPathState } from "@/components/layout/workflow-routing";
import { workflowDefinitions } from "@/components/layout/workflow-definitions";
import { useSession } from "@/features/auth/session-context";
import { DataCenter, type DataHubWorkspace } from "@/features/data/data-center";
import {
  DataProductCenter,
  type DataProductWorkspace,
} from "@/features/data/data-product-center";

export function DataWorkflow() {
  const { accessToken } = useSession();
  const pathname = usePathname();
  const { initialProductCode, initialProviderCode, workspace } =
    getDataWorkflowPathState(pathname);
  const activeTab = workspace;

  const items: WorkflowTabItem[] = workflowDefinitions.data.workspaces.map(
    (workspaceDefinition) => ({
      ...workspaceDefinition,
      content:
        workspaceDefinition.value === "sources" ? (
          <DataCenter
            accessToken={accessToken}
            initialProviderCode={initialProviderCode}
            showIntro={false}
            workspace={workspaceDefinition.value as DataHubWorkspace}
          />
        ) : (
          <DataProductCenter
            accessToken={accessToken}
            initialProductCode={initialProductCode}
            workspace={workspaceDefinition.value as DataProductWorkspace}
          />
        ),
    }),
  );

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
