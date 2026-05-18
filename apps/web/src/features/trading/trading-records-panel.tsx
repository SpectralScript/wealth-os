import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { StatusPill } from "@/components/ui/status-pill";
import type { TradingOverviewRead } from "@/types/trading";

import { formatDateTime, orderTone, sideText } from "./trading-format";
import { TradingSection } from "./trading-workspace-frame";

type TradingRecordsPanelProps = {
  overview: TradingOverviewRead;
};

export function TradingRecordsPanel({ overview }: TradingRecordsPanelProps) {
  return (
    <>
      <TradingSection
        description="按成交时间展示交易事实，作为复盘和收益归因的基础数据。"
        title="成交明细"
      >
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>证券</TableHead>
              <TableHead>方向</TableHead>
              <TableHead>数量</TableHead>
              <TableHead>价格</TableHead>
              <TableHead>金额</TableHead>
              <TableHead>费用</TableHead>
              <TableHead>执行编号</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {overview.trades.map((trade) => (
              <TableRow key={trade.id}>
                <TableCell className="font-medium text-foreground">{trade.symbol}</TableCell>
                <TableCell>{sideText(trade.side)}</TableCell>
                <TableCell>{trade.quantity}</TableCell>
                <TableCell>{trade.price}</TableCell>
                <TableCell>{trade.amount}</TableCell>
                <TableCell>{trade.fee}</TableCell>
                <TableCell>{trade.execution_id}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
        {overview.trades.length === 0 ? (
          <EmptyState>暂无成交记录。</EmptyState>
        ) : null}
      </TradingSection>

      <TradingSection
        description="统一呈现交易意图、预检查、提交和成交等关键事件。"
        title="交易事件时间线"
      >
        <div className="flex flex-col gap-3">
          {overview.timeline.map((item) => (
            <Card className="bg-muted/20 shadow-none" key={item.id}>
              <CardContent className="p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="text-sm font-semibold text-foreground">{item.title}</p>
                    <p className="mt-1 text-sm text-muted-foreground">{item.description}</p>
                  </div>
                  <StatusPill tone={orderTone(item.status ?? "neutral")}>
                    {item.item_type}
                  </StatusPill>
                </div>
                <p className="mt-3 text-xs text-muted-foreground">
                  {formatDateTime(item.occurred_at)}
                </p>
              </CardContent>
            </Card>
          ))}
          {overview.timeline.length === 0 ? (
            <EmptyState>暂无交易事件记录。</EmptyState>
          ) : null}
        </div>
      </TradingSection>
    </>
  );
}
