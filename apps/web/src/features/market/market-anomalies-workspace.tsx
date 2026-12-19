"use client";

import { EventTracking, EventQuality } from "./event-tracking";
import { anomalyStage } from "./market-anomaly-evidence";
import { InlineGroup } from "@/components/layout/inline-group";
import { useRelations } from "@/features/signals/relations";
import { marksFor, useSignalJournal } from "@/features/signals/journal";
import { eventLink, weeklyReason, weeklyCode, weeklyName } from "@/features/signals/context";
import { EvidenceLink } from "@/features/signals/evidence-link";
import { useQuery } from "@tanstack/react-query";
import { useDeferredValue, useId, useRef, useState } from "react";

import { marketWorkspaces } from "@/components/layout/main-navigation";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import type { TableSort } from "@/components/ui/data-table";
import { FactGrid } from "@/components/ui/fact-grid";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectTrigger, SelectValue } from "@/components/ui/select";
import { StatusPill } from "@/components/ui/status-pill";
import { ValueTrack } from "@/components/visualization/value-track";
import { StockList } from "@/features/market/stock-list";
import { useSession } from "@/features/auth/session-context";
import { getJson } from "@/lib/api/core";
import { formatChinaDateTime } from "@/lib/time";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import { anomalyEvidenceSummary, anomalyPercent, anomalyRuleDescription, MarketAnomalyEvidence,
  type AnomalyProfile, type AnomalyRow, type AnomalyRule } from "./market-anomaly-evidence";
import { MarketBoardChoices, MarketBoardControls, MarketBoardInfo, MarketBoardResultsBar } from "./market-board-controls";
import { MarketBoardHeader, MarketBoardHighlights, MarketBoardName, MarketBoardNotice, MarketWorkspaceFrame } from "./market-board-layout";
import { MarketBoardChange, type MarketBoardColumn } from "./market-board-table";
import { formatMarketTurnover } from "./market-format";
import { formatMarketExcess, formatMarketNumber, formatMarketPercent } from "./market-monitor-client";
import { forecastUseful, MarketUptrendEvaluationPanel, type UptrendEvaluation } from "./market-uptrend-evaluation";
import { MarketVolumeIndustryRanking } from "./market-volume-industry-ranking";

type Snapshot = OpenApiSchemas["MarketAnomaliesRead"];
type SignalColumn = MarketBoardColumn<AnomalyRow>;
type Coverage = NonNullable<Snapshot["coverage"]>[AnomalyRow["scope"]];
type RuleGroup = { label: string; rules: AnomalyRule[] };
const closeViews = [{ value: "opportunities", label: "机会信号" }, { value: "all", label: "全部异动" }] as const;
const breakoutStages = [
  { value: "all", label: "全部阶段" },
  { value: "observation", label: "突破观察" },
  { value: "confirmed", label: "站稳确认" },
] as const;
const reboundStages = [
  { value: "all", label: "全部阶段" },
  { value: "observation", label: "反弹观察" },
  { value: "confirmed", label: "反弹确认" },
] as const;
const weeklyPullbackStages = [
  { value: "all", label: "全部阶段" },
  { value: "observation", label: "回踩观察" },
  { value: "confirmed", label: "反弹确认" },
] as const;
const uptrendPhases = [
  { value: "all", label: "全部阶段" },
  { value: "early", label: "稳涨初期" },
  { value: "established", label: "持续阶段" },
] as const;
type SignalStage = (typeof breakoutStages)[number]["value"] | (typeof uptrendPhases)[number]["value"];
const scopeLabels = { stock: "沪深 A 股", market: "市场板块", industry: "行业板块", theme: "题材板块", custom: "自定义板块" } as const;
const indexScopes = ["market", "industry", "theme", "custom"] as const;
const scopeOptions = { all: "全部标的", index: "板块", ...scopeLabels } as const;
type Scope = keyof typeof scopeOptions;
const trendLabels = { up: "上涨", down: "下跌", range: "震荡", mixed: "方向不明" } as const;
const families = {
  opportunity: "机会信号",
  limit: "涨跌停", price: "短线涨跌", structure: "突破与转向",
  volatility: "波动状态", session: "跳空与日内回转", liquidity: "成交额", relative: "相对市场",
} satisfies Record<AnomalyRule["family"], string>;
const defaultPageSize = 15;
const pageSizes = [15, 30, 50, 100];
const count = new Intl.NumberFormat("zh-CN");
const stockPercent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 }).format;

function profileForScope(scope: Scope): AnomalyProfile | null {
  if (scope === "all") return null;
  return scope === "stock" ? "stock" : "index";
}

function coverageText(coverage?: Coverage) {
  return coverage ? `${count.format(coverage.analyzed ?? 0)} / ${count.format(coverage.eligible ?? 0)}` : "—";
}

type Initial = {signal?: string; day?: string; batch?: string; symbol?: string};
export function MarketAnomaliesWorkspace({ initial = {} }: { initial?: Initial } = {}) {
  return <MarketWorkspaceFrame title={marketWorkspaces.anomalies.label} description="沪深 A 股与板块的盘后异动">
    <CloseMonitoring initial={initial} />
  </MarketWorkspaceFrame>;
}

function AnomalyRules({ baseline, groups, profile, earlyUptrend }: {
  baseline: string;
  groups: RuleGroup[];
  profile: AnomalyProfile | null;
  earlyUptrend?: AnomalyRule;
}) {
  return <MarketBoardInfo label="判断规则" title="异动判断规则" wide>
    <p>{baseline}</p>
    {groups.map((group) => <section key={group.label} className="grid gap-2 border-t border-border pt-2">
      <h3 className="text-sm font-semibold">{group.label}</h3>
      <dl className="grid gap-2">
        {group.rules.map((rule) => <div className="grid gap-1" key={rule.code}>
          <dt className="font-medium">{rule.label}</dt>
          {rule.code === "sustained_uptrend" && earlyUptrend ? <>
            <dd className="text-muted-foreground">初期 · {earlyUptrend.description}</dd>
            <dd className="text-muted-foreground">持续阶段 · {rule.description}</dd>
          </> : profile === null && rule.index_description ? <>
            <dd className="text-muted-foreground">个股 · {rule.description}</dd>
            <dd className="text-muted-foreground">板块 · {rule.index_description}</dd>
          </> : <dd className="text-muted-foreground">{anomalyRuleDescription(rule, profile)}</dd>}
        </div>)}
      </dl>
    </section>)}
  </MarketBoardInfo>;
}

function ScanCoverage({ data }: { data: Snapshot }) {
  const title = data.updated_at ? `更新于 ${formatChinaDateTime(data.updated_at)}` : undefined;
  const indexCoverage = indexScopes.flatMap((key) => data.coverage?.[key] ? [data.coverage[key]] : []);
  const boards = indexCoverage.length ? indexCoverage.reduce<{ analyzed: number; eligible: number }>((total, entry) => ({
    analyzed: total.analyzed + (entry.analyzed ?? 0), eligible: total.eligible + (entry.eligible ?? 0),
  }), { analyzed: 0, eligible: 0 }) : undefined;
  const progress = (value?: Coverage) => value?.eligible ? (value.analyzed ?? 0) / value.eligible : null;
  const scopes: { label: string; value: string }[] = (Object.keys(scopeLabels) as AnomalyRow["scope"][]).flatMap((scope) => {
    const coverage = data.coverage?.[scope];
    return coverage ? [{ label: scopeLabels[scope], value: `${coverageText(coverage)}${coverage.pending ? ` · 待核 ${count.format(coverage.pending)}` : ""}` }] : [];
  });
  const showStockCoverage = Boolean(data.coverage?.stock?.eligible);
  return <Card className="overflow-hidden">
    <MarketBoardHeader title="扫描概览" meta={title} actions={<>
      <StatusPill tone={data.status === "ready" ? "ok" : data.status === "partial" ? "degraded" : "neutral"}>
        {data.status === "ready" ? "扫描完成" : data.status === "partial" ? "部分标的数据不足" : "正在扫描"}
      </StatusPill>
      <MarketBoardInfo label="扫描覆盖" wide>
        <p className="text-muted-foreground">标的覆盖按已分析 / 应分析计。停牌和历史窗口不足会影响部分规则的覆盖。</p>
        {scopes.length ? <FactGrid facts={scopes} className="border-t border-border pt-2 sm:grid-cols-2" /> : null}
        <FactGrid className="border-t border-border pt-2 sm:grid-cols-2" facts={[
          { label: "限价历史", value: `${data.limit_days ?? 0} / 61 日` },
          { label: "限价核验", value: `${count.format(data.limit_analyzed ?? 0)} / ${count.format(data.limit_eligible ?? 0)} 只` },
          ...(showStockCoverage ? [
            { label: "个股盘内形态", value: `${count.format(data.stock_session_analyzed ?? 0)} 只` },
            { label: "个股成交额", value: `${count.format(data.stock_amount_analyzed ?? 0)} 只` },
            { label: "个股波动", value: `${count.format(data.stock_volatility_analyzed ?? 0)} 只` },
            { label: "个股圆弧形态", value: `${count.format(data.stock_rounding_analyzed ?? 0)} 只` },
          ] : []),
          ...(data.board_benchmark_days ? [{ label: "板块参照数据", value: `${data.board_benchmark_days} 日` }] : []),
        ]} />
      </MarketBoardInfo>
    </>} />
    <MarketBoardHighlights className="sm:grid-cols-3" items={[
      { label: "沪深 A 股覆盖", value: coverageText(data.coverage?.stock), detail: <ValueTrack value={progress(data.coverage?.stock)} className="mt-1 h-1.5 max-w-36" /> },
      { label: "板块覆盖", value: coverageText(boards),
        detail: <ValueTrack value={progress(boards)} className="mt-1 h-1.5 max-w-36" /> },
      { label: "个股限价核验", value: `${count.format(data.limit_analyzed ?? 0)} / ${count.format(data.limit_eligible ?? 0)}`,
        detail: `历史限价覆盖 ${data.limit_days ?? 0} / 61 日` },
    ]} />
    {data.catalog_complete === false ? <MarketBoardNotice>部分板块目录仍待核对。</MarketBoardNotice> : null}
  </Card>;
}

function volumeWindow(version: number | null | undefined) {
  return version != null && version < 48 ? 5 : 20;
}

function OpportunityCoverage({ data, volumeOnly }: { data: Snapshot; volumeOnly: boolean }) {
  const eligible = count.format(data.coverage?.stock?.eligible ?? 0);
  const earlyCoverage = data.rules.some(rule => rule.code === "early_steady_uptrend")
    ? `初期覆盖 ${count.format(data.stock_early_uptrend_analyzed ?? 0)} / ${eligible}` : undefined;
  const volume = { label: `成交量突增 · ${volumeWindow(data.rule_version) + 1} 日成交量`, value: data.stock_volume_analyzed };
  const metrics: Array<{ label: string; value?: number | null; detail?: string }> = volumeOnly ? [volume] : [
    ...(data.stock_box_breakout_analyzed != null
      ? [{ label: "横盘突破 · 连续价格窗口", value: data.stock_box_breakout_analyzed }] : []),
    { label: data.stock_box_breakout_analyzed == null ? "启动与回升 · 完整价格窗口" : "下跌回升 · 完整价格窗口",
      value: data.stock_turn_analyzed },
    { label: "持续稳步上涨 · 持续阶段覆盖", value: data.stock_uptrend_analyzed, detail: earlyCoverage },
    ...(data.stock_weekly_pullback_analyzed != null
      ? [{ label: data.weekly_pullback_valuation_status === "ok" ? "周线稳涨回踩 · 周线与估值齐全" : "周线稳涨回踩 · 完整周线窗口",
        value: data.stock_weekly_pullback_analyzed }] : []),
    volume,
  ];
  return <Card className="overflow-hidden">
    <MarketBoardHeader title="沪深 A 股机会覆盖" meta={data.updated_at ? `更新于 ${formatChinaDateTime(data.updated_at)}` : undefined} />
    <MarketBoardHighlights className={volumeOnly ? "[&>div]:col-span-full"
      : metrics.length >= 4 ? "sm:grid-cols-2 xl:grid-cols-4" : "sm:grid-cols-3"} items={metrics.map(({ label, value, detail }) => ({
      label, value: `${count.format(value ?? 0)} / ${eligible}`, detail,
    }))} />
  </Card>;
}

function CloseMonitoring({ initial }: { initial: Initial }) {
  if (initial.day!==undefined && (!/^\d{4}-\d{2}-\d{2}$/.test(initial.day) ||
    !Number.isFinite(Date.parse(initial.day)) || new Date(initial.day).toISOString().slice(0,10)!==initial.day)) {
    return <EmptyState title="归档日期无效" actionItems={[{href:"/market/anomalies",label:"返回最新扫描"}]}/>;
  }
  return <MonitoringResults initial={initial}/>;
}

function MonitoringResults({initial}:{initial:Initial}) {
  const weekly = initial.signal === "weekly" || initial.signal === weeklyCode;
  const relations = useRelations();
  const [accepted,accept] = useState<string>();
  const { accessToken, user } = useSession();
  const details = useInstrumentMarketDialog();
  const journal = useSignalJournal(user?.id);
  const dayId = useId();
  const scopeId = useId();
  const typeId = useId();
  const searchRef = useRef<HTMLInputElement>(null);
  const [view, setView] = useState<(typeof closeViews)[number]["value"]>(initial.signal && !weekly ? "all" : "opportunities");
  const [day, setDay] = useState(initial.day ?? "latest");
  const [scope, setScope] = useState<Scope>("all");
  const [eventCode, setEventCode] = useState(weekly ? weeklyCode : initial.signal ?? "all");
  const [stage, setStage] = useState<SignalStage>("all");
  const [keyword, setKeyword] = useState(initial.symbol ?? "");
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(defaultPageSize);
  const [sort, setSort] = useState<TableSort<string>>();
  const search = useDeferredValue(keyword.trim());
  const opportunities = view === "opportunities";
  const showRangeBreakout = eventCode === "range_turn_up";
  const showRebound = eventCode === "downtrend_rebound";
  const showWeeklyPullback = eventCode === "weekly_uptrend_pullback";
  const showVolumeSpike = eventCode === "volume_spike_ma5";
  const showUptrendEvaluation = eventCode === "sustained_uptrend";
  const early = showUptrendEvaluation && stage === "early";
  const params = new URLSearchParams({ limit: String(pageSize), offset: String(page * pageSize) });
  if (day !== "latest") params.set("trade_date", day);
  if (opportunities) params.set("family", "opportunity");
  else if (scope !== "all") params.set("scope", scope);
  if (eventCode !== "all") params.set("code", eventCode);
  if (showRangeBreakout && stage !== "all") params.set("breakout_stage", stage);
  if (showRebound && stage !== "all") params.set("rebound_stage", stage);
  if (showWeeklyPullback && stage !== "all") params.set("weekly_pullback_stage", stage);
  if (showUptrendEvaluation && stage !== "all") params.set("uptrend_phase", stage);
  if (search) params.set("q", search);
  if (opportunities && sort) {
    params.set("sort_by", sort.column);
    params.set("direction", sort.direction === "ascending" ? "asc" : "desc");
  }
  const snapshot = useQuery({
    queryKey: ["market-anomalies", user?.id, params.toString()],
    queryFn: ({ signal }) => getJson<Snapshot>(`/api/v1/market-monitor/anomalies?${params}`, accessToken!, signal),
    enabled: Boolean(accessToken),
    staleTime: 30_000,
    refetchInterval: (query) => {
      if (query.state.data?.status === "running") return 30_000;
      return day === "latest" ? 120_000 : false;
    },
  });

  const uptrendEvaluation = useQuery({
    queryKey: ["market-uptrend-evaluation", user?.id],
    queryFn: ({ signal }) => getJson<UptrendEvaluation>(
      "/api/v1/market-monitor/anomalies/uptrend-evaluation", accessToken!, signal,
    ),
    enabled: (showUptrendEvaluation || showRangeBreakout || showRebound) && Boolean(accessToken),
    staleTime: 60_000,
    refetchInterval: 120_000,
  });
  const data = snapshot.data;
  const wrongDay = day !== "latest" && data?.trade_date !== day;
  const changed = initial.batch && initial.day === day && initial.batch !== data?.updated_at &&
    (!accepted || accepted !== data?.updated_at);
  const volumeScan = showVolumeSpike && !snapshot.isPlaceholderData ? data?.volume_industry_scan : undefined;
  const volumeDays = volumeWindow(data?.rule_version);
  const volumeField = volumeDays === 20 ? "volume_ma20" : "volume_ma5";
  const volumeLeader = volumeScan?.leader;
  const volumeIndustryLevel = volumeLeader?.level ?? 2;
  const volumeIndustryLabel = volumeIndustryLevel === 2 ? "二级行业" : "一级行业";
  const selectedTradeDate = day === "latest" ? data?.trading_days?.[0] : day;
  const marketVolumeRatio = showVolumeSpike && data?.trade_date === selectedTradeDate
    ? data?.volume_industry_scan?.market_volume_ratio : undefined;
  const rows = wrongDay || changed ? [] : data?.items ?? [];
  const longTrendWeeks = showWeeklyPullback ? rows[0]?.weekly_pullback?.long_trend_weeks : undefined;
  const hasLongTrendShape = showWeeklyPullback && Boolean(rows[0]?.weekly_pullback?.long_trend_shape);
  const total = data?.total ?? 0;
  const available = data?.status === "running" || data?.status === "partial" || data?.status === "ready";
  const lastPage = Math.max(0, Math.ceil(total / pageSize) - 1);
  if (available && !snapshot.isError && !snapshot.isPlaceholderData && page > lastPage) setPage(lastPage);
  const rules = new Map((data?.rules ?? []).map((rule) => [rule.code, rule.code===weeklyCode?{...rule,label:weeklyName}:rule]));
  const earlyRule = rules.get("early_steady_uptrend");
  const earlyUnavailable = early && available && !snapshot.isPlaceholderData && !earlyRule;
  const weeklyUnavailable = showWeeklyPullback && available && !snapshot.isPlaceholderData && !rules.has("weekly_uptrend_pullback");
  const weeklyValuationStatus = showWeeklyPullback && !snapshot.isPlaceholderData
    ? data?.weekly_pullback_valuation_status : undefined;
  const displayRules = Array.from(rules.values()).filter((rule) => rule.code !== "early_steady_uptrend");
  const opportunityRules = displayRules.filter((rule) => rule.family === "opportunity");
  const profile = opportunities ? "stock" : profileForScope(scope);
  const groups = Object.entries(families).filter(([family]) => !opportunities || family === "opportunity").map(([family, label]) => ({
    label, rules: displayRules.filter((rule) =>
      rule.family === family && (profile === null || rule.profiles.includes(profile))),
  })).filter((group) => group.rules.length > 0);
  const filtered = (!opportunities && scope !== "all") || eventCode !== "all" || Boolean(keyword.trim());
  const select = <Value,>(update: (value: Value) => void) => (value: Value) => {
    update(value);
    setPage(0);
  };
  function changeDay(value: string) {
    setStage("all");
    select(setDay)(value);
  }

  function changeEvent(value: string) {
    setStage("all");
    setSort(undefined);
    select(setEventCode)(value);
  }

  function changeView(next: typeof view) {
    if (next === view) return;
    setView(next);
    changeEvent("all");
  }

  function changeScope(next: Scope) {
    select(setScope)(next);
    const nextProfile = profileForScope(next);
    const rule = rules.get(eventCode as AnomalyRule["code"]);
    if (nextProfile && rule && !rule.profiles.includes(nextProfile)) changeEvent("all");
  }

  function clearFilters() {
    setScope("all");
    changeEvent("all");
  }

  const entry = (row:AnomalyRow) => ({symbol:row.symbol,code:row.code,stage:anomalyStage(row),
    day:data?.trade_date ?? "",batch:data?.updated_at ?? "",version:data?.rule_version??undefined});
  const context = (row:AnomalyRow) => {
    const {day,batch,code} = entry(row);
    const rule = rules.get(code);
    return {day,batch,code,label:(rule?.label ?? code)+" · 规则版本 "+(data?.rule_version??"待核对"),
      href:eventLink(row.symbol,day,code,batch),
      reason:code===weeklyCode ? weeklyReason(row) : [anomalyStage(row),anomalyEvidenceSummary(row,rule)].filter(Boolean).join(" · ")};
  };
  function open(row: AnomalyRow) {
    const { target, symbol, name } = row;
    if (target==="stock" && data?.trade_date) {
      if (marksFor(journal.marks,entry(row)).pending) journal.mark(entry(row),"read");
      details?.open({kind:"stock",symbol,name,event:context(row)}, "chart");
    } else if (target === "industry" || target === "theme") {
      details?.open({ kind: "board", boardKind: target, symbol, name }, "chart");
    } else {
      details?.open({ kind: target, symbol, name }, "chart");
    }
  }

  const recentEstimate = (row: AnomalyRow) => row.forecasts?.find((item) => item.horizon === 10);
  const report = uptrendEvaluation.data;
  const support = showRebound ? report?.rebound : showRangeBreakout ? report?.breakout : undefined;
  const checks = showRebound || showRangeBreakout
    ? [stage!=="confirmed" && support?.observation_checks, stage!=="observation" && support?.confirmation_checks]
    : [stage!=="early" && report?.checks, stage!=="established" && report?.early?.checks];
  const foldForecast = day!=="latest" || report?.status!=="ready" || report.as_of!==data?.trade_date || checks.some(list=>list!==false && !forecastUseful(list?.find(c=>c.horizon===10)));
  const forecastColumns: SignalColumn[] = [
    { detail: foldForecast, id: "forecast_return", label: "10 日历史收益估计", numeric: true, firstDirection: "descending",
      render: (row) => <MarketBoardChange value={recentEstimate(row)?.expected_return} /> },
    { detail: foldForecast, id: "forecast_probability", label: showRebound ? "10 日守前低概率" : showRangeBreakout ? "10 日守箱顶概率" : "10 日稳涨概率",
      numeric: true, firstDirection: "descending", render: (row) => {
        const estimate = recentEstimate(row);
        const value = showRebound ? estimate?.rebound_low_hold_probability : showRangeBreakout
          ? estimate?.box_hold_probability : estimate?.steady_probability;
        return value == null ? "—" : anomalyPercent.format(value);
      } },
  ];
  const uptrendColumns: SignalColumn[] = [
    { id: "daily_rate", label: "日涨速", numeric: true, firstDirection: "descending",
      render: (row) => <MarketBoardChange value={row.uptrend_daily_rate} /> },
    { id: "gain_since_low", label: "较前 60 日低点", numeric: true, firstDirection: "descending",
      render: ({ uptrend_context: context }) => <>
        <MarketBoardChange value={context?.gain_since_low} />
        {context?.low_date ? <span className="block text-xs text-muted-foreground">{context.low_date}</span> : null}
      </> },
    { id: "path_efficiency", label: "上涨效率", numeric: true, firstDirection: "descending",
      render: (row) => row.uptrend_path_efficiency == null ? "—" : anomalyPercent.format(row.uptrend_path_efficiency) },
    { id: "daily_volatility", label: "日波动", numeric: true, detail: true,
      render: (row) => row.uptrend_daily_volatility == null ? "—" : anomalyPercent.format(row.uptrend_daily_volatility) },
    { id: "max_drawdown", label: "最大回撤", numeric: true, detail: true,
      render: (row) => row.uptrend_max_drawdown == null ? "—" : anomalyPercent.format(row.uptrend_max_drawdown) },
    { id: "excess_return", label: "同期超额", numeric: true, firstDirection: "descending",
      render: ({ uptrend_context: context }) => <MarketBoardChange value={context?.excess_return}>
        {formatMarketExcess(context?.excess_return ?? null)}
      </MarketBoardChange> },
    ...forecastColumns,
  ];
  const breakoutColumns: SignalColumn[] = [
    { id: "box_top", label: "原箱顶", numeric: true, render: ({ box_breakout: box }) => formatMarketNumber(box?.box_top_price ?? null) },
    { id: "box_bottom", label: "原箱底", numeric: true, render: ({ box_breakout: box }) => formatMarketNumber(box?.box_bottom_price ?? null) },
    { id: "clearance", label: "收盘高于原箱顶", numeric: true, firstDirection: "descending",
      render: ({ box_breakout: box }) => <MarketBoardChange value={box?.current_clearance} /> },
    { id: "breakout_volume_ratio", label: "首次出箱量比", numeric: true, firstDirection: "descending",
      render: ({ box_breakout: box }) => box?.breakout_volume_ratio != null
        ? `${formatMarketNumber(box.breakout_volume_ratio)} 倍` : "—" },
    ...forecastColumns,
  ];
  const reboundColumns: SignalColumn[] = [
    { id: "rebound_loss", label: "转强前 60 日跌幅", numeric: true,
      render: (row) => <MarketBoardChange value={row.rebound?.previous_return} /> },
    { id: "rebound_low", label: "反弹前低点", numeric: true,
      render: (row) => <>
        {formatMarketNumber(row.rebound?.low_price ?? null)}
        {row.rebound_low_date ? <span className="block text-xs text-muted-foreground">{row.rebound_low_date}</span> : null}
      </> },
    { id: "rebound_ma10", label: "收盘相对 MA10", numeric: true, firstDirection: "descending",
      render: (row) => <MarketBoardChange value={row.rebound?.close_to_ma10} /> },
    { id: "rebound_followthrough", label: "转强后续涨", numeric: true, firstDirection: "descending",
      render: (row) => <MarketBoardChange value={row.rebound?.followthrough_return} /> },
    { id: "rebound_invalidation", label: "反弹失效价", numeric: true, detail: true,
      render: (row) => formatMarketNumber(row.rebound?.invalidation_price ?? null) },
    ...forecastColumns,
  ];
  const instrumentColumn: SignalColumn = { id: "symbol", label: <span title="按证券代码排序">标的</span>,
    render: (row) => <MarketBoardName name={row.name}
      context={row.scope === "custom" ? scopeLabels.custom
        : `${row.symbol} · ${(!showVolumeSpike && row.volume_industry?.name) || scopeLabels[row.scope]}`}
      onOpen={details ? () => open(row) : undefined} /> };
  const evidenceColumn: SignalColumn = { id: "event", label: "异动与依据", className: "min-w-32", cellClassName: "min-w-32",
    render: (row) => <MarketAnomalyEvidence row={row} rule={rules.get(row.code)} tradeDate={data?.trade_date}
      uptrendLabel={rules.get("sustained_uptrend")?.label} forecasts={row.forecasts} /> };
  const priorTrendColumn: SignalColumn = { id: "trend", label: "此前趋势", detail: true,
    render: (row) => row.trend ? <Badge variant="outline">{trendLabels[row.trend]}</Badge> : "—" };
  const volumeColumns: SignalColumn[] = [
    instrumentColumn,
    { id: "volume_industry_level_two", label: "申万二级行业",
      render: (row) => row.volume_industry_level_two?.name ?? "—" },
    { id: "industry_level_two_volume_ratio", label: "二级行业量比", numeric: true, firstDirection: "descending",
      render: (row) => row.volume_industry_level_two ? `${formatMarketNumber(row.volume_industry_level_two.volume_ratio)} 倍` : "—" },
    { id: "industry_level_two_volume_breakout_ratio", label: "二级行业放量占比", numeric: true, firstDirection: "descending",
      render: (row) => row.volume_industry_level_two ? anomalyPercent.format(row.volume_industry_level_two.breakout_ratio) : "—" },
    { id: "volume_industry", label: "申万一级行业",
      render: (row) => row.volume_industry?.name ?? "—" },
    { id: "industry_volume_ratio", label: "一级行业量比", numeric: true, firstDirection: "descending",
      render: (row) => row.volume_industry ? `${formatMarketNumber(row.volume_industry.volume_ratio)} 倍` : "—" },
    { id: "volume_ratio", label: "个股量比", numeric: true, firstDirection: "descending",
      render: (row) => row.volume_ratio == null ? "—" : `${formatMarketNumber(row.volume_ratio)} 倍` },
    { id: "volume_turnover_rate", label: "当日换手率", numeric: true, firstDirection: "descending", detail: true,
      render: (row) => row.volume_stock?.turnover_rate == null ? "—" : stockPercent(row.volume_stock.turnover_rate) },
    { id: "volume_shares", label: "当日成交量（股）", numeric: true, firstDirection: "descending", detail: true,
      render: (row) => row.volume_shares == null ? "—" : count.format(row.volume_shares) },
    { id: volumeField, label: `放量基准（前 ${volumeDays} 日，股）`, numeric: true, firstDirection: "descending", detail: true,
      render: (row) => row[volumeField] == null ? "—" : formatMarketTurnover(row[volumeField]) },
    { id: "volume_price_position", label: "近 10 年价格位置", numeric: true, firstDirection: "ascending",
      render: (row) => {
        if (!row.volume_price_range) return <span aria-label="暂无价格位置">—</span>;
        const position = stockPercent(row.volume_price_range.position);
        return row.volume_price_is_low
          ? <Badge className="tabular-nums">{position === "30%" ? "低于 30%" : `低位 · ${position}`}</Badge>
          : position;
      } },
    { id: "volume_return_5d", label: "近 5 日涨跌幅", numeric: true, firstDirection: "descending",
      render: (row) => <MarketBoardChange value={row.volume_stock?.return_5d} /> },
    { id: "volume_gain_from_low_5d", label: "较前 5 日实体低点涨幅", numeric: true, firstDirection: "descending",
      render: (row) => <MarketBoardChange value={row.volume_stock?.gain_from_low_5d} /> },
    { id: "volume_gain_from_high_5d", label: "较前 5 日实体高点涨幅", numeric: true, firstDirection: "descending",
      render: (row) => <MarketBoardChange value={row.volume_stock?.gain_from_high_5d} /> },
    { id: "move", label: "当日涨跌幅", numeric: true, firstDirection: "descending",
      render: (row) => <MarketBoardChange value={row.move} /> },
    { id: "volume_float_market_cap", label: "流通市值（亿元）", numeric: true, firstDirection: "descending",
      render: (row) => row.volume_stock?.float_market_cap_cny == null ? "—"
        : formatMarketNumber(row.volume_stock.float_market_cap_cny / 1e8) },
    { id: "volume_pe_ttm", label: "市盈率 TTM", numeric: true,
      render: (row) => formatMarketNumber(row.volume_stock?.pe_ttm ?? null) },
    { id: "volume_dividend_yield_ttm", label: "股息率 TTM", numeric: true, firstDirection: "descending",
      render: (row) => row.volume_stock?.dividend_yield_ttm == null ? "—" : stockPercent(row.volume_stock.dividend_yield_ttm) },
    evidenceColumn,
    priorTrendColumn,
  ];
  const weeklyPullbackColumns: SignalColumn[] = [
    ...(hasLongTrendShape ? [{
      id: "weekly_long_trend_shape", label: "长期走势", firstDirection: "descending",
      render: (row) => row.weekly_pullback?.long_trend_shape === "up" ? "上升"
        : row.weekly_pullback?.long_trend_shape === "range" ? "震荡" : "—",
    } satisfies SignalColumn] : []),
    ...(longTrendWeeks ? [{
      id: "weekly_long_trend_return", label: `${longTrendWeeks} 周涨幅`, numeric: true, firstDirection: "descending",
      render: (row) => <MarketBoardChange value={row.weekly_pullback?.long_trend_return} />,
    } satisfies SignalColumn] : []),
    { id: "weekly_support", label: "日线支撑", firstDirection: "descending",
      render: (row) => row.weekly_pullback ? `MA${row.weekly_pullback.support_period}` : "—" },
    { id: "weekly_support_distance", label: "收盘距支撑", numeric: true,
      render: (row) => <MarketBoardChange value={row.weekly_pullback?.close_to_support} /> },
    { id: "weekly_pullback_depth", label: "较 20 日高点回落", numeric: true,
      render: (row) => row.weekly_pullback ? anomalyPercent.format(row.weekly_pullback.pullback) : "—" },
    { id: "weekly_touch_date", label: "回踩日", firstDirection: "descending", render: (row) => row.weekly_touch_date ?? "—" },
    { id: "weekly_rising_weeks", label: "上涨周数", numeric: true, detail: true, firstDirection: "descending",
      render: (row) => row.weekly_pullback ? `${row.weekly_pullback.rising_weeks} / ${row.weekly_pullback.weeks}` : "—" },
    { id: "weekly_drawdown", label: "周线最大回撤", numeric: true, detail: true,
      render: (row) => row.weekly_pullback ? anomalyPercent.format(row.weekly_pullback.weekly_drawdown) : "—" },
    { id: "weekly_efficiency", label: "周线上涨效率", numeric: true, detail: true, firstDirection: "descending",
      render: (row) => row.weekly_pullback ? anomalyPercent.format(row.weekly_pullback.weekly_efficiency) : "—" },
  ];
  const columns: SignalColumn[] = showVolumeSpike ? volumeColumns : [
    instrumentColumn,
    evidenceColumn,
    { id: "move", label: showWeeklyPullback ? "稳涨区间涨幅"
      : showRebound && data?.stock_rebound_analyzed != null ? "离低涨幅" : "区间变动", numeric: true,
      firstDirection: "descending", render: (row) => <>
        <MarketBoardChange value={row.move} />
        {row.weekly_pullback ? <span className="block text-xs text-muted-foreground">
          {row.weekly_pullback.weeks} 周
        </span> : null}
      </> },
    ...(showWeeklyPullback ? [] : [{
      id: "window", label: showRebound ? "反弹天数" : showRangeBreakout ? "突破天数" : early ? "启动天数" : "观察天数",
      numeric: true, render: (row) => row.weekly_pullback ? "—" : row.rebound?.age ?? row.box_breakout?.age ?? row.window,
    } satisfies SignalColumn]),
    ...(showWeeklyPullback ? weeklyPullbackColumns : showUptrendEvaluation ? uptrendColumns : showRebound && data?.stock_rebound_analyzed != null ? reboundColumns
      : showRangeBreakout && data?.stock_box_breakout_analyzed != null ? breakoutColumns : [{
      id: "evidence", detail: true, label: "量化证据", numeric: true, sortable: false,
      render: (row) => <>
        {anomalyEvidenceSummary(row, rules.get(row.code))}
        {row.uptrend_daily_rate != null ? <span className="block text-xs text-muted-foreground">
          日涨速 {formatMarketPercent(row.uptrend_daily_rate)}
        </span> : null}
        {row.market_breadth != null ? <span className="block text-xs text-muted-foreground">
          市场同向 {anomalyPercent.format(row.market_breadth)}
        </span> : null}
      </>,
    } satisfies SignalColumn]),
    priorTrendColumn,
  ];
  const summary = available ? `${filtered ? "匹配" : "共"} ${count.format(total)} 条${opportunities ? "机会信号" : "异动"}` : undefined;
  if(data?.trade_date && rows.some(r=>r.scope==="stock")) columns.splice(1,0,{
    id:"tracking",label:"个人跟踪",sortable:false,
    render:row=>row.scope==="stock"?<div className="grid gap-1">
      {relations.tags(row.symbol) && <span className="text-xs text-primary">{relations.tags(row.symbol)}</span>}
      <InlineGroup><EventTracking entry={entry(row)} data={data} journal={journal}/>
        {data.status==="ready" && data.updated_at && <EvidenceLink symbol={row.symbol} event={context(row)}/>}</InlineGroup>
    </div>:"—",
  });
  const loading = snapshot.isPending || snapshot.isPlaceholderData && !available;
  const volumeMethod = showVolumeSpike ? <MarketBoardInfo label="放量口径" wide>
    {volumeScan ? <p>{rules.get("volume_spike_ma5")?.description}</p> : null}
    <p>个股量比为信号日成交股数除以前 {volumeDays} 个交易日的日均成交股数，基准对应前一交易日的成交量 MA{volumeDays}。</p>
    <p>申万一级、二级行业和沪深 A 股大盘各自使用连续 {volumeDays + 1} 个交易日成交量均有效的同一批股票，以当日总量除以前 {volumeDays} 日的日均总量。行业归属以信号日为准。</p>
    <p>{volumeIndustryLabel}放量占比为上述可比成分股中，个股量比达到该快照放量门槛的家数占比。</p>
    <p>价格位置按历史最低前复权收盘为 0%、最高为 100% 计算。历史区间截至信号日前一交易日，上市不足 10 年时从上市起算。</p>
    <p>近 5 日涨跌幅包含信号日。市盈率、流通市值、股息率和换手率取信号日数据，缺失时显示「—」。</p>
    <p>较前 5 日实体低点和高点涨幅取信号日前 5 个交易日开盘价与收盘价中的最低、最高值。用信号日收盘价分别除以这两个值并减 1。跨除权日按除权参考价衔接，所需价格缺失时显示「—」。</p>
    <p>默认依次按{volumeIndustryLabel}量比、个股量比、价格位置、近 5 日涨跌幅、当日涨跌幅、流通市值、股息率排序。价格位置从低到高，其余从高到低。</p>
  </MarketBoardInfo> : null;

  return <div className="grid min-w-0 gap-[var(--workspace-gap)]">
    {!opportunities && available && !snapshot.isError ? <ScanCoverage data={data} /> : null}
    <Card className="overflow-hidden">
      <MarketBoardHeader title="收盘异动" meta={data?.trade_date ? <>
        <span className="inline-block">{data.trade_date} 收盘</span>
        {marketVolumeRatio != null ? <span className="ml-3 inline-block">
          大盘量比（MA{volumeDays}） <strong className="font-medium text-foreground">{formatMarketNumber(marketVolumeRatio)} 倍</strong>
        </span> : null}
      </> : undefined} actions={<>
        <MarketBoardChoices label="收盘异动视图" value={view} options={closeViews} onChange={changeView} />
        <Field orientation="horizontal" className="w-auto items-center gap-2">
          <FieldLabel htmlFor={dayId} className="shrink-0 text-xs text-muted-foreground">交易日</FieldLabel>
          <Select value={day} onValueChange={changeDay}>
            <SelectTrigger id={dayId} className="h-9 w-auto tabular-nums"><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>
              <SelectItem value="latest">{data?.trading_days?.[0] ? `${data.trading_days[0]} · 最新` : "最新"}</SelectItem>
              {day !== "latest" && !data?.trading_days?.includes(day) ? <SelectItem value={day}>{day}</SelectItem> : null}
              {data?.trading_days?.map((date) => <SelectItem key={date} value={date}>{date}</SelectItem>)}
            </SelectGroup></SelectContent>
          </Select>
        </Field>
        {volumeScan?.qualifying_industries && data?.trade_date
          ? <MarketVolumeIndustryRanking industries={volumeScan.qualifying_industries}
            tradeDate={data.trade_date} level={volumeIndustryLevel} /> : null}
        {data?.baseline_rule ? <AnomalyRules baseline={data.baseline_rule} groups={groups}
          profile={profile} earlyUptrend={earlyRule} /> : null}
      </>} />
      <MarketBoardControls search={{ label: "标的搜索", placeholder: "名称或代码", value: keyword, maxLength: 50, inputRef: searchRef, onChange: select(setKeyword) }}
        scope={opportunities && opportunityRules.length ? <MarketBoardChoices label="机会类型" value={eventCode}
          options={[{ value: "all", label: "全部机会" }, ...opportunityRules.map(({ code, label }) => ({ value: code, label }))]}
          onChange={changeEvent} /> : undefined}
        actions={showUptrendEvaluation && earlyRule
          ? <MarketBoardChoices label="稳涨阶段" value={stage} options={uptrendPhases}
            onChange={select(setStage)} /> : showWeeklyPullback && !weeklyUnavailable
          ? <MarketBoardChoices label="周线稳涨回踩阶段" value={stage} options={weeklyPullbackStages}
            onChange={select(setStage)} /> : showRebound && data?.stock_rebound_analyzed != null
          ? <MarketBoardChoices label="反弹阶段" value={stage} options={reboundStages}
            onChange={select(setStage)} /> : showRangeBreakout && data?.stock_box_breakout_analyzed != null
          ? <MarketBoardChoices label="突破阶段" value={stage} options={breakoutStages}
            onChange={select(setStage)} /> : undefined}
        filters={opportunities ? undefined : {
          active: [
            ...(scope === "all" ? [] : [{ id: "scope", label: scopeOptions[scope], remove: () => changeScope("all") }]),
            ...(eventCode === "all" ? [] : [{ id: "event", label: rules.get(eventCode as AnomalyRule["code"])?.label ?? eventCode,
              remove: () => changeEvent("all") }]),
          ],
          clear: clearFilters,
          content: <FieldGroup layout="filters">
            <Field>
              <FieldLabel htmlFor={scopeId}>标的范围</FieldLabel>
              <Select value={scope} onValueChange={(value) => changeScope(value as Scope)}>
                <SelectTrigger id={scopeId} className="w-full min-w-0"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    <SelectItem value="all">全部标的</SelectItem>
                    <SelectItem value="stock">{scopeLabels.stock}</SelectItem>
                    <SelectItem value="index">板块</SelectItem>
                  </SelectGroup>
                  <SelectGroup>
                    <SelectLabel>板块类别</SelectLabel>
                    {indexScopes.map((key) => <SelectItem key={key} value={key}>{scopeLabels[key]}</SelectItem>)}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>
            <Field>
              <FieldLabel htmlFor={typeId}>异动类型</FieldLabel>
              <Select value={eventCode} onValueChange={changeEvent}>
                <SelectTrigger id={typeId} className="w-full min-w-0"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectGroup><SelectItem value="all">全部异动</SelectItem></SelectGroup>
                  {groups.map((group) => <SelectGroup key={group.label}>
                    <SelectLabel>{group.label}</SelectLabel>
                    {group.rules.map((rule) => <SelectItem key={rule.code} value={rule.code}>{rule.label}</SelectItem>)}
                  </SelectGroup>)}
                </SelectContent>
              </Select>
            </Field>
          </FieldGroup>,
        }} />
      {snapshot.isError ? <CardContent><ApiErrorAlert error={snapshot.error} onRetry={() => void snapshot.refetch()} /></CardContent>
        : loading ? <CardContent><LoadingState>正在读取盘后异动…</LoadingState></CardContent>
        : data?.status === "unconfigured" ? <CardContent><EmptyState title="待配置行情数据源"
          actionItems={[{ href: "/data/sources", label: "查看数据源" }]} /></CardContent>
        : data?.status === "waiting" ? <CardContent><EmptyState title="等待盘后扫描">交易日 17:00 后开始分批核验收盘数据。</EmptyState></CardContent>
        : data?.status === "unavailable" ? <CardContent><EmptyState title="该交易日暂无已保存的扫描结果"
          action={<Button type="button" variant="outline" size="sm" onClick={() => day !== "latest" ? changeDay("latest") : void snapshot.refetch()}>
            {day !== "latest" ? "返回最新扫描" : "重新读取"}
          </Button>} /></CardContent>
        : available && (wrongDay || changed) ? <CardContent><EmptyState title={wrongDay?"归档日期不符":"原扫描批次已更新"}
          action={<Button variant="outline" onClick={()=>wrongDay || !data.updated_at ? changeDay("latest"):accept(data.updated_at)}>
            {wrongDay || !data.updated_at?"返回最新扫描":"查看当日现有批次"}</Button>}/></CardContent>
        : available && opportunities && !data.opportunities_available && data.status === "running" ? <CardContent>
          <LoadingState>正在扫描沪深 A 股机会信号…</LoadingState>
        </CardContent>
        : available && opportunities && !data.opportunities_available ? <CardContent>
          <EmptyState title="该交易日暂无机会扫描结果"
            action={<Button type="button" variant="outline" size="sm" onClick={() => changeView("all")}>查看全部异动</Button>} />
        </CardContent>
        : earlyUnavailable || weeklyUnavailable ? <CardContent>
          <EmptyState title={weeklyUnavailable ? "该交易日尚未归档周线稳涨回踩信号" : "该交易日尚未归档稳涨初期信号"}
            action={<Button type="button" variant="outline" size="sm" onClick={() => changeDay("latest")}>返回最新扫描</Button>} />
        </CardContent>
        : available && weeklyValuationStatus && weeklyValuationStatus !== "ok" ? <CardContent>
          <EmptyState title="当日滚动市盈率暂不可用"
            actionItems={weeklyValuationStatus === "permission" ? [{ href: "/data/sources", label: "查看数据源" }] : undefined}>
            请在当日估值数据就绪后再查看周线稳涨回踩结果。
          </EmptyState>
        </CardContent>
        : available && volumeScan?.status === "pending" ? <CardContent>
          <EmptyState title="等待成交量突增核验">当日放量条件和此前 20 个交易日的触发记录核验完成后显示清单。</EmptyState>
        </CardContent>
        : available && volumeScan?.status === "below_threshold" && volumeLeader ? <CardContent>
          <EmptyState title="没有行业量比超过门槛">
            {volumeLeader.name}当日量比为 {formatMarketNumber(volumeLeader.volume_ratio)} 倍。
          </EmptyState>
        </CardContent>
        : available ? <>
          {rows.length>0 && <CardContent>
            {relations.pending && <p role="status">正在核对当前自选与持仓…</p>}
            {relations.failed && <Button variant="outline" size="sm" onClick={relations.retry}>自选或持仓数据不完整，重试</Button>}
            {journal.failed && <p role="status">本机标记无法保存或读取</p>}
            <EventQuality entries={rows.filter(r=>r.scope==="stock").map(entry)} data={data} tags={relations.tags} journal={journal}/>
            {foldForecast && (showRebound || showRangeBreakout || showUptrendEvaluation) &&
              <p className="text-xs text-muted-foreground">历史归档或所选阶段的前推检验未全部达标，10 日估计默认收起，可在字段设置中查看。</p>}
          </CardContent>}
          {volumeScan?.price_history_unavailable ? <CardContent className="text-sm text-muted-foreground">
            {count.format(volumeScan.price_history_unavailable)} 只股票的价格位置待核验。
          </CardContent> : null}
          {rows.length > 0 ? <StockList<AnomalyRow> scope={`anomalies-${eventCode}`} tradeDate={data?.trade_date ?? null}
            symbol={row => row.scope === "stock" ? row.symbol : undefined} label="盘后异动结果" rows={rows} columns={columns}
            info={showWeeklyPullback ? <MarketBoardInfo label="周线稳涨回踩口径" wide>
              <p>{rules.get("weekly_uptrend_pullback")?.description}</p>
            </MarketBoardInfo> : showRebound && data.stock_rebound_analyzed != null ? <MarketBoardInfo label="反弹口径" wide>
              <p>{rules.get("downtrend_rebound")?.description}</p>
            </MarketBoardInfo> : showRangeBreakout && data.stock_box_breakout_analyzed != null ? <MarketBoardInfo label="突破口径" wide>
              <p>箱体按突破前 60 个交易日的复权收盘固定。箱体价格按结果日收盘价折算，可与当日行情直接比较。</p>
              <p>最早首日收盘越过缓冲后显示，缓慢突破可在第 2 至 3 日达到缓冲后显示。连续两日收在原箱顶上方，前一日保留至少半个缓冲、当日保留完整缓冲才标记站稳。最多跟踪 5 日。</p>
              <p>当日收盘须高于 MA20，或 MA5 在近 5 个交易日内分别上穿 MA10 和 MA20，且当日仍高于两条均线。</p>
            </MarketBoardInfo> : showUptrendEvaluation ? <MarketBoardInfo label="指标口径" wide>
              {earlyRule ? <p>初期与持续阶段同日符合时，优先展示初期；涨幅、日涨速和超额按该股票的观察天数计算。</p> : null}
              <p>前低取观察日前 60 个交易日的最低复权收盘价，缺少完整记录时留空。</p>
              <p>上涨效率是净对数涨幅占累计绝对对数变动的比例。同期超额是观察窗口内个股收益减去沪深 A 股等权收益。</p>
              <p>10 日收益估计为同类历史样本的平均毛收益，个股详情可查看其他期限和历史收益分布。</p>
            </MarketBoardInfo> : volumeMethod}
            rowKey={(row) => `${row.scope}:${row.symbol}:${row.code}`}
            summary={snapshot.isPlaceholderData ? "正在更新异动结果" : summary} aria-busy={snapshot.isPlaceholderData}
            pageSize={defaultPageSize} controlledPageSize={pageSize} pageSizeOptions={pageSizes}
            pageIndex={page} onPageChange={setPage} onPageSizeChange={(size) => { setPageSize(size); setPage(0); }}
            serverPage={{ total, pending: snapshot.isPlaceholderData, sort: opportunities ? sort : undefined,
              onSortChange: opportunities ? setSort : undefined }} />
          : snapshot.isPlaceholderData ? <CardContent><LoadingState>正在更新异动结果…</LoadingState></CardContent>
            : <>
              <MarketBoardResultsBar status={summary} actions={volumeMethod} />
              <CardContent>{volumeLeader && !search ? <EmptyState title="暂无符合当日判据的股票" />
                : <EmptyState title={opportunities ? (filtered ? "没有匹配的机会信号" : "当前已扫描范围没有触发机会信号")
                : (filtered ? "没有匹配的异动" : "当前已扫描范围没有触发异动")}
                action={filtered ? <Button type="button" variant="outline" size="sm" onClick={() => {
                  clearFilters(); setKeyword(""); searchRef.current?.focus();
                }}>清除筛选</Button> : undefined} />}
              </CardContent>
            </>}
        </> : null}
    </Card>
    {(showRebound || showRangeBreakout || showUptrendEvaluation && !earlyUnavailable) ? <MarketUptrendEvaluationPanel
      key={eventCode}
      early={early}
      breakout={showRangeBreakout}
      rebound={showRebound}
      report={uptrendEvaluation.data}
      pending={uptrendEvaluation.isPending}
      error={uptrendEvaluation.error}
      retry={() => void uptrendEvaluation.refetch()}
    /> : null}
    {opportunities && available && data.opportunities_available && !snapshot.isError
      ? <OpportunityCoverage data={data} volumeOnly={showVolumeSpike} /> : null}
  </div>;
}
