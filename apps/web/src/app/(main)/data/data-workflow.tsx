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
      label: "数据项目",
    },
    {
      value: "sources",
      label: "数据源管理",
    },
    {
      value: "sync",
      label: "数据同步",
    },
    {
      value: "quality",
      label: "质量监控",
    },
  ];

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
      activeTab={searchParams.get("tab")}
      defaultTab="overview"
      header={{
        description:
          "统一管理数据项目、数据源、同步任务和质量问题，确保研究、交易和复盘使用同一套可信数据。",
        title: "数据",
      }}
      items={items}
    />
  );
}
