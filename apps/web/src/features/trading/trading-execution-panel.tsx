import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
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
  environmentText,
  formatDateTime,
  orderStatusText,
  orderTone,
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
            {overview.orders.map((order) => (
              <TableRow key={order.id}>
                <TableCell className="font-medium text-foreground">{order.symbol}</TableCell>
                <TableCell>
                  <StatusPill tone={orderTone(order.status)}>
                    {orderStatusText(order.status)}
                  </StatusPill>
                </TableCell>
                <TableCell>{sideText(order.side)}</TableCell>
                <TableCell>{order.quantity}</TableCell>
                <TableCell>{order.broker_type}</TableCell>
                <TableCell>
                  <Button
                    disabled={isSubmittingAction || order.status !== "submitted"}
                    onClick={() => onSimulateFill(order)}
                    type="button"
                    variant="outline"
                  >
                    模拟成交
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {overview.orders.length === 0 ? (
          <EmptyState>暂无执行订单。</EmptyState>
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
                  {connection.broker_type} / {environmentText(connection.environment)}
                </p>
                <p className="mt-2 text-xs text-muted-foreground">
                  最近同步 {formatDateTime(connection.last_synced_at ?? connection.updated_at)}
                </p>
              </CardContent>
            </Card>
          ))}
          {overview.broker_status.connections.length === 0 ? (
            <EmptyState>暂无执行连接。</EmptyState>
          ) : null}
        </div>
      </TradingSection>
    </>
  );
}
