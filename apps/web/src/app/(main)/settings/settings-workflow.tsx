"use client";

import { useSearchParams } from "next/navigation";

import { MainShell } from "@/components/layout/main-shell";
import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { StatusPill } from "@/components/ui/status-pill";
import { SessionManagement } from "@/features/auth/session-management";
import { useSession } from "@/features/auth/session-context";
import { BrokerStatus } from "@/features/brokers/broker-status";
import { SystemStatus } from "@/features/system/system-status";

export function SettingsWorkflow() {
  const { accessToken } = useSession();
  const searchParams = useSearchParams();

  const items: WorkflowTabItem[] = [
    {
      value: "brokers",
      label: "交易账户",
      description: "券商连接、实盘状态和交易保护",
      content: <BrokerStatus accessToken={accessToken} />,
    },
    {
      value: "system",
      label: "系统状态",
      description: "服务可用性、数据保存和备份保护",
      content: <SystemStatus accessToken={accessToken} />,
    },
    {
      value: "sessions",
      label: "会话管理",
      description: "登录设备和本地会话安全",
      content: <SessionManagement />,
    },
  ];

  return (
    <MainShell>
      <section className="mb-6 rounded-lg border border-border bg-white/90 p-6 shadow-panel">
        <StatusPill tone="neutral">系统设置</StatusPill>
        <h1 className="mt-4 text-3xl font-semibold text-foreground">设置中心</h1>
        <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
          将交易账户、系统运行状态和登录会话集中管理，把低频配置从日常交易页面中分离出来。
        </p>
      </section>
      <WorkflowTabs activeTab={searchParams.get("tab")} defaultTab="brokers" items={items} />
    </MainShell>
  );
}
