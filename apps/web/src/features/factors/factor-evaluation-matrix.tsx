import { useStockLabel } from "@/features/market/stock-label";
import dynamic from "next/dynamic";
import { useMemo, useState } from "react";

import { WorkspaceBoardChoices } from "@/components/layout/workspace-board-controls";
import { WorkspaceSplit } from "@/components/layout/page-layout";
import { WorkspaceBoardHeader, WorkspaceBoardHighlights } from "@/components/layout/workspace-board-layout";
import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/ui/feedback-state";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { PagedItems } from "@/components/ui/paged-items";
import { SelectField } from "@/components/ui/select-field";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { MetricPlotSeries } from "@/features/metrics/metric-series";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { dailyValue } from "./factor-daily-summary";
import { FactorHeatmapCell, FactorHeatmapLegend, useFactorHeatmapNavigation } from "./factor-heatmap";
import { factorCorrelationExtent } from "./factor-presentation";

type Report = OpenApiSchemas["FactorResearchEvaluationRead"];
type Sample = {
  point?: OpenApiSchemas["FactorResearchICRead"];
  group?: OpenApiSchemas["FactorResearchGroupRead"];
  coverage?: OpenApiSchemas["FactorResearchCoveragePointRead"];
};
type Column = { horizon: number; samples: Map<string, Sample> };
type Metric = {
  key: string; label: string; ratio?: boolean; unsigned?: boolean;
  read: (sample: Sample) => number | null | undefined;
};

function buildColumns(reports: Report[]) {
  const groups = new Set<string>();
  const columns = reports.map(({ horizon, ic_series, group_returns, charts }) => {
    const samples = new Map<string, Sample>();
    for (const point of ic_series ?? []) samples.set(point.cross_section, { point });
    for (const group of group_returns ?? []) {
      samples.set(group.sample_date, { ...samples.get(group.sample_date), group });
      Object.keys(group.returns).forEach((key) => groups.add(key));
    }
    for (const coverage of charts?.coverage ?? []) {
      samples.set(coverage.date, { ...samples.get(coverage.date), coverage });
    }
    return { horizon, samples };
  }).sort((a, b) => a.horizon - b.horizon);
  const metrics: Metric[] = [
    { key: "rank_ic", label: "Rank IC", read: (s) => s.point?.rank_ic },
    { key: "ic", label: "IC", read: (s) => s.point?.ic },
    { key: "spread", label: "高低组收益差", ratio: true, read: (s) => s.group?.long_short_return },
    { key: "pairs", label: "计入 IC 配对数", unsigned: true, read: (s) => s.point?.observation_count },
    { key: "mature", label: "成熟配对数", unsigned: true, read: (s) => s.coverage?.mature_count },
    { key: "coverage", label: "有效因子覆盖率", unsigned: true, ratio: true,
      read: (s) => s.coverage?.expected_count ? s.coverage.valid_count / s.coverage.expected_count : undefined },
  ];
  for (const key of [...groups].sort((a, b) => Number(a) - Number(b))) {
    metrics.push(
      { key: `return-${key}`, label: `第 ${key} 组毛收益`, ratio: true, read: (s) => s.group?.returns[key] },
      { key: `excess-${key}`, label: `第 ${key} 组超额收益`, ratio: true, read: (s) => s.group?.excess_returns?.[key] },
    );
  }
  const samples = columns.flatMap((column) => [...column.samples.values()]);
  return { columns, options: metrics.filter((metric) => samples.some((s) => metric.read(s) != null)) };
}

const TrendChart = dynamic(() => import("@/features/metrics/metric-series-chart").then((module) => module.MetricSeriesChart), {
  ssr: false, loading: () => <LoadingState>正在绘制多周期趋势</LoadingState>,
});

function PeriodTrend({ columns, metric, days, day, inspect }: {
  columns: Column[]; metric: Metric; days: string[]; day: string; inspect: (date: string, horizon: number) => void;
}) {
  const [cursor, setCursor] = useState<string>();
  const focused = cursor && days.includes(cursor) ? cursor : day;
  const plots = useMemo(() => {
    const dates = days.toReversed();
    return columns.map(({ horizon, samples }): MetricPlotSeries => ({
      id: String(horizon), name: `未来 ${horizon} 日`, chart: "line",
      unit: metric.ratio ? "percent" : metric.unsigned ? "count" : "number",
      unitLabel: metric.ratio ? "%" : metric.unsigned ? "对" : metric.label,
      points: dates.map((date) => [date, metric.read(samples.get(date) ?? {}) ?? null]),
    })).filter((plot) => plot.points.some(([, value]) => value != null));
  }, [columns, days, metric]);
  return <div className="grid min-w-0 gap-2">
    <TrendChart key={metric.key} label={`${metric.label} 多周期趋势`} plots={plots} tradingSessions
      reference={metric.unsigned ? undefined : { value: 0 }} onDate={setCursor}
      range={{ start: days[days.length - 1], end: days[0] }} />
    <div className="flex flex-wrap items-end gap-2 border-t pt-3">
      <SelectField label="因子观测日" className="w-40" value={focused} onChange={setCursor}
        options={days.map((date) => ({ value: date, label: date }))} />
      {columns.map(({ horizon, samples }) => {
        const sample = samples.get(focused);
        const value = sample && metric.read(sample);
        const text = dailyValue(value, metric.ratio);
        return <Button key={horizon} type="button" variant="outline" disabled={value == null}
          aria-label={`查看 ${focused} 未来 ${horizon} 日 ${metric.label} 明细，${text}`}
          onClick={() => inspect(focused, horizon)}>
          未来 {horizon} 日 <span className="font-semibold tabular-nums">{text}</span>
        </Button>;
      })}
    </div>
  </div>;
}

function MatrixRows({ days, columns, day, horizon, metric, extent, select }: {
  days: readonly string[]; columns: Column[]; day: string; horizon: number; metric: Metric; extent: number;
  select: (date: string, period: number) => void;
}) {
  const navigate = useFactorHeatmapNavigation(Math.max(0, days.indexOf(day)),
    Math.max(0, columns.findIndex((column) => column.horizon === horizon)), days.length, columns.length);
  return <Table aria-label="日期与预测周期矩阵" scrollLabel="横向查看预测周期" className="border-separate border-spacing-0">
    <TableHeader><TableRow>
      <TableHead scope="col" className="sticky left-0 z-10 bg-muted">因子日 T</TableHead>
      {columns.map((column) => <TableHead key={column.horizon} scope="col" className="text-center">
        T + {column.horizon} 日
      </TableHead>)}
    </TableRow></TableHeader>
    <TableBody>{days.map((date, row) => <TableRow key={date}>
      <TableHead scope="row" className="sticky left-0 z-10 whitespace-nowrap bg-card px-2">{date}</TableHead>
      {columns.map(({ horizon: period, samples }, index) => {
        const sample = samples.get(date);
        const text = dailyValue(sample && metric.read(sample), metric.ratio);
        const count = metric.key === "coverage" ? sample?.coverage?.expected_count
          : metric.key === "rank_ic" || metric.key === "ic" ? sample?.point?.observation_count : sample?.coverage?.mature_count;
        const context = count == null || metric.key === "pairs" || metric.key === "mature" ? ""
          : `${dailyValue(count)} ${metric.key === "coverage" ? "项" : "对"}`;
        return <TableCell key={period} className="p-1 text-center">
          <FactorHeatmapCell row={row} column={index} navigation={navigate} value={sample && metric.read(sample)} text={text}
            selected={day === date && period === horizon} extent={extent} onSelect={() => select(date, period)}
            label={`${date}，未来 ${period} 日，${metric.label} ${text}${context ? `，${context}` : ""}`} />
          {context && <span className="block pt-1 text-xs text-muted-foreground">{context}</span>}
        </TableCell>;
      })}
    </TableRow>)}</TableBody>
  </Table>;
}

type PeriodMetric = {
  label: string; ratio?: boolean; read: (row: Report) => number | null | undefined;
};

function PeriodRows({ reports, horizon, select }: {
  reports: Report[]; horizon: number; select: (period: number) => void;
}) {
  const periods = [...reports].sort((a, b) => a.horizon - b.horizon);
  const single = periods[0]?.mode === "time_series";
  const definitions: PeriodMetric[] = [
    { label: single ? "Pearson 相关" : "IC", read: (r) => r.ic },
    { label: single ? "Spearman 相关" : "Rank IC", read: (r) => r.rank_ic },
    { label: "ICIR", read: (r) => r.pearson_icir },
    { label: "Rank ICIR", read: (r) => r.rank_icir },
    { label: "IC 正值占比", ratio: true, read: (r) => r.ic_positive_ratio },
    { label: "Rank IC 正值占比", ratio: true, read: (r) => r.rank_ic_positive_ratio },
    { label: "高低组收益差", ratio: true, read: (r) => r.long_short_return },
    { label: "分组单调性", read: (r) => r.monotonicity },
    { label: "最高组目标单边换手", ratio: true, read: (r) => r.economics?.top_bucket_target_turnover },
    { label: "因子覆盖率", ratio: true, read: (r) => r.coverage?.coverage_rate },
    { label: "有效覆盖标的", read: (r) => r.coverage?.covered_entity_count },
    { label: "有效配对", read: (r) => r.paired_count },
  ];
  const metrics = definitions.filter(({ read }) => periods.some((period) => read(period) != null));
  const navigate = useFactorHeatmapNavigation(0, Math.max(0, periods.findIndex((p) => p.horizon === horizon)),
    metrics.length, periods.length);
  return <div className="grid min-w-0 gap-2">
    <p className="text-sm text-muted-foreground">各行按本指标最大绝对值着色，蓝色为正，暖色为负。日期为首末有效 IC 截面，配对范围可能随周期变化。</p>
    <Table aria-label="全期指标与预测周期矩阵" scrollLabel="横向查看全期统计" className="border-separate border-spacing-0">
      <TableHeader><TableRow>
        <TableHead scope="col" className="sticky left-0 z-10 bg-muted">全期指标</TableHead>
        {periods.map((period) => <TableHead key={period.horizon} scope="col" className="text-center">
          未来 {period.horizon} 个交易日
          {!!period.ic_series?.length && <span className="block whitespace-nowrap text-xs font-normal">
            {period.ic_series[0].cross_section} 至 {period.ic_series.at(-1)?.cross_section}
          </span>}
        </TableHead>)}
      </TableRow></TableHeader>
      <TableBody>{metrics.map(({ label, read, ratio }, row) => {
        const extent = Math.max(0.0001, ...periods.map((period) => Math.abs(read(period) ?? 0)));
        return <TableRow key={label}>
          <TableHead scope="row" className="sticky left-0 z-10 min-w-28 bg-card">{label}</TableHead>
          {periods.map((period, column) => {
            const text = dailyValue(read(period), ratio);
            return <TableCell key={period.horizon} className="p-1">
              <FactorHeatmapCell row={row} column={column} text={text} value={read(period)} extent={extent}
                label={`${label}，未来 ${period.horizon} 日，${text}`} navigation={navigate}
                selected={period.horizon === horizon} onSelect={() => select(period.horizon)} />
            </TableCell>;
          })}
        </TableRow>;
      })}</TableBody>
    </Table>
  </div>;
}

function PairList({ report, day, sample, metric }: { report: Report; day: string; sample: Sample; metric: Metric }) {
  const stockLabel = useStockLabel();
  const [query, setQuery] = useState("");
  const { point, coverage } = sample;
  const total = coverage?.mature_count;
  const pairs = report.charts?.scatter.filter((row) => row.date === day) ?? [];
  const visible = pairs.filter((row) => stockLabel(row.entity_id).toUpperCase().includes(query.trim().toUpperCase()));
  return <Card variant="inset" density="flush" className="min-w-0 overflow-hidden">
    <WorkspaceBoardHeader title="所选截面" headingLevel={3} meta={`${day} · 未来 ${report.horizon} 个交易日`} />
    <WorkspaceBoardHighlights items={[
      { label: metric.label, value: dailyValue(metric.read(sample), metric.ratio) },
      ...[
        { label: "成熟配对数", value: dailyValue(total) },
        { label: "IC", value: dailyValue(point?.ic) },
        { label: "Rank IC", value: dailyValue(point?.rank_ic) },
        { label: "高低组收益差", value: dailyValue(sample.group?.long_short_return, true) },
        { label: "计入 IC 配对数", value: dailyValue(point?.observation_count) },
        { label: "有效因子 / 当日对象", value: coverage ? `${dailyValue(coverage.valid_count)} / ${dailyValue(coverage.expected_count)}` : "—" },
      ].filter((item) => item.label !== metric.label && item.value !== "—"),
    ]} />
    <CardContent className="grid min-w-0 gap-3 p-3">
      {total === 0 ? <p className="text-sm">当日暂无成熟收益配对。</p>
        : !pairs.length ? <p className="text-sm">报告未返回当日配对代码。入池名单仅代表候选范围。</p>
          : <>
            <p className="text-sm text-muted-foreground">报告展示 {pairs.length}{total != null && ` / ${dailyValue(total)}`} 个成熟配对。
              {(total == null || pairs.length < total) && "以下为抽样明细。"}</p>
            <Input type="search" aria-label="搜索当日配对名称或代码" placeholder="输入标的名称或代码"
              value={query} onChange={(event) => setQuery(event.target.value)} />
            {visible.length ? <WorkspaceBoardTable label="当日配对明细" rows={visible} rowKey={(row) => row.entity_id}
              pageSize={5} showPagination={visible.length > 5} resetKey={query} columns={[
                { id: "code", label: "标的", render: (row) => stockLabel(row.entity_id) },
                { id: "value", label: "因子值", numeric: true, render: (row) => dailyValue(row.value) },
                { id: "return", label: "远期收益", numeric: true, render: (row) => dailyValue(row.forward_return, true) },
              ]} /> : <p className="text-sm">已展示的配对中没有匹配标的。</p>}
          </>}
    </CardContent>
  </Card>;
}

export function FactorEvaluationMatrix({ report, alternatives, date, select, poolLabel }: {
  poolLabel?: string;
  report: Report; alternatives: Report[]; date: string; select: (day: string, horizon: number) => void;
}) {
  const [mode, setMode] = useState<"trend" | "daily" | "period">("trend");
  const [key, setKey] = useState("rank_ic");
  const { columns, options } = useMemo(() => buildColumns(alternatives), [alternatives]);
  const metric = options.find((item) => item.key === key) ?? options[0];
  const dates = new Set<string>();
  let magnitude = 0;
  const observed = new Set<string>();
  for (const column of columns) {
    if (!metric) break;
    for (const [day, sample] of column.samples) {
      observed.add(day);
      const value = metric.read(sample);
      if (value == null) continue;
      dates.add(day);
      magnitude = Math.max(magnitude, Math.abs(value));
    }
  }
  const canPlot = dates.size > 1;
  const trend = canPlot && mode === "trend";
  const choices = <WorkspaceBoardChoices label="评估统计范围"
    value={!metric || mode === "period" ? "period" : trend ? "trend" : "daily"} onChange={setMode}
    options={[
      ...(canPlot ? [{ value: "trend" as const, label: "多周期趋势" }] : []),
      ...(metric ? [{ value: "daily" as const, label: "逐日指标" }] : []),
      { value: "period", label: "全期指标" },
    ]} />;
  if (!metric || mode === "period") return <Card className="min-w-0 overflow-hidden">
    <WorkspaceBoardHeader title="全期指标与预测周期" meta={poolLabel} headingLevel={3} actions={choices} />
    <CardContent>
      <PeriodRows reports={alternatives} horizon={report.horizon} select={(period) => select(date, period)} />
    </CardContent>
  </Card>;
  const days = [...dates].sort().reverse();
  const current = columns.find((column) => column.horizon === report.horizon);
  const day = dates.has(date) ? date : days.find((item) => metric.read(current?.samples.get(item) ?? {}) != null) ?? days[0];
  const extent = metric.unsigned ? Math.max(1, magnitude) : metric.ratio ? Math.max(0.0001, magnitude) : factorCorrelationExtent(magnitude);
  return <Card className="min-w-0 overflow-hidden">
    <WorkspaceBoardHeader title={trend ? `${metric.label} 趋势` : "因子日与预测周期"} meta={poolLabel} headingLevel={3}
      description={trend ? "横轴为因子观测日，曲线按未来交易日数区分。各期样本可能不同。选择图下周期查看当日明细。"
        : "行表示因子观测日，列表示未来交易日数。各期的有效对象可能不同。"}
      actions={<>{choices}<SelectField label="截面指标" className="w-48" value={metric.key} onChange={setKey}
        options={options.map((item) => ({ value: item.key, label: item.label }))} /></>} />
    <CardContent>
      {trend ? <PeriodTrend columns={columns} metric={metric} day={day}
        days={[...observed].filter((item) => item >= days[days.length - 1] && item <= days[0]).sort().reverse()}
        inspect={(selected, horizon) => { select(selected, horizon); setMode("daily"); }} />
        : <WorkspaceSplit columns="balanced" className="gap-4">
          <div className="grid min-w-0 gap-3">
            <FactorHeatmapLegend extent={extent} unsigned={metric.unsigned} ratio={metric.ratio} />
            <PagedItems key={metric.key} items={days} label="因子日" size={5} initialIndex={days.indexOf(day)}>
              {(visible) => <MatrixRows days={visible} columns={columns} metric={metric} extent={extent}
                day={day} horizon={report.horizon} select={select} />}
            </PagedItems>
          </div>
          <PairList key={`${day}:${report.horizon}`} day={day} report={report} sample={current?.samples.get(day) ?? {}} metric={metric} />
        </WorkspaceSplit>}
    </CardContent>
  </Card>;
}
