import { useState } from "react";

import { WorkspaceBoardDelta, WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { FactGrid } from "@/components/ui/fact-grid";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import type { OpenApiSchemas } from "@/types/openapi.generated";
import { ModelMetricBars } from "./model-metric-bars";

type Study = OpenApiSchemas["MarketStructureStudyRead"];
type Score = OpenApiSchemas["MarketExpandingScoreRead"];
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const errorPercent = new Intl.NumberFormat("zh-CN", { style: "percent", minimumFractionDigits: 3, maximumFractionDigits: 3 });
const number = new Intl.NumberFormat("zh-CN");
const decimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const signed = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3, signDisplay: "exceptZero" });
const rate = (v: number | null | undefined) => v == null ? "—" : percent.format(v);
const errorRate = (v: number | null) => v == null ? "—" : errorPercent.format(v);
const count = (v: number | null | undefined) => v == null ? "—" : number.format(v);
const statusText: Record<Study["status"], string> = {
  improved: "误差改善通过配对检验",
  worse: "配对检验显示误差扩大",
  inconclusive: "样本外误差改善尚未确认",
};
const models: Record<string, string> = {
  zero: "零收益基准",
  expanding_mean: "扩展历史均值",
  index_only: "指数特征基线",
  stock_structure: "加入全市场结构",
  same_config: "加入结构 · 固定基线配置",
};

export function MarketStructureStudy({ study }: { study: Study }) {
  const [groupKey, setGroupKey] = useState("all");
  const [showFeatures, setShowFeatures] = useState(false);
  const group = study.groups.find(({ key }) => key === groupKey) ?? study.groups[0];
  const current = (key: string) => study.features.find((feature) => feature.key === key)?.latest;
  const chart = study.yearly.map(({ year, rmse_change }) => ({ name: String(year), value: rmse_change }));
  const facts = study.snapshot;
  const coverage = facts.market_industry_amount_coverage;
  const columns = [
    { id: "model", label: "模型", render: (row: Score) => models[row.model] ?? row.model },
    { id: "rmse", label: "RMSE", numeric: true, render: (row: Score) => errorRate(row.rmse) },
    { id: "mae", label: "MAE", numeric: true, render: (row: Score) => errorRate(row.mae) },
    { id: "direction", label: "方向命中率", numeric: true, render: (row: Score) => rate(row.direction_accuracy) },
    { id: "r2", label: "样本外 R²", numeric: true, render: (row: Score) => rate(row.r2_oos) },
    { id: "samples", label: "指数日样本", numeric: true, render: (row: Score) => count(row.samples) },
    { id: "days", label: "预测日", numeric: true, render: (row: Score) => count(row.dates) },
  ];
  return <Card variant="inset" aria-label="全市场广度与分化研究">
    <CardHeader>
      <CardTitle asChild><h3>全市场广度与分化研究</h3></CardTitle>
      <CardDescription>{statusText[study.status]} · 盘后快照 {study.as_of}</CardDescription>
    </CardHeader>
    <CardContent className="grid gap-4">
      <FactGrid facts={[
        { label: "上涨 / 下跌家数", value: `${count(facts.market_stock_up_count)} / ${count(facts.market_stock_down_count)}` },
        { label: "上涨家数占比", value: rate(current("market_stock_advancing_fraction")) },
        { label: "站上 20 / 60 日均线", value: `${rate(current("market_stock_above_ma_20"))} / ${rate(current("market_stock_above_ma_60"))}` },
        { label: "20 日收盘新高 / 新低", value: `${rate(current("market_stock_new_high_20"))} / ${rate(current("market_stock_new_low_20"))}` },
        { label: "等权减市值加权 · 单日", value: rate(current("market_stock_ew_vw_spread_1")) },
        { label: "成交额前三行业占比", value: rate(current("market_industry_turnover_top3_share")) },
        { label: "个股行情覆盖", value: count(facts.market_stock_quote_count) },
        { label: "行业成交额覆盖", value: rate(coverage) },
      ]} />
      <FieldGroup layout="filters">
        <SelectField label="广度研究评估样本" value={group?.key ?? ""} options={study.groups.map(({ key, label }) => ({ value: key, label }))} onChange={setGroupKey} />
      </FieldGroup>
      {group ? <WorkspaceBoardTable label="全市场广度样本外对照" rows={group.scores} rowKey={(r) => r.model} columns={columns} /> : null}
      <p className="text-sm text-muted-foreground">
        全部宽基的配对均方误差差值，95% 区间为 {signed.format(study.interval.lower * 10_000)} 至 {signed.format(study.interval.upper * 10_000)} 平方百分点。按 {study.interval.block_days} 个交易日分块，负值表示误差下降。
      </p>
      <ModelMetricBars label="逐年 RMSE 差值（全市场结构减指数特征）" rows={chart}
        format={(value) => value == null ? "—" : `${signed.format(value * 100)} 个百分点`} />
      <Button variant="outline" className="justify-self-start" aria-expanded={showFeatures} onClick={() => setShowFeatures(!showFeatures)}>
        {showFeatures ? "收起特征与验证明细" : "查看特征与验证明细"}
      </Button>
      {showFeatures ? <>
        <FactGrid facts={[
          { label: "个股结构覆盖", value: `${study.stock_history_start} 至 ${study.as_of} · ${count(study.stock_days)} 日` },
          { label: "收益有效配对", value: count(facts.market_stock_return_sample_count) },
          { label: "市值可配对股票", value: count(facts.market_stock_weighted_sample_count) },
          { label: "全市场结构候选 / 指数特征基线", value: `${study.candidate} / ${study.index_only_candidate}` },
        ]} />
        <WorkspaceBoardTable label="全市场特征覆盖与入模情况" rows={study.features} rowKey={(r) => r.key} columns={[
          { id: "factor", label: "因子", render: (r) => r.label },
          { id: "first", label: "可用起点", render: (r) => r.first ?? "—" },
          { id: "days", label: "有效日期", numeric: true, render: (r) => count(r.days) },
          { id: "latest", label: "最新值", numeric: true, render: (r) => r.key.includes("hhi") && r.latest != null ? decimal.format(r.latest) : rate(r.latest) },
          { id: "refits", label: "历次重训入模", numeric: true, render: (r) => `${r.selected_refits} / ${study.refits}` },
          { id: "used", label: "本期入模", render: (r) => r.used_latest ? "是" : "否" },
        ]} />
        <WorkspaceBoardTable label="验证期选参对照" rows={study.validation} rowKey={(r) => r.model} columns={columns} />
        <WorkspaceBoardTable label="中证全指最新研究预测" rows={Object.entries(study.latest)} rowKey={([key]) => key} columns={[
          { id: "model", label: "模型", render: ([key]) => models[key] ?? key },
          { id: "projection", label: "预期收益", numeric: true, render: ([, value]) => <WorkspaceBoardDelta value={value}>{rate(value)}</WorkspaceBoardDelta> },
        ]} />
        <ul className="grid gap-1 text-sm text-muted-foreground">
          {study.notes.map((note) => <li key={note}>{note}</li>)}
        </ul>
      </> : null}
    </CardContent>
  </Card>;
}
