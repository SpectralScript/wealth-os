"use client";

import { useState } from "react";

import { WorkspaceBoardHeader } from "@/components/layout/workspace-board-layout";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { SelectField } from "@/components/ui/select-field";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { factorHeatColor } from "./factor-presentation";

type Comparison = OpenApiSchemas["FactorParameterComparisonRead"];
type Metric = "rank_ic" | "rank_icir";
const decimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3, minimumFractionDigits: 2 });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const format = (value?: number | null) => value == null ? "—" : decimal.format(value);
const rate = (value?: number | null) => value == null ? "—" : percent.format(value);
const unavailable = {
  unsupported: "缺少计算口径", no_variation: "截面不足或数值恒定",
  no_data: "缺少有效数据", no_labels: "缺少标准远期收益",
};

export function FactorParameterMatrix({ comparison, activeHorizon }: {
  comparison: Comparison; activeHorizon: number;
}) {
  const { horizons, variants, common_samples: samples } = comparison;
  const crossSection = comparison.mode === "cross_section";
  const rankLabel = crossSection ? "Rank IC" : "Spearman 秩相关";
  const [metric, setMetric] = useState<Metric>("rank_ic");
  const [chosen, setChosen] = useState<{ definition: string; horizon: number }>();
  const selected = variants.find((row) => row.definition_id === chosen?.definition)
    ?? variants.find((row) => row.definition_id === comparison.selected_definition) ?? variants[0];
  const horizon = chosen && horizons.includes(chosen.horizon) ? chosen.horizon
    : horizons.includes(activeHorizon) ? activeHorizon : horizons[0];
  const point = selected?.metrics?.find((item) => item.horizon === horizon);
  const extent = metric === "rank_ic" ? 1 : Math.max(
    1, ...variants.flatMap((row) => row.metrics?.map((value) => Math.abs(value.rank_icir ?? 0)) ?? []),
  );
  const title = metric === "rank_ic" ? rankLabel : "Rank ICIR";
  const compared = variants.length;
  return <Card className="min-w-0">
    <WorkspaceBoardHeader title="多参数评估" headingLevel={3}
      description={`${comparison.sample_start ? `自 ${comparison.sample_start} 起比较。 ` : ""}同一预测周期内，可比较的参数共用有效观测与成熟收益的交集。`}
      meta={compared < comparison.registered_count ? `${compared} / ${comparison.registered_count} 个注册设置` : `${compared} 个注册设置`} />
    <CardContent className="grid gap-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        {crossSection ? <SelectField className="w-48" label="矩阵指标" value={metric}
          options={{ rank_ic: rankLabel, rank_icir: "Rank ICIR（未年化）" }}
          onChange={(value) => setMetric(value as Metric)} /> : <p className="text-sm font-medium">{rankLabel}</p>}
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          {[{ value: -extent, label: "负值" }, { value: 0, label: "接近零" }, { value: extent, label: "正值" }].map(({ value, label }) => (
            <span key={label} className="inline-flex items-center gap-1">
              <span className="size-3 rounded-sm border border-border bg-muted" aria-hidden="true"
                style={{ backgroundColor: factorHeatColor(value, extent) }} />{label}
            </span>
          ))}
          <span>— 暂无可比较结果</span>
        </div>
      </div>
      <Table aria-label="参数与预测周期矩阵" scrollLabel="横向滚动查看不同预测周期"
        className="border-separate border-spacing-0">
        <TableHeader>
          <TableRow>
            <TableHead scope="col" className="sticky left-0 z-10 min-w-32 bg-muted">因子参数</TableHead>
            <TableHead scope="col" className="min-w-24" numeric>覆盖率</TableHead>
            {horizons.map((period) => <TableHead key={period} scope="col" className="min-w-24 px-2 text-center">
              预测 {period} 日
              <span className="block text-xs font-normal text-muted-foreground">
                {samples.find((sample) => sample.horizon === period)?.paired_count ?? 0} 对
              </span>
            </TableHead>)}
          </TableRow>
        </TableHeader>
        <TableBody>
          {variants.map((row) => <TableRow key={row.definition_id}>
            <TableHead scope="row" className="sticky left-0 z-10 bg-card px-3">
              {row.label}{row.definition_id === comparison.selected_definition
                ? <span className="ml-2 text-xs font-normal text-primary">当前</span> : null}
              {row.status !== "available" ? <span className="block text-xs font-normal text-muted-foreground">
                {unavailable[row.status]}
              </span> : null}
            </TableHead>
            <TableCell numeric>{rate(row.coverage_rate)}</TableCell>
            {horizons.map((period) => {
              const value = row.metrics?.find((item) => item.horizon === period)?.[metric];
              const active = selected?.definition_id === row.definition_id && horizon === period;
              return <TableCell key={period} className="p-1">
                <Button type="button" variant="ghost" className="h-10 w-full border border-transparent aria-pressed:border-primary"
                  style={{ backgroundColor: factorHeatColor(value, extent) }} aria-pressed={active}
                  aria-label={`${row.label}，预测 ${period} 日，${title} ${format(value)}`}
                  onClick={() => setChosen({ definition: row.definition_id, horizon: period })}>{format(value)}</Button>
              </TableCell>;
            })}
          </TableRow>)}
        </TableBody>
      </Table>
      {selected ? <div className="flex flex-wrap items-baseline gap-x-4 gap-y-2 rounded-md bg-muted p-3 text-sm" aria-live="polite">
        <strong>{selected.label} · 预测 {horizon} 日</strong>
        <span>{rankLabel} {format(point?.rank_ic)}</span>
        {crossSection ? <>
          <span>Rank ICIR {format(point?.rank_icir)}</span>
          <span>Rank IC 正值比例 {rate(point?.rank_ic_positive_ratio)}</span>
          {point?.rank_ic_interval ? <span>Rank IC 95% 区间 [{point.rank_ic_interval.map(format).join("，")}]</span> : null}
          <span>有效截面 {point?.ic_section_count ?? 0}</span>
        </> : null}
        <span>有效配对 {point?.paired_count ?? 0}</span>
        <span>参数覆盖率 {rate(selected.coverage_rate)}</span>
        {!point?.paired_count ? <span className="text-muted-foreground">{selected.message ?? "共同成熟样本不足。"}</span> : null}
      </div> : null}
    </CardContent>
  </Card>;
}
