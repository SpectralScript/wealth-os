"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import dynamic from "next/dynamic";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { useCallback, useMemo, useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { WorkspaceSplit } from "@/components/layout/page-layout";
import { WorkspaceBoardHeader, WorkspaceBoardHighlights } from "@/components/layout/workspace-board-layout";
import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { StatusPill } from "@/components/ui/status-pill";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { factorCorrelationExtent } from "./factor-presentation";

const ICPlot = dynamic(() => import("./factor-ic-plot").then((module) => module.FactorICPlot), {
  ssr: false, loading: () => <LoadingState>正在绘制截面 IC</LoadingState>,
});

type Point = OpenApiSchemas["FactorResearchICRead"];
type Coverage = OpenApiSchemas["FactorResearchCoveragePointRead"];
const noCoverage: Coverage[] = [];
const noExclusions: Readonly<Record<string, string>> = {};
const numeric = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const count = new Intl.NumberFormat("zh-CN");
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const format = (value: number | null | undefined) => value == null ? "—" : numeric.format(value);

export function FactorICExplorer({ points, coverage = noCoverage, excluded = noExclusions, selection }: {
  points: Point[];
  coverage?: Coverage[];
  excluded?: Readonly<Record<string, string>>;
  selection?: { date: string; onChange: (date: string) => void };
}) {
  const [localDate, setLocalDate] = useState("all");
  const [scale, setScale] = useState("sample");
  const date = selection?.date ?? localDate;
  const setDate = selection?.onChange ?? setLocalDate;
  const { rows, dates, byDate, sampleExtent } = useMemo(() => {
    const stats = new Map(points.map((point) => [point.cross_section, point]));
    const counts = new Map(coverage.map((entry) => [entry.date, entry]));
    const dates = [...new Set([...stats.keys(), ...counts.keys(), ...Object.keys(excluded)])].sort();
    let magnitude = 0;
    const rows = dates.toReversed().map((day) => {
      const point = stats.get(day);
      const sample = counts.get(day);
      magnitude = Math.max(magnitude, Math.abs(point?.ic ?? 0), Math.abs(point?.rank_ic ?? 0));
      return {
        day, point, sample,
        status: excluded[day] ?? (point ? "有效" : sample?.mature_count === 0 ? "暂无成熟配对" : "暂无有效 IC"),
      };
    });
    return { rows, dates, byDate: new Map(rows.map((row) => [row.day, row])), sampleExtent: factorCorrelationExtent(magnitude) };
  }, [points, coverage, excluded]);
  const selectDate = useCallback((day: string) => {
    if (day === "all" || byDate.has(day)) setDate(day);
  }, [byDate, setDate]);
  const selected = byDate.get(date);
  const focused = selected ?? rows.find((row) => row.point) ?? rows[0];
  if (!focused) return <EmptyState title="暂无逐日截面">当前报告未提供逐日 IC 或覆盖记录。</EmptyState>;

  const { point, sample, status } = focused;
  const hasCoverage = coverage.length > 0;
  const previous = dates[dates.indexOf(focused.day) - 1];
  const next = dates[dates.indexOf(focused.day) + 1];
  const extent = scale === "full" ? 1 : sampleExtent;
  return <ContentLayout layout="grid" spacing="compact">
    <WorkspaceSplit columns="right" className="gap-3">
      <Card variant="flat" density="compact">
        <WorkspaceBoardHeader title="IC 截面走势" headingLevel={3} />
        <CardContent layout="grid" spacing="compact">
          <FieldGroup layout="toolbar" className="max-sm:grid max-sm:grid-cols-2">
            <SelectField label="截面日期" className="min-w-0 sm:w-44" value={selected ? date : "all"} onChange={selectDate}
              options={[{ value: "all", label: "全部已报告截面" }, ...rows.map(({ day }) => ({ value: day, label: day }))]} />
            {points.length ? <SelectField label="相关系数刻度" className="min-w-0 sm:w-40" value={scale} onChange={setScale}
              options={{ sample: "随报告调整", full: "固定 −1 至 +1" }} /> : null}
          </FieldGroup>
          {points.length ? <figure aria-label="逐日 IC 与 Rank IC" className="min-w-0">
            <ICPlot trend dates={dates} points={points} activeDate={selected?.day} extent={extent} onInspect={selectDate} />
            <figcaption className="text-xs text-muted-foreground">
              两图共用刻度 −{format(extent)} 至 +{format(extent)}。点击图表可查看当日明细，断点表示当日没有有效值。
            </figcaption>
          </figure> : <EmptyState title="暂无可绘制的 IC">明细保留原报告中的覆盖和排除状态。</EmptyState>}
        </CardContent>
      </Card>
      <Card variant="inset" density="flush" className="overflow-hidden">
        <WorkspaceBoardHeader title={selected ? "所选截面" : point ? "最近有效截面" : "最近截面"} headingLevel={3} meta={focused.day} />
        <WorkspaceBoardHighlights className="[&>div:last-child:nth-child(odd)]:col-span-2" items={[
          { label: "当日 IC", value: format(point?.ic) },
          { label: "当日 Rank IC", value: format(point?.rank_ic) },
          { label: "计入 IC 配对", value: point ? count.format(point.observation_count) : "—" },
          ...(hasCoverage ? [
            { label: "成熟配对", value: sample ? count.format(sample.mature_count) : "—" },
            { label: "有效因子覆盖", value: sample?.expected_count ? percent.format(sample.valid_count / sample.expected_count) : "—",
              detail: sample ? `${count.format(sample.valid_count)} / ${count.format(sample.expected_count)} 个对象` : undefined },
          ] : []),
        ]} />
        <CardContent className="grid gap-2 px-3 py-2 sm:px-4">
          <p aria-live="polite"><StatusPill tone={status === "有效" ? "ok" : "neutral"}>{status}</StatusPill></p>
          <InlineGroup role="group" aria-label="逐日浏览截面" align="stretch">
            <Button type="button" variant="outline" size="sm" disabled={!previous} onClick={() => selectDate(previous)}>
              <ChevronLeft aria-hidden="true" />前一截面
            </Button>
            <Button type="button" variant="outline" size="sm" disabled={!next} onClick={() => selectDate(next)}>
              后一截面<ChevronRight aria-hidden="true" />
            </Button>
          </InlineGroup>
        </CardContent>
      </Card>
    </WorkspaceSplit>
    <Card variant="flat" density="flush" className="overflow-hidden">
      <WorkspaceBoardHeader title="IC 截面明细" headingLevel={3} />
      <WorkspaceBoardTable label="IC 截面明细" rows={selected ? [selected] : rows} rowKey={(row) => row.day} pageSize={15}
        showPagination={!selected && rows.length > 15} resetKey={selected?.day} columns={[
          { id: "date", label: "日期", render: (row) => row.day },
          { id: "ic", label: "IC", numeric: true, render: (row) => format(row.point?.ic) },
          { id: "rank", label: "Rank IC", numeric: true, render: (row) => format(row.point?.rank_ic) },
          { id: "pairs", label: "计入 IC 配对", numeric: true, render: (row) => row.point ? count.format(row.point.observation_count) : "—" },
          ...(hasCoverage ? [{ id: "mature", label: "成熟配对", numeric: true, render: (row: typeof focused) =>
            row.sample ? count.format(row.sample.mature_count) : "—" }] : []),
          { id: "status", label: "截面状态", render: (row) => row.status },
        ]} />
    </Card>
  </ContentLayout>;
}
