"use client";

import { usePathname, useSearchParams } from "next/navigation";

import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { getWorkflowWorkspace } from "@/components/layout/workflow-routing";
import { useSession } from "@/features/auth/session-context";
import { TradingCenter } from "@/features/trading/trading-center";
import type { TradingWorkspace } from "@/types/trading";

const legacyTradingTabs: Record<string, TradingWorkspace> = {
  orders: "plans",
  portfolio: "positions",
};

export function TradingWorkflow() {
  const { accessToken, user } = useSession();
  const canManageCorporateActions =
    user?.roles.some((role) => role === "admin" || role === "trader") ?? false;
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const activeTab = getWorkflowWorkspace<TradingWorkspace>(
    pathname,
    "trading",
    legacyTradingTabs,
  );
  const initialDraftSource =
    activeTab === "plans"
      ? {
          limitPrice: searchParams.get("limit_price"),
          market: searchParams.get("market"),
          quantity: searchParams.get("quantity"),
          side: searchParams.get("side"),
          sourceId: searchParams.get("source_id"),
          sourceType: searchParams.get("source_type"),
          symbol: searchParams.get("symbol"),
        }
      : undefined;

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
      content: (
        <TradingCenter
          accessToken={accessToken}
          canManageCorporateActions={canManageCorporateActions}
          showIntro={false}
          workspace="positions"
        />
      ),
    },
    {
      value: "rebalance",
      label: "目标与再平衡",
      description: "目标权重版本、调仓建议和订单草稿",
      content: <TradingCenter accessToken={accessToken} showIntro={false} workspace="rebalance" />,
    },
    {
      value: "plans",
      label: "交易计划",
      description: "交易意图、预检查和人工确认",
      content: (
        <TradingCenter
          accessToken={accessToken}
          initialDraftSource={initialDraftSource}
          showIntro={false}
          workspace="plans"
        />
      ),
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
    <WorkflowTabs
      activeTab={activeTab}
      defaultTab="overview"
      header={{
        description:
          "统一管理账户与持仓、交易计划、订单执行、成交记录和风险约束，让交易动作先检查、再确认、可追溯。",
        title: "交易",
      }}
      items={items}
    />
  );
}
