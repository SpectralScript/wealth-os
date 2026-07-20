"use client";

import Link from "next/link";
import { useState } from "react";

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
import { Field, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { StatusPill } from "@/components/ui/status-pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Textarea } from "@/components/ui/textarea";
import type { OrderRead } from "@/types/order";
import type { TradingOverviewRead } from "@/types/trading";

import {
  brokerTypeText,
  formatDateTime,
  formatMoney,
  formatQuantity,
  orderStatusText,
  orderTone,
  safetyEnvironmentText,
  sideText,
} from "./trading-format";
import { TradingSection } from "./trading-workspace-frame";

type TradingExecutionPanelProps = {
  overview: TradingOverviewRead;
  isSubmittingAction: boolean;
  onCancel: (order: OrderRead, reason: string) => void;
  onSimulateFill: (order: OrderRead, quantity: string) => void;
};

export function TradingExecutionPanel({
  overview,
  isSubmittingAction,
  onCancel,
  onSimulateFill,
}: TradingExecutionPanelProps) {
  const [cancelOrder, setCancelOrder] = useState<OrderRead | null>(null);
  const [cancelReason, setCancelReason] = useState("");
  const [fillOrder, setFillOrder] = useState<OrderRead | null>(null);
  const [fillQuantity, setFillQuantity] = useState("");

  function closeCancelDialog() {
    setCancelOrder(null);
    setCancelReason("");
  }

  function closeFillDialog() {
    setFillOrder(null);
    setFillQuantity("");
  }

  return (
    <>
      <TradingSection
        description="只呈现已经通过确认并进入执行系统的订单。"
        title="执行订单"
      >
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>证券</TableHead>
              <TableHead>状态</TableHead>
              <TableHead>方向</TableHead>
              <TableHead>成交进度</TableHead>
              <TableHead>活动预占</TableHead>
              <TableHead>提交复核</TableHead>
              <TableHead>券商</TableHead>
              <TableHead>操作</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {overview.orders.map((order) => {
              const filledTrade = overview.trades.find((trade) => trade.order_id === order.id);
              const canSimulateFill =
                order.broker_type === "simulated" &&
                ["submitted", "partially_filled"].includes(order.status);
              const canCancel = ["submitted", "partially_filled"].includes(order.status);
              const actionLabel =
                order.status === "filled"
                  ? "已完成"
                  : order.status === "cancel_pending"
                    ? "等待券商撤单确认"
                  : order.broker_type === "simulated"
                    ? "暂无操作"
                    : "等待券商回报";
              return (
                <TableRow id={`order-${order.id}`} key={order.id}>
                  <TableCell className="font-medium text-foreground">{order.symbol}</TableCell>
                  <TableCell>
                    <StatusPill tone={orderTone(order.status)}>
                      {orderStatusText(order.status)}
                    </StatusPill>
                  </TableCell>
                  <TableCell>{sideText(order.side)}</TableCell>
                  <TableCell>
                    <span className="block">
                      {formatQuantity(order.filled_quantity)} / {formatQuantity(order.quantity)}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      剩余 {formatQuantity(order.remaining_quantity)}
                    </span>
                  </TableCell>
                  <TableCell>
                    {order.reservation_status === "active"
                      ? order.side === "buy"
                        ? `${formatMoney(order.reserved_cash)} 现金`
                        : `${formatQuantity(order.reserved_quantity)} 股可卖`
                      : order.reservation_status === "released"
                        ? "已释放"
                        : "无"}
                  </TableCell>
                  <TableCell>
                    <span className="block">{submissionMarketStatusText(order)}</span>
                    {order.submission_checked_at ? (
                      <span className="text-xs text-muted-foreground">
                        {formatDateTime(order.submission_checked_at)}
                      </span>
                    ) : null}
                  </TableCell>
                  <TableCell>
                    <span className="block">{brokerTypeText(order.broker_type)}</span>
                    {order.broker_status ? (
                      <span className="text-xs text-muted-foreground">
                        {order.broker_status}
                        {order.broker_order_id ? ` · ${order.broker_order_id}` : ""}
                      </span>
                    ) : null}
                  </TableCell>
                  <TableCell>
                    {canSimulateFill || canCancel ? (
                      <div className="flex flex-wrap gap-2">
                        {canSimulateFill ? (
                          <Button
                            disabled={isSubmittingAction}
                            onClick={() => {
                              setFillOrder(order);
                              setFillQuantity(order.remaining_quantity);
                            }}
                            type="button"
                            variant="outline"
                          >
                            模拟成交
                          </Button>
                        ) : null}
                        <Button
                          disabled={isSubmittingAction}
                          onClick={() => setCancelOrder(order)}
                          type="button"
                          variant="ghost"
                        >
                          {order.broker_type === "simulated" ? "撤销订单" : "请求撤单"}
                        </Button>
                      </div>
                    ) : order.status === "cancel_pending" ? (
                      <span className="text-sm text-muted-foreground">{actionLabel}</span>
                    ) : filledTrade ? (
                      <Button asChild size="sm" variant="outline">
                        <Link href={`/reviews/trades?trade_id=${filledTrade.id}`}>进入交易复盘</Link>
                      </Button>
                    ) : (
                      <span className="text-sm text-muted-foreground">{actionLabel}</span>
                    )}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
        {overview.orders.length === 0 ? (
          <EmptyState title="暂无执行订单"
            action={
              <EmptyActionGroup label="执行订单恢复路径">
                <Button asChild size="sm">
                  <Link href="/trading/plans">查看交易计划</Link>
                </Button>
                <Button asChild size="sm" variant="outline">
                  <Link href="/trading/risk">查看风控与安全</Link>
                </Button>
              </EmptyActionGroup>
            }
          >
            暂无执行订单。先回到交易计划完成预检查和确认，通过后订单才会进入执行队列。
          </EmptyState>
        ) : null}
      </TradingSection>

      <Dialog
        open={fillOrder !== null}
        onOpenChange={(open) => {
          if (!open) {
            closeFillDialog();
          }
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>登记模拟成交数量</DialogTitle>
            <DialogDescription>
              可一次全部成交，也可先登记部分成交。未成交数量对应的现金或可卖数量会继续预占。
            </DialogDescription>
          </DialogHeader>
          <Field>
            <FieldLabel htmlFor="order-fill-quantity">
              本次成交数量
              {fillOrder ? `（剩余 ${formatQuantity(fillOrder.remaining_quantity)}）` : ""}
            </FieldLabel>
            <Input
              id="order-fill-quantity"
              inputMode="decimal"
              min="0"
              onChange={(event) => setFillQuantity(event.target.value)}
              step="0.0001"
              type="number"
              value={fillQuantity}
            />
          </Field>
          <DialogFooter>
            <Button onClick={closeFillDialog} type="button" variant="ghost">
              取消
            </Button>
            <Button
              disabled={
                isSubmittingAction ||
                !fillOrder ||
                !fillQuantity.trim() ||
                Number(fillQuantity) <= 0 ||
                Number(fillQuantity) > Number(fillOrder.remaining_quantity)
              }
              onClick={() => {
                if (!fillOrder) {
                  return;
                }
                onSimulateFill(fillOrder, fillQuantity);
                closeFillDialog();
              }}
              type="button"
            >
              确认模拟成交
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <Dialog
        open={cancelOrder !== null}
        onOpenChange={(open) => {
          if (!open) {
            closeCancelDialog();
          }
        }}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>
              {cancelOrder?.broker_type === "simulated"
                ? "确认撤销模拟订单"
                : "确认向券商请求撤单"}
            </DialogTitle>
            <DialogDescription>
              {cancelOrder?.broker_type === "simulated"
                ? "撤销后会立即释放该订单占用的现金或可卖数量，并保留撤单原因作为审计证据。"
                : "系统只发送撤单请求。在券商返回最终撤单回报前，订单仍可能成交，现金或可卖数量继续保持预占。"}
            </DialogDescription>
          </DialogHeader>
          <Field>
            <FieldLabel htmlFor="order-cancel-reason">撤单原因</FieldLabel>
            <Textarea
              id="order-cancel-reason"
              onChange={(event) => setCancelReason(event.target.value)}
              placeholder="例如：价格条件变化，等待下一交易日重新评估"
              value={cancelReason}
            />
          </Field>
          <DialogFooter>
            <Button onClick={closeCancelDialog} type="button" variant="outline">
              保留订单
            </Button>
            <Button
              disabled={isSubmittingAction || !cancelReason.trim()}
              onClick={() => {
                if (cancelOrder && cancelReason.trim()) {
                  onCancel(cancelOrder, cancelReason.trim());
                  closeCancelDialog();
                }
              }}
              type="button"
              variant="destructive"
            >
              {cancelOrder?.broker_type === "simulated"
                ? "确认撤销并释放预占"
                : "发送撤单请求"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      <TradingSection
        description="跟踪执行连接是否可用，以及是否支持当前订单提交和查询。"
        title="执行连接"
      >
        <div className="grid gap-3 lg:grid-cols-2">
          {overview.broker_status.connections.map((connection) => (
            <Card className="bg-muted/20 shadow-none" key={connection.id}>
              <CardContent className="p-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="text-sm font-semibold text-foreground">{connection.display_name}</p>
                  <StatusPill tone={connection.status === "connected" ? "ok" : "failed"}>
                    {connection.status === "connected" ? "已连接" : "异常"}
                  </StatusPill>
                </div>
                <p className="mt-2 text-sm text-muted-foreground">
                  {brokerTypeText(connection.broker_type)} /{" "}
                  {safetyEnvironmentText(connection.environment)}
                </p>
                <p className="mt-2 text-xs text-muted-foreground">
                  最近同步 {formatDateTime(connection.last_synced_at ?? connection.updated_at)}
                </p>
              </CardContent>
            </Card>
          ))}
          {overview.broker_status.connections.length === 0 ? (
            <EmptyState title="暂无执行连接"
              action={
                <EmptyActionGroup label="执行连接恢复路径">
                  <Button asChild size="sm" variant="outline">
                    <Link href="/settings/trading-access">配置执行连接</Link>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/trading/risk">查看风控与安全</Link>
                  </Button>
                </EmptyActionGroup>
            }
          >
              暂无执行连接。先配置模拟或实盘券商连接，并确认风控与安全开关允许提交订单。
            </EmptyState>
          ) : null}
        </div>
      </TradingSection>

      <TradingSection
        description="内部账户与券商账户采用显式绑定；快照过期或对账失败会自动阻断后续订单提交。"
        title="账户同步与对账"
      >
        {(overview.broker_status.account_bindings ?? []).length > 0 ? (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>券商账户</TableHead>
                <TableHead>状态</TableHead>
                <TableHead>快照时点</TableHead>
                <TableHead>最近对账</TableHead>
                <TableHead>下次检查</TableHead>
                <TableHead>运行信息</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {(overview.broker_status.account_bindings ?? []).map((binding) => {
                const connection = overview.broker_status.connections.find(
                  (item) => item.id === binding.connection_id,
                );
                const hasError = Boolean(binding.last_error);
                return (
                  <TableRow key={binding.id}>
                    <TableCell>
                      <span className="block font-medium text-foreground">
                        {maskExternalAccountId(binding.external_account_id)}
                      </span>
                      <span className="text-xs text-muted-foreground">
                        {connection
                          ? `${connection.display_name} · ${brokerTypeText(connection.broker_type)}`
                          : "连接信息待同步"}
                      </span>
                    </TableCell>
                    <TableCell>
                      <StatusPill
                        tone={
                          binding.status === "paused"
                            ? "neutral"
                            : hasError
                              ? "failed"
                              : "ok"
                        }
                      >
                        {binding.status === "paused"
                          ? "已暂停"
                          : hasError
                            ? "需处理"
                            : "运行中"}
                      </StatusPill>
                    </TableCell>
                    <TableCell>{formatDateTime(binding.snapshot_as_of)}</TableCell>
                    <TableCell>{formatDateTime(binding.last_reconciled_at)}</TableCell>
                    <TableCell>{formatDateTime(binding.next_reconcile_at)}</TableCell>
                    <TableCell className="max-w-72">
                      {binding.last_error ? (
                        <span className="text-sm text-danger">{binding.last_error}</span>
                      ) : binding.last_reconciliation_run_id ? (
                        <span className="text-sm text-muted-foreground">
                          最近一次对账已完成
                        </span>
                      ) : (
                        <span className="text-sm text-muted-foreground">
                          等待首个账户快照
                        </span>
                      )}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        ) : (
          <EmptyState
            action={
              <EmptyActionGroup label="账户对账恢复路径">
                <Button asChild size="sm" variant="outline">
                  <Link href="/settings/trading-access">绑定券商账户</Link>
                </Button>
                <Button asChild size="sm" variant="outline">
                  <Link href="/trading/risk">检查安全开关</Link>
                </Button>
              </EmptyActionGroup>
            }
            title="尚未启用自动账户对账"
          >
            绑定内部账户与券商账户后，系统会定时检查现金、持仓和活动订单，异常时自动停止新订单提交。
          </EmptyState>
        )}
      </TradingSection>
    </>
  );
}

function maskExternalAccountId(value: string) {
  if (value.length <= 4) {
    return value;
  }
  return `账户 •••• ${value.slice(-4)}`;
}

function submissionMarketStatusText(order: OrderRead) {
  const tradingStatus = order.submission_market_snapshot?.instrument_trading_status;
  if (
    tradingStatus &&
    typeof tradingStatus === "object" &&
    "status" in tradingStatus &&
    typeof tradingStatus.status === "string"
  ) {
    const labels: Record<string, string> = {
      halted: "停牌阻断",
      resumed: "已复牌",
      suspended: "停牌阻断",
      trading: "正常交易",
      unknown: "状态未知",
    };
    return `已复核 · ${labels[tradingStatus.status] ?? tradingStatus.status}`;
  }
  return order.submission_checked_at ? "已复核" : "历史订单未复核";
}
