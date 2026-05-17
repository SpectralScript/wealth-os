"use client";

import { useSearchParams } from "next/navigation";

import { MainShell } from "@/components/layout/main-shell";
import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { StatusPill } from "@/components/ui/status-pill";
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
      content: <DataCenter accessToken={accessToken} />,
    },
    {
      value: "quality",
      label: "行情维护",
      description: "日 K 更新、质量结果和异常提醒",
      content: <MarketDataOverview accessToken={accessToken} />,
    },
  ];

  return (
    <MainShell>
      <section className="mb-6 rounded-lg border border-border bg-white/90 p-6 shadow-panel">
        <StatusPill tone="degraded">数据准备</StatusPill>
        <h1 className="mt-4 text-3xl font-semibold text-foreground">数据中心</h1>
        <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
          将行情同步、数据源配置、日 K 更新和质量提醒集中到数据工作流中，保障研究、交易和复盘读取一致数据。
        </p>
      </section>
      <WorkflowTabs activeTab={searchParams.get("tab")} defaultTab="sync" items={items} />
    </MainShell>
  );
}
