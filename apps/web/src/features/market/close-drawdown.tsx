import { Button } from "@/components/ui/button";
import { formatMarketPercent } from "./market-monitor-client";
import type { WealthMarketChartRow } from "./wealth-market-chart-data";

// 行情按交易时间升序。每个谷底只与此前已经出现的最高收盘比较。
export function closeDrawdown(rows: readonly WealthMarketChartRow[]) {
  let peak = -1;
  let start = -1;
  let trough = -1;
  let recovered = -1;
  let depth = 0;
  let count = 0;
  const path = rows.map(({ close }, index) => {
    if (close == null || !Number.isFinite(close) || close <= 0) return null;
    count++;
    if (peak < 0 || close >= rows[peak].close!) peak = index;
    const level = close / rows[peak].close! - 1;
    if (level < depth) {
      start = peak;
      trough = index;
      depth = level;
      recovered = -1;
    } else if (start >= 0 && recovered < 0 && close >= rows[start].close!) {
      recovered = index;
    }
    return level;
  });
  return { count, path, start, trough, depth, recovered };
}

export function CloseDrawdown({ rows, onSelect }: {
  rows: readonly WealthMarketChartRow[];
  onSelect: (date: string) => void;
}) {
  const { count, path, start, trough, depth, recovered } = closeDrawdown(rows);
  if (count < 2) return null;
  const x = (index: number) => 2 + index * 296 / (path.length - 1);
  const y = (value: number) => 4 + (depth ? value / depth * 46 : 0);
  const line = path.map((value, index) => value == null ? ""
    : `${path[index - 1] == null ? "M" : "L"}${x(index)},${y(value)}`).join(" ");
  return <section aria-label="收盘回撤路径" className="grid min-w-0 gap-2 rounded-md bg-muted/40 p-2">
    <div className="flex items-baseline justify-between text-sm">
      最大收盘回撤
      <strong className="tabular-nums">{formatMarketPercent(depth)}</strong>
    </div>
    {trough >= 0 && <>
      <svg viewBox="0 0 300 56" aria-hidden="true" className="w-full">
        <rect x={x(start)} y="4" width={x(trough) - x(start)} height="48" fill="currentColor" className="text-danger/10" />
        <path d="M2,4 H298" stroke="currentColor" strokeDasharray="3 3" className="text-muted-foreground" />
        <path d={line} fill="none" strokeWidth="1.6" stroke="currentColor" className="text-danger" />
        {[start, trough, recovered].filter(i => i >= 0).map(i =>
          <circle key={i} cx={x(i)} cy={y(path[i]!)} r="2.8" fill="currentColor" className={i === trough ? "text-danger" : "text-primary"} />)}
      </svg>
      <div className="grid grid-cols-3 gap-1">
        {([["峰值", start], ["谷底", trough], ["收复前高", recovered]] as const).map(([label, index]) =>
          <Button key={label} variant="outline" type="button" size="sm" disabled={index < 0} className="flex-col py-1 tabular-nums h-auto min-h-9 max-w-full whitespace-normal" onClick={() => onSelect(rows[index].trade_date)}>
            {label}<span className="text-[0.6875rem]">{rows[index]?.trade_date ?? "区间内未收复"}</span>
          </Button>)}
      </div>
    </>}
    <p className="text-xs leading-5 text-muted-foreground">
      {trough < 0 ? "区间内有效收盘未出现回撤。" : "虚线为前期最高收盘对应的零回撤，阴影为最大回撤发生区间。"}
      {count < rows.length && "仅统计有效正收盘价，缺失期间无法核验。"}
    </p>
  </section>;
}
