"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import Link from "next/link";
import { useId, useMemo, useRef, useState } from "react";

import { WorkspaceSplit } from "@/components/layout/page-layout";
import { WorkspaceBoardHeader, WorkspaceBoardHighlights } from "@/components/layout/workspace-board-layout";
import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { FactorHeatmapCell, FactorHeatmapLegend, useFactorHeatmapNavigation } from "./factor-heatmap";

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
  const [direction, setDirection] = useState("all");
  const [minimum, setMinimum] = useState(report.threshold);
  const details = useRef<HTMLDivElement>(null);
  const pairTitle = useId();
  const columns = report.columns ?? [];
  const matrix = report.matrix ?? [];
  const clusters = report.clusters ?? [];
  const pairs = useMemo(() => (report.matrix ?? []).flatMap((cells, left) => cells.flatMap((cell, right) =>
    left < right && cell.correlation != null
      ? [{ left, right, cell, correlation: cell.correlation, strength: Math.abs(cell.correlation) }] : [],
  )).toSorted((a, b) => b.strength - a.strength), [report.matrix]);
  const related = pairs.filter((pair) => pair.strength >= minimum && (
    direction === "all" || (direction === "positive" ? pair.correlation > 0 : pair.correlation < 0)
  ));
  const position = selection ?? (pairs.length ? [pairs[0].left, pairs[0].right] : [0, Math.min(1, columns.length - 1)]);
  const [left, right] = position;
  const active = matrix[left]?.[right];
  const navigation = useFactorHeatmapNavigation(left, right, columns.length, columns.length);
  const method = report.method === "pearson" ? "Pearson" : "Spearman";
  const crossSection = report.mode === "cross_section";
  const title = (index: number) => {
    const column = columns[index];
    const window = column?.window?.replace(/^(\d+)d$/, "$1 日");
    return [`${index + 1} · ${column?.name ?? ""}`, window, column?.value_transform].filter(Boolean).join(" · ");
  };
  const choose = (i: number, j: number) => setSelection([i, j]);
  const pairOptions = columns.map((_, index) => ({ value: String(index), label: title(index) }));
  if (!matrix.length) return <EmptyState title={report.state === "unsupported" ? "当前对象不支持比较" : "暂无可用样本"}>{report.message}</EmptyState>;
  return <ContentLayout layout="grid">
    <WorkspaceSplit columns="right" className="gap-3">
    <Card density="flush" className="min-w-0 overflow-hidden">
      <WorkspaceBoardHeader title="因子相关性矩阵" meta={method}
        description={crossSection ? "先计算日截面系数，再对有效交易日等权平均。每个截面至少 3 个共同对象，且至少有 3 个有效截面。"
          : "按交易日对齐同一对象的因子值，至少需要 3 个共同观测。"} />
      <CardContent className="grid gap-3 px-3 py-3 sm:px-4">
        <FactorHeatmapLegend />
        <Table aria-label="因子相关性矩阵" scrollLabel="横向滚动查看完整相关性矩阵"
          className="w-full border-separate border-spacing-x-1 border-spacing-y-1">
          <TableHeader>
            <TableRow>
              <TableHead scope="col" className="sticky left-0 z-20 min-w-28 bg-card px-2 py-2">因子</TableHead>
              {columns.map((column, i) => <TableHead key={column.definition_id ?? column.factor_id} scope="col" aria-label={title(i)} title={title(i)}
                aria-current={i === right ? "true" : undefined}
                className="min-w-20 px-1 py-2 text-center aria-[current=true]:bg-accent aria-[current=true]:text-primary">{i + 1}</TableHead>)}
            </TableRow>
          </TableHeader>
          <TableBody>
            {matrix.map((cells, i) => <TableRow key={i} className="hover:bg-transparent">
              <TableHead scope="row" aria-current={i === left ? "true" : undefined}
                className="sticky left-0 z-20 bg-card px-2 py-1 aria-[current=true]:bg-accent aria-[current=true]:text-primary">{title(i)}</TableHead>
              {cells.map((cell, j) => <TableCell key={j} className="p-0">
                <FactorHeatmapCell row={i} column={j} value={cell.correlation} text={format(cell.correlation)}
                  selected={i === left && j === right} navigation={navigation} onSelect={() => choose(i, j)}
                  label={`${title(i)}与${title(j)}，${cell.correlation == null ? messages[cell.status] : `相关系数 ${format(cell.correlation)}`}`} />
              </TableCell>)}
            </TableRow>)}
          </TableBody>
        </Table>
        {columns.some((column) => column.status !== "available") ? <ul className="grid gap-1 text-xs text-muted-foreground">
          {columns.filter((column) => column.status !== "available").map((column) =>
            <li key={column.definition_id ?? column.factor_id}>{column.name} · {column.message ?? "暂无有效观测"}</li>,
          )}
        </ul> : null}
      </CardContent>
    </Card>
    {active ? <Card ref={details} tabIndex={-1} density="flush" className="overflow-hidden" role="region"
      aria-labelledby={pairTitle}>
      <div aria-live="polite">
      <WorkspaceBoardHeader title="所选因子对" id={pairTitle} description={`${title(left)} × ${title(right)}`} />
      <WorkspaceBoardHighlights className="sm:grid-cols-2" items={[
        { label: `${method} 相关系数`, value: format(active.correlation), detail: messages[active.status] },
        { label: "共同观测", value: count.format(active.common_count) },
        { label: "计入统计", value: count.format(active.used_count) },
        ...(crossSection ? [{ label: "有效截面", value: count.format(active.section_count) }] : []),
      ]} />
      </div>
      <CardContent className="px-3 py-3 sm:px-4">
        <FieldGroup className="grid min-w-0 gap-2 sm:grid-cols-2 xl:grid-cols-1 2xl:grid-cols-2">
          <SelectField label="第一个因子" className="min-w-0" options={pairOptions} value={String(left)}
            onChange={(value) => choose(Number(value), right)} />
          <SelectField label="第二个因子" className="min-w-0" options={pairOptions} value={String(right)}
            onChange={(value) => choose(left, Number(value))} />
        </FieldGroup>
      </CardContent>
      <CardContent className="flex flex-wrap gap-x-3 gap-y-1 px-3 py-2 sm:px-4">
        {[...new Set([left, right])].map((index) => {
          const definition = columns[index]?.definition_id ?? columns[index]?.factor_id;
          return definition ? <Button key={index} asChild size="sm" variant="outline" className="h-auto min-h-9 whitespace-normal text-left">
            <Link href={`/quant/factors/${encodeURIComponent(definition)}`}>查看 {columns[index].name}</Link>
          </Button> : null;
        })}
      </CardContent>
    </Card> : null}
    </WorkspaceSplit>
    <Card className="min-w-0">
      <WorkspaceBoardHeader title="冗余复核" description={`已发布复核组使用绝对相关系数 ${format(report.threshold)}。下方筛选作用于因子对列表。`} />
      <CardContent layout="grid">
        <FieldGroup layout="toolbar">
          <SelectField label="最低绝对相关" className="sm:w-40" value={String(minimum)}
            options={[...new Set([0, 0.5, 0.7, 0.8, 0.9, report.threshold])].sort((a, b) => a - b)
              .map((value) => ({ value: String(value), label: format(value) }))}
            onChange={(value) => setMinimum(Number(value))} />
          <SelectField label="相关方向" className="sm:w-40" value={direction}
            options={{ all: "全部方向", positive: "正相关", negative: "负相关" }}
            onChange={setDirection} />
        </FieldGroup>
        {clusters.length ? <ul className="grid gap-2 sm:grid-cols-2">
          {clusters.map((cluster, index) => <li key={cluster.members.join("-")} className="grid gap-1 rounded-md bg-muted px-3 py-2">
            <span className="text-sm font-semibold">复核组 {index + 1} · 最低绝对相关 {format(cluster.minimum_absolute_correlation)}</span>
            <span className="text-sm text-muted-foreground">{cluster.members.map(title).join("、")}</span>
          </li>)}
        </ul> : null}
        {related.length ? <WorkspaceBoardTable label="匹配的因子对" rows={related}
          summary={`匹配 ${count.format(related.length)} 对，共 ${count.format(pairs.length)} 对可估计`}
          resetKey={`${minimum}:${direction}`}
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
          : <EmptyState title={report.state === "available" ? "没有符合筛选条件的因子对" : "暂无可复核的因子对"}>
            {report.message}
          </EmptyState>}
        <p className="text-xs text-muted-foreground">高相关组合可通过残差化、正则化或样本外消融继续检验各因子的增量贡献。</p>
      </CardContent>
    </Card>
  </ContentLayout>;
}
