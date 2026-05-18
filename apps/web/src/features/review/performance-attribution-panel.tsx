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
import type { MistakeReviewRead, MonthlyReviewRead, PerformanceDailyRead } from "@/types/review";

import { formatMoney, formatPercent, totalRealizedPnl } from "./review-format";
import { ReviewSection } from "./review-workspace-frame";

type PerformanceAttributionPanelProps = {
  performanceItems: PerformanceDailyRead[];
  monthlyReviews: MonthlyReviewRead[];
  mistakeReviews: MistakeReviewRead[];
  isReady: boolean;
  canGenerate: boolean;
  onGenerateMonthly: () => void;
};

export function PerformanceAttributionPanel({
  performanceItems,
  monthlyReviews,
  mistakeReviews,
  isReady,
  canGenerate,
  onGenerateMonthly,
}: PerformanceAttributionPanelProps) {
  const latestPerformance = performanceItems[0];

  return (
    <>
      <ReviewSection
        description="区分收益率、盈亏金额、现金流和费用，让绩效结果可解释、可对账。"
        title="绩效归因"
      >
        {latestPerformance ? (
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-5">
            <Metric label="最近日收益率" value={formatPercent(latestPerformance.return_rate)} />
            <Metric label="已实现盈亏" value={formatMoney(latestPerformance.realized_pnl)} />
            <Metric label="累计已实现" value={formatMoney(totalRealizedPnl(performanceItems))} />
            <Metric label="未实现盈亏" value={formatMoney(latestPerformance.unrealized_pnl)} />
            <Metric label="费用" value={formatMoney(latestPerformance.fee)} />
          </div>
        ) : (
          <EmptyState>暂无绩效归因数据。</EmptyState>
        )}
      </ReviewSection>

      <ReviewSection title="日度绩效明细">
        {performanceItems.length === 0 && isReady ? (
          <EmptyState>暂无日度绩效。</EmptyState>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>日期</TableHead>
                <TableHead>收益率</TableHead>
                <TableHead>期初权益</TableHead>
                <TableHead>期末权益</TableHead>
                <TableHead>已实现</TableHead>
                <TableHead>未实现</TableHead>
                <TableHead>费用</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {performanceItems.map((item) => (
                <TableRow key={item.id}>
                  <TableCell>{item.performance_date}</TableCell>
                  <TableCell>{formatPercent(item.return_rate)}</TableCell>
                  <TableCell>{formatMoney(item.beginning_equity)}</TableCell>
                  <TableCell>{formatMoney(item.ending_equity)}</TableCell>
                  <TableCell>{formatMoney(item.realized_pnl)}</TableCell>
                  <TableCell>{formatMoney(item.unrealized_pnl)}</TableCell>
                  <TableCell>{formatMoney(item.fee)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </ReviewSection>

      <ReviewSection
        description="汇总月度绩效、错误数量和改进事项，形成可回看的周期结论。"
        title="周期总结"
      >
        <Button className="self-start" disabled={!canGenerate} onClick={onGenerateMonthly} type="button">
          生成周期总结
        </Button>
        {monthlyReviews.length === 0 && isReady ? (
          <EmptyState>暂无周期总结。</EmptyState>
        ) : (
          <div className="grid gap-3">
            {monthlyReviews.map((review) => (
              <Card className="bg-surface shadow-none" key={review.id}>
                <CardContent className="p-4">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h4 className="text-sm font-semibold text-foreground">{`${review.year} 年 ${review.month} 月`}</h4>
                      <p className="mt-1 text-xs text-muted-foreground">
                        {`交易日 ${String(review.performance_summary.trading_days ?? 0)} 天 / 错误 ${mistakeCount(review)} 项`}
                      </p>
                    </div>
                    <StatusPill tone="ok">已生成</StatusPill>
                  </div>
                  <div className="mt-4 grid gap-3 text-sm md:grid-cols-3">
                    <Metric label="周期收益率" value={formatPercent(String(review.performance_summary.total_return_rate ?? 0))} />
                    <Metric label="周期盈亏" value={formatMoney(String(review.attribution_summary.total_pnl ?? 0))} />
                    <Metric label="交易费用" value={formatMoney(String(review.attribution_summary.fee ?? 0))} />
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
        <p className="text-xs text-muted-foreground">
          本期已纳入 {mistakeReviews.length} 条错误沉淀。
        </p>
      </ReviewSection>
    </>
  );
}

function mistakeCount(review: MonthlyReviewRead) {
  return Object.values(review.mistake_summary as Record<string, unknown>).reduce<number>((sum, value) => {
    if (typeof value === "number") {
      return sum + value;
    }
    if (typeof value === "string") {
      return sum + Number(value || 0);
    }
    return sum;
  }, 0);
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <Card className="bg-muted/20 shadow-none">
      <CardContent className="p-3">
        <p className="text-xs text-muted-foreground">{label}</p>
        <p className="mt-2 text-2xl font-semibold text-foreground">{value}</p>
      </CardContent>
    </Card>
  );
}
