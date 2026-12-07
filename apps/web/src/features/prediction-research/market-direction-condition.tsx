"use client";

import { useState } from "react";

import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { FactGrid } from "@/components/ui/fact-grid";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type Report = OpenApiSchemas["MarketDirectionConditionRead"];
type Period = OpenApiSchemas["MarketDirectionConditionHorizonRead"];
type Trial = OpenApiSchemas["MarketDirectionConditionTrialRead"];
type Progress = OpenApiSchemas["MarketDirectionProspectiveHorizonRead"];

const scopes = {
  main: "中证全指 · 共同样本",
  panel: "14 只宽基 · 共同样本",
  decline: "中证全指 · 20 日收益非正",
  q2_2024: "中证全指 · 2024 年二季度",
  decline_2024: "中证全指 · 2024 年 20 日收益非正",
  weak: "中证全指 · 弱广度日",
};
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const decimal = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 4, maximumFractionDigits: 4 });
const count = new Intl.NumberFormat("zh-CN");
const points = new Intl.NumberFormat("zh-CN", { signDisplay: "exceptZero", maximumFractionDigits: 2 });
const rate = (value?: number | null) => value == null ? "—" : percent.format(value);
const score = (value?: number | null) => value == null ? "—" : decimal.format(value);

export function MarketDirectionCondition({ report, activeHorizon }: { report: Report; activeHorizon: number }) {
  const period = report.horizons.find((row) => row.horizon === activeHorizon);
  if (!period) return null;
  return <Card variant="inset" density="compact">
    <CardHeader>
      <CardTitle asChild><h3>M02 状态交互与分歧验证</h3></CardTitle>
      <CardDescription>历史共同样本从 {period.test_from} 至 {period.test_through}。前瞻结果按实际成熟日期更新。</CardDescription>
    </CardHeader>
    <CardContent className="grid min-w-0 gap-4">
      <WorkspaceBoardTable label="分歧研究前瞻进度" rows={report.forward.periods}
        rowKey={(item) => String(item.horizon)} columns={[
          { id: "period", label: "预测周期", render: (item) => `${item.horizon} 日` },
          { id: "pending", label: "待成熟形成日", numeric: true, render: (item) => count.format(item.pending_dates) },
          { id: "mature", label: "已成熟形成日", numeric: true, render: (item) => count.format(item.mature_dates) },
        ]} />
      <ConditionEvidence key={period.horizon} period={period}
        progress={report.forward.periods.find((row) => row.horizon === activeHorizon)} />
    </CardContent>
  </Card>;
}

function ConditionEvidence({ period, progress }: { period: Period; progress?: Progress }) {
  const [scope, setScope] = useState("main");
  const coverage = period.scopes.find((row) => row.key === scope);
  const primary = scope === "main" || scope === "panel";
  const [model, setModel] = useState(period.trials.at(-1)?.model ?? "incumbent");
  const trial = period.trials.find((row) => row.model === model);
  const diff = (item: Trial) => scope === "panel" ? item.panel_disagreement : item.disagreement;
  const forwardDiff = Object.entries(progress?.benchmark_disagreement ?? {});
  const phase = trial?.phases ?? [];
  return <>
    <FieldGroup layout="filters">
      <SelectField label="状态验证样本" value={scope} onChange={setScope}
        options={period.scopes.map((row) => ({ value: row.key, label: scopes[row.key] }))} />
      <SelectField label="状态验证明细" value={model} onChange={setModel}
        options={period.trials.map((row) => ({ value: row.model, label: row.name }))} />
    </FieldGroup>
    <FactGrid facts={[
      { label: "形成日 / 指数日", value: coverage ? `${count.format(coverage.dates)} / ${count.format(coverage.samples)}` : "—" },
      { label: "方向判定门槛", value: rate(period.threshold) },
      ...(period.gate.active_dates > 0 ? [{ label: "中证全指启用修正的历史形成日", value: count.format(period.gate.active_dates) }] : []),
      ...(trial && scope === "main" && period.reference !== "incumbent" ? [{
        label: "与本轮对照分歧时 · 方案 / 对照判对",
        value: `${count.format(trial.reference_disagreement.candidate_correct)} / ${count.format(trial.reference_disagreement.reference_correct)}`,
      }] : []),
      ...(period.gate.width != null ? [{ label: "最新冻结带距门槛", value: `±${(period.gate.width * 100).toFixed(2)} 个百分点` }] : []),
    ]} />
    <WorkspaceBoardTable label={`M02 ${period.horizon} 日状态实验`} rows={period.trials}
      rowKey={(row) => row.model} columns={[
        { id: "model", label: "方案", render: (row) => row.name },
        { id: "accuracy", label: "命中率", numeric: true, render: (row) => rate(row.scores[scope]?.accuracy) },
        { id: "brier", label: "Brier 分数", numeric: true, render: (row) => score(row.scores[scope]?.brier) },
        { id: "auc", label: "ROC AUC", numeric: true, render: (row) => score(row.scores[scope]?.auc) },
        ...(primary ? [
          { id: "dates", label: "与现用分歧样本", numeric: true, render: (row: Trial) => count.format(diff(row).disagreements) },
          { id: "hits", label: "方案 / 现用判对", numeric: true, render: (row: Trial) =>
            `${count.format(diff(row).candidate_correct)} / ${count.format(diff(row).reference_correct)}` },
        ] : []),
      ]} />
    {trial && scope === "main" ? <p className="text-sm text-muted-foreground">
      相对{period.trials.find((row) => row.model === period.reference)?.name ?? "对照"}，
      {trial.name}的命中率差 95% 区间为 {points.format(trial.intervals.accuracy.lower * 100)}
      {" 至 "}{points.format(trial.intervals.accuracy.upper * 100)} 个百分点。
    </p> : null}
    {period.horizon === 60 ? <p className="text-sm text-muted-foreground">
      恒报 50% 用于比较概率质量。方向命中率沿用本周期冻结的判定门槛。
    </p> : null}
    {phase.length > 0 ? <p className="text-sm text-muted-foreground">
      {trial?.name}在 {phase.length} 个非重叠起点的 Brier 范围为 {score(Math.min(...phase.map((row) => row.brier)))}
      {" 至 "}{score(Math.max(...phase.map((row) => row.brier)))}。每个起点有 {Math.min(...phase.map((row) => row.dates))}
      {" 至 "}{Math.max(...phase.map((row) => row.dates))} 个形成日。
    </p> : null}
    {forwardDiff.length > 0 ? <WorkspaceBoardTable label="中证全指已成熟前瞻分歧" rows={forwardDiff}
      rowKey={([key]) => key} columns={[
        { id: "name", label: "前瞻方案", render: ([key]) => period.trials.find((row) => row.model === key)?.name ?? key },
        { id: "dates", label: "与现用分歧样本", numeric: true, render: ([, value]) => count.format(value.disagreements) },
        { id: "hits", label: "方案 / 现用判对", numeric: true, render: ([, value]) =>
          `${count.format(value.candidate_correct)} / ${count.format(value.reference_correct)}` },
      ]} /> : null}
  </>;
}
