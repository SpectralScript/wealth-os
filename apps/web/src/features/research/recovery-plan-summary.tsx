import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useState } from "react";

import { FactGrid } from "@/components/ui/fact-grid";
import { InlineGroup } from "@/components/layout/inline-group";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { MetricHistoryButton, type HistoryDataset, type HistoryMetric } from "@/features/metrics/metric-history";
import { metricPoints } from "@/features/metrics/metric-history-data";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/ui/feedback-state";
import { strategyDisplayCode } from "@/features/strategies/strategy-display";
import { fetchRecoveryStudy, type RecoveryReview, type RecoveryStudyDetail } from "@/lib/api/research-judgments";
import { formatChinaDateTime } from "@/lib/time";

import { recoveryPhaseLabel } from "./recovery-labels";
import { RecoveryEpisodes } from "./recovery-episodes";
import { recoveryNames } from "./recovery-plan-fields";
import { RecoveryReplay } from "./recovery-replay";
import { downloadResearchJson } from "./research-download";
import type { JudgmentAccess } from "./research-evidence";

const RecoveryPhaseChart = dynamic(() => import("./recovery-phase-chart").then((module) => module.RecoveryPhaseChart), { ssr: false });

const states = { cash: "现金观察", observe: "条件观察", research: "研究候选", source_unavailable: "来源当前不可用" };
const gates: Record<string, string> = { drawdown: "深回撤", exhaustion: "创新低比例下降", breadth: "广度改善",
  breakout: "突破此前高点", participation: "价格上涨与成分参与", risk: "硬性风险审核", review: "基本面及风险复核",
  scope_confirmation: "范围专项确认", prior_exhaustion: "此前已确认抛压衰竭", etf: "ETF 载体审核", space: "剩余修复空间" };
const ratio = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const signed = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2, signDisplay: "exceptZero" });
const price = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 4 });
const percent = (value: number | null | undefined) => value == null ? "待齐" : ratio.format(value);
const points = (value: number | null | undefined) => value == null ? "待齐" : `${signed.format(value * 100)} 个百分点`;
const decimal = (value: number | null | undefined) => value == null ? "待齐" : price.format(value);
const decision = (value: boolean | null) => value == null ? "待齐" : value ? "满足" : "未满足";

export function RecoveryDetail({ study }: { study: RecoveryStudyDetail }) {
  const { latest, as_of, holding_windows, instruments } = study.result;
  const policy = study.plan.policy;
  const diagnostics = latest.diagnostics;
  const history: HistoryDataset = {
    name: study.result.name, description: "随修复研究冻结的交易日观测", frequency: "日线",
    points: metricPoints(study.result.observations, (row) => row.day, (row) => {
      const { diagnostics } = row;
      return {
        close: row.close, slope60: row.slope60, previous_high5: row.previous_high5,
        breadth20: row.breadth20, breadth_change5: row.breadth_change5,
        new_low20: row.new_low20, new_low_change5: row.new_low_change5,
        advance_ratio: row.advance_ratio, index_return: row.index_return,
        limit_down_ratio: row.limit_down_ratio, limit_down_change5: row.limit_down_change5,
        drawdown: diagnostics ? diagnostics.signed_drawdown60 : row.drawdown60,
        drawdownPercentile: diagnostics ? diagnostics.lower_percentile : row.percentile,
        return10: diagnostics?.return10, return10Percentile: diagnostics?.return10_percentile,
        newLowMean: diagnostics?.new_low_mean3, newLowPeak: diagnostics?.prior_new_low_mean3_max,
        marketBreadthChange: diagnostics?.market_breadth_change5,
        residual10: diagnostics?.residual10, residualPercentile: diagnostics?.residual_percentile,
      };
    }),
  };
  const metric = (key: string, label: string, unit: HistoryMetric["unit"] = "percent", chart?: HistoryMetric["chart"]): HistoryMetric => ({ key, label, unit, chart });
  const items: [string, string, HistoryMetric?, HistoryMetric?][] = [
    ["60 日回撤 / 历史分位", diagnostics
      ? `${percent(diagnostics.signed_drawdown60)} / ${percent(diagnostics.lower_percentile)}`
      : `${percent(latest.drawdown60)} / ${percent(latest.percentile)}`, metric("drawdown", "60 日回撤", "percent", "area"), metric("drawdownPercentile", "回撤历史分位")],
    ["站上 20 日均线 / 五日变化", `${percent(latest.breadth20)} / ${points(latest.breadth_change5)}`, metric("breadth20", "站上 20 日均线的比例"), metric("breadth_change5", "广度五日变化", "points")],
    ["创新低 / 五日变化", `${percent(latest.new_low20)} / ${points(latest.new_low_change5)}`, metric("new_low20", "创新低比例"), metric("new_low_change5", "创新低五日变化", "points")],
    ["上涨家数占比 / 指数当日收益", `${percent(latest.advance_ratio)} / ${percent(latest.index_return)}`, metric("advance_ratio", "上涨家数占比"), metric("index_return", "指数当日收益")],
    ["指数收盘 / 此前五日最高", `${decimal(latest.close)} / ${decimal(latest.previous_high5)}`, metric("close", "指数收盘", "number"), metric("previous_high5", "此前五日最高", "number")],
    ["跌停占比 / 五日变化", `${percent(latest.limit_down_ratio)} / ${points(latest.limit_down_change5)}`, metric("limit_down_ratio", "跌停占比"), metric("limit_down_change5", "跌停占比五日变化", "points")],
    ["60 日趋势斜率（观察）", decimal(latest.slope60), metric("slope60", "60 日趋势斜率", "number")],
    ...(diagnostics ? ([
      ["10 日收益 / 历史分位", `${percent(diagnostics.return10)} / ${percent(diagnostics.return10_percentile)}`, metric("return10", "10 日收益"), metric("return10Percentile", "10 日收益历史分位")],
      ["创新低三日均值 / 此前五日峰值", `${percent(diagnostics.new_low_mean3)} / ${percent(diagnostics.prior_new_low_mean3_max)}`, metric("newLowMean", "创新低比例三日均值"), metric("newLowPeak", "创新低比例此前峰值")],
      ["全市场广度五日变化", points(diagnostics.market_breadth_change5), metric("marketBreadthChange", "全市场广度五日变化", "points")],
      ...(study.review.scope === "D2" ? ([
        ["行业十日残差 / 历史分位", `${percent(diagnostics.residual10)} / ${percent(diagnostics.residual_percentile)}`, metric("residual10", "行业十日残差"), metric("residualPercentile", "行业残差历史分位")],
        ["全市场近两日未创收盘新低", decision(diagnostics.market_no_new_low)],
      ] satisfies typeof items) : []),
    ] satisfies typeof items) : []),
  ];
  const counts = latest.samples;
  return <ContentLayout spacing="compact">
    <p className="text-muted-foreground">{formatChinaDateTime(as_of)}（北京时间） · {study.result.index} · 持有对照 {holding_windows.join("、")} 日</p>
    <p className="text-muted-foreground">用此前 {policy?.percentile_sessions ?? 120} 个完整回撤样本估计分位，{diagnostics ? "以较低分位识别深回撤。" : `门槛 ${percent(policy?.drawdown_percentile ?? 0.8)}。`}{study.review.scope === "D1" ? "新版核对宽基成分和全市场的广度共振。" : "广度使用历史时点行业成分股。"}</p>
    <FactGrid columns={2} className="gap-2">{items.map(([label, value, primary, comparison]) => <div key={label}>
      <dt className="text-muted-foreground">{label}</dt><dd className="tabular-nums">{primary ? <MetricHistoryButton subject={history} metric={primary} comparison={comparison}>{value}</MetricHistoryButton> : value}</dd>
    </div>)}</FactGrid>
    {counts ? <p className="text-muted-foreground">有效样本（广度 / 创新低 / 上涨）{counts.breadth_eligible} / {counts.low_eligible} / {counts.advance_eligible}，历史成分共 {counts.members} 只。</p> : null}
    <FactGrid columns={2} className="gap-2">{Object.entries(latest.gates).map(([key, value]) =>
      <InlineGroup key={key}><dt>{gates[key] ?? key}</dt><dd><Badge variant="outline">{decision(value)}</Badge></dd></InlineGroup>)}</FactGrid>
    {diagnostics && study.result.episodes.length ? <RecoveryPhaseChart result={study.result} /> : null}
    <RecoveryEpisodes result={study.result} />
    <Button type="button" size="sm" variant="outline" className="w-fit" onClick={() =>
      downloadResearchJson(`修复研究-${study.result.index}-${study.review.observed_on}.json`, study)
    }>下载冻结研究</Button>
    {instruments.length ? <details><summary className="cursor-pointer font-medium">跟踪指数与 ETF 映射</summary>
      <ul className="mt-2 flex flex-col gap-1">{instruments.map((item) => <li key={`${item.symbol}-${item.index}-${item.tracking_from}`}>{item.name} · {item.symbol} · 跟踪 {item.index} · 生效 {item.tracking_from}</li>)}</ul>
    </details> : null}
  </ContentLayout>;
}

export function MarketRecoverySummary({ access, versionId, review }: { access: JudgmentAccess; versionId: string; review: RecoveryReview }) {
  const [open, setOpen] = useState(false);
  const query = useQuery({ queryKey: ["market-recovery-study", access.owner, access.id, versionId],
    queryFn: ({ signal }) => fetchRecoveryStudy(access.token, access.id, versionId, signal), enabled: open, retry: false });
  const current = query.data?.review ?? review;
  const unavailable = current.state === "source_unavailable";
  return <section aria-label="超跌修复" className="flex min-w-0 flex-col gap-3 border-t border-border pt-3 text-sm">
    <InlineGroup><h4 className="font-semibold">{strategyDisplayCode(current.scope)} · {recoveryNames[current.scope]}</h4>
      <Badge variant={unavailable ? "destructive" : "outline"}>{states[current.state]}</Badge>
      {current.phase ? <Badge variant="secondary">{recoveryPhaseLabel(current.phase)}</Badge> : null}
      <span className="text-muted-foreground">{current.name} · {current.observed_on}</span>
    </InlineGroup>
    <InlineGroup align="stretch">
      <Button type="button" variant="outline" size="sm" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "收起修复研究" : "查看修复研究"}</Button>
      <Button asChild variant="outline" size="sm"><Link href={`/research/projects/${access.id}?evidence=${current.evidence_id}#evidence`}>核对时点来源</Link></Button>
    </InlineGroup>
    {open ? <>
      {query.isPending ? <LoadingState>正在读取冻结的修复研究</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      {query.data ? <>
        {unavailable ? <Alert><AlertDescription>来源当前不可用。可查看冻结的历史记录。</AlertDescription></Alert> : null}
        <RecoveryDetail study={query.data} />
        {access.canManage && !unavailable ? <RecoveryReplay access={access} versionId={versionId} study={query.data} /> : null}
      </> : null}
    </> : null}
  </section>;
}
