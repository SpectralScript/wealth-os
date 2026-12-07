"use client";

import { WorkspaceBoardHeader, WorkspaceBoardHighlights } from "@/components/layout/workspace-board-layout";
import { Card, CardContent } from "@/components/ui/card";
import { MetricHistoryButton, type HistoryDataset } from "@/features/metrics/metric-history";
import { metricPoints, reportNumber } from "@/features/metrics/metric-history-data";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";

import { type FactorDiagnosticResult, type FactorICPoint, type SavedResult, factorResultContract } from "@/types/program-run";

import { FactorGroupReturnsPanel } from "./factor-group-returns-panel";
import { FactorICExplorer } from "./factor-ic-explorer";

export function FactorDiagnostics({ saved }: { saved: SavedResult }) {
  if (saved.contract !== factorResultContract) return null;
  // 结果端点已校验冻结身份、单一周期及截面范围。
  const result = saved.result as FactorDiagnosticResult;
  return (
    <Tabs key={String(saved.reference.artifact_hash)} defaultValue="predictive">
      <TabsList aria-label="固定因子结果" level={2}>
        <TabsTrigger value="predictive">预测有效性</TabsTrigger>
        <TabsTrigger value="groups">分组毛收益</TabsTrigger>
      </TabsList>
      <TabsContent value="predictive"><DiagnosticView result={result} /></TabsContent>
      <TabsContent value="groups"><FactorGroupReturnsPanel result={result} /></TabsContent>
    </Tabs>
  );
}

function DiagnosticView({ result }: { result: FactorDiagnosticResult }) {
  const { horizon, direction } = result.input.parameters;
  const { summary, ic_series: series, excluded_sections: excluded } = result;
  const history: HistoryDataset = {
    name: "因子预测有效性", description: "本次运行保存的因子与后续收益配对截面",
    points: metricPoints(series, (point) => point.cross_section, (point) => ({
      ic: reportNumber(point.ic), rankIc: reportNumber(point.rank_ic),
    })),
  };
  const icirReason = summary.icir === null ? missingICIR(series, "ic", "IC") : undefined;
  const rankICIRReason = summary.rank_icir === null ? missingICIR(series, "rank_ic", "Rank IC") : undefined;
  return (
    <section className="grid min-w-0 gap-3" aria-label="预测有效性">
      <Card density="flush" className="overflow-hidden border-primary/25">
        <WorkspaceBoardHeader title="预测有效性" headingLevel={3} meta="固定评估"
          description={`${horizon} 个交易日复权收益 · ${direction === 1 ? "正向" : "反向"}因子`} />
        <WorkspaceBoardHighlights className="sm:grid-cols-4" items={[
          { label: "IC", value: <MetricHistoryButton subject={history} metric={{ key: "ic", label: "逐截面 IC", unit: "number", chart: "points" }}>{summary.ic ?? "—"}</MetricHistoryButton> },
          { label: "Rank IC", value: <MetricHistoryButton subject={history} metric={{ key: "rankIc", label: "逐截面 Rank IC", unit: "number", chart: "points" }}>{summary.rank_ic ?? "—"}</MetricHistoryButton> },
          { label: "ICIR", value: <MetricHistoryButton subject={history} metric={{ key: "ic", label: "计算 ICIR 的逐截面 IC", unit: "number", chart: "points" }}>{summary.icir ?? "—"}</MetricHistoryButton>, detail: "未年化" },
          { label: "Rank ICIR", value: <MetricHistoryButton subject={history} metric={{ key: "rankIc", label: "计算 Rank ICIR 的逐截面 Rank IC", unit: "number", chart: "points" }}>{summary.rank_icir ?? "—"}</MetricHistoryButton>, detail: "未年化" },
        ]} />
        <CardContent className="grid gap-2 px-3 py-2 text-xs text-muted-foreground">
        <p className="text-sm text-muted-foreground">配对 {summary.paired_count} · 有效 IC 截面 {summary.ic_section_count} · 计入 IC 的配对 {summary.ic_observation_count}</p>
        {icirReason || rankICIRReason ? (
          <ul className="flex flex-col gap-1 text-sm text-muted-foreground">
            {icirReason ? <li>ICIR 未定义。{icirReason}</li> : null}
            {rankICIRReason ? <li>Rank ICIR 未定义。{rankICIRReason}</li> : null}
          </ul>
        ) : null}
          <details>
            <summary className="w-fit cursor-pointer font-medium text-foreground">查看指标口径</summary>
            <p className="mt-1">IC 与 Rank IC 分别是截面 Pearson 与 Spearman 相关系数的等权均值。ICIR 与 Rank ICIR 使用对应截面序列的均值和总体标准差。</p>
          </details>
        </CardContent>
      </Card>
      <FactorICExplorer points={series} excluded={excluded} />
    </section>
  );
}

function missingICIR(points: FactorICPoint[], metric: "ic" | "rank_ic", label: string) {
  const first = points[0];
  if (first && points.every((point) => point[metric] === first[metric])) {
    return points.length === 1
      ? `公共结果只有一个有效 ${label} 截面，标准差为零。`
      : `公共结果的 ${label} 截面值相同，标准差为零。`;
  }
  return "该指标无结果，原报告未说明具体原因。";
}
