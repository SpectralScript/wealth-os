"use client";

import { useSearchParams } from "next/navigation";

import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { useSession } from "@/features/auth/session-context";
import { DataCenter, type DataHubWorkspace } from "@/features/data/data-center";

export function DataWorkflow() {
  const { accessToken } = useSession();
  const searchParams = useSearchParams();

  const workspaces: Array<{
    value: DataHubWorkspace;
    label: string;
  }> = [
    {
      value: "overview",
      label: "数据项管理",
    },
    {
      value: "sources",
      label: "数据源管理",
    },
  ];
  const activeTab = searchParams.get("tab") === "quality" ? "overview" : searchParams.get("tab");

  const items: WorkflowTabItem[] = workspaces.map((workspace) => ({
    ...workspace,
    content: (
      <DataCenter
        accessToken={accessToken}
        showIntro={false}
        workspace={workspace.value}
      />
    ),
  }));

  return (
    <WorkflowTabs
      activeTab={activeTab}
      defaultTab="overview"
      header={{
        description:
          "统一管理数据项、数据源、同步任务和质量问题，确保研究、交易和复盘基于同一套可信数据。",
        title: "数据",
      }}
      items={items}
    />
  );
}
