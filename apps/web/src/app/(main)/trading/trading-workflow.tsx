"use client";

import { useSearchParams } from "next/navigation";

import { MainShell } from "@/components/layout/main-shell";
import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { StatusPill } from "@/components/ui/status-pill";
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
      content: <PortfolioOverview accessToken={accessToken} />,
    },
    {
      value: "orders",
      label: "订单",
      description: "订单草稿、时间线和模拟订单",
      content: <OrderCenter accessToken={accessToken} />,
    },
    {
      value: "risk",
      label: "风险检查",
      description: "交易前阻断、警告和证据摘要",
      content: <RiskCenter accessToken={accessToken} />,
    },
  ];

  return (
    <MainShell>
      <section className="mb-6 rounded-lg border border-border bg-white/90 p-6 shadow-panel">
        <StatusPill tone="degraded">交易执行</StatusPill>
        <h1 className="mt-4 text-3xl font-semibold text-foreground">交易中心</h1>
        <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
          将组合、订单和风险检查合并到同一交易链路中，先看持仓与现金，再确认订单和风控结果。
        </p>
      </section>
      <WorkflowTabs activeTab={searchParams.get("tab")} defaultTab="portfolio" items={items} />
    </MainShell>
  );
}
