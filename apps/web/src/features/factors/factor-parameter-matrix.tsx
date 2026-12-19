"use client";

import { InlineGroup } from "@/components/layout/inline-group";
import { useState } from "react";

import { WorkspaceBoardHeader, WorkspaceBoardHighlights } from "@/components/layout/workspace-board-layout";
import { Card, CardContent } from "@/components/ui/card";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { FactorHeatmapCell, FactorHeatmapLegend, useFactorHeatmapNavigation } from "./factor-heatmap";
import { factorCorrelationExtent } from "./factor-presentation";

type Comparison = OpenApiSchemas["FactorParameterComparisonRead"];
type Metric = "rank_ic" | "rank_icir";
const decimal = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 3, minimumFractionDigits: 2 });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const count = new Intl.NumberFormat("zh-CN");
const format = (value?: number | null) => value == null ? "—" : decimal.format(value);
const rate = (value?: number | null) => value == null ? "—" : percent.format(value);
const unavailable: Partial<Record<Comparison["variants"][number]["status"], string>> = {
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
  const magnitude = Math.max(0, ...variants.flatMap((row) => row.metrics?.map((value) => Math.abs(value[metric] ?? 0)) ?? []));
  const extent = metric === "rank_ic" ? factorCorrelationExtent(magnitude) : Math.max(1, Math.ceil(magnitude));
  const title = metric === "rank_ic" ? rankLabel : "Rank ICIR";
  const compared = variants.length;
  const navigation = useFactorHeatmapNavigation(selected ? variants.indexOf(selected) : 0, horizons.indexOf(horizon), variants.length, horizons.length);
  return <Card className="min-w-0">
    <WorkspaceBoardHeader title="多参数评估" headingLevel={3}
      description={`${comparison.sample_start ? `自 ${comparison.sample_start} 起比较。 ` : ""}同一预测周期内，可比较的参数共用有效观测与成熟收益的交集。`}
      meta={compared < comparison.registered_count ? `${compared} / ${comparison.registered_count} 个注册设置` : `${compared} 个注册设置`} />
    <CardContent layout="grid" spacing="compact">
      <InlineGroup align="end" justify="between" spacing="default">
        {crossSection ? <SelectField className="w-48" label="矩阵指标" value={metric}
          options={{ rank_ic: rankLabel, rank_icir: "Rank ICIR（未年化）" }}
          onChange={(value) => setMetric(value as Metric)} /> : <p className="text-sm font-medium">{rankLabel}</p>}
        <FactorHeatmapLegend extent={extent} />
      </InlineGroup>
      <Table aria-label="参数与预测周期矩阵" scrollLabel="横向滚动查看不同预测周期"
        className="border-separate border-spacing-0">
        <TableHeader>
          <TableRow>
            <TableHead scope="col" className="sticky left-0 z-10 min-w-32 bg-muted">因子参数</TableHead>
            <TableHead scope="col" className="min-w-24" numeric>覆盖率</TableHead>
            {horizons.map((period) => <TableHead key={period} scope="col" aria-current={period === horizon ? "true" : undefined}
              className="min-w-24 px-2 py-2 text-center aria-[current=true]:bg-accent aria-[current=true]:text-primary">
              预测 {period} 日
              <span className="block text-xs font-normal text-muted-foreground">
                {pairCount(samples.find((sample) => sample.horizon === period)?.paired_count)} 对
              </span>
            </TableHead>)}
          </TableRow>
        </TableHeader>
        <TableBody>
          {variants.map((row, rowIndex) => <TableRow key={row.definition_id}>
            <TableHead scope="row" aria-current={row === selected ? "true" : undefined}
              className="sticky left-0 z-20 bg-card px-3 aria-[current=true]:bg-accent aria-[current=true]:text-primary">
              {row.label}{row.definition_id === comparison.selected_definition
                ? <span className="ml-2 text-xs font-normal text-primary">当前</span> : null}
              {row.status !== "available" ? <span className="block text-xs font-normal text-muted-foreground">
                {unavailable[row.status]}
              </span> : null}
            </TableHead>
            <TableCell numeric>{rate(row.coverage_rate)}</TableCell>
            {horizons.map((period, columnIndex) => {
              const value = row.metrics?.find((item) => item.horizon === period)?.[metric];
              const active = selected?.definition_id === row.definition_id && horizon === period;
              return <TableCell key={period} className="p-1">
                <FactorHeatmapCell row={rowIndex} column={columnIndex} value={value} extent={extent} text={format(value)}
                  selected={active} navigation={navigation} label={`${row.label}，预测 ${period} 日，${title} ${format(value)}`}
                  onSelect={() => setChosen({ definition: row.definition_id, horizon: period })} />
              </TableCell>;
            })}
          </TableRow>)}
        </TableBody>
      </Table>
      {selected && horizon != null ? <Card variant="inset" density="flush" className="overflow-hidden" aria-live="polite">
        <WorkspaceBoardHeader title="所选参数与周期" headingLevel={3} meta={`${selected.label} · 预测 ${horizon} 日`}
          description={point?.paired_count ? undefined : selected.message ?? unavailable[selected.status]
            ?? "当前参数和周期没有可用评估。"} />
        <WorkspaceBoardHighlights className="sm:grid-cols-3" items={[
          { label: rankLabel, value: format(point?.rank_ic), detail: point?.rank_ic_interval
            ? `95% 区间 ${point.rank_ic_interval.map(format).join(" 至 ")}` : undefined },
          ...(crossSection ? [
            { label: "Rank ICIR", value: format(point?.rank_icir), detail: "未年化" },
            { label: "Rank IC 正值比例", value: rate(point?.rank_ic_positive_ratio) },
          ] : []),
          { label: "有效配对", value: pairCount(point?.paired_count) },
          { label: "参数覆盖率", value: rate(selected.coverage_rate) },
          ...(crossSection ? [{ label: "有效截面", value: pairCount(point?.ic_section_count) }] : []),
        ]} />
        {variants.length > 1 || horizons.length > 1 ? <CardContent className="px-3 py-3 sm:px-4">
          <FieldGroup layout="toolbar" className="max-sm:grid max-sm:grid-cols-2">
            {variants.length > 1 ? <SelectField label="查看参数" className="min-w-0 sm:w-44" value={selected.definition_id}
              options={variants.map(({ definition_id, label }) => ({ value: definition_id, label }))}
              onChange={(definition) => setChosen({ definition, horizon })} /> : null}
            {horizons.length > 1 ? <SelectField label="查看预测周期" className="min-w-0 sm:w-40" value={String(horizon)}
              options={horizons.map((period) => ({ value: String(period), label: `${period} 日` }))}
              onChange={(value) => setChosen({ definition: selected.definition_id, horizon: Number(value) })} /> : null}
          </FieldGroup>
        </CardContent> : null}
      </Card> : null}
    </CardContent>
  </Card>;
}

const pairCount = (value?: number | null) => value == null ? "—" : count.format(value);
