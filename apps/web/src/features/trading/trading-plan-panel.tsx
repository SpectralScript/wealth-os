import { FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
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
  orderTypeText,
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
  isSubmittingAction: boolean;
  onDraftChange: (patch: Partial<TradingDraftForm>) => void;
  onCreatePlan: (event: FormEvent<HTMLFormElement>) => void;
  onRiskCheck: (plan: OrderPlanRead) => void;
  onApprove: (plan: OrderPlanRead) => void;
  onReject: (plan: OrderPlanRead) => void;
  onWarnReasonChange: (planId: string, reason: string) => void;
};

export function TradingPlanPanel({
  overview,
  draftForm,
  warnReasons,
  isSubmittingAction,
  onDraftChange,
  onCreatePlan,
  onRiskCheck,
  onApprove,
  onReject,
  onWarnReasonChange,
}: TradingPlanPanelProps) {
  return (
    <>
      <TradingSection
        description="把手工指令或策略候选沉淀为可检查、可确认的交易意图。"
        title="新建交易意图"
      >
        <form
          className="grid gap-3 md:grid-cols-2 xl:grid-cols-[1fr_0.8fr_0.7fr_0.7fr_0.7fr_0.7fr_auto] xl:items-end"
          onSubmit={(event) => void onCreatePlan(event)}
        >
          <Label className="flex flex-col gap-2">
            证券代码
            <Input
              onChange={(event) => onDraftChange({ symbol: event.target.value })}
              value={draftForm.symbol}
            />
          </Label>
          <Label className="flex flex-col gap-2">
            市场
            <Input
              onChange={(event) => onDraftChange({ market: event.target.value })}
              value={draftForm.market}
            />
          </Label>
          <div className="flex flex-col gap-2">
            <Label>方向</Label>
            <Select
              onValueChange={(value) => onDraftChange({ side: value as OrderSide })}
              value={draftForm.side}
            >
              <SelectTrigger aria-label="方向">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  <SelectItem value="buy">买入</SelectItem>
                  <SelectItem value="sell">卖出</SelectItem>
                </SelectGroup>
              </SelectContent>
            </Select>
          </div>
          <div className="flex flex-col gap-2">
            <Label>类型</Label>
            <Select
              onValueChange={(value) => onDraftChange({ orderType: value as OrderType })}
              value={draftForm.orderType}
            >
              <SelectTrigger aria-label="类型">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  <SelectItem value="limit">限价</SelectItem>
                  <SelectItem value="market">市价</SelectItem>
                </SelectGroup>
              </SelectContent>
            </Select>
          </div>
          <Label className="flex flex-col gap-2">
            数量
            <Input
              onChange={(event) => onDraftChange({ quantity: event.target.value })}
              value={draftForm.quantity}
            />
          </Label>
          <Label className="flex flex-col gap-2">
            限价
            <Input
              onChange={(event) => onDraftChange({ limitPrice: event.target.value })}
              value={draftForm.limitPrice}
            />
          </Label>
          <Button disabled={isSubmittingAction || !overview.context.portfolio_id} type="submit">
            新建交易意图
          </Button>
        </form>
      </TradingSection>

      <TradingSection
        description="先完成交易前检查，再处理预警说明和人工确认；确认后进入订单执行。"
        title="计划审核队列"
      >
        <div className="flex flex-col gap-3">
          {overview.order_plans.map((plan) => (
            <article className="rounded-md border border-border bg-surface p-4" key={plan.id}>
              <div className="grid gap-4 lg:grid-cols-[1fr_auto]">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusPill tone={riskTone(plan.risk_status)}>
                      {riskStatusText(plan.risk_status)}
                    </StatusPill>
                    <span className="text-sm font-semibold text-foreground">{plan.symbol}</span>
                    <span className="text-sm text-muted-foreground">
                      {sideText(plan.side)} {plan.quantity} · {orderTypeText(plan.order_type)}
                    </span>
                  </div>
                  <p className="mt-2 text-sm text-muted-foreground">
                    {planStatusText(plan.status)} · 预计金额 {plan.estimated_amount}
                  </p>
                  {plan.risk_status === "WARN" ? (
                    <Textarea
                      className="mt-3"
                      onChange={(event) => onWarnReasonChange(plan.id, event.target.value)}
                      placeholder="填写预警说明"
                      value={warnReasons[plan.id] ?? plan.warn_reason ?? ""}
                    />
                  ) : null}
                </div>
                <PlanActions
                  isSubmittingAction={isSubmittingAction}
                  onApprove={onApprove}
                  onReject={onReject}
                  onRiskCheck={onRiskCheck}
                  plan={plan}
                  warnReason={warnReasons[plan.id] ?? plan.warn_reason ?? ""}
                />
              </div>
            </article>
          ))}
          {overview.order_plans.length === 0 ? (
            <p className="text-sm text-muted-foreground">暂无待审核交易计划。</p>
          ) : null}
        </div>
      </TradingSection>
    </>
  );
}

function PlanActions({
  isSubmittingAction,
  onApprove,
  onReject,
  onRiskCheck,
  plan,
  warnReason,
}: {
  isSubmittingAction: boolean;
  onApprove: (plan: OrderPlanRead) => void;
  onReject: (plan: OrderPlanRead) => void;
  onRiskCheck: (plan: OrderPlanRead) => void;
  plan: OrderPlanRead;
  warnReason: string;
}) {
  const approveDisabled =
    isSubmittingAction ||
    plan.risk_status === "BLOCK" ||
    (plan.risk_status === "WARN" && !warnReason.trim()) ||
    !["risk_checked", "approved"].includes(plan.status);

  return (
    <div className="flex flex-wrap items-start gap-2 lg:justify-end">
      <Button
        disabled={isSubmittingAction}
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
        disabled={isSubmittingAction}
        onClick={() => onReject(plan)}
        type="button"
        variant="secondary"
      >
        拒绝
      </Button>
    </div>
  );
}
