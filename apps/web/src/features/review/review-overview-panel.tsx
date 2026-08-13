import Link from "next/link";

import { ActionList } from "@/components/layout/action-list";
import { Button } from "@/components/ui/button";
import { EmptyActionGroup, EmptyState } from "@/components/ui/feedback-state";
import type { ReviewOverviewRead } from "@/types/review";

import { buildReviewActionItems } from "./review-action-model";
import { formatMoney, formatPercent } from "./review-format";
import { ReviewInfoTile, ReviewMetric, ReviewSection, ReviewStatusTile } from "./review-workspace-frame";

type ReviewOverviewPanelProps = {
  overview: ReviewOverviewRead | null;
  isReady: boolean;
};

export function ReviewOverviewPanel({ overview, isReady }: ReviewOverviewPanelProps) {
  if (!overview) {
    return isReady ? (
      <EmptyState title="暂无复盘总览"
        action={
          <EmptyActionGroup label="复盘总览恢复路径">
            <Button asChild size="sm">
              <Link href="/reviews/periodic">填写每日复盘</Link>
            </Button>
            <Button asChild size="sm" variant="outline">
              <Link href="/reviews/decisions">查看交易复盘</Link>
            </Button>
            <Button asChild size="sm" variant="outline">
              <Link href="/reviews/attribution">查看绩效分析</Link>
            </Button>
          </EmptyActionGroup>
        }
      >
        暂无复盘总览。先补齐每日复盘、交易复盘和绩效数据，再回到这里检查本月收益、错误记录和待完成事项。
      </EmptyState>
    ) : null;
  }
  const actionItems = buildReviewActionItems(overview);

  return (
    <>
      <ReviewSection
        description="查看本期复盘覆盖、绩效结果、错误数量和待完成事项。"
        title="本期复盘总览"
      >
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-6">
          <ReviewMetric label="本期收益率" value={formatPercent(overview.total_return_rate)} />
          <ReviewMetric label="净盈亏" value={formatMoney(overview.net_pnl)} />
          <ReviewMetric label="已实现盈亏" value={formatMoney(overview.total_realized_pnl)} />
          <ReviewMetric label="费用" value={formatMoney(overview.total_fee)} />
          <ReviewMetric label="错误沉淀" value={`${overview.mistake_count} 条`} />
          <ReviewMetric label="待完成事项" value={`${overview.open_action_item_count} 项`} />
        </div>
      </ReviewSection>

      <ReviewSection
        description="按优先级列出待处理改进、复盘覆盖和绩效基准事项。"
        title="待办事项"
      >
        <ActionList
          emptyActionItems={[
            { href: "/reviews/periodic", label: "记录每日复盘" },
            { href: "/reviews/decisions", label: "复查交易复盘", variant: "outline" },
          ]}
          emptyActionsLabel="复盘待办巡检路径"
          emptyDescription="本期复盘覆盖和改进动作暂无必须立即处理的事项。"
          emptyTitle="暂无复盘待办"
          items={actionItems}
        />
      </ReviewSection>

      <ReviewSection title="复盘覆盖">
        <div className="grid gap-3 md:grid-cols-3">
          <ReviewStatusTile
            detail={`${overview.daily_review_count} 条`}
            label="每日记录"
            status={overview.daily_review_count > 0 ? "已覆盖" : "待补充"}
            tone={overview.daily_review_count > 0 ? "ok" : "degraded"}
          />
          <ReviewStatusTile
            detail={`${overview.trade_review_count} 条`}
            label="交易复盘"
            status={overview.trade_review_count > 0 ? "已覆盖" : "待补充"}
            tone={overview.trade_review_count > 0 ? "ok" : "degraded"}
          />
          <ReviewInfoTile
            label="最近绩效日"
            value={overview.latest_performance_date ?? "暂无绩效"}
          />
        </div>
      </ReviewSection>
    </>
  );
}
