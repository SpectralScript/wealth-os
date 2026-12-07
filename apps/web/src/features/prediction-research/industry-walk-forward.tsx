"use client";

import { useState } from "react";

import { WorkspaceBoardDelta, WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { FactGrid } from "@/components/ui/fact-grid";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import type { IndustryForecast } from "@/lib/api/prediction-research";
import { ModelMetricBars } from "./model-metric-bars";

type Study = NonNullable<IndustryForecast["walk_forward"]>;

export const industryModelLabels = {
  ridge: "Ridge",
  lightgbm: "浅层 LightGBM",
  baseline: "冻结基线 · Ridge 重放",
  expanding_index: "扩展窗口 · 指数 Ridge",
  enhanced_ridge: "行业因子 · Ridge",
  enhanced_lightgbm: "行业因子 · 浅层 LightGBM",
  restated_ridge: "回填成分 · Ridge",
  historical_median: "历史中位数",
  market_only: "仅市场预测",
  robust_direct: "稳健行业直估",
  layered: "市场＋行业超额",
  adaptive_blend: "历史校准融合",
  shrink_baseline: "旧口径 Ridge · 收缩",
  shrink_expanding_index: "扩展指数 Ridge · 收缩",
  shrink_enhanced_ridge: "行业 Ridge · 收缩",
  shrink_enhanced_lightgbm: "行业 LightGBM · 收缩",
  shrink_restated_ridge: "回填成分 Ridge · 收缩",
  without_breadth: "移除广度与分化",
  without_turnover: "移除成交额",
  without_valuation: "移除估值",
  momentum: "行业动量",
  calibrated_robust: "稳健幅度校准",
  market_residual: "市场与行业超额分层",
};

const stageLabels = { overall: "全部样本外", development: "早期样本外", holdout: "后段留出样本" };
const comparisons = {
  main: ["baseline", "historical_median", "market_only", "robust_direct", "layered", "adaptive_blend"],
  calibration: [
    "baseline", "shrink_baseline", "expanding_index", "shrink_expanding_index",
    "enhanced_ridge", "shrink_enhanced_ridge", "enhanced_lightgbm", "shrink_enhanced_lightgbm",
    "restated_ridge", "shrink_restated_ridge",
  ],
  ablation: ["robust_direct", "without_breadth", "without_turnover", "without_valuation", "momentum"],
};
const metricLabels = {
  rank_ic: "Rank IC", mae: "MAE", sign_accuracy: "方向命中率", zero_gain: "较零收益的 MAE 改善",
};

const targetLabels = { absolute: "绝对收益", excess: "相对中证全指超额收益" };
const integer = new Intl.NumberFormat("zh-CN");
const ratio = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const number = (value: number | null) => value == null ? "—" : value.toFixed(3);
const periods = [1, 5, 20, 60] as const;

function formatInterval(values: readonly unknown[] | null | undefined, scale = 1) {
  if (values?.length !== 2 || !values.every((value): value is number => typeof value === "number")) return "—";
  return values.map((value) => (value * scale).toFixed(scale === 1 ? 3 : 1)).join(" 至 ");
}

export function IndustryWalkForward({ study }: { study: Study }) {
  const [stage, setStage] = useState("holdout");
  const [target, setTarget] = useState("excess");
  const improved = Object.keys(study.market_inputs ?? {}).length > 0;
  const [view, setView] = useState<keyof typeof comparisons>("main");
  const [metric, setMetric] = useState<keyof typeof metricLabels>(improved ? "zero_gain" : "rank_ic");
  const allScores = study.scores.filter((row) => row.period === stage && row.target === target);
  const scores = improved ? allScores.filter((row) => comparisons[view].includes(row.model)) : allScores;
  const readMetric = (row: Study["scores"][number]) =>
    metric === "zero_gain" ? (row.zero_mae - row.mae) * 10000
      : metric === "mae" ? row.mae : metric === "sign_accuracy" ? row.sign_accuracy : row.rank_ic;
  const sharedScale = Math.max(...scores.map((row) => Math.abs(readMetric(row) ?? 0)), 0);
  const first = allScores.find((row) => row.model === "baseline");
  const scoreByPeriod = new Map(allScores.filter((row) => row.model === "baseline").map((row) => [row.horizon, row]));
  return (
    <Card>
      <CardHeader>
        <CardTitle asChild><h3>四周期样本外对照</h3></CardTitle>
        <CardDescription>{study.recommendation}</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4">
        <FactGrid facts={[
          { label: "行情历史", value: `${study.history_start} 至 ${study.history_end}` },
          { label: "覆盖行业", value: `申万 2014 版 ${study.legacy_industries} 个 · 2021 版 ${study.current_industries} 个` },
          { label: "重训频率", value: `每 ${study.refit_sessions} 个交易日扩展训练窗` },
          { label: improved ? "后段回放起点" : "后段留出起点", value: study.holdout_start },
        ]} />
        <FieldGroup layout="filters">
          <SelectField label="评估样本" options={improved ? { ...stageLabels, holdout: "后段历史回放" } : stageLabels} value={stage} onChange={setStage} />
          <SelectField label="评估收益口径" options={targetLabels} value={target} onChange={setTarget} />
          {improved ? <SelectField label="方案对照" options={{
            main: "主要模型", calibration: "旧模型收缩", ablation: "因子消融与动量",
          }} value={view} onChange={(value) => setView(value as keyof typeof comparisons)} /> : null}
          <SelectField label="图表指标" options={improved ? metricLabels : {
            rank_ic: metricLabels.rank_ic, mae: metricLabels.mae, sign_accuracy: metricLabels.sign_accuracy,
          }} value={metric} onChange={(value) => setMetric(value as keyof typeof metricLabels)} />
        </FieldGroup>
        <div className="grid min-w-0 gap-5 xl:grid-cols-2">
          {periods.map((horizon) => (
            <ModelMetricBars key={horizon} label={`${horizon} 日 · ${metricLabels[metric]}`}
              format={(value) => metric === "rank_ic" ? number(value)
                : metric === "zero_gain" ? `${value.toFixed(1)} 基点` : ratio.format(value)} scale={sharedScale}
              rows={scores.filter((row) => row.horizon === horizon).map((row) => ({
                name: industryModelLabels[row.model],
                value: readMetric(row),
              }))} />
          ))}
        </div>
        <WorkspaceBoardTable label="共同样本上的行业收益评估" rows={scores} rowKey={(row) => `${row.horizon}:${row.model}`}
          columns={[
            { id: "horizon", label: "预测周期", render: (row) => `${row.horizon} 日` },
            { id: "model", label: "模型", render: (row) => industryModelLabels[row.model] },
            { id: "mae", label: "MAE", numeric: true, render: (row) => ratio.format(row.mae) },
            { id: "baseline_delta", label: "MAE 改善", numeric: true, render: (row) => {
              const baseline = scoreByPeriod.get(row.horizon);
              if (!baseline || row.model === "baseline") return "—";
              const change = (baseline.mae - row.mae) * 10000;
              return <WorkspaceBoardDelta value={change}>
                <span title={formatInterval(row.mae_improvement_interval, 10000)}>
                  {change.toFixed(1)} 基点
                </span>
              </WorkspaceBoardDelta>;
            } },
            { id: "zero_mae", label: "零收益 MAE", numeric: true, render: (row) => ratio.format(row.zero_mae) },
            ...(improved ? [
              { id: "zero_interval", label: "较零收益改善区间（基点）", numeric: true,
                render: (row: Study["scores"][number]) => formatInterval(row.zero_interval, 10000) },
              { id: "market_mae", label: "仅市场预测 MAE", numeric: true,
                render: (row: Study["scores"][number]) => row.market_mae == null ? "—" : ratio.format(row.market_mae) },
              { id: "market_interval", label: "较市场改善区间（基点）", numeric: true,
                render: (row: Study["scores"][number]) => formatInterval(row.market_interval, 10000) },
              ...(target === "excess" ? [{
                id: "portfolio", label: "前三／前五扣费后超额", numeric: true,
                render: (row: Study["scores"][number]) =>
                  (["3", "5"] as const).map((k) => row.portfolios?.[k] == null
                    ? "—" : ratio.format(row.portfolios[k].net)).join("／"),
              }, {
                id: "portfolio_hit", label: "前三／前五命中率", numeric: true,
                render: (row: Study["scores"][number]) =>
                  (["3", "5"] as const).map((k) => row.portfolios?.[k] == null
                    ? "—" : ratio.format(row.portfolios[k].hit)).join("／"),
              }, {
                id: "regime", label: "强势／弱势 Rank IC", numeric: true,
                render: (row: Study["scores"][number]) =>
                  `${number(row.regimes?.up?.rank_ic ?? null)}／${number(row.regimes?.down?.rank_ic ?? null)}`,
              }] : []),
            ] : []),
            { id: "rmse", label: "RMSE", numeric: true, render: (row) => ratio.format(row.rmse) },
            { id: "accuracy", label: "方向命中率", numeric: true, render: (row) => ratio.format(row.sign_accuracy) },
            { id: "rank_ic", label: "Rank IC", numeric: true, render: (row) => number(row.rank_ic) },
            { id: "rank_interval", label: "Rank IC 改善区间", numeric: true, render: (row) =>
              formatInterval(row.rank_ic_improvement_interval) },
            { id: "rank_icir", label: "ICIR（未年化）", numeric: true, render: (row) => number(row.rank_icir) },
            { id: "spread", label: "前五减后五收益", numeric: true, render: (row) => ratio.format(row.top_bottom_spread) },
            { id: "samples", label: "行业日配对", numeric: true, render: (row) => integer.format(row.samples) },
            { id: "sections", label: "有效 IC 截面", numeric: true, render: (row) => integer.format(row.rank_ic_sections) },
          ]} />
        {first ? <p className="text-sm text-muted-foreground">
          同周期模型使用相同的形成日和行业。预测值全相同时 Rank IC 计为零，有效 IC 截面单独统计。
          95% 改善区间以冻结基线为参照，按连续交易日分块重采样。前五减后五为未扣费收益差。
          {!(1 in study.baseline_publications) ? "旧版没有 1 日发布，表中使用同口径 Ridge 重放。" : null}
        </p> : null}
        {study.protocol_note ? <p className="text-sm text-muted-foreground">{study.protocol_note}</p> : null}
        {improved ? <p className="text-sm text-muted-foreground">
          市场基准来源 {periods.map((horizon) => `${horizon} 日 ${study.market_inputs?.[horizon] ?? "—"}`).join(" · ")}
        </p> : null}
        <p className="text-sm text-muted-foreground">{study.constituent_note}</p>
      </CardContent>
    </Card>
  );
}
