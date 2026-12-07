"use client";

import { useState } from "react";

import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { SelectField } from "@/components/ui/select-field";
import type { OpenApiSchemas } from "@/types/openapi.generated";
import { ModelMetricBars } from "./model-metric-bars";

type Experiments = OpenApiSchemas["MarketDirectionExperimentsRead"];
type Experiment = OpenApiSchemas["MarketDirectionExperimentRead"];
type Pair = OpenApiSchemas["MarketDirectionExperimentPairRead"];

const labels: Record<Experiment["model"], string> = {
  direction_selection: "按涨跌筛选特征",
  regime_interactions: "市场状态交互",
  weak_market: "市场转弱特征",
};
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const decimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4, minimumFractionDigits: 4 });
const signed = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2, signDisplay: "exceptZero" });
const count = new Intl.NumberFormat("zh-CN");
const rate = (value: number | null | undefined) => value == null ? "—" : percent.format(value);
const points = (value: number) => `${signed.format(value * 100)} 个百分点`;
const difference = (pair: Pair) => (pair.candidate.accuracy ?? 0) - (pair.baseline.accuracy ?? 0);

export function MarketDirectionExperiments({ report, benchmarkName }: {
  report: Experiments;
  benchmarkName: string;
}) {
  const [scope, setScope] = useState("benchmark");
  const scopeOptions = {
    benchmark: `${benchmarkName}历史回放`,
    panel: `全部 ${report.index_count} 个宽基历史回放`,
    validation: `${benchmarkName}历史验证期`,
    weak_breadth: `${benchmarkName}弱广度日`,
  };
  const rows = report.comparisons.flatMap((experiment) => {
    const pair = scope === "panel" ? experiment.panel : scope === "validation" ? experiment.validation :
      scope === "weak_breadth" ? experiment.weak_breadth : experiment.benchmark;
    return pair ? [{ experiment, pair }] : [];
  });

  return (
    <Card variant="inset" density="compact">
      <CardHeader>
        <CardTitle asChild><h3>M02 特征优化对照</h3></CardTitle>
        <CardDescription>
          {report.test_from} 至 {report.test_through} 的历史回放。候选与冻结版使用相同样本，两者均按 {rate(report.threshold)} 门槛判定方向。当前发布预测沿用冻结版。
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4">
        <SelectField label="实验样本范围" value={scope} onChange={setScope} options={scopeOptions} />
        {scope === "validation" ? <p className="text-sm text-muted-foreground">
          {report.validation_from} 至 {report.validation_through}
        </p> : null}
        {scope === "weak_breadth" ? <p className="text-sm text-muted-foreground">
          形成日全市场上涨股票占比低于 35%。
        </p> : null}
        <WorkspaceBoardTable label="M02 同样本实验评估" rows={rows} rowKey={({ experiment }) => experiment.model} columns={[
          { id: "experiment", label: "实验", render: ({ experiment }) => labels[experiment.model] },
          { id: "acc", label: "命中率（冻结 / 候选）", numeric: true,
            render: ({ pair }) => `${rate(pair.baseline.accuracy)} / ${rate(pair.candidate.accuracy)}` },
          { id: "delta", label: "命中率变化", numeric: true, render: ({ pair }) => points(difference(pair)) },
          { id: "interval", label: "命中率变化 95% 区间", numeric: true, render: ({ pair }) => pair.accuracy_delta
            ? `${points(pair.accuracy_delta.lower)} 至 ${points(pair.accuracy_delta.upper)}` : "—" },
          { id: "balanced", label: "平衡命中率（冻结 / 候选）", numeric: true,
            render: ({ pair }) => `${rate(pair.baseline.balanced_accuracy)} / ${rate(pair.candidate.balanced_accuracy)}` },
          { id: "down", label: "未上涨识别率（冻结 / 候选）", numeric: true,
            render: ({ pair }) => `${rate(pair.baseline.not_up_recall)} / ${rate(pair.candidate.not_up_recall)}` },
          { id: "brier", label: "Brier（冻结 / 候选）", numeric: true,
            render: ({ pair }) => `${decimal.format(pair.baseline.brier)} / ${decimal.format(pair.candidate.brier)}` },
          { id: "count", label: "预测日 / 指数日", numeric: true,
            render: ({ pair }) => `${count.format(pair.candidate.dates)} / ${count.format(pair.candidate.samples)}` },
        ]} />
        {scope === "benchmark" ? report.comparisons.map((experiment) => (
          <ModelMetricBars key={experiment.model} label={`${labels[experiment.model]}逐年命中率变化`}
            rows={experiment.years.map((year) => ({ name: String(year.year), value: difference(year) }))}
            format={points} />
        )) : null}
        <details className="grid gap-2 text-sm">
          <summary className="cursor-pointer font-medium">查看最新候选概率与训练特征</summary>
          <ul className="mt-2 grid gap-2 text-muted-foreground">
            {report.comparisons.map((experiment) => <li key={experiment.model}>
              {labels[experiment.model]}。冻结日{benchmarkName}上涨概率 {rate(experiment.latest_probability)}（冻结版 {rate(experiment.latest_baseline_probability)}）。
              {experiment.fields_added.length ? ` 加入${experiment.fields_added.map(({ label }) => label).join("、")}。` : null}
              {experiment.fields_removed.length ? ` 移出${experiment.fields_removed.map(({ label }) => label).join("、")}。` : null}
            </li>)}
          </ul>
        </details>
        <p className="text-sm text-muted-foreground">
          已复核 {count.format(report.forward_mature_dates)} 个冻结日后成熟的形成日。
          {report.forward_mature_dates === 0 ? `${report.frozen_through}之后的新预测仍待结果成熟。` : null}
        </p>
      </CardContent>
    </Card>
  );
}
