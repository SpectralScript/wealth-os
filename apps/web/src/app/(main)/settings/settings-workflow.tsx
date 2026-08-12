"use client";

import { usePathname } from "next/navigation";

import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { getWorkflowWorkspace } from "@/components/layout/workflow-routing";
import { workflowDefinitions } from "@/components/layout/workflow-definitions";
import { useSession } from "@/features/auth/session-context";
import {
  WealthOsSettingsCenter,
  type WealthOsSettingsWorkspace,
} from "@/features/settings/wealth-os-settings-center";

export function SettingsWorkflow() {
  const { accessToken } = useSession();
  const pathname = usePathname();
  const activeTab = getWorkflowWorkspace<WealthOsSettingsWorkspace>(
    pathname,
    "settings",
  );

  const items: WorkflowTabItem[] = workflowDefinitions.settings.workspaces.map((workspace) => ({
    ...workspace,
    content: (
      <WealthOsSettingsCenter
        accessToken={accessToken}
        showIntro={false}
        workspace={workspace.value as WealthOsSettingsWorkspace}
      />
    ),
  }));

  return (
    <WorkflowTabs
      activeTab={activeTab}
      defaultTab={workflowDefinitions.settings.defaultWorkspace}
      header={{
        description: workflowDefinitions.settings.description,
        title: workflowDefinitions.settings.title,
      }}
      items={items}
    />
  );
}
