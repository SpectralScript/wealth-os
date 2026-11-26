"use client";

import dynamic from "next/dynamic";
import { useId, useMemo, useState } from "react";

import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Fact } from "@/features/program-runs/run-presenters";
import type { FactorDiagnosticResult } from "@/types/program-run";

import { formatGroupReturn, groupLabel } from "./factor-group-format";

const GroupPlot = dynamic(() => import("./factor-group-plot").then((module) => module.FactorGroupPlot), {
  ssr: false,
  loading: () => <LoadingState>正在绘制分组毛收益</LoadingState>,
});

export function FactorGroupReturnsPanel({ result }: { result: FactorDiagnosticResult }) {
  const controlId = useId();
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
    <section aria-label="因子分组毛收益" className="flex min-w-0 flex-col gap-4 border-t pt-4">
      <header className="flex flex-col gap-1">
        <h3 className="font-semibold">因子分组毛收益</h3>
        <p className="text-sm text-muted-foreground">
          {horizon} 个交易日复权收益 · {direction === 1 ? "正向" : "反向"}因子 · {groups} 组
        </p>
      </header>
      <div className="flex flex-col gap-3">
        <h4 className="text-sm font-medium">本次运行摘要</h4>
        <dl className="grid min-w-0 grid-cols-2 gap-3 sm:grid-cols-4">
          <Fact label="平均多空毛收益">{formatGroupReturn(summary.long_short_return)}</Fact>
          <Fact label="完整分组截面">{summary.group_section_count}</Fact>
          <Fact label="分组单调性">{summary.monotonicity ?? "—"}</Fact>
          <Fact label="单调性截面">{summary.monotonicity_section_count}</Fact>
        </dl>
        {summary.group_section_count === 0 || summary.monotonicity === null ? (
          <ul className="flex flex-col gap-1 text-sm text-muted-foreground">
            {summary.group_section_count === 0 ? <li>库未报告完整分组截面，平均多空毛收益留空。</li> : null}
            {summary.monotonicity === null ? <li>库未返回可用单调性。该指标需至少两个非空组，且组收益有差异。</li> : null}
          </ul>
        ) : null}
        <p className="text-sm text-muted-foreground">
          按本次因子方向分组，组内收益等权。多空毛收益为高分组减低分组，平均值按完整分组截面等权。分组单调性等权平均可用截面的组号与组收益秩相关。
        </p>
        <p className="text-sm text-muted-foreground">
          费用与滑点未计入。这里展示因子分组的前瞻毛收益；组合净值由策略回测提供。
        </p>
      </div>
      <FieldGroup className="max-w-xs">
        <Field>
          <FieldLabel htmlFor={controlId}>分组截面日期</FieldLabel>
          <Select value={date} onValueChange={setDate} disabled={!dates.length}>
            <SelectTrigger id={controlId}><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>
              <SelectItem value="all">全部已报告截面</SelectItem>
              {dates.map((day) => <SelectItem key={day} value={day}>{day}</SelectItem>)}
            </SelectGroup></SelectContent>
          </Select>
        </Field>
      </FieldGroup>

      <figure aria-label="逐截面分组毛收益" className="min-w-0">
        <figcaption className="text-xs text-muted-foreground">
          横轴为样本日，柱高为该组的毛收益百分比。图表与明细共用日期筛选，摘要对应整次运行。
        </figcaption>
        {hasBars ? <GroupPlot rows={rows} groupIds={groupIds} /> : (
          <EmptyState title="当前切片没有完整分组收益">
            {rows.length ? "可在明细中查看库报告的排除原因或缺失状态。" : "该制品没有报告可展示的日期。"}
          </EmptyState>
        )}
      </figure>
      {rows.length ? (
        <Table aria-label="分组毛收益明细">
          <TableHeader><TableRow>
            <TableHead>日期</TableHead>
            {groupIds.map((group) => <TableHead key={group}>{groupLabel(group, String(groups))}</TableHead>)}
            <TableHead>多空毛收益</TableHead><TableHead>截面状态</TableHead>
          </TableRow></TableHeader>
          <TableBody>{rows.map(({ date: day, returns, reason }) => (
            <TableRow key={day}>
              <TableCell className="whitespace-nowrap">{day}</TableCell>
              {groupIds.map((group) => (
                <TableCell key={group} className="whitespace-nowrap tabular-nums">
                  {formatGroupReturn(returns?.returns_by_group[group])}
                </TableCell>
              ))}
              <TableCell className="whitespace-nowrap tabular-nums">{formatGroupReturn(returns?.long_short_return)}</TableCell>
              <TableCell className="min-w-28">{reason ?? (returns ? "完整" : "库未报告完整分组收益")}</TableCell>
            </TableRow>
          ))}</TableBody>
        </Table>
      ) : null}
      <p className="text-xs text-muted-foreground">
        明细覆盖制品中已报告的分组、IC 和排除日期。收益百分比最多显示六位有效数字。
      </p>
    </section>
  );
}
