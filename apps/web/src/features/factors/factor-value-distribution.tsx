"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import { useMemo } from "react";

import { WorkspaceBoardHighlights } from "@/components/layout/workspace-board-layout";
import { Button } from "@/components/ui/button";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { cn } from "@/lib/utils";

const exactCount = new Intl.NumberFormat("zh-CN");
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const concise = new Intl.NumberFormat("zh-CN", { maximumSignificantDigits: 6 });
const scientific = new Intl.NumberFormat("zh-CN", { notation: "scientific", maximumSignificantDigits: 6 });

export function isFiniteFactorValue(value?: number | null): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

export function formatFactorValue(value?: number | null) {
  if (!isFiniteFactorValue(value)) return "—";
  return (Math.abs(value) >= 1e6 || (value !== 0 && Math.abs(value) < 1e-4) ? scientific : concise).format(value);
}

type Observation = { value?: number | null };
type Bin = { id: string; lower: number; upper: number; inclusive: boolean; count: number };

export function useFactorValueDistribution(rows: readonly Observation[], enabled: boolean) {
  return useMemo(() => {
    if (!enabled) return null;
    const values: number[] = [];
    for (const { value } of rows) if (isFiniteFactorValue(value)) values.push(value);
    values.sort((a, b) => a - b);
    const valid = values.length;
    if (!valid) return null;
    const minimum = values[0];
    const maximum = values[valid - 1];
    const scale = Math.max(Math.abs(minimum), Math.abs(maximum), Number.MIN_VALUE);
    const interpolate = (from: number, to: number, fraction: number) =>
      Math.max(from, Math.min(to, (from / scale * (1 - fraction) + to / scale * fraction) * scale));
    const quantile = (p: number) => {
      const rank = (valid - 1) * p;
      const start = Math.floor(rank);
      return Number.isInteger(rank) ? values[start] : interpolate(values[start], values[start + 1], rank - start);
    };

    const bins: Bin[] = [];
    let start = 0;
    let lower = minimum;
    const steps = minimum === maximum ? 1 : Math.min(12, valid);
    for (let step = 1; step <= steps; step += 1) {
      const inclusive = step === steps;
      const upper = inclusive ? maximum : interpolate(minimum, maximum, step / steps);
      if (!inclusive && (upper <= lower || upper >= maximum)) continue;
      let end = start;
      while (end < valid && (inclusive || values[end] < upper)) end += 1;
      bins.push({ id: `${lower}:${upper}:${inclusive}`, lower, upper, inclusive, count: end - start });
      start = end;
      lower = upper;
    }
    return { bins, valid, total: rows.length, minimum, maximum, median: quantile(0.5), first: quantile(0.25), third: quantile(0.75) };
  }, [enabled, rows]);
}

export function factorValueInBin(value: Observation["value"], bin: Bin) {
  return isFiniteFactorValue(value) && value >= bin.lower && (value < bin.upper || (bin.inclusive && value <= bin.upper));
}

function binLabel({ lower, upper, inclusive }: Bin) {
  if (lower === upper) return formatFactorValue(lower);
  const low = formatFactorValue(lower);
  const high = formatFactorValue(upper);
  return `[${low === high ? String(lower) : low}, ${low === high ? String(upper) : high}${inclusive ? "]" : ")"}`;
}

export function FactorValueDistribution({ distribution, selected, onSelect, onInspect }: {
  distribution: NonNullable<ReturnType<typeof useFactorValueDistribution>>;
  selected?: Bin;
  onSelect: (id: string | null) => void;
  onInspect: () => void;
}) {
  const { bins, valid, total, minimum, maximum, median, first, third } = distribution;
  const peak = Math.max(...bins.map((bin) => bin.count));
  const scale = peak < 5 ? peak : Math.ceil(peak / 5) * 5;
  const middle = formatFactorValue(minimum / 2 + maximum / 2);
  const lower = formatFactorValue(minimum);
  const upper = formatFactorValue(maximum);
  return <ContentLayout layout="grid" spacing="compact">
    <WorkspaceBoardHighlights className="rounded-md sm:grid-cols-4" items={[
      { label: "有效观测", value: exactCount.format(valid), detail: `共 ${exactCount.format(total)} 条` },
      { label: "无可用值", value: exactCount.format(total - valid) },
      { label: "中位数", value: formatFactorValue(median) },
      { label: "中间 50%", value: <span className="text-sm">{formatFactorValue(first)} 至 {formatFactorValue(third)}</span>, detail: "第 25 至第 75 百分位" },
    ]} />
    <figure className="grid min-w-0 gap-2" aria-label="因子值频数直方图">
      <div className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-2 text-xs tabular-nums text-muted-foreground">
        <span className="col-span-2 font-medium">观测数</span>
        <div aria-hidden="true" className="flex flex-col justify-between text-right">
          <span>{exactCount.format(scale)}</span><span>0</span>
        </div>
        <div className="relative grid h-32 min-w-0 items-end gap-px border-y border-border sm:h-40 sm:gap-1"
          style={{ gridTemplateColumns: `repeat(${bins.length}, minmax(0, 1fr))` }}>
          <span aria-hidden="true" className="pointer-events-none absolute inset-x-0 top-1/2 border-t border-border/70" />
          {bins.map((bin) => {
            const active = bin.id === selected?.id;
            const label = `${binLabel(bin)} · ${exactCount.format(bin.count)} 条观测 · ${percent.format(bin.count / valid)}`;
            return <Button key={bin.id} type="button" variant="ghost" size="sm" disabled={!bin.count}
              aria-label={label} aria-pressed={active} title={label} onClick={() => onSelect(active ? null : bin.id)}
              className="relative h-full min-w-0 items-end rounded-sm p-0 hover:bg-accent focus-visible:z-10 aria-pressed:bg-primary/10">
              <span aria-hidden="true" className={cn("block w-full rounded-t-sm", active ? "bg-primary" : "bg-primary/50")}
                style={{ height: `${bin.count / scale * 100}%` }} />
            </Button>;
          })}
        </div>
        <div aria-hidden="true" className="col-start-2 grid grid-cols-3 gap-1 pt-1">
          <span>{lower}</span>
          {middle !== lower && middle !== upper ? <span className="col-start-2 text-center">{middle}</span> : null}
          {upper !== lower ? <span className="col-start-3 text-right">{upper}</span> : null}
        </div>
      </div>
      <figcaption className="text-xs text-muted-foreground">{minimum === maximum ? "当前有效观测取值相同。" : "按因子值等宽分组，末组包含最大值。"}选择区间可查看对应明细。</figcaption>
    </figure>
    <FieldGroup layout="toolbar">
      <SelectField label="筛选数值区间" className="sm:w-64" value={selected?.id ?? "all"}
        options={[{ value: "all", label: "全部观测" }, ...bins.filter(({ count }) => count > 0)
          .map((bin) => ({ value: bin.id, label: `${binLabel(bin)} · ${exactCount.format(bin.count)} 条` }))]}
        onChange={(value) => onSelect(value === "all" ? null : value)} />
      {selected ? <div className="flex flex-wrap gap-2 self-end">
        <Button type="button" size="sm" variant="secondary" onClick={onInspect}>查看筛选明细</Button>
        <Button type="button" size="sm" variant="outline" onClick={() => onSelect(null)}>清除区间筛选</Button>
      </div> : null}
      <p role="status" className="self-end py-2 text-xs text-muted-foreground">
        {selected ? `明细显示 ${exactCount.format(selected.count)} 条，占有效观测的 ${percent.format(selected.count / valid)}。`
          : `明细显示全部 ${exactCount.format(total)} 条观测。`}
      </p>
    </FieldGroup>
  </ContentLayout>;
}
