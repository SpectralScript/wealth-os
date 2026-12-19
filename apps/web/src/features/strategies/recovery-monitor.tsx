"use client";

import { WorkspaceGroup } from "@/components/layout/page-layout";
import { ContentLayout } from "@/components/ui/content-layout";
import { DatePickerField } from "@/components/ui/date-picker-field";
import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useId, useState } from "react";

import { FactGrid } from "@/components/ui/fact-grid";
import { InlineGroup } from "@/components/layout/inline-group";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { Table, TableBody, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { readRecoveryMonitor } from "@/features/market/market-monitor-client";
import { firstIndicatorDate } from "@/features/metrics/indicator-timeline";
import { MetricHistoryButton, type HistoryMetric, type HistorySubject } from "@/features/metrics/metric-history";
import { recoveryPhaseLabel, recoveryTransitionReasons, type RecoveryTimelinePhase } from "@/features/research/recovery-labels";
import { fetchRecoveryRadar } from "@/lib/api/research-projects";
import { todayChinaIsoDate } from "@/lib/time";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { RecoveryConfirmationPanel } from "./recovery-confirmation-panel";
import { RecoveryExhaustionPanel } from "./recovery-exhaustion-panel";
import { RecoveryOversoldPanel } from "./recovery-oversold-panel";
import { RecoveryStageHistory } from "./recovery-stage-history";
import type { BoardAccess } from "./strategy-board-watch";

const MarketRecoverySummary = dynamic(() => import("@/features/research/recovery-plan-summary").then((mod) => mod.MarketRecoverySummary), {
  loading: () => <LoadingState inline>正在打开已登记研究</LoadingState>,
});

const market = "000985.CSI";
const broad = {
  [market]: "全 A 市场 · 中证全指",
  "000300.SH": "沪深 300",
  "000905.SH": "中证 500",
  "000852.SH": "中证 1000",
};

const actions: Record<RecoveryTimelinePhase, string> = {
  PH0: "记录超跌，等待抛压衰竭", PH1: "修复预警，观察广度和突破",
  PH2: "人工复核，核对次日 ETF 模拟成交", PH3: "跟踪反馈和动态保护",
  FAIL: "修复假设失效，核对退出风险", END: "本轮跟踪结束",
};
const tones: Record<RecoveryTimelinePhase, StatusTone> = {
  PH0: "degraded", PH1: "degraded", PH2: "ok", PH3: "ok", FAIL: "failed", END: "neutral",
};
type Monitor = OpenApiSchemas["RecoveryMonitorRead"];
type Assessment = NonNullable<Monitor["result"]>;
type Observation = Assessment["latest"];

const number = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const points = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2, signDisplay: "exceptZero" });

function phaseOf(result: Assessment | null | undefined) {
  const episode = result?.episodes.at(-1);
  const point = episode?.timeline?.at(-1);
  if (!episode || !point) return undefined;
  if (point.day === result?.latest.day || ["observing", "confirmed", "continued"].includes(episode.state)) return point;
}

function useMonitor(access: BoardAccess, symbol: string, asOf: string, enabled = true) {
  return useQuery({
    queryKey: ["recovery-monitor", access.owner, symbol, asOf],
    queryFn: ({ signal }) => readRecoveryMonitor(access.token, symbol, signal, asOf),
    enabled, staleTime: 120_000, refetchInterval: asOf ? false : 180_000, retry: false,
  });
}

export function RecoveryMonitor({ access, scope, target, onTargetChange }: {
  access: BoardAccess; scope: "D1" | "D2"; target: string; onTargetChange: (target: string) => void;
}) {
  const label = useId();
  const [asOf, setAsOf] = useState("");
  const [stageTab, setStageTab] = useState("PH0");
  const symbol = scope === "D1" && !Object.hasOwn(broad, target) ? market : target || market;
  const selected = useMonitor(access, symbol, asOf);
  const marketQuery = useMonitor(access, market, asOf, symbol !== market);
  const radar = useQuery({
    queryKey: ["market-recovery-radar", access.owner, scope],
    queryFn: ({ signal }) => fetchRecoveryRadar(access.token, scope, signal),
    staleTime: 60_000, retry: false,
  });
  const data = selected.data;
  const result = data?.result;
  const last = result?.latest;
  const saved = radar.data?.items.find(({ review }) => review.index === symbol && review.state !== "source_unavailable"
    && (!asOf || (last && review.observed_on <= last.day)));
  const registered = radar.data?.items.find(({ review }) =>
    review.index === symbol && review.state === "research" && review.observed_on === last?.day);
  const history: HistorySubject | null = result ? {
    scope: "recovery", kind: "index", symbol, name: result.name, asOf: result.latest.day,
  } : null;
  const marketResult = (symbol === market ? data : marketQuery.data)?.result;
  const current = phaseOf(result);
  return <WorkspaceGroup aria-label="修复监测与历史">
    <Card asChild>
      <section aria-labelledby={label}>
        <CardHeader>
          <InlineGroup justify="between">
            <CardTitle asChild><h2 id={label}>超跌修复阶段监测</h2></CardTitle>
            <Button asChild size="sm" variant="outline"><a href="#strategy-watch">查看 ETF 跟踪标的</a></Button>
          </InlineGroup>
          <CardDescription>按收盘核对超跌条件和修复进展。</CardDescription>
        </CardHeader>
        <CardContent layout="stack">
          <InlineGroup align="end" spacing="default">
            {scope === "D1" ? <FieldGroup layout="filters" className="max-w-xs sm:w-64 sm:grid-cols-1 lg:grid-cols-1">
              <SelectField label="监测指数" options={broad} value={symbol} onChange={onTargetChange} />
            </FieldGroup> : <div className="flex flex-wrap items-center gap-2 pb-1">
              <span className="text-sm font-medium">{target ? (data?.name ?? target) : "当前查看全 A 市场"}</span>
              <Button asChild size="sm" variant="outline"><Link href="#recovery-market-fit">切换行业</Link></Button>
            </div>}
            <FieldGroup layout="filters" className="max-w-48 sm:grid-cols-1 lg:grid-cols-1">
              <DatePickerField label="观察日期" id={`${label}-as-of`} aria-label="观察日期" placeholder="最新收盘日"
                value={asOf || last?.day || ""} onChange={setAsOf} minDate={firstIndicatorDate} maxDate={todayChinaIsoDate()} />
            </FieldGroup>
            {asOf ? <Button variant="outline" type="button" onClick={() => setAsOf("")}>回到最新</Button> : null}
          </InlineGroup>
          {symbol !== market ? <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
            <span className="font-medium">全 A 市场参照</span>
            {marketQuery.isPending ? <LoadingState inline>正在读取</LoadingState> : <StageStatus result={marketResult} />}
            {marketResult ? <span className="whitespace-nowrap tabular-nums text-muted-foreground">{marketResult.latest.day} 收盘</span> : null}
          </div> : null}
          {selected.isPending ? <LoadingState>正在计算修复阶段</LoadingState> : selected.isError
            ? <ApiErrorAlert error={selected.error} onRetry={() => void selected.refetch()} />
            : result && last && data && history ? <>
              <Card variant="inset" density="compact">
                <CardContent layout="grid" spacing="tight">
                  <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1" aria-live="polite">
                    <span className="text-sm font-semibold">{data.name}</span>
                    {asOf ? <span className="whitespace-nowrap text-xs font-medium text-primary">历史观察</span> : null}
                    <span className="whitespace-nowrap text-xs tabular-nums text-muted-foreground">{last.day} 收盘</span>
                    <StageStatus result={result} />
                    {last.gates.risk === false ? <StatusPill tone="failed">系统性风控否决新增候选</StatusPill> : null}
                    {data.status === "partial" ? <StatusPill tone="degraded">部分数据待核验</StatusPill> : null}
                  </div>
                  {asOf && asOf !== last.day ? <p className="text-xs text-muted-foreground">
                    所选日期 <span className="whitespace-nowrap tabular-nums">{asOf}</span> 无已收盘交易记录，显示此前最近一个交易日。
                  </p> : null}
                  {current ? <p className="text-pretty text-xs leading-relaxed text-muted-foreground">
                    <span className="whitespace-nowrap tabular-nums">{current.day}</span> · {actions[current.phase]}。{recoveryTransitionReasons[current.reason] ?? ""}
                  </p> : null}
                </CardContent>
              </Card>
              <Tabs value={stageTab} onValueChange={setStageTab} className="min-w-0">
                <TabsList aria-label="查看各阶段当日判定">
                  {(["PH0", "PH1", "PH2", "PH3"] as const).map((phase) =>
                    <TabsTrigger key={phase} value={phase}>{recoveryPhaseLabel(phase)}</TabsTrigger>)}
                </TabsList>
                <TabsContent value="PH0">
                  <RecoveryOversoldPanel result={result} history={history} />
                </TabsContent>
                <TabsContent value="PH1">
                  <RecoveryExhaustionPanel result={result} history={history} />
                </TabsContent>
                <TabsContent value="PH2">
                  <RecoveryConfirmationPanel result={result} history={history} access={access}
                    registered={registered ? { projectId: registered.project_id, versionId: registered.version_id } : undefined} />
                </TabsContent>
                <TabsContent value="PH3">
                  <RecoveryContinuation result={result} history={history} actual={current?.phase}
                    replayHref={saved ? `/research/projects/${saved.project_id}?hypothesis=${saved.version_id}#hypotheses` : undefined} />
                </TabsContent>
              </Tabs>
              <details className="min-w-0 border-t pt-3">
                <summary className="cursor-pointer text-sm font-medium">查看阶段及退出规则</summary>
                <Rules scope={scope} />
              </details>
            </> : <EmptyState title={data?.status === "unconfigured" ? "尚未配置行情数据源" : asOf ? "该日期暂无可核验的修复数据" : "暂无可核验的修复数据"}>
                <Button type="button" variant="outline" size="sm" onClick={() => void selected.refetch()}>重新读取</Button>
              </EmptyState>}
          {!result ? <details className="min-w-0 border-t pt-3">
            <summary className="cursor-pointer text-sm font-medium">查看阶段规则</summary>
            <Rules scope={scope} />
          </details> : null}
          {saved ? <details className="min-w-0 border-t pt-3">
            <summary className="cursor-pointer text-sm font-medium">查看已登记研究与回放</summary>
            <div className="mt-3 grid gap-3">
              <Button asChild size="sm" variant="outline" className="w-fit"><Link href={`/research/projects/${saved.project_id}?hypothesis=${saved.version_id}#hypotheses`}>打开研究项目</Link></Button>
              <MarketRecoverySummary key={saved.version_id} versionId={saved.version_id} review={saved.review}
                access={{ ...access, id: saved.project_id, canManage: access.canResearch }} />
            </div>
          </details> : null}
        </CardContent>
      </section>
    </Card>
    <Card asChild>
      <section id="recovery-phase-history" className="scroll-mt-24" aria-labelledby={`${label}-history`}>
        <CardHeader>
          <CardTitle asChild><h2 id={`${label}-history`}>修复阶段走势</h2></CardTitle>
          <CardDescription>按阶段为指数走势着色。向右拖动加载更早的行情与阶段，悬停查看当日状态。</CardDescription>
        </CardHeader>
        <CardContent layout="grid" spacing="compact">
          {result && last && data && history ? <>
            <RecoveryStageHistory key={`${symbol}:${last.day}`} subject={history} end={last.day}
              token={access.token} owner={access.owner} />
            <details className="min-w-0">
              <summary className="cursor-pointer text-sm font-medium">查看数据覆盖</summary>
              <div className="mt-2 grid gap-1 text-xs text-muted-foreground">
                <p>所选日的阶段判定使用 {data.price_sessions} 个交易日的行情。</p>
                {last.samples ? <p>20 日广度覆盖成分 <span className="whitespace-nowrap tabular-nums">{last.samples.breadth_eligible} / {last.samples.members}</span> 只。</p> : null}
                {data.membership_as_of ? <p>宽基成分采用各日最近的权重截面，所选日使用的截面为 <span className="whitespace-nowrap tabular-nums">{data.membership_as_of}</span>。</p> : null}
                {data.coverage === "index_members_pending" ? <p>该宽基的历史成分覆盖待核验，可查看上方全 A 市场参照。</p> : null}
              </div>
            </details>
            {result.episodes.length ? <details className="min-w-0">
              <summary className="cursor-pointer text-sm font-medium">查看最近事件的阶段变化</summary>
              <Table aria-label="最近修复事件阶段变化" scrollLabel="阶段变化横向滚动区">
                <TableColumns columns={["日期", "阶段", "变化依据"]} />
                <TableBody>{result.episodes.at(-1)?.timeline?.map((point) => <TableRow key={`${point.day}:${point.phase}`}>
                  <TableCell className="whitespace-nowrap tabular-nums">{point.day}</TableCell><TableCell>{recoveryPhaseLabel(point.phase)}</TableCell>
                  <TableCell>{recoveryTransitionReasons[point.reason] ?? "详见规则"}</TableCell>
                </TableRow>)}</TableBody>
              </Table>
            </details> : null}
          </> : selected.isPending ? <LoadingState>正在读取所选日的走势</LoadingState>
            : <EmptyState title="该日期暂无可绘制的阶段走势" />}
        </CardContent>
      </section>
    </Card>
  </WorkspaceGroup>;
}

function StageStatus({ result }: { result?: Assessment | null }) {
  const stage = phaseOf(result);
  return stage ? <StatusPill tone={tones[stage.phase]}>{recoveryPhaseLabel(stage.phase)}</StatusPill>
    : <StatusPill tone="neutral">{result?.latest.gates.drawdown === false ? "当前未达到超跌条件" : "阶段待核验"}</StatusPill>;
}

type StageMetric = HistoryMetric & { value: (row: Observation) => number | null | undefined };

const metrics = {
  close: { key: "close", label: "指数收盘", unit: "index", value: (row) => row.close },
  breadth: { key: "breadth", label: "20 日均线广度", unit: "percent", value: (row) => row.breadth20 },
  breadth5: { key: "breadth5", label: "广度五日变化", unit: "points", value: (row) => row.breadth_change5 },
  limitDown: { key: "limitDown", label: "跌停占比", unit: "percent", value: (row) => row.limit_down_ratio },
} satisfies Record<string, StageMetric>;

const stageRules = {
  PH1: "已有超跌事件，且连续两个交易日未刷新事件最低价。创新低比例三日均值较此前五日的非零峰值下降至少 40%。",
  PH2: "此前已确认抛压衰竭。广度五日改善至少 10 个百分点，且收盘突破此前五日最高价、剩余空间比至少 1.5。随后核对范围、风险与 ETF 可交易性。",
  PH3: "以 ETF 模拟成交日为第 1 日。第 3 日收盘须高于入场参考价，且前三日最高收盘须达到 +0.5R。反馈结果以模拟回放为准。",
} as const;

function RecoveryContinuation({ result, history, actual, replayHref }: {
  result: Assessment; history: HistorySubject; actual?: RecoveryTimelinePhase; replayHref?: string;
}) {
  const { latest } = result;
  return <Card asChild variant="inset" density="compact">
    <section aria-label={`${recoveryPhaseLabel("PH3")} · 判定面板`}>
      <CardContent layout="grid" spacing="compact">
        <InlineGroup justify="between">
          <CardTitle asChild><h3>{recoveryPhaseLabel("PH3")} · 判定面板</h3></CardTitle>
          {actual === "PH3" ? <StatusPill tone={tones.PH3}>当日阶段</StatusPill> : null}
        </InlineGroup>
        <p className="text-sm leading-relaxed text-muted-foreground">{stageRules.PH3}</p>
        <ContentLayout layout="grid" spacing="tight">
          <FactGrid columns={3} className="gap-2">
            {["ETF 模拟成交", "第 3 日收盘反馈", "前三日最高收盘达到 +0.5R"].map((condition) => <div key={condition} className="grid gap-1">
              <dt className="text-xs text-muted-foreground">{condition}</dt>
              <dd><StatusPill tone="degraded">待回放核验</StatusPill></dd>
            </div>)}
          </FactGrid>
          {replayHref ? <Button asChild size="sm" variant="outline" className="w-fit"><Link href={replayHref}>打开研究与回放</Link></Button> : null}
        </ContentLayout>
        <div className="grid gap-2 border-t pt-3">
          <h4 className="text-sm font-medium">当日参考指标</h4>
          <dl className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
            {Object.values(metrics).map(({ value, ...metric }) => {
              const reading = value(latest);
              return <div key={metric.key} className="min-w-0">
                <dt className="text-xs text-muted-foreground">
                  {metric.label}{metric.unit === "points" ? <span className="whitespace-nowrap">（百分点）</span> : null}
                </dt>
                <dd className="font-medium tabular-nums"><MetricHistoryButton subject={history} metric={metric} className="whitespace-nowrap">
                  {reading == null ? "暂无数据" : metric.unit === "percent" ? percent.format(reading)
                    : metric.unit === "points" ? points.format(reading * 100) : number.format(reading)}
                </MetricHistoryButton></dd>
              </div>;
            })}
          </dl>
        </div>
      </CardContent>
    </section>
  </Card>;
}

function Rules({ scope }: { scope: "D1" | "D2" }) {
  const rows = [
    ["PH0", "60 日回撤须为负且历史分位不高于 20%。10 日收益分位不高于 20% 和 20 日均线广度不高于 25% 须满足其一。分位使用此前 756 个交易日。"],
    ["PH1", `${stageRules.PH1}再次创新低退回超跌观察。`],
    ["PH2", stageRules.PH2],
    ["PH3", stageRules.PH3],
    ["FAIL", "按重大风险、结构失效、广度恶化与跌破 MA5、第三日反馈不足的顺序复核。收盘信号使用下一可成交时点模拟退出。"],
    ["END", `超跌观察第 15 日未确认即到期。成交后以 ${scope === "D1" ? 10 : 15} 个交易日为初始最长持有期，动态保护触发可提前结束；行业轮动机会另行研究。`],
  ] as const;
  return <div className="flex min-w-0 flex-col gap-3 pt-2 text-sm">
    <FactGrid columns={2} className="gap-2">{rows.map(([phase, rule]) => <div key={phase}>
      <dt className="font-medium">{recoveryPhaseLabel(phase)}</dt><dd className="leading-relaxed text-muted-foreground">{rule}</dd>
    </div>)}</FactGrid>
    <p className="text-muted-foreground">{scope === "D1"
      ? "宽基确认要求全 A 五日广度同步改善至少 5 个百分点。"
      : "行业在超跌阶段须处于 10 日残差历史最低 20%。确认时用事件开始前固定的市场回归参数，要求三日行业残差为正、全 A 近两日无 20 日收盘新低且五日广度不恶化，另需核对行业基本面。"}</p>
    <p className="text-muted-foreground">空间比用 50% 修复参考位至候选价的距离，除以候选价至结构失效价的距离。结构失效价为事件最低点减 0.5 倍 ATR14。次日模拟入场重新检查空间。</p>
    <p className="text-muted-foreground">以模拟入场参考价至初始失效价为 1R。达到 +1.5R 后启用最高收盘减 2 倍信号日 ATR 的保护，达到 +2R 后保护价至少抬至入场参考价。更新后的保护线从下一交易日使用。</p>
  </div>;
}
