import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { ChartDateRange } from "./chart-date-range";
import { windowStats } from "./chart-window";
import { formatHistoryValue, historyUnits, type MetricPlotSeries } from "./metric-series";

export function MetricWindowSummary({ plots, dates }: { plots: readonly MetricPlotSeries[]; dates: ChartDateRange }) {
  if (!plots.length) return <p className="text-sm text-muted-foreground">请在图例中选择要查看的序列。</p>;
  return (
    <div className="grid min-w-0 gap-2 py-2">
      <Table density="compact" scrollLabel="区间统计明细" aria-label="可见区间的有效观测">
        <TableHeader>
          <TableRow>
            <TableHead className="sticky left-0 z-[1] bg-muted">序列</TableHead>
            {["末值", "首值", "最高值", "最低值", "有效点数"].map((label) => (
              <TableHead key={label} numeric>{label}</TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {plots.map((plot) => {
            const { first, last, high, low, count } = windowStats(plot.points, dates);
            return (
              <TableRow key={plot.id}>
                <TableHead scope="row" className="sticky left-0 z-[1] max-w-36 border-r bg-card py-2 text-foreground [overflow-wrap:anywhere]">
                  {plot.name}
                  <span className="block text-xs font-normal text-muted-foreground">
                    {plot.unit === "amount" ? "元" : plot.unit === "number" ? plot.unitLabel ?? historyUnits.number : historyUnits[plot.unit]}
                  </span>
                </TableHead>
                {[last, first, high, low].map((item, index) => (
                  <TableCell key={index} numeric className={index === 0 ? "font-semibold" : undefined}>
                    {formatHistoryValue(item?.[1], plot.unit)}
                    <span className="block text-xs font-normal text-muted-foreground">{item?.[0]}</span>
                  </TableCell>
                ))}
                <TableCell numeric>{count}</TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
      <p className="text-xs text-muted-foreground">按各序列在可见区间内的有效观测统计，缺失值不计入。首末值日期可能不同。</p>
    </div>
  );
}
