import { InlineGroup } from "@/components/layout/inline-group";
import { CardGrid } from "@/components/layout/page-layout";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { MetricChartButton, MetricHistoryButton, type HistorySubject } from "@/features/metrics/metric-history";
import { businessNumberLabel } from "@/lib/business-number";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { breadthSampleDescription, formatRegimeMetric, participationReadings, regimeMeasurements, repairReadings,
  stressReadings, trendReadings, type RegimeMetric } from "./market-regime-metrics";

type Regime = OpenApiSchemas["MarketRegimeV5Read"];
type Dimensions = OpenApiSchemas["RegimeDimensionsRead"];
type Status = readonly [label: string, tone: StatusTone];

const pending: Status = ["证据待齐", "neutral"];
const levels = {
  direction: {
    up: ["中短期同向上行", "ok"], down: ["中短期同向下行", "degraded"],
    flat: ["短期横盘", "neutral"], mixed: ["中短期方向分歧", "degraded"], unknown: pending,
  },
  breadth: {
    wide: ["上涨覆盖较广", "ok"], moderate: ["上涨覆盖中等", "neutral"],
    narrow: ["上涨覆盖偏窄", "degraded"], unknown: pending,
  },
  dispersion: { high: ["行业分化较大", "neutral"], low: ["行业分化较小", "neutral"], unknown: pending },
  persistence: {
    persistent: ["主线较稳定", "ok"], fast: ["轮动较快", "degraded"],
    mixed: ["行业排名稳定性分化", "neutral"], unknown: pending,
  },
  risk: {
    low: ["风险较低", "ok"], normal: ["风险正常", "neutral"], high: ["风险偏高 · 待复核", "degraded"],
    veto: ["风险否决 · 暂停新增", "failed"], unknown: ["风险证据待齐", "degraded"],
  },
  repair: {
    repairing: ["价格与广度正在修复", "ok"], exhaustion: ["抛压减弱 · 修复待确认", "degraded"],
    drawdown: ["深度回撤 · 衰竭待确认", "degraded"], no_deep_drawdown: ["近期未见深度回撤", "neutral"],
    unknown: pending,
  },
} as const satisfies { [Key in keyof Dimensions]: Record<Dimensions[Key], Status> };

type Readout = {
  name: string;
  status: Status;
  metrics: RegimeMetric[];
  chart: { label: string; keys: string[] };
  headlineKeys?: string[];
  subject?: "rotation";
  conclusion?: string;
  note?: string;
};

function dimensionReadouts(regime: Regime, risk?: Dimensions["risk"]): Readout[] {
  const { rotation: r, dimensions: d, indicator_readings: reading, thresholds } = regime;
  const items = regimeMeasurements(regime);
  const fit = thresholds.trend_fit;
  const flat = thresholds.sideways_rate20;
  const stress = thresholds.stress_percentile;
  const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
  return [
    { name: "方向", status: levels.direction[d?.direction ?? "unknown"], metrics: items.direction,
      conclusion: reading ? `20 日${trendReadings[reading.trend20]}。60 日${trendReadings[reading.trend60]}。` : undefined,
      note: fit != null && flat != null
        ? `折算日变化率在 ±${percent.format(flat)} 内视为方向偏弱。R² 达到 ${fit} 时，回归路径归为较平稳。` : undefined,
      chart: { label: "比较斜率与拟合优度", keys: ["trend20", "trend60", "r2", "r2_60"] } },
    { name: "广度", status: levels.breadth[d?.breadth ?? "unknown"], metrics: items.breadth,
      conclusion: reading ? participationReadings[reading.participation] : undefined,
      note: breadthSampleDescription,
      chart: { label: "对照四条广度曲线", keys: ["breadth5", "breadth20", "breadth60", "breadth120"] } },
    { name: "分化", status: levels.dispersion[d?.dispersion ?? "unknown"], subject: "rotation", metrics: items.dispersion,
      conclusion: `申万一级行业 · ${r.industries}${r.expected_industries == null ? "" : ` / ${r.expected_industries}`} 个有收益数据`,
      note: "行业样本齐全时计算离散度，结合下方的收益分布和前排留存观察。",
      chart: { label: "查看行业分化走势", keys: ["dispersion", "positive"] } },
    { name: "持续性", status: levels.persistence[d?.persistence ?? "unknown"], subject: "rotation", metrics: items.persistence,
      note: "留存率关注前排席位，Spearman 相关观察全体行业。两项同时较强时，主线相对稳定。",
      chart: { label: "比较留存与排名相关", keys: ["retention", "rankCorrelation"] } },
    { name: "风险", status: levels.risk[risk ?? d?.risk ?? "unknown"], metrics: items.risk,
      conclusion: reading ? stressReadings[reading.stress] : undefined,
      headlineKeys: reading?.stress === "both" ? ["volatilityPercentile", "drawdownPercentile"]
        : reading?.stress === "drawdown" ? ["limitDown", "drawdownPercentile"] : undefined,
      note: stress == null ? undefined : `达到 ${percent.format(stress)} 分位视为历史高位。新增研究机会以独立风控结果为准。`,
      chart: { label: "比较波动与回撤分位", keys: ["volatilityPercentile", "drawdownPercentile"] } },
    { name: "修复", status: levels.repair[d?.repair ?? "unknown"], metrics: items.repair,
      conclusion: reading ? repairReadings[reading.repair] : undefined,
      note: "创新低比例下降、广度回升和短期趋势转正共同支持修复判断。后续仍需观察价格和广度能否延续。",
      chart: { label: "对照回撤与修复信号", keys: ["drawdown", "newLowChange5", "breadthChange5", "trend5"] } },
  ];
}

export function MarketRegimeDimensions({ regime, tradeDate, compact = false, risk }: {
  regime: Regime; tradeDate?: string | null; compact?: boolean; risk?: Dimensions["risk"];
}) {
  const market: HistorySubject = { scope: "market", symbol: "all", name: "A 股市场", asOf: tradeDate ?? undefined };
  const rotation: HistorySubject = { ...market, scope: "rotation", name: "申万一级行业轮动" };
  const title = compact ? "market-dimensions-title" : "regime-dimensions-title";
  return <section aria-labelledby={title} className="grid min-w-0 gap-3">
    <InlineGroup justify="between">
      <h3 id={title} className="text-sm font-semibold">六维市场状态</h3>
      {compact ? <Button asChild size="sm" variant="outline"><a href="#v5-market-regime">查看完整判定</a></Button> : null}
    </InlineGroup>
    <CardGrid layout={compact ? "directory" : "pair"}>
      {dimensionReadouts(regime, risk).map(({ name, status: [label, tone], metrics, subject, note, conclusion, chart, headlineKeys }, index) => {
        const origin = subject === "rotation" ? rotation : market;
        const choices = metrics.map((measure) => ({ subject: origin, metric: measure }));
        const initial = chart.keys.flatMap((key) => choices.filter((item) => item.metric.key === key));
        const visibleMetrics = compact
          ? headlineKeys ? metrics.filter((item) => headlineKeys.includes(item.key)) : metrics.slice(0, 2)
          : metrics;
        return (
        <Card key={name} variant="flat" density="compact">
          <CardHeader className="flex-row flex-wrap items-center justify-between gap-x-2 gap-y-1 border-b bg-muted/25">
            <CardTitle asChild className="text-sm"><h4>{businessNumberLabel("MKT-DIM", index + 1, name)}</h4></CardTitle>
            <StatusPill tone={tone}>{label}</StatusPill>
          </CardHeader>
          <CardContent className="grid content-start gap-2">
            {conclusion ? <p className="text-sm font-medium">{conclusion}</p> : null}
            <dl className="grid gap-1.5 text-sm">
              {visibleMetrics.map((metric, metricIndex) => <div key={metric.key}
                className="grid min-w-0 grid-cols-[minmax(0,1fr)_max-content] items-baseline gap-x-2">
                <dt className="text-muted-foreground">
                  {metric.label}
                  {!compact ? <span className="block text-xs leading-5">{metric.description}</span> : null}
                </dt>
                <dd className="max-w-36 text-right tabular-nums">
                  <MetricHistoryButton subject={origin} metric={metric} className={metricIndex === 0 ? "font-semibold" : undefined}>
                    {formatRegimeMetric(metric, metric.key.startsWith("trend") || metric.key.startsWith("logTrend"))}
                  </MetricHistoryButton>
                  {metric.detail ? <span className="block text-xs text-muted-foreground">{metric.detail}</span> : null}
                </dd>
              </div>)}
            </dl>
            {note && !compact ? <p className="text-xs leading-relaxed text-muted-foreground">{note}</p> : null}
          </CardContent>
          {!compact ? <CardFooter><MetricChartButton initial={initial} choices={choices} title={chart.label}>
            {chart.label}
          </MetricChartButton></CardFooter> : null}
        </Card>
        );
      })}
    </CardGrid>
  </section>;
}
