"use client";

import { FormEvent, useEffect, useState } from "react";

import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";
import {
  getWorkflowWorkspaceDefinition,
  workflowDefinitions,
} from "@/components/layout/workflow-definitions";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Card, CardContent } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import { LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldLabel } from "@/components/ui/field";
import { useNotifications } from "@/components/ui/notification";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { StatusPill } from "@/components/ui/status-pill";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import {
  approveOrderPlan,
  cancelOrder,
  createOrderPlan,
  fetchTradingOverview,
  rejectOrderPlan,
  runOrderPlanRiskCheck,
  simulateFillOrder,
} from "@/lib/api/trading";
import { resolveReconciliationIssue } from "@/lib/api/broker";
import { createRiskSnapshot } from "@/lib/api/risk";
import { todayChinaIsoDate } from "@/lib/time";
import type { ReconciliationIssueResolve } from "@/types/broker";
import type { OrderPlanRead, OrderRead, OrderSide } from "@/types/order";
import type { TradingOverviewFilters, TradingOverviewRead, TradingWorkspace } from "@/types/trading";

import { TradingExecutionPanel } from "./trading-execution-panel";
import { activeBrokerSafetySwitch } from "./trading-format";
import { TradingOverviewPanel } from "./trading-overview-panel";
import { TradingPlanPanel, type TradingDraftForm } from "./trading-plan-panel";
import { TradingPositionsPanel } from "./trading-positions-panel";
import { TradingRecordsPanel } from "./trading-records-panel";
import { TradingRebalancePanel } from "./trading-rebalance-panel";
import { TradingRiskPanel } from "./trading-risk-panel";
import { TradingWorkspaceFrame } from "./trading-workspace-frame";

type LoadState =
  | { status: "idle"; error?: undefined }
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type TradingCenterProps = {
  accessToken: string | null;
  canManageCorporateActions?: boolean;
  initialDraftSource?: TradingInitialDraftSource;
  showIntro?: boolean;
  workspace?: TradingWorkspace;
};

export type TradingInitialDraftSource = {
  limitPrice?: string | null;
  market?: string | null;
  quantity?: string | null;
  side?: string | null;
  sourceId?: string | null;
  sourceType?: string | null;
  symbol?: string | null;
};

const defaultDraftForm: TradingDraftForm = {
  sourceType: "manual",
  sourceId: "",
  market: "",
  symbol: "",
  side: "buy",
  orderType: "limit",
  quantity: "",
  limitPrice: "",
};

function normalizeDraftSourceType(sourceType: string | null | undefined) {
  const normalized = sourceType?.trim();
  if (!normalized) {
    return "manual";
  }
  if (normalized === "signal") {
    return "strategy_signal";
  }
  return normalized;
}

function normalizeDraftSide(side: string | null | undefined): OrderSide {
  return side === "sell" ? "sell" : "buy";
}

function isPositiveNumber(value: string) {
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed > 0;
}

function validateDraftForm(draftForm: TradingDraftForm) {
  const symbol = draftForm.symbol.trim();
  const market = draftForm.market.trim();
  const quantity = draftForm.quantity.trim();
  const limitPrice = draftForm.limitPrice.trim();
  const missingSignalTradeParams = [];
  if (!quantity) {
    missingSignalTradeParams.push("数量");
  }
  if (!limitPrice) {
    missingSignalTradeParams.push("限价");
  }
  if (
    draftForm.sourceType === "strategy_signal" &&
    symbol &&
    market &&
    missingSignalTradeParams.length > 0
  ) {
    return `策略信号缺少${missingSignalTradeParams.join("和")}，请补齐后再创建交易意图。`;
  }
  if (!symbol || !market || !quantity) {
    return "请先填写证券代码、市场、数量和限价。";
  }
  if (draftForm.orderType !== "limit") {
    return "当前交易前检查仅支持限价单，请使用限价单创建交易意图。";
  }
  if (!limitPrice) {
    return "请先填写限价。";
  }
  if (!isPositiveNumber(quantity)) {
    return "交易数量必须大于 0。";
  }
  if (!isPositiveNumber(limitPrice)) {
    return "限价必须大于 0。";
  }
  return null;
}

export function TradingCenter({
  accessToken,
  canManageCorporateActions = true,
  initialDraftSource,
  showIntro = true,
  workspace = "overview",
}: TradingCenterProps) {
  const initialSourceType = normalizeDraftSourceType(initialDraftSource?.sourceType);
  const initialSourceId = initialDraftSource?.sourceId?.trim() ?? "";
  const initialLimitPrice = initialDraftSource?.limitPrice?.trim() ?? "";
  const initialMarket = initialDraftSource?.market?.trim().toUpperCase() ?? "";
  const initialQuantity = initialDraftSource?.quantity?.trim() ?? "";
  const initialSymbol = initialDraftSource?.symbol?.trim().toUpperCase() ?? "";
  const initialSide = normalizeDraftSide(initialDraftSource?.side);
  const { notify } = useNotifications();
  const [overview, setOverview] = useState<TradingOverviewRead | null>(null);
  const [selectedPortfolioId, setSelectedPortfolioId] = useState<string | undefined>(undefined);
  const [selectedAccountId, setSelectedAccountId] = useState<string | undefined>(undefined);
  const [tradeDate, setTradeDate] = useState(todayChinaIsoDate());
  const [draftForm, setDraftForm] = useState<TradingDraftForm>(() => ({
    ...defaultDraftForm,
    limitPrice: initialLimitPrice,
    market: initialMarket,
    quantity: initialQuantity,
    side: initialSide,
    sourceId: initialSourceId,
    sourceType: initialSourceType,
    symbol: initialSymbol,
  }));
  const [warnReasons, setWarnReasons] = useState<Record<string, string>>({});
  const [rejectReasons, setRejectReasons] = useState<Record<string, string>>({});
  const [state, setState] = useState<LoadState>({ status: "idle" });
  const [isSubmittingAction, setIsSubmittingAction] = useState(false);
  const activeSafetySwitch = overview
    ? activeBrokerSafetySwitch(overview.broker_status)
    : undefined;

  async function loadTradingOverview(next?: {
    portfolioId?: string;
    accountId?: string;
    tradeDate?: string;
  }) {
    if (!accessToken) {
      setState({ status: "idle" });
      return;
    }

    const filters: TradingOverviewFilters = { workspace };
    const portfolioId = next?.portfolioId ?? selectedPortfolioId;
    const accountId = next?.accountId ?? selectedAccountId;
    const nextTradeDate = next?.tradeDate ?? (selectedPortfolioId ? tradeDate : undefined);
    if (portfolioId) {
      filters.portfolioId = portfolioId;
    }
    if (accountId) {
      filters.accountId = accountId;
    }
    if (nextTradeDate) {
      filters.tradeDate = nextTradeDate;
    }

    setState({ status: "loading" });
    try {
      const nextOverview = await fetchTradingOverview(accessToken, filters);
      setOverview(nextOverview);
      setSelectedPortfolioId(nextOverview.context.portfolio_id ?? undefined);
      setSelectedAccountId(nextOverview.context.account_id ?? undefined);
      setTradeDate(nextOverview.context.trade_date);
      setState({ status: "ready" });
    } catch (error: unknown) {
      setState({
        status: "error",
        error: error instanceof Error ? error.message : "交易数据加载失败。",
      });
    }
  }

  useEffect(() => {
    void loadTradingOverview();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accessToken]);

  useEffect(() => {
    setDraftForm((current) => ({
      ...current,
      limitPrice: initialLimitPrice,
      market: initialMarket,
      quantity: initialQuantity,
      side: initialSide,
      sourceId: initialSourceId,
      sourceType: initialSourceType,
      symbol: initialSymbol,
    }));
  }, [
    initialLimitPrice,
    initialMarket,
    initialQuantity,
    initialSide,
    initialSourceId,
    initialSourceType,
    initialSymbol,
  ]);

  async function refreshAfterAction() {
    await loadTradingOverview({
      accountId: selectedAccountId,
      portfolioId: selectedPortfolioId,
      tradeDate,
    });
  }

  async function handleActionFailure(error: unknown, fallbackMessage: string) {
    notify({
      message: error instanceof Error ? error.message : fallbackMessage,
      variant: "error",
    });
    await refreshAfterAction();
  }

  async function handleResolveReconciliationIssue(
    issueId: string,
    payload: ReconciliationIssueResolve,
  ) {
    if (!accessToken) {
      return;
    }
    setIsSubmittingAction(true);
    try {
      await resolveReconciliationIssue(accessToken, issueId, payload);
      notify({
        message: "差异处置说明已保存；安全门仍需完整账户对账通过后恢复。",
        variant: "success",
      });
      await refreshAfterAction();
    } catch (error: unknown) {
      await handleActionFailure(error, "券商对账差异处置失败。");
    } finally {
      setIsSubmittingAction(false);
    }
  }

  async function handleGenerateRiskSnapshot() {
    if (!accessToken || !overview?.context.portfolio_id) {
      return;
    }
    setIsSubmittingAction(true);
    try {
      const snapshot = await createRiskSnapshot(accessToken, {
        portfolio_id: overview.context.portfolio_id,
        as_of: todayChinaIsoDate(),
        lookback_days: 252,
        minimum_observations: 120,
      });
      notify({
        message:
          snapshot.status === "ready"
            ? "当日组合风险快照已更新。"
            : "风险快照已生成，但存在数据警告，仅可人工审阅。",
        variant: snapshot.status === "ready" ? "success" : "info",
      });
      await refreshAfterAction();
    } catch (error: unknown) {
      await handleActionFailure(error, "组合风险快照生成失败。");
    } finally {
      setIsSubmittingAction(false);
    }
  }

  async function handleCreatePlan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken || !overview?.context.portfolio_id) {
      return;
    }
    const validationError = validateDraftForm(draftForm);
    if (validationError) {
      notify({ message: validationError, variant: "error" });
      return;
    }
    const sourceId = draftForm.sourceId.trim();
    setIsSubmittingAction(true);
    try {
      await createOrderPlan(accessToken, {
        portfolio_id: overview.context.portfolio_id,
        source_type: draftForm.sourceType,
        source_id: sourceId || null,
        market: draftForm.market.trim().toUpperCase(),
        symbol: draftForm.symbol.trim().toUpperCase(),
        side: draftForm.side,
        order_type: draftForm.orderType,
        quantity: draftForm.quantity.trim(),
        limit_price: draftForm.limitPrice.trim(),
      });
      setDraftForm(defaultDraftForm);
      await refreshAfterAction();
      notify({ message: "交易意图已创建，请先执行预检查。", variant: "success" });
    } catch (error: unknown) {
      await handleActionFailure(error, "交易意图创建失败。");
    } finally {
      setIsSubmittingAction(false);
    }
  }

  async function handleRiskCheck(plan: OrderPlanRead) {
    if (!accessToken) {
      return;
    }
    setIsSubmittingAction(true);
    try {
      await runOrderPlanRiskCheck(accessToken, plan.id, { trade_date: tradeDate });
      await refreshAfterAction();
      notify({ message: "交易前检查已完成，请查看检查结果。", variant: "success" });
    } catch (error: unknown) {
      await handleActionFailure(error, "交易前检查失败。");
    } finally {
      setIsSubmittingAction(false);
    }
  }

  async function handleApprove(plan: OrderPlanRead) {
    const submissionAccountId =
      plan.planned_account_id ?? overview?.context.account_id ?? null;
    if (!accessToken || !submissionAccountId) {
      notify({ message: "确认交易计划前需要选择账户。", variant: "error" });
      return;
    }
    setIsSubmittingAction(true);
    try {
      await approveOrderPlan(accessToken, plan.id, {
        account_id: submissionAccountId,
        idempotency_key: `manual-${plan.id}`,
        warn_reason: warnReasons[plan.id] || plan.warn_reason || null,
      });
      await refreshAfterAction();
      const accountName =
        overview?.accounts.find((account) => account.id === submissionAccountId)?.name ??
        submissionAccountId.slice(0, 8);
      notify({
        message: `交易计划已提交至 ${accountName}，请在订单执行中跟踪。`,
        variant: "success",
      });
    } catch (error: unknown) {
      await handleActionFailure(error, "交易计划确认失败。");
    } finally {
      setIsSubmittingAction(false);
    }
  }

  async function handleReject(plan: OrderPlanRead) {
    if (!accessToken) {
      return;
    }
    const reason = rejectReasons[plan.id]?.trim() ?? "";
    if (!reason) {
      notify({ message: "请先填写拒绝原因，便于复盘追踪。", variant: "error" });
      return;
    }
    setIsSubmittingAction(true);
    try {
      await rejectOrderPlan(accessToken, plan.id, { reason });
      await refreshAfterAction();
      notify({ message: "交易计划已拒绝。", variant: "success" });
    } catch (error: unknown) {
      await handleActionFailure(error, "交易计划拒绝失败。");
    } finally {
      setIsSubmittingAction(false);
    }
  }

  async function handleSimulateFill(order: OrderRead, quantity: string) {
    if (!accessToken) {
      return;
    }
    setIsSubmittingAction(true);
    try {
      await simulateFillOrder(accessToken, order.id, { quantity });
      await refreshAfterAction();
      notify({
        message:
          Number(quantity) < Number(order.remaining_quantity)
            ? "部分模拟成交已生成，剩余资源继续预占。"
            : "模拟成交已完成，持仓和资金已刷新。",
        variant: "success",
      });
    } catch (error: unknown) {
      await handleActionFailure(error, "模拟成交失败。");
    } finally {
      setIsSubmittingAction(false);
    }
  }

  async function handleCancelOrder(order: OrderRead, reason: string) {
    if (!accessToken) {
      return;
    }
    setIsSubmittingAction(true);
    try {
      await cancelOrder(accessToken, order.id, { reason });
      await refreshAfterAction();
      notify({
        message:
          order.broker_type === "simulated"
            ? "订单已撤销，资金或可卖数量预占已释放。"
            : "撤单请求已发送，等待券商确认期间资源继续预占。",
        variant: "success",
      });
    } catch (error: unknown) {
      await handleActionFailure(error, "订单撤销失败。");
    } finally {
      setIsSubmittingAction(false);
    }
  }

  if (!accessToken) {
    return (
      <Card>
        <CardContent className="p-6">
          <LoginRequiredState>请先登录后查看交易。</LoginRequiredState>
        </CardContent>
      </Card>
    );
  }

  return (
    <PageStack>
      {showIntro ? (
        <PageIntroCard
          actionItems={[
            { href: "/trading/plans", label: "进入交易计划" },
            { href: "/trading/risk", label: "检查风控安全" },
            { href: "/trading/positions", label: "核对账户持仓" },
          ]}
          actionsLabel="交易快捷入口"
          aside={overview ? (
            <div className="flex flex-col items-start gap-2 lg:items-end">
              <StatusPill tone={activeSafetySwitch ? "failed" : "ok"}>
                {activeSafetySwitch ? "交易安全开关已启用" : "交易安全开关未启用"}
              </StatusPill>
              <StatusPill tone={overview.summary.pending_risk_count > 0 ? "degraded" : "ok"}>
                {overview.summary.pending_risk_count} 个计划待预检查
              </StatusPill>
            </div>
          ) : null}
          description={workflowDefinitions.trading.description}
          title={workflowDefinitions.trading.title}
        />
      ) : null}

      {state.status === "loading" ? (
        <LoadingState>正在加载交易数据...</LoadingState>
      ) : null}

      {state.status === "error" ? (
        <Alert className="border-danger/25 text-danger">
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      ) : null}

      {overview ? (
        <TradingWorkspaceShell
          controls={
            <TradingContextControls
              overview={overview}
              selectedAccountId={selectedAccountId}
              selectedPortfolioId={selectedPortfolioId}
              tradeDate={tradeDate}
              onAccountChange={(accountId) => {
                setSelectedAccountId(accountId);
                void loadTradingOverview({ accountId, portfolioId: selectedPortfolioId, tradeDate });
              }}
              onPortfolioChange={(portfolioId) => {
                setSelectedPortfolioId(portfolioId);
                setSelectedAccountId(undefined);
                void loadTradingOverview({ portfolioId, tradeDate });
              }}
              onTradeDateChange={(nextTradeDate) => {
                setTradeDate(nextTradeDate);
                void loadTradingOverview({
                  accountId: selectedAccountId,
                  portfolioId: selectedPortfolioId,
                  tradeDate: nextTradeDate,
                });
              }}
            />
          }
          overview={overview}
          workspace={workspace}
        >
          {workspace === "overview" ? <TradingOverviewPanel overview={overview} /> : null}
          {workspace === "positions" ? (
            <TradingPositionsPanel
              accessToken={accessToken ?? undefined}
              canManageCorporateActions={canManageCorporateActions}
              onUpdated={refreshAfterAction}
              overview={overview}
            />
          ) : null}
          {workspace === "rebalance" ? (
            <TradingRebalancePanel
              accessToken={accessToken}
              onOverviewRefresh={() =>
                loadTradingOverview({
                  accountId: selectedAccountId,
                  portfolioId: selectedPortfolioId,
                  tradeDate,
                })
              }
              overview={overview}
            />
          ) : null}
          {workspace === "plans" ? (
            <TradingPlanPanel
              draftForm={draftForm}
              isSubmittingAction={isSubmittingAction}
              onApprove={handleApprove}
              onCreatePlan={handleCreatePlan}
              onDraftChange={(patch) =>
                setDraftForm((current) => ({ ...current, ...patch }))
              }
              onReject={handleReject}
              onRejectReasonChange={(planId, reason) =>
                setRejectReasons((current) => ({ ...current, [planId]: reason }))
              }
              onRiskCheck={handleRiskCheck}
              onWarnReasonChange={(planId, reason) =>
                setWarnReasons((current) => ({ ...current, [planId]: reason }))
              }
              overview={overview}
              rejectReasons={rejectReasons}
              warnReasons={warnReasons}
            />
          ) : null}
          {workspace === "execution" ? (
            <TradingExecutionPanel
              isSubmittingAction={isSubmittingAction}
              onCancel={handleCancelOrder}
              onSimulateFill={handleSimulateFill}
              overview={overview}
            />
          ) : null}
          {workspace === "records" ? <TradingRecordsPanel overview={overview} /> : null}
          {workspace === "risk" ? (
            <TradingRiskPanel
              isSubmittingAction={isSubmittingAction}
              onGenerateRiskSnapshot={handleGenerateRiskSnapshot}
              onResolveReconciliationIssue={handleResolveReconciliationIssue}
              overview={overview}
            />
          ) : null}
        </TradingWorkspaceShell>
      ) : null}
    </PageStack>
  );
}

function TradingContextControls({
  overview,
  selectedAccountId,
  selectedPortfolioId,
  tradeDate,
  onAccountChange,
  onPortfolioChange,
  onTradeDateChange,
}: {
  overview: TradingOverviewRead;
  selectedAccountId: string | undefined;
  selectedPortfolioId: string | undefined;
  tradeDate: string;
  onAccountChange: (accountId: string) => void;
  onPortfolioChange: (portfolioId: string) => void;
  onTradeDateChange: (tradeDate: string) => void;
}) {
  return (
    <div
      className="grid gap-3 md:grid-cols-[1fr_1fr_0.8fr] md:items-end"
      data-testid="trading-context-controls"
    >
      <Field>
        <FieldLabel htmlFor="trading-portfolio">组合</FieldLabel>
        <Select onValueChange={onPortfolioChange} value={selectedPortfolioId}>
          <SelectTrigger aria-label="组合" id="trading-portfolio">
            <SelectValue placeholder="选择组合" />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {overview.portfolios.map((portfolio) => (
                <SelectItem key={portfolio.id} value={portfolio.id}>
                  {portfolio.name}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </Field>
      <Field>
        <FieldLabel htmlFor="trading-account">账户</FieldLabel>
        <Select onValueChange={onAccountChange} value={selectedAccountId}>
          <SelectTrigger aria-label="账户" id="trading-account">
            <SelectValue placeholder="选择账户" />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              {overview.accounts.map((account) => (
                <SelectItem key={account.id} value={account.id}>
                  {account.name}
                </SelectItem>
              ))}
            </SelectGroup>
          </SelectContent>
        </Select>
      </Field>
      <Field>
        <FieldLabel htmlFor="trading-date">交易日</FieldLabel>
        <DatePicker
          aria-label="交易日"
          id="trading-date"
          onChange={onTradeDateChange}
          value={tradeDate}
        />
      </Field>
    </div>
  );
}

function TradingWorkspaceShell({
  children,
  controls,
  overview,
  workspace,
}: {
  children: React.ReactNode;
  controls: React.ReactNode;
  overview: TradingOverviewRead;
  workspace: TradingWorkspace;
}) {
  const activeSafetySwitch = activeBrokerSafetySwitch(overview.broker_status);
  const workspaceDefinition = getWorkflowWorkspaceDefinition("trading", workspace);
  if (workspace === "positions") {
    return (
      <TradingWorkspaceFrame
        badge={<StatusPill tone="neutral">{overview.summary.position_count} 个持仓</StatusPill>}
        controls={controls}
        description={workspaceDefinition.description}
        title={workspaceDefinition.label}
      >
        {children}
      </TradingWorkspaceFrame>
    );
  }
  if (workspace === "plans") {
    return (
      <TradingWorkspaceFrame
        badge={
          <StatusPill tone={overview.summary.pending_risk_count > 0 ? "degraded" : "ok"}>
            {overview.summary.open_order_plan_count} 个待处理计划
          </StatusPill>
        }
        controls={controls}
        description={workspaceDefinition.description}
        title={workspaceDefinition.label}
      >
        {children}
      </TradingWorkspaceFrame>
    );
  }
  if (workspace === "rebalance") {
    return (
      <TradingWorkspaceFrame
        badge={<StatusPill tone="neutral">目标驱动</StatusPill>}
        controls={controls}
        description={workspaceDefinition.description}
        title={workspaceDefinition.label}
      >
        {children}
      </TradingWorkspaceFrame>
    );
  }
  if (workspace === "execution") {
    return (
      <TradingWorkspaceFrame
        badge={
          <StatusPill tone={overview.summary.submitted_order_count > 0 ? "degraded" : "neutral"}>
            {overview.summary.submitted_order_count} 个执行订单
          </StatusPill>
        }
        controls={controls}
        description={workspaceDefinition.description}
        title={workspaceDefinition.label}
      >
        {children}
      </TradingWorkspaceFrame>
    );
  }
  if (workspace === "records") {
    return (
      <TradingWorkspaceFrame
        badge={<StatusPill tone="neutral">{overview.summary.trade_count} 条成交</StatusPill>}
        controls={controls}
        description={workspaceDefinition.description}
        title={workspaceDefinition.label}
      >
        {children}
      </TradingWorkspaceFrame>
    );
  }
  if (workspace === "risk") {
    return (
      <TradingWorkspaceFrame
        badge={
          <StatusPill tone={activeSafetySwitch ? "failed" : "ok"}>
            {activeSafetySwitch ? "安全门阻断" : "安全门正常"}
          </StatusPill>
        }
        controls={controls}
        description={workspaceDefinition.description}
        title={workspaceDefinition.label}
      >
        {children}
      </TradingWorkspaceFrame>
    );
  }
  return (
    <TradingWorkspaceFrame
      badge={
        <StatusPill tone={overview.summary.pending_risk_count > 0 ? "degraded" : "ok"}>
          {overview.pending_actions.length} 个待处理动作
        </StatusPill>
      }
      controls={controls}
      description={workspaceDefinition.description}
      title={workspaceDefinition.label}
    >
      {children}
    </TradingWorkspaceFrame>
  );
}
