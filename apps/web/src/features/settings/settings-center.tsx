"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { PageIntroCard } from "@/components/layout/page-intro-card";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Card, CardContent } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { useNotifications } from "@/components/ui/notification";
import { StatusPill } from "@/components/ui/status-pill";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { revokeSession } from "@/lib/api/auth";
import { fetchSettingsOverview } from "@/lib/api/settings";
import type { SessionRead } from "@/types/auth";
import type { SettingsOverviewRead } from "@/types/settings";

import { SettingsAccountPanel } from "./settings-account-panel";
import { SettingsBrokerPanel } from "./settings-broker-panel";
import { SettingsFxPanel } from "./settings-fx-panel";
import { SettingsIdentityPanel } from "./settings-identity-panel";
import { SettingsOverviewPanel } from "./settings-overview-panel";
import { SettingsSessionPanel } from "./settings-session-panel";
import { SettingsSystemPanel } from "./settings-system-panel";
import { SettingsWorkspaceFrame } from "./settings-workspace-frame";

type LoadState =
  | { status: "idle"; error?: undefined }
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

export type SettingsWorkspace =
  | "overview"
  | "account-security"
  | "trading-access"
  | "system";

type SettingsCenterProps = {
  accessToken: string | null;
  showIntro?: boolean;
  workspace?: SettingsWorkspace;
};

export function SettingsCenter({
  accessToken,
  showIntro = true,
  workspace = "overview",
}: SettingsCenterProps) {
  const router = useRouter();
  const { notify } = useNotifications();
  const { currentRefreshTokenHint, signOut } = useSession();
  const [overview, setOverview] = useState<SettingsOverviewRead | null>(null);
  const [state, setState] = useState<LoadState>({ status: "idle" });
  const [revokingId, setRevokingId] = useState<string | null>(null);
  const [isRefreshing, setIsRefreshing] = useState(false);

  const loadOverview = useCallback(async () => {
    if (!accessToken) {
      setState({ status: "idle" });
      setOverview(null);
      return false;
    }

    setState((current) => (current.status === "ready" ? current : { status: "loading" }));
    try {
      const snapshot = await fetchSettingsOverview(accessToken);
      setOverview(snapshot);
      setState({ status: "ready" });
      return true;
    } catch (error: unknown) {
      setState({
        status: "error",
        error: error instanceof Error ? error.message : "设置数据加载失败。",
      });
      return false;
    }
  }, [accessToken]);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  async function handleRefresh() {
    setIsRefreshing(true);
    try {
      const refreshed = await loadOverview();
      if (refreshed) {
        notify({ message: "设置状态已刷新。", variant: "success" });
      }
    } finally {
      setIsRefreshing(false);
    }
  }

  async function handleRevokeSession(session: SessionRead) {
    if (!accessToken) {
      return;
    }

    setRevokingId(session.id);
    try {
      await revokeSession(accessToken, session.id);
      if (session.refresh_token_hint === currentRefreshTokenHint) {
        await signOut();
        router.replace("/login");
        return;
      }
      await loadOverview();
      notify({ message: "登录会话已撤销。", variant: "success" });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "撤销会话失败。",
        variant: "error",
      });
    } finally {
      setRevokingId(null);
    }
  }

  if (!accessToken) {
    return (
      <Card>
        <CardContent className="p-6">
          <LoginRequiredState>请先登录后查看设置。</LoginRequiredState>
        </CardContent>
      </Card>
    );
  }

  return (
    <section className="flex flex-col gap-6">
      {showIntro ? (
        <PageIntroCard
          actionItems={[
            { href: "/settings/trading-access", label: "进入交易接入" },
            { href: "/settings/account-security", label: "查看账户安全" },
            { href: "/settings/system", label: "检查系统运行" },
          ]}
          actionsLabel="设置快捷入口"
          aside={overview ? (
            <div className="flex flex-col items-start gap-2 lg:items-end">
              <StatusPill tone={overview.summary.system_issue_count > 0 ? "degraded" : "ok"}>
                {overview.summary.system_issue_count} 个运行事项
              </StatusPill>
              <StatusPill tone={overview.summary.emergency_stop_active ? "failed" : "ok"}>
                {overview.summary.emergency_stop_active ? "紧急停止已启用" : "交易保护正常"}
              </StatusPill>
            </div>
          ) : null}
          description="统一管理账户安全、交易接入和系统运行等高影响配置，让身份、连接和可用性状态清晰可审计。"
          title="设置"
        />
      ) : null}

      {workspace === "overview" ? (
        <SettingsWorkspaceFrame
          badge={
            overview ? (
              <StatusPill tone={overview.summary.system_issue_count > 0 ? "degraded" : "ok"}>
                {overview.summary.system_issue_count} 个运行事项
              </StatusPill>
            ) : null
          }
          description="按管理域统一呈现账户安全、交易接入和系统运行状态。"
          title="设置概览"
        >
          <SettingsOverviewPanel overview={overview} />
        </SettingsWorkspaceFrame>
      ) : null}

      {workspace === "account-security" ? (
        <SettingsWorkspaceFrame
          badge={
            overview ? (
              <StatusPill tone={overview.user.is_active ? "ok" : "failed"}>
                {overview.user.is_active ? "账号正常" : "账号停用"}
              </StatusPill>
            ) : null
          }
          description="统一管理当前用户身份、角色权限和登录会话，确保账号访问边界清晰。"
          title="账户安全"
        >
          <SettingsIdentityPanel overview={overview} />
          <SettingsSessionPanel
            currentRefreshTokenHint={currentRefreshTokenHint}
            isRefreshing={isRefreshing}
            onRefresh={() => void handleRefresh()}
            onRevoke={(session) => void handleRevokeSession(session)}
            overview={overview}
            revokingId={revokingId}
          />
        </SettingsWorkspaceFrame>
      ) : null}

      {workspace === "trading-access" ? (
        <SettingsWorkspaceFrame
          badge={
            overview ? (
              <StatusPill tone={overview.summary.emergency_stop_active ? "failed" : "ok"}>
                {overview.summary.emergency_stop_active ? "交易已阻断" : "交易保护正常"}
              </StatusPill>
            ) : null
          }
          description="统一查看账本账户、券商连接、交易能力和安全门状态。"
          title="交易接入"
        >
          <SettingsFxPanel
            accessToken={accessToken}
            canManage={
              overview?.user.roles.some(
                (role) => role === "admin" || role === "trader",
              ) ?? false
            }
          />
          <SettingsAccountPanel
            accessToken={accessToken}
            onCreated={async () => {
              await loadOverview();
            }}
            overview={overview}
          />
          <SettingsBrokerPanel accessToken={accessToken} overview={overview} />
        </SettingsWorkspaceFrame>
      ) : null}

      {workspace === "system" ? (
        <SettingsWorkspaceFrame
          badge={
            overview ? (
              <StatusPill tone={overview.summary.system_issue_count > 0 ? "degraded" : "ok"}>
                {overview.summary.system_issue_count} 个运行事项
              </StatusPill>
            ) : null
          }
          description="查看数据保存、备份保护和部署可用性，后续承接 worker、scheduler 和 qmt-bridge 心跳。"
          title="系统运行"
        >
          <SettingsSystemPanel overview={overview} />
        </SettingsWorkspaceFrame>
      ) : null}

      {state.status === "loading" ? (
        <LoadingState>正在加载设置数据...</LoadingState>
      ) : null}

      {state.status === "error" ? (
        <Alert className="border-danger/25 text-danger">
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      ) : null}
    </section>
  );
}
