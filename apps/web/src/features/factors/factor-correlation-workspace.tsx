"use client";

import Link from "next/link";

import { WorkspaceBoardFrame, WorkspaceBoardHeader } from "@/components/layout/workspace-board-layout";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { JsonDownloadButton } from "@/features/program-runs/json-download-button";

import { factorObjectLabels } from "./factor-catalog-query";
import { FactorCorrelationMatrix } from "./factor-correlation-matrix";
import { FactorIncrementReport } from "./factor-increment-workspace";
import { FactorPublicationView } from "./factor-publication-view";

export function FactorCorrelationWorkspace({ initialFactor }: { initialFactor?: string }) {
  return <WorkspaceBoardFrame title="因子相关性" description="查看 Wealth Quant 发布的相关性矩阵和样本外增量检验。"
    actions={<Button asChild size="sm" variant="outline"><Link href="/quant/factors">返回因子目录</Link></Button>}>
    <FactorPublicationView key={initialFactor} kind="comparison" definition={initialFactor}
      label="已发布比较" emptyTitle="暂无已发布因子比较">
      {(report) => {
        const comparison = report.comparison;
        if (!comparison) return null;
        const { scope } = report;
        const entities = scope.groups?.length ? scope.groups : scope.symbols;
        return <div className="grid min-w-0 gap-4">
          <Card>
            <WorkspaceBoardHeader title="比较范围"
              actions={<JsonDownloadButton label="下载比较报告" load={async () => ({
                filename: `factor-comparison-${report.id.slice(-12)}.json`, payload: report,
              })} />} />
            <CardContent className="grid gap-2 text-sm">
              <p>{factorObjectLabels[scope.object_type]} · {scope.start} 至 {scope.end}（不含）</p>
              {entities.length ? <details><summary className="cursor-pointer">{entities.length} 个样本对象</summary>
                <p className="mt-2 break-words text-muted-foreground">{entities.join("、")}</p></details> : null}
            </CardContent>
          </Card>
          <FactorCorrelationMatrix key={report.id} report={comparison} />
          {comparison.increment ? <FactorIncrementReport result={comparison.increment}
            candidate={comparison.columns?.[comparison.increment.candidate]?.name} /> : null}
        </div>;
      }}
    </FactorPublicationView>
  </WorkspaceBoardFrame>;
}
