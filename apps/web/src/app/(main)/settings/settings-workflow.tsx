"use client";

import { usePathname } from "next/navigation";

import { WorkflowTabs, type WorkflowTabItem } from "@/components/layout/workflow-tabs";
import { getWorkflowWorkspace } from "@/components/layout/workflow-routing";
import { useSession } from "@/features/auth/session-context";
import { SettingsCenter, type SettingsWorkspace } from "@/features/settings/settings-center";

const legacySettingsTabs: Record<string, SettingsWorkspace> = {
  accounts: "trading-access",
  brokers: "trading-access",
  identity: "account-security",
  sessions: "account-security",
};

export function SettingsWorkflow() {
  const { accessToken } = useSession();
  const pathname = usePathname();
  const activeTab = getWorkflowWorkspace<SettingsWorkspace>(
    pathname,
    "settings",
    legacySettingsTabs,
  );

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
    <WorkflowTabs
      activeTab={activeTab}
      defaultTab="overview"
      header={{
        description: "统一管理账户安全、交易接入和系统运行等高影响配置，先看整体状态，再处理身份、连接和可用性问题。",
        title: "设置",
      }}
      items={items}
    />
  );
}
