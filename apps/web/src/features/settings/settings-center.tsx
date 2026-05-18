"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Card, CardContent } from "@/components/ui/card";
import { StatusPill } from "@/components/ui/status-pill";
import { useSession } from "@/features/auth/session-context";
import { fetchSettingsOverview, revokeSession } from "@/lib/api-client";
import type { SessionRead } from "@/types/auth";
import type { SettingsOverviewRead } from "@/types/settings";

import { SettingsAccountPanel } from "./settings-account-panel";
import { SettingsBrokerPanel } from "./settings-broker-panel";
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
  const { currentRefreshTokenHint, signOut } = useSession();
  const [overview, setOverview] = useState<SettingsOverviewRead | null>(null);
  const [state, setState] = useState<LoadState>({ status: "idle" });
  const [message, setMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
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
        error: error instanceof Error ? error.message : "设置中心加载失败。",
      });
      return false;
    }
  }, [accessToken]);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  async function handleRefresh() {
    setIsRefreshing(true);
    setActionError(null);
    setMessage(null);
    try {
      const refreshed = await loadOverview();
      if (refreshed) {
        setMessage("设置中心状态已刷新。");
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
    setActionError(null);
    setMessage(null);
    try {
      await revokeSession(accessToken, session.id);
      if (session.refresh_token_hint === currentRefreshTokenHint) {
        await signOut();
        router.replace("/login");
        return;
      }
      await loadOverview();
      setMessage("登录会话已撤销。");
    } catch (error: unknown) {
      setActionError(error instanceof Error ? error.message : "撤销会话失败。");
    } finally {
      setRevokingId(null);
    }
  }

  if (!accessToken) {
    return (
      <Card>
        <CardContent className="p-6 text-sm text-muted-foreground">
          请先登录后查看设置中心。
        </CardContent>
      </Card>
    );
  }

  return (
    <section className="flex flex-col gap-6">
      {showIntro ? (
        <Card className="bg-card/90 shadow-panel">
          <CardContent className="p-6">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <StatusPill tone="neutral">设置治理</StatusPill>
                <h1 className="mt-4 text-3xl font-semibold text-foreground">设置中心</h1>
                <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
                  统一管理账户安全、交易接入和系统运行状态，让低频配置有清晰边界和可审计路径。
                </p>
              </div>
              {overview ? (
                <div className="flex flex-col items-start gap-2 text-sm md:items-end">
                  <StatusPill tone={overview.summary.system_issue_count > 0 ? "degraded" : "ok"}>
                    {overview.summary.system_issue_count} 个运行事项
                  </StatusPill>
                  <StatusPill tone={overview.summary.emergency_stop_active ? "failed" : "ok"}>
                    {overview.summary.emergency_stop_active ? "紧急停止已启用" : "交易保护正常"}
                  </StatusPill>
                </div>
              ) : null}
            </div>
          </CardContent>
        </Card>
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
          description="统一查看组合账本账户、券商连接、交易能力和安全门状态。"
          title="交易接入"
        >
          <SettingsAccountPanel overview={overview} />
          <SettingsBrokerPanel overview={overview} />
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

      {actionError ? (
        <Alert className="border-danger/25 text-danger">
          <AlertDescription>{actionError}</AlertDescription>
        </Alert>
      ) : null}

      {message ? (
        <Alert className="border-success/25 text-success">
          <AlertDescription>{message}</AlertDescription>
        </Alert>
      ) : null}

      {state.status === "loading" ? (
        <div className="rounded-md border border-border bg-muted/20 p-4 text-sm text-muted-foreground">
          正在加载设置中心...
        </div>
      ) : null}

      {state.status === "error" ? (
        <Alert className="border-danger/25 text-danger">
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      ) : null}
    </section>
  );
}
