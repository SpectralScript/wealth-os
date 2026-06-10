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

import { formatMoney, formatPercent, mistakeSummaryText, totalRealizedPnl } from "./review-format";
import { ReviewMetric, ReviewSection } from "./review-workspace-frame";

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
  const monthlyEmptyActions = canGenerate
    ? [
        { href: "#monthly-review-generate", label: "生成周期总结", variant: "outline" as const },
        { href: "/reviews/trades", label: "查看交易复盘", variant: "outline" as const },
      ]
    : [
        { href: "/data/runs", label: "同步成交与资金" },
        { href: "/reviews/trades", label: "查看交易复盘", variant: "outline" as const },
      ];
  const monthlyEmptyDescription = canGenerate
    ? "暂无周期总结。先确保日度绩效、交易复盘和错误沉淀完整，再生成可回看的月度结论。"
    : "暂无周期总结。先同步成交与资金并补齐交易复盘，形成日度绩效后再生成可回看的月度结论。";

  return (
    <>
      <ReviewSection
        description="区分收益率、盈亏金额、现金流和费用，让绩效结果可解释、可对账。"
        title="绩效归因"
      >
        {latestPerformance ? (
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-5">
            <ReviewMetric label="最近日收益率" value={formatPercent(latestPerformance.return_rate)} />
            <ReviewMetric label="已实现盈亏" value={formatMoney(latestPerformance.realized_pnl)} />
            <ReviewMetric label="累计已实现" value={formatMoney(totalRealizedPnl(performanceItems))} />
            <ReviewMetric label="未实现盈亏" value={formatMoney(latestPerformance.unrealized_pnl)} />
            <ReviewMetric label="费用" value={formatMoney(latestPerformance.fee)} />
          </div>
        ) : (
          <EmptyState
            actionsLabel="绩效归因恢复路径"
            actionItems={[
              { href: "/data/runs", label: "同步成交与资金" },
              { href: "/reviews/trades", label: "查看交易复盘" },
            ]}
            title="暂无绩效归因数据"
          >
            暂无绩效归因数据。先同步成交、资金和费用，再回到交易复盘核对收益来源。
          </EmptyState>
        )}
      </ReviewSection>

      <ReviewSection title="日度绩效明细">
        {performanceItems.length === 0 && isReady ? (
          <EmptyState
            actionsLabel="日度绩效恢复路径"
            actionItems={[
              { href: "/data/runs", label: "同步成交与资金" },
              { href: "/reviews/journal", label: "查看每日复盘" },
            ]}
            title="暂无日度绩效"
          >
            暂无日度绩效。先同步成交与资金形成权益曲线，再用每日复盘解释单日波动。
          </EmptyState>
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
        <Button
          className="self-start"
          disabled={!canGenerate}
          id="monthly-review-generate"
          onClick={onGenerateMonthly}
          type="button"
        >
          生成周期总结
        </Button>
        {monthlyReviews.length === 0 && isReady ? (
          <EmptyState
            actionsLabel="周期总结恢复路径"
            actionItems={monthlyEmptyActions}
            title="暂无周期总结"
          >
            {monthlyEmptyDescription}
          </EmptyState>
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
                    <ReviewMetric label="周期收益率" value={formatPercent(String(review.performance_summary.total_return_rate ?? 0))} />
                    <ReviewMetric label="周期盈亏" value={formatMoney(String(review.attribution_summary.total_pnl ?? 0))} />
                    <ReviewMetric label="交易费用" value={formatMoney(String(review.attribution_summary.fee ?? 0))} />
                  </div>
                  <p className="mt-3 text-xs text-muted-foreground">
                    错误分布：{mistakeSummaryText(review.mistake_summary)}
                  </p>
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
