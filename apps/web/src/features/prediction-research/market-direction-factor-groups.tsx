"use client";

import { useState } from "react";

import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { FactGrid } from "@/components/ui/fact-grid";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import type { OpenApiSchemas } from "@/types/openapi.generated";
import { ModelMetricBars } from "./model-metric-bars";

type Report = OpenApiSchemas["MarketDirectionFactorGroupRead"];

const scopes = {
  main: "中证全指 · 四周期共同样本",
  panel: "宽基面板 · 四周期共同样本",
  native: "中证全指 · 本周期全部成熟样本",
} as const;
const verdicts = {
  promising: "历史增量获支持，待前瞻验证",
  inconclusive: "历史增量未获支持",
  insufficient: "有效研究样本不足",
};
const rates = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const count = new Intl.NumberFormat("zh-CN");
const decimal = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 4, maximumFractionDigits: 4 });
const points = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2, signDisplay: "exceptZero" });
const signedDecimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4, signDisplay: "exceptZero" });
const rate = (value?: number | null) => value == null ? "—" : rates.format(value);
const pp = (value: number) => points.format(value * 100);
const state = (value: number) => count.format(value);

export function MarketDirectionFactorGroups({ report, activeHorizon }: { report: Report; activeHorizon: number }) {
  const [scope, setScope] = useState<keyof typeof scopes>("main");
  const [group, setGroup] = useState("risk_tail");
  const period = report.horizons.find((row) => row.horizon === activeHorizon);
  if (!period) return null;
  const selected = period.trials.find((item) => item.key === group) ?? period.trials[0];
  const details = selected?.scores[scope];
  const coverage = report.coverage.find((row) => row.key === selected?.key);
  const progress = report.forward.periods.find((row) => row.horizon === activeHorizon);
  return <Card variant="inset" density="compact">
    <CardHeader>
      <CardTitle asChild><h3>M02 市场因子增量研究</h3></CardTitle>
      <CardDescription>每次在冻结基准上加入一组因子。统计区间按交易日分块估计。</CardDescription>
    </CardHeader>
    <CardContent className="grid min-w-0 gap-4">
      <WorkspaceBoardTable label="四周期市场因子命中率变化" rows={report.horizons}
        rowKey={(row) => String(row.horizon)} columns={[
          { id: "horizon", label: "预测周期", render: (row) => `${row.horizon} 日` },
          { id: "baseline", label: "冻结基准", render: (row) => row.reference },
          { id: "accuracy", label: "基准命中率", numeric: true, render: (row) => rate(row.trials[0]?.scores.main?.baseline.accuracy) },
          ...report.coverage.filter(({ key }) => period.trials.some((trial) => trial.key === key)).map(({ key, name }) => ({
            id: key, label: name, numeric: true, render: (row: typeof period) => {
              const trial = row.trials.find((item) => item.key === key);
              const sample = trial?.scores.main;
              return sample?.active_days ? `${pp(sample.intervals.accuracy.mean)} 个百分点` : "—";
            },
          })),
        ]} />
      <FieldGroup layout="filters">
        <SelectField label="市场因子评估范围" value={scope} options={scopes} onChange={(value) => setScope(value as keyof typeof scopes)} />
        <SelectField label="市场因子分组明细" value={selected?.key ?? ""} onChange={setGroup}
          options={period.trials.map((item) => ({ value: item.key, label: item.name }))} />
      </FieldGroup>
      <FactGrid facts={[
        { label: "本周期冻结基准", value: period.reference },
        { label: "共同样本形成日", value: `${period.first} 至 ${period.last}` },
        { label: "待成熟 / 已成熟预测", value: progress ? `${state(progress.pending_predictions)} / ${state(progress.mature_predictions)}` : "—" },
      ]} />
      <WorkspaceBoardTable label={`${period.horizon} 日因子增量比较`} rows={period.trials}
        rowKey={(row) => row.key} columns={[
          { id: "group", label: "新增因子组", render: (row) => row.name },
          { id: "sample", label: "生效日 / 样本日", numeric: true, render: (row) => {
            const sample = row.scores[scope];
            return sample ? `${state(sample.active_days)} / ${state(sample.baseline.dates)}` : "—";
          } },
          { id: "accuracy", label: "基准 / 候选命中率", numeric: true, render: (row) => `${rate(row.scores[scope]?.baseline.accuracy)} / ${rate(row.scores[scope]?.candidate.accuracy)}` },
          { id: "recall", label: "基准 / 候选未上涨召回", numeric: true, render: (row) => `${rate(row.scores[scope]?.baseline.not_up_recall)} / ${rate(row.scores[scope]?.candidate.not_up_recall)}` },
          { id: "brier", label: "Brier 变化", numeric: true, render: (row) => {
            const sample = row.scores[scope];
            return sample?.active_days ? signedDecimal.format(sample.intervals.brier.mean) : "—";
          } },
          { id: "decision", label: "共同样本结论", render: (row) =>
            row.verdict === "inconclusive" && (row.scores.main?.intervals.accuracy.upper ?? 0) < 0
              ? "历史命中率下降获支持" : verdicts[row.verdict] },
        ]} />
      {coverage && details && selected ? <>
        <p className="text-sm text-muted-foreground">{coverage.description}</p>
        {details.active_days ? <FactGrid facts={[
          { label: "命中率变化 95% 区间", value: `${pp(details.intervals.accuracy.lower)} 至 ${pp(details.intervals.accuracy.upper)} 个百分点` },
          { label: "基准 / 候选 Brier", value: `${decimal.format(details.baseline.brier)} / ${decimal.format(details.candidate.brier)}` },
          { label: "基准 / 候选平衡命中率", value: `${rate(details.baseline.balanced_accuracy)} / ${rate(details.candidate.balanced_accuracy)}` },
          { label: "分歧时基准 / 候选判对", value: `${state(details.disagreement.reference_correct)} / ${state(details.disagreement.candidate_correct)}` },
        ]} /> : null}
        {scope === "main" ? <ModelMetricBars label={`${selected.name} · 分年命中率变化`}
          rows={selected.years.map((item) => ({
            name: String(item.year), value: item.active_days ? item.candidate.accuracy - item.baseline.accuracy : null,
          }))} format={(value) => `${pp(value)} 个百分点`} /> : null}
      </> : null}
      <WorkspaceBoardTable label="市场因子标准数据覆盖" rows={report.coverage}
        rowKey={(row) => row.key} columns={[
          { id: "group", label: "因子组", render: (row) => row.name },
          { id: "available", label: "可用日期范围", render: (row) => row.first ? `${row.first} 至 ${row.last}` : "待核实" },
          { id: "days", label: "有效交易日", numeric: true, render: (row) => state(row.dates) },
        ]} />
      {report.gaps.map((line) => <p key={line} className="text-sm text-muted-foreground">{line}</p>)}
    </CardContent>
  </Card>;
}
