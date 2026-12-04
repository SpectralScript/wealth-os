"use client";

import dynamic from "next/dynamic";
import type { ReactNode } from "react";
import { useMemo, useState } from "react";

import { WorkspaceBoardHeader, WorkspaceBoardHighlights } from "@/components/layout/workspace-board-layout";
import { WorkspaceSplit } from "@/components/layout/page-layout";
import { WorkspaceBoardDelta, WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { SelectField } from "@/components/ui/select-field";
import { StatusPill } from "@/components/ui/status-pill";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { FactorEvaluationDimensions } from "./factor-evaluation-dimensions";
import { FactorResearchDiagnostics } from "./factor-research-diagnostics";
import { FactorParameterMatrix } from "./factor-parameter-matrix";
import { formatGroupReturn } from "./factor-group-format";

const ICPlot = dynamic(() => import("./factor-ic-plot").then((module) => module.FactorICPlot), {
  ssr: false, loading: () => <LoadingState>正在绘制 IC 趋势</LoadingState>,
});
const DecayPlot = dynamic(() => import("./factor-ic-plot").then((module) => module.FactorDecayPlot), {
  ssr: false, loading: () => <LoadingState>正在绘制预测能力衰减</LoadingState>,
});

type Evaluation = OpenApiSchemas["FactorResearchEvaluationRead"];
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const count = new Intl.NumberFormat("zh-CN");
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const signedReturn = new Intl.NumberFormat("zh-CN", {
  style: "percent", maximumFractionDigits: 3, signDisplay: "exceptZero",
});
const format = (value: number | null | undefined) => value == null ? "—" : number.format(value);

export function FactorResearchEvaluation({ result, scope, candidateHorizons, actions, feasibility, showComparisons = true, title = "因子研究报告" }: {
  result: Evaluation; scope?: string; candidateHorizons: number[]; actions?: ReactNode; title?: string;
  feasibility?: OpenApiSchemas["FactorResearchFeasibilityRead"] | null;
  showComparisons?: boolean;
}) {
  const crossSection = result.mode === "cross_section";
  const dates = useMemo(() => result.ic_series?.map((point) => point.cross_section) ?? [], [result.ic_series]);
  const points = result.ic_series ?? [];
  const groups = result.group_returns ?? [];
  const heldOut = Boolean(result.holdout_start);
  const hasHorizonComparison = showComparisons && Boolean(result.horizon_comparison?.length);
  const coverage = result.coverage;
  const metrics = [
    { label: crossSection ? heldOut ? "留出样本 Rank IC" : "Rank IC" : "Spearman 相关",
      value: format(result.rank_ic), detail: crossSection ? "截面秩相关系数均值" : "单对象时序秩相关" },
    crossSection
      ? { label: "Rank ICIR", value: format(result.rank_icir), detail: "未年化" }
      : { label: "Pearson 相关", value: format(result.ic), detail: "单对象时序相关" },
    { label: "有效数据覆盖率", value: coverage?.coverage_rate == null ? "—" : percent.format(coverage.coverage_rate),
      detail: coverage ? `${count.format(coverage.valid_count)} / ${count.format(coverage.expected_count)} 个对象交易日` : "暂无覆盖统计" },
    { label: "实际覆盖标的数", value: format(coverage?.covered_entity_count), detail: "有有效因子值的不同标的" },
    { label: "有效配对数", value: count.format(result.paired_count), detail: "因子值与成熟远期收益" },
    { label: "有效 IC 截面数", value: crossSection ? count.format(result.ic_section_count ?? points.length) : "—" },
  ];
  const description = [
    `${result.horizon} 个交易日远期收益`, scope,
  ].filter(Boolean).join(" · ");
  return <div className="grid min-w-0 gap-4">
    <Card density="flush" className="overflow-hidden">
      <WorkspaceBoardHeader title={title} description={description} actions={actions}
        meta={heldOut ? "按日期留出" : "探索性评估"} />
      <WorkspaceBoardHighlights items={metrics} className="sm:grid-cols-3" />
      <CardContent className="grid gap-2 p-3 text-xs text-muted-foreground sm:px-4">
        {candidateHorizons.length ? <p>候选预测周期 {candidateHorizons.join("、")} 日</p> : null}
        {heldOut ? <p>评估从留出日期 {result.holdout_start} 开始。结果按本次提交的固定口径计算。</p> : null}
        {crossSection ? <p>IC {format(result.ic)} · ICIR {format(result.pearson_icir)}
          {result.rank_icir == null ? " · Rank ICIR 需要至少两个有效截面且序列标准差大于零。" : ""}</p> : null}
      </CardContent>
    </Card>
    {showComparisons && (result.parameter_comparison ? <FactorParameterMatrix comparison={result.parameter_comparison} activeHorizon={result.horizon} />
      : result.parameter_comparison_message ? <EmptyState title="暂无参数比较结果">{result.parameter_comparison_message}</EmptyState> : null)}
    {!result.paired_count ? <EmptyState title="暂无有效配对样本">所选范围还没有可用于评估的因子值和远期收益。</EmptyState> : null}
    <FactorResearchDiagnostics report={result} />
    {((crossSection && result.paired_count > 0) || hasHorizonComparison) ? <div className={
      crossSection && hasHorizonComparison ? "grid min-w-0 gap-4 lg:grid-cols-2" : "grid min-w-0 gap-4"
    }>
      {crossSection && result.paired_count > 0 ? <GroupReturns key={scope} groups={groups} longShort={result.long_short_return} monotonicity={result.monotonicity} /> : null}
      {hasHorizonComparison ? <FactorHorizonComparison result={result} title="预测能力衰减" /> : null}
    </div> : null}
    {crossSection && result.paired_count ? (
      <Card className="min-w-0 overflow-hidden">
        <WorkspaceBoardHeader title="IC 趋势" headingLevel={3} />
        <CardContent className="grid gap-3">
          {points.length ? <>
            <figure aria-label="逐日 IC 与 Rank IC 趋势" className="min-w-0">
              <ICPlot trend dates={dates} points={points} />
              <figcaption className="text-xs text-muted-foreground">按有效截面日期排列，纵轴范围为 −1 至 1。</figcaption>
            </figure>
            <details>
              <summary className="cursor-pointer text-sm font-medium">查看 IC 明细</summary>
              <WorkspaceBoardTable label="IC 明细" rows={points.toReversed()} rowKey={(point) => point.cross_section} columns={[
                { id: "date", label: "日期", render: (point) => point.cross_section },
                { id: "ic", label: "IC", numeric: true, render: (point) => format(point.ic) },
                { id: "rank", label: "Rank IC", numeric: true, render: (point) => format(point.rank_ic) },
                { id: "pairs", label: "配对", numeric: true, render: (point) => count.format(point.observation_count) },
              ]} />
            </details>
          </> : <EmptyState title="暂无有效 IC 截面">截面相关需要在同一日期配对多个对象，且因子值和收益均有差异。</EmptyState>}
        </CardContent>
      </Card>
    ) : null}
    <FactorEvaluationDimensions report={result} feasibility={feasibility} />
    <ResearchChecks coverage={coverage} checks={result.checks}
      hasMarketEvidence={Boolean(result.market_conditions?.length || result.market_segments?.length)} />
  </div>;
}

function GroupReturns({ groups, longShort, monotonicity }: {
  groups: NonNullable<Evaluation["group_returns"]>;
  longShort?: number | null;
  monotonicity?: number | null;
}) {
  const [date, setDate] = useState("all");
  const activeDate = groups.some((row) => row.sample_date === date) ? date : "all";
  const sample = activeDate === "all" ? groups : groups.filter((row) => row.sample_date === activeDate);
  const excess = groups.length > 0 && groups.every((row) => row.excess_returns != null);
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
  const max = Math.max(0.0001, ...bars.map(({ value }) => Math.abs(value)));
  return <Card className="min-w-0">
    <WorkspaceBoardHeader title={chartTitle} headingLevel={3} />
    <CardContent className="grid gap-4">
      {groups.length ? <>
        <SelectField className="max-w-52" label="分组截面" value={activeDate} onChange={setDate}
          options={[{ value: "all", label: "完整截面均值" }, ...groups.toReversed().map((row) => ({ value: row.sample_date, label: row.sample_date }))]} />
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
        </figure>
        <WorkspaceBoardHighlights items={[
          { label: "平均高低组差", value: formatGroupReturn(longShort) },
          { label: "分组单调性", value: format(monotonicity) },
        ]} />
        <p className="text-xs text-muted-foreground">统计 {groups.length} 个完整截面，组内等权，收益未扣交易成本。</p>
      </> : <EmptyState title="暂无完整分组">选定组数超过可分组对象数，或区间缺少足够样本。</EmptyState>}
    </CardContent>
  </Card>;
}

export function FactorHorizonComparison({ result, title = "预测周期对比" }: { result: Evaluation; title?: string }) {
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
    <CardContent className="grid gap-3">
      <WorkspaceSplit columns={usable && hasReturns ? "balanced" : "single"} className="gap-3">
        {usable ? <figure className="min-w-0" aria-label={`不同收益周期的${metric}`}>
          <figcaption className="text-xs text-muted-foreground">{metric}</figcaption>
          <DecayPlot points={points} metric={metric} />
        </figure> : <EmptyState title="暂无可比较的周期">所选历史区间内已成熟的远期收益或有效观测不足。</EmptyState>}
        {hasReturns ? <figure className="min-w-0" aria-label="不同收益周期的高低组收益差">
          <figcaption className="text-xs text-muted-foreground">高低组收益差</figcaption>
          <DecayPlot points={points} metric="高低组收益差" valueKey="long_short_return" />
        </figure> : null}
      </WorkspaceSplit>
      <WorkspaceBoardTable label={title} rows={points} rowKey={(point) => String(point.horizon)} columns={[
        { id: "horizon", label: "交易日", render: (point) => point.horizon },
        { id: "ic", label: crossSection ? "IC" : "Pearson 相关", numeric: true, render: (point) => format(point.ic) },
        { id: "rank", label: metric, numeric: true, render: (point) => format(point.rank_ic) },
        ...(crossSection ? [{ id: "icir", label: "ICIR", numeric: true,
          render: (point: (typeof points)[number]) => format(point.pearson_icir) },
        { id: "rank-icir", label: "Rank ICIR", numeric: true,
          render: (point: (typeof points)[number]) => format(point.rank_icir) }] : []),
        ...(hasReturns ? [{ id: "spread", label: "高低组差", numeric: true,
          render: (point: (typeof points)[number]) => formatGroupReturn(point.long_short_return) }] : []),
        { id: "pairs", label: "配对", numeric: true, render: (point) => count.format(point.paired_count) },
        ...(crossSection ? [{ id: "sections", label: "截面", numeric: true,
          render: (point: (typeof points)[number]) => count.format(point.ic_section_count ?? 0) }] : []),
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
      <dl className="grid gap-3 sm:grid-cols-3">
        {rows.map(({ label, status, detail }) => <div key={label} className="grid content-start gap-1">
          <dt className="text-sm font-medium">{label}</dt>
          <dd><StatusPill tone={status === "通过" ? "ok" : status === "已排除问题样本" ? "degraded" : "neutral"}>{status}</StatusPill></dd>
          <dd className="text-xs text-muted-foreground">{detail}</dd>
        </div>)}
      </dl>
    </CardContent>
  </Card>;
}
