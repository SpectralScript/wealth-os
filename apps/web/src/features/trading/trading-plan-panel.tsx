import { FormEvent } from "react";
import Link from "next/link";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyActionGroup, EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { StatusPill } from "@/components/ui/status-pill";
import { Textarea } from "@/components/ui/textarea";
import type { OrderPlanRead, OrderSide, OrderType } from "@/types/order";
import type { TradingOverviewRead } from "@/types/trading";

import {
  activeBrokerSafetySwitch,
  formatMoney,
  formatQuantity,
  orderTypeText,
  orderTone,
  planStatusText,
  riskStatusText,
  riskTone,
  sideText,
} from "./trading-format";
import { TradingSection } from "./trading-workspace-frame";

export type TradingDraftForm = {
  sourceType: string;
  sourceId: string;
  market: string;
  symbol: string;
  side: OrderSide;
  orderType: OrderType;
  quantity: string;
  limitPrice: string;
};

type TradingPlanPanelProps = {
  overview: TradingOverviewRead;
  draftForm: TradingDraftForm;
  warnReasons: Record<string, string>;
  rejectReasons: Record<string, string>;
  isSubmittingAction: boolean;
  onDraftChange: (patch: Partial<TradingDraftForm>) => void;
  onCreatePlan: (event: FormEvent<HTMLFormElement>) => void;
  onRiskCheck: (plan: OrderPlanRead) => void;
  onApprove: (plan: OrderPlanRead) => void;
  onReject: (plan: OrderPlanRead) => void;
  onRejectReasonChange: (planId: string, reason: string) => void;
  onWarnReasonChange: (planId: string, reason: string) => void;
};

export function TradingPlanPanel({
  overview,
  draftForm,
  warnReasons,
  rejectReasons,
  isSubmittingAction,
  onDraftChange,
  onCreatePlan,
  onRiskCheck,
  onApprove,
  onReject,
  onRejectReasonChange,
  onWarnReasonChange,
}: TradingPlanPanelProps) {
  const openDataQualityIssueCount = overview.summary.open_data_quality_issue_count;
  const hasOpenDataQualityIssues = openDataQualityIssueCount > 0;
  const dataQualityIssueHref = buildDataQualityIssueHref(overview);
  const activeSafetySwitch = activeBrokerSafetySwitch(overview.broker_status);
  const hasSafetyBlock = Boolean(activeSafetySwitch);
  const hasAccountContext = Boolean(overview.context.account_id);
  const draftSourceLabel = draftSourceText(draftForm.sourceType);
  const hasDraftSource = Boolean(draftSourceLabel && draftForm.sourceId.trim());
  const draftSourceHint = draftSourceHintText(draftForm.sourceType);
  const draftMissingHint = draftMissingHintText(draftForm);
  const draftIntent = draftIntentText(draftForm);

  return (
    <>
      <TradingSection
        description="把手工指令或策略候选沉淀为可检查、可确认的交易意图。"
        title="新建交易意图"
      >
        <form onSubmit={(event) => void onCreatePlan(event)}>
          {hasDraftSource ? (
            <Alert className="mb-3 border-primary/20 bg-primary/5">
              <AlertTitle>来自{draftSourceLabel}</AlertTitle>
              <AlertDescription>
                <span className="block">
                  来源 ID {draftForm.sourceId.trim()}，创建后会保留来源，便于后续检查和复盘。
                </span>
                {draftSourceHint ? <span className="mt-1 block">{draftSourceHint}</span> : null}
                {draftMissingHint ? <span className="mt-1 block">{draftMissingHint}</span> : null}
                {draftIntent ? <span className="mt-1 block">{draftIntent}</span> : null}
              </AlertDescription>
            </Alert>
          ) : null}
          <FieldGroup className="grid gap-3 md:grid-cols-2 xl:grid-cols-[1fr_0.8fr_0.7fr_0.7fr_0.7fr_0.7fr_auto] xl:items-end">
            <Field>
              <FieldLabel htmlFor="trading-plan-symbol">证券代码</FieldLabel>
              <Input
                id="trading-plan-symbol"
                onChange={(event) => onDraftChange({ symbol: event.target.value })}
                value={draftForm.symbol}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="trading-plan-market">市场</FieldLabel>
              <Input
                id="trading-plan-market"
                onChange={(event) => onDraftChange({ market: event.target.value })}
                value={draftForm.market}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="trading-plan-side">方向</FieldLabel>
              <Select
                onValueChange={(value) => onDraftChange({ side: value as OrderSide })}
                value={draftForm.side}
              >
                <SelectTrigger aria-label="方向" id="trading-plan-side">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    <SelectItem value="buy">买入</SelectItem>
                    <SelectItem value="sell">卖出</SelectItem>
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>
            <Field>
              <FieldLabel htmlFor="trading-plan-type">类型</FieldLabel>
              <Select
                onValueChange={(value) => onDraftChange({ orderType: value as OrderType })}
                value={draftForm.orderType}
              >
                <SelectTrigger aria-label="类型" id="trading-plan-type">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    <SelectItem value="limit">限价</SelectItem>
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>
            <Field>
              <FieldLabel htmlFor="trading-plan-quantity">数量</FieldLabel>
              <Input
                id="trading-plan-quantity"
                onChange={(event) => onDraftChange({ quantity: event.target.value })}
                value={draftForm.quantity}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor="trading-plan-limit-price">限价</FieldLabel>
              <Input
                id="trading-plan-limit-price"
                onChange={(event) => onDraftChange({ limitPrice: event.target.value })}
                value={draftForm.limitPrice}
              />
            </Field>
            <Button disabled={isSubmittingAction || !overview.context.portfolio_id} type="submit">
              新建交易意图
            </Button>
          </FieldGroup>
        </form>
      </TradingSection>

      <TradingSection
        description="先完成交易前检查，再处理预警说明和人工确认；确认后进入订单执行。"
        title="计划审核队列"
      >
        <div className="flex flex-col gap-3">
          {hasSafetyBlock ? (
            <Alert variant="destructive">
              <AlertTitle>交易安全门已阻断</AlertTitle>
              <AlertDescription className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <span>
                  {activeSafetySwitch?.switch_code === "emergency_stop"
                    ? "紧急停止处于启用状态，先关闭或处理安全开关，再批准交易计划。"
                    : activeSafetySwitch?.reason ??
                      "存在启用中的交易安全开关，处理后才能批准交易计划。"}
                </span>
                <Button asChild size="sm" variant="outline">
                  <Link href="/trading/risk">查看安全开关</Link>
                </Button>
              </AlertDescription>
            </Alert>
          ) : null}
          {hasOpenDataQualityIssues ? (
            <Alert className="border-warning/30 bg-warning/5">
              <AlertTitle>先处理数据质量问题</AlertTitle>
              <AlertDescription className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <span>
                  当前存在 {openDataQualityIssueCount} 个开放数据质量问题，先完成数据修复或确认后再批准交易计划。
                </span>
                <span className="flex flex-wrap gap-2">
                  <Button asChild size="sm">
                    <Link href={dataQualityIssueHref}>去处理数据质量</Link>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/trading/risk">查看数据质量影响</Link>
                  </Button>
                </span>
              </AlertDescription>
            </Alert>
          ) : null}
          {!hasAccountContext ? (
            <Alert className="border-warning/30 bg-warning/5">
              <AlertTitle>先选择交易账户</AlertTitle>
              <AlertDescription className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <span>
                  当前组合没有可用于提交订单的账户，先选择或配置账户，再批准交易计划。
                </span>
                <span className="flex flex-wrap gap-2">
                  <Button asChild size="sm">
                    <Link href="/settings/trading-access">配置交易接入</Link>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/trading/positions">查看账户与持仓</Link>
                  </Button>
                </span>
              </AlertDescription>
            </Alert>
          ) : null}
          {overview.order_plans.map((plan) => (
            <Card className="bg-surface shadow-none" id={`order-plan-${plan.id}`} key={plan.id}>
              <CardContent className="p-4">
                <div className="grid gap-4 lg:grid-cols-[1fr_auto]">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusPill
                        tone={isPlanTerminal(plan.status) ? orderTone(plan.status) : riskTone(plan.risk_status)}
                      >
                        {isPlanTerminal(plan.status)
                          ? planStatusText(plan.status)
                          : riskStatusText(plan.risk_status)}
                      </StatusPill>
                      <StatusPill tone={plan.dataset_snapshot_id ? "ok" : "degraded"}>
                        {plan.dataset_snapshot_id
                          ? `交易 Snapshot ${plan.dataset_snapshot_id.slice(0, 8)}`
                          : "兼容热投影（迁移中）"}
                      </StatusPill>
                      <MarketStateSnapshotPill
                        label="交易日历"
                        productCode="cn_a_trade_calendar"
                        references={plan.market_state_dataset_refs}
                      />
                      <MarketStateSnapshotPill
                        label="交易状态"
                        productCode="cn_a_trading_statuses"
                        references={plan.market_state_dataset_refs}
                      />
                      <span className="text-sm font-semibold text-foreground">{plan.symbol}</span>
                      <span className="text-sm text-muted-foreground">
                        {sideText(plan.side)} {formatQuantity(plan.quantity)} ·{" "}
                        {orderTypeText(plan.order_type)}
                      </span>
                    </div>
                    <p className="mt-2 text-sm text-muted-foreground">
                      {planStatusText(plan.status)} · 参考金额 {formatMoney(plan.estimated_amount)} ·
                      预计成交价 {formatMoney(plan.estimated_execution_price)}
                    </p>
                    {plan.planned_account_id ? (
                      <p className="mt-1 text-xs font-medium text-foreground">
                        计划账户：
                        {overview.accounts.find(
                          (account) => account.id === plan.planned_account_id,
                        )?.name ?? plan.planned_account_id.slice(0, 8)}
                        （已冻结）
                      </p>
                    ) : null}
                    <p className="mt-1 text-xs text-muted-foreground">
                      佣金 {formatMoney(plan.estimated_commission)} · 税费{" "}
                      {formatMoney(plan.estimated_tax)} · 滑点{" "}
                      {formatMoney(plan.estimated_slippage)} · 预计
                      {plan.side === "buy" ? "现金支出" : "现金回款"}{" "}
                      {formatMoney(
                        plan.side === "buy"
                          ? plan.estimated_net_cash_effect.replace(/^-/, "")
                          : plan.estimated_net_cash_effect,
                      )}
                    </p>
                    {(plan.estimated_fee_breakdown ?? []).length > 0 ? (
                      <p className="mt-1 text-xs text-muted-foreground">
                        费用明细：
                        {(plan.estimated_fee_breakdown ?? [])
                          .filter((item) => Number(item.amount) !== 0)
                          .map((item) => `${item.name} ${formatMoney(item.amount)}`)
                          .join(" · ")}
                      </p>
                    ) : null}
                    {plan.risk_status === "WARN" ? (
                      <Textarea
                        className="mt-3"
                        onChange={(event) => onWarnReasonChange(plan.id, event.target.value)}
                        placeholder="填写预警说明"
                        value={warnReasons[plan.id] ?? plan.warn_reason ?? ""}
                      />
                    ) : null}
                    {isPlanRejectable(plan.status) ? (
                      <Field className="mt-3">
                        <FieldLabel htmlFor={`trading-reject-reason-${plan.id}`}>
                          拒绝原因 {plan.symbol}
                        </FieldLabel>
                        <Textarea
                          id={`trading-reject-reason-${plan.id}`}
                          onChange={(event) => onRejectReasonChange(plan.id, event.target.value)}
                          placeholder="记录拒绝原因，例如价格偏离计划、数据质量存疑或风险收益比不足"
                          value={rejectReasons[plan.id] ?? ""}
                        />
                      </Field>
                    ) : null}
                  </div>
                  <PlanActions
                    hasAccountContext={
                      hasAccountContext || Boolean(plan.planned_account_id)
                    }
                    hasSafetyBlock={hasSafetyBlock}
                    hasOpenDataQualityIssues={hasOpenDataQualityIssues}
                    isSubmittingAction={isSubmittingAction}
                    onApprove={onApprove}
                    onReject={onReject}
                    onRiskCheck={onRiskCheck}
                    plan={plan}
                    warnReason={warnReasons[plan.id] ?? plan.warn_reason ?? ""}
                  />
                </div>
              </CardContent>
            </Card>
          ))}
          {overview.order_plans.length === 0 ? (
            <EmptyState title="暂无待审核交易计划"
              action={
                <EmptyActionGroup label="交易计划恢复路径">
                  <Button asChild size="sm">
                    <a href="#trading-plan-symbol">填写交易意图</a>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/research/signal-desk">查看研究信号</Link>
                  </Button>
                </EmptyActionGroup>
            }
          >
              暂无待审核交易计划。先从研究信号或手工意图生成计划，补齐数量和限价后立即执行预检查。
            </EmptyState>
          ) : null}
        </div>
      </TradingSection>
    </>
  );
}

function MarketStateSnapshotPill({
  label,
  productCode,
  references,
}: {
  label: string;
  productCode: string;
  references: Record<string, unknown> | undefined;
}) {
  const reference = references?.[productCode];
  const snapshotId =
    typeof reference === "object" &&
    reference !== null &&
    !Array.isArray(reference) &&
    typeof (reference as Record<string, unknown>).snapshot_id === "string"
      ? ((reference as Record<string, unknown>).snapshot_id as string)
      : null;
  return (
    <StatusPill tone={snapshotId ? "ok" : "degraded"}>
      {snapshotId ? `${label} ${snapshotId.slice(0, 8)}` : `${label}热投影（迁移中）`}
    </StatusPill>
  );
}

function buildDataQualityIssueHref(overview: TradingOverviewRead) {
  const firstIssue =
    overview.data_quality_issues.find((issue) => issue.status === "open") ??
    overview.data_quality_issues[0];

  return firstIssue?.dataset
    ? `/data/items?dataset=${encodeURIComponent(firstIssue.dataset)}`
    : "/data/items";
}

function draftSourceText(sourceType: string) {
  if (sourceType === "strategy_signal") {
    return "策略信号";
  }
  if (sourceType === "manual") {
    return "";
  }
  return sourceType;
}

function draftSourceHintText(sourceType: string) {
  if (sourceType === "strategy_signal") {
    return "请先核对数量、限价和交易前约束，创建后立刻执行预检查。";
  }
  return "";
}

function draftMissingHintText(draftForm: TradingDraftForm) {
  if (draftForm.sourceType !== "strategy_signal") {
    return "";
  }
  const missingFields = [];
  if (!draftForm.quantity.trim()) {
    missingFields.push("数量");
  }
  if (!draftForm.limitPrice.trim()) {
    missingFields.push("限价");
  }
  if (missingFields.length === 0) {
    return "";
  }
  return `信号缺少${missingFields.join("和")}，请补齐后再创建交易意图。`;
}

function draftIntentText(draftForm: TradingDraftForm) {
  const market = draftForm.market.trim().toUpperCase();
  const symbol = draftForm.symbol.trim().toUpperCase();
  const quantity = draftForm.quantity.trim();
  const limitPrice = draftForm.limitPrice.trim();
  const sideAndSymbol = symbol ? `${sideText(draftForm.side)} ${symbol}` : sideText(draftForm.side);
  const parts = [
    sideAndSymbol,
    market,
    quantity ? `${formatQuantity(quantity)} 股` : "",
    draftForm.orderType === "limit" && limitPrice
      ? `${orderTypeText(draftForm.orderType)} ${formatMoney(limitPrice)}`
      : orderTypeText(draftForm.orderType),
  ].filter(Boolean);

  return parts.length > 1 ? `交易意图：${parts.join(" · ")}` : "";
}

function PlanActions({
  hasAccountContext,
  hasSafetyBlock,
  hasOpenDataQualityIssues,
  isSubmittingAction,
  onApprove,
  onReject,
  onRiskCheck,
  plan,
  warnReason,
}: {
  hasAccountContext: boolean;
  hasSafetyBlock: boolean;
  hasOpenDataQualityIssues: boolean;
  isSubmittingAction: boolean;
  onApprove: (plan: OrderPlanRead) => void;
  onReject: (plan: OrderPlanRead) => void;
  onRiskCheck: (plan: OrderPlanRead) => void;
  plan: OrderPlanRead;
  warnReason: string;
}) {
  const approveDisabled =
    isSubmittingAction ||
    !hasAccountContext ||
    hasSafetyBlock ||
    hasOpenDataQualityIssues ||
    plan.risk_status === "BLOCK" ||
    (plan.risk_status === "WARN" && !warnReason.trim()) ||
    !["risk_checked", "approved"].includes(plan.status);
  const riskCheckDisabled = isSubmittingAction || plan.status !== "draft";
  const rejectDisabled = isSubmittingAction || !isPlanRejectable(plan.status);

  return (
    <div className="flex flex-wrap items-start gap-2 lg:justify-end">
      <Button
        disabled={riskCheckDisabled}
        onClick={() => onRiskCheck(plan)}
        type="button"
        variant="outline"
      >
        执行预检查
      </Button>
      <Button
        aria-label={`批准 ${plan.symbol}`}
        disabled={approveDisabled}
        onClick={() => onApprove(plan)}
        type="button"
      >
        批准并提交
      </Button>
      <Button
        aria-label={`拒绝 ${plan.symbol}`}
        disabled={rejectDisabled}
        onClick={() => onReject(plan)}
        type="button"
        variant="secondary"
      >
        拒绝
      </Button>
    </div>
  );
}

function isPlanRejectable(status: string) {
  return ["draft", "risk_checked", "approved"].includes(status);
}

function isPlanTerminal(status: string) {
  return ["canceled", "filled", "rejected", "submitted"].includes(status);
}
