"use client";

import { useSearchParams } from "next/navigation";

import { MainShell } from "@/components/layout/main-shell";
import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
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
      content: <BrokerStatus accessToken={accessToken} showIntro={false} />,
    },
    {
      value: "system",
      label: "系统状态",
      description: "服务可用性、数据保存和备份保护",
      content: <SystemStatus accessToken={accessToken} showIntro={false} />,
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
      <WorkflowTabs
        activeTab={searchParams.get("tab")}
        defaultTab="brokers"
        header={{
          badge: "系统设置",
          description: "将交易账户、系统运行状态和登录会话集中管理，把低频配置从日常交易页面中分离出来。",
          title: "设置中心",
          tone: "neutral",
        }}
        items={items}
      />
    </MainShell>
  );
}
