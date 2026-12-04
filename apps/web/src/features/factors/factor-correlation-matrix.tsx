"use client";

import { useRef, useState } from "react";

import { WorkspaceBoardHeader } from "@/components/layout/workspace-board-layout";
import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { factorHeatColor } from "./factor-presentation";

type Report = OpenApiSchemas["FactorCorrelationRead"];
type Cell = OpenApiSchemas["FactorCorrelationCellRead"];
const coefficient = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3, minimumFractionDigits: 2 });
const count = new Intl.NumberFormat("zh-CN");
const messages: Record<Cell["status"], string> = {
  available: "可比较",
  no_overlap: "没有共同有效观测",
  insufficient: "共同样本不足",
  constant: "有效样本中至少一个因子取值恒定",
};
const format = (value: number | null) => value == null ? "—" : coefficient.format(value);

export function FactorCorrelationMatrix({ report }: { report: Report }) {
  const [selection, setSelection] = useState<readonly [number, number] | null>(null);
  const details = useRef<HTMLDivElement>(null);
  const columns = report.columns ?? [];
  const matrix = report.matrix ?? [];
  const clusters = report.clusters ?? [];
  const related = matrix.flatMap((cells, left) => cells.flatMap((cell, right) =>
    left < right && cell.correlation != null && Math.abs(cell.correlation) >= report.threshold
      ? [{ left, right, cell, strength: Math.abs(cell.correlation) }] : [],
  )).toSorted((a, b) => b.strength - a.strength);
  const position = selection ?? (related.length ? [related[0].left, related[0].right] : [0, 1]);
  const [left, right] = position;
  const active = matrix[left]?.[right];
  const method = report.method === "pearson" ? "Pearson" : "Spearman";
  const crossSection = report.mode === "cross_section";
  const title = (index: number) => {
    const column = columns[index];
    const window = column?.window?.replace(/^(\d+)d$/, "$1 日");
    return [`${index + 1} · ${column?.name ?? ""}`, window, column?.value_transform].filter(Boolean).join(" · ");
  };
  const choose = (i: number, j: number) => setSelection([Math.min(i, j), Math.max(i, j)]);
  if (!matrix.length) return <EmptyState title={report.state === "unsupported" ? "当前对象不支持比较" : "暂无可用样本"}>{report.message}</EmptyState>;
  return <div className="grid min-w-0 gap-4">
    <Card density="flush" className="min-w-0 overflow-hidden">
      <WorkspaceBoardHeader title="因子相关性矩阵" meta={method}
        description={crossSection ? "先计算日截面系数，再对有效交易日等权平均。每个截面至少 3 个共同对象，且至少有 3 个有效截面。"
          : "按交易日对齐同一对象的因子值，至少需要 3 个共同观测。"} />
      <CardContent className="grid gap-3 px-3 py-3 sm:px-4">
        <div className="flex flex-wrap gap-x-4 gap-y-2 text-xs text-muted-foreground">
          {[{ value: -1, label: "负相关" }, { value: 0, label: "接近零" }, { value: 1, label: "正相关" }].map(({ value, label }) => (
            <span key={label} className="inline-flex items-center gap-1.5">
              <span className="size-3 rounded-sm border border-border bg-muted" style={{ backgroundColor: factorHeatColor(value) }} aria-hidden="true" />
              {label}
            </span>
          ))}
          <span>— 样本不足或不可计算</span>
        </div>
        <Table aria-label="因子相关性矩阵" scrollLabel="横向滚动查看完整相关性矩阵"
          className="w-full border-separate border-spacing-x-1 border-spacing-y-1">
          <TableHeader>
            <TableRow>
              <TableHead scope="col" className="sticky left-0 z-10 min-w-28 bg-card px-2 py-2">因子</TableHead>
              {columns.map((column, i) => <TableHead key={column.definition_id ?? column.factor_id} scope="col"
                className="min-w-20 px-1 py-2 text-center">{title(i)}</TableHead>)}
            </TableRow>
          </TableHeader>
          <TableBody>
            {matrix.map((cells, i) => <TableRow key={i} className="hover:bg-transparent">
              <TableHead scope="row" className="sticky left-0 z-10 bg-card px-2 py-1">{title(i)}</TableHead>
              {cells.map((cell, j) => {
                const selected = Math.min(i, j) === left && Math.max(i, j) === right;
                return <TableCell key={j} className="p-0">
                  <Button type="button" variant="ghost" size="sm" onClick={() => choose(i, j)}
                    aria-pressed={selected}
                    aria-label={`${title(i)}与${title(j)}，${cell.correlation == null ? messages[cell.status] : `相关系数 ${format(cell.correlation)}`}`}
                    className="h-11 w-full min-w-20 border border-transparent text-sm tabular-nums aria-pressed:border-primary"
                    style={{ backgroundColor: factorHeatColor(cell.correlation) }}>
                    {format(cell.correlation)}
                  </Button>
                </TableCell>;
              })}
            </TableRow>)}
          </TableBody>
        </Table>
        {active ? <div ref={details} tabIndex={-1}
          className="flex flex-wrap items-baseline gap-x-4 gap-y-1 rounded-md bg-muted px-3 py-2 text-sm" aria-live="polite">
          <strong>{title(left)} × {title(right)}</strong>
          <span>{active.correlation == null ? messages[active.status] : `${method} ${format(active.correlation)}`}</span>
          <span className="text-muted-foreground">共同观测 {count.format(active.common_count)} · 计入统计 {count.format(active.used_count)}
            {crossSection ? ` · 有效截面 ${count.format(active.section_count)}` : ""}</span>
        </div> : null}
        {columns.some((column) => column.status !== "available") ? <ul className="grid gap-1 text-xs text-muted-foreground">
          {columns.filter((column) => column.status !== "available").map((column) =>
            <li key={column.definition_id ?? column.factor_id}>{column.name} · {column.message ?? "暂无有效观测"}</li>,
          )}
        </ul> : null}
      </CardContent>
    </Card>
    <Card className="min-w-0">
      <WorkspaceBoardHeader title="冗余复核" description={`按绝对相关系数 ${format(report.threshold)} 筛选。每个复核组内的所有因子对都达到阈值。`} />
      <CardContent className="grid gap-4">
        {clusters.length ? <ul className="grid gap-2 sm:grid-cols-2">
          {clusters.map((cluster, index) => <li key={cluster.members.join("-")} className="grid gap-1 rounded-md bg-muted px-3 py-2">
            <span className="text-sm font-semibold">复核组 {index + 1} · 最低绝对相关 {format(cluster.minimum_absolute_correlation)}</span>
            <span className="text-sm text-muted-foreground">{cluster.members.map(title).join("、")}</span>
          </li>)}
        </ul> : null}
        {related.length ? <WorkspaceBoardTable label="高相关因子对" rows={related}
          rowKey={(row) => `${row.left}:${row.right}`} pageSize={10} showPagination
          columns={[
            { id: "pair", label: "因子对", render: (row) => <Button type="button" variant="link" size="sm"
              className="h-auto whitespace-normal p-0 text-left" onClick={() => {
                choose(row.left, row.right);
                details.current?.focus();
              }}>
              {title(row.left)} × {title(row.right)}
            </Button> },
            { id: "value", label: "相关系数", numeric: true, render: (row) => format(row.cell.correlation) },
            { id: "samples", label: "共同观测", numeric: true, render: (row) => count.format(row.cell.common_count) },
            ...(crossSection ? [{ id: "sections", label: "有效截面", numeric: true,
              render: (row: (typeof related)[number]) => count.format(row.cell.section_count) }] : []),
          ]} />
          : <EmptyState title={report.state === "available" ? "当前阈值下暂无高相关组合" : "暂无可复核的因子对"}>
            {report.message}
          </EmptyState>}
        <p className="text-xs text-muted-foreground">高相关组合可通过残差化、正则化或样本外消融继续检验各因子的增量贡献。</p>
      </CardContent>
    </Card>
  </div>;
}
