import { useState } from "react";

import { WorkspaceBoardDelta, WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Button } from "@/components/ui/button";
import { FactGrid } from "@/components/ui/fact-grid";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import type { OpenApiSchemas } from "@/types/openapi.generated";
import { ModelMetricBars } from "./model-metric-bars";

type Study = OpenApiSchemas["MarketExpandingStudyRead"];
type Score = OpenApiSchemas["MarketExpandingScoreRead"];
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const number = new Intl.NumberFormat("zh-CN");
const rate = (v: number | null | undefined) => v == null ? "—" : percent.format(v);
const familyNames: Record<string, string> = { large: "大盘", mid: "中盘", small: "小盘", broad: "综合宽基", exchange: "交易所标尺", growth: "成长市场", context: "风格补充" };
const fixed: Record<string, string> = { expanding_mean: "扩展历史均值", rolling_mean: "一年滚动均值", ewma: "EWMA", zero: "零收益基准", old_ridge: "旧版 Ridge", old_ewma: "旧版 EWMA" };

export function MarketExpandingStudy({ study }: { study: Study }) {
  const [symbol, setSymbol] = useState("000985.CSI");
  const [showDetails, setShowDetails] = useState(false);
  const [phase, setPhase] = useState("test");
  const selected = study.index_results.find((r) => r.symbol === symbol) ?? study.index_results[0];
  const legacy = study.legacy_overlap ?? [];
  const labels = new Map(study.candidates.map((c) => {
    const prefix = c.scope === "single" ? "单指数" : c.scope === "local" ? "多指数 · 本地特征" : "多指数 · 联合特征";
    const name = c.model === "ridge" ? "Ridge" : c.model === "elastic_net" ? "Elastic Net" : "LightGBM";
    return [c.key, `${prefix} · ${name} ${c.feature_count} 项 / ${c.months} 个月${c.model === "ridge" && c.scope === "panel" ? ` / L2 ${c.penalty}` : ""}`];
  }));
  const model = (key: string) => fixed[key] ?? labels.get(key) ?? key;
  const scoreColumns = [
    { id: "name", label: "模型", render: (row: Score) => model(row.model) },
    { id: "rmse", label: "RMSE", numeric: true, render: (row: Score) => rate(row.rmse) },
    { id: "mae", label: "MAE", numeric: true, render: (row: Score) => rate(row.mae) },
    { id: "r2", label: "样本外 R²", numeric: true, render: (row: Score) => rate(row.r2_oos) },
    { id: "direction", label: "方向命中率", numeric: true, render: (row: Score) => rate(row.direction_accuracy) },
    { id: "dates", label: "有效预测日", numeric: true, render: (row: Score) => number.format(row.dates) },
    { id: "samples", label: "有效指数日", numeric: true, render: (row: Score) => number.format(row.samples) },
  ];
  const refits = study.refits.filter((r) => r.scope === "panel" && r.model === study.preferred_model);
  const chartRows = study.test_years.flatMap(({ year, scores }) => scores
    .filter((r) => r.model === study.preferred_model).map((r) => ({ name: String(year), value: r.r2_oos ?? null })));
  return <section aria-label="多宽基扩展窗口研究" className="grid gap-4">
    <FactGrid facts={[
      { label: "20 年研究范围", value: `${study.history_start} 至 ${study.history_end}` },
      { label: "研究交易日 / 预测指数", value: `${number.format(study.history_sessions)} / ${study.index_results.length}` },
      { label: "验证形成日", value: `${study.validation_from} 至 ${study.validation_through}` },
      { label: "独立测试形成日", value: `${study.test_from} 至 ${study.test_through}` },
      { label: "验证选定模型", value: model(study.preferred_model) },
      { label: "独立测试", value: study.preferred_passes ? "RMSE 达到扩展均值对照" : "RMSE 高于扩展均值对照" },
    ]} />
    <ModelMetricBars label="验证选定模型的逐年样本外 R²" rows={chartRows} format={rate} />
    <FieldGroup layout="filters">
      <SelectField label="评估阶段" value={phase} options={{ test: "独立测试", validation: "验证与选参" }} onChange={setPhase} />
      <SelectField label="宽基预测对象" value={selected?.symbol ?? ""} options={study.index_results.map((r) => ({ value: r.symbol, label: `${r.name} · ${r.symbol}` }))} onChange={setSymbol} />
    </FieldGroup>
    <WorkspaceBoardTable label="扩展窗口收益模型评估" rows={phase === "validation" ? study.validation : study.test} rowKey={(r) => r.model} columns={scoreColumns} />
    {phase === "test" && study.diagnostic ? <p className="text-sm text-muted-foreground">
      {model(study.diagnostic.model)}相对零收益基准的均方误差差值，95% 置信区间为
      {" "}{(study.diagnostic.lower * 10_000).toFixed(2)} 至 {(study.diagnostic.upper * 10_000).toFixed(2)} 平方百分点。
      按 {study.diagnostic.block_days} 个交易日分块重抽样。
    </p> : null}
    {selected ? <>
      <h3 className="font-medium">{selected.name}的最新预测与独立测试</h3>
      <WorkspaceBoardTable label={`${selected.name}收益预测`} rows={Object.entries(selected.predictions)} rowKey={([key]) => key} columns={[
        { id: "model", label: "模型", render: ([key]) => model(key) },
        { id: "prediction", label: "预期收益", numeric: true, render: ([, value]) => <WorkspaceBoardDelta value={value}>{rate(value)}</WorkspaceBoardDelta> },
      ]} />
      {selected.panel_test_scores.length ? <WorkspaceBoardTable label={`${selected.name}独立测试`} rows={selected.test_scores.length ? selected.test_scores : selected.panel_test_scores} rowKey={(r) => r.model} columns={scoreColumns} /> : null}
    </> : null}
    <h3 className="font-medium">宽基历史覆盖</h3>
    <WorkspaceBoardTable label="宽基指数覆盖与发布日" rows={study.index_coverage} rowKey={(r) => r.symbol} columns={[
      { id: "index", label: "指数", render: (r) => `${r.name} · ${r.symbol}` },
      { id: "family", label: "类型", render: (r) => familyNames[r.family] ?? r.family },
      { id: "launch", label: "正式发布日", render: (r) => r.launch },
      { id: "quote", label: "可用首个行情日", render: (r) => r.first_quote ?? "—" },
      { id: "first", label: "首个样本", render: (r) => r.first_sample ?? "—" },
      { id: "obs", label: "有效行情日", numeric: true, render: (r) => number.format(r.observations) },
      { id: "test", label: "成熟测试样本", numeric: true, render: (r) => number.format(r.test_samples) },
    ]} />
    {legacy.length ? <WorkspaceBoardTable label="与上一版同日期对照" rows={legacy} rowKey={(r) => r.model} columns={scoreColumns} /> : null}
    <Button variant="outline" aria-expanded={showDetails} className="justify-self-start" onClick={() => setShowDetails(!showDetails)}>
      {showDetails ? "收起扩展训练记录" : "查看扩展训练记录"}
    </Button>
    {showDetails ? <WorkspaceBoardTable label="扩展训练窗口和标签结束日"
      rows={refits.length ? refits : study.refits.filter((r) => r.scope === "panel" && r.model.startsWith("ridge_")).slice(-20)}
      rowKey={(r) => `${r.model}:${r.first_prediction}`} columns={[
        { id: "prediction", label: "首次预测日", render: (r) => r.first_prediction },
        { id: "first", label: "训练起点", render: (r) => r.first_training },
        { id: "end", label: "最后成熟标签结束日", render: (r) => r.last_label_end },
        { id: "dates", label: "训练日", numeric: true, render: (r) => number.format(r.dates) },
        { id: "pairs", label: "训练指数日", numeric: true, render: (r) => number.format(r.samples) },
        { id: "features", label: "入模特征", numeric: true, render: (r) => number.format(r.fields.length) },
      ]} /> : null}
    <ul className="grid gap-1 text-sm text-muted-foreground">
      {study.notes.map((note) => <li key={note}>{note}</li>)}
    </ul>
  </section>;
}
