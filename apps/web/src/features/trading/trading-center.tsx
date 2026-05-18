"use client";

import { FormEvent, useEffect, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Card, CardContent } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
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
import {
  approveOrderPlan,
  createOrderPlan,
  fetchTradingOverview,
  rejectOrderPlan,
  runOrderPlanRiskCheck,
  simulateFillOrder,
} from "@/lib/api-client";
import type { OrderPlanRead, OrderRead } from "@/types/order";
import type { TradingOverviewFilters, TradingOverviewRead, TradingWorkspace } from "@/types/trading";

import { TradingExecutionPanel } from "./trading-execution-panel";
import { TradingOverviewPanel } from "./trading-overview-panel";
import { TradingPlanPanel, type TradingDraftForm } from "./trading-plan-panel";
import { TradingPositionsPanel } from "./trading-positions-panel";
import { TradingRecordsPanel } from "./trading-records-panel";
import { TradingRiskPanel } from "./trading-risk-panel";
import { TradingWorkspaceFrame } from "./trading-workspace-frame";

type LoadState =
  | { status: "idle"; error?: undefined }
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type TradingCenterProps = {
  accessToken: string | null;
  showIntro?: boolean;
  workspace?: TradingWorkspace;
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

function todayIsoDate() {
  const value = new Date();
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

export function TradingCenter({
  accessToken,
  showIntro = true,
  workspace = "overview",
}: TradingCenterProps) {
  const { notify } = useNotifications();
  const [overview, setOverview] = useState<TradingOverviewRead | null>(null);
  const [selectedPortfolioId, setSelectedPortfolioId] = useState<string | undefined>(undefined);
  const [selectedAccountId, setSelectedAccountId] = useState<string | undefined>(undefined);
  const [tradeDate, setTradeDate] = useState(todayIsoDate());
  const [draftForm, setDraftForm] = useState<TradingDraftForm>(defaultDraftForm);
  const [warnReasons, setWarnReasons] = useState<Record<string, string>>({});
  const [state, setState] = useState<LoadState>({ status: "idle" });
  const [isSubmittingAction, setIsSubmittingAction] = useState(false);

  async function loadTradingOverview(next?: {
    portfolioId?: string;
    accountId?: string;
    tradeDate?: string;
  }) {
    if (!accessToken) {
      setState({ status: "idle" });
      return;
    }

    const filters: TradingOverviewFilters = {};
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
        error: error instanceof Error ? error.message : "交易中心数据加载失败。",
      });
    }
  }

  useEffect(() => {
    void loadTradingOverview();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [accessToken]);

  async function refreshAfterAction() {
    await loadTradingOverview({
      accountId: selectedAccountId,
      portfolioId: selectedPortfolioId,
      tradeDate,
    });
  }

  async function handleCreatePlan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken || !overview?.context.portfolio_id) {
      return;
    }
    setIsSubmittingAction(true);
    try {
      await createOrderPlan(accessToken, {
        portfolio_id: overview.context.portfolio_id,
        source_type: draftForm.sourceType,
        source_id: draftForm.sourceId || null,
        market: draftForm.market,
        symbol: draftForm.symbol,
        side: draftForm.side,
        order_type: draftForm.orderType,
        quantity: draftForm.quantity,
        limit_price: draftForm.limitPrice || null,
      });
      setDraftForm(defaultDraftForm);
      await refreshAfterAction();
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "交易意图创建失败。",
        variant: "error",
      });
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
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "交易前检查失败。",
        variant: "error",
      });
    } finally {
      setIsSubmittingAction(false);
    }
  }

  async function handleApprove(plan: OrderPlanRead) {
    if (!accessToken || !overview?.context.account_id) {
      notify({ message: "确认交易计划前需要选择账户。", variant: "error" });
      return;
    }
    setIsSubmittingAction(true);
    try {
      await approveOrderPlan(accessToken, plan.id, {
        account_id: overview.context.account_id,
        idempotency_key: `manual-${plan.id}`,
        warn_reason: warnReasons[plan.id] || plan.warn_reason || null,
      });
      await refreshAfterAction();
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "交易计划确认失败。",
        variant: "error",
      });
    } finally {
      setIsSubmittingAction(false);
    }
  }

  async function handleReject(plan: OrderPlanRead) {
    if (!accessToken) {
      return;
    }
    setIsSubmittingAction(true);
    try {
      await rejectOrderPlan(accessToken, plan.id, { reason: "人工拒绝。" });
      await refreshAfterAction();
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "交易计划拒绝失败。",
        variant: "error",
      });
    } finally {
      setIsSubmittingAction(false);
    }
  }

  async function handleSimulateFill(order: OrderRead) {
    if (!accessToken) {
      return;
    }
    setIsSubmittingAction(true);
    try {
      await simulateFillOrder(accessToken, order.id);
      await refreshAfterAction();
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "模拟成交失败。",
        variant: "error",
      });
    } finally {
      setIsSubmittingAction(false);
    }
  }

  if (!accessToken) {
    return (
      <Card>
        <CardContent className="p-6">
          <EmptyState>
            请先登录后查看交易中心。
          </EmptyState>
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
                <StatusPill tone="degraded">交易管理</StatusPill>
                <h1 className="mt-4 text-3xl font-semibold text-foreground">交易中心</h1>
                <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
                  统一管理账户持仓、交易计划、订单执行、成交记录和风控约束，让每一步可检查、可追溯。
                </p>
              </div>
              {overview ? (
                <div className="flex flex-col items-start gap-2 text-sm md:items-end">
                  <StatusPill tone={overview.summary.emergency_stop_active ? "failed" : "ok"}>
                    {overview.summary.emergency_stop_active ? "紧急停止已启用" : "紧急停止未启用"}
                  </StatusPill>
                  <StatusPill tone={overview.summary.pending_risk_count > 0 ? "degraded" : "ok"}>
                    {overview.summary.pending_risk_count} 个计划待预检查
                  </StatusPill>
                </div>
              ) : null}
            </div>
          </CardContent>
        </Card>
      ) : null}

      {state.status === "loading" ? (
        <LoadingState>正在加载交易中心...</LoadingState>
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
          {workspace === "positions" ? <TradingPositionsPanel overview={overview} /> : null}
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
              onRiskCheck={handleRiskCheck}
              onWarnReasonChange={(planId, reason) =>
                setWarnReasons((current) => ({ ...current, [planId]: reason }))
              }
              overview={overview}
              warnReasons={warnReasons}
            />
          ) : null}
          {workspace === "execution" ? (
            <TradingExecutionPanel
              isSubmittingAction={isSubmittingAction}
              onSimulateFill={handleSimulateFill}
              overview={overview}
            />
          ) : null}
          {workspace === "records" ? <TradingRecordsPanel overview={overview} /> : null}
          {workspace === "risk" ? <TradingRiskPanel overview={overview} /> : null}
        </TradingWorkspaceShell>
      ) : null}
    </section>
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
  if (workspace === "positions") {
    return (
      <TradingWorkspaceFrame
        badge={<StatusPill tone="neutral">{overview.summary.position_count} 个持仓</StatusPill>}
        controls={controls}
        description="统一呈现账户资金、可用持仓和暴露结构，作为下单前的容量视图。"
        title="账户与持仓"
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
        description="聚合交易意图、预检查和人工确认，不混入提交后的执行状态。"
        title="交易计划"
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
        description="跟踪执行订单、执行连接和成交处理，把提交后的执行态从计划态中分离出来。"
        title="订单执行"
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
        description="集中查看成交明细、事件时间线和复盘线索。"
        title="成交记录"
      >
        {children}
      </TradingWorkspaceFrame>
    );
  }
  if (workspace === "risk") {
    return (
      <TradingWorkspaceFrame
        badge={
          <StatusPill tone={overview.summary.emergency_stop_active ? "failed" : "ok"}>
            {overview.summary.emergency_stop_active ? "安全门阻断" : "安全门正常"}
          </StatusPill>
        }
        controls={controls}
        description="集中查看交易前检查记录、影响交易的数据问题和安全开关。"
        title="风控与安全"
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
      description="按组合和账户统一呈现资产、计划、执行、成交和风控状态。"
      title="交易概览"
    >
      {children}
    </TradingWorkspaceFrame>
  );
}
