"use client";

import { usePathname } from "next/navigation";

import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { getWorkflowWorkspace } from "@/components/layout/workflow-routing";
import { workflowDefinitions } from "@/components/layout/workflow-definitions";
import { useSession } from "@/features/auth/session-context";
import { SettingsCenter, type SettingsWorkspace } from "@/features/settings/settings-center";

const legacySettingsTabs: Record<string, SettingsWorkspace> = {
  accounts: "trading-access",
  brokers: "trading-access",
  identity: "account-security",
  sessions: "account-security",
};

export function SettingsWorkflow() {
  const { accessToken } = useSession();
  const pathname = usePathname();
  const activeTab = getWorkflowWorkspace<SettingsWorkspace>(
    pathname,
    "settings",
    legacySettingsTabs,
  );

  const items: WorkflowTabItem[] = workflowDefinitions.settings.workspaces.map((workspace) => ({
    ...workspace,
    content: (
      <SettingsCenter
        accessToken={accessToken}
        showIntro={false}
        workspace={workspace.value as SettingsWorkspace}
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
