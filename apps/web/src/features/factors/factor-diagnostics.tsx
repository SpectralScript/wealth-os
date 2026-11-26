"use client";

import dynamic from "next/dynamic";
import { useId, useMemo, useState } from "react";

import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Fact } from "@/features/program-runs/run-presenters";
import { type FactorDiagnosticResult, type FactorICPoint, type SavedResult, factorResultContract } from "@/types/program-run";

import { FactorGroupReturnsPanel } from "./factor-group-returns-panel";

const ICPlot = dynamic(() => import("./factor-ic-plot").then((module) => module.FactorICPlot), {
  ssr: false,
  loading: () => <LoadingState>正在绘制逐截面 IC</LoadingState>,
});

export function FactorDiagnostics({ saved }: { saved: SavedResult }) {
  if (saved.contract !== factorResultContract) return null;
  // 结果端点已校验冻结身份、单一周期及截面范围。
  const result = saved.result as FactorDiagnosticResult;
  return (
    <Tabs key={String(saved.reference.artifact_hash)} defaultValue="predictive">
      <TabsList aria-label="固定因子结果">
        <TabsTrigger value="predictive">预测有效性</TabsTrigger>
        <TabsTrigger value="groups">分组毛收益</TabsTrigger>
      </TabsList>
      <TabsContent value="predictive"><DiagnosticView result={result} /></TabsContent>
      <TabsContent value="groups"><FactorGroupReturnsPanel result={result} /></TabsContent>
    </Tabs>
  );
}

function DiagnosticView({ result }: { result: FactorDiagnosticResult }) {
  const [date, setDate] = useState("all");
  const controlId = useId();
  const { horizon, direction } = result.input.parameters;
  const { summary, ic_series: series, excluded_sections: excluded } = result;
  const dates = useMemo(() => [
    ...series.map((point) => point.cross_section),
    ...Object.keys(excluded),
  ].sort(), [series, excluded]);
  const byDate = useMemo(() => new Map(series.map((point) => [point.cross_section, point])), [series]);
  const visibleDates = useMemo(() => date === "all" ? dates : [date], [date, dates]);
  const visiblePoints = useMemo(() => visibleDates.flatMap((day) => {
    const point = byDate.get(day);
    return point ? [point] : [];
  }), [byDate, visibleDates]);
  const icirReason = summary.icir === null ? missingICIR(series, "ic", "IC") : undefined;
  const rankICIRReason = summary.rank_icir === null ? missingICIR(series, "rank_ic", "Rank IC") : undefined;
  return (
    <section className="flex min-w-0 flex-col gap-4 border-t pt-4" aria-label="预测有效性">
      <header className="flex flex-col gap-1">
        <h3 className="font-semibold">预测有效性</h3>
        <p className="text-sm text-muted-foreground">{horizon} 个交易日复权收益 · {direction === 1 ? "正向" : "反向"}因子</p>
      </header>
      <div className="flex flex-col gap-3">
        <h4 className="text-sm font-medium">本次运行摘要</h4>
        <dl className="grid min-w-0 grid-cols-2 gap-3 sm:grid-cols-4">
          <Fact label="IC">{summary.ic ?? "—"}</Fact>
          <Fact label="Rank IC">{summary.rank_ic ?? "—"}</Fact>
          <Fact label="ICIR">{summary.icir ?? "—"}</Fact>
          <Fact label="Rank ICIR">{summary.rank_icir ?? "—"}</Fact>
        </dl>
        <p className="text-sm text-muted-foreground">配对 {summary.paired_count} · 有效 IC 截面 {summary.ic_section_count} · 计入 IC 的配对 {summary.ic_observation_count}</p>
        {icirReason || rankICIRReason ? (
          <ul className="flex flex-col gap-1 text-sm text-muted-foreground">
            {icirReason ? <li>ICIR 未定义。{icirReason}</li> : null}
            {rankICIRReason ? <li>Rank ICIR 未定义。{rankICIRReason}</li> : null}
          </ul>
        ) : null}
        <p className="text-xs text-muted-foreground">
          IC 与 Rank IC 分别是截面 Pearson 与 Spearman 相关系数的等权均值，均为无量纲。ICIR 与 Rank ICIR 采用对应截面序列的均值和总体标准差，按库的原始非年化口径显示。
        </p>
      </div>

      <FieldGroup className="max-w-xs">
        <Field>
          <FieldLabel htmlFor={controlId}>截面日期</FieldLabel>
          <Select value={date} onValueChange={setDate} disabled={!dates.length}>
            <SelectTrigger id={controlId}><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>
              <SelectItem value="all">全部已报告截面</SelectItem>
              {dates.map((day) => <SelectItem key={day} value={day}>{day}</SelectItem>)}
            </SelectGroup></SelectContent>
          </Select>
        </Field>
      </FieldGroup>
      <figure aria-label="逐截面 IC 与 Rank IC" className="min-w-0">
        <figcaption className="text-xs text-muted-foreground">
          横轴按制品中报告的日期顺序等距排列。每个点对应一个有效截面。日期筛选适用于点图与明细，摘要对应整次运行。
        </figcaption>
        {visiblePoints.length ? <ICPlot dates={visibleDates} points={visiblePoints} /> : (
          <EmptyState title="当前切片没有可绘制的 IC">
            {visibleDates.length ? "明细保留库报告的排除原因。" : "该结果没有逐截面记录。"}
          </EmptyState>
        )}
      </figure>
      {visibleDates.length ? (
        <Table aria-label="IC 截面明细">
          <TableHeader><TableRow>
            <TableHead>日期</TableHead><TableHead>IC</TableHead><TableHead>Rank IC</TableHead>
            <TableHead>配对</TableHead><TableHead>截面状态</TableHead>
          </TableRow></TableHeader>
          <TableBody>{visibleDates.map((day) => {
            const point = byDate.get(day);
            return <TableRow key={day}>
              <TableCell className="whitespace-nowrap">{day}</TableCell>
              <TableCell className="tabular-nums">{point?.ic ?? "—"}</TableCell>
              <TableCell className="tabular-nums">{point?.rank_ic ?? "—"}</TableCell>
              <TableCell className="tabular-nums">{point?.observation_count ?? "—"}</TableCell>
              <TableCell className="min-w-24">{excluded[day] ?? "有效"}</TableCell>
            </TableRow>;
          })}</TableBody>
        </Table>
      ) : null}
      <p className="text-xs text-muted-foreground">明细保留 WealthQuant 在该制品中报告的有效截面和排除原因。其余日期的逐日状态未由当前制品提供。</p>
    </section>
  );
}

function missingICIR(points: FactorICPoint[], metric: "ic" | "rank_ic", label: string) {
  const first = points[0];
  if (first && points.every((point) => point[metric] === first[metric])) {
    return points.length === 1
      ? `公共结果只有一个有效 ${label} 截面，标准差为零。`
      : `公共结果的 ${label} 截面值相同，标准差为零。`;
  }
  return "库返回空值，当前制品未提供逐指标原因。";
}
