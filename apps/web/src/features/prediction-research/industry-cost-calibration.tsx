"use client";

import { useState } from "react";

import { WorkspaceBoardDelta, WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { FactGrid } from "@/components/ui/fact-grid";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import type { IndustryForecast } from "@/lib/api/prediction-research";
import { formatChinaDateTime } from "@/lib/time";
import { ModelMetricBars } from "./model-metric-bars";

type Study = NonNullable<IndustryForecast["calibration_study"]>;

const modelLabels: Record<string, string> = {
  frozen_tree: "冻结浅层 LightGBM",
  incremental: "预期收益换仓门槛",
  zero: "零收益",
  historical_median: "滚动历史中位数",
  market_only: "仅市场预测",
  disciplined: "市场与行业独立校准",
  frozen_scaled: "冻结波动缩放分位",
  rolling_quantiles: "滚动历史分位",
  calibrated_quantiles: "样本外残差校准",
};

const years = { overall: "全部样本外", "2024": "2024 年", "2025": "2025 年", "2026": "2026 年" };
const environments = { strong: "市场过去 20 日上涨", weak: "市场过去 20 日未上涨" };
const targets = { absolute: "绝对收益", excess: "相对中证全指超额收益" };
const pct = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const bp = (value: number) => `${(10000 * value).toFixed(2)} 基点`;
const gain = (value: number) => <WorkspaceBoardDelta value={value}>{bp(value)}</WorkspaceBoardDelta>;
function band(value?: unknown[] | null) {
  const [low, high] = value ?? [];
  return typeof low === "number" && typeof high === "number"
    ? `[${(low * 10000).toFixed(1)}, ${(high * 10000).toFixed(1)}] 基点` : "—";
}

export function IndustryCostCalibration({ study, names }: { study: Study; names?: Record<string, string> }) {
  const [period, setPeriod] = useState("overall");
  const [top, setTop] = useState("5");
  const [cost, setCost] = useState("10");
  const [target, setTarget] = useState("absolute");
  const portfolio = study.horizon <= 5;
  const rows = study.portfolios.filter((row) =>
    row.period === period && row.top_k === Number(top) && row.cost_bps === Number(cost));
  const scores = study.amplitude.filter((row) => row.period === period && row.target === target);
  const intervals = study.intervals.filter((row) => row.period === period && row.target === target);
  const weights = study.amplitude_weights;
  const name = (id: string) => names?.[id] ? `${names[id]} · ${id}` : id;

  return <Card variant="inset">
    <CardHeader>
      <CardTitle asChild><h3>换仓成本与收益校准</h3></CardTitle>
      <CardDescription>
        {portfolio ? "按次一交易日收盘模拟，超额收益以行业指数等权组合为基准。"
          : study.horizon === 20 ? "用已成熟的样本外收益分别校准市场与行业预测，误差越低越好。"
            : "P10 至 P90 的名义覆盖率为 80%。区间宽度与分位损失用于判断覆盖改善是否有代价。"}
      </CardDescription>
    </CardHeader>
    <CardContent className="grid gap-4">
      <FactGrid facts={[
        { label: "历史回放", value: `${study.replay_start} 至 ${study.as_of}` },
        { label: "前瞻封存", value: formatChinaDateTime(study.sealed_at) },
        { label: "下一交易日", value: study.next_open },
      ]} />
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <Badge variant="outline">封存时标签待成熟</Badge>
        <span className="text-muted-foreground" title={study.seal_id}>
          封存摘要 {study.seal_id.replace(/^sha256:/, "").slice(0, 10)}
        </span>
      </div>
      <FieldGroup layout="filters">
        <SelectField label="校准研究样本" value={period} onChange={setPeriod}
          options={portfolio ? { ...years, ...environments } : years} />
        {portfolio ? <>
          <SelectField label="成本研究组合" value={top} onChange={setTop}
            options={{ "3": "前 3 个行业", "5": "前 5 个行业" }} />
          <SelectField label="研究往返成本" value={cost} onChange={setCost}
            options={{ "10": "10 基点", "20": "20 基点" }} />
        </> : <SelectField label="校准研究收益口径" value={target} onChange={setTarget} options={targets} />}
      </FieldGroup>
      {portfolio ? <>
        <ModelMetricBars label="每期扣费后超额收益" format={bp}
          rows={rows.map((row) => ({name: modelLabels[row.model], value: row.net}))} />
        <WorkspaceBoardTable label="换仓门槛与冻结基线对照" rows={rows} rowKey={(row) => row.model} columns={[
          { id: "model", label: "方案", render: (row) => modelLabels[row.model] },
          { id: "gross", label: "每期费前超额", numeric: true, render: (row) => bp(row.gross) },
          { id: "net", label: "每期净超额", numeric: true, render: (row) => gain(row.net) },
          { id: "turnover", label: "单边换手率", numeric: true, render: (row) => pct.format(row.turnover) },
          { id: "phase", label: "正超额相位", numeric: true, render: (row) => `${row.positive_phases} / ${row.phases}` },
          { id: "rounds", label: "合计持有期", numeric: true, render: (row) => row.rounds },
          { id: "delta", label: "较冻结基线改善区间", numeric: true, render: (row) => band(row.delta_interval) },
        ]} />
        <p className="text-sm text-muted-foreground">各相位从不同交易日开始，单个相位内的持有期互不重叠。改善区间按配对交易日分块估计。</p>
      </> : null}
      {weights ? <>
        <ModelMetricBars label="较零收益基准的 MAE 改善" format={bp}
          rows={scores.map((row) => ({name: modelLabels[row.model], value: row.gain_zero}))} />
        <WorkspaceBoardTable label="收益幅度校准对照" rows={scores} rowKey={(row) => row.model} columns={[
          { id: "model", label: "方案", render: (row) => modelLabels[row.model] },
          { id: "mae", label: "MAE", numeric: true, render: (row) => pct.format(row.mae) },
          { id: "zero", label: "较零收益改善", numeric: true, render: (row) => gain(row.gain_zero) },
          { id: "market", label: "较仅市场预测改善", numeric: true, render: (row) => gain(row.gain_market) },
          { id: "frozen", label: "较冻结树改善", numeric: true, render: (row) => gain(row.gain_frozen) },
          { id: "sections", label: "共同截面", numeric: true, render: (row) => row.sections },
          { id: "delta", label: "较零收益改善区间", numeric: true, render: (row) => band(row.delta_interval) },
        ]} />
        <FactGrid facts={[
          { label: "最新市场权重", value: pct.format(weights.market_weight) },
          { label: "最新行业权重", value: pct.format(weights.industry_weight) },
          { label: "校准用成熟截面", value: weights.mature_dates },
          { label: "最新权重的标签截止", value: weights.last_label_end },
          ...(weights.industry_weight === 0 && study.latest_forecast[0] ? [{
            label: "行业共同绝对收益预测", value: pct.format(study.latest_forecast[0].expected_return),
          }] : []),
        ]} />
      </> : null}
      {intervals.length ? <>
        <ModelMetricBars label="实际覆盖率与 80% 名义覆盖的差距" format={pct.format}
          rows={intervals.map((row) => ({name: modelLabels[row.model], value: row.coverage - 0.8}))} />
        <WorkspaceBoardTable label="收益区间校准对照" rows={intervals} rowKey={(row) => row.model} columns={[
          { id: "model", label: "方案", render: (row) => modelLabels[row.model] },
          { id: "coverage", label: "实际覆盖率", numeric: true, render: (row) => pct.format(row.coverage) },
          { id: "width", label: "平均区间宽度", numeric: true, render: (row) => pct.format(row.width) },
          { id: "loss", label: "Pinball 损失", numeric: true, render: (row) => pct.format(row.pinball) },
          { id: "sections", label: "共同截面", numeric: true, render: (row) => row.sections },
        ]} />
        <WorkspaceBoardTable label="已封存的行业收益区间" rows={study.latest_intervals} rowKey={(row) => row.sector}
          columns={[
            { id: "sector", label: "申万一级行业", render: (row) => name(row.sector) },
            ...(["q10", "q50", "q90"] as const).map((quantile) => ({
              id: quantile, label: `P${quantile.slice(1)}`, numeric: true,
              render: (row: Study["latest_intervals"][number]) => pct.format(
                target === "absolute" ? row[`absolute_${quantile}`] : row[`excess_${quantile}`],
              ),
            })),
          ]} />
      </> : null}
    </CardContent>
  </Card>;
}
