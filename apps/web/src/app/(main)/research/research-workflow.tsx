"use client";

import { useSearchParams } from "next/navigation";

import { MainShell } from "@/components/layout/main-shell";
import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { useSession } from "@/features/auth/session-context";
import { ResearchCenter, type ResearchWorkspace } from "@/features/research/research-center";

const legacyResearchTabs: Record<string, ResearchWorkspace> = {
  backtests: "strategy-validation",
  instruments: "instrument-pool",
  markets: "market-rules",
  news: "event-radar",
  securities: "instrument-pool",
  strategies: "strategy-validation",
  watchlists: "instrument-pool",
};

function normalizeResearchTab(tab: string | null): ResearchWorkspace | string | null {
  return tab ? legacyResearchTabs[tab] ?? tab : tab;
}

export function ResearchWorkflow() {
  const { accessToken } = useSession();
  const searchParams = useSearchParams();

  const items: WorkflowTabItem[] = [
    {
      value: "overview",
      label: "研究概览",
      description: "覆盖范围、待处理线索和验证概况",
      content: <ResearchCenter accessToken={accessToken} showIntro={false} workspace="overview" />,
    },
    {
      value: "market-rules",
      label: "市场规则",
      description: "交易日历、交易时段和规则版本",
      content: (
        <ResearchCenter accessToken={accessToken} showIntro={false} workspace="market-rules" />
      ),
    },
    {
      value: "instrument-pool",
      label: "标的管理",
      description: "标的画像、数据状态和观察清单",
      content: (
        <ResearchCenter accessToken={accessToken} showIntro={false} workspace="instrument-pool" />
      ),
    },
    {
      value: "event-radar",
      label: "事件监测",
      description: "新闻公告、事件重要性和影响范围",
      content: (
        <ResearchCenter accessToken={accessToken} showIntro={false} workspace="event-radar" />
      ),
    },
    {
      value: "signal-desk",
      label: "信号管理",
      description: "策略信号、处理状态和交易候选",
      content: (
        <ResearchCenter accessToken={accessToken} showIntro={false} workspace="signal-desk" />
      ),
    },
    {
      value: "strategy-validation",
      label: "策略验证",
      description: "策略版本、运行记录和回测验证",
      content: (
        <ResearchCenter
          accessToken={accessToken}
          showIntro={false}
          workspace="strategy-validation"
        />
      ),
    },
  ];

  return (
    <MainShell>
      <WorkflowTabs
        activeTab={normalizeResearchTab(searchParams.get("tab"))}
        defaultTab="overview"
        header={{
          badge: "投资研究",
          description:
            "围绕市场规则、标的画像、事件监测、信号管理和策略验证组织投研流程，让研究判断保持一致、可追溯。",
          title: "研究中心",
          tone: "degraded",
        }}
        items={items}
      />
    </MainShell>
  );
}
