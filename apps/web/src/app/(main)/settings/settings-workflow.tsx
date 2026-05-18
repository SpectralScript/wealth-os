"use client";

import { useSearchParams } from "next/navigation";

import { MainShell } from "@/components/layout/main-shell";
import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { useSession } from "@/features/auth/session-context";
import { SettingsCenter, type SettingsWorkspace } from "@/features/settings/settings-center";

export function SettingsWorkflow() {
  const { accessToken } = useSession();
  const searchParams = useSearchParams();
  const activeTab = normalizeSettingsTab(searchParams.get("tab"));

  const workspaces: Array<{
    value: SettingsWorkspace;
    label: string;
    description: string;
  }> = [
    {
      value: "overview",
      label: "设置概览",
      description: "账户安全、交易接入和系统运行的统一状态",
    },
    {
      value: "account-security",
      label: "账户安全",
      description: "用户身份、角色权限和登录会话",
    },
    {
      value: "trading-access",
      label: "交易接入",
      description: "账本账户、券商连接和交易保护",
    },
    {
      value: "system",
      label: "系统运行",
      description: "服务可用性、数据保存和备份保护",
    },
  ];

  const items: WorkflowTabItem[] = workspaces.map((workspace) => ({
    ...workspace,
    content: (
      <SettingsCenter
        accessToken={accessToken}
        showIntro={false}
        workspace={workspace.value}
      />
    ),
  }));

  return (
    <MainShell>
      <WorkflowTabs
        activeTab={activeTab}
        defaultTab="overview"
        header={{
          badge: "设置治理",
          description: "围绕账户安全、交易接入和系统运行组织低频高影响配置，先看整体状态，再处理身份、连接和可用性问题。",
          title: "设置中心",
          tone: "neutral",
        }}
        items={items}
      />
    </MainShell>
  );
}

function normalizeSettingsTab(tab: string | null) {
  if (tab === "identity" || tab === "sessions") {
    return "account-security";
  }
  if (tab === "accounts" || tab === "brokers") {
    return "trading-access";
  }
  return tab;
}
