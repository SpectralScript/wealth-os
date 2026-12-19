"use client";

import { useStockLabel } from "@/features/market/stock-label";
import dynamic from "next/dynamic";
import { useEffect, useRef, useState } from "react";

import { WorkspaceBoardHeader } from "@/components/layout/workspace-board-layout";
import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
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
  const figure = useRef<HTMLElement>(null);
  const [visible, setVisible] = useState(() => typeof IntersectionObserver === "undefined");
  const [detailsOpen, setDetailsOpen] = useState(false);
  useEffect(() => {
    const node = figure.current;
    if (visible || !node) return;
    const observer = new IntersectionObserver(([entry]) => {
      if (entry?.isIntersecting) setVisible(true);
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, [visible]);
  return <Card className="min-w-0">
    <WorkspaceBoardHeader title={title} description={description} headingLevel={3}
      actions={<Button size="sm" variant="outline" aria-expanded={detailsOpen} aria-label={`${detailsOpen ? "收起" : "查看"}${title}明细`}
        onClick={() => setDetailsOpen(!detailsOpen)}>{detailsOpen ? "收起明细" : "查看明细"}</Button>} />
    <CardContent layout="grid" spacing="compact">
      {tools}
      <figure ref={figure} className="min-h-56 min-w-0" aria-label={title}>
        {visible ? <Chart plot={plot} /> : null}
      </figure>
      {detailsOpen ? <WorkspaceBoardTable<Row, string> label={`${title}明细`} rows={rows} rowKey={(row) => row.id} pageSize={15}
        columns={headers.map((label, i) => ({ id: String(i), label, numeric: i > 0, render: (row) => row.values[i] }))} /> : null}
    </CardContent>
  </Card>;
}

export function FactorCoverageDiagnostics({ report }: { report: Report }) {
  const coverage = report.charts?.coverage ?? [];
  const rolling = report.charts?.rank_ic_rolling ?? [];
  if (!coverage.length && !rolling.length) return null;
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
      description={`每点为最近 ${report.charts?.rolling_sections} 个有效截面的平均 Rank IC。`}
      plot={{ kind: "time", rank: true, labels: rolling.map((row) => row.date),
        series: [{ name: "滚动 Rank IC", values: rolling.map((row) => row.rank_ic) }] }}
      headers={["交易日", "滚动 Rank IC"]}
      rows={rolling.toReversed().map((row) => ({ id: row.date, values: [row.date, number.format(row.rank_ic)] }))} /> : null}
  </div>;
}

export function FactorMarketDiagnostics({ report }: { report: Report }) {
  const stockLabel = useStockLabel();
  const histogram = report.charts?.rank_ic_histogram ?? [];
  const crossSection = report.mode === "cross_section";
  const points = (report.charts?.scatter ?? []).flatMap((row) => {
    const position = crossSection ? row.percentile : row.value;
    return position == null ? [] : [{ ...row, position }];
  });
  const xLabel = crossSection ? "截面分位" : "因子值";
  const xFormat = crossSection ? percent.format : number.format;
  if (!histogram.length && !points.length && !report.market_conditions?.length && !report.market_segments?.length) {
    return <EmptyState title="暂无分布或分层结果">需要可核对的截面分布、已成熟的收益配对或对应的分层数据。</EmptyState>;
  }
  return <div className="grid min-w-0 gap-4 xl:grid-cols-2">
    <SegmentPerformance report={report} />
    {histogram.length ? <Panel title="Rank IC 分布" description="按逐日截面 Rank IC 统计频数，横轴为区间下限。"
      plot={{ kind: "bar", labels: histogram.map((row) => number.format(row.lower)),
        series: [{ name: "截面数", values: histogram.map((row) => row.count) }] }}
      headers={["区间下限", "区间上限", "截面数"]}
      rows={histogram.map((row) => ({ id: String(row.lower), values: [number.format(row.lower), number.format(row.upper), row.count] }))} /> : null}
    {points.length ? <Panel title="因子与远期收益"
      description={`横轴为${xLabel}，纵轴为 ${report.horizon} 日远期收益。显示 ${points.length} 个配对，共 ${number.format(report.charts?.paired_count ?? points.length)} 个。`}
      plot={{ kind: "scatter", percentile: crossSection, points: points.map((row) => ({
        x: row.position, y: row.forward_return,
        label: `${row.date} · ${stockLabel(row.entity_id)} · ${xLabel} ${xFormat(row.position)} · 收益 ${percent.format(row.forward_return)}`,
      })) }}
      headers={["交易日与对象", xLabel, "远期收益"]}
      rows={points.toReversed().map((row) => ({ id: `${row.date}:${row.entity_id}`,
        values: [`${row.date} · ${stockLabel(row.entity_id)}`, xFormat(row.position), percent.format(row.forward_return)] }))} /> : null}
  </div>;
}

export function FactorReturnSpread({ report }: { report: Report }) {
  const spread = (report.group_returns ?? []).flatMap(({ sample_date, long_short_return }) =>
    long_short_return == null ? [] : [{ date: sample_date, value: long_short_return }]);
  if (!spread.length) return null;
  return <Panel title="高低组收益差走势" description="每点为该日截面最高组减最低组的远期收益，按截面展示。"
      plot={{ kind: "time", percent: true, labels: spread.map((row) => row.date),
        series: [{ name: "高低组收益差", values: spread.map((row) => row.value) }] }}
      headers={["交易日", "高低组收益差"]}
      rows={spread.toReversed().map((row) => ({ id: row.date, values: [row.date, percent.format(row.value)] }))} />;
}

function SegmentPerformance({ report }: { report: Report }) {
  const [preferred, setPreferred] = useState<keyof typeof axes>("environment");
  const [order, setOrder] = useState("high");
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
  const sample = rows[selected].toSorted((left, right) =>
    order === "low" ? left.rank_ic - right.rank_ic
      : order === "count" ? right.cross_section_count - left.cross_section_count
        : right.rank_ic - left.rank_ic);
  const display = sample.slice(0, 12);
  return <Panel title="市场分层表现"
    description={sample.length > display.length ? "图中显示当前排序的前 12 组，明细保留全部分层。" : "比较各分层的平均 Rank IC 和有效截面数。"}
    tools={<FieldGroup layout="toolbar">
      <SelectField className="sm:w-32" label="分层口径" value={selected} options={options}
        onChange={(axis) => setPreferred(axis as keyof typeof axes)} />
      <SelectField className="sm:w-44" label="分层排序" value={order} onChange={setOrder}
        options={{ high: "Rank IC 由高到低", low: "Rank IC 由低到高", count: "有效截面数由多到少" }} />
    </FieldGroup>}
    plot={{ kind: "horizontal", rank: true, labels: display.map((row) => row.label),
      series: [{ name: "Rank IC", values: display.map((row) => row.rank_ic) }] }}
    headers={["分层", "Rank IC", "有效截面", "配对"]}
    rows={sample.map((row) => ({ id: row.label, values: [row.label, number.format(row.rank_ic), row.cross_section_count, row.paired_count] }))} />;
}
