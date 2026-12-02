"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Activity } from "lucide-react";
import { useDeferredValue, useId, useRef, useState } from "react";

import { marketWorkspaces } from "@/components/layout/main-navigation";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Empty, EmptyContent, EmptyHeader, EmptyMedia, EmptyTitle } from "@/components/ui/empty";
import { FactGrid } from "@/components/ui/fact-grid";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectTrigger, SelectValue } from "@/components/ui/select";
import { StatusPill } from "@/components/ui/status-pill";
import { Tabs, TabsContent } from "@/components/ui/tabs";
import { ValueTrack } from "@/components/visualization/value-track";
import { useSession } from "@/features/auth/session-context";
import { getJson } from "@/lib/api/core";
import { formatChinaDateTime } from "@/lib/time";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import { anomalyEvidenceSummary, anomalyPercent, anomalyRuleDescription, MarketAnomalyEvidence,
  type AnomalyProfile, type AnomalyRow, type AnomalyRule } from "./market-anomaly-evidence";
import { MarketBoardControls, MarketBoardInfo, MarketBoardResultsBar } from "./market-board-controls";
import { MarketBoardHeader, MarketBoardHighlights, MarketBoardName, MarketBoardNotice, MarketWorkspaceFrame } from "./market-board-layout";
import { MarketBoardChange, MarketBoardTable, type MarketBoardColumn } from "./market-board-table";
import { MarketWorkspaceTabs, useMarketWorkspaceView } from "./market-workspace-layout";

type Snapshot = OpenApiSchemas["MarketAnomaliesRead"];
type Coverage = NonNullable<Snapshot["coverage"]>[AnomalyRow["scope"]];
type RuleGroup = { label: string; rules: AnomalyRule[] };
const views = [{ value: "after-close", label: "盘后监测" }, { value: "intraday", label: "盘中监测" }] as const;
const scopeLabels = { stock: "沪深 A 股", market: "市场板块", industry: "行业板块", theme: "题材板块", custom: "自定义板块" } as const;
const indexScopes = ["market", "industry", "theme", "custom"] as const;
const scopeOptions = { all: "全部标的", index: "板块", ...scopeLabels } as const;
type Scope = keyof typeof scopeOptions;
const trendLabels = { up: "上涨", down: "下跌", range: "震荡", mixed: "方向不明" } as const;
const families = {
  limit: "涨跌停", price: "短线涨跌", structure: "突破与转向",
  volatility: "波动状态", session: "跳空与日内回转", liquidity: "成交额", relative: "相对市场",
} satisfies Record<AnomalyRule["family"], string>;
const defaultPageSize = 30;
const pageSizes = [15, 30, 50, 100];
const count = new Intl.NumberFormat("zh-CN");

function profileForScope(scope: Scope): AnomalyProfile | null {
  if (scope === "all") return null;
  return scope === "stock" ? "stock" : "index";
}

function coverageText(coverage?: Coverage) {
  return coverage ? `${count.format(coverage.analyzed ?? 0)} / ${count.format(coverage.eligible ?? 0)}` : "—";
}

export function MarketAnomaliesWorkspace() {
  const { value, setValue } = useMarketWorkspaceView(views);
  const title = marketWorkspaces.anomalies.label;
  const monitor = useRef<HTMLDivElement>(null);
  return <Tabs value={value} onValueChange={setValue} className="min-w-0">
    <MarketWorkspaceFrame title={title} description="查看沪深 A 股与板块的收盘异动"
      navigation={<MarketWorkspaceTabs label="监测时段" views={views} />}>
      <TabsContent value="after-close" ref={monitor} className="mt-0"><CloseMonitoring active={value === "after-close"} /></TabsContent>
      <TabsContent value="intraday" className="mt-0">
        <Card variant="inset">
          <Empty className="min-h-44 gap-4 px-4 py-6 sm:py-8">
            <EmptyHeader>
              <EmptyMedia variant="icon" className="mb-0 bg-accent text-primary"><Activity aria-hidden="true" /></EmptyMedia>
              <EmptyTitle>盘中监测暂未开放</EmptyTitle>
            </EmptyHeader>
            <EmptyContent><Button type="button" variant="outline" size="sm" onClick={() => {
              setValue("after-close");
              requestAnimationFrame(() => monitor.current?.focus());
            }}>查看盘后监测</Button></EmptyContent>
          </Empty>
        </Card>
      </TabsContent>
    </MarketWorkspaceFrame>
  </Tabs>;
}

function AnomalyRules({ baseline, groups, profile }: { baseline: string; groups: RuleGroup[]; profile: AnomalyProfile | null }) {
  return <MarketBoardInfo label="判断规则" title="异动判断规则" wide>
    <p>{baseline}</p>
    {groups.map((group) => <section key={group.label} className="grid gap-2 border-t border-border pt-2">
      <h3 className="text-sm font-semibold">{group.label}</h3>
      <dl className="grid gap-2">
        {group.rules.map((rule) => <div className="grid gap-1" key={rule.code}>
          <dt className="font-medium">{rule.label}</dt>
          {profile === null && rule.index_description ? <>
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

function CloseMonitoring({ active }: { active: boolean }) {
  const { accessToken, user } = useSession();
  const details = useInstrumentMarketDialog();
  const dayId = useId();
  const scopeId = useId();
  const typeId = useId();
  const searchRef = useRef<HTMLInputElement>(null);
  const [day, setDay] = useState("latest");
  const [scope, setScope] = useState<Scope>("all");
  const [eventCode, setEventCode] = useState("all");
  const [keyword, setKeyword] = useState("");
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(defaultPageSize);
  const search = useDeferredValue(keyword.trim());
  const params = new URLSearchParams({ limit: String(pageSize), offset: String(page * pageSize) });
  if (day !== "latest") params.set("trade_date", day);
  if (scope !== "all") params.set("scope", scope);
  if (eventCode !== "all") params.set("code", eventCode);
  if (search) params.set("q", search);
  const snapshot = useQuery({
    queryKey: ["market-anomalies", user?.id, params.toString()],
    queryFn: ({ signal }) => getJson<Snapshot>(`/api/v1/market-monitor/anomalies?${params}`, accessToken!, signal),
    enabled: active && Boolean(accessToken),
    placeholderData: keepPreviousData,
    staleTime: 30_000,
    refetchInterval: (query) => {
      if (query.state.data?.status === "running") return 30_000;
      return day === "latest" ? 120_000 : false;
    },
  });

  const data = snapshot.data;
  const rows = data?.items ?? [];
  const total = data?.total ?? 0;
  const available = data?.status === "running" || data?.status === "partial" || data?.status === "ready";
  const lastPage = Math.max(0, Math.ceil(total / pageSize) - 1);
  if (available && !snapshot.isError && !snapshot.isPlaceholderData && page > lastPage) setPage(lastPage);
  const rules = new Map((data?.rules ?? []).map((rule) => [rule.code, rule]));
  const profile = profileForScope(scope);
  const groups = Object.entries(families).map(([family, label]) => ({
    label, rules: (data?.rules ?? []).filter((rule) =>
      rule.family === family && (profile === null || rule.profiles.includes(profile))),
  })).filter((group) => group.rules.length > 0);
  const filtered = scope !== "all" || eventCode !== "all" || Boolean(keyword.trim());
  const select = <Value,>(update: (value: Value) => void) => (value: Value) => {
    update(value);
    setPage(0);
  };
  const changeDay = select(setDay);

  function changeScope(next: Scope) {
    select(setScope)(next);
    const nextProfile = profileForScope(next);
    const rule = rules.get(eventCode as AnomalyRule["code"]);
    if (nextProfile && rule && !rule.profiles.includes(nextProfile)) setEventCode("all");
  }

  function clearFilters() {
    setScope("all");
    setEventCode("all");
    setPage(0);
  }

  function open(row: AnomalyRow) {
    const { target, symbol, name } = row;
    if (target === "industry" || target === "theme") {
      details?.open({ kind: "board", boardKind: target, symbol, name }, "chart");
    } else {
      details?.open({ kind: target, symbol, name }, "chart");
    }
  }

  const columns: MarketBoardColumn<AnomalyRow>[] = [
    { id: "target", label: "标的", render: (row) => <MarketBoardName name={row.name}
      context={row.scope === "custom" ? scopeLabels.custom : `${row.symbol} · ${scopeLabels[row.scope]}`}
      onOpen={details ? () => open(row) : undefined} /> },
    { id: "event", label: "异动与依据", className: "min-w-32", cellClassName: "min-w-32",
      render: (row) => <MarketAnomalyEvidence row={row} rule={rules.get(row.code)} /> },
    { id: "move", label: "区间变动", numeric: true,
      render: (row) => <div className="grid justify-items-end gap-0.5"><MarketBoardChange value={row.move} />
        <span className="text-xs text-muted-foreground">{row.window} 日</span></div> },
    { id: "evidence", label: "量化证据", numeric: true,
      render: (row) => <>{anomalyEvidenceSummary(row, rules.get(row.code))}
        {row.market_breadth != null ? <span className="block text-xs text-muted-foreground">市场同向 {anomalyPercent.format(row.market_breadth)}</span> : null}</> },
    { id: "trend", label: "此前趋势", detail: true, render: (row) => row.trend ? <Badge variant="outline">{trendLabels[row.trend]}</Badge> : "—" },
  ];
  const summary = available ? `${filtered ? "匹配" : "共"} ${count.format(total)} 条异动` : undefined;
  const loading = snapshot.isPending || snapshot.isPlaceholderData && !available;

  return <div className="grid min-w-0 gap-[var(--workspace-gap)]">
    {available && !snapshot.isError ? <ScanCoverage data={data} /> : null}
    <Card className="overflow-hidden">
      <MarketBoardHeader title="收盘异动" meta={data?.trade_date ? `${data.trade_date} 收盘` : undefined} actions={<>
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
        {data?.baseline_rule ? <AnomalyRules baseline={data.baseline_rule} groups={groups} profile={profile} /> : null}
      </>} />
      <MarketBoardControls search={{ label: "标的搜索", placeholder: "名称或代码", value: keyword, maxLength: 50, inputRef: searchRef, onChange: select(setKeyword) }}
        filters={{
          active: [
            ...(scope === "all" ? [] : [{ id: "scope", label: scopeOptions[scope], remove: () => changeScope("all") }]),
            ...(eventCode === "all" ? [] : [{ id: "event", label: rules.get(eventCode as AnomalyRule["code"])?.label ?? eventCode,
              remove: () => select(setEventCode)("all") }]),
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
              <Select value={eventCode} onValueChange={select(setEventCode)}>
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
        : available ? <>
          {rows.length > 0 ? <MarketBoardTable label="盘后异动结果" rows={rows} columns={columns}
            rowKey={(row) => `${row.scope}:${row.symbol}:${row.code}`}
            summary={snapshot.isPlaceholderData ? "正在更新异动结果" : summary} aria-busy={snapshot.isPlaceholderData}
            pageSize={defaultPageSize} controlledPageSize={pageSize} pageSizeOptions={pageSizes}
            pageIndex={page} onPageChange={setPage} onPageSizeChange={(size) => { setPageSize(size); setPage(0); }}
            serverPage={{ total, pending: snapshot.isPlaceholderData }} />
          : snapshot.isPlaceholderData ? <CardContent><LoadingState>正在更新异动结果…</LoadingState></CardContent>
            : <>
              <MarketBoardResultsBar status={summary} />
              <CardContent><EmptyState title={filtered ? "没有匹配的异动" : "当前已扫描范围没有触发异动"}
                action={filtered ? <Button type="button" variant="outline" size="sm" onClick={() => {
                  clearFilters(); setKeyword(""); searchRef.current?.focus();
                }}>清除筛选</Button> : undefined} />
              </CardContent>
            </>}
        </> : null}
    </Card>
  </div>;
}
