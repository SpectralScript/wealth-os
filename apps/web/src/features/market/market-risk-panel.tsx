"use client";

import { CardGrid } from "@/components/layout/page-layout";
import { ContentLayout } from "@/components/ui/content-layout";
import Link from "next/link";
import { useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardHeading, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { TableCell, TableHead, TableRow } from "@/components/ui/table";
import { ValueTrack } from "@/components/visualization/value-track";
import { DataTable } from "@/components/ui/data-table";
import { MetricHistoryButton, type HistoryMetric } from "@/features/metrics/metric-history";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { formatMarketNumber, formatMarketPercent, marketRiskTriggerNames } from "./market-monitor-client";

type Snapshot = OpenApiSchemas["MarketRiskRead"];
type Point = OpenApiSchemas["MarketRiskPointRead"];
type Rules = OpenApiSchemas["MarketRiskRulesRead"];

const regimes: Record<NonNullable<Point["index"]["regime"]>, string> = {
  low_vol_up: "低波动上涨",
  high_vol_up: "高波动上涨",
  low_vol_down: "低波动下跌",
  high_vol_down: "高波动下跌",
  flat: "近 20 日持平",
};
const riskStates = {
  normal: { label: "常规观察", variant: "secondary", detail: "当前未触及重大风险条件。" },
  review: { label: "风险复核", variant: "outline", detail: "高波动下跌期间，优先复核隔夜敞口与退出条件。" },
  veto: { label: "暂缓采用研究信号", variant: "destructive", detail: "已触及重大风险条件。" },
  insufficient: { label: "证据不足", variant: "outline", detail: "等待当日行情及关键样本核齐后再判断。" },
} as const;

const count = new Intl.NumberFormat("zh-CN");
const fraction = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const ratio = (value?: number | null) => value == null ? "—" : fraction.format(value);
const signed = (value?: number | null) => formatMarketPercent(value ?? null);
const drawdown = (point: Point, days: number) => point.index.drawdowns[String(days)] ?? null;

export function MarketRiskPanel({ data, pending, error, retry }: {
  data?: Snapshot;
  pending: boolean;
  error: boolean;
  retry: () => void;
}) {
  const [historyOpen, setHistoryOpen] = useState(false);
  const rows = data?.rows ?? [];
  const latest = rows.at(-1);
  const current = !error && data?.status !== "unavailable" && latest != null && latest.trade_date === data?.target_date;
  const risk = riskStates[current && latest ? latest.status : "insufficient"];
  const rules = data?.rules;
  const drawdownScale = latest ? Math.max(...[20, 60, 120].map((days) => Math.abs(drawdown(latest, days) ?? 0))) : 0;
  return (
    <section aria-labelledby="market-risk-title" className="grid min-w-0 grid-cols-1 gap-3">
      <header className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="market-risk-title" className="scroll-mt-24 text-base font-semibold">市场风险</h2>
        {latest ? <p className="text-xs text-muted-foreground">{latest.trade_date} 收盘 · 沪深北 A 股 · TuShare</p> : null}
      </header>
      {!latest ? <Card><CardContent>
        {pending || data?.status === "loading" ? <LoadingState>正在核验指数和个股风险数据…</LoadingState> :
          data?.status === "unconfigured" ? <EmptyState title="TuShare 数据源尚未启用"
            action={<Button variant="outline" size="sm" asChild><Link href="/data/sources">查看数据源</Link></Button>} /> :
            <EmptyState title="暂无已核验的市场风险数据"
              action={<Button variant="outline" size="sm" onClick={retry}>重试</Button>} />}
      </CardContent></Card> : <>
        <Card className={cn("border-l-2", current && latest.status === "veto" ? "border-l-danger" :
          current && latest.status === "normal" ? "border-l-primary" : "border-l-warning")}>
          <CardContent className="flex flex-wrap items-start justify-between gap-3 px-4 py-3">
            <ContentLayout layout="grid" spacing="tight">
              <InlineGroup>
                <h3 className="text-base font-semibold">独立风险判断</h3>
                <Badge variant={risk.variant}>{risk.label}</Badge>
              </InlineGroup>
              <p className="text-sm text-muted-foreground">{current ? risk.detail : "先显示最近一次已核验的行情，当前交易日风险待确认。"}</p>
              {current && latest.triggers.length ? <ul className="list-disc pl-4 text-sm [&>li+li]:mt-1">
                {latest.triggers.map((trigger) => <li key={trigger}>{marketRiskTriggerNames[trigger]}</li>)}
              </ul> : null}
            </ContentLayout>
            {error || data?.status === "unavailable" || data?.status === "incomplete" ?
              <Button variant="outline" size="sm" onClick={retry}>重新读取</Button> : null}
          </CardContent>
        </Card>
        <CardGrid aria-label="市场风险指标" layout="triple">
          <Card>
            <CardHeader className="gap-2 px-4 py-3">
              <CardTitle asChild className="text-sm"><h3>指数波动与回撤</h3></CardTitle>
              <p className="text-xs text-muted-foreground">中证全指 · {latest.index.regime ? regimes[latest.index.regime] : "方向与波动状态待确认"}</p>
            </CardHeader>
            <CardContent>
              <dl className="grid gap-3">
                <Metric metricKey="volatility20" label="历史波动率（20 日）" value={ratio(latest.index.volatility20)}
                  detail={`过去 60 日波动率中位数 ${ratio(latest.index.volatility_baseline)}`} />
                <Metric metricKey="indexReturn20" label="20 日累计收益" value={signed(latest.index.return20)} />
                <Metric metricKey="atr14Ratio" label="ATR14 / 收盘价" value={ratio(latest.index.atr14_ratio)} />
                <Metric metricKey="downsideVolatility20" label="20 日下行波动率" value={ratio(latest.index.downside_volatility20)} />
                <Metric metricKey="maximumDrawdown60" label="近 60 日最大回撤" value={signed(latest.index.maximum_drawdown60)} />
                <div className="grid grid-cols-3 gap-2 border-t pt-3">
                  {[20, 60, 120].map((days) => <div key={days} className="min-w-0">
                    <dt className="text-xs text-muted-foreground">距 {days} 日高点</dt>
                    <dd className="text-sm font-semibold tabular-nums"><MetricHistoryButton subject={{ scope: "market", symbol: "all", name: "A 股市场" }} metric={{ key: days === 60 ? "drawdown" : `drawdown${days}`, label: `距 ${days} 日高点`, unit: "percent", chart: "area" }}>{signed(drawdown(latest, days))}</MetricHistoryButton>
                      <ValueTrack signed value={drawdown(latest, days)} scale={drawdownScale} className="mt-1" />
                    </dd>
                  </div>)}
                </div>
              </dl>
            </CardContent>
          </Card>
          <Card>
            <CardHeading size="small" title="下跌扩散与相关性" />
            <CardContent>
              <dl className="grid gap-3">
                <Metric metricKey="limitDown" label="收盘跌停比例" value={ratio(latest.stocks.limit_down_ratio)}
                  detail={latest.stocks.limit_eligible ? `${count.format(latest.stocks.limit_down)} / ${count.format(latest.stocks.limit_eligible)} 只` : undefined} />
                <Metric metricKey="extremeDown" label={rules ? `极端下跌比例（≤ ${signed(rules.extreme_return_cutoff)}）` : "极端下跌比例"}
                  value={ratio(latest.stocks.extreme_down_ratio)}
                  detail={latest.stocks.eligible ? `${count.format(latest.stocks.extreme_down)} / ${count.format(latest.stocks.eligible)} 只` : undefined} />
                <Metric metricKey="correlation20" unit="number" label="20 日个股平均相关性" value={formatMarketNumber(latest.stocks.correlation20)}
                  detail={latest.stocks.correlation_eligible ? `${count.format(latest.stocks.correlation_eligible)} 只完整样本` : undefined} />
              </dl>
            </CardContent>
          </Card>
          <Card>
            <CardHeader className="gap-2 px-4 py-3">
              <CardTitle asChild className="text-sm"><h3>隔夜跳空</h3></CardTitle>
              {latest.stocks.gap_eligible ? <p className="text-xs text-muted-foreground">
                开盘较前收盘 · {count.format(latest.stocks.gap_eligible)} 只有效样本
              </p> : null}
            </CardHeader>
            <CardContent>
              <dl className="grid gap-3">
                <Metric metricKey="gapDown" label={rules ? `向下跳空比例（≤ ${signed(rules.gap_down_cutoff)}）` : "向下跳空比例"} value={ratio(latest.stocks.gap_down_ratio)} />
                <Metric metricKey="gapP05" label="第 5 百分位" value={signed(latest.stocks.gap_p05)} />
                <Metric metricKey="gapMedian" label="中位数" value={signed(latest.stocks.gap_median)} />
                <Metric metricKey="gapP95" label="第 95 百分位" value={signed(latest.stocks.gap_p95)} />
              </dl>
            </CardContent>
          </Card>
        </CardGrid>
        <details className="min-w-0 rounded-lg border bg-card"
          onToggle={(event) => setHistoryOpen(event.currentTarget.open)}>
          <summary className="cursor-pointer px-4 py-3 text-sm font-medium">近 30 个交易日风险明细</summary>
          {historyOpen ? <RiskHistory rows={rows} /> : null}
        </details>
        {rules ? <RiskMethods rules={rules} /> : null}
      </>}
    </section>
  );
}

function Metric({ label, value, detail, metricKey, unit = "percent" }: { label: string; value: string; detail?: string; metricKey: string; unit?: HistoryMetric["unit"] }) {
  return <div className="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-3 gap-y-0.5">
    <dt className="text-sm text-muted-foreground">{label}</dt>
    <dd className="text-right text-base font-semibold tabular-nums"><MetricHistoryButton subject={{ scope: "market", symbol: "all", name: "A 股市场" }} metric={{ key: metricKey, label, unit, chart: metricKey === "maximumDrawdown60" ? "area" : undefined }}>{value}</MetricHistoryButton></dd>
    {detail ? <dd className="col-span-2 text-xs text-muted-foreground">{detail}</dd> : null}
  </div>;
}

function RiskHistory({ rows }: { rows: readonly Point[] }) {
  const labels = ["交易日", "日波动率", "ATR%", "下行波动率", "60 日回撤", "跌停比例", "极端下跌",
    "平均相关性", "向下跳空", "风险状态"];
  return <DataTable aria-label="近 30 个交易日风险历史" rows={rows} pageSize={15} initialSort={{ column: 0, direction: "descending" }} headerRowClassName="bg-muted/30"
    columns={[
      { label: "交易日", value: r => r.trade_date, className: "sticky left-0 z-[1] whitespace-nowrap border-r bg-muted pl-4" },
      { label: "日波动率", value: r => r.index.volatility20, className: "text-right" },
      { label: "ATR%", value: r => r.index.atr14_ratio, className: "text-right" },
      { label: "下行波动率", value: r => r.index.downside_volatility20, className: "text-right" },
      { label: "60 日回撤", value: r => drawdown(r, 60) },
      { label: "跌停比例", value: r => r.stocks.limit_down_ratio, className: "text-right" },
      { label: "极端下跌", value: r => r.stocks.extreme_down_ratio, className: "text-right" },
      { label: "平均相关性", value: r => r.stocks.correlation20, className: "text-right" },
      { label: "向下跳空", value: r => r.stocks.gap_down_ratio, className: "text-right" },
      { label: "风险状态", value: r => riskStates[r.status].label },
    ]}>
    {(shown) => shown.map((row) => {
          const cells = [ratio(row.index.volatility20), ratio(row.index.atr14_ratio), ratio(row.index.downside_volatility20),
            signed(drawdown(row, 60)), ratio(row.stocks.limit_down_ratio), ratio(row.stocks.extreme_down_ratio),
            formatMarketNumber(row.stocks.correlation20), ratio(row.stocks.gap_down_ratio), riskStates[row.status].label];
          return <TableRow key={row.trade_date}>
            <TableHead scope="row" className="sticky left-0 z-[1] whitespace-nowrap border-r bg-card pl-4 tabular-nums">{row.trade_date}</TableHead>
            {cells.map((cell, index) => <TableCell key={labels[index + 1]}
              className="whitespace-nowrap text-right tabular-nums">{cell}</TableCell>)}
          </TableRow>;
        })}
  </DataTable>;
}

function RiskMethods({ rules }: { rules: Rules }) {
  return <details className="text-sm text-muted-foreground">
    <summary className="cursor-pointer">指标口径与风险阈值</summary>
    <div className="mt-2 grid gap-2 leading-relaxed">
      <p>日波动率采用近 20 日日收益率的样本标准差。下行波动率仅使用其中的负收益，至少需要两个样本。
        方向取近 20 日累计收益，波动高低与此前 60 个交易日的日波动率中位数比较。ATR14 采用 Wilder 平滑，回撤以窗口内最高收盘价为基准。</p>
      <p>极端下跌按除权后的个股日收益统计。跌停及跳空样本使用已核验的有效限价和开盘价，排除全天停牌和无有效限价的股票。
        个股相关性取近 20 日收益完整且非恒定的股票两两 Pearson 相关系数的平均值。</p>
      <p>以下任一条件触发「暂缓采用研究信号」。阈值为初始研究设定。</p>
      <ul className="grid list-disc gap-1 pl-4">
        <li>收盘跌停比例 ≥ {ratio(rules.limit_down_ratio)}。</li>
        <li>收盘收益 ≤ {signed(rules.extreme_return_cutoff)} 的股票占比 ≥ {ratio(rules.extreme_down_ratio)}。</li>
        <li>开盘跳空 ≤ {signed(rules.gap_down_cutoff)} 的股票占比 ≥ {ratio(rules.gap_down_ratio)}，且个股平均相关性 ≥ {formatMarketNumber(rules.correlation)}。</li>
        <li>高波动下跌，且中证全指 60 日回撤 ≤ {signed(rules.drawdown60)}。</li>
      </ul>
      <p>用全市场有效股票数核验样本覆盖。跌停与跳空至少覆盖 {ratio(rules.limit_coverage)}，相关性至少覆盖 {ratio(rules.correlation_coverage)}，样本不足时对应规则暂不参与判断。</p>
    </div>
  </details>;
}
