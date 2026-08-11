"use client";

import { usePathname } from "next/navigation";

import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { getWorkflowWorkspace } from "@/components/layout/workflow-routing";
import { workflowDefinitions } from "@/components/layout/workflow-definitions";
import { useSession } from "@/features/auth/session-context";
import {
  WealthOsTradingCenter,
  type WealthOsTradingWorkspace,
} from "@/features/trading/wealth-os-trading-center";

const legacyTradingTabs: Record<string, WealthOsTradingWorkspace> = {
  execution: "records",
  orders: "records",
  plans: "overview",
  portfolio: "positions",
};

export function TradingWorkflow() {
  const { accessToken, user } = useSession();
  const canManageCorporateActions =
    user?.roles.some((role) => role === "admin" || role === "trader") ?? false;
  const pathname = usePathname();
  const activeTab = getWorkflowWorkspace<WealthOsTradingWorkspace>(
    pathname,
    "trading",
    legacyTradingTabs,
  );
  const items: WorkflowTabItem[] = workflowDefinitions.trading.workspaces.map(
    (workspace) => ({
      ...workspace,
      content: (
        <WealthOsTradingCenter
          accessToken={accessToken}
          canManageCorporateActions={canManageCorporateActions}
          showIntro={false}
          workspace={workspace.value as WealthOsTradingWorkspace}
        />
      ),
    }),
  );

  return (
    <WorkflowTabs
      activeTab={activeTab}
      defaultTab={workflowDefinitions.trading.defaultWorkspace}
      header={{
        description: workflowDefinitions.trading.description,
        title: workflowDefinitions.trading.title,
      }}
      items={items}
    />
  );
}
