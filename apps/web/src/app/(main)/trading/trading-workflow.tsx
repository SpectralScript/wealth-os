"use client";

import { useSearchParams } from "next/navigation";

import { MainShell } from "@/components/layout/main-shell";
import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { useSession } from "@/features/auth/session-context";
import { TradingCenter } from "@/features/trading/trading-center";
import type { TradingWorkspace } from "@/types/trading";

const legacyTradingTabs: Record<string, TradingWorkspace> = {
  orders: "plans",
  portfolio: "positions",
};

function normalizeTradingTab(tab: string | null): TradingWorkspace | string | null {
  return tab ? legacyTradingTabs[tab] ?? tab : tab;
}

export function TradingWorkflow() {
  const { accessToken } = useSession();
  const searchParams = useSearchParams();

  const items: WorkflowTabItem[] = [
    {
      value: "overview",
      label: "交易概览",
      description: "资产、计划、执行和风险概况",
      content: <TradingCenter accessToken={accessToken} showIntro={false} workspace="overview" />,
    },
    {
      value: "positions",
      label: "账户与持仓",
      description: "账户资金、可用持仓和暴露结构",
      content: <TradingCenter accessToken={accessToken} showIntro={false} workspace="positions" />,
    },
    {
      value: "plans",
      label: "交易计划",
      description: "交易意图、预检查和人工确认",
      content: <TradingCenter accessToken={accessToken} showIntro={false} workspace="plans" />,
    },
    {
      value: "execution",
      label: "订单执行",
      description: "执行订单、执行连接和成交处理",
      content: <TradingCenter accessToken={accessToken} showIntro={false} workspace="execution" />,
    },
    {
      value: "records",
      label: "成交记录",
      description: "成交明细、事件时间线和复盘线索",
      content: <TradingCenter accessToken={accessToken} showIntro={false} workspace="records" />,
    },
    {
      value: "risk",
      label: "风控与安全",
      description: "检查记录、数据影响和安全状态",
      content: <TradingCenter accessToken={accessToken} showIntro={false} workspace="risk" />,
    },
  ];

  return (
    <MainShell>
      <WorkflowTabs
        activeTab={normalizeTradingTab(searchParams.get("tab"))}
        defaultTab="overview"
        header={{
          badge: "交易管理",
          description:
            "围绕账户持仓、交易计划、订单执行、成交记录和风控约束组织交易能力，让下单、执行和复盘使用一致、可追溯的交易事实。",
          title: "交易中心",
          tone: "degraded",
        }}
        items={items}
      />
    </MainShell>
  );
}
