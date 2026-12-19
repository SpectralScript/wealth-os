import { ChevronLeft, ChevronRight } from "lucide-react";

import { Button } from "@/components/ui/button";
import { DatePicker } from "@/components/ui/date-picker";
import { FactGrid } from "@/components/ui/fact-grid";
import { useIsMobile } from "@/hooks/use-mobile";
import { Table, TableBody, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import type { ChartDateRange } from "./chart-date-range";
import { formatHistoryValue, historyUnits, type MetricPlotSeries } from "./metric-series";

export function comparisonDays(plots: readonly MetricPlotSeries[], range: ChartDateRange) {
  const days = new Set<string>();
  for (const plot of plots) {
    for (const [day] of plot.points) if (day >= range.start && day <= range.end) days.add(day);
  }
  return [...days].sort();
}

export function compareReadings(plot: MetricPlotSeries, start: string, end: string) {
  const values = new Map(plot.points);
  const first = values.get(start);
  const last = values.get(end);
  const delta = first != null && last != null && Number.isFinite(first) && Number.isFinite(last) ? last - first : null;
  const unit = plot.unit === "percent" ? "points" : plot.unit;
  const difference = delta == null ? "—" : (delta > 0 ? "+" : "") + formatHistoryValue(delta, unit)
    + (unit === "points" ? " 个百分点" : "");
  return { first: formatHistoryValue(first, plot.unit), last: formatHistoryValue(last, plot.unit), difference };
}

export function MetricComparison({ days, plots, pair, change }: {
  days: string[];
  plots: readonly MetricPlotSeries[];
  pair: ChartDateRange;
  change: (pair: ChartDateRange) => void;
}) {
  const mobile = useIsMobile();
  const rows = plots.map(plot => {
    const unit = plot.unit === "amount" ? "元" : plot.unitLabel ?? historyUnits[plot.unit];
    const title = <>
      <span className="mr-1.5 inline-block size-2 rounded-full" style={{ backgroundColor: `hsl(var(${plot.color}))` }} />
      {plot.name} {!plot.name.endsWith(unit) && <span className="text-xs text-muted-foreground">{unit}</span>}
    </>;
    return { id: plot.id, title, ...compareReadings(plot, pair.start, pair.end) };
  });
  const dateControl = (start: boolean) => {
    const label = start ? "起点" : "终点";
    const value = start ? pair.start : pair.end;
    const min = start ? days[0] : pair.start;
    const max = start ? pair.end : days[days.length - 1];
    const set = (day: string) => {
      if (day && day >= min && day <= max) change(start ? { ...pair, start: day } : { ...pair, end: day });
    };
    const next = days.findIndex(day => day > value);
    const index = next < 0 ? days.length : next;
    const previous = days[index - (days[index - 1] === value ? 2 : 1)];
    return <div className="flex min-w-0 items-center gap-1">
      <span className="mr-1 flex items-center gap-1.5 text-xs font-medium">
        <span aria-hidden className="h-4 border-l-2 border-dashed" style={{ borderColor: start ? "hsl(var(--primary))" : "hsl(var(--chart-3))" }} />
        {label}
      </span>
      <Button size="icon" type="button" variant="ghost" className="size-8" aria-label={label + "前一日"}
        disabled={!previous || previous < min} onClick={() => set(previous)}><ChevronLeft aria-hidden /></Button>
      <DatePicker aria-label={"对照" + label} value={value} minDate={min} maxDate={max}
        className="h-8 w-auto px-2 text-xs tabular-nums" onChange={set} />
      <Button size="icon" type="button" variant="ghost" className="size-8" aria-label={label + "后一日"}
        disabled={next < 0 || days[next] > max} onClick={() => set(days[next])}><ChevronRight aria-hidden /></Button>
    </div>;
  };
  return <div className="grid min-w-0 gap-2 rounded-md bg-muted/35 p-2">
    <div className="flex flex-wrap gap-x-4 gap-y-1">
      {dateControl(true)}{dateControl(false)}
    </div>
    {mobile ? rows.map(({ id, title, first, last, difference }) =>
      <div key={id} className="grid gap-1 border-t pt-2 text-sm">
        <div className="flex flex-wrap items-center justify-between gap-1">
          <span className="min-w-0 break-words">{title}</span>
          <strong className="tabular-nums"><span className="mr-1 text-xs font-normal text-muted-foreground">差值</span>{difference}</strong>
        </div>
        <FactGrid columns={2} className="grid-cols-2" facts={[{ label: "起点", value: first }, { label: "终点", value: last }]} />
      </div>
    ) : <Table density="compact" aria-label="两日指标对照" scrollLabel="横向查看两日指标">
      <TableColumns columns={["序列", { label: "起点", numeric: true }, { label: "终点", numeric: true }, { label: "差值", numeric: true }]} />
      <TableBody>{rows.map(({ id, title, first, last, difference }) =>
        <TableRow key={id}>
          <TableCell className="min-w-28 max-w-48 break-words">{title}</TableCell>
          <TableCell numeric>{first}</TableCell><TableCell numeric>{last}</TableCell>
          <TableCell numeric className="font-semibold">{difference}</TableCell>
        </TableRow>
      )}</TableBody>
    </Table>}
    <p className="text-xs leading-5 text-muted-foreground">差值为终点减起点，百分比变化以百分点表示。缺失日期不补值，差值不代表区间收益率。</p>
  </div>;
}
