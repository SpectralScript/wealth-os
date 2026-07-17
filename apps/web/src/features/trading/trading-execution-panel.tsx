import Link from "next/link";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyActionGroup, EmptyState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { OrderRead } from "@/types/order";
import type { TradingOverviewRead } from "@/types/trading";

import {
  brokerTypeText,
  formatDateTime,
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
  onSimulateFill: (order: OrderRead) => void;
};

export function TradingExecutionPanel({
  overview,
  isSubmittingAction,
  onSimulateFill,
}: TradingExecutionPanelProps) {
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
              <TableHead>数量</TableHead>
              <TableHead>券商</TableHead>
              <TableHead>操作</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {overview.orders.map((order) => {
              const filledTrade = overview.trades.find((trade) => trade.order_id === order.id);
              const canSimulateFill =
                order.broker_type === "simulated" && order.status === "submitted";
              const actionLabel =
                order.status === "filled"
                  ? "已完成"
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
                  <TableCell>{formatQuantity(order.quantity)}</TableCell>
                  <TableCell>{brokerTypeText(order.broker_type)}</TableCell>
                  <TableCell>
                    {canSimulateFill ? (
                      <Button
                        disabled={isSubmittingAction}
                        onClick={() => onSimulateFill(order)}
                        type="button"
                        variant="outline"
                      >
                        模拟成交
                      </Button>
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
    </>
  );
}
