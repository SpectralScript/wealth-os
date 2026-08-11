"use client";

import { useState } from "react";
import Link from "next/link";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { EmptyActionGroup, EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { useNotifications } from "@/components/ui/notification";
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
import { resolveCorporateActionBrokerSettlement } from "@/lib/api/corporate-actions";
import type { CorporateActionBrokerSettlementRead } from "@/types/corporate-action";
import type { TradingOverviewRead } from "@/types/trading";

import {
  accountTypeText,
  formatDateTime,
  formatMoney,
  formatPercent,
  formatQuantity,
} from "./trading-format";
import { TerminalCashSettlementDialog } from "./terminal-cash-settlement-dialog";
import { TradingSection } from "./trading-workspace-frame";

type TradingPositionsPanelProps = {
  accessToken?: string;
  canManageCorporateActions?: boolean;
  externalExecutionClosed?: boolean;
  onUpdated?: () => Promise<void>;
  overview: TradingOverviewRead;
};

export function TradingPositionsPanel({
  accessToken,
  canManageCorporateActions = true,
  externalExecutionClosed = false,
  onUpdated,
  overview,
}: TradingPositionsPanelProps) {
  const { notify } = useNotifications();
  const [selectedSettlement, setSelectedSettlement] =
    useState<CorporateActionBrokerSettlementRead | null>(null);
  const [resolutionReason, setResolutionReason] = useState("");
  const [isResolving, setIsResolving] = useState(false);
  const positionLots = overview.position_lots ?? [];
  const corporateActionEntitlements = overview.corporate_action_entitlements ?? [];
  const reconciliationEntitlements = corporateActionEntitlements.filter(
    (entitlement) => entitlement.status === "reconciliation_required",
  );
  const positionByInstrument = new Map(
    overview.positions.map((position) => [position.instrument_id, position]),
  );
  const accountById = new Map(
    overview.accounts.map((account) => [account.id, account]),
  );

  async function handleSettlementResolution(
    resolution: "accepted_actual" | "broker_correction_pending",
  ) {
    if (!accessToken || !selectedSettlement || resolutionReason.trim().length < 10) {
      notify({ message: "请填写至少 10 个字的核对说明。", variant: "error" });
      return;
    }
    setIsResolving(true);
    try {
      await resolveCorporateActionBrokerSettlement(
        accessToken,
        selectedSettlement.id,
        {
          expected_review_version: selectedSettlement.review_version,
          resolution,
          reason: resolutionReason.trim(),
        },
      );
      notify({
        message:
          resolution === "accepted_actual"
            ? "已接受券商实际结果；账户级安全阻断仍需完整对账通过后解除。"
            : "已保留券商更正待办，公司行动差异继续阻断。",
        variant: resolution === "accepted_actual" ? "success" : "info",
      });
      setSelectedSettlement(null);
      setResolutionReason("");
      await onUpdated?.();
    } catch (error: unknown) {
      notify({
        message:
          error instanceof Error ? error.message : "公司行动差异处置失败。",
        variant: "error",
      });
    } finally {
      setIsResolving(false);
    }
  }

  return (
    <>
      <TradingSection
        description="统一查看账户现金余额、可用资金和账户属性。"
        title="资金概况"
      >
        <div className="grid gap-3 lg:grid-cols-3">
          {overview.accounts.map((account) => (
            <Card className="bg-muted/20 shadow-none" key={account.id}>
              <CardContent className="p-4">
                <p className="text-sm font-semibold text-foreground">{account.name}</p>
                <p className="mt-1 text-xs text-muted-foreground">
                  {accountTypeText(account.account_type)} · {account.currency}
                </p>
                <div className="mt-4 grid gap-2 text-sm">
                  <p className="flex justify-between gap-3">
                    <span className="text-muted-foreground">现金余额</span>
                    <span className="font-medium text-foreground">{formatMoney(account.cash_balance)}</span>
                  </p>
                  <p className="flex justify-between gap-3">
                    <span className="text-muted-foreground">可用现金</span>
                    <span className="font-medium text-foreground">{formatMoney(account.available_cash)}</span>
                  </p>
                </div>
              </CardContent>
            </Card>
          ))}
          {overview.accounts.length === 0 ? (
            <EmptyState title="暂无账户资金记录"
              action={
                <EmptyActionGroup label="账户资金恢复路径">
                  <Button asChild size="sm">
                    <Link href="/settings/trading-access">
                      {externalExecutionClosed ? "管理组合账户" : "配置交易接入"}
                    </Link>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/data/runs">同步持仓数据</Link>
                  </Button>
                </EmptyActionGroup>
            }
          >
              {externalExecutionClosed
                ? "暂无账户资金记录。先建立 WealthOS 组合账户，再通过离线导入同步已发生事实。"
                : "暂无账户资金记录。先配置交易接入并同步账户资金，确认可用现金后再创建或审核交易计划。"}
            </EmptyState>
          ) : null}
        </div>
      </TradingSection>

      <TradingSection
        description="按股权登记日冻结权益；模拟账户按实际处理日入账，券商账户只展示预期值并等待对账。成交价始终使用原始价格，避免复权与派息重复计算。"
        title="公司行动权益"
      >
        {accessToken && canManageCorporateActions ? (
          <div className="flex justify-end">
            <TerminalCashSettlementDialog
              accessToken={accessToken}
              onUpdated={onUpdated}
              overview={overview}
            />
          </div>
        ) : null}
        {reconciliationEntitlements.length > 0 ? (
          <Alert variant="destructive">
            <AlertTitle>
              {reconciliationEntitlements.length} 笔公司行动需要人工核对
            </AlertTitle>
            <AlertDescription className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <span>
                登记日账本、公司公告修订或券商实际到账存在差异，系统已停止自动改动现金和持仓。
              </span>
              <Button asChild size="sm" variant="outline">
                <Link href="/settings/trading-access">检查券商账单与对账记录</Link>
              </Button>
            </AlertDescription>
          </Alert>
        ) : null}
        <Table className="mt-3 min-w-[980px]">
          <TableHeader>
            <TableRow>
              <TableHead>证券 / 账户</TableHead>
              <TableHead>关键日期</TableHead>
              <TableHead>登记数量</TableHead>
              <TableHead>现金权益</TableHead>
              <TableHead>股份权益</TableHead>
              <TableHead>处理模式</TableHead>
              <TableHead>状态</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {corporateActionEntitlements.map((entitlement) => {
              const position = positionByInstrument.get(entitlement.instrument_id);
              const account = accountById.get(entitlement.account_id);
              const brokerSettlement = entitlement.broker_settlements?.at(-1);
              const sourceReference =
                typeof entitlement.terms.source_reference === "string"
                  ? entitlement.terms.source_reference
                  : null;
              return (
                <TableRow key={entitlement.id}>
                  <TableCell>
                    <p className="font-medium text-foreground">
                      {position?.symbol ?? entitlement.instrument_id}
                    </p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      {account?.name ?? entitlement.account_id} ·{" "}
                      {corporateActionTypeText(entitlement.action_type)}
                    </p>
                    {sourceReference ? (
                      <a
                        className="mt-1 inline-flex text-xs font-medium text-primary underline-offset-4 hover:underline"
                        href={sourceReference}
                        rel="noreferrer"
                        target="_blank"
                      >
                        查看权威原文
                      </a>
                    ) : null}
                  </TableCell>
                  <TableCell className="text-xs leading-5">
                    <p>登记 {formatPlainDate(entitlement.record_date)}</p>
                    <p>除权 {formatPlainDate(entitlement.ex_date)}</p>
                    <p>
                      派付 {formatPlainDate(entitlement.payable_date)}
                    </p>
                  </TableCell>
                  <TableCell>{formatQuantity(entitlement.quantity_basis)}</TableCell>
                  <TableCell>
                    <p className="font-medium text-foreground">
                      {formatMoney(entitlement.net_cash_amount)} {entitlement.currency}
                    </p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      税前 {formatMoney(entitlement.gross_cash_amount)} · 估算税额{" "}
                      {formatMoney(entitlement.estimated_tax_amount)}
                    </p>
                    {brokerSettlement ? (
                      <p className="mt-1 text-xs text-muted-foreground">
                        券商实际 {formatMoney(brokerSettlement.actual_net_cash)} ·
                        预扣税 {formatMoney(brokerSettlement.actual_tax)} · 现金替代{" "}
                        {formatMoney(brokerSettlement.actual_cash_in_lieu)}
                      </p>
                    ) : null}
                  </TableCell>
                  <TableCell>
                    <p>{formatShareEntitlement(entitlement.share_quantity)}</p>
                    {brokerSettlement ? (
                      <p className="mt-1 text-xs text-muted-foreground">
                        券商实际{" "}
                        {formatShareEntitlement(
                          brokerSettlement.actual_share_quantity,
                        )}
                      </p>
                    ) : null}
                  </TableCell>
                  <TableCell>
                    {entitlement.execution_mode === "simulated"
                      ? "模拟账本自动入账"
                      : "等待券商实际到账"}
                  </TableCell>
                  <TableCell>
                    <StatusPill tone={corporateActionStatusTone(entitlement.status)}>
                      {corporateActionStatusText(entitlement.status)}
                    </StatusPill>
                    {brokerSettlement?.review_status === "resolved" ? (
                      <p className="mt-1 text-xs text-muted-foreground">
                        已接受券商实际结果
                      </p>
                    ) : null}
                    {brokerSettlement?.review_status === "open" && accessToken ? (
                      <Button
                        className="mt-2"
                        onClick={() => {
                          setSelectedSettlement(brokerSettlement);
                          setResolutionReason("");
                        }}
                        size="sm"
                        variant="outline"
                      >
                        处置差异
                      </Button>
                    ) : null}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
        {corporateActionEntitlements.length === 0 ? (
          <EmptyState title="暂无公司行动权益">
            同步公司公告并形成登记日账本后，系统会在这里展示应收现金、送转股份、实际入账和券商核对状态。
          </EmptyState>
        ) : null}
      </TradingSection>

      <Dialog
        open={selectedSettlement !== null}
        onOpenChange={(open) => {
          if (!open) {
            setSelectedSettlement(null);
            setResolutionReason("");
          }
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>处置券商公司行动差异</DialogTitle>
            <DialogDescription>
              接受实际结果只关闭该笔权益差异；账户级提交阻断仍需完整券商快照对账通过后解除。
            </DialogDescription>
          </DialogHeader>
          {selectedSettlement ? (
            <div className="flex flex-col gap-4">
              <Alert variant="destructive">
                <AlertTitle>
                  {selectedSettlement.differences.length} 项预期与实际差异
                </AlertTitle>
                <AlertDescription>
                  实际现金 {formatMoney(selectedSettlement.actual_net_cash)}{" "}
                  {selectedSettlement.currency} · 实际股份{" "}
                  {formatShareEntitlement(
                    selectedSettlement.actual_share_quantity,
                  )}
                </AlertDescription>
              </Alert>
              <Field>
                <FieldLabel htmlFor="corporate-action-resolution-reason">
                  核对说明
                </FieldLabel>
                <Textarea
                  id="corporate-action-resolution-reason"
                  maxLength={2000}
                  onChange={(event) => setResolutionReason(event.target.value)}
                  placeholder="说明券商原始报表、公告修订或现金替代价格的核对依据。"
                  value={resolutionReason}
                />
                <FieldDescription>
                  至少 10 个字，结论和说明会永久写入审计证据。
                </FieldDescription>
              </Field>
            </div>
          ) : null}
          <DialogFooter>
            <Button
              disabled={isResolving}
              onClick={() => setSelectedSettlement(null)}
              type="button"
              variant="outline"
            >
              取消
            </Button>
            <Button
              disabled={isResolving}
              onClick={() =>
                void handleSettlementResolution("broker_correction_pending")
              }
              type="button"
              variant="outline"
            >
              等待券商更正
            </Button>
            <Button
              disabled={isResolving}
              onClick={() => void handleSettlementResolution("accepted_actual")}
              type="button"
            >
              接受实际结果
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <TradingSection
        description="以交易可用性为核心展示持仓数量、可用持仓、成本、价格和市值。"
        title="持仓明细"
      >
        <Table className="min-w-[760px]">
          <TableHeader>
            <TableRow>
              <TableHead>证券</TableHead>
              <TableHead>市场</TableHead>
              <TableHead>行业</TableHead>
              <TableHead>数量</TableHead>
              <TableHead>可卖</TableHead>
              <TableHead>成本</TableHead>
              <TableHead>最新价</TableHead>
              <TableHead>市值</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {overview.positions.map((position) => (
              <TableRow key={position.id}>
                <TableCell className="font-medium text-foreground">{position.symbol}</TableCell>
                <TableCell>{position.market}</TableCell>
                <TableCell>{position.industry ?? "未分类"}</TableCell>
                <TableCell>{formatQuantity(position.quantity)}</TableCell>
                <TableCell>{formatQuantity(position.available_quantity)}</TableCell>
                <TableCell>{formatMoney(position.average_cost)}</TableCell>
                <TableCell>{formatMoney(position.last_price)}</TableCell>
                <TableCell>{formatMoney(position.market_value)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {overview.positions.length === 0 ? (
          <EmptyState title="暂无持仓记录"
            action={
              <EmptyActionGroup label="持仓记录恢复路径">
                {externalExecutionClosed ? null : (
                  <Button asChild size="sm" variant="outline">
                    <Link href="/trading/plans">创建交易计划</Link>
                  </Button>
                )}
                <Button asChild size="sm" variant="outline">
                  <Link href="/data/runs">同步持仓数据</Link>
                </Button>
              </EmptyActionGroup>
          }
        >
            {externalExecutionClosed
              ? "暂无持仓记录。可通过离线账单导入已发生的持仓事实，再进行风险与建议分析。"
              : "暂无持仓记录。先同步持仓数据确认可卖数量和成本，再根据研究信号创建低频交易计划。"}
          </EmptyState>
        ) : null}
      </TradingSection>

      <TradingSection
        description="按 FIFO 成本批次保存买入来源、剩余数量和含费用成本基础；策略来源会跨交易日持续参与绩效归因。"
        title="持仓归属与成本批次"
      >
        <Table className="min-w-[860px]">
          <TableHeader>
            <TableRow>
              <TableHead>证券</TableHead>
              <TableHead>归属来源</TableHead>
              <TableHead>开仓时间</TableHead>
              <TableHead>初始数量</TableHead>
              <TableHead>剩余数量</TableHead>
              <TableHead>单位成本</TableHead>
              <TableHead>剩余成本基础</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {positionLots.map((lot) => {
              const position = positionByInstrument.get(lot.instrument_id);
              return (
                <TableRow key={lot.id}>
                  <TableCell className="font-medium text-foreground">
                    {position?.symbol ?? lot.instrument_id}
                  </TableCell>
                  <TableCell>{positionLotSourceLabel(lot)}</TableCell>
                  <TableCell>{formatDateTime(lot.opened_at)}</TableCell>
                  <TableCell>{formatQuantity(lot.original_quantity)}</TableCell>
                  <TableCell>{formatQuantity(lot.remaining_quantity)}</TableCell>
                  <TableCell>{formatMoney(lot.unit_cost)}</TableCell>
                  <TableCell>
                    {formatMoney(lot.remaining_cost_basis)} {lot.currency}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
        {positionLots.length === 0 ? (
          <EmptyState title="暂无持仓成本批次">
            首次成交或完成持仓同步后，系统会建立未分配或策略归属批次；卖出成交按 FIFO
            核销并保留实现盈亏证据。
          </EmptyState>
        ) : null}
      </TradingSection>

      <TradingSection title="暴露结构">
        <div className="grid gap-4 lg:grid-cols-2">
          <ExposureList
            externalExecutionClosed={externalExecutionClosed}
            title="市场暴露"
            values={overview.portfolio_summary?.market_exposure ?? {}}
          />
          <ExposureList
            externalExecutionClosed={externalExecutionClosed}
            title="行业暴露"
            values={overview.portfolio_summary?.industry_exposure ?? {}}
          />
        </div>
      </TradingSection>
    </>
  );
}

function formatPlainDate(value: string | null) {
  return value ? value.replaceAll("-", "/") : "待公告";
}

function formatShareEntitlement(value: string) {
  const quantity = Number(value);
  if (!Number.isFinite(quantity) || quantity === 0) {
    return "无";
  }
  return `${quantity > 0 ? "+" : ""}${formatQuantity(value)} 股`;
}

function corporateActionTypeText(actionType: string) {
  const labels: Record<string, string> = {
    cash_dividend: "现金分红",
    dividend: "现金分红",
    dividend_and_stock: "分红送转",
    stock_dividend: "送转股份",
    split: "拆股",
    reverse_split: "并股",
    terminal_cash_settlement: "终止现金结算",
  };
  return labels[actionType] ?? actionType;
}

function corporateActionStatusText(status: string) {
  const labels: Record<string, string> = {
    awaiting_accrual: "等待除权",
    accrued: "已确认待到账",
    settled: "已入账",
    awaiting_broker: "等待券商核对",
    reconciliation_required: "需要人工核对",
    superseded: "已被修订替代",
  };
  return labels[status] ?? status;
}

function corporateActionStatusTone(status: string): StatusTone {
  if (status === "settled") {
    return "ok";
  }
  if (status === "reconciliation_required") {
    return "failed";
  }
  if (status === "accrued" || status === "awaiting_broker") {
    return "degraded";
  }
  return "neutral";
}

function positionLotSourceLabel(
  lot: NonNullable<TradingOverviewRead["position_lots"]>[number],
) {
  if (lot.strategy_code) {
    return `${lot.strategy_code}${lot.strategy_version ? ` · ${lot.strategy_version}` : ""}`;
  }
  const labels: Record<string, string> = {
    manual: "手工交易",
    rebalance_proposal: "再平衡建议",
    strategy_signal: "策略信号",
    target_strategy_sleeve: "策略袖套",
    unassigned_import: "迁移持仓（未分配）",
    unassigned_position: "同步持仓（未分配）",
  };
  return labels[lot.source_type] ?? lot.source_type;
}

function ExposureList({
  externalExecutionClosed,
  title,
  values,
}: {
  externalExecutionClosed: boolean;
  title: string;
  values: Record<string, string>;
}) {
  const entries = Object.entries(values).sort(([left], [right]) =>
    left.localeCompare(right, "zh-Hans-CN"),
  );
  return (
    <Card className="bg-muted/20 shadow-none">
      <CardContent className="p-4">
        <h4 className="text-sm font-semibold text-foreground">{title}</h4>
        <div className="mt-3 flex flex-col gap-2">
          {entries.map(([label, value]) => (
            <div className="flex items-center justify-between gap-4 text-sm" key={label}>
              <span className="font-medium text-foreground">{label}</span>
              <span className="text-muted-foreground">{formatPercent(value)}</span>
            </div>
          ))}
          {entries.length === 0 ? (
            <EmptyState title="暂无暴露数据"
              action={
                <EmptyActionGroup label="暴露结构恢复路径">
                  <Button asChild size="sm">
                    <Link href="/data/runs">同步持仓数据</Link>
                  </Button>
                  {externalExecutionClosed ? null : (
                    <Button asChild size="sm" variant="outline">
                      <Link href="/trading/plans">查看交易计划</Link>
                    </Button>
                  )}
                </EmptyActionGroup>
            }
          >
              {externalExecutionClosed
                ? "暂无暴露数据。先同步账户与持仓事实，再检查组合集中度风险。"
                : "暂无暴露数据。先同步账户与持仓，形成市场和行业暴露后再检查交易计划是否会集中风险。"}
            </EmptyState>
          ) : null}
        </div>
      </CardContent>
    </Card>
  );
}
