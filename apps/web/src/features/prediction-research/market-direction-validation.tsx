"use client";

import { useState } from "react";

import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { FactGrid } from "@/components/ui/fact-grid";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { ModelMetricBars } from "./model-metric-bars";

type Report = OpenApiSchemas["MarketDirectionValidationRead"];
type Period = OpenApiSchemas["MarketDirectionValidationHorizonRead"];
type Trial = OpenApiSchemas["MarketDirectionValidationTrialRead"];

const scopeLabels = {
  common: "中证全指 · 四周期共同样本",
  native: "中证全指 · 本周期成熟样本",
  panel: "全部宽基 · 四周期共同样本",
  weak: "中证全指 · 弱广度日",
  without_2025: "中证全指 · 剔除 2025 年",
  validation: "中证全指 · 较早验证期",
} satisfies Record<keyof Trial["scopes"], string>;
type Scope = keyof typeof scopeLabels;

const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const count = new Intl.NumberFormat("zh-CN");
const decimal = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 4, maximumFractionDigits: 4 });
const signed = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2, signDisplay: "exceptZero" });

const rate = (value: number | null | undefined) => value == null ? "—" : percent.format(value);
const indexMetric = (value: number | null | undefined) => value == null ? "—" : decimal.format(value);
const points = (value: number) => `${signed.format(value * 100)} 个百分点`;

export function MarketDirectionValidation({ report, activeHorizon }: {
  report: Report;
  activeHorizon: number;
}) {
  const period = report.horizons.find((row) => row.horizon === activeHorizon);
  const common = report.horizons[0]?.models[0]?.scopes.common;
  const forwardMetrics = Object.entries(report.forward.periods.find((row) => row.horizon === activeHorizon)?.metrics ?? {});
  if (!period) return null;
  return <Card variant="inset" density="compact">
    <CardHeader>
      <CardTitle asChild><h3>M02 分周期优化与前瞻验证</h3></CardTitle>
      <CardDescription>
        共同样本从 {period.test_from} 至 {period.test_through}，覆盖 {count.format(common?.dates ?? 0)} 个中证全指预测日。
        历史对照沿用 1、5、20、60 日各自的固定判定门槛。
      </CardDescription>
    </CardHeader>
    <CardContent className="grid min-w-0 gap-4">
      <WorkspaceBoardTable label="四周期前瞻留档" rows={report.forward.periods}
        rowKey={(row) => String(row.horizon)} columns={[
          { id: "horizon", label: "周期", render: (row) => `${row.horizon} 日` },
          { id: "candidate", label: "固定前瞻候选", render: (row) => {
            const item = report.horizons.find((candidate) => candidate.horizon === row.horizon);
            return item?.models.filter((trial) => item.prospective_models.includes(trial.model))
              .map((trial) => trial.name).join("、") ?? "—";
          } },
          { id: "pending", label: "待成熟形成日", numeric: true, render: (row) => count.format(row.pending_dates) },
          { id: "mature", label: "已成熟形成日", numeric: true, render: (row) => count.format(row.mature_dates) },
        ]} />
      {forwardMetrics.length > 0 ? <WorkspaceBoardTable label={`${activeHorizon} 日已成熟前瞻指标`}
        rows={forwardMetrics} rowKey={([model]) => model} columns={[
          { id: "model", label: "前瞻模型", render: ([model]) =>
            period.models.find((trial) => trial.model === model)?.name ?? model },
          { id: "days", label: "有效形成日", numeric: true, render: ([,stats]) => count.format(stats.dates) },
          { id: "acc", label: "命中率", numeric: true, render: ([,stats]) => rate(stats.accuracy) },
          { id: "auc", label: "ROC AUC", numeric: true, render: ([,stats]) => indexMetric(stats.auc) },
          { id: "brier", label: "Brier 分数", numeric: true, render: ([,stats]) => indexMetric(stats.brier) },
        ]} /> : null}
      <DirectionValidationEvidence key={period.horizon} period={period} />
    </CardContent>
  </Card>;
}

function DirectionValidationEvidence({ period }: { period: Period }) {
  const [scope, setScope] = useState<Scope>("common");
  const [model, setModel] = useState(period.prospective_models.at(-1) ?? "incumbent");
  const reference = period.models.find((row) => row.model === "incumbent");
  const selected = period.models.find((row) => row.model === model);
  const primary = reference?.scopes[scope];
  const diagnostics = period.diagnostics ?? [];
  const interval = scope === "weak" ? selected?.weak_intervals?.accuracy :
    scope === "common" ? selected?.intervals.accuracy : null;
  const selectedByYear = new Map(selected?.years.map((row) => [row.year, row.accuracy]));
  return <>
    <FieldGroup layout="filters">
      <SelectField label="分周期对照样本" value={scope} onChange={(value) => setScope(value as Scope)} options={scopeLabels} />
      <SelectField label="分周期实验详情" value={model} onChange={setModel}
        options={period.models.map((trial) => ({ value: trial.model, label: trial.name }))} />
    </FieldGroup>
    <FactGrid facts={[
      { label: "方向判定门槛", value: rate(period.threshold) },
      { label: "有效形成日 / 指数日", value: primary ? `${count.format(primary.dates)} / ${count.format(primary.samples)}` : "—" },
      ...(scope === "common" ? [
        { label: "全猜涨 / 全猜未上涨 / 随机", value: `${rate(period.naive.always_up)} / ${rate(period.naive.always_not_up)} / ${rate(period.naive.random)}` },
      ] : []),
      ...(interval ? [{ label: "相对现用命中率差的 95% 区间", value: `${points(interval.lower)} 至 ${points(interval.upper)}` }] : []),
    ]} />
    <WorkspaceBoardTable label={`M02 ${period.horizon} 日历史验证`} rows={period.models}
      rowKey={(trial) => trial.model} columns={[
        { id: "name", label: "实验", render: (trial) => trial.name },
        { id: "accuracy", label: "命中率", numeric: true, render: (trial) => rate(trial.scopes[scope].accuracy) },
        { id: "auc", label: "ROC AUC", numeric: true, render: (trial) => indexMetric(trial.scopes[scope].auc) },
        { id: "brier", label: "Brier 分数", numeric: true, render: (trial) => indexMetric(trial.scopes[scope].brier) },
        { id: "down", label: "未上涨召回率", numeric: true, render: (trial) => rate(trial.scopes[scope].not_up_recall) },
        ...(scope === "common" ? [{
          id: "tail", label: "跌幅至少 5% 的召回率", numeric: true, render: (trial: Trial) => rate(trial.tail_5.recall),
        }] : []),
      ]} />
    {selected && reference ? <ModelMetricBars label={`${selected.name}逐年命中率差（相对现用）`}
      rows={reference.years.map((row) => {
        const year = selectedByYear.get(row.year);
        return { name: String(row.year), value: year == null ? null : year - row.accuracy };
      })} format={points} /> : null}
    {diagnostics.length > 0 ? <details className="text-sm">
      <summary className="cursor-pointer font-medium">展开 2024 年失效诊断</summary>
      <WorkspaceBoardTable label="2024 年 5 日分组对照" rows={diagnostics}
        rowKey={(row) => `${row.dimension}-${row.label}`} columns={[
          { id: "bucket", label: "样本", render: (row) => `${row.dimension} · ${row.label}` },
          { id: "count", label: "交易日", numeric: true, render: (row) => count.format(row.metrics.incumbent?.dates ?? 0) },
          { id: "accuracy", label: "现用 / 所选命中率", numeric: true, render: (row) =>
            `${rate(row.metrics.incumbent?.accuracy)} / ${rate(row.metrics[model]?.accuracy)}` },
          { id: "brier", label: "现用 / 所选 Brier", numeric: true, render: (row) =>
            `${indexMetric(row.metrics.incumbent?.brier)} / ${indexMetric(row.metrics[model]?.brier)}` },
        ]} />
    </details> : null}
  </>;
}
