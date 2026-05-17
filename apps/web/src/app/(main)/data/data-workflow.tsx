"use client";

import { useSearchParams } from "next/navigation";

import { MainShell } from "@/components/layout/main-shell";
import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { useSession } from "@/features/auth/session-context";
import { DataCenter } from "@/features/data/data-center";
import { MarketDataOverview } from "@/features/market-data/market-data-overview";

export function DataWorkflow() {
  const { accessToken } = useSession();
  const searchParams = useSearchParams();

  const items: WorkflowTabItem[] = [
    {
      value: "sync",
      label: "行情同步",
      description: "数据源配置、手动同步和初次同步",
      content: <DataCenter accessToken={accessToken} showIntro={false} />,
    },
    {
      value: "quality",
      label: "行情维护",
      description: "日 K 更新、质量结果和异常提醒",
      content: <MarketDataOverview accessToken={accessToken} showIntro={false} />,
    },
  ];

  return (
    <MainShell>
      <WorkflowTabs
        activeTab={searchParams.get("tab")}
        defaultTab="sync"
        header={{
          badge: "数据准备",
          description:
            "将行情同步、数据源配置、日 K 更新和质量提醒集中到数据工作流中，保障研究、交易和复盘读取一致数据。",
          title: "数据中心",
          tone: "degraded",
        }}
        items={items}
      />
    </MainShell>
  );
}
