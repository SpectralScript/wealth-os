"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { ContentLayout } from "@/components/ui/content-layout";
import { WorkspaceBoardHeader } from "@/components/layout/workspace-board-layout";
import { Card, CardContent } from "@/components/ui/card";
import { FactGrid } from "@/components/ui/fact-grid";
import { JsonDownloadButton } from "@/features/program-runs/json-download-button";

import { factorObjectLabels } from "./factor-catalog-query";
import { FactorCorrelationMatrix } from "./factor-correlation-matrix";
import { FactorIncrementReport } from "./factor-increment-workspace";
import { FactorPublicationView } from "./factor-publication-view";
import { FactorWorkspaceFrame } from "./factor-workspace-frame";

export function FactorCorrelationWorkspace({ initialFactor }: { initialFactor?: string }) {
  const stockLabel = useStockLabel();
  return <FactorWorkspaceFrame active="/quant/factors/correlations" title="因子相关性"
    description="核对共同样本、识别高相关组合，并查看已发布的样本外增量检验。">
    <FactorPublicationView key={initialFactor} kind="comparison" definition={initialFactor}
      label="已发布比较" emptyTitle="暂无已发布因子比较">
      {(report) => {
        const comparison = report.comparison;
        if (!comparison) return null;
        const { scope } = report;
        const entities = scope.groups?.length ? scope.groups : scope.symbols;
        return <ContentLayout layout="grid">
          <Card>
            <WorkspaceBoardHeader title="比较范围"
              actions={<JsonDownloadButton label="下载比较报告" load={async () => ({
                filename: `factor-comparison-${report.id.slice(-12)}.json`, payload: report,
              })} />} />
            <CardContent className="grid gap-2 text-sm">
              <FactGrid facts={[
                { label: "评估对象", value: factorObjectLabels[scope.object_type] },
                { label: "样本区间", value: `${scope.start} 至 ${scope.end}（不含）` },
                { label: "比较因子数", value: comparison.columns?.length ?? 0 },
              ]} />
              {entities.length ? <details><summary className="cursor-pointer">{entities.length} 个样本对象</summary>
                <p className="mt-2 break-words text-muted-foreground">{entities.map((code) => stockLabel(code)).join("、")}</p></details> : null}
            </CardContent>
          </Card>
          <FactorCorrelationMatrix key={report.id} report={comparison} />
          {comparison.increment ? <FactorIncrementReport result={comparison.increment}
            candidate={comparison.columns?.[comparison.increment.candidate]?.name} /> : null}
        </ContentLayout>;
      }}
    </FactorPublicationView>
  </FactorWorkspaceFrame>;
}
