"use client";

import { usePathname, useSearchParams } from "next/navigation";

import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { getWorkflowWorkspace } from "@/components/layout/workflow-routing";
import { workflowDefinitions } from "@/components/layout/workflow-definitions";
import { useSession } from "@/features/auth/session-context";
import { TradingCenter } from "@/features/trading/trading-center";
import type { TradingWorkspace } from "@/types/trading";

const legacyTradingTabs: Record<string, TradingWorkspace> = {
  orders: "plans",
  portfolio: "positions",
};

export function TradingWorkflow() {
  const { accessToken, user } = useSession();
  const canManageCorporateActions =
    user?.roles.some((role) => role === "admin" || role === "trader") ?? false;
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const activeTab = getWorkflowWorkspace<TradingWorkspace>(
    pathname,
    "trading",
    legacyTradingTabs,
  );
  const initialDraftSource =
    activeTab === "plans"
      ? {
          limitPrice: searchParams.get("limit_price"),
          market: searchParams.get("market"),
          quantity: searchParams.get("quantity"),
          side: searchParams.get("side"),
          sourceId: searchParams.get("source_id"),
          sourceType: searchParams.get("source_type"),
          symbol: searchParams.get("symbol"),
        }
      : undefined;

  const items: WorkflowTabItem[] = workflowDefinitions.trading.workspaces.map(
    (workspace) => ({
      ...workspace,
      content: (
        <TradingCenter
          accessToken={accessToken}
          canManageCorporateActions={canManageCorporateActions}
          initialDraftSource={workspace.value === "plans" ? initialDraftSource : undefined}
          showIntro={false}
          workspace={workspace.value as TradingWorkspace}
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
