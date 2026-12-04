"use client";

import dynamic from "next/dynamic";
import { useState } from "react";

import { WorkspaceBoardHeader } from "@/components/layout/workspace-board-layout";
import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Card, CardContent } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { SelectField } from "@/components/ui/select-field";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import type { DiagnosticPlot } from "./factor-diagnostic-plot";

const Chart = dynamic(() => import("./factor-diagnostic-plot").then((module) => module.FactorDiagnosticPlot), {
  ssr: false, loading: () => <LoadingState>正在绘制因子诊断图</LoadingState>,
});
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const marketLabels = { up: "基准上涨", down: "基准下跌", flat: "基准持平" };
const axes = { environment: "市场环境", industry: "行业", size: "市值" };

type Report = OpenApiSchemas["FactorResearchEvaluationRead"];
type Row = { id: string; values: (string | number)[] };

function Panel({ title, description, plot, headers, rows, tools }: {
  title: string; description: string; plot: DiagnosticPlot;
  headers: string[]; rows: Row[]; tools?: React.ReactNode;
}) {
  return <Card className="min-w-0">
    <WorkspaceBoardHeader title={title} description={description} headingLevel={3} />
    <CardContent className="grid min-w-0 gap-3">
      {tools}
      <figure className="min-w-0" aria-label={title}><Chart plot={plot} /></figure>
      <details>
        <summary className="cursor-pointer text-sm font-medium">查看{title}明细</summary>
        <WorkspaceBoardTable<Row, string> label={`${title}明细`} rows={rows} rowKey={(row) => row.id} pageSize={15}
          columns={headers.map((label, i) => ({ id: String(i), label, numeric: i > 0, render: (row) => row.values[i] }))} />
      </details>
    </CardContent>
  </Card>;
}

export function FactorResearchDiagnostics({ report }: { report: Report }) {
  const charts = report.charts;
  const coverage = charts?.coverage ?? [];
  const histogram = charts?.rank_ic_histogram ?? [];
  const rolling = charts?.rank_ic_rolling ?? [];
  const spread = (report.group_returns ?? []).filter((row) => row.long_short_return != null);
  const crossSection = report.mode === "cross_section";
  const points = (charts?.scatter ?? []).map((row) => ({
    ...row, position: crossSection ? row.percentile : row.value,
  })).filter((row) => row.position != null);
  const xLabel = crossSection ? "截面分位" : "因子值";
  const xFormat = crossSection ? percent.format : number.format;
  return <div className="grid min-w-0 gap-4 xl:grid-cols-2">
    {coverage.length ? <Panel title="覆盖与成熟样本"
      description={`同日有效因子值及已配对 ${report.horizon} 日远期收益，均按应有对象数计算。`}
      plot={{ kind: "time", percent: true, labels: coverage.map((row) => row.date), series: [
        { name: "有效因子覆盖率", values: coverage.map((row) => row.expected_count ? row.valid_count / row.expected_count : null) },
        { name: "成熟配对比例", values: coverage.map((row) => row.expected_count ? row.mature_count / row.expected_count : null) },
      ] }}
      headers={["交易日", "有效", "应有", "成熟配对"]}
      rows={coverage.toReversed().map((row) => ({
        id: row.date, values: [row.date, row.valid_count, row.expected_count, row.mature_count],
      }))} /> : null}
    {rolling.length ? <Panel title="滚动 Rank IC"
      description={`每点为最近 ${charts?.rolling_sections} 个有效截面的平均 Rank IC。`}
      plot={{ kind: "time", rank: true, labels: rolling.map((row) => row.date),
        series: [{ name: "滚动 Rank IC", values: rolling.map((row) => row.rank_ic) }] }}
      headers={["交易日", "滚动 Rank IC"]}
      rows={rolling.toReversed().map((row) => ({ id: row.date, values: [row.date, number.format(row.rank_ic)] }))} /> : null}
    {histogram.length ? <Panel title="Rank IC 分布" description="按逐日截面 Rank IC 统计频数，横轴为区间下限。"
      plot={{ kind: "bar", labels: histogram.map((row) => number.format(row.lower)),
        series: [{ name: "截面数", values: histogram.map((row) => row.count) }] }}
      headers={["区间下限", "区间上限", "截面数"]}
      rows={histogram.map((row) => ({ id: String(row.lower), values: [number.format(row.lower), number.format(row.upper), row.count] }))} /> : null}
    {points.length ? <Panel title="因子与远期收益"
      description={`横轴为${xLabel}，纵轴为 ${report.horizon} 日远期收益。显示 ${points.length} 个配对，共 ${number.format(charts?.paired_count ?? points.length)} 个。`}
      plot={{ kind: "scatter", percentile: crossSection, points: points.map((row) => ({
        x: row.position!, y: row.forward_return,
        label: `${row.date} · ${row.entity_id} · ${xLabel} ${xFormat(row.position!)} · 收益 ${percent.format(row.forward_return)}`,
      })) }}
      headers={["交易日与对象", xLabel, "远期收益"]}
      rows={points.toReversed().map((row) => ({ id: `${row.date}:${row.entity_id}`,
        values: [`${row.date} · ${row.entity_id}`, xFormat(row.position!), percent.format(row.forward_return)] }))} /> : null}
    {spread.length ? <Panel title="高低组收益差走势" description="每点为该日截面最高组减最低组的远期收益，按截面展示。"
      plot={{ kind: "time", percent: true, labels: spread.map((row) => row.sample_date),
        series: [{ name: "高低组收益差", values: spread.map((row) => row.long_short_return ?? null) }] }}
      headers={["交易日", "高低组收益差"]}
      rows={spread.toReversed().map((row) => ({ id: row.sample_date, values: [row.sample_date, percent.format(row.long_short_return!)] }))} /> : null}
    <SegmentPerformance report={report} />
  </div>;
}

function SegmentPerformance({ report }: { report: Report }) {
  const [preferred, setPreferred] = useState<keyof typeof axes>("environment");
  const rows = {
    environment: (report.market_conditions ?? []).map((row) => ({
      ...row, label: marketLabels[row.condition], paired_count: "—",
    })),
    industry: (report.market_segments ?? []).filter((row) => row.axis === "industry").map((row) => ({ ...row, label: row.group })),
    size: (report.market_segments ?? []).filter((row) => row.axis === "size").map((row) => ({
      ...row, label: row.group === "large" ? "大市值组" : "小市值组",
    })),
  };
  const options = (Object.keys(axes) as (keyof typeof axes)[]).filter((axis) => rows[axis].length)
    .map((axis) => ({ value: axis, label: axes[axis] }));
  if (!options.length) return null;
  const selected = rows[preferred].length ? preferred : options[0].value;
  const sample = rows[selected].toSorted((left, right) => right.rank_ic - left.rank_ic);
  const display = sample.slice(0, 12);
  return <Panel title="市场分层表现"
    description={sample.length > display.length ? "图中显示 Rank IC 最高的 12 组，明细保留全部分层。" : "按分层展示平均 Rank IC，样本数量可在明细核对。"}
    tools={<SelectField className="max-w-48" label="分层口径" value={selected} options={options}
      onChange={(axis) => setPreferred(axis as keyof typeof axes)} />}
    plot={{ kind: "horizontal", rank: true, labels: display.map((row) => row.label),
      series: [{ name: "Rank IC", values: display.map((row) => row.rank_ic) }] }}
    headers={["分层", "Rank IC", "有效截面", "配对"]}
    rows={sample.map((row) => ({ id: row.label, values: [row.label, number.format(row.rank_ic), row.cross_section_count, row.paired_count] }))} />;
}
