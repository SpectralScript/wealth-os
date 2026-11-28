import Link from "next/link";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { TableCell, TableRow } from "@/components/ui/table";
import { DataTable } from "@/components/ui/data-table";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { MarketCoreFactors } from "./market-core-factors";
import { MarketMechanismContext } from "./market-mechanism-context";
import {
  formatMarketNumber, formatMarketPercent, marketLongTermNames, marketRiskTriggerNames, marketSentimentNames,
} from "./market-monitor-client";

type Snapshot = OpenApiSchemas["MarketEnvironmentRead"];
type State = OpenApiSchemas["MarketEnvironmentStateRead"];
type Route = OpenApiSchemas["MarketResearchRouteRead"];
type Evidence = OpenApiSchemas["MarketEnvironmentEvidenceRead"];

const marketNames: Record<State["market"], string> = {
  M0: "未知或混合", M1: "普涨牛市", M2: "结构性牛市",
  M3: "震荡市场", M4: "下跌后的反弹", M5: "持续下跌市场",
};
const rangeNames = { M3a: "活跃震荡", M3b: "缩量震荡", M3c: "高波动震荡" } as const;
const reboundNames = { decline: "下跌", exhaustion: "衰竭", repair: "修复", expansion: "扩散", fade: "衰退" } as const;
const crossCheckNames = { aligned: "趋势同向", divergent: "趋势分歧", mixed: "方向待确认", unknown: "数据待齐" } as const;
export const marketEnvironmentRuleNames: Record<string, string> = {
  slope60_positive: "Slope60 > 0", slope20_strong: "Slope20 > 0.10%/日", slope5_positive: "Slope5 > 0",
  ma_bullish: "MA20 > MA60", quality: "R²20 ≥ 0.50", breadth20_strong: "B20 ≥ 60%",
  breadth60_strong: "B60 ≥ 55%", advance5_strong: "AR5 ≥ 55%", breadth_not_contracting: "B20 近 5 日未收缩超过 10 个百分点", industries_rising: "上涨行业占比 ≥ 60%",
  not_broad: "普涨条件未成立", sector_leader: "行业绝对收益、超额、斜率、广度、排名及成交占比同时达标",
  slope20_flat: "|Slope20| ≤ 0.10%/日", r2_low: "R²20 < 0.40", er_low: "ER20 < 0.30",
  breadth_balanced: "B20 在 40%–60%", ma_crosses: "近 20 日 MA5 与 MA20 交叉至少两次",
  sector_rotation: "前五行业日均换入比例 ≥ 40%", no_leaders: "行业覆盖充分且无确认主线",
  prior_weakness: "此前 Slope20 或 Slope60 持续为负", prior_drawdown: "此前 20 日或 60 日最大回撤达到 8%",
  slope_reversal: "Slope5 近期由负转正且当前为正", acc_positive: "ACC > 0",
  breadth_repair: "B20 较 5 日前增加 ≥ 10 个百分点", advancing: "AR5 > 55%",
  fewer_new_lows: "新低占比较 5 日前减少 ≥ 2 个百分点", sector_repair: "至少两个行业出现内部共同修复",
  volume_support: "近 3 日至少两日等权上涨且成交额比率 ≥ 0.9",
  slope60_negative: "Slope60 < 0", slope20_negative: "Slope20 < 0", slope5_weak: "Slope5 为负或反复修复失败",
  breadth20_weak: "B20 < 40%", breadth60_weak: "B60 < 40%",
  new_lows_rising: "新低占比连续上升或位于历史高位", premium_weak: "昨日涨停股溢价偏弱或持续恶化",
};
const swingStates: Record<State["swing"], string> = {
  broad_up: "普涨", structural_up: "结构性上涨", range: "震荡", rebound: "反弹", down: "下跌", unknown: "方向未确认",
};
const riskStates: Record<State["risk"], string> = {
  low: "低风险", normal: "正常风险", high: "高风险", veto: "风险否决", unknown: "证据不足",
};
const groupNames: Record<State["missing"][number], string> = {
  trend: "趋势方向", quality: "趋势质量", breadth: "市场广度", activity: "成交活跃度",
  structure: "板块结构", sentiment: "短线情绪", risk: "市场风险",
};
const strategyNames: Record<Route["candidates"][number], string> = {
  A: "强势波段", B: "主升浪", C: "超跌反弹", D: "情绪超短", E: "事件驱动",
};
const percentage = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const ratio = (value: number | null) => value == null ? "—" : percentage.format(value);

export function MarketEnvironmentState({ data, pending, error, retry }: {
  data?: Snapshot;
  pending: boolean;
  error: boolean;
  retry: () => void;
}) {
  const state = !error ? data?.state : null;
  const dailyMarket = state?.transition?.daily ?? state?.market;
  return (
    <section aria-labelledby="market-state-title" className="min-w-0">
      <Card>
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-2 px-4 py-3">
          <CardTitle asChild className="text-base"><h2 id="market-state-title" className="scroll-mt-24">市场状态与策略路由</h2></CardTitle>
          {data?.trade_date && state ? <div className="flex flex-wrap items-center gap-2">
            <time dateTime={data.trade_date} className="text-xs text-muted-foreground">{data.trade_date} 收盘</time>
            <Button asChild variant="ghost" size="sm"><a href="#market-opportunity-title">策略机会</a></Button>
          </div> : null}
        </CardHeader>
        <CardContent className="grid min-w-0 gap-4 px-4 pb-4 pt-0">
          {!state ? (
            pending || data?.status === "loading" ? <div role="status"><LoadingState>正在汇集同一交易日的市场证据…</LoadingState></div> :
            data?.status === "unconfigured" ? <EmptyState title="TuShare 数据源尚未启用"
              action={<Button asChild variant="outline" size="sm"><Link href="/data/sources">查看数据源</Link></Button>} /> :
              <EmptyState title="暂时无法读取市场状态"
                action={<Button variant="outline" size="sm" onClick={retry}>重试</Button>} />
          ) : <>
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <h3 className="text-xl font-semibold tracking-tight">{state.range_state ? rangeNames[state.range_state] : marketNames[state.market]}</h3>
              <span className="text-sm font-medium text-muted-foreground">{state.range_state ?? state.market}</span>
              {state.core_factors?.quality_passed === false ?
                <Badge variant="outline">P0 质量门槛未通过</Badge> :
                state.reason === "confirmed" && state.matches.length > 1 ?
                  <span className="text-sm text-muted-foreground">
                    命中 {state.matches.join("、")}，当日按优先级采用 {dailyMarket}
                  </span> :
                state.reason === "conflict" ?
                <span className="text-sm text-muted-foreground">同时符合 {state.matches.map((code) => marketNames[code]).join("、")}</span> :
                state.reason === "missing" ? <span className="text-sm text-muted-foreground">分类证据有缺口</span> :
                state.reason === "undecided" ? <span className="text-sm text-muted-foreground">各维度尚未形成一致方向</span> : null}
            </div>
            <RouteSummary state={state} />
            <dl className="grid grid-cols-2 gap-x-4 gap-y-4 border-y py-3 lg:grid-cols-4">
              <Layer label="L1 长期背景" period="60–250 日" value={marketLongTermNames[state.long_term]} />
              <Layer label="L2 中短期环境" period="5–60 日" value={swingStates[state.swing]} />
              <Layer label="L3 短线情绪" period="1–5 日" value={state.sentiment ? marketSentimentNames[state.sentiment] : "证据不足"} />
              <Layer label="L4 独立风险" value={riskStates[state.risk]} />
            </dl>
            {state.transition ? <TransitionSummary transition={state.transition} active={state.market} /> : null}
            {data ? <MarketMechanismContext data={data} /> : null}
            {state.rebound_stage ? <p className="text-sm">
              <span className="text-muted-foreground">反弹阶段 · </span>
              <strong className="font-medium">{reboundNames[state.rebound_stage]}</strong>
              {state.evidence.repair_sectors?.length ? <span className="text-muted-foreground">
                {" · "}{state.evidence.repair_sectors.join("、")}
              </span> : null}
            </p> : null}
            {state.evidence.leaders.length ? <div className="flex flex-wrap items-center gap-2 text-sm">
              <span className="text-muted-foreground">
                {dailyMarket === "M5" ? "下跌市中的局部强势行业" : "确认走强的行业"}
              </span>
              {state.evidence.leaders.map((item) => <Badge key={item.symbol} variant="outline">
                {item.name} {formatMarketPercent(item.return20)}
              </Badge>)}
            </div> : null}
            {state.missing.length ? <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
              <span className="text-muted-foreground">证据缺口 · {state.missing.map((group) => groupNames[group]).join("、")}</span>
              <Button variant="link" size="sm" className="h-auto p-0" onClick={retry}>重新读取</Button>
            </div> : null}
            {state.core_factors ? <MarketCoreFactors data={state.core_factors} /> : null}
            <EvidenceDetails evidence={state.evidence} crossCheck={state.cross_check}
              hasCoreFactors={state.core_factors != null} />
            <RuleDetails checks={state.checks} />
          </>}
        </CardContent>
      </Card>
    </section>
  );
}

function Layer({ label, period, value }: { label: string; period?: string; value: string }) {
  return <div className="min-w-0">
    <dt className="text-xs text-muted-foreground">{label}{period ? <span className="block">{period}</span> : null}</dt>
    <dd className="mt-1 text-base font-semibold">{value}</dd>
  </div>;
}

function TransitionSummary({ transition, active }: {
  transition: NonNullable<State["transition"]>; active: State["market"];
}) {
  const { candidate, candidate_days, confirmation_days, reason } = transition;
  return <div className="grid gap-2 text-sm">
    {transition.daily !== active || reason !== "stable" ? <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
      {transition.daily !== active ? <span className="text-muted-foreground">
        当日判定 · {transition.daily} {marketNames[transition.daily]}
      </span> : null}
      {candidate ? <Badge variant="secondary">{candidate} {marketNames[candidate]} · {candidate_days}/{confirmation_days} 个收盘日</Badge> : null}
      {reason === "hysteresis" ? <span className="font-medium">B20 处于迟滞区间，维持普涨</span> : null}
      {reason === "confirmed" ? <span className="font-medium">{transition.previous} → {active}，已确认</span> : null}
      {reason === "missing" ? <span className="text-muted-foreground">当日证据不足，连续确认已中断</span> : null}
    </div> : null}
    <details>
      <summary className="cursor-pointer text-muted-foreground">状态转换规则</summary>
      <p className="mt-2 text-muted-foreground">
        候选连续满足 {confirmation_days} 个收盘日后生效。普涨进入要求 B20 ≥ {ratio(transition.broad_entry_breadth20)}。
        其余普涨条件仍满足时，B20 降至 {ratio(transition.broad_exit_breadth20)} 才进入退出确认。
        重大风险当天覆盖研究路由。
      </p>
    </details>
  </div>;
}

function RouteSummary({ state }: { state: State }) {
  const { route } = state;
  const reasons = state.risk_triggers.map((key) => marketRiskTriggerNames[key]).filter(Boolean);
  if (route.mode === "blocked") return <Alert variant="destructive">
    <AlertTitle>风险否决 · 暂停研究路由</AlertTitle>
    {reasons.length ? <AlertDescription>{reasons.join("、")}</AlertDescription> : null}
  </Alert>;
  if (route.mode === "pending") {
    const riskUnknown = state.risk === "unknown";
    const confirming = state.transition?.reason === "confirming";
    const evidenceMissing = state.transition?.reason === "missing";
    return <Alert>
      <AlertTitle>{riskUnknown ? "风险证据待齐" : confirming ? "候选状态待确认" : evidenceMissing ? "市场证据待齐" : "研究路由待刷新"}</AlertTitle>
      <AlertDescription>{riskUnknown ? "关键风险数据核齐后恢复研究路由判断。" :
        confirming ? "达到连续确认天数后再评估候选策略。" :
        evidenceMissing ? "等待收盘证据核齐后再判断研究路由。" : "正在核验最新收盘状态。"}</AlertDescription>
    </Alert>;
  }
  if (route.mode === "observe") return <p className="text-sm font-medium">
    {state.market === "M5" || state.range_state === "M3b" ? "策略路由 · 空仓观察" : "策略路由 · 观察"}
  </p>;
  if (state.range_state === "M3c") return <Alert>
    <AlertTitle>高波动震荡 · 风险复核</AlertTitle>
    <AlertDescription>当前路由为空，维持观察。</AlertDescription>
  </Alert>;
  return <div className="flex flex-wrap items-center gap-2 text-sm">
    <span className="font-medium">{route.mode === "review" ? "高风险 · 先复核" : "优先研究"}</span>
    {(route.mode === "research" ? route.allowed : route.candidates).map((code) => <Badge key={code} variant="secondary">{code} {strategyNames[code]}</Badge>)}
    {state.market === "M3" ? <span className="text-muted-foreground">也可空仓观察</span> : null}
    <Button asChild variant="link" size="sm" className="h-auto p-0"><Link href="/quant/strategies">策略目录</Link></Button>
  </div>;
}

function EvidenceDetails({ evidence, crossCheck, hasCoreFactors }: {
  evidence: Evidence; crossCheck: State["cross_check"]; hasCoreFactors: boolean;
}) {
  const coreEntries = [
    ["等权 Slope5 / 20 / 60", [evidence.slope5, evidence.slope20, evidence.slope60].map(formatMarketPercent).join(" / ")],
    ["R²20 / ER20", [evidence.r2_20, evidence.er20].map((value) => formatMarketNumber(value)).join(" / ")],
    ["MA20 / MA60 以上个股占比", [evidence.breadth20, evidence.breadth60].map(ratio).join(" / ")],
    ["5 日平均上涨家数占比", ratio(evidence.advance_ratio5)],
    ["MA20 广度较 5 日前变化", evidence.breadth_change5 === null ? "—" : `${formatMarketNumber(100 * evidence.breadth_change5, true)} 个百分点`],
    ["当日成交额 / 此前 20 日均值", evidence.vr20 === null ? "—" : `${formatMarketNumber(evidence.vr20)} 倍`],
  ] as const;
  const entries = [
    ["全市场等权 60 / 120 / 250 日收益", [evidence.return60, evidence.return120, evidence.return250].map(formatMarketPercent).join(" / ")],
    ...(!hasCoreFactors ? coreEntries : []),
    ["中证全指 Slope20 / 60", [evidence.weighted_slope20, evidence.weighted_slope60].map((value) => formatMarketPercent(value ?? null)).join(" / ")],
    ["宽基交叉检查", crossCheck ? crossCheckNames[crossCheck] : "—"],
    ["等权 MA20 / MA60", [evidence.ma20, evidence.ma60].map((value) => formatMarketNumber(value ?? null)).join(" / ")],
    ["ACC", formatMarketPercent(evidence.acc ?? null)],
    ["近 20 日均线交叉次数", evidence.ma_crosses20 ?? "—"],
    ["前期 20 日或 60 日最大回撤", formatMarketPercent(evidence.previous_drawdown ?? null)],
    ["新低占比较 5 日前变化", evidence.low_change5 == null ? "—" : `${formatMarketNumber(100 * evidence.low_change5, true)} 个百分点`],
    ["行业前五日均换入比例", ratio(evidence.sector_turnover ?? null)],
    ["昨日涨停股溢价 / 正收益占比", `${formatMarketPercent(evidence.premium ?? null)} / ${ratio(evidence.premium_positive ?? null)}`],
    ["20 日新高与新低占比差", formatMarketPercent(evidence.high_low_balance20)],
    ["近 20 日上涨行业占比", evidence.rising_industry_ratio == null ? "—" : `${ratio(evidence.rising_industry_ratio)}（${evidence.covered_industries} 个行业）`],
  ] as const;
  return <details className="text-sm">
    <summary className="cursor-pointer font-medium">分类依据</summary>
    <dl className="mt-3 grid gap-x-6 gap-y-2 sm:grid-cols-2 xl:grid-cols-3">
      {entries.map(([label, value]) => <div key={label} className="min-w-0">
        <dt className="text-xs text-muted-foreground">{label}</dt>
        <dd className="font-medium tabular-nums">{value}</dd>
      </div>)}
    </dl>
    {evidence.leaders.length ? <IndustryEvidence leaders={evidence.leaders} /> : null}
  </details>;
}

function IndustryEvidence({ leaders }: { leaders: Evidence["leaders"] }) {
  return <div className="mt-3">
    <DataTable aria-label="强势行业证据" rows={leaders}
      columns={[
        { label: "行业", value: r => r.name },
        { label: "20 日收益", value: r => r.return20, className: "text-right" },
        { label: "超额收益", value: r => r.relative20 },
        { label: "Slope20", value: r => r.slope20 },
        { label: "成分 B20", value: r => r.above_ma20, className: "text-right" },
        { label: "前五持续率", value: r => r.top5_persistence },
        { label: "成交占比变化", value: r => r.amount_share_change5, className: "text-right" },
      ]}>
      {(shown) => shown.map((row) => <TableRow key={row.symbol}>
          <TableCell className="whitespace-nowrap">{row.name}</TableCell>
          {[formatMarketPercent(row.return20), formatMarketPercent(row.relative20),
            formatMarketPercent(row.slope20 ?? null), ratio(row.above_ma20), ratio(row.top5_persistence),
            row.amount_share_change5 == null ? "—" : `${formatMarketNumber(row.amount_share_change5 * 100, true)} 个百分点`,
          ].map((value, index) => <TableCell key={index} className="whitespace-nowrap text-right tabular-nums">{value}</TableCell>)}
        </TableRow>)}
    </DataTable>
  </div>;
}

function RuleDetails({ checks }: { checks: State["checks"] }) {
  if (!checks || !Object.keys(checks).length) return null;
  return <details className="text-sm">
    <summary className="cursor-pointer font-medium">量化规则核对</summary>
    <p className="my-2 text-muted-foreground">首版研究参数。产业催化可到<Link href="/research/hypotheses" className="underline underline-offset-2">研究假设</Link>核对证据。</p>
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      {Object.entries(checks).map(([code, group]) => <Card key={code}>
        <CardHeader className="px-3 py-2">
          <CardTitle asChild className="text-sm"><h4>{code} {marketNames[code as State["market"]]}</h4></CardTitle>
        </CardHeader>
        <CardContent className="px-3 pb-3 pt-0">
          <dl className="grid gap-2">
            {Object.entries(group).map(([key, pass]) => <div key={key} className="flex items-start justify-between gap-2">
              <dt className="text-xs text-muted-foreground">{marketEnvironmentRuleNames[key]}</dt>
              <dd className="shrink-0 text-xs font-medium">{pass == null ? "待核验" : pass ? "满足" : "未达标"}</dd>
            </div>)}
          </dl>
          {code === "M2" ? <p className="mt-2 text-xs text-muted-foreground">
            行业标准为近 20 日正收益、较等权超额至少 5 个百分点、Slope20 为正、B20 至少 65%、10 日前五至少 6 次、成交占比较 5 日前持平或增加。
          </p> : null}
        </CardContent>
      </Card>)}
    </div>
  </details>;
}
