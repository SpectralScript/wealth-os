import { instrumentLink } from "@/features/market/instrument-link";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useId } from "react";

import { FactGrid } from "@/components/ui/fact-grid";
import { InlineGroup } from "@/components/layout/inline-group";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardTitle } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import { MetricChartButton, MetricHistoryButton, type HistoryMetric, type HistorySubject } from "@/features/metrics/metric-history";
import { MetricSeriesChart } from "@/features/metrics/metric-series-chart";
import { formatHistoryValue, type MetricPlotSeries } from "@/features/metrics/metric-series";
import { recoveryPhaseLabel } from "@/features/research/recovery-labels";
import { fetchRecoveryStudy } from "@/lib/api/research-judgments";
import { formatChinaDateTime, todayChinaIsoDate } from "@/lib/time";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { formatRecoveryReading as format, GatePill, RecoveryGate, ThresholdScale } from "./recovery-evidence-controls";
import type { BoardAccess } from "./strategy-board-watch";

type Assessment = OpenApiSchemas["RecoveryAssessmentRead"];
type Observation = Assessment["latest"];
type Metric = HistoryMetric & { read: (row: Observation) => number | null | undefined };
type RegisteredStudy = { projectId: string; versionId: string };

const signed = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2, signDisplay: "exceptZero" });
const metrics = {
  breadth: { key: "breadth", label: "20 日均线广度", unit: "percent", read: (row) => row.breadth20 },
  breadth5: { key: "breadth5", label: "五日广度改善", unit: "points", read: (row) => row.breadth_change5 },
  breadthBefore: { key: "breadthBefore", label: "五个交易日前广度", unit: "percent", read: (row) => row.diagnostics?.confirmation?.breadth_before },
  breadthRequired: { key: "breadthRequired", label: "当日广度达标线", unit: "percent", read: (row) => row.diagnostics?.confirmation?.breadth_required },
  close: { key: "close", label: "指数收盘", unit: "index", read: (row) => row.close },
  breakout: { key: "breakout", label: "此前五日最高价", unit: "index", read: (row) => row.previous_high5 },
  breakoutGap: { key: "breakoutGap", label: "收盘较突破线差值", unit: "index", read: (row) => row.diagnostics?.confirmation?.breakout_gap },
  space: { key: "space", label: "剩余修复空间比", unit: "number", read: (row) => row.diagnostics?.space_ratio },
  recoveryPeak: { key: "recoveryPeak", label: "超跌触发日的 60 日最高收盘", unit: "index", read: (row) => row.diagnostics?.confirmation?.event_peak },
  recoveryLow: { key: "recoveryLow", label: "截至当日的事件最低价", unit: "index", read: (row) => row.diagnostics?.confirmation?.event_low },
  recoveryStop: { key: "recoveryStop", label: "结构失效参考价", unit: "index", read: (row) => row.diagnostics?.confirmation?.geometry?.stop },
  recoveryTarget: { key: "recoveryTarget", label: "50% 修复参考位", unit: "index", read: (row) => row.diagnostics?.confirmation?.geometry?.target },
  recoveryMaximumEntry: { key: "recoveryMaximumEntry", label: "指数口径入场上限", unit: "index", read: (row) => row.diagnostics?.confirmation?.geometry?.maximum_entry },
  atr: { key: "atr", label: "14 日平均真实波幅", unit: "index", read: (row) => row.diagnostics?.atr14 },
  marketBreadth: { key: "marketBreadth", label: "全 A 五日广度变化", unit: "points", read: (row) => row.diagnostics?.market_breadth_change5 },
  residual10: { key: "residual10", label: "行业 10 日残差收益", unit: "percent", read: (row) => row.diagnostics?.residual10 },
  frozenResidual: { key: "frozenResidual", label: "固定参数下的行业三日残差", unit: "percent", read: (row) => row.diagnostics?.frozen_residual3 },
} satisfies Record<string, Metric>;

export function RecoveryConfirmationPanel({ result, history, access, registered }: {
  result: Assessment; history: HistorySubject; access: BoardAccess; registered?: RegisteredStudy;
}) {
  const id = useId();
  const { latest, scope } = result;
  const evidence = latest.diagnostics?.confirmation;
  const geometry = evidence?.geometry;
  const breadthThreshold = evidence?.breadth_threshold ?? 0.1;
  const breadthRequired = evidence?.breadth_required;
  const spaceThreshold = evidence?.minimum_space_ratio ?? 1.5;
  const requirements = [
    { label: "此前已确认抛压衰竭", value: latest.gates.prior_exhaustion },
    { label: scope === "D1" ? "全 A 广度同步改善" : "行业独立修复", value: latest.gates.scope_confirmation },
    { label: "重大风险检查", value: latest.gates.risk },
    { label: "ETF 可交易性核验", value: latest.gates.etf },
  ];
  const scopeMetrics = scope === "D1" ? [metrics.marketBreadth] : [metrics.marketBreadth, metrics.residual10, metrics.frozenResidual];
  const riskVeto = latest.gates.risk === false;
  const event = result.episodes.at(-1);
  const confirmed = event?.state === "confirmed" || event?.state === "continued";
  return <Card asChild variant="inset" density="compact">
    <section aria-labelledby={id}>
      <CardContent layout="grid" spacing="compact">
        <InlineGroup justify="between" aria-live="polite">
          <CardTitle asChild><h3 id={id}>{recoveryPhaseLabel("PH2")} · 判定面板</h3></CardTitle>
          <StatusPill tone={riskVeto ? "failed" : evidence?.conditions_met ? "ok" : evidence?.conditions_met == null ? "degraded" : "neutral"}>
            {riskVeto ? "风险否决" : evidence?.conditions_met ? "收盘确认通过"
              : evidence?.conditions_met == null ? "确认条件待核验" : evidence.event_origin
                ? "当日确认条件未达标" : confirmed ? "延续已确认的修复事件" : "等待有效超跌事件"}
          </StatusPill>
        </InlineGroup>
        <div className="grid min-w-0 gap-2 xl:grid-cols-3" role="group" aria-label="右侧确认三项价格与广度证据">
          <RecoveryGate title="广度快速修复" value={latest.gates.breadth}
            help={`用当日 B20 减去五个交易日前的 B20，至少增加 ${signed.format(breadthThreshold * 100)} 个百分点。`}>
            <div className="flex flex-wrap items-center gap-x-2">
              <Reading metric={metrics.breadth5} row={latest} history={history} />
              <span className="whitespace-nowrap text-xs text-muted-foreground">门槛 +{format(breadthThreshold * 100, "number")} 个百分点</span>
            </div>
            {breadthRequired != null && breadthRequired <= 1 ?
              <ThresholdScale label="当日广度与达标线" value={latest.breadth20} limit={breadthRequired}
                bands={[
                  { to: breadthRequired, color: "bg-muted", label: "达标线以下" },
                  { to: 1, color: "bg-success/25", label: "达标区间" },
                ]} /> : null}
            <Readings metricsToShow={[metrics.breadthBefore, metrics.breadth, metrics.breadthRequired]} row={latest} history={history} />
          </RecoveryGate>
          <RecoveryGate title="收盘突破整理区间" value={latest.gates.breakout}
            help="指数收盘价须严格高于此前五个交易日的最高价。窗口排除当日，盘中冲高后回落只记录为价格波动。">
            <div className="flex flex-wrap items-center gap-x-2">
              <Reading metric={metrics.breakoutGap} row={latest} history={history} signedPrice />
              <span className="whitespace-nowrap text-xs text-muted-foreground">收盘相对突破线</span>
            </div>
            <Readings metricsToShow={[metrics.close, metrics.breakout]} row={latest} history={history} />
          </RecoveryGate>
          <RecoveryGate title="剩余修复空间" value={latest.gates.space}
            help={`超跌触发日固定 H₀ 为当时 60 日最高收盘，L₀ 为截至所选日的事件最低价。S₀ 为 L₀ 减 0.5 倍 ATR14，T₀ 为 H₀ 与 L₀ 的中点。以当日指数收盘作候选参考价，剩余上行距离除以至失效价的距离，门槛为 ${format(spaceThreshold, "number")} 倍。`}>
            <div className="flex flex-wrap items-center gap-x-2">
              <Reading metric={metrics.space} row={latest} history={history} />
              <span className="whitespace-nowrap text-xs text-muted-foreground">门槛 {format(spaceThreshold, "number")} 倍</span>
            </div>
            {geometry && latest.close != null ? <PriceRange stop={geometry.stop} candidate={latest.close} target={geometry.target} /> : null}
            {geometry && latest.close != null && latest.close <= geometry.stop ?
              <p className="text-xs text-muted-foreground">收盘参考价已触及或跌破结构失效价。</p> : null}
            <Readings metricsToShow={[metrics.recoveryStop, metrics.recoveryTarget, metrics.recoveryMaximumEntry]} row={latest} history={history} />
            <details className="min-w-0 border-t pt-2">
              <summary className="cursor-pointer font-medium">查看几何计算基准</summary>
              <div className="mt-1">
                {evidence?.event_origin ? <p className="text-xs text-muted-foreground">事件开始日 <span className="whitespace-nowrap tabular-nums">{evidence.event_origin}</span></p> : null}
                <Readings metricsToShow={[metrics.recoveryPeak, metrics.recoveryLow, metrics.atr]} row={latest} history={history} />
              </div>
              <p className="text-xs text-muted-foreground">50% 修复位用于衡量候选价的剩余空间。</p>
            </details>
          </RecoveryGate>
        </div>
        <Card variant="flat" density="compact">
          <CardContent layout="grid" spacing="tight">
            <h4 className="text-sm font-semibold">阶段、风险与载体核验</h4>
            <FactGrid columns={4} className="gap-2">
              {requirements.map(({ label, value }) => <div key={label} className="grid min-w-0 gap-1">
                <dt className="text-xs text-muted-foreground">{label}</dt>
                <dd>{value === false && label === "重大风险检查" ? <StatusPill tone="failed">已否决</StatusPill>
                  : <GatePill value={value} />}</dd>
              </div>)}
            </FactGrid>
            <Readings metricsToShow={scopeMetrics} row={latest} history={history} />
            {scope === "D1" ? <p className="text-xs text-muted-foreground">全 A 五日广度同步改善门槛为 5 个百分点。</p>
              : <dl className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
                <div className="flex items-center gap-1.5"><dt>全 A 近两日未创收盘新低</dt><dd><GatePill value={latest.diagnostics?.market_no_new_low} /></dd></div>
                <div className="flex items-center gap-1.5"><dt>行业基本面复核</dt><dd><GatePill value={latest.review_passed} /></dd></div>
              </dl>}
          </CardContent>
        </Card>
        <ConfirmationTrend result={result} history={history} />
        <NextSession result={result} access={access} registered={registered} />
      </CardContent>
    </section>
  </Card>;
}

function Reading({ metric: { read, ...metric }, row, history, signedPrice }: {
  metric: Metric; row: Observation; history: HistorySubject; signedPrice?: boolean;
}) {
  const value = read(row);
  const display = value == null ? "暂无数据" : metric.unit === "points" ? `${signed.format(value * 100)} 个百分点`
    : metric.unit === "index" ? `${signedPrice ? signed.format(value) : format(value, "number")} 点`
    : metric.key === "space" ? `${format(value, "number")} 倍` : formatHistoryValue(value, metric.unit);
  return <MetricHistoryButton subject={history} metric={metric} className="-ml-1.5 whitespace-nowrap font-medium tabular-nums">
    {display}
  </MetricHistoryButton>;
}

function Readings({ metricsToShow, row, history }: {
  metricsToShow: readonly Metric[]; row: Observation; history: HistorySubject;
}) {
  return <dl className="grid gap-0.5 text-xs">
    {metricsToShow.map((metric) => <div key={metric.key} className="flex flex-wrap items-baseline gap-x-2">
      <dt className="text-muted-foreground">{metric.label}</dt><dd><Reading metric={metric} row={row} history={history} /></dd>
    </div>)}
  </dl>;
}

function PriceRange({ stop, candidate, target }: { stop: number; candidate: number; target: number }) {
  const low = Math.min(stop, candidate, target);
  const high = Math.max(stop, candidate, target);
  if (low === high) return null;
  const position = (value: number) => (value - low) / (high - low) * 100;
  const s = position(stop), p = position(candidate), t = position(target);
  return <div className="grid gap-1.5 px-1" role="img"
    aria-label={`结构失效价 ${format(stop, "number")} 点，收盘参考价 ${format(candidate, "number")} 点，50% 修复位 ${format(target, "number")} 点`}>
    <div className="relative h-2 rounded-full bg-muted" aria-hidden="true">
      {p > s ? <span className="absolute inset-y-0 bg-danger/25" style={{ left: `${s}%`, width: `${p - s}%` }} /> : null}
      {t > p ? <span className="absolute inset-y-0 bg-success/30" style={{ left: `${p}%`, width: `${t - p}%` }} /> : null}
      <span className="absolute top-0 h-3 -translate-x-1/2 -translate-y-0.5 border-l border-danger" style={{ left: `${s}%` }} />
      <span className="absolute top-0 h-3 -translate-x-1/2 -translate-y-0.5 border-l border-success" style={{ left: `${t}%` }} />
      <span className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-card bg-foreground"
        style={{ left: `${p}%` }} />
    </div>
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground" aria-hidden="true">
      <span className="text-danger">失效价</span><span>● 收盘参考价</span><span className="text-success">50% 修复位</span>
    </div>
  </div>;
}

function ConfirmationTrend({ result, history }: { result: Assessment; history: HistorySubject }) {
  const rows = result.observations.slice(-6);
  if (!rows.length) return null;
  const series = [metrics.breadth, metrics.breadthRequired, metrics.close, metrics.breakout];
  const plots: MetricPlotSeries[] = series.map(({ key, label, read, unit }, index) => ({
    id: key, name: label, unit, chart: "line",
    color: ["--primary", "--chart-4", "--chart-2", "--chart-4"][index],
    points: rows.map((row) => [row.day, read(row) ?? null]),
  }));
  return <Card asChild variant="flat" density="compact">
    <section aria-label="近期广度与收盘结构">
      <CardContent layout="grid" spacing="tight">
        <InlineGroup justify="between">
          <h4 className="text-sm font-semibold">近期广度与收盘结构</h4>
          <MetricChartButton title="右侧修复 · 广度与价格历史"
            initial={series.map(({ key, label, unit }) => ({ subject: history, metric: { key, label, unit } }))}>
            比较历史走势
          </MetricChartButton>
        </InlineGroup>
        <MetricSeriesChart compact tradingSessions label="广度修复与收盘突破"
          range={{ start: rows[0].day, end: rows.at(-1)!.day }} plots={plots} />
      </CardContent>
    </section>
  </Card>;
}

function NextSession({ result, access, registered }: {
  result: Assessment; access: BoardAccess; registered?: RegisteredStudy;
}) {
  const { latest } = result;
  const evidence = latest.diagnostics?.confirmation;
  const query = useQuery({
    queryKey: ["market-recovery-study", access.owner, registered?.projectId, registered?.versionId],
    queryFn: ({ signal }) => fetchRecoveryStudy(access.token, registered!.projectId, registered!.versionId, signal),
    enabled: Boolean(registered), retry: false,
  });
  const frozen = query.data?.result;
  const registeredSignal = frozen?.latest.day === latest.day && frozen.index === result.index && frozen.scope === result.scope
    ? frozen.episodes.flatMap(({ signals }) => signals).find((signal) => signal.variant === "full_confirmation"
      && todayChinaIsoDate(new Date(signal.formed_at)) === latest.day) : undefined;
  const cutoff = registeredSignal?.earliest_open ?? evidence?.next_open;
  return <Card variant="flat" density="compact">
    <CardContent layout="grid" spacing="tight">
      <InlineGroup justify="between">
        <h4 className="text-sm font-semibold">收盘候选与次日模拟入场</h4>
        {registeredSignal ? <StatusPill tone="ok">已登记同日收盘候选</StatusPill>
          : latest.gates.etf == null ? <StatusPill tone="degraded">ETF 证据待核验</StatusPill> : null}
      </InlineGroup>
      <p className="text-sm leading-relaxed text-muted-foreground">
        信号在收盘后确认。次一交易日按可成交报价模拟执行，并用滑点后的价格重查空间。价格超过 ETF 入场上限或开盘跌破结构失效价时，跳过模拟入场。
      </p>
      {registered && query.isPending ? <LoadingState inline>正在核对登记信号</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {cutoff ? <div className="flex flex-wrap items-baseline gap-x-2 text-xs">
        <span className="text-muted-foreground">{registeredSignal || evidence?.conditions_met ? "最早模拟时点" : "当日确认后的最早模拟时点"}</span>
        <span className="whitespace-nowrap tabular-nums">{formatChinaDateTime(cutoff)}</span>
      </div> : null}
      {registeredSignal?.symbol && registeredSignal.geometry ? <dl className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
        <div className="flex items-baseline gap-1.5"><dt>登记的 ETF</dt><dd className="tabular-nums">{instrumentLink(registeredSignal.symbol,undefined,"CN")}</dd></div>
        {registeredSignal.geometry.etf_maximum_entry != null ? <div className="flex items-baseline gap-1.5">
          <dt>ETF 模拟入场上限</dt><dd className="whitespace-nowrap tabular-nums">{formatHistoryValue(registeredSignal.geometry.etf_maximum_entry, "price")} 元</dd>
        </div> : null}
        {registeredSignal.geometry.etf_stop != null ? <div className="flex items-baseline gap-1.5">
          <dt>ETF 结构失效价</dt><dd className="whitespace-nowrap tabular-nums">{formatHistoryValue(registeredSignal.geometry.etf_stop, "price")} 元</dd>
        </div> : null}
      </dl> : latest.gates.etf == null ? <p className="text-xs text-muted-foreground">待登记 ETF 跟踪关系、成交额与可交易性等历史证据后核验。</p> : null}
      {registered ? <Button asChild variant="outline" size="sm" className="w-fit">
        <Link href={`/research/projects/${registered.projectId}?hypothesis=${registered.versionId}#hypotheses`}>查看登记研究与回放</Link>
      </Button> : null}
    </CardContent>
  </Card>;
}
