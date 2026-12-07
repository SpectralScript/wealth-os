"use client";

import { useState } from "react";

import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { FactGrid } from "@/components/ui/fact-grid";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import type { OpenApiSchemas } from "@/types/openapi.generated";
import { ModelMetricBars } from "./model-metric-bars";

type Report = OpenApiSchemas["MarketDirectionTimeFrequencyRead"];

const scopes = {
  common: "中证全指 · 四周期共同样本",
  native: "中证全指 · 各周期全部成熟样本",
  panel: "全部宽基 · 四周期共同样本",
  weak: "中证全指 · 弱广度日",
  without_2025: "中证全指 · 剔除 2025 年",
  roll_free: "中证全指 · 换月窗口外",
  validation: "中证全指 · 较早验证期",
};
const metrics = {
  accuracy: "方向命中率",
  balanced_accuracy: "平衡命中率",
  auc: "ROC AUC",
  brier: "Brier 分数",
  not_up_recall: "未上涨召回率",
  up_recall: "上涨召回率",
  log_loss: "对数损失",
};
type Scope = keyof typeof scopes;
type Metric = keyof typeof metrics;

const count = new Intl.NumberFormat("zh-CN");
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const signed = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2, signDisplay: "exceptZero" });
const decimal = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 4, maximumFractionDigits: 4 });
const rate = (value: number) => percent.format(value);
const points = (value: number) => `${signed.format(value * 100)} 个百分点`;

export function MarketDirectionTimeFrequency({ report }: { report: Report }) {
  const [scope, setScope] = useState<Scope>("common");
  const [metric, setMetric] = useState<Metric>("accuracy");
  const primary = report.horizons.find((row) => row.horizon === 20);
  const [model, setModel] = useState(primary?.validation_candidate ?? "ridge_combined");
  const first = report.horizons[0];
  const trials = first?.comparisons ?? [];
  const sample = first?.comparisons.find((trial) => trial.model === "incumbent")?.scopes.common;
  if (!first || trials.length === 0) return null;
  const format = (value: number | null | undefined) => {
    if (value == null) return "—";
    return metric === "auc" || metric === "brier" || metric === "log_loss" ? decimal.format(value) : rate(value);
  };
  const comparisons = report.horizons.map((horizon) => {
    const trial = horizon.comparisons.find((item) => item.model === model);
    const reference = horizon.comparisons.find((item) => item.model === "incumbent")?.scopes[scope];
    return { ...horizon, trial, reference };
  });
  return <Card variant="inset" density="compact">
    <CardHeader>
      <CardTitle asChild><h3>M02 四周期时频模型对比</h3></CardTitle>
      <CardDescription>共同样本形成于 {first.test_from} 至 {first.test_through}。四个周期使用相同的指数和形成日。现用预测沿用冻结模型。</CardDescription>
    </CardHeader>
    <CardContent className="grid min-w-0 gap-4">
      <FactGrid facts={[
        { label: "共同样本 · 中证全指", value: `${count.format(sample?.dates ?? 0)} 个交易日` },
        { label: "纳入评估的宽基", value: count.format(report.index_count) },
        { label: "20 日研究判定门槛", value: formatThreshold(primary?.threshold) },
        { label: "新增前瞻成熟形成日", value: count.format(report.forward_mature_dates) },
      ]} />
      <FieldGroup layout="filters">
        <SelectField label="时频对比样本" value={scope} onChange={(value) => setScope(value as Scope)} options={scopes} />
        <SelectField label="时频对比指标" value={metric} onChange={(value) => setMetric(value as Metric)} options={metrics} />
      </FieldGroup>
      <WorkspaceBoardTable label="1、5、20、60 日时频模型评估" rows={trials}
        rowKey={(trial) => trial.model} columns={[
          { id: "model", label: "模型或实验", render: (trial) => trial.name },
          ...report.horizons.map((horizon) => ({
            id: String(horizon.horizon),
            label: `${horizon.horizon} 日`,
            numeric: true,
            render: (trial: typeof trials[number]) => format(
              horizon.comparisons.find((row) => row.model === trial.model)?.scopes[scope][metric],
            ),
          })),
        ]} />
      <FieldGroup layout="filters">
        <SelectField label="查看实验详情" value={model} onChange={setModel}
          options={trials.map((trial) => ({ value: trial.model, label: trial.name }))} />
      </FieldGroup>
      <ModelMetricBars
        label={`${trials.find((trial) => trial.model === model)?.name ?? ""}相对现用模型的命中率变化`}
        rows={comparisons.map((row) => ({
          name: `${row.horizon} 日`,
          value: row.trial && row.reference ? row.trial.scopes[scope].accuracy - row.reference.accuracy : null,
        }))}
        format={points}
      />
      <WorkspaceBoardTable label="所选实验与现用模型对照" rows={comparisons}
        rowKey={(row) => String(row.horizon)} columns={[
          { id: "horizon", label: "预测周期", render: (row) => `${row.horizon} 日` },
          { id: "sample", label: "有效预测日 / 指数日", numeric: true, render: (row) => {
            const stats = row.trial?.scopes[scope];
            return stats ? `${count.format(stats.dates)} / ${count.format(stats.samples)}` : "—";
          } },
          { id: "selected", label: "验证期选定候选", render: (row) =>
            trials.find((trial) => trial.model === row.validation_candidate)?.name ?? "—" },
          { id: "comparison", label: "现用 / 所选命中率", numeric: true, render: (row) =>
            row.trial && row.reference ? `${rate(row.reference.accuracy)} / ${rate(row.trial.scopes[scope].accuracy)}` : "—" },
          ...(scope === "common" ? [
            { id: "interval", label: "命中率差 95% 区间", numeric: true, render: (row: typeof comparisons[number]) =>
              row.trial ? `${points(row.trial.interval.lower)} 至 ${points(row.trial.interval.upper)}` : "—" },
            { id: "naive", label: "全猜涨 / 全猜未上涨 / 随机", numeric: true, render: (row: typeof comparisons[number]) =>
              `${rate(row.baseline.always_up)} / ${rate(row.baseline.always_not_up)} / ${rate(row.baseline.random)}` },
          ] : []),
        ]} />
      <details className="text-sm">
        <summary className="cursor-pointer font-medium">查看数据时点和选模口径</summary>
        <ul className="mt-2 grid gap-2 text-muted-foreground">
          <li>历史行情覆盖 {report.history_start} 至 {report.history_end}。每半年扩展训练，只使用折开始前已成熟的标签。</li>
          <li>EWT 提取最近 20 或 40 日的自适应高频能量。FFT 比较约 5–10 日和 15–30 日波段能量。期货序列使用固定 30 自然日基差。</li>
          <li>弱广度为上涨股票占比低于 35% 的交易日。换月窗口为主力切换日及随后四个交易日。</li>
          <li>Brier 分数和对数损失越低越好。AUC 越高，模型越能把上涨日排在未上涨日前面。</li>
          <li>共同样本内的置信区间按交易日分块估计。新方案以早期验证期选出的候选进入历史对比，继续积累前瞻证据。</li>
        </ul>
      </details>
    </CardContent>
  </Card>;
}

function formatThreshold(value: number | undefined) {
  return value == null ? "—" : rate(value);
}
