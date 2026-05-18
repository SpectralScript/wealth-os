"use client";

import { useSearchParams } from "next/navigation";

import { MainShell } from "@/components/layout/main-shell";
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
      label: "数据概览",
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
    <MainShell>
      <WorkflowTabs
        activeTab={searchParams.get("tab")}
        defaultTab="overview"
        header={{
          badge: "数据治理",
          description:
            "围绕数据维度、数据源、同步任务和质量问题组织 DataHub 能力，让研究、交易和复盘使用一致、可追溯的数据。",
          title: "数据中心",
          tone: "degraded",
        }}
        items={items}
      />
    </MainShell>
  );
}
