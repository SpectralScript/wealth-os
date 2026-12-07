"use client";

import { useState } from "react";

import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { FactGrid } from "@/components/ui/fact-grid";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import type { OpenApiSchemas } from "@/types/openapi.generated";
import { ModelMetricBars } from "./model-metric-bars";

type Report = OpenApiSchemas["MarketDirectionStockTransferRead"];
type Metric = OpenApiSchemas["MarketDirectionFrequencyMetricsRead"];
type Period = OpenApiSchemas["MarketDirectionTransferHorizonRead"];

const scopes = {
  common: "中证全指 · 四周期共同样本",
  panel: "宽基面板 · 四周期共同样本",
  native: "中证全指 · 本周期全部已成熟样本",
  validation: "中证全指 · 验证期",
} as const;
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const decimal = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 4, maximumFractionDigits: 4 });
const count = new Intl.NumberFormat("zh-CN");
const observedDate = new Intl.DateTimeFormat("zh-CN", { dateStyle: "short", timeZone: "Asia/Shanghai" });
const points = new Intl.NumberFormat("zh-CN", { signDisplay: "exceptZero", maximumFractionDigits: 2 });
const rate = (value?: number | null) => value == null ? "—" : percent.format(value);
const score = (value?: number | null) => value == null ? "—" : decimal.format(value);
const pointChange = (value: number) => points.format(value * 100);
const trial = (period: Period, model: string) => period.trials.find((row) => row.model === model);

export function MarketDirectionStockTransfer({ report, activeHorizon }: { report: Report; activeHorizon: number }) {
  const [scope, setScope] = useState<keyof typeof scopes>("common");
  const period = report.horizons.find((row) => row.horizon === activeHorizon);
  if (!period) return null;
  const selected: Metric | undefined = trial(period, "transfer_ridge")?.scopes[scope];
  const effect = scope === "common" ? period.transfer_effect.main
    : scope === "panel" ? period.transfer_effect.panel : undefined;
  const mature = Object.entries(report.forward.periods.find((row) => row.horizon === activeHorizon)?.metrics ?? {});
  const direct = trial(period, "aggregate_ridge");
  const transferred = trial(period, "transfer_ridge");
  return <Card variant="inset" density="compact">
    <CardHeader>
      <CardTitle asChild><h3>M02 股票预训练研究</h3></CardTitle>
      <CardDescription>{report.scope}</CardDescription>
    </CardHeader>
    <CardContent className="grid min-w-0 gap-4">
      <FactGrid facts={[
        { label: "历史有报价股票", value: count.format(report.stock.stocks) },
        { label: "股票日特征", value: count.format(report.stock.rows) },
        { label: "股票数据起止", value: `${report.stock.start} 至 ${report.stock.through}` },
        { label: "半年预训练快照", value: count.format(report.latest.stock_folds) },
      ]} />
      <WorkspaceBoardTable label="四周期命中率对比 · 中证全指共同样本" rows={report.horizons}
        rowKey={(row) => String(row.horizon)} columns={[
          { id: "period", label: "预测周期", render: (row) => `${row.horizon} 日` },
          { id: "published", label: "现用 M02", numeric: true, render: (row) => rate(trial(row, "published")?.scopes.common?.accuracy) },
          { id: "market", label: "现有市场特征", numeric: true, render: (row) => rate(trial(row, "market_ridge")?.scopes.common?.accuracy) },
          { id: "aggregate", label: "加入直接汇总", numeric: true, render: (row) => rate(trial(row, "aggregate_ridge")?.scopes.common?.accuracy) },
          { id: "transfer", label: "再加入预训练", numeric: true, render: (row) => rate(trial(row, "transfer_ridge")?.scopes.common?.accuracy) },
        ]} />
      <FieldGroup layout="filters">
        <SelectField label="股票预训练评估范围" value={scope} onChange={(value) => setScope(value as keyof typeof scopes)} options={scopes} />
      </FieldGroup>
      <FactGrid facts={[
        { label: `${period.horizon} 日方向门槛`, value: rate(period.threshold) },
        { label: "范围内交易日 / 指数日", value: selected ? `${count.format(selected.dates)} / ${count.format(selected.samples)}` : "—" },
        { label: "共同样本形成日", value: `${period.first} 至 ${period.last}` },
      ]} />
      <WorkspaceBoardTable label={`${period.horizon} 日股票预训练指标`} rows={period.trials}
        rowKey={(row) => row.model} columns={[
          { id: "model", label: "方案", render: (row) => row.name },
          { id: "accuracy", label: "命中率", numeric: true, render: (row) => rate(row.scopes[scope]?.accuracy) },
          { id: "balanced", label: "平衡命中率", numeric: true, render: (row) => rate(row.scopes[scope]?.balanced_accuracy) },
          { id: "auc", label: "ROC AUC", numeric: true, render: (row) => score(row.scopes[scope]?.auc) },
          { id: "brier", label: "Brier 分数", numeric: true, render: (row) => score(row.scopes[scope]?.brier) },
          { id: "loss", label: "对数损失", numeric: true, render: (row) => score(row.scopes[scope]?.log_loss) },
        ]} />
      {effect ? <p className="text-sm text-muted-foreground">
        加入预训练后，命中率变化 {pointChange(effect.accuracy.mean)} 个百分点，95% 区间为
        {" "}{pointChange(effect.accuracy.lower)} 至 {pointChange(effect.accuracy.upper)} 个百分点。
        Brier 变化 {decimal.format(effect.brier.mean)}，数值越低表示概率误差越小。
        {effect.accuracy.lower <= 0 && effect.accuracy.upper >= 0
          ? " 当前样本尚无法确认方向命中率有稳定增量。" : null}
      </p> : null}
      {scope === "common" && direct && transferred ? <ModelMetricBars
        label="中证全指按年命中率变化 · 加入预训练"
        rows={transferred.years.map((row) => {
          const base = direct.years.find((item) => item.year === row.year);
          return { name: String(row.year), value: base ? row.accuracy - base.accuracy : null };
        })}
        format={(value) => `${pointChange(value)} 个百分点`} /> : null}
      <WorkspaceBoardTable label="固定参数前瞻留档" rows={report.forward.periods}
        rowKey={(row) => String(row.horizon)} columns={[
          { id: "period", label: "预测周期", render: (row) => `${row.horizon} 日` },
          { id: "pending", label: "待成熟预测", numeric: true, render: (row) => count.format(row.pending_predictions) },
          { id: "mature", label: "已成熟预测", numeric: true, render: (row) => count.format(row.mature_predictions) },
        ]} />
      {mature.length ? <WorkspaceBoardTable label={`${period.horizon} 日已成熟前瞻指标`} rows={mature}
        rowKey={([model]) => model} columns={[
          { id: "model", label: "方案", render: ([model]) => trial(period, model)?.name ?? model },
          { id: "count", label: "指数日", numeric: true, render: ([, row]) => count.format(row.samples) },
          { id: "accuracy", label: "命中率", numeric: true, render: ([, row]) => rate(row.accuracy) },
          { id: "brier", label: "Brier 分数", numeric: true, render: ([, row]) => score(row.brier) },
        ]} /> : null}
      {report.membership.length ? <WorkspaceBoardTable label="真实指数成分口径核验" rows={report.membership}
        rowKey={(row) => row.index} columns={[
          { id: "symbol", label: "指数", render: (row) => row.index },
          { id: "date", label: "权重日期", render: (row) => row.snapshot_date },
          { id: "observed", label: "可知日期", render: (row) => observedDate.format(new Date(row.known_at)) },
          { id: "coverage", label: "已评分 / 成分", numeric: true, render: (row) => `${row.scored} / ${row.members}` },
          { id: "weight", label: "权重覆盖率", numeric: true, render: (row) => rate(row.scored_weight) },
          { id: "p5", label: "5 日成分加权分数", numeric: true, render: (row) => rate(row.probability_5) },
          { id: "p20", label: "20 日成分加权分数", numeric: true, render: (row) => rate(row.probability_20) },
        ]} /> : null}
    </CardContent>
  </Card>;
}
