"use client";

import { WorkspaceGroup } from "@/components/layout/page-layout";
import dynamic from "next/dynamic";
import { useMemo, useState } from "react";

import { WorkspaceBoardHeader, WorkspaceBoardHighlights } from "@/components/layout/workspace-board-layout";
import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { SelectField } from "@/components/ui/select-field";

import type { FactorDiagnosticResult } from "@/types/program-run";

import { formatGroupReturn, groupLabel } from "./factor-group-format";

const GroupPlot = dynamic(() => import("./factor-group-plot").then((module) => module.FactorGroupPlot), {
  ssr: false,
  loading: () => <LoadingState>正在绘制分组毛收益</LoadingState>,
});

export function FactorGroupReturnsPanel({ result }: { result: FactorDiagnosticResult }) {
  const [date, setDate] = useState("all");
  const { horizon, direction, groups } = result.input.parameters;
  const { summary, group_series: groupSeries, ic_series: icSeries, excluded_sections: excluded } = result;
  const groupIds = useMemo(() => Array.from({ length: groups }, (_, index) => String(index + 1)), [groups]);
  const byDate = useMemo(() => new Map(groupSeries.map((point) => [point.cross_section, point])), [groupSeries]);
  const dates = useMemo(() => [...new Set([
    ...byDate.keys(),
    ...icSeries.map((point) => point.cross_section),
    ...Object.keys(excluded),
  ])].sort(), [byDate, icSeries, excluded]);
  const visibleDates = useMemo(() => date === "all" ? dates : [date], [date, dates]);
  const rows = useMemo(() => visibleDates.map((day) => ({
    date: day,
    returns: byDate.get(day) ?? null,
    reason: excluded[day],
  })), [byDate, excluded, visibleDates]);
  const hasBars = rows.some((row) => row.returns !== null);

  return (
    <WorkspaceGroup aria-label="因子分组毛收益">
      <Card density="flush" className="overflow-hidden border-primary/25">
        <WorkspaceBoardHeader title="因子分组毛收益" headingLevel={3} meta="固定评估"
          description={`${horizon} 个交易日复权收益 · ${direction === 1 ? "正向" : "反向"}因子 · ${groups} 组`} />
        <WorkspaceBoardHighlights className="sm:grid-cols-4" items={[
          { label: "平均多空毛收益", value: formatGroupReturn(summary.long_short_return) },
          { label: "完整分组截面", value: summary.group_section_count },
          { label: "分组单调性", value: summary.monotonicity ?? "—" },
          { label: "单调性截面", value: summary.monotonicity_section_count },
        ]} />
        <CardContent className="grid gap-2 px-3 py-3 text-sm">
        {summary.group_section_count === 0 || summary.monotonicity === null ? (
          <ul className="flex flex-col gap-1 text-sm text-muted-foreground">
            {summary.group_section_count === 0 ? <li>库未报告完整分组截面，平均多空毛收益留空。</li> : null}
            {summary.monotonicity === null ? <li>库未返回可用单调性。该指标需至少两个非空组，且组收益有差异。</li> : null}
          </ul>
        ) : null}
        <p className="text-sm text-muted-foreground">
          按因子方向分组，组内等权。多空毛收益为高分组减低分组，费用与滑点未计入。
        </p>
        </CardContent>
      </Card>
      <Card variant="flat" density="compact">
        <WorkspaceBoardHeader title="分组收益走势" headingLevel={3}
          description="图表与明细共用日期筛选，摘要汇总整次固定评估。"
          actions={<SelectField label="分组截面日期" className="min-w-40" value={date} onChange={setDate} disabled={!dates.length}
            options={[{ value: "all", label: "全部已报告截面" }, ...dates.toReversed().map((day) => ({ value: day, label: day }))]} />} />
        <CardContent>
          {hasBars ? <figure aria-label="逐截面分组毛收益" className="min-w-0">
            <GroupPlot rows={rows} groupIds={groupIds} />
            <figcaption className="text-xs text-muted-foreground">横轴为样本日，柱高为该组远期毛收益百分比。</figcaption>
          </figure> : <EmptyState title="当前切片没有完整分组收益">
            {rows.length ? "可在明细中查看库报告的排除原因或缺失状态。" : "该报告没有可展示的日期。"}
          </EmptyState>}
        </CardContent>
      </Card>
      {rows.length ? <Card variant="flat" density="flush" className="overflow-hidden">
        <WorkspaceBoardHeader title="分组毛收益明细" headingLevel={3} />
        <WorkspaceBoardTable label="分组毛收益明细" rows={rows} rowKey={(row) => row.date} pageSize={15}
          showPagination resetKey={date} columns={[
            { id: "date", label: "日期", render: (row) => row.date },
            ...groupIds.map((group) => ({ id: `group-${group}`, label: groupLabel(group, String(groups)), numeric: true,
              render: (row: typeof rows[number]) => formatGroupReturn(row.returns?.returns_by_group[group]) })),
            { id: "spread", label: "多空毛收益", numeric: true, render: (row) => formatGroupReturn(row.returns?.long_short_return) },
            { id: "state", label: "截面状态", render: (row) => row.reason ?? (row.returns ? "完整" : "库未报告完整分组收益") },
          ]} />
      </Card> : null}
    </WorkspaceGroup>
  );
}
