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

type Study = NonNullable<IndustryForecast["execution_study"]>;

const modelNames: Record<string, string> = {
  zero: "零收益",
  historical_median: "历史中位数",
  market_only: "仅市场预测",
  frozen_tree: "冻结浅层 LightGBM",
  frozen_blend: "冻结历史融合",
  calibrated_robust: "稳健幅度校准",
  market_residual: "市场与行业超额分层",
  momentum: "20 日行业相对动量",
  execution_rank: "次日标签排序",
  execution_buffer: "次日标签排序＋持仓缓冲",
  historical: "历史经验分位",
  scaled: "波动缩放分位",
};

const ratio = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const formatRank = (value: number) => value.toFixed(3);
const periods = { overall: "全部样本外", "2024": "2024 年", "2025": "2025 年", "2026": "2026 年" };
const targetOptions = { absolute: "绝对收益", excess: "超额收益" };
const bps = (value: number) => `${(value * 10000).toFixed(1)} 基点`;
const gain = (value: number) => <WorkspaceBoardDelta value={value}>{bps(value)}</WorkspaceBoardDelta>;

export function IndustryExecutionStudy({ study, names }: {
  study: Study;
  names?: Record<string, string>;
}) {
  const [period, setPeriod] = useState("overall");
  const [target, setTarget] = useState("absolute");
  const [cost, setCost] = useState("10");
  const [top, setTop] = useState("5");
  const [regime, setRegime] = useState("both");
  const amplitude = study.amplitude.filter((row) => row.period === period && row.target === target);
  const ranks = study.ranking.filter((row) =>
    row.period === (regime === "both" ? period : regime) && row.top_k === Number(top));
  const ranges = study.intervals.filter((row) => row.period === period && row.target === target);
  const intervals = new Map(study.latest_intervals.map((row) => [row.sector, row]));
  const intervalValue = (sector: string, q: "q10" | "q50" | "q90") => {
    const row = intervals.get(sector);
    const value = target === "absolute" ? row?.[`absolute_${q}`] : row?.[`excess_${q}`];
    return value == null ? "—" : ratio.format(value);
  };
  return <Card>
    <CardHeader>
      <CardTitle asChild><h3>收盘收益与次日执行评估</h3></CardTitle>
      <CardDescription>{study.policy}</CardDescription>
    </CardHeader>
    <CardContent className="grid gap-4">
      <FactGrid facts={[
        { label: "历史回放", value: `${study.replay_start} 至 ${study.as_of}` },
        { label: "市场预测来源", value: study.source_market },
        { label: "预测封存", value: formatChinaDateTime(study.sealed_at) },
        { label: "下一交易日", value: study.next_open },
      ]} />
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <Badge variant="outline">前瞻样本待成熟</Badge>
        <span className="text-muted-foreground" title={study.seal_id}>封存摘要 {study.seal_id.replace(/^sha256:/, "").slice(0, 10)}</span>
      </div>
      <FieldGroup layout="filters">
        <SelectField label="执行研究样本" value={period} onChange={(value) => {setPeriod(value); setRegime("both");}} options={periods} />
        <SelectField label="收益幅度口径" value={target} onChange={setTarget} options={targetOptions} />
        <SelectField label="组合范围" value={top} onChange={setTop} options={{ "3": "前 3 个行业", "5": "前 5 个行业" }} />
        <SelectField label="组合往返成本" value={cost} onChange={setCost} options={{ "10": "10 基点", "20": "20 基点" }} />
        {period === "overall" ? <SelectField label="排序市场环境" value={regime} onChange={setRegime}
          options={{ both: "全部环境", strong: "市场过去 20 日上涨", weak: "市场过去 20 日未上涨" }} /> : null}
      </FieldGroup>
      <WorkspaceBoardTable label="收盘收益幅度对照" rows={amplitude} rowKey={(row) => row.model} columns={[
        { id: "model", label: "模型", render: (row) => modelNames[row.model] ?? row.model },
        { id: "mae", label: "MAE", numeric: true, render: (row) => ratio.format(row.mae) },
        { id: "zero", label: "较零收益改善", numeric: true, render: (row) => gain(row.gain_zero) },
        { id: "market", label: "较仅市场预测改善", numeric: true, render: (row) => gain(row.gain_market) },
        { id: "frozen", label: "较冻结模型改善", numeric: true, render: (row) => gain(row.gain_frozen) },
      ]} />
      <WorkspaceBoardTable label="次日执行排序与成本对照" rows={ranks} rowKey={(row) => row.model} columns={[
        { id: "model", label: "模型", render: (row) => modelNames[row.model] ?? row.model },
        { id: "rank", label: "执行口径 Rank IC", numeric: true, render: (row) => formatRank(row.rank_ic) },
        { id: "gross", label: "费前超额", numeric: true, render: (row) => bps(row.gross) },
        { id: "net", label: "扣费后超额", numeric: true, render: (row) => gain(cost === "10" ? row.net_10 : row.net_20) },
        { id: "turnover", label: "单边换手", numeric: true, render: (row) => ratio.format(row.turnover) },
        { id: "hit", label: "入选命中率", numeric: true, render: (row) => ratio.format(row.hit) },
        { id: "phase", label: "正超额相位", numeric: true, render: (row) =>
          `${cost === "10" ? row.positive_phases_10 : row.positive_phases_20} / ${row.phases}` },
        { id: "rounds", label: "每相位不重叠持有期", numeric: true, render: (row) => `${row.min_rounds}–${row.max_rounds}` },
      ]} />
      {ranges.length ? <WorkspaceBoardTable label="60 日收益区间校验" rows={ranges} rowKey={(row) => row.model}
        columns={[
          { id: "model", label: "模型", render: (row) => modelNames[row.model] ?? row.model },
          { id: "coverage", label: "80% 区间实际覆盖", numeric: true, render: (row) => ratio.format(row.coverage) },
          { id: "width", label: "平均区间宽度", numeric: true, render: (row) => ratio.format(row.width) },
          { id: "p10", label: "低于 P10", numeric: true, render: (row) => ratio.format(row.lower_breach) },
          { id: "p90", label: "高于 P90", numeric: true, render: (row) => ratio.format(row.upper_breach) },
        ]} /> : null}
      <WorkspaceBoardTable label="已封存的执行排序" rows={study.latest_rank.slice(0, Number(top))}
        rowKey={(row) => row.sector} columns={[
          { id: "rank", label: "排名", numeric: true, render: (row) => row.rank },
          { id: "sector", label: "申万一级行业", render: (row) =>
            names?.[row.sector] ? `${names[row.sector]} · ${row.sector}` : row.sector },
          ...(intervals.size ? (["q10", "q50", "q90"] as const).map((q) => ({
            id: q, label: `${targetOptions[target as keyof typeof targetOptions]} P${q.slice(1)}`, numeric: true,
            render: (row: Study["latest_rank"][number]) => intervalValue(row.sector, q),
          })) : []),
        ]} />
      <p className="text-sm text-muted-foreground">
        组合在次一交易日收盘建仓，以行业指数等权组合作为基准。相位按不同起始日分别计算，单个相位内的持有期互不重叠。
      </p>
    </CardContent>
  </Card>;
}
