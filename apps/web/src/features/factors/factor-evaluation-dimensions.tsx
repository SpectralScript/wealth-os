"use client";

import { useState } from "react";

import { ChevronDown } from "lucide-react";
import { Button } from "@/components/ui/button";
import { WorkspaceBoardChoices } from "@/components/layout/workspace-board-controls";
import { WorkspaceBoardHeader } from "@/components/layout/workspace-board-layout";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type Report = OpenApiSchemas["FactorResearchEvaluationRead"];
type Feasibility = OpenApiSchemas["FactorResearchFeasibilityRead"];
type State = "有结果" | "部分有结果" | "待验证" | "无数据" | "不适用";
type EvidenceFilter = "all" | "available" | "missing";
type Dimension = { title: string; state: State; detail: string; values?: string[] };
const num = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const pct = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const has = (value: number | null | undefined): value is number => value != null && Number.isFinite(value);
const metric = (label: string, value?: number | null, percent = false) =>
  has(value) ? `${label} ${(percent ? pct : num).format(value)}` : "";
const environment = { up: "前一日上涨", down: "前一日下跌", flat: "前一日持平" } as const;

export function FactorEvaluationDimensions({ report, feasibility }: {
  report?: Report | null;
  feasibility?: Feasibility | null;
}) {
  const [filter, setFilter] = useState<EvidenceFilter>("all");
  const [expanded, setExpanded] = useState<string>();
  const coverage = report?.coverage;
  const horizons = report?.horizon_comparison ?? [];
  const independence = report?.independence;
  const conditions = report?.market_conditions ?? [];
  const segments = report?.market_segments ?? [];
  const qValues = horizons.filter((point) => has(point.rank_ic_q_value));
  const single = report?.mode === "time_series";
  const rows: Dimension[] = [
    {
      title: "计算正确性", state: "待验证",
      detail: "当前报告未关联匹配该因子定义的单元测试和黄金数据集核验记录。",
    },
    {
      title: "数据质量", state: has(coverage?.coverage_rate) ? has(coverage?.abnormal_rate) ? "有结果" : "部分有结果" : "无数据",
      values: [metric("覆盖率", coverage?.coverage_rate, true), metric("缺失率", coverage?.missing_rate, true), metric("非有限值率", coverage?.abnormal_rate, true)],
      detail: coverage ? `按 ${coverage.expected_count} 个对象交易日统计，迟到及无可知时间的观测单独记录。` : "缺少可核对的对象交易日和因子值。",
    },
    {
      title: "因子预测力", state: has(report?.rank_ic) ? "有结果" : "无数据",
      values: [metric(single ? "Pearson" : "IC", report?.ic), metric(single ? "Spearman" : "Rank IC", report?.rank_ic)],
      detail: single ? "以单对象的远期收益计算时序相关。" : "使用可知因子值和已成熟的远期收益计算截面相关。",
    },
    {
      title: "因子稳定性", state: single ? "不适用" : has(report?.rank_icir) ? "有结果" : has(report?.ic_positive_ratio) || has(report?.rank_ic_positive_ratio) || report?.rank_ic_interval ? "部分有结果" : "无数据",
      values: [metric("未年化 Rank ICIR", report?.rank_icir), metric("IC 正值比例", report?.ic_positive_ratio, true),
        metric("Rank IC 正值比例", report?.rank_ic_positive_ratio, true),
        report?.rank_ic_interval ? `Rank IC 95% 区间 [${report.rank_ic_interval.map((v) => num.format(v)).join(", ")}]` : ""],
      detail: single ? "截面稳定性需要同日多个对象。" : "ICIR 使用逐截面均值与离散程度，正值比例按有效截面统计。",
    },
    {
      title: "收益结构", state: single ? "不适用" : report?.group_returns?.length ? "有结果"
        : has(report?.long_short_return) || has(report?.monotonicity) ? "部分有结果" : "无数据",
      values: [metric("平均高低组差", report?.long_short_return, true), metric("分组单调性", report?.monotonicity)],
      detail: "分组超额收益以同日有效样本等权收益为基准。",
    },
    {
      title: "有效周期", state: horizons.some((point) => has(point.long_short_return)) ? "有结果" : horizons.some((point) => has(point.rank_ic)) ? "部分有结果" : "无数据",
      values: horizons.filter((point) => has(point.rank_ic) || has(point.long_short_return)).map((point) => `${point.horizon} 日`),
      detail: report?.comparison_sample === "per_horizon"
        ? "各周期使用各自已成熟的收益样本。"
        : "各周期使用远期收益均已成熟的共同样本。",
    },
    {
      title: "独立性", state: has(independence?.rank_correlation) ? "部分有结果" : "待验证",
      values: [metric("参考因子 Rank 相关", independence?.rank_correlation), metric("单参考残差方差占比", independence?.residual_variance_share, true)],
      detail: independence?.cross_section_count
        ? `参考定义 ${independence.reference_definition}，覆盖 ${independence.cross_section_count} 个截面。多因子和完整风险模型仍待验证。`
        : "需要可对齐的参考因子及风险暴露样本。",
    },
    {
      title: "增量贡献", state: "待验证",
      detail: "需要同一留出样本上的基线模型、加入因子的模型及配对消融结果。",
    },
    {
      title: "经济价值", state: has(report?.economics?.top_bucket_target_turnover) ? "部分有结果" : "待验证",
      values: [metric("最高组目标单边换手", report?.economics?.top_bucket_target_turnover, true), metric("相邻截面", report?.economics?.turnover_transition_count)],
      detail: "目标等权换手按相邻交易截面计算。成本后收益需要成交、费率与滑点证据。",
    },
    {
      title: "市场适用性", state: conditions.length || segments.length ? "部分有结果" : "待验证",
      values: [
        ...conditions.map((item) => `${environment[item.condition]} Rank IC ${num.format(item.rank_ic)}（${item.cross_section_count} 个截面）`),
        ...segments.map((item) => `${item.axis === "industry" ? `申万 ${item.group}` : item.group === "large" ? "大市值组" : "小市值组"} Rank IC ${num.format(item.rank_ic)}（${item.cross_section_count} 个截面）`),
      ],
      detail: conditions.length || segments.length
        ? `环境采用${conditions[0]?.benchmark ?? "基准"}前一交易日涨跌，行业采用历史申万一级分类，市值采用前一交易日样本中位数。仅展示样本可计算的分层。`
        : "需要历史基准行情、行业分类或市值暴露及足够的分层样本。",
    },
    {
      title: "实现可行性", state: has(feasibility?.elapsed_seconds) || has(feasibility?.standard_source_count) ? "部分有结果" : "待验证",
      values: [metric("耗时（秒）", feasibility?.elapsed_seconds), metric("标准数据依赖数", feasibility?.standard_source_count)],
      detail: "耗时为本次读取和计算用时。数据授权费用仍待核验。",
    },
    {
      title: "抗过拟合", state: report?.holdout_start || qValues.length ? "部分有结果" : "待验证",
      values: [
        report?.holdout_start ? `留出起点 ${report.holdout_start}` : "",
        ...qValues.map((point) => metric(`${point.horizon} 日校正 q 值`, point.rank_ic_q_value)),
      ],
      detail: qValues.length ? "按本次比较周期族做 BY 校正。跨因子的检验族与独立测试仍需登记。"
        : "需要足够的有效截面以校正期限族，并用预先登记的独立样本复核。",
    },
  ];
  const available = rows.filter(({ state }) => state === "有结果" || state === "部分有结果");
  const missing = rows.filter(({ state }) => state === "待验证" || state === "无数据");
  const visible = filter === "all" ? rows : filter === "available" ? available : missing;
  const partial = available.filter((row) => row.state === "部分有结果").length;
  const segmentsByState = [
    { label: "有结果", count: available.length - partial, color: "bg-primary" },
    { label: "部分有结果", count: partial, color: "bg-chart-2" },
    { label: "待补证据", count: missing.length, color: "bg-muted-foreground/50" },
    { label: "不适用", count: rows.length - available.length - missing.length, color: "bg-muted" },
  ];
  return <Card className="min-w-0">
    <WorkspaceBoardHeader title="十二维评价" meta="证据覆盖情况"
      actions={<WorkspaceBoardChoices label="证据状态筛选" value={filter} onChange={setFilter}
        options={[
          { value: "all", label: `全部 ${rows.length}` },
          { value: "available", label: `已有证据 ${available.length}` },
          { value: "missing", label: `待补证据 ${missing.length}` },
        ]} />} />
    <CardContent className="grid min-w-0 gap-3">
      <figure aria-label="证据覆盖分布" className="grid gap-2">
        <div aria-hidden="true" className="flex h-2 overflow-hidden rounded-full">
          {segmentsByState.map(({ color, count, label }) =>
            <span key={label} className={color} style={{ width: `${100 * count / rows.length}%` }} />)}
        </div>
        <figcaption className="flex flex-wrap gap-x-5 gap-y-1 text-xs tabular-nums text-muted-foreground">
          {segmentsByState.filter(({ count }) => count).map(({ color, count, label }) =>
            <span key={label} className="inline-flex items-center gap-2"><span className={`size-2 rounded-sm ${color}`} />{label} {count}</span>)}
        </figcaption>
      </figure>
      {visible.length ? <ul aria-label="评价维度" className="min-w-0 divide-y border-t">
        {visible.map(({ title, state, detail, values }) => {
          const metrics = values?.filter(Boolean) ?? [];
          const open = expanded === title;
          return <li key={title} className="min-w-0">
            <Button type="button" variant="ghost" aria-expanded={open} aria-label={title}
              onClick={() => setExpanded(open ? undefined : title)}
              className="grid h-auto w-full grid-cols-[1fr_auto_auto] gap-x-3 gap-y-1 whitespace-normal px-2 py-2 text-left sm:grid-cols-[8rem_minmax(0,1fr)_auto_auto]">
              <span>{title}</span>
              <span className="min-w-0 truncate text-sm font-normal tabular-nums text-muted-foreground max-sm:col-span-full max-sm:row-start-2">
                {metrics.slice(0, 2).join(" · ")}{metrics.length > 2 && ` 等 ${metrics.length} 项`}
              </span>
              <StatusPill tone={state === "有结果" ? "ok" : state === "部分有结果" ? "degraded" : "neutral"}>{state}</StatusPill>
              <ChevronDown aria-hidden className={open ? "rotate-180" : undefined} />
            </Button>
            {open && <div className="grid min-w-0 gap-2 rounded-md bg-muted/40 p-3 text-sm [overflow-wrap:anywhere]">
              {metrics.length > 0 && <ul className="grid gap-2 tabular-nums sm:grid-cols-2 lg:grid-cols-3">
                {metrics.map((item, index) => <li key={index}>{item}</li>)}
              </ul>}
              <p className="leading-6 text-muted-foreground">{detail}</p>
            </div>}
          </li>;
        })}
      </ul> : <EmptyState title="当前筛选下暂无评价项" />}
    </CardContent>
  </Card>;
}
