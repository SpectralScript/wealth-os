"use client";

import { useState } from "react";

import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { FactGrid } from "@/components/ui/fact-grid";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import type { OpenApiSchemas } from "@/types/openapi.generated";
import { ModelMetricBars } from "./model-metric-bars";

type Report = OpenApiSchemas["MarketDirectionBasisReviewRead"];
type Trial = OpenApiSchemas["MarketDirectionBasisTrialRead"];
type Pair = OpenApiSchemas["MarketDirectionExperimentPairRead"];

const scopes = {
  benchmark: "中证全指全期",
  panel: "全部宽基全期",
  validation: "中证全指较早验证期",
  without_2025: "中证全指剔除 2025 年",
  panel_without_2025: "全部宽基剔除 2025 年",
  roll_window: "中证全指换月日起五日",
  roll_free: "中证全指其余日期",
  weak_breadth: "中证全指弱广度日",
};
type Scope = keyof typeof scopes;

const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const signed = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2, signDisplay: "exceptZero" });
const decimal = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 4, maximumFractionDigits: 4 });
const count = new Intl.NumberFormat("zh-CN");
const rate = (value: number | null | undefined) => value == null ? "—" : percent.format(value);
const points = (value: number) => `${signed.format(value * 100)} 个百分点`;
const delta = (pair: Pair) => pair.candidate.accuracy == null || pair.baseline.accuracy == null
  ? null : pair.candidate.accuracy - pair.baseline.accuracy;

export function MarketDirectionBasisReview({ report }: { report: Report }) {
  const [scope, setScope] = useState<Scope>("benchmark");
  const [model, setModel] = useState("same_contract");
  const rows = report.comparisons.map((trial) => ({ trial, pair: trial[scope] }));
  const selected = report.comparisons.find((trial) => trial.model === model);
  const baseline = rows.find(({ trial }) => trial.model === "basis_control")?.pair.candidate;
  const naive = scope === "benchmark" ? report.baselines : scope === "panel" ? report.panel_baselines : null;
  const audit = report.audit;
  return <Card variant="inset" density="compact">
    <CardHeader>
      <CardTitle asChild><h3>M02 20 日基差稳健性对照</h3></CardTitle>
      <CardDescription>
        两版冻结模型与五项独立实验使用同批成熟标签和 {rate(report.threshold)} 方向门槛。
      </CardDescription>
    </CardHeader>
    <CardContent className="grid gap-4">
      <FieldGroup layout="filters">
        <SelectField label="基差对照样本" value={scope} onChange={(value) => setScope(value as Scope)} options={scopes} />
        <SelectField label="基差对照明细" value={model} onChange={setModel}
          options={report.comparisons.map(({ model: value, name: label }) => ({ value, label }))} />
      </FieldGroup>
      <FactGrid facts={[
        { label: "冻结基差命中率", value: rate(baseline?.accuracy) },
        { label: "成熟预测日 / 指数日", value: baseline
          ? `${count.format(baseline.dates)} / ${count.format(baseline.samples)}` : "—" },
        { label: "冻结后成熟形成日", value: count.format(report.forward_mature_dates) },
        ...(naive ? [
          { label: "全猜涨", value: rate(naive.up) },
          { label: "全猜未上涨", value: rate(naive.not_up) },
          { label: "五五随机期望", value: rate(naive.random) },
        ] : []),
      ]} />
      <WorkspaceBoardTable label="M02 基差及弱市交互评估" rows={rows}
        rowKey={({ trial }: { trial: Trial }) => trial.model} columns={[
          { id: "name", label: "模型或实验", render: ({ trial }) => trial.name },
          { id: "accuracy", label: "命中率", numeric: true, render: ({ pair }) => rate(pair.candidate.accuracy) },
          { id: "delta", label: "相对冻结基差", numeric: true, render: ({ pair }) => {
            const value = delta(pair);
            return value == null ? "—" : points(value);
          } },
          { id: "down", label: "未上涨召回", numeric: true, render: ({ pair }) => rate(pair.candidate.not_up_recall) },
          { id: "tail2", label: "中证全指全期跌超 2% 召回", numeric: true, render: ({ trial }) => rate(trial.tail_2?.recall) },
          { id: "tail5", label: "中证全指全期跌超 5% 召回", numeric: true, render: ({ trial }) => rate(trial.tail_5?.recall) },
          { id: "brier", label: "Brier 分数", numeric: true, render: ({ pair }) => decimal.format(pair.candidate.brier) },
        ]} />
      {selected ? <>
        <FactGrid facts={[
          { label: "全期跌超 2% 样本", value: count.format(selected.tail_2?.samples ?? 0) },
          { label: "全期跌超 5% 样本", value: count.format(selected.tail_5?.samples ?? 0) },
          { label: "预测上涨概率至少 60% 的样本", value: count.format(selected.calibration.high_count) },
          { label: "该组平均概率 / 实际上涨率", value: `${rate(selected.calibration.high_probability)} / ${rate(selected.calibration.high_actual)}` },
          { label: `冻结版高概率同一批 ${count.format(selected.calibration.matched_high_count)} 日`,
            value: `${rate(selected.calibration.matched_high_probability)} / ${rate(selected.calibration.matched_high_actual)}` },
          { label: "20 个非重叠起点中命中率提高的个数",
            value: count.format(selected.phases.filter((row) => row.delta > 0).length) },
        ]} />
        {selected[scope].accuracy_delta ? <p className="text-sm text-muted-foreground">
          所选样本内，{selected.name}相对冻结基差的命中率变化 95% 区间为 {points(selected[scope].accuracy_delta.lower)}
          {" 至 "}{points(selected[scope].accuracy_delta.upper)}。
        </p> : null}
        <ModelMetricBars label={`${selected.name}中证全指逐年命中变化`}
          rows={selected.years.map((row) => ({ name: String(row.year), value: delta(row) }))} format={points} />
        <ModelMetricBars label={`${selected.name}全期概率分箱误差`}
          rows={selected.calibration.bins.map((row) => ({
            name: `${row.label} · ${count.format(row.count)} 日`, value: row.actual - row.probability,
          }))} format={points} />
      </> : null}
      <details className="text-sm">
        <summary className="cursor-pointer font-medium">查看合约来源与样本口径</summary>
        <ul className="mt-2 grid gap-2 text-muted-foreground">
          <li>固定标准数据覆盖 {count.format(audit.actual_contracts)} 个实际合约、{count.format(audit.mapped_sessions)} 个主力映射交易日。</li>
          <li>旧连续收盘价与实际主力报价逐日可对照 {count.format(audit.comparable_sessions)} 日，其中 {count.format(audit.price_mismatch_sessions)} 日存在差异。</li>
          <li>同合约五日变化可用 {count.format(audit.same_contract_sessions)} 日，固定 30 天基差可用 {count.format(audit.fixed_maturity_sessions)} 日。固定期限只使用当日存在报价的近端和远端合约插值。</li>
          <li>完整历史形成日为 {report.test_from} 至 {report.test_through}。弱广度日按上涨股票占比低于 35% 定义。</li>
        </ul>
      </details>
    </CardContent>
  </Card>;
}
