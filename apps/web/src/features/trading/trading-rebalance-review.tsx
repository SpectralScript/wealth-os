import Link from "next/link";
import { ArrowRightLeft } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Field, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import type { FxConversionPlanRead } from "@/types/fx-conversion";
import type {
  RebalanceFxRequirementRead,
  RebalanceProposalRead,
} from "@/types/rebalance";

import {
  formatDateTime,
  formatMoney,
  formatPercent,
  formatQuantity,
  sideText,
} from "./trading-format";
import { Metric } from "./trading-rebalance-evidence";

export function BatchApprovalPanel({
  proposals,
  selectedIds,
  notes,
  isSubmitting,
  onSelectionChange,
  onNoteChange,
  onApprove,
}: {
  proposals: RebalanceProposalRead[];
  selectedIds: string[];
  notes: Record<string, string>;
  isSubmitting: boolean;
  onSelectionChange: (proposalId: string, selected: boolean) => void;
  onNoteChange: (proposalId: string, note: string) => void;
  onApprove: () => void;
}) {
  return (
    <Card className="border-primary/20 bg-primary/5 shadow-none">
      <CardContent className="flex flex-col gap-3 p-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="font-medium text-foreground">批量审批队列</p>
            <p className="mt-1 text-sm text-muted-foreground">
              逐项确认版本和说明；任一项失效或冲突时整批不生效。
            </p>
          </div>
          <Button
            disabled={isSubmitting || selectedIds.length < 2}
            onClick={onApprove}
            type="button"
          >
            批量批准已选 {selectedIds.length} 条
          </Button>
        </div>
        <div className="grid gap-2">
          {proposals.map((proposal) => {
            const checkboxId = `batch-proposal-${proposal.id}`;
            return (
              <div
                className="grid gap-3 rounded-md border border-border/70 bg-background p-3 lg:grid-cols-[auto_1fr_1.4fr] lg:items-center"
                key={proposal.id}
              >
                <Checkbox
                  aria-label={`选择建议 ${proposal.id.slice(0, 8)}`}
                  checked={selectedIds.includes(proposal.id)}
                  id={checkboxId}
                  onCheckedChange={(checked) =>
                    onSelectionChange(proposal.id, checked === true)
                  }
                />
                <FieldLabel className="cursor-pointer text-sm" htmlFor={checkboxId}>
                  <span className="font-medium text-foreground">
                    建议 {proposal.id.slice(0, 8)}
                  </span>
                  <span className="ml-2 text-muted-foreground">
                    {proposalStatusText(proposal.status)} · 买入{" "}
                    {formatMoney(proposal.gross_buy_amount)} · 卖出{" "}
                    {formatMoney(proposal.gross_sell_amount)} · v
                    {proposal.review_version}
                  </span>
                </FieldLabel>
                <Input
                  aria-label={`建议 ${proposal.id.slice(0, 8)} 批准说明`}
                  onChange={(event) =>
                    onNoteChange(proposal.id, event.target.value)
                  }
                  placeholder={
                    proposal.status === "review"
                      ? "必填：记录接受需关注项的原因"
                      : "可选：该建议的独立批准说明"
                  }
                  value={notes[proposal.id] ?? ""}
                />
              </div>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
}

function brokerFxStatusText(status: string) {
  const labels: Record<string, string> = {
    pending_submission: "等待提交",
    submission_unknown: "提交结果待确认",
    confirmation_required: "等待人工确认",
    confirmation_pending: "确认处理中",
    submitted: "券商已接受",
    awaiting_settlement: "等待资金结算",
    reconciliation_required: "需要人工对账",
    settled: "已核验结算",
    failed: "券商处理失败",
  };
  return labels[status] ?? status;
}

export function RebalanceFxRequirementPanel({
  requirements,
  fxPlans,
  accountNames,
  isSubmitting,
  onCreate,
  onApprove,
  onConfirm,
  onExecute,
  onRecalculate,
}: {
  requirements: RebalanceFxRequirementRead[];
  fxPlans: FxConversionPlanRead[];
  accountNames: Record<string, string>;
  isSubmitting: boolean;
  onCreate: (requirement: RebalanceFxRequirementRead) => void;
  onApprove: (plan: FxConversionPlanRead) => void;
  onConfirm: (plan: FxConversionPlanRead) => void;
  onExecute: (plan: FxConversionPlanRead) => void;
  onRecalculate: () => void;
}) {
  const allSettled = requirements.every(
    (requirement) => requirement.status === "settled",
  );
  return (
    <Card className="border-primary/25 bg-primary/5 shadow-none">
      <CardHeader className="gap-2 pb-3">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <div className="flex size-9 shrink-0 items-center justify-center rounded-md bg-primary/10 text-primary">
              <ArrowRightLeft className="size-4" />
            </div>
            <div>
              <CardTitle className="text-base">先补足目标币种现金</CardTitle>
              <CardDescription className="mt-1 max-w-3xl">
                汇率、点差和费用会冻结在独立换汇计划中。模拟账户原子结算；
                券商账户会等待成交与 settled cash 双重核验。结算后须重新计算，
                旧建议不会直接转成证券订单。
              </CardDescription>
            </div>
          </div>
          {allSettled ? (
            <Button
              disabled={isSubmitting}
              onClick={onRecalculate}
              type="button"
            >
              重新计算再平衡
            </Button>
          ) : null}
        </div>
      </CardHeader>
      <CardContent className="pt-0">
        <div className="mb-3 flex flex-col gap-3">
          {fxPlans
            .filter(
              (plan) =>
                plan.submission?.status === "confirmation_required" &&
                plan.submission.confirmation_id,
            )
            .map((plan) => (
              <Alert
                className="border-warning/30 bg-warning/5"
                key={plan.submission?.id}
              >
                <AlertTitle>IBKR 要求人工确认</AlertTitle>
                <AlertDescription className="mt-1 flex flex-wrap items-center justify-between gap-3">
                  <span>
                    {plan.submission?.confirmation_message ??
                      "券商返回了需要确认的换汇警告。"}
                    此确认仅适用于当前 reply ID；新警告不会被自动忽略。
                  </span>
                  <Button
                    disabled={isSubmitting}
                    onClick={() => onConfirm(plan)}
                    size="sm"
                    type="button"
                    variant="outline"
                  >
                    确认并继续
                  </Button>
                </AlertDescription>
              </Alert>
            ))}
          {fxPlans
            .filter(
              (plan) =>
                plan.submission?.status === "reconciliation_required",
            )
            .map((plan) => (
              <Alert key={plan.submission?.id} variant="destructive">
                <AlertTitle>券商换汇需要人工对账</AlertTitle>
                <AlertDescription>
                  {plan.submission?.error ??
                    "成交回报与双币种 settled cash 未能一致匹配。"}
                  系统已保留资金预占并阻断后续实盘，请先在券商对账中心处理。
                </AlertDescription>
              </Alert>
            ))}
        </div>
        <div className="overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>资金路径</TableHead>
                <TableHead>目标缺口</TableHead>
                <TableHead>预计来源支出</TableHead>
                <TableHead>汇率与成本</TableHead>
                <TableHead>状态</TableHead>
                <TableHead className="text-right">下一步</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {requirements.map((requirement) => {
                const plan =
                  fxPlans.find(
                    (candidate) =>
                      candidate.id === requirement.fx_conversion_plan_id,
                  ) ??
                  fxPlans.find(
                    (candidate) =>
                      candidate.rebalance_fx_requirement_id === requirement.id &&
                      candidate.status !== "cancelled",
                  ) ??
                  null;
                const sourceCashSufficient =
                  isRecord(requirement.evidence) &&
                  requirement.evidence.source_cash_sufficient !== false;
                return (
                  <TableRow key={requirement.id}>
                    <TableCell>
                      <span className="font-medium text-foreground">
                        {accountNames[requirement.source_account_id] ??
                          requirement.source_currency}
                      </span>
                      <span className="mx-2 text-muted-foreground">→</span>
                      <span className="font-medium text-foreground">
                        {accountNames[requirement.destination_account_id] ??
                          requirement.destination_currency}
                      </span>
                      <p className="mt-1 text-xs text-muted-foreground">
                        {requirement.source_currency} →{" "}
                        {requirement.destination_currency}
                      </p>
                      {plan ? (
                        <Badge className="mt-2" variant="outline">
                          {plan.execution_mode === "broker"
                            ? `${plan.submission?.broker_type?.toUpperCase() ?? "券商"} · ${
                                plan.submission?.environment === "production"
                                  ? "实盘"
                                  : "模拟环境"
                              }`
                            : "系统模拟结算"}
                        </Badge>
                      ) : null}
                    </TableCell>
                    <TableCell>
                      {formatMoney(requirement.required_destination_amount)}{" "}
                      {requirement.destination_currency}
                    </TableCell>
                    <TableCell>
                      {formatMoney(
                        plan?.estimated_source_debit ??
                          requirement.estimated_source_sell_amount,
                      )}{" "}
                      {requirement.source_currency}
                      {!sourceCashSufficient ? (
                        <p className="mt-1 text-xs text-destructive">
                          当前来源现金不足
                        </p>
                      ) : null}
                    </TableCell>
                    <TableCell>
                      <span className="block">
                        {plan?.estimated_execution_rate ??
                          requirement.reference_rate}
                      </span>
                      <span className="mt-1 block text-xs text-muted-foreground">
                        {plan
                          ? `点差 ${plan.spread_bps} bps · 费用 ${formatMoney(
                              plan.fee_amount,
                            )} ${plan.source_currency}`
                          : "生成计划后冻结保守点差与费用"}
                      </span>
                    </TableCell>
                    <TableCell>
                      <StatusPill
                        tone={
                          requirement.status === "settled"
                            ? "ok"
                            : plan?.submission?.status ===
                                "reconciliation_required" ||
                              plan?.submission?.status === "failed"
                              ? "failed"
                              : plan?.submission?.status ===
                                  "confirmation_required" ||
                                plan?.submission?.status ===
                                  "submission_unknown" ||
                                plan?.submission?.status ===
                                  "awaiting_settlement"
                                ? "degraded"
                            : plan?.status === "approved"
                              ? "degraded"
                              : "neutral"
                        }
                      >
                        {requirement.status === "settled"
                          ? "已结算"
                          : plan?.submission
                            ? brokerFxStatusText(plan.submission.status)
                          : plan?.status === "approved"
                            ? "已批准"
                            : plan?.status === "draft"
                              ? "待批准"
                              : "待建计划"}
                      </StatusPill>
                      {plan ? (
                        <p className="mt-1 text-xs text-muted-foreground">
                          {plan.submission
                            ? `预占 ${formatMoney(
                                plan.submission.reserved_source_cash,
                              )} ${plan.source_currency}`
                            : `报价有效至 ${formatDateTime(
                                plan.quote_expires_at,
                              )}`}
                        </p>
                      ) : null}
                    </TableCell>
                    <TableCell className="text-right">
                      {!plan && requirement.status === "required" ? (
                        <Button
                          disabled={isSubmitting || !sourceCashSufficient}
                          onClick={() => onCreate(requirement)}
                          size="sm"
                          type="button"
                        >
                          生成换汇计划
                        </Button>
                      ) : null}
                      {plan?.status === "draft" ? (
                        <Button
                          disabled={isSubmitting}
                          onClick={() => onApprove(plan)}
                          size="sm"
                          type="button"
                        >
                          核对并批准
                        </Button>
                      ) : null}
                      {plan?.status === "approved" ? (
                        <Button
                          disabled={isSubmitting}
                          onClick={() => onExecute(plan)}
                          size="sm"
                          type="button"
                        >
                          {plan.execution_mode === "broker"
                            ? "提交 IBKR 换汇"
                            : "执行模拟换汇"}
                        </Button>
                      ) : null}
                      {requirement.status === "settled" ? (
                        <span className="text-xs text-muted-foreground">
                          等待重新计算
                        </span>
                      ) : null}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </div>
      </CardContent>
    </Card>
  );
}

export function ProposalReview({
  proposal,
  accountNames,
  adjustmentQuantities,
  adjustmentReason,
  approvalNote,
  fxPlans,
  isSubmitting,
  onAdjust,
  onAdjustmentQuantityChange,
  onAdjustmentReasonChange,
  onApprovalNoteChange,
  onApprove,
  onApproveFxPlan,
  onConfirmBrokerFxPlan,
  onCreateFxPlan,
  onConvert,
  onExecuteFxPlan,
  onRecalculate,
  onReject,
}: {
  proposal: RebalanceProposalRead;
  accountNames: Record<string, string>;
  adjustmentQuantities: Record<string, string>;
  adjustmentReason: string;
  approvalNote: string;
  fxPlans: FxConversionPlanRead[];
  isSubmitting: boolean;
  onAdjust: () => void;
  onAdjustmentQuantityChange: (legId: string, value: string) => void;
  onAdjustmentReasonChange: (value: string) => void;
  onApprovalNoteChange: (value: string) => void;
  onApprove: () => void;
  onApproveFxPlan: (plan: FxConversionPlanRead) => void;
  onConfirmBrokerFxPlan: (plan: FxConversionPlanRead) => void;
  onCreateFxPlan: (requirement: RebalanceFxRequirementRead) => void;
  onConvert: () => void;
  onExecuteFxPlan: (plan: FxConversionPlanRead) => void;
  onRecalculate: () => void;
  onReject: () => void;
}) {
  const riskModel = isRecord(proposal.input_snapshot.risk_model)
    ? proposal.input_snapshot.risk_model
    : null;
  const targetRisk =
    riskModel && isRecord(riskModel.target) ? riskModel.target : null;
  const proposalCurrency =
    proposal.base_currency ??
    (typeof proposal.input_snapshot.money_fields_currency === "string"
      ? proposal.input_snapshot.money_fields_currency
      : null);
  const formatProposalMoney = (value: string) =>
    `${formatMoney(value)}${proposalCurrency ? ` ${proposalCurrency}` : ""}`;
  const calendarSnapshotId = marketStateSnapshotId(
    proposal.market_state_dataset_refs,
    "cn_a_trade_calendar",
  );
  const tradingStatusSnapshotId = marketStateSnapshotId(
    proposal.market_state_dataset_refs,
    "cn_a_trading_statuses",
  );
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap gap-2">
        <StatusPill tone={proposal.dataset_snapshot_id ? "ok" : "degraded"}>
          {proposal.dataset_snapshot_id
            ? `交易 Snapshot ${proposal.dataset_snapshot_id.slice(0, 8)}`
            : "兼容热投影（迁移中）"}
        </StatusPill>
        {proposal.dataset_read_mode === "dataset_snapshot" ? (
          <StatusPill tone="neutral">production Release</StatusPill>
        ) : null}
        <StatusPill tone={calendarSnapshotId ? "ok" : "degraded"}>
          {calendarSnapshotId
            ? `交易日历 ${calendarSnapshotId.slice(0, 8)}`
            : "交易日历热投影（迁移中）"}
        </StatusPill>
        <StatusPill tone={tradingStatusSnapshotId ? "ok" : "degraded"}>
          {tradingStatusSnapshotId
            ? `交易状态 ${tradingStatusSnapshotId.slice(0, 8)}`
            : "交易状态热投影（迁移中）"}
        </StatusPill>
      </div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Metric
          label="组合账户权益"
          value={formatProposalMoney(proposal.total_equity)}
        />
        <Metric
          label="执行账户"
          value={`${proposal.account_ids?.length ?? 1} 个`}
        />
        <Metric
          label="预计买入"
          value={formatProposalMoney(proposal.gross_buy_amount)}
        />
        <Metric
          label="预计卖出"
          value={formatProposalMoney(proposal.gross_sell_amount)}
        />
        <Metric
          label="预计费用"
          value={formatProposalMoney(proposal.estimated_fee_amount)}
        />
        <Metric
          label="预计滑点"
          value={formatProposalMoney(proposal.estimated_slippage_amount)}
        />
        <Metric
          label="预计现金变化"
          value={formatProposalMoney(proposal.estimated_net_cash_change)}
        />
        <Metric
          label="当前压力损失"
          value={formatPercent(proposal.current_stress_loss)}
        />
        <Metric
          label="目标压力损失"
          value={formatPercent(proposal.target_stress_loss)}
        />
        <Metric
          label="最大单票压力贡献"
          value={formatPercent(proposal.max_position_stress_contribution)}
        />
        <Metric label="预计换手" value={formatPercent(proposal.estimated_turnover)} />
        {targetRisk ? (
          <>
            <Metric
              label="目标年化波动率"
              value={formatPercent(String(targetRisk.annualized_volatility ?? 0))}
            />
            <Metric
              label="目标单日 VaR"
              value={formatMoney(String(targetRisk.daily_var_95 ?? 0))}
            />
            <Metric
              label="目标集中度 HHI"
              value={formatPercent(String(targetRisk.concentration_hhi ?? 0))}
            />
            <Metric
              label="风险模型"
              value={String(riskModel?.model_version ?? "未绑定")}
            />
          </>
        ) : null}
        <Metric label="建议状态" value={proposalStatusText(proposal.status)} />
      </div>

      {proposal.status === "superseded" ? (
        <Alert className="border-warning/30 bg-warning/5">
          <AlertTitle>建议已失效</AlertTitle>
          <AlertDescription>
            投资政策、风险预算或目标组合已有新版本；该建议仅保留审计，不可再批准或转单。
          </AlertDescription>
        </Alert>
      ) : null}

      {proposal.status === "rejected" && proposal.rejection_reason ? (
        <Alert className="border-muted-foreground/20 bg-muted/20">
          <AlertTitle>建议已拒绝</AlertTitle>
          <AlertDescription>{proposal.rejection_reason}</AlertDescription>
        </Alert>
      ) : null}

      {proposal.status === "blocked" && proposal.blocking_reason ? (
        <Alert variant="destructive">
          <AlertTitle>建议存在阻断项</AlertTitle>
          <AlertDescription>{proposal.blocking_reason}</AlertDescription>
        </Alert>
      ) : null}

      {(proposal.fx_requirements?.length ?? 0) > 0 ? (
        <RebalanceFxRequirementPanel
          accountNames={accountNames}
          fxPlans={fxPlans}
          isSubmitting={isSubmitting}
          onApprove={onApproveFxPlan}
          onConfirm={onConfirmBrokerFxPlan}
          onCreate={onCreateFxPlan}
          onExecute={onExecuteFxPlan}
          onRecalculate={onRecalculate}
          requirements={proposal.fx_requirements ?? []}
        />
      ) : null}

      <div className="overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>证券</TableHead>
              <TableHead>执行账户</TableHead>
              <TableHead>方向</TableHead>
              <TableHead>当前 → 目标</TableHead>
              <TableHead>建议数量</TableHead>
              <TableHead>参考价 → 估算成交价</TableHead>
              <TableHead>毛金额</TableHead>
              <TableHead>费用 / 滑点</TableHead>
              <TableHead>净现金影响</TableHead>
              <TableHead>状态与说明</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {proposal.legs.map((leg) => {
              const canAdjust =
                ["calculated", "review"].includes(proposal.status) &&
                ["ready", "warning"].includes(leg.recommendation_status);
              const adjustmentQuantity =
                adjustmentQuantities[leg.id] ?? leg.suggested_quantity;
              const isAdjusted =
                Number(leg.suggested_quantity) !== Number(leg.recommended_quantity);
              return (
              <TableRow key={leg.id}>
                <TableCell className="font-medium text-foreground">
                  {leg.symbol}
                  <span className="ml-1 text-xs text-muted-foreground">{leg.market}</span>
                </TableCell>
                <TableCell>
                  {leg.account_id
                    ? accountNames[leg.account_id] ?? leg.account_id.slice(0, 8)
                    : accountNames[proposal.account_id] ?? proposal.account_id.slice(0, 8)}
                </TableCell>
                <TableCell>{sideText(leg.side)}</TableCell>
                <TableCell>
                  {formatPercent(leg.current_weight)} → {formatPercent(leg.target_weight)}
                </TableCell>
                <TableCell>
                  {canAdjust ? (
                    <div className="flex min-w-40 flex-col gap-1.5">
                      <div className="flex items-center gap-1.5">
                        <Input
                          aria-label={`${leg.symbol} 调整数量`}
                          className="h-8 w-28"
                          max={leg.recommended_quantity}
                          min="0"
                          onChange={(event) =>
                            onAdjustmentQuantityChange(leg.id, event.target.value)
                          }
                          step={Math.max(leg.lot_size, 1)}
                          type="number"
                          value={adjustmentQuantity}
                        />
                        <Button
                          className="h-8 px-2"
                          onClick={() => onAdjustmentQuantityChange(leg.id, "0")}
                          type="button"
                          variant="outline"
                        >
                          跳过
                        </Button>
                      </div>
                      <span className="text-xs text-muted-foreground">
                        算法原始 {formatQuantity(leg.recommended_quantity)} · 每手{" "}
                        {leg.lot_size}
                        {isAdjusted ? " · 已人工调整" : ""}
                      </span>
                    </div>
                  ) : (
                    <>
                      {formatQuantity(leg.suggested_quantity)}
                      {isAdjusted ? (
                        <p className="text-xs text-muted-foreground">
                          算法原始 {formatQuantity(leg.recommended_quantity)}
                        </p>
                      ) : null}
                    </>
                  )}
                </TableCell>
                <TableCell>
                  {formatMoney(leg.reference_price)} →{" "}
                  {formatMoney(leg.estimated_execution_price)}
                  {leg.currency ? ` ${leg.currency}` : ""}
                </TableCell>
                <TableCell>
                  {formatMoney(leg.estimated_amount)}
                  {leg.currency ? ` ${leg.currency}` : ""}
                </TableCell>
                <TableCell>
                  <span className="block">
                    {formatMoney(leg.estimated_fee)} /{" "}
                    {formatMoney(leg.estimated_slippage)}
                  </span>
                  {(leg.estimated_fee_breakdown ?? []).some(
                    (item) => Number(item.amount) !== 0,
                  ) ? (
                    <span className="mt-1 block max-w-72 text-xs text-muted-foreground">
                      {(leg.estimated_fee_breakdown ?? [])
                        .filter((item) => Number(item.amount) !== 0)
                        .map((item) => `${item.name} ${formatMoney(item.amount)}`)
                        .join(" · ")}
                    </span>
                  ) : null}
                </TableCell>
                <TableCell>
                  {formatMoney(leg.estimated_net_cash_effect)}
                  {leg.currency ? ` ${leg.currency}` : ""}
                </TableCell>
                <TableCell>
                  <StatusPill tone={legStatusTone(leg.status)}>
                    {legStatusText(leg.status)}
                  </StatusPill>
                  {leg.reason ? (
                    <p className="mt-1 max-w-64 text-xs text-muted-foreground">{leg.reason}</p>
                  ) : null}
                  <p className="mt-1 max-w-72 text-xs text-muted-foreground">
                    {executionConstraintSummary(leg.execution_constraints)}
                  </p>
                </TableCell>
              </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>

      {["calculated", "review"].includes(proposal.status) ? (
        <Card className="border-primary/20 bg-primary/5 shadow-none">
          <CardContent className="grid gap-3 p-4 lg:grid-cols-[1fr_auto] lg:items-end">
            <Field>
              <FieldLabel htmlFor="rebalance-adjustment-reason">
                建议调整原因
              </FieldLabel>
              <Textarea
                id="rebalance-adjustment-reason"
                onChange={(event) => onAdjustmentReasonChange(event.target.value)}
                placeholder="例如：分批建仓降低冲击；本轮跳过流动性不足的证券"
                value={adjustmentReason}
              />
              <p className="text-xs text-muted-foreground">
                只能按每手下调，数量 0 表示跳过；保存后费用、滑点、现金和换手将同步重算。
              </p>
            </Field>
            <Button disabled={isSubmitting} onClick={onAdjust} type="button" variant="outline">
              保存建议调整
            </Button>
          </CardContent>
        </Card>
      ) : null}

      {proposal.adjustments.length > 0 ? (
        <div className="rounded-lg border border-border/70 bg-muted/20 p-4">
          <p className="text-sm font-medium text-foreground">人工调整记录</p>
          <div className="mt-2 flex flex-col gap-2">
            {[...proposal.adjustments].reverse().map((adjustment) => (
              <div
                className="flex flex-wrap items-baseline justify-between gap-2 text-sm"
                key={adjustment.id}
              >
                <span className="text-foreground">
                  v{adjustment.version} · {adjustment.reason}
                </span>
                <span className="text-xs text-muted-foreground">
                  {adjustment.changes.length} 个调仓腿 ·{" "}
                  {formatDateTime(adjustment.created_at)}
                </span>
              </div>
            ))}
          </div>
        </div>
      ) : null}

      <div className="grid gap-3 lg:grid-cols-[1fr_auto] lg:items-end">
        <Field>
          <FieldLabel htmlFor="rebalance-approval-note">审查说明</FieldLabel>
          <Textarea
            id="rebalance-approval-note"
            onChange={(event) => onApprovalNoteChange(event.target.value)}
            placeholder={
              proposal.status === "review"
                ? "存在需关注项，必须记录接受原因和后续处理方式"
                : "可选：记录本次再平衡的判断与执行边界"
            }
            value={approvalNote}
          />
        </Field>
        <div className="flex flex-wrap gap-2">
          {["calculated", "review"].includes(proposal.status) ? (
            <Button disabled={isSubmitting} onClick={onApprove} type="button">
              批准建议
            </Button>
          ) : null}
          {["calculated", "review", "blocked", "approved"].includes(
            proposal.status,
          ) ? (
            <Button
              disabled={isSubmitting}
              onClick={onReject}
              type="button"
              variant="outline"
            >
              拒绝建议
            </Button>
          ) : null}
          {proposal.status === "approved" ? (
            <Button disabled={isSubmitting} onClick={onConvert} type="button">
              生成订单草稿
            </Button>
          ) : null}
          {proposal.status === "converted" ? (
            <Button asChild>
              <Link href="/trading/plans">进入交易计划</Link>
            </Button>
          ) : null}
        </div>
      </div>
      <p className="text-xs text-muted-foreground">
        建议第 {proposal.generation} 代 · 审查版本 {proposal.review_version} · 有效期至{" "}
        {formatDateTime(proposal.expires_at)}。生成草稿后仍需逐笔预检查和人工确认。
      </p>
    </div>
  );
}
function proposalStatusText(status: string) {
  const labels: Record<string, string> = {
    approved: "已批准",
    blocked: "已阻断",
    calculated: "待审查",
    converted: "已生成草稿",
    expired: "已过期",
    review: "需关注",
    rejected: "已拒绝",
    superseded: "已失效",
  };
  return labels[status] ?? status;
}


function legStatusText(status: string) {
  const labels: Record<string, string> = {
    blocked: "阻断",
    converted: "已生成草稿",
    ready: "可执行",
    skipped: "无需调整",
    warning: "需关注",
  };
  return labels[status] ?? status;
}

function legStatusTone(status: string): StatusTone {
  if (status === "blocked") {
    return "failed";
  }
  if (status === "warning") {
    return "degraded";
  }
  if (status === "ready" || status === "converted") {
    return "ok";
  }
  return "neutral";
}

function executionConstraintSummary(constraints: Record<string, unknown>) {
  const valuation = isRecord(constraints.valuation) ? constraints.valuation : {};
  const calendar = isRecord(constraints.calendar) ? constraints.calendar : {};
  const rules = Array.isArray(constraints.market_rules)
    ? constraints.market_rules
    : [];
  const pending = isRecord(constraints.pending_order_netting)
    ? constraints.pending_order_netting
    : {};
  const liquidity = isRecord(constraints.liquidity) ? constraints.liquidity : null;
  const sourceLabels: Record<string, string> = {
    daily_close: "正式日线收盘价",
    missing: "缺少估值",
    position_last_price: "持仓最新价",
  };
  const calendarLabels: Record<string, string> = {
    closed: "目标日休市",
    missing: "缺少交易日历",
    open: "目标日开市",
  };
  const source = String(valuation.source ?? "missing");
  const tradeDate = valuation.trade_date ? ` ${String(valuation.trade_date)}` : "";
  const calendarStatus = String(calendar.status ?? "missing");
  const pendingBuy = Number(pending.pending_buy_quantity ?? 0);
  const pendingSell = Number(pending.pending_sell_quantity ?? 0);
  const pendingSummary =
    pendingBuy > 0 || pendingSell > 0
      ? ` · 活动订单净额：待买 ${formatQuantity(pendingBuy)} / 待卖 ${formatQuantity(pendingSell)}`
      : "";
  const liquiditySummary = liquidity
    ? ` · 流动性：${String(liquidity.sample_count ?? 0)} 日样本，退出 ${
        liquidity.position_exit_days === null
          ? "不可估算"
          : `${Number(liquidity.position_exit_days ?? 0).toFixed(2)} 天`
      }`
    : "";
  return `估值：${sourceLabels[source] ?? source}${tradeDate} · ${
    calendarLabels[calendarStatus] ?? calendarStatus
  } · 市场规则 ${rules.length} 条${pendingSummary}${liquiditySummary}`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function marketStateSnapshotId(
  references: Record<string, unknown> | undefined,
  productCode: string,
) {
  if (!references || !isRecord(references[productCode])) {
    return null;
  }
  const snapshotId = references[productCode].snapshot_id;
  return typeof snapshotId === "string" ? snapshotId : null;
}
