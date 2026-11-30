"use client";

import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { TableCell, TableHead, TableRow } from "@/components/ui/table";
import { DataTable } from "@/components/ui/data-table";
import { MetricHistoryButton, type HistoryMetric } from "@/features/metrics/metric-history";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { MarketBreadthHistory } from "./market-breadth-history";
import { formatMarketNumber, marketTone } from "./market-monitor-client";

type Breadth = OpenApiSchemas["MarketBreadthRead"];
type BreadthPoint = OpenApiSchemas["MarketBreadthPointRead"];
const counts = new Intl.NumberFormat("zh-CN");
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const maWindows = [5, 20, 60, 120] as const;
const extremeWindows = [20, 60] as const;
const percentText = (value?: number | null) => value == null ? "—" : percent.format(value);
const pointsText = (value?: number | null) => value == null ? "—" : formatMarketNumber(value * 100, true);

function breadthValue(day: string, key: string, label: string, unit: HistoryMetric["unit"], value: string) {
  return <MetricHistoryButton subject={{ scope: "market", symbol: "all", name: "A 股市场广度", asOf: day }}
    metric={{ key, label, unit }}>{value}</MetricHistoryButton>;
}

function advanceGroup(value: number) {
  if (value >= 0.8) return "极强普涨";
  if (value >= 0.6) return "上涨占优";
  if (value >= 0.4) return "多空相对均衡";
  if (value >= 0.2) return "下跌占优";
  return "极弱普跌";
}

export function MarketBreadthPanel({ data, pending, error, retry }: {
  data?: Breadth; pending: boolean; error: boolean; retry: () => void;
}) {
  const [showHistory, setShowHistory] = useState(false);
  const latest = data?.rows.at(-1);
  const loading = pending || data?.status === "loading";
  return <section aria-labelledby="market-breadth-title" className="grid min-w-0 grid-cols-1 gap-3">
    <header className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
      <h2 id="market-breadth-title" className="scroll-mt-24 text-base font-semibold">市场广度</h2>
      {latest ? <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <p className="text-xs text-muted-foreground">{latest.trade_date} 收盘 · 沪深北 A 股 · {data?.source}</p>
        <Button type="button" variant="outline" size="sm" aria-expanded={showHistory}
          aria-controls="market-breadth-history" onClick={() => setShowHistory((shown) => !shown)}>
          历史走势与背离
        </Button>
      </div> : null}
    </header>
    {!latest ? <Card><CardContent className="p-4">
      {loading ? <LoadingState>正在核验全市场日线和停牌数据…</LoadingState> :
        data?.status === "unconfigured" ? <EmptyState title="TuShare 数据源尚未启用"
          action={<Button asChild variant="outline" size="sm"><Link href="/data/sources">查看数据源</Link></Button>} /> :
          <EmptyState title="暂无可用的市场广度数据"
            action={<Button variant="outline" size="sm" onClick={retry}>重试</Button>} />}
    </CardContent></Card> : <>
      {loading ? <p className="text-sm text-muted-foreground" role="status">
        正在补齐交易日历史{data?.requested_sessions ? `（${data.available_sessions}／${data.requested_sessions} 日）` : "…"}
      </p> : error || data?.status === "incomplete" ? (
        <p className="text-sm text-muted-foreground" role="status">
          {error ? "广度更新失败，显示上次结果。" : "部分交易日未核齐，显示已有数据。"}
        </p>
      ) : null}
      <div className="grid min-w-0 gap-3 xl:grid-cols-[minmax(0,6fr)_minmax(0,5fr)_minmax(0,7fr)]">
        <AdvanceCard point={latest} />
        <Card>
          <CardHeader className="px-4 py-3"><CardTitle asChild className="text-sm"><h3>均线以上</h3></CardTitle></CardHeader>
          <CardContent className="p-0 pb-2 sm:p-0 sm:pb-2">
            <DataTable aria-label="均线以上股票占比" rows={maWindows}
              columns={[
                { label: "周期", value: r => Number(r), className: "pl-4" },
                { label: "占比", value: r => latest.above_ma[r]?.ratio, className: "text-right" },
                { label: "站上／有效", value: r => latest.above_ma[r]?.count, className: "pr-4 text-right" },
              ]}>
              {(shown) => shown.map((period) => {
                  const row = latest.above_ma[period];
                  return <TableRow key={period} className={cn((period === 20 || period === 60) && "font-semibold")}>
                    <TableHead scope="row" className="pl-4">B{period}</TableHead>
                    <TableCell className="text-right tabular-nums">{breadthValue(latest.trade_date, `breadth${period}`, `站上 ${period} 日均线的比例`, "percent", percentText(row?.ratio))}</TableCell>
                    <TableCell className="pr-4 text-right text-xs text-muted-foreground tabular-nums">
                      {row ? <>{breadthValue(latest.trade_date, `breadthCount${period}`, `站上 ${period} 日均线的家数`, "count", counts.format(row.count))}／{breadthValue(latest.trade_date, `breadthEligible${period}`, `${period} 日均线有效样本数`, "count", counts.format(row.eligible))}</> : "—"}
                    </TableCell>
                  </TableRow>;
                })}
            </DataTable>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="px-4 py-3"><CardTitle asChild className="text-sm"><h3>新高与新低</h3></CardTitle></CardHeader>
          <CardContent className="p-0 pb-2 sm:p-0 sm:pb-2">
            <DataTable aria-label="新高新低股票家数与占比" rows={extremeWindows}
              columns={[
                { label: "周期", value: r => Number(r), className: "pl-4" },
                { label: "新高", value: r => latest.extremes[r]?.high_count, className: "text-right" },
                { label: "新低", value: r => latest.extremes[r]?.low_count, className: "text-right" },
                { label: "净占比差", value: r => latest.extremes[r]?.balance, className: "pr-4 text-right" },
              ]}>
              {(shown) => shown.map((period) => {
                  const row = latest.extremes[period];
                  return <TableRow key={period} className="tabular-nums">
                    <TableHead scope="row" className="pl-4 leading-tight">{period} 日
                      {row ? <span className="mt-1 block text-xs font-normal text-muted-foreground">{counts.format(row.eligible)} 家有效</span> : null}
                    </TableHead>
                    <TableCell className="text-right"><strong className="text-market-rise">{breadthValue(latest.trade_date, `newHighCount${period}`, `${period} 日新高家数`, "count", row ? counts.format(row.high_count) : "—")}</strong>
                      <span className="block text-xs text-muted-foreground">{breadthValue(latest.trade_date, `newHighRatio${period}`, `${period} 日新高比例`, "percent", percentText(row?.high_ratio))}</span>
                    </TableCell>
                    <TableCell className="text-right"><strong className="text-market-fall">{breadthValue(latest.trade_date, `newLowCount${period}`, `${period} 日新低家数`, "count", row ? counts.format(row.low_count) : "—")}</strong>
                      <span className="block text-xs text-muted-foreground">{breadthValue(latest.trade_date, `newLowRatio${period}`, `${period} 日新低比例`, "percent", percentText(row?.low_ratio))}</span>
                    </TableCell>
                    <TableCell className={cn("pr-4 text-right font-semibold", marketTone(row?.balance ?? null))}>
                      {breadthValue(latest.trade_date, `newExtremeBalance${period}`, `${period} 日新高与新低占比差`, "points", row ? `${pointsText(row.balance)} 个百分点` : "—")}
                    </TableCell>
                  </TableRow>;
                })}
            </DataTable>
          </CardContent>
        </Card>
      </div>
      <div id="market-breadth-history" className="min-w-0" hidden={!showHistory}>
        {showHistory ? <MarketBreadthHistory overviewDate={latest.trade_date} /> : null}
      </div>
      <Card className="min-w-0">
        <CardContent className="grid grid-cols-1 gap-3 px-4 py-3 sm:px-4">
          <details className="min-w-0 text-sm">
            <summary className="cursor-pointer font-medium">最近 20 个交易日</summary>
            <DataTable aria-label="市场广度历史" className="mt-2" rows={(data?.rows ?? [])} pageSize={15} initialSort={{ column: 0, direction: "descending" }}
              columns={[
                { label: "交易日", value: r => r.trade_date },
                { label: "AR", value: r => r.advance_ratio },
                { label: "AR5", value: r => r.advance_ratio_5 },
                { label: "B5", value: r => r.above_ma["5"]?.ratio },
                { label: "B20", value: r => r.above_ma["20"]?.ratio },
                { label: "B60", value: r => r.above_ma["60"]?.ratio },
                { label: "B120", value: r => r.above_ma["120"]?.ratio },
                { label: "B20 五日变动（百分点）", value: r => r.breadth_change_20_5 },
                { label: "20 日新高／新低", value: r => r.extremes["20"]?.high_count },
                { label: "60 日新高／新低", value: r => r.extremes["60"]?.high_count },
              ]}>
              {(shown) => shown.map((day) => <TableRow key={day.trade_date} className="tabular-nums">
                  <TableHead scope="row">{day.trade_date}</TableHead>
                  <TableCell className="text-right">{percentText(day.advance_ratio)}</TableCell>
                  <TableCell className="text-right">{percentText(day.advance_ratio_5)}</TableCell>
                  {maWindows.map((window) => <TableCell key={window} className="text-right">{percentText(day.above_ma[window]?.ratio)}</TableCell>)}
                  <TableCell className={cn("text-right", marketTone(day.breadth_change_20_5))}>{pointsText(day.breadth_change_20_5)}</TableCell>
                  {extremeWindows.map((window) => <TableCell key={window} className="text-right">
                    {day.extremes[window] ? `${counts.format(day.extremes[window].high_count)}／${counts.format(day.extremes[window].low_count)}` : "—"}
                  </TableCell>)}
                </TableRow>)}
            </DataTable>
          </details>
          <details className="text-xs text-muted-foreground">
            <summary className="cursor-pointer">统计口径</summary>
            <p className="mt-2 leading-relaxed">
              使用当日真实上市股票，排除上市首日、退市生效日及全天停牌。AR5 为最近 5 个交易日 AR 的算术平均。
              均线和新高新低采用除权收益串接的收盘价。各周期仅统计窗口内价格完整的股票，
              新高和新低与此前 N 个交易日严格比较。缺少足够有效样本时留空，强弱分组只作研究参考。
            </p>
          </details>
        </CardContent>
      </Card>
    </>}
  </section>;
}

function AdvanceCard({ point }: { point: BreadthPoint }) {
  const eligible = point.up + point.down + point.flat;
  const groups = [
    { key: "up", label: "上涨", count: point.up, bar: "bg-market-rise", text: "text-market-rise" },
    { key: "flat", label: "平盘", count: point.flat, bar: "bg-muted-foreground/50", text: "text-muted-foreground" },
    { key: "down", label: "下跌", count: point.down, bar: "bg-market-fall", text: "text-market-fall" },
  ];
  return <Card>
    <CardHeader className="px-4 py-3"><CardTitle asChild className="text-sm"><h3>涨跌分布</h3></CardTitle></CardHeader>
    <CardContent className="grid gap-3 px-4 pb-4 pt-0 sm:px-4">
      <dl>
        <dt className="mb-1 text-xs text-muted-foreground">上涨家数占比 AR</dt>
        <dd className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <strong className="text-2xl leading-none tabular-nums">{breadthValue(point.trade_date, "advance", "上涨家数占比", "percent", percentText(point.advance_ratio))}</strong>
          <span className="text-xs text-muted-foreground">{advanceGroup(point.advance_ratio)} · {counts.format(eligible)} 家有效</span>
        </dd>
      </dl>
      <div aria-hidden="true" className="flex h-2 overflow-hidden rounded-full bg-muted">
        {groups.map(({ label, count, bar }) => <span key={label} className={bar} style={{ width: `${(count / eligible) * 100}%` }} />)}
      </div>
      <dl aria-label="涨跌家数" className="grid grid-cols-3 gap-2 text-xs tabular-nums">
        {groups.map(({ key, label, count, text }) => <div key={label} className={text}>
          <dt>{label}</dt><dd className="font-semibold">{breadthValue(point.trade_date, key, `${label}家数`, "count", `${counts.format(count)} 家`)}</dd>
        </div>)}
      </dl>
      <dl className="grid grid-cols-2 gap-3 border-t border-border pt-3 text-xs">
        <div><dt className="text-muted-foreground">5 日平均 AR</dt>
          <dd className="mt-1 text-sm font-semibold tabular-nums">{breadthValue(point.trade_date, "advance5", "五日平均上涨家数占比", "percent", percentText(point.advance_ratio_5))}</dd></div>
        <div><dt className="text-muted-foreground">B20 五日变动</dt>
          <dd className={cn("mt-1 text-sm font-semibold tabular-nums", marketTone(point.breadth_change_20_5))}>
            {breadthValue(point.trade_date, "breadthChange5", "20 日均线广度五日变化", "points", point.breadth_change_20_5 == null ? "—" : `${pointsText(point.breadth_change_20_5)} 个百分点`)}
          </dd></div>
      </dl>
    </CardContent>
  </Card>;
}
