"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";
import {
  getWorkflowWorkspaceDefinition,
  workflowDefinitions,
} from "@/components/layout/workflow-definitions";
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
import { SettingsConnectionsPanel } from "./settings-connections-panel";
import { SettingsIdentityPanel } from "./settings-identity-panel";
import { SettingsOverviewPanel } from "./settings-overview-panel";
import { SettingsSessionPanel } from "./settings-session-panel";
import { SettingsSystemPanel } from "./settings-system-panel";
import { SettingsWorkspaceFrame } from "./settings-workspace-frame";

export type WealthOsSettingsWorkspace =
  | "overview"
  | "account-security"
  | "trading-access"
  | "connections"
  | "system";

type LoadState =
  | { status: "idle"; error?: undefined }
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type Props = {
  accessToken: string | null;
  showIntro?: boolean;
  workspace?: WealthOsSettingsWorkspace;
};

export function WealthOsSettingsCenter({
  accessToken,
  showIntro = true,
  workspace = "overview",
}: Props) {
  const router = useRouter();
  const { notify } = useNotifications();
  const { currentRefreshTokenHint, signOut } = useSession();
  const [overview, setOverview] = useState<SettingsOverviewRead | null>(null);
  const [state, setState] = useState<LoadState>({ status: "idle" });
  const [revokingId, setRevokingId] = useState<string | null>(null);
  const [isRefreshing, setIsRefreshing] = useState(false);

  const loadOverview = useCallback(async () => {
    if (!accessToken) {
      setOverview(null);
      setState({ status: "idle" });
      return false;
    }
    setState((current) => (current.status === "ready" ? current : { status: "loading" }));
    try {
      setOverview(await fetchSettingsOverview(accessToken));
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

  async function handleRevokeSession(session: SessionRead) {
    if (!accessToken) return;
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

  const definition = getWorkflowWorkspaceDefinition("settings", workspace);
  return (
    <PageStack>
      {showIntro ? (
        <PageIntroCard
          actionItems={[
            { href: "/settings/trading-access", label: "管理组合账户" },
            { href: "/settings/connections", label: "管理连接" },
            { href: "/settings/account-security", label: "查看账户安全" },
            { href: "/settings/system", label: "检查系统运行" },
          ]}
          actionsLabel="设置快捷入口"
          aside={<StatusPill tone="neutral">连接入口已收敛</StatusPill>}
          description={workflowDefinitions.settings.description}
          title={workflowDefinitions.settings.title}
        />
      ) : null}

      <SettingsWorkspaceFrame
        badge={<StatusPill tone="neutral">仅财富管理配置</StatusPill>}
        description={definition.description}
        title={definition.label}
      >
        {workspace === "overview" ? <SettingsOverviewPanel overview={overview} /> : null}
        {workspace === "account-security" ? (
          <>
            <SettingsIdentityPanel overview={overview} />
            <SettingsSessionPanel
              currentRefreshTokenHint={currentRefreshTokenHint}
              isRefreshing={isRefreshing}
              onRefresh={() => {
                setIsRefreshing(true);
                void loadOverview().finally(() => setIsRefreshing(false));
              }}
              onRevoke={(session) => void handleRevokeSession(session)}
              overview={overview}
              revokingId={revokingId}
            />
          </>
        ) : null}
        {workspace === "trading-access" ? (
          <SettingsAccountPanel
            accessToken={accessToken}
            onCreated={async () => {
              await loadOverview();
            }}
            overview={overview}
          />
        ) : null}
        {workspace === "connections" ? <SettingsConnectionsPanel /> : null}
        {workspace === "system" ? <SettingsSystemPanel overview={overview} /> : null}
      </SettingsWorkspaceFrame>

      {state.status === "loading" ? <LoadingState>正在加载设置数据...</LoadingState> : null}
      {state.status === "error" ? (
        <Alert className="border-danger/25 text-danger">
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      ) : null}
    </PageStack>
  );
}
