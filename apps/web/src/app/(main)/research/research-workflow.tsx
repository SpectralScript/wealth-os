"use client";

import { usePathname, useSearchParams } from "next/navigation";

import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { getWorkflowWorkspace } from "@/components/layout/workflow-routing";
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

export function ResearchWorkflow() {
  const { accessToken } = useSession();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const initialSignalId = searchParams.get("signal_id");
  const activeTab = getWorkflowWorkspace<ResearchWorkspace>(
    pathname,
    "research",
    legacyResearchTabs,
  );

  const items: WorkflowTabItem[] = [
    {
      value: "overview",
      label: "研究概览",
      description: "覆盖范围、待处理线索和验证概况",
      content: (
        <ResearchCenter
          accessToken={accessToken}
          initialSignalId={initialSignalId}
          showIntro={false}
          workspace="overview"
        />
      ),
    },
    {
      value: "market-rules",
      label: "市场规则",
      description: "交易日历、交易时段和规则版本",
      content: (
        <ResearchCenter
          accessToken={accessToken}
          initialSignalId={initialSignalId}
          showIntro={false}
          workspace="market-rules"
        />
      ),
    },
    {
      value: "data-context",
      label: "数据证据",
      description: "宏观、资金流、来源修订和质量问题",
      content: (
        <ResearchCenter
          accessToken={accessToken}
          initialSignalId={initialSignalId}
          showIntro={false}
          workspace="data-context"
        />
      ),
    },
    {
      value: "instrument-pool",
      label: "标的管理",
      description: "标的画像、数据状态和观察清单",
      content: (
        <ResearchCenter
          accessToken={accessToken}
          initialSignalId={initialSignalId}
          showIntro={false}
          workspace="instrument-pool"
        />
      ),
    },
    {
      value: "event-radar",
      label: "事件监测",
      description: "新闻公告、事件重要性和影响范围",
      content: (
        <ResearchCenter
          accessToken={accessToken}
          initialSignalId={initialSignalId}
          showIntro={false}
          workspace="event-radar"
        />
      ),
    },
    {
      value: "signal-desk",
      label: "信号管理",
      description: "策略信号、处理状态和交易候选",
      content: (
        <ResearchCenter
          accessToken={accessToken}
          initialSignalId={initialSignalId}
          showIntro={false}
          workspace="signal-desk"
        />
      ),
    },
    {
      value: "strategy-validation",
      label: "策略验证",
      description: "策略版本、运行记录和回测验证",
      content: (
        <ResearchCenter
          accessToken={accessToken}
          initialSignalId={initialSignalId}
          showIntro={false}
          workspace="strategy-validation"
        />
      ),
    },
  ];

  return (
    <WorkflowTabs
      activeTab={activeTab}
      defaultTab="overview"
      header={{
        description:
          "统一管理市场规则、标的范围、事件线索、策略信号和验证结果，让研究判断有依据、可追溯。",
        title: "研究",
      }}
      items={items}
    />
  );
}
