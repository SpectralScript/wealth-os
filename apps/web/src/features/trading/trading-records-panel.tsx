import Link from "next/link";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyActionGroup, EmptyState } from "@/components/ui/feedback-state";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { StatusPill } from "@/components/ui/status-pill";
import { buildDecisionSource } from "@/lib/decision-trace";
import type { TradingOverviewRead } from "@/types/trading";

import {
  formatDateTime,
  formatMoney,
  formatQuantity,
  orderTone,
  sideText,
  timelineItemTypeText,
} from "./trading-format";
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
        {overview.trades.length > 0 ? (
          <>
            <div className="hidden md:block">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>证券</TableHead>
                    <TableHead>方向</TableHead>
                    <TableHead>数量</TableHead>
                    <TableHead>成交 / 参考价</TableHead>
                    <TableHead>成交金额</TableHead>
                    <TableHead>成本拆分</TableHead>
                    <TableHead>净现金</TableHead>
                    <TableHead>执行编号</TableHead>
                    <TableHead>决策来源</TableHead>
                    <TableHead>复盘</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {overview.trades.map((trade) => {
                    const source = buildDecisionSource(trade.source_type, trade.source_id);

                    return (
                      <TableRow key={trade.id}>
                        <TableCell className="font-medium text-foreground">{trade.symbol}</TableCell>
                        <TableCell>{sideText(trade.side)}</TableCell>
                        <TableCell>{formatQuantity(trade.quantity)}</TableCell>
                        <TableCell>
                          <span className="block">{formatMoney(trade.price)}</span>
                          <span className="text-xs text-muted-foreground">
                            参考 {formatMoney(trade.reference_price)}
                          </span>
                        </TableCell>
                        <TableCell>{formatMoney(trade.gross_amount)}</TableCell>
                        <TableCell>
                          <span className="block">佣金 {formatMoney(trade.commission)}</span>
                          <span className="text-xs text-muted-foreground">
                            税费 {formatMoney(trade.tax)} · 滑点 {formatMoney(trade.slippage)}
                          </span>
                          {(trade.fee_breakdown ?? []).some(
                            (item) => Number(item.amount) !== 0,
                          ) ? (
                            <span className="mt-1 block text-xs text-muted-foreground">
                              {(trade.fee_breakdown ?? [])
                                .filter((item) => Number(item.amount) !== 0)
                                .map((item) => `${item.name} ${formatMoney(item.amount)}`)
                                .join(" · ")}
                            </span>
                          ) : null}
                        </TableCell>
                        <TableCell>{formatMoney(trade.net_cash_effect)}</TableCell>
                        <TableCell>{trade.execution_id}</TableCell>
                        <TableCell>
                          {source.href ? (
                            <Button asChild size="sm" variant="ghost">
                              <Link href={source.href}>{source.label}</Link>
                            </Button>
                          ) : (
                            <span className="text-sm text-muted-foreground">{source.label}</span>
                          )}
                        </TableCell>
                        <TableCell>
                          <Button asChild size="sm" variant="outline">
                            <Link href={`/reviews/decisions?trade_id=${trade.id}`}>补充复盘</Link>
                          </Button>
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </div>
            <div className="flex flex-col gap-3 md:hidden">
              {overview.trades.map((trade) => {
                const source = buildDecisionSource(trade.source_type, trade.source_id);
                return (
                  <Card className="bg-muted/20 shadow-none" key={trade.id}>
                    <CardContent className="p-4">
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <p className="font-semibold text-foreground">{trade.symbol}</p>
                          <p className="mt-1 text-sm text-muted-foreground">
                            {sideText(trade.side)} {formatQuantity(trade.quantity)} · 成交价 {formatMoney(trade.price)}
                          </p>
                        </div>
                        <StatusPill tone="neutral">{sideText(trade.side)}</StatusPill>
                      </div>
                      <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
                        <div>
                          <dt className="text-muted-foreground">成交金额</dt>
                          <dd className="mt-1 font-medium text-foreground">{formatMoney(trade.gross_amount)}</dd>
                        </div>
                        <div>
                          <dt className="text-muted-foreground">净现金</dt>
                          <dd className="mt-1 font-medium text-foreground">{formatMoney(trade.net_cash_effect)}</dd>
                        </div>
                        <div className="col-span-2">
                          <dt className="text-muted-foreground">执行编号</dt>
                          <dd className="mt-1 break-all font-medium text-foreground">{trade.execution_id}</dd>
                        </div>
                      </dl>
                      <div className="mt-4 flex flex-wrap gap-2">
                        {source.href ? (
                          <Button asChild size="sm" variant="ghost">
                            <Link href={source.href}>{source.label}</Link>
                          </Button>
                        ) : null}
                        <Button asChild size="sm" variant="outline">
                          <Link href={`/reviews/decisions?trade_id=${trade.id}`}>补充复盘</Link>
                        </Button>
                      </div>
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          </>
        ) : null}
        {overview.trades.length === 0 ? (
          <EmptyState title="暂无成交记录"
            action={
              <EmptyActionGroup label="成交记录恢复路径">
                <Button asChild size="sm">
                  <Link href="/reviews/attribution">查看绩效分析</Link>
                </Button>
              </EmptyActionGroup>
            }
          >
            暂无已导入的成交事实。可通过离线账单导入历史事实，再进入复盘与绩效归因。
          </EmptyState>
        ) : null}
      </TradingSection>

      <TradingSection
        description="统一呈现已发生外部事实及其历史审计事件。"
        title="外部事实时间线"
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
                    {timelineItemTypeText(item.item_type)}
                  </StatusPill>
                </div>
                <p className="mt-3 text-xs text-muted-foreground">
                  {formatDateTime(item.occurred_at)}
                </p>
              </CardContent>
            </Card>
          ))}
          {overview.timeline.length === 0 ? (
            <EmptyState title="暂无交易事件记录"
            >
              暂无历史事件记录。WealthOS 只接收已发生的外部事实，不创建执行事件。
            </EmptyState>
          ) : null}
        </div>
      </TradingSection>
    </>
  );
}
