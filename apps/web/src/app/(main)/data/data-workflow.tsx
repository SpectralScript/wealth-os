"use client";

import { usePathname } from "next/navigation";

import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { useSession } from "@/features/auth/session-context";
import { DataCenter, type DataHubWorkspace } from "@/features/data/data-center";

export function DataWorkflow() {
  const { accessToken } = useSession();
  const pathname = usePathname();

  const workspaces: Array<{
    value: DataHubWorkspace;
    label: string;
  }> = [
    {
      value: "items",
      label: "数据项管理",
    },
    {
      value: "sources",
      label: "数据源管理",
    },
    {
      value: "runs",
      label: "同步与运行记录",
    },
  ];
  const { initialItemCode, initialProviderCode, workspace } = dataPathState(pathname);
  const activeTab = workspace;

  const items: WorkflowTabItem[] = workspaces.map((workspace) => ({
    ...workspace,
    content: (
      <DataCenter
        accessToken={accessToken}
        initialItemCode={initialItemCode}
        initialProviderCode={initialProviderCode}
        showIntro={false}
        workspace={workspace.value}
      />
    ),
  }));

  return (
    <WorkflowTabs
      activeTab={activeTab}
      defaultTab="items"
      header={{
        description:
          "统一管理数据项、数据源、同步任务和质量问题，确保研究、交易和复盘基于同一套可信数据。",
        title: "数据",
      }}
      items={items}
    />
  );
}

function dataPathState(pathname: string) {
  const segments = pathname.split("/").filter(Boolean);
  const workspace = segments[0] === "data" ? segments[1] ?? null : null;
  return {
    initialItemCode: workspace === "items" ? segments[2] ?? null : null,
    initialProviderCode: workspace === "sources" ? segments[2] ?? null : null,
    workspace,
  };
}
