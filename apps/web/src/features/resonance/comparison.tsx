import { InlineGroup } from "@/components/layout/inline-group";
import { ArrowDown, ArrowUp, ArrowUpDown, Download } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableRow, TableHeader } from "@/components/ui/table";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { IndexComparisonChart } from "./index-comparison";
import { benchmarkLabel, compare, money, pct, signed, type Summary } from "./model";

const colors = [
  "--primary",
  "--chart-2",
  "--chart-3",
  "--chart-4",
  "--chart-5",
  "--market-rise",
  "--foreground",
  "--warning",
  "--primary",
];
const metrics = { gain: "收益率", drawdown: "最大回撤", sharpe: "夏普率" } as const;
type Key = keyof typeof metrics;
type Rows = ReturnType<typeof compare>;

function exportRows(rows: Rows, start: string, end: string) {
  const contents = [
    [
      "策略",
      "区间首日",
      "截至",
      "初始资金（元）",
      "区间盈亏（元）",
      "收益率",
      "最大回撤",
      "夏普率",
      "年化收益",
      "年化波动",
      "净值",
      "交易日",
      "状态",
    ],
    ...rows.map(({ run, points, gain, profit, drawdown, sharpe, annual, volatility }) => [
      run.strategy,
      points[0]?.[0],
      points.at(-1)?.[0],
      run.capital,
      points.length ? profit.toFixed(2) : "",
      points.length ? pct(gain) : "",
      points.length ? pct(drawdown) : "",
      sharpe?.toFixed(3),
      annual === null ? "" : pct(annual),
      volatility === null ? "" : pct(volatility),
      points.at(-1)?.[1].toFixed(4),
      points.length,
      run.error ? "待核对" : points.length ? "已记录" : "暂无记录",
    ]),
  ]
    .map((row) => row.join(","))
    .join("\r\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob(["\ufeff", contents], { type: "text/csv;charset=utf-8" }));
  link.download = "策略对比-历史回放-" + start + "-" + end + ".csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

export function Comparison({
  runs,
  selected,
  select,
}: {
  runs: Pick<Summary,"id"|"strategy"|"series"|"capital"|"error">[];
  selected?: string;
  select: (id: string) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const [view, setView] = useState("table");
  const [sort, setSort] = useState<{ key: Key; asc: boolean }>();
  const rows = compare(runs, false);
  const dates = rows.flatMap((r) => r.points.map(([d]) => d)).sort();
  const start = dates[0],
    end = dates.at(-1);
  const risk = view === "risk";
  const ordered = sort
    ? [...rows].sort((a, b) => {
        const x = a.points.length ? a[sort.key] : null,
          y = b.points.length ? b[sort.key] : null;
        if (x == null || y == null) return Number(x == null) - Number(y == null);
        return sort.asc ? x - y : y - x;
      })
    : rows;
  const complete = rows.filter((r) => r.points.length && !r.run.error);
  const sameRange =
    complete.length > 1 &&
    complete.every(
      (r) =>
        r.points[0][0] === complete[0].points[0][0] &&
        r.points.at(-1)?.[0] === complete[0].points.at(-1)?.[0],
    );
  return (
    <Card density="flush">
      <CardHeader layout="toolbar">
        <div>
          <CardTitle>策略对比</CardTitle>
          <CardDescription>
            {start && end
              ? start + " 至 " + end + " · " + (risk ? "相对区间峰值" : "起始净值 1")
              : "区间内暂无记录"}
            {complete.length > 1 && !sameRange ? " · 起止日期不同，暂不比较领先指标" : ""}
          </CardDescription>
        </div>
        <InlineGroup spacing="default">
          <Button
            size="sm"
            variant="outline"
            disabled={!dates.length}
            onClick={() => start && end && exportRows(ordered, start, end)}
          >
            <Download />
            导出 CSV
          </Button>
        </InlineGroup>
      </CardHeader>
      <CardContent className="grid min-w-0 gap-3 px-0">
        {sameRange ? (
          <dl className="grid grid-cols-3 divide-x border-b bg-muted/30 py-3">
            {(Object.keys(metrics) as Key[]).map((key) => {
              const values = complete.flatMap((r) => (r[key] === null ? [] : [r[key]]));
              const best = key === "drawdown" ? Math.min(...values) : Math.max(...values);
              const leaders = complete.filter((r) => r[key] === best);
              return (
                <div key={key} className="grid gap-1 px-3 sm:px-5">
                  <dt className="text-xs text-muted-foreground">
                    {key === "drawdown" ? "最小回撤" : "最高" + metrics[key]}
                  </dt>
                  <dd className="flex flex-col gap-x-2 sm:flex-row sm:items-baseline">
                    <strong className="text-base tabular-nums sm:text-xl">
                      {!leaders.length
                        ? "—"
                        : key === "gain"
                          ? signed(best)
                          : key === "sharpe"
                            ? best.toFixed(3)
                            : pct(best)}
                    </strong>
                    <span className="text-xs text-muted-foreground">
                      {leaders.length > 1 ? leaders.length + " 个并列" : leaders[0]?.run.strategy}
                    </span>
                  </dd>
                </div>
              );
            })}
          </dl>
        ) : null}
        <InlineGroup justify="between" className="px-4">
          <Tabs value={view} onValueChange={setView}>
            <TabsList level={2} aria-label="对比视图">
              <TabsTrigger value="table">指标对比</TabsTrigger>
              <TabsTrigger value="value">净值走势</TabsTrigger>
              <TabsTrigger value="risk">回撤走势</TabsTrigger>
            </TabsList>
          </Tabs>
          {view === "table" && (
            <Button
              size="sm"
              variant="outline"
              aria-pressed={expanded}
              onClick={() => setExpanded(!expanded)}
            >
              {expanded ? "精简列" : "更多指标"}
            </Button>
          )}
        </InlineGroup>
        {view !== "table" && (
          <InlineGroup className="px-4" role="group" aria-label="查看策略详情">
            {ordered.map(({ run }) => (
              <Button
                key={run.id}
                size="sm"
                variant={run.id === selected ? "secondary" : "outline"}
                aria-label={"查看 " + benchmarkLabel(run.strategy) + " 详情"}
                aria-pressed={run.id === selected}
                onClick={() => select(run.id)}
              >
                {benchmarkLabel(run.strategy)}
              </Button>
            ))}
          </InlineGroup>
        )}
        {view === "table" ? (
          <Table density="compact" scrollLabel="历史回放区间表现">
            <TableHeader>
              <TableRow>
                <TableHead>策略</TableHead>
                {(Object.keys(metrics) as Key[]).map((key) => {
                  const current = sort?.key === key;
                  const Icon = current ? (sort.asc ? ArrowUp : ArrowDown) : ArrowUpDown;
                  return (
                    <TableHead
                      numeric
                      key={key}
                      aria-sort={current ? (sort.asc ? "ascending" : "descending") : "none"}
                    >
                      <Button
                        size="sm"
                        variant="ghost"
                        className="gap-1"
                        onClick={() => setSort({ key, asc: current ? !sort.asc : key === "drawdown" })}
                      >
                        {metrics[key]}
                        <Icon className="size-3" />
                      </Button>
                    </TableHead>
                  );
                })}
                {expanded &&
                  ["年化收益", "年化波动", "净值", "盈亏（元）", "初始资金（元）", "交易日", "截至"].map(
                    (v) => (
                      <TableHead key={v} numeric>
                        {v}
                      </TableHead>
                    ),
                  )}
              </TableRow>
            </TableHeader>
            <TableBody>
              {ordered.map(({ run, points, profit, gain, drawdown, sharpe, annual, volatility }) => (
                <TableRow key={run.id} data-state={run.id === selected ? "selected" : undefined}>
                  <TableCell>
                    <Button
                      size="sm"
                      className="px-2"
                      variant={run.id === selected ? "secondary" : "outline"}
                      aria-label={"查看 " + benchmarkLabel(run.strategy) + " 详情"}
                      aria-pressed={run.id === selected}
                      onClick={() => select(run.id)}
                    >
                      <span
                        aria-hidden
                        className="size-2 rounded-full"
                        style={{ backgroundColor: "hsl(var(" + colors[runs.indexOf(run)] + "))" }}
                      />
                      {benchmarkLabel(run.strategy)}
                      {run.id === selected ? " · 上次查看" : null}
                    </Button>
                    {run.error ? " 待核对" : null}
                  </TableCell>
                  <TableCell
                    numeric
                    className={
                      gain > 0
                        ? "text-market-rise font-medium"
                        : gain < 0
                          ? "text-market-fall font-medium"
                          : ""
                    }
                  >
                    {points.length ? signed(gain) : "—"}
                  </TableCell>
                  <TableCell numeric>{points.length ? pct(drawdown) : "—"}</TableCell>
                  <TableCell numeric>{sharpe?.toFixed(3) ?? "—"}</TableCell>
                  {expanded && (
                    <>
                      <TableCell numeric>{annual === null ? "—" : signed(annual)}</TableCell>
                      <TableCell numeric>{volatility === null ? "—" : pct(volatility)}</TableCell>
                      <TableCell numeric>{points.at(-1)?.[1].toFixed(4) ?? "—"}</TableCell>
                      <TableCell numeric>{points.length ? money(profit) : "—"}</TableCell>
                      <TableCell numeric>{money(run.capital)}</TableCell>
                      <TableCell numeric>{points.length}</TableCell>
                      <TableCell numeric>{points.at(-1)?.[0] ?? "—"}</TableCell>
                    </>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : start && end && start !== end ? (
          <div className="min-w-0 px-3">
            <IndexComparisonChart
              mode={risk ? "off" : "nav"}
              fullRange
              key={view + start + end}
              tradingSessions
              label={"历史回放" + (risk ? "回撤对比" : "净值对比")}
              range={{ start, end }}
              plots={rows.map(({ run, points, underwater }, i) => ({
                id: run.id,
                name: benchmarkLabel(run.strategy),
                unit: risk ? "percent" : "number",
                unitLabel: risk ? "回撤" : "净值",
                chart: risk ? "area" : "line",
                underwater: risk,
                color: colors[i],
                points: risk ? underwater : points,
              }))}
            />
          </div>
        ) : (
          <p className="px-5 text-sm text-muted-foreground">所选区间需要至少两个交易日才能绘制走势。</p>
        )}
        <p className="px-5 pb-4 text-xs leading-5 text-muted-foreground">
          领先指标仅比较同期且无需核对的策略。夏普率按日收益样本标准差、252
          个交易日及零无风险利率年化，无波动或样本不足时留空。
        </p>
      </CardContent>
    </Card>
  );
}
