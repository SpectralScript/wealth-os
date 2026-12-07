"use client";

import { useState } from "react";

import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { FactGrid } from "@/components/ui/fact-grid";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import type { OpenApiSchemas } from "@/types/openapi.generated";
import { ModelMetricBars } from "./model-metric-bars";

type Report = OpenApiSchemas["MarketDirectionRefinementRead"];
type Pair = OpenApiSchemas["MarketDirectionExperimentPairRead"];

const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const decimal = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 4, maximumFractionDigits: 4 });
const signed = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2, signDisplay: "exceptZero" });
const numeric = new Intl.NumberFormat("zh-CN");
const rate = (value: number | null | undefined) => value == null ? "—" : percent.format(value);
const points = (value: number) => `${signed.format(value * 100)} 个百分点`;
const change = (pair: Pair) => pair.candidate.accuracy == null || pair.baseline.accuracy == null
  ? null : pair.candidate.accuracy - pair.baseline.accuracy;

export function MarketDirectionRefinement({ report }: { report: Report }) {
  const [scope, setScope] = useState("benchmark");
  const [model, setModel] = useState(report.comparisons[0]?.model ?? "");
  const selected = report.comparisons.find((trial) => trial.model === model);
  const rows = report.comparisons.flatMap((trial) => {
    const pair = scope === "panel" ? trial.panel : scope === "validation" ? trial.validation :
      scope === "weak_breadth" ? trial.weak_breadth : trial.benchmark;
    return pair ? [{ trial, pair }] : [];
  });
  const anchors = scope === "panel" ? report.panel_baselines : report.baselines;
  const scores = rows[0]?.pair.baseline;

  return <Card variant="inset" density="compact">
    <CardHeader>
      <CardTitle asChild><h3>M02 20 日状态交互再优化</h3></CardTitle>
      <CardDescription>
        以状态交互候选为研究基线。各组沿用相同成熟样本、半年扩展窗与 {rate(report.threshold)} 判定门槛。
      </CardDescription>
    </CardHeader>
    <CardContent className="grid gap-4">
      <FieldGroup layout="filters">
        <SelectField label="再优化评估范围" value={scope} onChange={setScope} options={{
          benchmark: "中证全指历史回放", panel: `全部 ${report.index_count} 个宽基历史回放`,
          validation: "中证全指历史验证期", weak_breadth: "中证全指弱广度日",
        }} />
        <SelectField label="分年度查看实验" value={model} onChange={setModel}
          options={report.comparisons.map(({ model: value, name: label }) => ({ value, label }))} />
      </FieldGroup>
      {scope === "weak_breadth" ? <p className="text-sm text-muted-foreground">形成日全市场上涨股票占比低于 35%。</p> : null}
      <FactGrid facts={[
        { label: "状态交互基线", value: rate(scores?.accuracy) },
        { label: "成熟预测日 / 指数日", value: scores ? `${numeric.format(scores.dates)} / ${numeric.format(scores.samples)}` : "—" },
        ...(scope === "benchmark" || scope === "panel" ? [
          { label: "全猜涨", value: rate(anchors.up) },
          { label: "全猜未上涨", value: rate(anchors.not_up) },
          { label: "五五随机期望", value: rate(anchors.random) },
        ] : []),
      ]} />
      <WorkspaceBoardTable label="M02 20 日同样本再优化评估" rows={rows}
        rowKey={({ trial }) => trial.model} columns={[
          { id: "name", label: "独立实验", render: ({ trial }) => trial.name },
          { id: "accuracy", label: "方向命中率", numeric: true, render: ({ pair }) => rate(pair.candidate.accuracy) },
          { id: "delta", label: "相对基线变化", numeric: true, render: ({ pair }) => {
            const delta = change(pair);
            return delta == null ? "—" : points(delta);
          } },
          { id: "interval", label: "命中率变化 95% 区间", numeric: true, render: ({ pair }) => pair.accuracy_delta
            ? `${points(pair.accuracy_delta.lower)} 至 ${points(pair.accuracy_delta.upper)}` : "—" },
          { id: "balanced", label: "平衡命中率", numeric: true, render: ({ pair }) => rate(pair.candidate.balanced_accuracy) },
          { id: "down", label: "未上涨召回率", numeric: true, render: ({ pair }) => rate(pair.candidate.not_up_recall) },
          { id: "brier", label: "Brier 分数", numeric: true, render: ({ pair }) => decimal.format(pair.candidate.brier) },
          { id: "auc", label: "AUC", numeric: true, render: ({ pair }) => pair.candidate.auc == null ? "—" : decimal.format(pair.candidate.auc) },
        ]} />
      {selected ? <>
        <ModelMetricBars label={`${selected.name}逐年命中率变化（中证全指）`}
          rows={selected.years.flatMap((row) => {
            const delta = change(row);
            return delta == null ? [] : [{ name: String(row.year), value: delta }];
          })} format={points} />
        <p className="text-sm text-muted-foreground">
          {selected.fields_added.length ? `最新拟合加入${selected.fields_added.map(({ label }) => label).join("、")}，在历史回放的 ${selected.active_folds} 个重训窗口满足可用性要求。` : null}
          {report.frozen_through} 中证全指候选上涨概率为 {rate(selected.latest_probability)}。
        </p>
      </> : null}
      <details className="text-sm">
        <summary className="cursor-pointer font-medium">查看数据覆盖与口径</summary>
        <ul className="mt-2 grid gap-2 text-muted-foreground">
          {report.data_sources.map((source) => <li key={source.name}>
            <span className="font-medium text-foreground">{source.name}</span>。{source.description}
          </li>)}
        </ul>
      </details>
      <p className="text-sm text-muted-foreground">
        历史形成日为 {report.test_from} 至 {report.test_through}。已复核 {numeric.format(report.forward_mature_dates)} 个冻结后成熟形成日。现行发布预测沿用原版。
      </p>
    </CardContent>
  </Card>;
}
