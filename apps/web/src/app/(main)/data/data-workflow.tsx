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
    description: string;
  }> = [
    {
      value: "overview",
      label: "数据概览",
      description: "覆盖范围、可用状态和质量概况",
    },
    {
      value: "sources",
      label: "数据源管理",
      description: "连接配置、主备来源和健康状态",
    },
    {
      value: "sync",
      label: "数据同步",
      description: "数据初始化、按需同步和任务记录",
    },
    {
      value: "quality",
      label: "质量监控",
      description: "待处理问题、严重级别和影响范围",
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
            "围绕数据集、数据源、同步任务和质量问题组织 DataHub 能力，让研究、交易和复盘使用一致、可追溯的数据。",
          title: "数据中心",
          tone: "degraded",
        }}
        items={items}
      />
    </MainShell>
  );
}
