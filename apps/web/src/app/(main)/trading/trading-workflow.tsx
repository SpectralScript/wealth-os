"use client";

import { useSearchParams } from "next/navigation";

import { MainShell } from "@/components/layout/main-shell";
import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { useSession } from "@/features/auth/session-context";
import { OrderCenter } from "@/features/orders/order-center";
import { PortfolioOverview } from "@/features/portfolio/portfolio-overview";
import { RiskCenter } from "@/features/risk/risk-center";

export function TradingWorkflow() {
  const { accessToken } = useSession();
  const searchParams = useSearchParams();

  const items: WorkflowTabItem[] = [
    {
      value: "portfolio",
      label: "组合",
      description: "持仓、现金和暴露分析",
      content: <PortfolioOverview accessToken={accessToken} showIntro={false} />,
    },
    {
      value: "orders",
      label: "订单",
      description: "订单草稿、时间线和模拟订单",
      content: <OrderCenter accessToken={accessToken} showIntro={false} />,
    },
    {
      value: "risk",
      label: "风险检查",
      description: "交易前阻断、警告和证据摘要",
      content: <RiskCenter accessToken={accessToken} showIntro={false} />,
    },
  ];

  return (
    <MainShell>
      <WorkflowTabs
        activeTab={searchParams.get("tab")}
        defaultTab="portfolio"
        header={{
          badge: "交易执行",
          description: "将组合、订单和风险检查合并到同一交易链路中，先看持仓与现金，再确认订单和风控结果。",
          title: "交易中心",
          tone: "degraded",
        }}
        items={items}
      />
    </MainShell>
  );
}
