"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import { ChartNoAxesCombined, ClipboardCheck, Grid3X3, ScatterChart, TrendingUp } from "lucide-react";
import dynamic from "next/dynamic";
import type { ReactNode } from "react";
import { useRef, useState } from "react";

import { FactGrid } from "@/components/ui/fact-grid";
import { WorkspaceBoardHeader, WorkspaceBoardHighlights } from "@/components/layout/workspace-board-layout";
import { WorkspaceSplit } from "@/components/layout/page-layout";
import { WorkspaceBoardDelta, WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { StatusPill } from "@/components/ui/status-pill";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { FactorEvaluationDimensions } from "./factor-evaluation-dimensions";
import { FactorEvaluationMatrix } from "./factor-evaluation-matrix";
import { FactorICExplorer } from "./factor-ic-explorer";
import { FactorCoverageDiagnostics, FactorMarketDiagnostics, FactorReturnSpread } from "./factor-research-diagnostics";
import { FactorParameterMatrix } from "./factor-parameter-matrix";
import { RankTrend } from "./factor-daily-summary";
import { formatGroupReturn } from "./factor-group-format";

const DecayPlot = dynamic(() => import("./factor-ic-plot").then((module) => module.FactorDecayPlot), {
  ssr: false, loading: () => <LoadingState>正在绘制预测能力衰减</LoadingState>,
});

type Evaluation = OpenApiSchemas["FactorResearchEvaluationRead"];
const noICPoints: NonNullable<Evaluation["ic_series"]> = [];
const views = [
  { value: "matrix", label: "周期对比", Icon: Grid3X3 },
  { value: "returns", label: "周期与收益", Icon: TrendingUp },
  { value: "sections", label: "逐日截面", Icon: ChartNoAxesCombined },
  { value: "market", label: "分布与分层", Icon: ScatterChart },
  { value: "evidence", label: "验证证据", Icon: ClipboardCheck },
];
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const count = new Intl.NumberFormat("zh-CN");
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const signedReturn = new Intl.NumberFormat("zh-CN", {
  style: "percent", maximumFractionDigits: 3, signDisplay: "exceptZero",
});
const format = (value: number | null | undefined) => value == null ? "—" : number.format(value);

export function FactorResearchEvaluation({ result, scope, scopeDetail, scopeView, candidateHorizons, actions, feasibility,
  horizonComparison, periods, onPeriod, poolLabel, excludedSections, analysisKind, showComparisons = true, title = "因子研究报告" }: {
  result: Evaluation; scopeView?: ReactNode; scope?: string; scopeDetail?: string; candidateHorizons: number[]; actions?: ReactNode; title?: string;
  feasibility?: OpenApiSchemas["FactorResearchFeasibilityRead"] | null;
  horizonComparison?: ReactNode;
  periods?: Evaluation[];
  poolLabel?: string;
  onPeriod?: (period: number) => void;
  excludedSections?: Readonly<Record<string, string>>;
  analysisKind?: string;
  showComparisons?: boolean;
}) {
  const [sectionDate, setSectionDate] = useState("all");
  const [groupDate, setGroupDate] = useState("all");
  const [groupBasis, setGroupBasis] = useState("excess");
  const analysisStart = useRef<HTMLDivElement>(null);
  const analysisBar = useRef<HTMLDivElement>(null);
  const crossSection = result.mode === "cross_section";
  const points = result.ic_series ?? noICPoints;
  const matrixReports = periods ?? [result];
  const hasDaily = matrixReports.some((item) => item.ic_series?.length || item.group_returns?.length);
  const hasMatrix = matrixReports.length > 1 || hasDaily || matrixReports.some((item) => item.charts?.coverage?.length);
  const groups = result.group_returns ?? [];
  const heldOut = Boolean(result.holdout_start);
  const hasHorizonComparison = showComparisons && Boolean(result.horizon_comparison?.length);
  const hasReturnContent = Boolean(horizonComparison || hasHorizonComparison || groups.length
    || (showComparisons && (result.parameter_comparison || result.parameter_comparison_message)));
  const defaultView = hasDaily && matrixReports.length > 1 ? "matrix"
    : hasReturnContent ? "returns" : crossSection ? "sections" : "evidence";
  const coverage = result.coverage;
  const interval = result.rank_ic_interval;
  const rate = coverage?.coverage_rate;
  const metrics = [
    { label: crossSection ? heldOut ? "留出样本 Rank IC" : "Rank IC" : "Spearman 相关",
      value: format(result.rank_ic), detail: crossSection
        ? interval && result.rank_ic != null ? <RankIcInterval value={result.rank_ic} lower={interval[0]} upper={interval[1]} />
          : "截面秩相关系数均值"
        : "单对象时序秩相关" },
    crossSection
      ? { label: "Rank ICIR", value: format(result.rank_icir), detail: "未年化" }
      : { label: "Pearson 相关", value: format(result.ic), detail: "单对象时序相关" },
    { label: "有效数据覆盖率", value: rate == null ? "—" : percent.format(rate),
      detail: coverage ? <span className="grid gap-1.5">
        <span>{count.format(coverage.valid_count)} / {count.format(coverage.expected_count)} 个对象交易日</span>
        {rate == null ? null : <span aria-hidden="true" className="h-1 overflow-hidden rounded-full bg-muted">
          <span className="block h-full rounded-full bg-primary" style={{ width: `${Math.max(0, Math.min(1, rate)) * 100}%` }} />
        </span>}
      </span> : "暂无覆盖统计" },
    { label: "实际覆盖标的数", value: format(coverage?.covered_entity_count), detail: "有有效因子值的不同标的" },
    { label: "有效配对数", value: count.format(result.paired_count), detail: "因子值与成熟远期收益" },
    crossSection
      ? { label: "有效 IC 截面数", value: count.format(result.ic_section_count ?? points.length) }
      : { label: "可用观测数", value: coverage ? count.format(coverage.valid_count) : "—" },
  ];
  const description = [
    `${result.horizon} 个交易日远期收益`, scope,
  ].filter(Boolean).join(" · ");
  return <ContentLayout layout="grid">
    <Card density="flush" className="overflow-hidden border-primary/25">
      <WorkspaceBoardHeader title={title} description={description} actions={actions}
        meta={heldOut ? "按日期留出" : analysisKind ?? "探索性评估"} />
      {scopeView}
      <WorkspaceBoardHighlights items={metrics} className="sm:grid-cols-3" />
      <CardContent className="grid gap-2 p-3 text-xs text-muted-foreground sm:px-4">
        {candidateHorizons.length ? <p>候选预测周期 {candidateHorizons.join("、")} 日</p> : null}
        {heldOut ? <p>评估从留出日期 {result.holdout_start} 开始。结果按本次提交的固定口径计算。</p> : null}
        {crossSection ? <p>IC {format(result.ic)} · ICIR {format(result.pearson_icir)}
          {result.rank_icir == null ? " · Rank ICIR 需要至少两个有效截面且序列标准差大于零。" : ""}</p> : null}
        {crossSection && points.length > 1 && <div className="flex flex-wrap items-center gap-x-5 gap-y-2 border-t pt-2 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <span>近 {Math.min(24, points.length)} 个有效截面</span>
            <RankTrend values={points.slice(-24).map((point) => point.rank_ic)} />
            <span>最近一期 Rank IC <strong className="tabular-nums text-foreground">{format(points.at(-1)?.rank_ic)}</strong></span>
          </div>
          <span>全期正值占比 <strong className="tabular-nums text-foreground">{result.rank_ic_positive_ratio == null ? "—" : percent.format(result.rank_ic_positive_ratio)}</strong></span>
          <span>高低组收益差 <strong className="tabular-nums text-foreground">{formatGroupReturn(result.long_short_return)}</strong></span>
        </div>}
        {scopeDetail ? <p className="break-words border-t pt-2 text-sm">{scopeDetail}</p> : null}
      </CardContent>
    </Card>
    {!result.paired_count ? <EmptyState title="暂无有效配对样本">所选范围还没有可用于评估的因子值和远期收益。</EmptyState> : null}
    <Tabs key={`${result.mode}-${hasMatrix ? "matrix" : hasReturnContent}`} defaultValue={defaultView} activationMode="manual" className="min-w-0"
      onValueChange={() => {
        const start = analysisStart.current;
        const bar = analysisBar.current;
        if (start && bar && start.getBoundingClientRect().top < bar.getBoundingClientRect().top) {
          start.scrollIntoView({ block: "start" });
        }
      }}>
      <div ref={analysisStart} />
      <div ref={analysisBar} className="sm:sticky top-0 z-10 bg-background py-1.5">
        <TabsList level={2} aria-label="评估分析视图" className="max-sm:grid max-sm:w-full max-sm:grid-cols-2">
          {views.filter(({ value }) => (value !== "matrix" || hasMatrix) && (value !== "sections" || crossSection) && (value !== "returns" || hasReturnContent)).map(({ value, label, Icon }) => <TabsTrigger key={value} value={value} className="max-sm:justify-start">
            <Icon aria-hidden="true" className="size-4 shrink-0" />{label}
          </TabsTrigger>)}
        </TabsList>
      </div>
      {hasMatrix && <TabsContent value="matrix" className="mt-0">
        <FactorEvaluationMatrix poolLabel={poolLabel} report={result} alternatives={matrixReports} date={sectionDate}
          select={(day, horizon) => { setSectionDate(day); setGroupDate(day); onPeriod?.(horizon); }} />
      </TabsContent>}
      <TabsContent value="returns" className="mt-0 grid gap-3 data-[state=inactive]:hidden">
        {horizonComparison}
        {showComparisons && (result.parameter_comparison ? <FactorParameterMatrix comparison={result.parameter_comparison} activeHorizon={result.horizon} />
          : result.parameter_comparison_message ? <EmptyState title="暂无参数比较结果">{result.parameter_comparison_message}</EmptyState> : null)}
        {!horizonComparison && hasHorizonComparison ? <FactorHorizonComparison result={result} title="预测能力衰减" /> : null}
        {groups.length ? <WorkspaceSplit columns="balanced" className="gap-3">
          <GroupReturns groups={groups} longShort={result.long_short_return} monotonicity={result.monotonicity}
            date={groupDate} basis={groupBasis} onDateChange={setGroupDate} onBasisChange={setGroupBasis} />
          <FactorReturnSpread report={result} />
        </WorkspaceSplit> : null}
        {!hasReturnContent ? <EmptyState title="暂无周期对比或分组收益">当前预测周期的可用统计见报告摘要。</EmptyState> : null}
      </TabsContent>
      <TabsContent value="sections" className="mt-0 grid gap-3 data-[state=inactive]:hidden">
        <FactorICExplorer points={points} coverage={result.charts?.coverage} excluded={excludedSections}
          selection={{ date: sectionDate, onChange: setSectionDate }} />
        <FactorCoverageDiagnostics report={result} />
      </TabsContent>
      <TabsContent value="market" className="mt-0">
        <FactorMarketDiagnostics report={result} />
      </TabsContent>
      <TabsContent value="evidence" className="mt-0 grid gap-3 data-[state=inactive]:hidden">
        <ResearchChecks coverage={coverage} checks={result.checks}
          hasMarketEvidence={Boolean(result.market_conditions?.length || result.market_segments?.length)} />
        <FactorEvaluationDimensions report={result} feasibility={feasibility} />
      </TabsContent>
    </Tabs>
  </ContentLayout>;
}

function RankIcInterval({ value, lower, upper }: { value: number; lower: number; upper: number }) {
  const extent = Math.max(0.0001, Math.abs(value), Math.abs(lower), Math.abs(upper));
  const position = (point: number) => `${50 + point / extent * 46}%`;
  return <span className="grid gap-1">
    <span>估计区间 {format(lower)} 至 {format(upper)}</span>
    <span className="relative block h-3 max-w-44 rounded-full bg-muted" aria-hidden="true">
      <span className="absolute inset-y-0 left-1/2 border-l border-muted-foreground" />
      <span className="absolute top-1/2 h-1 -translate-y-1/2 rounded-full bg-primary/55"
        style={{ left: position(lower), right: position(-upper) }} />
      <span className="absolute top-1/2 size-2 -translate-x-1/2 -translate-y-1/2 rounded-full bg-primary"
        style={{ left: position(value) }} />
    </span>
  </span>;
}

function GroupReturns({ groups, longShort, monotonicity, date, basis, onDateChange, onBasisChange }: {
  groups: NonNullable<Evaluation["group_returns"]>;
  longShort?: number | null;
  monotonicity?: number | null;
  date: string;
  basis: string;
  onDateChange: (date: string) => void;
  onBasisChange: (basis: string) => void;
}) {
  const selected = groups.find((row) => row.sample_date === date);
  const activeDate = selected?.sample_date ?? "all";
  const sample = selected ? [selected] : groups;
  const hasExcess = groups.length > 0 && groups.every((row) => row.excess_returns != null);
  const excess = hasExcess && basis === "excess";
  const chartTitle = excess ? "分组超额收益" : "分组毛收益";
  const totals = new Map<string, { sum: number; n: number }>();
  for (const row of sample) {
    for (const [group, value] of Object.entries(excess ? row.excess_returns ?? {} : row.returns)) {
      const total = totals.get(group) ?? { sum: 0, n: 0 };
      totals.set(group, { sum: total.sum + value, n: total.n + 1 });
    }
  }
  const bars = [...totals].sort(([left], [right]) => Number(left) - Number(right))
    .map(([group, { sum, n }]) => ({ group, value: sum / n }));
  let max = 0.0001;
  for (const row of groups) {
    for (const value of Object.values(excess ? row.excess_returns ?? {} : row.returns)) {
      max = Math.max(max, Math.abs(value));
    }
  }
  return <Card className="min-w-0">
    <WorkspaceBoardHeader title={chartTitle} headingLevel={3} />
    <CardContent layout="grid">
      {groups.length ? <>
        <FieldGroup layout="toolbar">
          <SelectField className="sm:w-40" label="分组截面" value={activeDate} onChange={onDateChange}
            options={[{ value: "all", label: "完整截面均值" }, ...groups.toReversed().map((row) => ({ value: row.sample_date, label: row.sample_date }))]} />
          {hasExcess ? <SelectField className="sm:w-36" label="收益口径" value={basis} onChange={onBasisChange}
            options={{ excess: "相对截面等权", gross: "分组毛收益" }} /> : null}
        </FieldGroup>
        <figure aria-label={`${chartTitle}对比`} className="grid gap-2">
          <figcaption className="text-xs text-muted-foreground">{excess
            ? "第 1 组得分最低。基准为同一截面有效配对样本的等权收益。"
            : "第 1 组得分最低，中线为零。收益未扣交易费用。"}</figcaption>
          <ul className="grid gap-2">{bars.map(({ group, value }) => <li key={group}
            className="grid grid-cols-[3.25rem_minmax(0,1fr)_5.25rem] items-center gap-2 text-sm">
            <span className="whitespace-nowrap">第 {group} 组</span>
            <div aria-hidden="true" className="relative h-4 bg-muted">
              <div className="absolute inset-y-0 left-1/2 border-l border-muted-foreground" />
              <div className={value < 0 ? "absolute inset-y-0 right-1/2 bg-market-fall" : "absolute inset-y-0 left-1/2 bg-market-rise"}
                style={{ width: `${Math.abs(value) / max * 50}%` }} />
            </div>
            <span className="text-right"><WorkspaceBoardDelta value={value}>{signedReturn.format(value)}</WorkspaceBoardDelta></span>
          </li>)}</ul>
          <p className="text-xs text-muted-foreground">
            同一口径下各截面共用刻度 {signedReturn.format(-max)} 至 {signedReturn.format(max)}。
          </p>
        </figure>
        <WorkspaceBoardHighlights items={[
          selected
            ? { label: "当日高低组差", value: formatGroupReturn(selected.long_short_return) }
            : { label: "平均高低组差", value: formatGroupReturn(longShort) },
          { label: "全期分组单调性", value: format(monotonicity) },
        ]} />
        <p className="text-xs text-muted-foreground">
          {selected ? `${selected.sample_date} 截面` : `统计 ${groups.length} 个完整截面`}，组内等权，收益未扣交易成本。
        </p>
      </> : <EmptyState title="暂无完整分组">选定组数超过可分组对象数，或区间缺少足够样本。</EmptyState>}
    </CardContent>
  </Card>;
}

export function FactorHorizonComparison({ result, title = "预测周期对比", activeHorizon, onSelect }: {
  result: Evaluation; title?: string; activeHorizon?: number; onSelect?: (horizon: number) => void;
}) {
  const points = result.horizon_comparison ?? [];
  const crossSection = result.mode === "cross_section";
  const sample = result.comparison_sample;
  const usable = points.filter((point) => point.rank_ic != null).length;
  const hasReturns = points.some((point) => point.long_short_return != null);
  const metric = crossSection ? "Rank IC" : "Spearman 相关";
  return <Card className="min-w-0">
    <WorkspaceBoardHeader title={title} headingLevel={title === "预测周期对比" ? 2 : 3}
      description={sample === "per_horizon" ? "各周期使用各自已成熟的收益样本，实际配对数见下表。"
        : "各期限使用相同的、远期收益均已成熟的样本。"} />
    <CardContent layout="grid" spacing="compact">
      <WorkspaceSplit columns={usable && hasReturns ? "balanced" : "single"} className="gap-3">
        {usable ? <figure className="min-w-0" aria-label={`不同收益周期的${metric}`}>
          <figcaption className="text-xs text-muted-foreground">{metric}</figcaption>
          <DecayPlot points={points} metric={metric} activeHorizon={activeHorizon} onSelect={onSelect} />
        </figure> : <EmptyState title="暂无可比较的周期">所选历史区间内已成熟的远期收益或有效观测不足。</EmptyState>}
        {hasReturns ? <figure className="min-w-0" aria-label="不同收益周期的高低组收益差">
          <figcaption className="text-xs text-muted-foreground">高低组收益差</figcaption>
          <DecayPlot points={points} metric="高低组收益差" valueKey="long_short_return"
            activeHorizon={activeHorizon} onSelect={onSelect} />
        </figure> : null}
      </WorkspaceSplit>
      <WorkspaceBoardTable label={title} rows={points} rowKey={(point) => String(point.horizon)} columns={[
        { id: "horizon", label: "预测周期", render: (point) => onSelect
          ? <Button type="button" size="sm" variant={point.horizon === activeHorizon ? "secondary" : "ghost"}
            aria-label={`查看 ${point.horizon} 日评估`} aria-pressed={point.horizon === activeHorizon}
            onClick={() => onSelect(point.horizon)}>{point.horizon} 日</Button>
          : `${point.horizon} 日` },
        { id: "ic", label: crossSection ? "IC" : "Pearson 相关", numeric: true, render: (point) => format(point.ic) },
        { id: "rank", label: metric, numeric: true, render: (point) => format(point.rank_ic) },
        ...(crossSection ? [{ id: "icir", label: "ICIR", numeric: true,
          render: (point: (typeof points)[number]) => format(point.pearson_icir) },
        { id: "rank-icir", label: "Rank ICIR", numeric: true,
          render: (point: (typeof points)[number]) => format(point.rank_icir) }] : []),
        ...(crossSection ? [
          { id: "positive", label: "IC 正值占比", numeric: true,
            render: (point: (typeof points)[number]) => formatGroupReturn(point.ic_positive_ratio) },
          { id: "rank-positive", label: "Rank IC 正值占比", numeric: true,
            render: (point: (typeof points)[number]) => formatGroupReturn(point.rank_ic_positive_ratio) },
        ] : []),
        ...(hasReturns ? [{ id: "spread", label: "高低组差", numeric: true,
          render: (point: (typeof points)[number]) => formatGroupReturn(point.long_short_return) }] : []),
        { id: "pairs", label: "配对", numeric: true, render: (point) => count.format(point.paired_count) },
        ...(crossSection ? [{ id: "sections", label: "截面", numeric: true,
          render: (point: (typeof points)[number]) => point.ic_section_count == null
            ? "—" : count.format(point.ic_section_count) }] : []),
      ]} />
    </CardContent>
  </Card>;
}

function ResearchChecks({ coverage, checks, hasMarketEvidence }: {
  coverage: Evaluation["coverage"]; checks: Evaluation["checks"]; hasMarketEvidence: boolean;
}) {
  const timing = coverage?.timing_status;
  const decision = coverage?.decision_timing === "market_open" ? "样本日开盘" : "样本日结束";
  const rows = [
    { label: "数据时点检查", status: timing === "passed" ? "通过" : timing === "excluded" ? "已排除问题样本" : "待验证",
      detail: timing === "excluded" ? `${coverage?.late_count} 条晚于决策时点，${coverage?.missing_timestamp_count} 条缺少可知时间。`
        : timing === "passed" ? `已核对有效因子值在${decision}时可知。` : "暂无可知时间的检查证据。" },
    { label: "市场适用性", status: checks?.market_applicability === "pending" ? "待验证" : "暂无记录",
      detail: hasMarketEvidence ? "已得到部分分层统计，适用范围仍需独立验证。" : "尚无可核对的跨市场或分层表现。" },
    { label: "成本后收益", status: checks?.net_of_costs === "pending" ? "待验证" : "暂无记录",
      detail: "需结合换手、交易费用和滑点进行验证。" },
  ];
  return <Card className="min-w-0">
    <WorkspaceBoardHeader title="验证检查" headingLevel={3} />
    <CardContent>
      <FactGrid columns={3} className="gap-3">
        {rows.map(({ label, status, detail }) => <div key={label} className="grid content-start gap-1">
          <dt className="text-sm font-medium">{label}</dt>
          <dd><StatusPill tone={status === "通过" ? "ok" : status === "已排除问题样本" ? "degraded" : "neutral"}>{status}</StatusPill></dd>
          <dd className="text-xs text-muted-foreground">{detail}</dd>
        </div>)}
      </FactGrid>
    </CardContent>
  </Card>;
}
