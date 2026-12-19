import Link from "next/link";

import { InlineGroup } from "@/components/layout/inline-group";
import { Fact, FactGrid } from "@/components/ui/fact-grid";
import { Button } from "@/components/ui/button";
import { COMPARISONS_PATH } from "@/lib/api/model-comparisons";
import type { OpenApiSchemas } from "@/types/openapi.generated";

export function StrategyModelFacts({ binding }: { binding: OpenApiSchemas["StrategyModelBinding"] }) {
  return (
    <section aria-label="本次运行的冻结模型" className="flex min-w-0 flex-col gap-3">
      <h3 className="text-base font-semibold">本次运行的冻结模型</h3>
      <FactGrid columns={2} className="gap-3 text-sm">
        <Fact label="采用决定">{binding.decision_id}</Fact>
        <Fact label="实验对照">{binding.side === "baseline" ? "基线" : "候选"}</Fact>
        <Fact label="模型摘要">{binding.model_hash}</Fact>
        <Fact label="预测摘要">{binding.prediction_hash}</Fact>
      </FactGrid>
      <InlineGroup align="stretch">
        <Button asChild variant="outline" size="sm">
          <Link href={`/tasks/runs?operation=model.baseline&runId=${encodeURIComponent(binding.baseline_run_id)}#run-detail`}>查看训练与预测</Link>
        </Button>
        <Button asChild variant="outline" size="sm">
          <Link href={`/tasks/runs?operation=model.validate&runId=${encodeURIComponent(binding.validation_run_id)}#run-detail`}>查看开发验证</Link>
        </Button>
        <Button asChild variant="outline" size="sm">
          <Link href={`${COMPARISONS_PATH}&comparisonId=${encodeURIComponent(binding.comparison_id)}`}>查看比较记录</Link>
        </Button>
      </InlineGroup>
    </section>
  );
}
