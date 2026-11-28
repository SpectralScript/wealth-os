import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/ui/feedback-state";
import { fetchRecoveryStudy, type RecoveryReview, type RecoveryStudyDetail } from "@/lib/api/research-judgments";
import { formatChinaDateTime } from "@/lib/time";

import { RecoveryEpisodes } from "./recovery-episodes";
import { recoveryNames } from "./recovery-plan-fields";
import { RecoveryReplay } from "./recovery-replay";
import type { JudgmentAccess } from "./research-evidence";

const states = { cash: "现金观察", observe: "条件观察", research: "研究候选", source_unavailable: "来源当前不可用" };
const phases = { PH0: "超跌形成", PH1: "抛压衰竭", PH2: "右侧修复", PH3: "修复延续" };
const gates: Record<string, string> = { drawdown: "深回撤", exhaustion: "创新低比例下降", breadth: "广度改善",
  breakout: "突破此前高点", participation: "价格上涨与成分参与", risk: "硬性风险审核", review: "基本面及风险复核" };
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
  const items = [
    ["60 日回撤 / 历史分位", `${percent(latest.drawdown60)} / ${percent(latest.percentile)}`],
    ["站上 20 日均线 / 五日变化", `${percent(latest.breadth20)} / ${points(latest.breadth_change5)}`],
    ["创新低 / 五日变化", `${percent(latest.new_low20)} / ${points(latest.new_low_change5)}`],
    ["上涨家数占比 / 指数当日收益", `${percent(latest.advance_ratio)} / ${percent(latest.index_return)}`],
    ["指数收盘 / 此前五日最高", `${decimal(latest.close)} / ${decimal(latest.previous_high5)}`],
    ["跌停占比 / 五日变化", `${percent(latest.limit_down_ratio)} / ${points(latest.limit_down_change5)}`],
    ["60 日趋势斜率（观察）", decimal(latest.slope60)],
  ];
  const counts = latest.samples;
  return <div className="flex min-w-0 flex-col gap-3">
    <p className="text-muted-foreground">{formatChinaDateTime(as_of)}（北京时间） · {study.result.index} · 持有对照 {holding_windows.join("、")} 日</p>
    <p className="text-muted-foreground">用此前 {policy?.percentile_sessions ?? 120} 个完整回撤样本估计分位，门槛 {percent(policy?.drawdown_percentile ?? 0.8)}。{study.review.scope === "D1" ? "广度使用历史时点全市场股票池。" : "广度使用历史时点行业成分股。"}</p>
    <dl className="grid gap-2 sm:grid-cols-2">{items.map(([label, value]) => <div key={label}>
      <dt className="text-muted-foreground">{label}</dt><dd className="tabular-nums">{value}</dd>
    </div>)}</dl>
    {counts ? <p className="text-muted-foreground">有效样本（广度 / 创新低 / 上涨）{counts.breadth_eligible} / {counts.low_eligible} / {counts.advance_eligible}，历史成分共 {counts.members} 只。</p> : null}
    <dl className="grid gap-2 sm:grid-cols-2">{Object.entries(latest.gates).map(([key, value]) =>
      <div className="flex flex-wrap items-center gap-2" key={key}><dt>{gates[key] ?? key}</dt><dd><Badge variant="outline">{decision(value)}</Badge></dd></div>)}</dl>
    <RecoveryEpisodes result={study.result} />
    {instruments.length ? <details><summary className="cursor-pointer font-medium">跟踪指数与 ETF 映射</summary>
      <ul className="mt-2 space-y-1">{instruments.map((item) => <li key={`${item.symbol}-${item.index}-${item.tracking_from}`}>{item.name} · {item.symbol} · 跟踪 {item.index} · 生效 {item.tracking_from}</li>)}</ul>
    </details> : null}
  </div>;
}

export function MarketRecoverySummary({ access, versionId, review }: { access: JudgmentAccess; versionId: string; review: RecoveryReview }) {
  const [open, setOpen] = useState(false);
  const query = useQuery({ queryKey: ["market-recovery-study", access.owner, access.id, versionId],
    queryFn: ({ signal }) => fetchRecoveryStudy(access.token, access.id, versionId, signal), enabled: open, retry: false });
  const current = query.data?.review ?? review;
  const unavailable = current.state === "source_unavailable";
  return <section aria-label="超跌修复" className="flex min-w-0 flex-col gap-3 border-t border-border pt-3 text-sm">
    <div className="flex flex-wrap items-center gap-2"><h4 className="font-semibold">{current.scope} · {recoveryNames[current.scope]}</h4>
      <Badge variant={unavailable ? "destructive" : "outline"}>{states[current.state]}</Badge>
      {current.phase ? <Badge variant="secondary">{current.phase} · {phases[current.phase]}</Badge> : null}
      <span className="text-muted-foreground">{current.name} · {current.observed_on}</span>
    </div>
    <div className="flex flex-wrap gap-2">
      <Button type="button" variant="outline" size="sm" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "收起修复研究" : "查看修复研究"}</Button>
      <Button asChild variant="outline" size="sm"><Link href={`/research/projects/${access.id}?evidence=${current.evidence_id}#evidence`}>核对时点来源</Link></Button>
    </div>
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
