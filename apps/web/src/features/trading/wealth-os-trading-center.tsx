"use client";

import { useCallback, useEffect, useState } from "react";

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
import { fetchTradingOverview } from "@/lib/api/trading";
import type { TradingOverviewRead } from "@/types/trading";

import { activeBrokerSafetySwitch } from "./trading-format";
import { TradingOverviewPanel } from "./trading-overview-panel";
import { TradingPositionsPanel } from "./trading-positions-panel";
import { TradingRebalancePanel } from "./trading-rebalance-panel";
import { TradingRecordsPanel } from "./trading-records-panel";
import { TradingRiskPanel } from "./trading-risk-panel";
import { TradingWorkspaceFrame } from "./trading-workspace-frame";

export type WealthOsTradingWorkspace =
  | "overview"
  | "positions"
  | "rebalance"
  | "records"
  | "risk";

type LoadState =
  | { status: "idle"; error?: undefined }
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type WealthOsTradingCenterProps = {
  accessToken: string | null;
  canManageCorporateActions?: boolean;
  showIntro?: boolean;
  workspace?: WealthOsTradingWorkspace;
};

export function WealthOsTradingCenter({
  accessToken,
  canManageCorporateActions = true,
  showIntro = true,
  workspace = "overview",
}: WealthOsTradingCenterProps) {
  const { notify } = useNotifications();
  const [overview, setOverview] = useState<TradingOverviewRead | null>(null);
  const [state, setState] = useState<LoadState>({ status: "idle" });

  const loadOverview = useCallback(async () => {
    if (!accessToken) {
      setOverview(null);
      setState({ status: "idle" });
      return;
    }
    setState({ status: "loading" });
    try {
      setOverview(await fetchTradingOverview(accessToken, { workspace }));
      setState({ status: "ready" });
    } catch (error: unknown) {
      setState({
        status: "error",
        error: error instanceof Error ? error.message : "组合数据加载失败。",
      });
    }
  }, [accessToken, workspace]);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  function handleGenerateRiskSnapshot() {
    notify({
      message: "风险计算已迁至 WealthQuant；此处仅展示历史业务风险快照。",
      variant: "info",
    });
  }

  if (!accessToken) {
    return (
      <Card>
        <CardContent className="p-6">
          <LoginRequiredState>请先登录后查看组合与风险。</LoginRequiredState>
        </CardContent>
      </Card>
    );
  }

  const definition = getWorkflowWorkspaceDefinition(
    workspace === "records" ? "decisions" : "trading",
    workspace,
  );
  const activeSafetySwitch = overview
    ? activeBrokerSafetySwitch(overview.broker_status)
    : false;

  return (
    <PageStack>
      {showIntro ? (
        <PageIntroCard
          actionItems={[
            { href: "/decisions/proposals", label: "审阅再平衡建议" },
            { href: "/risk/issues", label: "检查组合风险" },
            { href: "/decisions/external-facts", label: "核对外部事实" },
          ]}
          actionsLabel="组合快捷入口"
          aside={overview ? (
            <div className="flex flex-col items-start gap-2 lg:items-end">
              <StatusPill tone={activeSafetySwitch ? "failed" : "ok"}>
                {activeSafetySwitch ? "历史安全门存在阻断" : "组合事实可用"}
              </StatusPill>
              <StatusPill tone="neutral">外部执行已关闭</StatusPill>
            </div>
          ) : null}
          description={workflowDefinitions.trading.description}
          title={workflowDefinitions.trading.title}
        />
      ) : null}

      {state.status === "loading" ? <LoadingState>正在加载组合数据...</LoadingState> : null}
      {state.status === "error" ? (
        <Alert className="border-danger/25 text-danger">
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      ) : null}

      {overview ? (
        <TradingWorkspaceFrame
          badge={
            workspace === "risk" ? (
              <StatusPill tone={activeSafetySwitch ? "failed" : "ok"}>
                {activeSafetySwitch ? "历史风险阻断" : "风险可审阅"}
              </StatusPill>
            ) : (
              <StatusPill tone="neutral">仅内部建议与事实</StatusPill>
            )
          }
          description={definition.description}
          title={definition.label}
        >
          {workspace === "overview" ? (
            <TradingOverviewPanel overview={overview} />
          ) : null}
          {workspace === "positions" ? (
            <TradingPositionsPanel
              accessToken={accessToken}
              canManageCorporateActions={canManageCorporateActions}
              onUpdated={loadOverview}
              overview={overview}
            />
          ) : null}
          {workspace === "rebalance" ? (
            <TradingRebalancePanel
              accessToken={accessToken}
              onOverviewRefresh={loadOverview}
              overview={overview}
            />
          ) : null}
          {workspace === "records" ? (
            <TradingRecordsPanel overview={overview} />
          ) : null}
          {workspace === "risk" ? (
            <TradingRiskPanel
              isSubmittingAction={false}
              onGenerateRiskSnapshot={handleGenerateRiskSnapshot}
              overview={overview}
            />
          ) : null}
        </TradingWorkspaceFrame>
      ) : null}
    </PageStack>
  );
}
