import { useId } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardTitle } from "@/components/ui/card";
import { StatusPill } from "@/components/ui/status-pill";
import { policyCapitalHref } from "@/features/market/policy-capital-context";
import { MetricChartButton, MetricHistoryButton, type HistoryMetric, type HistorySubject } from "@/features/metrics/metric-history";
import { MetricSeriesChart } from "@/features/metrics/metric-series-chart";
import { formatHistoryValue, type MetricPlotSeries } from "@/features/metrics/metric-series";
import { recoveryPhaseLabel } from "@/features/research/recovery-labels";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";
import Link from "next/link";

import {
  formatRecoveryReading as format, RecoveryGate, ThresholdScale, type PercentBand,
} from "./recovery-evidence-controls";

type Assessment = OpenApiSchemas["RecoveryAssessmentRead"];
type Observation = Assessment["latest"];
type Metric = HistoryMetric & { read: (row: Observation) => number | null | undefined };

const metrics = {
  newLow: { key: "newLow", label: "20 日创新低比例 NL20", unit: "percent", read: (row) => row.new_low20 },
  lowMean: { key: "lowMean", label: "创新低比例三日均值", unit: "percent", read: (row) => row.diagnostics?.new_low_mean3 },
  lowPeak: { key: "lowPeak", label: "此前五日的三日均值峰值", unit: "percent", read: (row) => row.diagnostics?.prior_new_low_mean3_max },
  ceiling: { key: "lowCeiling", label: "三日均值达标上限", unit: "percent", read: (row) => row.diagnostics?.exhaustion?.mean_ceiling },
  decline: { key: "lowDecline", label: "较近期峰值下降比例", unit: "percent", read: (row) => row.diagnostics?.exhaustion?.decline_ratio },
  stable: { key: "stable", label: "连续未刷新事件低点", unit: "count", read: (row) => row.diagnostics?.sessions_without_new_low },
  low: { key: "low", label: "指数当日最低价", unit: "index", read: (row) => row.low },
  eventLow: { key: "eventLow", label: "事件最低价", unit: "index", read: (row) => row.diagnostics?.exhaustion?.event_low },
  amount: { key: "downDayAmount", label: "指数下跌日成交额", unit: "amount", chart: "bar", read: (row) => row.diagnostics?.exhaustion?.down_day_amount },
  amountShare: { key: "decliningAmountShare", label: "下跌股票成交额占比", unit: "percent", read: (row) => row.diagnostics?.exhaustion?.declining_amount_share },
  limitDown: { key: "limitDown", label: "全 A 跌停比例", unit: "percent", read: (row) => row.limit_down_ratio },
  amplitude: { key: "amplitude", label: "指数单日振幅", unit: "percent", read: (row) => row.diagnostics?.exhaustion?.amplitude },
} satisfies Record<string, Metric>;

export function RecoveryExhaustionPanel({ result, history }: { result: Assessment; history: HistorySubject }) {
  const id = useId();
  const { latest } = result;
  const evidence = latest.diagnostics?.exhaustion;
  const threshold = evidence?.decline_threshold ?? 0.4;
  const minimum = evidence?.minimum_stable_sessions ?? 2;
  const observationLimit = evidence?.observation_limit ?? 15;
  const stable = metrics.stable.read(latest);
  const transition = result.episodes.at(-1)?.timeline?.at(-1);
  const transitionToday = transition?.day === latest.day ? transition : undefined;
  const reset = transitionToday?.reason === "new_event_low";
  const expired = transitionToday?.reason === "confirmation_expired";
  const conclusion = evidence?.conditions_met;
  const declineBands: PercentBand[] = [
    { to: threshold, color: "bg-muted", label: "降幅不足", interval: `<${format(threshold)}`,
      meaning: "三日均值仍高于达标上限。负值表示三日均值比其此前峰值更高。" },
    { to: 1, color: "bg-success/25", label: "降幅达标", interval: `≥${format(threshold)}`,
      meaning: "在此前五日峰值大于零的前提下，三日均值已降到阈值以内。" },
  ];
  const declineBand = evidence?.decline_met == null || evidence.decline_ratio == null
    ? undefined : declineBands[evidence.decline_met ? 1 : 0];
  return <Card asChild variant="inset" density="compact">
    <section aria-labelledby={id}>
      <CardContent layout="grid" spacing="compact">
        <InlineGroup justify="between" aria-live="polite">
          <CardTitle asChild><h3 id={id}>{recoveryPhaseLabel("PH1")} · 判定面板</h3></CardTitle>
          <StatusPill tone={reset || expired || conclusion == null ? "degraded" : conclusion ? "ok" : "neutral"}>
            {reset ? "再创新低，退回超跌观察" : expired ? "观察期满，事件结束" : conclusion == null
              ? "当日条件待核验" : conclusion ? "当日抛压衰竭条件达标" : "当日抛压衰竭条件未达标"}
          </StatusPill>
        </InlineGroup>
        <div className="grid min-w-0 gap-2 xl:grid-cols-3" role="group" aria-label="抛压衰竭三项必需条件">
          <RecoveryGate title="有效超跌事件" value={evidence?.event_valid}
            help={`从 REC-00 事件开始日计为第 1 个交易日，观察期为 ${observationLimit} 个交易日。到期仍未确认修复时结束事件。`}>
            {evidence?.event_session != null && evidence.event_origin ? <dl className="grid min-w-0 gap-1 text-xs">
              <div className="flex flex-wrap items-baseline gap-x-2"><dt className="text-muted-foreground">事件开始</dt>
                <dd className="whitespace-nowrap tabular-nums">{evidence.event_origin}</dd></div>
              <div className="flex flex-wrap items-baseline gap-x-2"><dt className="text-muted-foreground">{evidence.event_valid ? "观察进度" : "修复确认时的观察进度"}</dt>
                <dd className="whitespace-nowrap tabular-nums">第 {evidence.event_session} / {observationLimit} 个交易日</dd></div>
            </dl> : <p className="text-xs text-muted-foreground">等待有效超跌事件</p>}
          </RecoveryGate>
          <RecoveryGate title="指数低点连续稳定" value={evidence?.stable_met}
            help={`以事件启动以来的指数盘中最低价为基准。连续 ${minimum} 个交易日未跌破该低点才达标，再创新低时连续天数归零。`}>
            <div className="flex flex-wrap items-center gap-x-2">
              <Read metric={metrics.stable} row={latest} history={history} suffix=" 日" />
              <span className="whitespace-nowrap text-xs text-muted-foreground">要求至少 {minimum} 日</span>
            </div>
            <div className="grid gap-1.5" role="img"
              aria-label={`连续未刷新事件低点 ${stable ?? "待核验"} 日，要求 ${minimum} 日`}>
              <div className="flex gap-1" aria-hidden="true">
                {Array.from({ length: minimum }, (_, index) => <span key={index}
                  className={cn("h-2 flex-1 rounded-full bg-muted", stable != null && stable > index && "bg-success/35")} />)}
              </div>
            </div>
            <dl className="grid gap-1 text-xs">
              {[metrics.low, metrics.eventLow].map((metric) => <div key={metric.key} className="flex flex-wrap items-baseline gap-x-2">
                <dt className="text-muted-foreground">{metric.label}</dt><dd><Read metric={metric} row={latest} history={history} suffix=" 点" /></dd>
              </div>)}
            </dl>
          </RecoveryGate>
          <RecoveryGate title="创新低比例降幅" value={evidence?.decline_met} bands={declineBands} current={declineBand}
            help={`NL20 统计当日收盘严格低于此前 20 日最低收盘的有效成分股占比。用三日均值与此前五日的三日均值最高值比较，峰值须大于零，降幅至少 ${format(threshold)}。`}>
            <div className="flex flex-wrap items-center gap-x-2">
              <Read metric={metrics.decline} row={latest} history={history} />
              {declineBand ? <span className="text-xs text-muted-foreground">{declineBand.label}</span> : null}
            </div>
            <ThresholdScale label="创新低比例三日均值较峰值下降比例" value={evidence?.decline_ratio}
              limit={threshold} bands={declineBands} />
            <dl className="grid gap-1 text-xs">
              {[metrics.lowMean, metrics.lowPeak, metrics.ceiling].map((metric) => <div key={metric.key} className="flex flex-wrap items-baseline gap-x-2">
                <dt className="text-muted-foreground">{metric.label}</dt><dd><Read metric={metric} row={latest} history={history} /></dd>
              </div>)}
            </dl>
          </RecoveryGate>
        </div>
        <PressureTrend result={result} history={history} />
        <details className="min-w-0 border-t pt-3">
          <summary className="cursor-pointer text-sm font-medium">查看成交与波动辅助指标</summary>
          <dl className="mt-3 grid grid-cols-2 gap-3 lg:grid-cols-4">
            {[metrics.amount, metrics.amountShare, metrics.limitDown, metrics.amplitude].map((metric) => <div key={metric.key} className="min-w-0">
              <dt className="text-xs text-muted-foreground">{metric.label}</dt>
              <dd><Read metric={metric} row={latest} history={history} /></dd>
            </div>)}
          </dl>
          <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1">
            <p className="text-xs text-muted-foreground">辅助观察使用已核验数据。指数上涨或持平时，下跌日成交额留空。</p>
            <Button asChild variant="ghost" size="sm"><Link href={policyCapitalHref}>选择 ETF 查看份额变化</Link></Button>
          </div>
        </details>
      </CardContent>
    </section>
  </Card>;
}

function Read({ metric: { read, ...metric }, row, history, suffix = "" }: {
  metric: Metric; row: Observation; history: HistorySubject; suffix?: string;
}) {
  const value = read(row);
  return <MetricHistoryButton subject={history} metric={metric} className="-ml-1.5 whitespace-nowrap font-medium tabular-nums">
    {value == null ? "暂无数据" : `${metric.unit === "percent" ? format(value) : formatHistoryValue(value, metric.unit)}${suffix}`}
  </MetricHistoryButton>;
}

function PressureTrend({ result, history }: { result: Assessment; history: HistorySubject }) {
  const rows = result.observations.slice(-8);
  if (!rows.length) return null;
  const { latest } = result;
  const series = [metrics.newLow, metrics.ceiling, metrics.lowMean];
  const plots: MetricPlotSeries[] = series.map(({ key, label, read }, index) => ({
    id: key, name: label, unit: "percent", chart: "line",
    color: ["--muted-foreground", "--chart-4", "--primary"][index],
    points: rows.map((row) => [row.day, read(row) ?? null]),
  }));
  return <Card asChild variant="flat" density="compact">
    <section aria-label="近期创新低走势">
      <CardContent layout="grid" spacing="tight">
        <InlineGroup justify="between">
          <div className="grid gap-1"><h4 className="text-sm font-semibold">近期创新低走势</h4>
            <div className="flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
              <span>当日 NL20</span><Read metric={metrics.newLow} row={latest} history={history} />
              {latest.samples ? <span className="whitespace-nowrap tabular-nums">
                {latest.samples.new_low20} / {latest.samples.low_eligible} 只有效成分
              </span> : null}
            </div>
          </div>
          <MetricChartButton title="抛压衰竭 · 创新低历史"
            initial={series.map(({ key, label, unit }) => ({ subject: history, metric: { key, label, unit } }))}>
            比较历史走势
          </MetricChartButton>
        </InlineGroup>
        {plots.some((plot) => plot.points.some(([, value]) => value != null)) ?
          <MetricSeriesChart compact tradingSessions label="NL20、三日均值及达标上限"
            range={{ start: rows[0].day, end: rows.at(-1)!.day }} plots={plots} />
          : <p className="text-sm text-muted-foreground">所选日期附近的成分股样本不足，暂无法绘制创新低走势。</p>}
      </CardContent>
    </section>
  </Card>;
}
