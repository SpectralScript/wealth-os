import { useId, type ReactNode } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Card, CardContent, CardTitle } from "@/components/ui/card";
import { StatusPill } from "@/components/ui/status-pill";
import { MetricHistoryButton, type HistoryMetric, type HistorySubject } from "@/features/metrics/metric-history";
import { recoveryPhaseLabel } from "@/features/research/recovery-labels";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { formatRecoveryReading as format, GatePill, RuleHelp, ThresholdScale, type Band, type PercentBand } from "./recovery-evidence-controls";

type Assessment = OpenApiSchemas["RecoveryAssessmentRead"];
const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const drawdownBands = {
  extreme: { to: 0.1, color: "bg-danger/30", label: "极端回撤", interval: "0%～10%", meaning: "处于自身历史最深的一成回撤区间。" },
  oversold: { to: 0.2, color: "bg-warning/35", label: "超跌区", interval: ">10% 且 ≤20%", meaning: "回撤较深，继续核对收益或市场广度。" },
  moderate: { to: 0.5, color: "bg-primary/20", label: "一般调整", interval: ">20% 且 ≤50%", meaning: "处于历史较深的一半，尚未落入深回撤区。" },
  normal: { to: 1, color: "bg-muted", label: "非深回撤区", interval: ">50%", meaning: "回撤处于历史较浅的一半。" },
} satisfies Record<string, PercentBand>;
const breadthBands: PercentBand[] = [
  { to: 0.1, color: "bg-danger/30", label: "极端弱势", interval: "0%～10%", meaning: "至多一成有效成分站上各自的 20 日均线。" },
  { to: 0.25, color: "bg-warning/35", label: "大面积弱势", interval: ">10% 且 ≤25%", meaning: "至多四分之一有效成分站上均线，弱势覆盖较广。" },
  { to: 0.5, color: "bg-muted", label: "不足半数站上均线", interval: ">25% 且 <50%", meaning: "上涨趋势的覆盖面仍不足半数。" },
  { to: 0.8, color: "bg-primary/20", label: "至少半数站上均线", interval: "≥50% 且 <80%", meaning: "过半或恰好半数有效成分站上均线。" },
  { to: 1, color: "bg-success/25", label: "强势环境", interval: "≥80%", meaning: "至少八成有效成分站上均线，价格强势覆盖面较广。" },
];
const zBands = {
  extreme: { label: "极端下跌", interval: "≤−3", meaning: "负向收益达到下跌前波动尺度的 3 倍或以上。" },
  significant: { label: "显著下跌", interval: ">−3 且 ≤−2", meaning: "负向收益达到波动尺度的 2 倍。" },
  ordinary: { label: "普通下跌", interval: ">−2 且 ≤−1", meaning: "负向收益达到波动尺度的 1 倍。" },
  below_threshold: { label: "未达下跌提示线", interval: ">−1", meaning: "未触及 −1 的下跌强度提示线，区间也包括零值和正值。" },
} satisfies Record<string, Band>;

function partition(limit: number | null | undefined, low: string, high: string): PercentBand[] | undefined {
  if (limit == null) return;
  const boundary = format(limit);
  return [
    { to: limit, color: "bg-warning/35", label: low, interval: `≤${boundary}`,
      meaning: "落在设定的历史低分位区，满足这一项条件。" },
    { to: 1, color: "bg-muted", label: high, interval: `>${boundary}`,
      meaning: "高于该项门槛，未进入设定的历史低分位区。" },
  ];
}

function lowerTailBand(bands: readonly PercentBand[] | undefined, value: number | null | undefined) {
  return value == null ? undefined : bands?.find(({ to }) => value <= to);
}

function Value({ history, metric, value }: {
  history: HistorySubject; metric: HistoryMetric; value?: number | null;
}) {
  return <MetricHistoryButton subject={history} metric={metric} className="-ml-1.5 gap-1.5 whitespace-nowrap tabular-nums">
    {format(value, metric.unit === "number" ? "number" : "percent")}
  </MetricHistoryButton>;
}

function MetricGate({ label, history, metric, value, limit, passed, bands, current, details, note, thresholdNote }: {
  label: string; history: HistorySubject; metric: HistoryMetric; value?: number | null; limit?: number | null;
  passed?: boolean | null; bands?: readonly PercentBand[]; current?: PercentBand; details: string;
  note?: ReactNode; thresholdNote?: string;
}) {
  return <div className="grid min-w-0 grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 px-3 py-2.5 sm:px-4
      lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)_minmax(0,1.3fr)_6.25rem] lg:gap-x-5">
    <div className="col-span-2 col-start-1 row-start-1 min-w-0 lg:col-span-1">
      <div className="flex items-center gap-1 text-sm font-medium"><span className="text-pretty">{label}</span>
        <RuleHelp title={metric.label} details={details} bands={bands} current={current} />
      </div>
      {note ? <div className="flex min-w-0 flex-wrap items-baseline gap-x-2 gap-y-0.5 text-xs text-muted-foreground">{note}</div> : null}
    </div>
    <div className="col-start-1 row-start-2 flex min-w-0 flex-wrap items-baseline gap-x-2 lg:col-start-2 lg:row-start-1">
      <span className="text-xl font-semibold"><Value history={history} metric={metric} value={value} /></span>
      {current ? <span className="whitespace-nowrap text-xs font-medium text-muted-foreground">{current.label}</span> : null}
    </div>
    <div className="col-span-2 row-start-3 min-w-0 pb-0.5 lg:col-span-1 lg:col-start-3 lg:row-start-1">
      <ThresholdScale label={metric.label} value={value} limit={limit} bands={bands} />
    </div>
    <div className="col-start-2 row-start-2 flex flex-col items-end gap-1 lg:col-start-4 lg:row-start-1">
      <GatePill value={passed} />
      <span className="whitespace-nowrap text-xs tabular-nums text-muted-foreground">
        {limit == null ? "门槛待核验" : `门槛 ≤${format(limit)}`}
      </span>
      {thresholdNote ? <span className="whitespace-nowrap text-xs text-muted-foreground">{thresholdNote}</span> : null}
    </div>
  </div>;
}

function RuleGroup({ title, relation, children }: { title: string; relation: string; children: ReactNode }) {
  return <Card asChild variant="flat" density="flush">
    <div role="group" aria-label={title}>
      <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 border-b bg-muted/35 px-3 py-2 text-xs sm:px-4">
        <span className="whitespace-nowrap font-semibold text-primary">{relation}</span>
        <span>{title}</span>
      </div>
      <div className="divide-y">{children}</div>
    </div>
  </Card>;
}

export function RecoveryOversoldPanel({ result, history }: { result: Assessment; history: HistorySubject }) {
  const id = useId();
  const { latest } = result;
  const d = latest.diagnostics;
  const evidence = d?.oversold;
  const passed = latest.gates.drawdown;
  const recent = result.episodes.at(-1);
  const active = recent && ["observing", "confirmed", "continued"].includes(recent.state);
  const origin = recent && result.observations.find(({ day }) => day === recent.origin);
  const commonPeriod = evidence?.history_sessions;
  const rankMethod = `与该指数此前${commonPeriod == null ? "的有效历史" : ` ${commonPeriod} 个交易日`}比较，历史值小于或等于当日值的比例即为分位。当日排除在历史样本之外，样本不足时留空。`;
  const peakNote = d?.rolling_peak == null ? "" : `近 60 日最高收盘为 ${number.format(d.rolling_peak)} 点。`;
  const conclusion = passed === true ? "本日达到超跌观察条件" : passed === false ? "本日未达到超跌观察条件" : "本日证据待核验";
  const breadth = latest.breadth20;
  const breadthBand = breadth == null ? undefined
    : breadth >= 0.8 ? breadthBands[4] : breadth >= 0.5 ? breadthBands[3] : lowerTailBand(breadthBands, breadth);
  const returnBands = partition(evidence?.return_limit, "收益处于历史低位", "未进入历史低位");
  const residualBands = partition(evidence?.residual_limit, "行业独立弱势", "未进入历史低位");
  const drawdownBand = evidence?.drawdown_band ? drawdownBands[evidence.drawdown_band] : undefined;
  const zBand = evidence?.z10_band ? zBands[evidence.z10_band] : undefined;

  return <Card asChild variant="inset" density="compact">
    <section id="recovery-oversold" className="scroll-mt-24" aria-labelledby={id}>
      <CardContent layout="grid" spacing="compact">
        <InlineGroup justify="between">
          <CardTitle asChild><h3 id={id}>{recoveryPhaseLabel("PH0")} · 判定面板</h3></CardTitle>
          <p className="text-xs text-muted-foreground">本阶段仅用于超跌观察</p>
        </InlineGroup>
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1" aria-live="polite">
          <StatusPill tone={passed === true ? "ok" : passed === false ? "neutral" : "degraded"}>{conclusion}</StatusPill>
          <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
            <span className="inline-flex items-center gap-1.5"><span className="size-2 rounded-full bg-foreground" aria-hidden="true" />实测</span>
            <span className="inline-flex items-center gap-1.5"><span className="h-3 border-l border-dashed border-foreground" aria-hidden="true" />门槛</span>
          </div>
        </div>
        <div className="grid min-w-0 gap-2" role="group" aria-label="超跌形成条件">
          <RuleGroup relation="必须满足" title="回撤进入深度区间">
            <MetricGate label="DD60 回撤历史分位" history={history} metric={{ key: "drawdownRank", label: "DD60 历史分位", unit: "percent" }}
              value={d?.lower_percentile} limit={evidence?.drawdown_limit} passed={evidence?.drawdown_met}
              bands={Object.values(drawdownBands)} current={drawdownBand} thresholdNote="且回撤 <0%"
              details={`DD60 为当日收盘价除以近 60 个交易日最高收盘价再减 1。${peakNote}回撤为负且分位达到门槛时通过。${rankMethod}`}
              note={<>
                <span className="whitespace-nowrap">60 日回撤 <Value history={history} metric={{ key: "drawdown", label: "60 日高点回撤", unit: "percent", chart: "area" }} value={d?.signed_drawdown60} /></span>
                {evidence ? <span className="whitespace-nowrap">样本 {evidence.drawdown_samples} / {commonPeriod} 日</span> : null}
              </>} />
          </RuleGroup>
          <RuleGroup relation="同时满足其一" title="短期收益走弱或成分股普遍走弱">
            <MetricGate label="R10 收益历史分位" history={history} metric={{ key: "return10Rank", label: "R10 历史分位", unit: "percent" }}
              value={d?.return10_percentile} limit={evidence?.return_limit} passed={evidence?.return_met}
              bands={returnBands} current={lowerTailBand(returnBands, d?.return10_percentile)}
              details={`R10 为当日收盘价除以十个交易日前收盘价再减 1。${rankMethod}`}
              note={<>
                <span className="whitespace-nowrap">10 日收益 <Value history={history} metric={{ key: "return10", label: "10 日收益", unit: "percent" }} value={d?.return10} /></span>
                {evidence ? <span className="whitespace-nowrap">样本 {evidence.return_samples} / {commonPeriod} 日</span> : null}
              </>} />
            <MetricGate label="20 日均线广度" history={history} metric={{ key: "breadth", label: "20 日均线广度", unit: "percent" }}
              value={breadth} limit={evidence?.breadth_limit} passed={evidence?.breadth_met}
              bands={breadthBands} current={breadthBand}
              details="以收盘高于自身 20 日均线的股票数除以有效成分股数。广度越低，价格走弱的覆盖面越广。"
              note={latest.samples
                ? <span className="whitespace-nowrap">{latest.samples.above_ma20} / {latest.samples.breadth_eligible} 只有效成分站上均线</span>
                : "成分样本待核验"} />
          </RuleGroup>
          {result.scope === "D2" ? <RuleGroup relation="行业还需满足" title="独立于大盘的下跌">
            <MetricGate label="行业残差历史分位" history={history} metric={{ key: "residualRank", label: "行业残差历史分位", unit: "percent" }}
              value={d?.residual_percentile} limit={evidence?.residual_limit} passed={evidence?.residual_met}
              bands={residualBands} current={lowerTailBand(residualBands, d?.residual_percentile)}
              details={`先以形成期之前 120 个交易日估计行业与大盘的关系，再衡量过去 10 日中大盘因素无法解释的行业收益。${rankMethod}`} />
          </RuleGroup> : null}
        </div>
        <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-0.5 text-xs">
          <span className="inline-flex items-center gap-1 whitespace-nowrap font-medium">Z10 标准化跌幅
            <RuleHelp title="Z10 标准化跌幅" current={zBand} bands={Object.values(zBands)}
              details="Z10 用 10 日对数收益除以波动尺度。波动尺度为下跌开始前 60 个交易日的日对数收益标准差乘以 √10。该指标用于辅助观察下跌强度。" />
          </span>
          <Value history={history} metric={{ key: "returnZ", label: "10 日标准化下跌强度", unit: "number" }} value={d?.z10} />
          {zBand ? <span className="whitespace-nowrap text-muted-foreground">{zBand.label}</span> : null}
          <span className="whitespace-nowrap text-muted-foreground">辅助观察</span>
        </div>
        {recent ? <details className="min-w-0 border-t pt-2 text-xs">
          <summary className="cursor-pointer font-medium">{active ? "当前观察事件" : "最近结束事件"}<span className="ml-2 whitespace-nowrap font-normal tabular-nums text-muted-foreground">{recent.origin} 开始</span></summary>
          <dl className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-muted-foreground">
            {[
              ["记录低点", recent.repair_low == null ? "暂无数据" : `${number.format(recent.repair_low)} 点`],
              ...(origin ? [
                ["起点回撤", format(origin.diagnostics?.signed_drawdown60)],
                ["起点回撤分位", format(origin.diagnostics?.lower_percentile)],
                ["起点广度", format(origin.breadth20)],
                ...(result.scope === "D2" ? [["起点行业残差分位", format(origin.diagnostics?.residual_percentile)]] : []),
              ] : []),
            ].map(([label, value]) => <div key={label} className="flex items-baseline gap-1.5 whitespace-nowrap"><dt>{label}</dt><dd>{value}</dd></div>)}
          </dl>
        </details> : null}
      </CardContent>
    </section>
  </Card>;
}
