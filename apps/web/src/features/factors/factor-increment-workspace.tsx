import { WorkspaceBoardHeader, WorkspaceBoardHighlights } from "@/components/layout/workspace-board-layout";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import type { OpenApiSchemas } from "@/types/openapi.generated";

const decimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const percentage = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const metric = (value?: number | null) => value == null ? "—" : decimal.format(value);

export function FactorIncrementReport({ result, candidate }: {
  result: OpenApiSchemas["FactorIncrementRead"]; candidate?: string;
}) {
  return <Card>
    <WorkspaceBoardHeader title="增量预测检验" meta={candidate}
      description={`${result.horizon} 个交易日 · 留出样本起始于 ${result.holdout_start}`} />
    <CardContent layout="grid" spacing="compact">
      {result.status === "available" ? <>
        <p className="text-sm text-muted-foreground">
          训练 {result.train_days} 日（{result.train_rows} 条） · 留出 {result.test_days} 日（{result.test_rows} 条）
        </p>
        <WorkspaceBoardHighlights items={[
          { label: "基准 Rank IC", value: metric(result.baseline_rank_ic) },
          { label: "加入候选后 Rank IC", value: metric(result.expanded_rank_ic) },
          { label: "Rank IC 增量", value: metric(result.delta_rank_ic), detail: `${result.scored_days} 个共同有效截面` },
          { label: "收益预测 RMSE", value: result.baseline_rmse == null || result.expanded_rmse == null
            ? "—" : `${percentage.format(result.baseline_rmse)} → ${percentage.format(result.expanded_rmse)}`,
          detail: "基准 → 加入候选，越低越好" },
        ]} />
        {result.evidence_id ? <details>
          <summary className="cursor-pointer text-sm font-medium">查看研究复核依据</summary>
          <p className="mt-2 break-all text-xs text-muted-foreground">{result.evidence_id}</p>
        </details> : null}
      </> : <EmptyState title="该范围暂无可比较的增量结果">{result.message}</EmptyState>}
    </CardContent>
  </Card>;
}
