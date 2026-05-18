import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import type { ReviewOverviewRead } from "@/types/review";

import { formatMoney, formatPercent } from "./review-format";
import { ReviewSection } from "./review-workspace-frame";

type ReviewOverviewPanelProps = {
  overview: ReviewOverviewRead | null;
  isReady: boolean;
};

export function ReviewOverviewPanel({ overview, isReady }: ReviewOverviewPanelProps) {
  if (!overview) {
    return isReady ? <EmptyState>暂无复盘总览。</EmptyState> : null;
  }

  return (
    <>
      <ReviewSection
        description="集中查看本期复盘覆盖、绩效结果、错误数量和待闭环事项。"
        title="本期复盘总览"
      >
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-6">
          <Metric label="本期收益率" value={formatPercent(overview.total_return_rate)} />
          <Metric label="净盈亏" value={formatMoney(overview.net_pnl)} />
          <Metric label="已实现盈亏" value={formatMoney(overview.total_realized_pnl)} />
          <Metric label="费用" value={formatMoney(overview.total_fee)} />
          <Metric label="错误沉淀" value={`${overview.mistake_count} 条`} />
          <Metric label="待闭环事项" value={`${overview.open_action_item_count} 项`} />
        </div>
      </ReviewSection>

      <ReviewSection title="复盘覆盖">
        <div className="grid gap-3 md:grid-cols-3">
          <StatusCard label="每日记录" value={`${overview.daily_review_count} 条`} />
          <StatusCard label="交易复盘" value={`${overview.trade_review_count} 条`} />
          <StatusCard
            label="最近绩效日"
            value={overview.latest_performance_date ?? "暂无绩效"}
          />
        </div>
      </ReviewSection>
    </>
  );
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

function StatusCard({ label, value }: { label: string; value: string }) {
  return (
    <Card className="bg-surface shadow-none">
      <CardContent className="flex items-center justify-between gap-3 p-3">
        <div>
          <p className="text-sm font-medium text-foreground">{label}</p>
          <p className="mt-1 text-sm text-muted-foreground">{value}</p>
        </div>
        <StatusPill tone="ok">已覆盖</StatusPill>
      </CardContent>
    </Card>
  );
}
