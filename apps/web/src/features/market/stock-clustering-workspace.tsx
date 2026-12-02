"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { ChevronDown } from "lucide-react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useDeferredValue, useId, useRef, useState } from "react";

import { WorkspaceSplit } from "@/components/layout/page-layout";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Command, CommandEmpty, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { DataTable, type TableSort } from "@/components/ui/data-table";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { SelectField } from "@/components/ui/select-field";
import { TableCell, TableRow } from "@/components/ui/table";
import { useSession } from "@/features/auth/session-context";
import { getJson } from "@/lib/api/core";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import { MarketBoardControls, MarketBoardInfo } from "./market-board-controls";
import { MarketBoardHeader, MarketBoardHighlights, MarketBoardName, MarketBoardsPage } from "./market-board-layout";
import { MarketBoardChange, MarketBoardTable, type MarketBoardColumn } from "./market-board-table";
import { formatMarketPercent, marketTone } from "./market-monitor-client";
import { StockClusterRelationships, type LinkMember } from "./stock-cluster-relationships";

type ClusterList = OpenApiSchemas["StockClusterList"];
type ClusterDetail = OpenApiSchemas["StockClusterDetail"];
type Tag = OpenApiSchemas["StockClusterTag"];
type Selection = { day: string; id: string; name: string; focus?: string };

const groupPageSize = 20;
const memberPageSize = 30;
const pageSizeOptions = [10, 20, 30, 50];
const groupReturns = [{ id: "excess1", label: "1 日超额" }, { id: "excess5", label: "5 日超额" }, { id: "excess20", label: "20 日超额" }] as const;
const memberColumns = [
  { id: "name", label: "股票" },
  { id: "excess1", label: "1 日超额", numeric: true, firstDirection: "descending" },
  { id: "industry", label: "申万行业" },
  { id: "theme_count", label: "已核验题材", firstDirection: "descending" },
  { id: "similarity", label: "综合相似", numeric: true, firstDirection: "descending" },
  { id: "price_similarity", label: "走势相似", numeric: true, firstDirection: "descending" },
  { id: "theme_similarity", label: "题材相似", numeric: true, firstDirection: "descending" },
  { id: "industry_similarity", label: "行业相似", numeric: true, firstDirection: "descending" },
] as const;
type GroupSort = TableSort<"name" | "member_count" | "correlation" | "strength" | "member_change" | (typeof groupReturns)[number]["id"]>;
type MemberSort = TableSort<(typeof memberColumns)[number]["id"]>;
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 0 });
const count = new Intl.NumberFormat("zh-CN");
const correlation = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const strengths = { strong: "持续偏强", weak: "持续偏弱", rebound: "短线修复", cooling: "短线回落", mixed: "强弱未定" } as const;
const matchStatuses = { clustered: "已归组", unassigned: "相似度未达门槛", insufficient: "有效行情不足" } as const;
const all = "all";
const zeroLine = { value: 0, label: "超额收益为零" };
const ClusterChart = dynamic(() => import("./global-macro-chart").then((module) => module.GlobalMacroChart), {
  ssr: false,
  loading: () => <LoadingState>正在载入成员走势图…</LoadingState>,
});
const ClusterMap = dynamic(() => import("./stock-cluster-map").then((module) => module.StockClusterMap), {
  ssr: false,
  loading: () => <LoadingState>正在绘制聚类分布…</LoadingState>,
});

function ClassFilter({ label, value, choices, onChange }: {
  label: string;
  value: string;
  choices: Tag[];
  onChange: (value: string) => void;
}) {
  const fieldId = useId();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const q = query.trim().toLowerCase();
  const items = choices.filter((tag) => tag.name.toLowerCase().includes(q) || tag.code.toLowerCase().includes(q)).slice(0, 70);
  function select(next: string) {
    onChange(next);
    setOpen(false);
    setQuery("");
  }
  return <Field>
    <FieldLabel htmlFor={fieldId}>{label}</FieldLabel>
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild><Button id={fieldId} type="button" variant="outline" className="w-full justify-between font-normal">
        <span className="truncate">{choices.find((tag) => tag.code === value)?.name ?? (value ? value : "全部")}</span>
        <ChevronDown aria-hidden="true" className="text-muted-foreground" />
      </Button></PopoverTrigger>
      <PopoverContent align="start" className="w-[min(19rem,calc(100vw-2rem))] p-0">
        <Command label={`筛选${label}`} shouldFilter={false}>
          <CommandInput aria-label={`搜索${label}`} placeholder={`搜索${label}名称或代码`} value={query} onValueChange={setQuery} />
          <CommandList>
            <CommandEmpty>没有匹配的{label}</CommandEmpty>
            {!q ? <CommandItem onSelect={() => select("")}>全部{label}</CommandItem> : null}
            {items.map((tag) => <CommandItem key={tag.code} value={tag.code} onSelect={() => select(tag.code)}>
              <span className="truncate">{tag.name}</span>
              <span className="ml-auto shrink-0 text-xs text-muted-foreground">{tag.count} 只</span>
            </CommandItem>)}
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  </Field>;
}

function Rules() {
  return <MarketBoardInfo label="聚类规则" title="聚类板块规则" wide>
      <p>使用最多 80 个交易日。最近 40 日内，个股至少要有 36 日有效收益，并具备当日收益。走势计算降低单日极端涨跌的影响，并按个股对沪深 A 股等权基准的敏感度扣除市场共同波动。</p>
      <p>联动需要在两个互不重叠的 20 日窗口都出现。每窗至少有 14 日可比，近期相关系数至少 0.22，前期至少 0.12。走势分还考虑近 5 日与此前 15 日的相对强弱，以及近 20 日波动。再往前的 40 日至少有 28 日可比时，用其相关性校正近期走势分。</p>
      <p>组内任意两只股票都须达到双窗联动门槛。有较早行情可校验时，每对的综合相似度至少为 59%，较早证据不足时门槛为 63%。已核验题材和行业可在双窗联动达标后提高综合分。每组至少 4 只。</p>
      <p>组内相关取可比配对相关系数的中位数，双窗联动比例按同组所有股票对计算。1 日、5 日和 20 日超额收益使用沪深 A 股等权基准，群组显示成员中位数。强弱标签使用 5 日和 20 日超额，门槛分别为 ±1% 和 ±2%。</p>
  </MarketBoardInfo>;
}

export function StockClusteringWorkspace() {
  const { accessToken, user } = useSession();
  const [day, setDay] = useState("latest");
  const [industry, setIndustry] = useState("");
  const [theme, setTheme] = useState("");
  const [strength, setStrength] = useState(all);
  const [minSize, setMinSize] = useState("1");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [size, setSize] = useState(groupPageSize);
  const [sort, setSort] = useState<GroupSort>({ column: "member_count", direction: "descending" });
  const [selection, setSelection] = useState<Selection>();
  const detailsTrigger = useRef<HTMLButtonElement>(null);
  const q = useDeferredValue(search.trim());
  const params = new URLSearchParams({
    limit: String(size), offset: String(page * size), min_members: minSize,
    sort_by: sort.column, direction: sort.direction === "ascending" ? "asc" : "desc", include_overview: "true",
  });
  if (day !== "latest") params.set("trade_date", day);
  if (industry) params.set("industry", industry);
  if (theme) params.set("theme", theme);
  if (strength !== all) params.set("strength", strength);
  if (q) params.set("q", q);

  const list = useQuery({
    queryKey: ["stock-clusters", user?.id, params.toString()],
    queryFn: ({ signal }) => getJson<ClusterList>(`/api/v1/market-monitor/stock-clusters?${params}`, accessToken!, signal),
    enabled: Boolean(accessToken),
    placeholderData: keepPreviousData,
    staleTime: 60_000,
    refetchInterval: day === "latest" ? 180_000 : false,
  });
  const data = list.data;
  const coverage = data?.coverage;
  const rows = data?.items ?? [];
  const overview = data?.status === "ok" && !list.isError && data.overview?.length ? data.overview : undefined;
  const total = data?.total ?? 0;
  const lastPage = Math.max(0, Math.ceil(total / size) - 1);
  if (data?.status === "ok" && !list.isPlaceholderData && page > lastPage) setPage(lastPage);
  const changeFilter = (update: (value: string) => void) => (next: string) => {
    update(next);
    setPage(0);
  };
  function clearFacets() {
    setIndustry("");
    setTheme("");
    setStrength(all);
    setMinSize("1");
    setPage(0);
  }
  function changeDay(next: string) {
    changeFilter(setDay)(next);
    setIndustry("");
    setTheme("");
  }
  function open(trigger: HTMLButtonElement, id: string, name: string, focus?: string) {
    if (data?.trade_date) {
      detailsTrigger.current = trigger;
      setSelection({ id, name, focus, day: data.trade_date });
    }
  }
  const groupColumns: MarketBoardColumn<NonNullable<ClusterList["items"]>[number], GroupSort["column"]>[] = [
    { id: "name", label: "聚类", render: (row) => <MarketBoardName name={row.name}
      onOpen={(event) => open(event.currentTarget, row.id, row.name)}
      context={[...row.industries.slice(0, 2), ...row.themes.slice(0, 2)].map((item) => item.name).join(" · ") || row.representative} /> },
    ...groupReturns.map(({ id, label }) => ({ id, label, numeric: true, firstDirection: "descending" as const,
      render: (row: NonNullable<ClusterList["items"]>[number]) => <MarketBoardChange value={row[id]} /> })),
    { id: "member_count", label: "成员", numeric: true, firstDirection: "descending", render: (row) => count.format(row.member_count) },
    { id: "correlation", label: "组内相关", numeric: true, firstDirection: "descending", render: (row) => correlation.format(row.correlation) },
    { id: "strength", label: "近期强弱", detail: true, firstDirection: "descending", render: (row) => <Badge variant="secondary">{strengths[row.strength]}</Badge> },
    { id: "member_change", label: "成员变化", detail: true, firstDirection: "descending",
      render: (row) => row.previous_id ? `新增 ${row.added_count} · 移出 ${row.removed_count}` : data?.previous_trade_date ? "新聚类" : "首次观察" },
  ];
  const feedback = list.isError ? <ApiErrorAlert error={list.error} onRetry={() => void list.refetch()} />
    : list.isPending ? <LoadingState>正在读取盘后聚类…</LoadingState>
    : data?.status === "unconfigured" ? <EmptyState title="待配置行情数据源"
      action={<Button asChild variant="outline"><Link href="/data/sources">查看数据源</Link></Button>} />
    : data?.status === "waiting" ? <EmptyState title="等待首个盘后聚类快照">交易日 17:00 后，使用核验的收盘行情和分类数据生成结果。</EmptyState>
    : data?.status === "unavailable" ? <EmptyState title="所选交易日暂无聚类快照"
      action={<Button variant="outline" onClick={() => changeDay("latest")}>返回最新快照</Button>} />
    : null;

  return <MarketBoardsPage section="clusters">
    <WorkspaceSplit columns="single" className={overview ? "xl:grid-cols-[minmax(0,4fr)_minmax(0,5fr)] xl:items-stretch" : undefined}>
    <Card>
      <MarketBoardHeader title="盘后聚类" meta={data?.trade_date ? `${data.trade_date} 收盘` : undefined} actions={<Rules />} />
      {coverage && !feedback ? <MarketBoardHighlights className={cn("border-b border-border sm:grid-cols-4", overview && "xl:grid-cols-2")} items={[
        { label: "已归组", value: count.format(coverage.clustered), detail: `覆盖 ${count.format(coverage.eligible)} 只股票` },
        { label: "相似度未达门槛", value: count.format(coverage.unassigned) },
        { label: "有效行情不足", value: count.format(coverage.insufficient) },
        { label: "已核验题材", value: `${count.format(coverage.checked_themes)} / ${coverage.configured_themes ? count.format(coverage.configured_themes) : "—"}` },
      ]} /> : null}
      <MarketBoardControls
        search={{ label: "定位股票", placeholder: "股票名称或代码", value: search, maxLength: 50, onChange: changeFilter(setSearch) }}
        scope={<SelectField label="交易日" className="w-28 shrink-0 gap-0 [&>[data-slot=field-label]]:sr-only" value={day} options={[
          { value: "latest", label: "最新快照" },
          ...(data?.trading_days ?? []).map((value) => ({ value, label: value })),
        ]} onChange={changeDay} />}
        filters={{
          active: [
            ...(industry ? [{ id: "industry", label: data?.industries?.find(({ code }) => code === industry)?.name ?? industry, remove: () => changeFilter(setIndustry)("") }] : []),
            ...(theme ? [{ id: "theme", label: data?.themes?.find(({ code }) => code === theme)?.name ?? theme, remove: () => changeFilter(setTheme)("") }] : []),
            ...(strength !== all ? [{ id: "strength", label: strengths[strength as keyof typeof strengths], remove: () => changeFilter(setStrength)(all) }] : []),
            ...(minSize !== "1" ? [{ id: "size", label: `至少 ${minSize} 只`, remove: () => changeFilter(setMinSize)("1") }] : []),
          ],
          clear: clearFacets,
          content: <FieldGroup layout="filters" className="grid-cols-2 lg:grid-cols-2 2xl:grid-cols-4 [&_[data-slot=field]]:gap-1.5">
            <ClassFilter label="行业" value={industry} choices={data?.industries ?? []} onChange={changeFilter(setIndustry)} />
            <ClassFilter label="题材" value={theme} choices={data?.themes ?? []} onChange={changeFilter(setTheme)} />
            <SelectField label="近期强弱" value={strength} options={{ [all]: "全部", ...strengths }} onChange={changeFilter(setStrength)} />
            <SelectField label="最少成员" value={minSize} options={[
              { value: "1", label: "不限" }, { value: "8", label: "至少 8 只" },
              { value: "15", label: "至少 15 只" }, { value: "30", label: "至少 30 只" },
            ]} onChange={changeFilter(setMinSize)} />
          </FieldGroup>,
        }} status={coverage ? <>
          <span>已核验行业 {count.format(coverage.industry_classified)} 只</span>
          <span>已有题材关联 {count.format(coverage.theme_classified)} 只</span>
          {!coverage.theme_complete ? <span>
            相似度仅计已核验的共同题材{coverage.theme_as_of ? ` · 观察日 ${coverage.theme_as_of}` : " · 暂无可用题材目录"}
          </span> : null}
        </> : undefined} />
      {feedback ? <CardContent>{feedback}</CardContent> : coverage && q ? (
        <CardContent className="grid gap-3">
            <section aria-label="股票定位结果" className="grid gap-2">
              <h3 className="text-sm font-medium">股票定位结果</h3>
              {list.isPlaceholderData || search.trim() !== q ? <LoadingState>正在查找股票…</LoadingState>
                : data?.matches?.length ? <div className="flex flex-wrap gap-2">
                  {data.matches.map((match) => match.cluster_id
                    ? <Button key={match.symbol} type="button" size="sm" variant="outline" aria-haspopup="dialog"
                      onClick={(event) => open(event.currentTarget, match.cluster_id!, match.cluster_name ?? match.name, match.symbol)}>
                      {match.name} {match.symbol} · {match.cluster_name}
                    </Button>
                    : <Badge key={match.symbol} variant="secondary">{match.name} {match.symbol} · {matchStatuses[match.status]}</Badge>)}
                </div> : <p className="text-sm text-muted-foreground">该交易日未找到匹配的股票。</p>}
            </section>
        </CardContent>
      ) : null}
    </Card>
    {overview ? <ClusterMap key={data?.trade_date}
      groups={overview} onOpen={(trigger, group) => open(trigger, group.id, group.name)} /> : null}
    </WorkspaceSplit>
    {data?.status === "ok" && !list.isError ? <>
      <Card>
        <MarketBoardHeader title="聚类板块列表" />
        {rows.length ? <MarketBoardTable label="聚类板块列表" summary={`${count.format(total)} 个板块`}
          aria-busy={list.isPlaceholderData} rows={rows} columns={groupColumns} rowKey={(row) => row.id}
          pageSize={groupPageSize} controlledPageSize={size} pageSizeOptions={pageSizeOptions}
          pageIndex={page} onPageChange={setPage} onPageSizeChange={(next) => { setSize(next); setPage(0); }}
          serverPage={{ total, sort, onSortChange: setSort, pending: list.isPlaceholderData }} />
          : <CardContent><EmptyState title="没有符合条件的聚类" action={<Button type="button" variant="outline" size="sm"
            onClick={() => { clearFacets(); setSearch(""); }}>清除筛选</Button>} /></CardContent>}
      </Card>
    </> : null}
    <Dialog open={Boolean(selection)} onOpenChange={(open) => { if (!open) setSelection(undefined); }}>
      {selection ? <DialogContent size="analysis" onCloseAutoFocus={(event) => {
        if (detailsTrigger.current?.isConnected) {
          event.preventDefault();
          detailsTrigger.current.focus();
        }
      }}>
        <DialogHeader>
          <DialogTitle>{selection.name}</DialogTitle>
          <DialogDescription>{selection.day} 收盘 · 查看共同走势、归组依据和成员变化</DialogDescription>
        </DialogHeader>
        <ClusterInspection key={`${selection.day}:${selection.id}:${selection.focus ?? ""}`} selection={selection} />
      </DialogContent> : null}
    </Dialog>
  </MarketBoardsPage>;
}

function MemberPriceEvidence({ row }: { row: ClusterDetail["members"][number] }) {
  const score = row.price_similarity == null ? "—" : percent.format(row.price_similarity);
  if (row.peer_support == null) return score;
  return <Popover>
    <PopoverTrigger asChild>
      <Button type="button" variant="link" className="h-auto p-0 tabular-nums" aria-label={`查看${row.name}的走势证据`}>{score}</Button>
    </PopoverTrigger>
    <PopoverContent align="end" collisionPadding={8} aria-label={`${row.name}的走势证据`} className="w-[min(18rem,calc(100vw-2rem))] text-sm">
      <dl className="grid grid-cols-[1fr_auto] gap-x-3 gap-y-2 tabular-nums">
        <dt>近 20 日与代表股相关</dt><dd>{row.recent_correlation == null ? "—" : correlation.format(row.recent_correlation)}</dd>
        <dt>前 20 日与代表股相关</dt><dd>{row.prior_correlation == null ? "—" : correlation.format(row.prior_correlation)}</dd>
        <dt>第 41–80 个交易日相关</dt><dd>{row.earlier_correlation == null ? "—" : correlation.format(row.earlier_correlation)}</dd>
        <dt>与同组其他股票双窗联动</dt><dd>{percent.format(row.peer_support)}</dd>
      </dl>
    </PopoverContent>
  </Popover>;
}

function ClusterInspection({ selection }: { selection: Selection }) {
  const { accessToken, user } = useSession();
  const chart = useInstrumentMarketDialog();
  const [page, setPage] = useState(0);
  const [size, setSize] = useState(memberPageSize);
  const [sort, setSort] = useState<MemberSort>();
  const [paired, setPaired] = useState<readonly [LinkMember, LinkMember]>();
  const comparisonHeading = useRef<HTMLHeadingElement>(null);
  const params = new URLSearchParams({ offset: String(page * size), limit: String(size) });
  if (selection.focus) params.set("focus", selection.focus);
  if (sort) {
    params.set("sort_by", sort.column);
    params.set("direction", sort.direction === "ascending" ? "asc" : "desc");
  }
  const result = useQuery({
    queryKey: ["stock-cluster", user?.id, selection.day, selection.id, params.toString()],
    queryFn: ({ signal }) => getJson<ClusterDetail>(
      `/api/v1/market-monitor/stock-clusters/${selection.day}/${encodeURIComponent(selection.id)}?${params}`, accessToken!, signal,
    ),
    enabled: Boolean(accessToken),
    placeholderData: keepPreviousData,
    staleTime: 300_000,
  });
  if (result.isError) return <ApiErrorAlert error={result.error} onRetry={() => void result.refetch()} />;
  if (!result.data) return <LoadingState>正在读取聚类成员…</LoadingState>;
  const { summary, members, comparison, path_dates, added, removed, total } = result.data;
  const lastPage = Math.max(0, Math.ceil(total / size) - 1);
  if (!result.isPlaceholderData && page > lastPage) setPage(lastPage);
  return <div className="grid min-w-0 gap-4">
    <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm sm:grid-cols-3 lg:grid-cols-6">
      <div><dt className="text-muted-foreground">代表股票</dt><dd>{summary.representative_name}</dd></div>
      <div><dt className="text-muted-foreground">组内相关系数</dt><dd className="tabular-nums">{correlation.format(summary.correlation)}</dd></div>
      {summary.stable_pair_ratio == null ? null : <div><dt className="text-muted-foreground">双窗联动占比</dt><dd className="tabular-nums">{percent.format(summary.stable_pair_ratio)}</dd></div>}
      <div><dt className="text-muted-foreground">1 日超额中位数</dt><dd className={marketTone(summary.excess1 ?? null)}>{formatMarketPercent(summary.excess1 ?? null)}</dd></div>
      <div><dt className="text-muted-foreground">5 日超额中位数</dt><dd className={marketTone(summary.excess5 ?? null)}>{formatMarketPercent(summary.excess5 ?? null)}</dd></div>
      <div><dt className="text-muted-foreground">20 日超额中位数</dt><dd className={marketTone(summary.excess20 ?? null)}>{formatMarketPercent(summary.excess20 ?? null)}</dd></div>
    </dl>
    <StockClusterRelationships day={selection.day} id={selection.id} initialFocus={selection.focus} total={total}
      onCompare={(members) => {
        setPaired(members);
        comparisonHeading.current?.focus({ preventScroll: true });
        comparisonHeading.current?.scrollIntoView({ block: "nearest" });
      }} />
    <div className="grid gap-2 text-sm sm:grid-cols-2">
      {(["industries", "themes"] as const).map((key) => <div className="grid gap-1" key={key}>
        <h3 className="font-medium">{key === "industries" ? "行业分布" : "共同题材"}</h3>
        <div className="flex flex-wrap gap-1.5">{summary[key].length ? summary[key].slice(0, 8).map((tag) =>
          <Badge variant="secondary" key={tag.code}>{tag.name} {tag.count}/{total}</Badge>) : <span className="text-muted-foreground">暂无可核验证据</span>}</div>
      </div>)}
    </div>
    <Card variant="inset" density="compact">
      <CardHeader layout="toolbar">
        <div className="grid gap-1">
          <CardTitle asChild><h3 ref={comparisonHeading} tabIndex={-1}>{paired ? "配对走势对照" : "近 20 个交易日累计超额收益"}</h3></CardTitle>
          <p className="text-sm text-muted-foreground">{paired ? "两只股票近 20 个交易日的累计超额收益。" : "对照同一期间的沪深 A 股等权日收益，最多显示四只有完整样本的成员。"}</p>
        </div>
        {paired ? <Button type="button" variant="outline" size="sm" onClick={() => {
          setPaired(undefined);
          comparisonHeading.current?.focus();
        }}>返回组内走势</Button> : null}
      </CardHeader>
      <CardContent>{comparison.length ? <ClusterChart label="聚类成员累计超额收益走势图" unit="收益率"
        categories={path_dates} lines={(paired ?? comparison).map((row) => ({ name: `${row.name} ${row.symbol}`, points: [...row.excess_path] }))}
        reference={zeroLine} height="compact" formatValue={formatMarketPercent} />
        : <EmptyState title="成员的完整走势样本不足" />}</CardContent>
    </Card>
    {summary.previous_id && (added.length || removed.length) ? <div className="grid gap-1 text-sm">
      <h3 className="font-medium">较上一快照的成员变化</h3>
      {added.length ? <details><summary>新增 {added.length} 只</summary><p>{added.join("、")}</p></details> : null}
      {removed.length ? <details><summary>移出 {removed.length} 只</summary><p>{removed.join("、")}</p></details> : null}
    </div> : null}
    <div className="grid gap-2">
      <h3 className="font-medium">成员与归组依据</h3>
      <p className="text-sm text-muted-foreground">相似度以代表股票为参照。点击走势相似度可查看分段相关系数及同组联动占比。</p>
      <DataTable aria-label="聚类成员" scrollLabel="滚动查看成员归组依据" density="compact" className="min-w-[60rem]"
        aria-busy={result.isPlaceholderData} rows={members} columns={memberColumns}
        pageSize={memberPageSize} controlledPageSize={size} pageSizeOptions={pageSizeOptions}
        pageIndex={page} onPageChange={setPage} onPageSizeChange={(next) => { setSize(next); setPage(0); }}
        serverPage={{ total, sort, onSortChange: setSort, pending: result.isPlaceholderData }}>
        {(shown) => shown.map((row) => <TableRow key={row.symbol} className={cn(row.symbol === selection.focus && "bg-muted/60")}>
          <TableCell><Button type="button" variant="link" className="h-auto p-0 text-left" disabled={!chart}
            onClick={() => chart?.open({ kind: "stock", symbol: row.symbol, name: row.name }, "chart")}>
            {row.name}
          </Button><p className="text-xs text-muted-foreground">{row.symbol}{row.symbol === summary.representative ? " · 代表" : ""}</p></TableCell>
          <TableCell numeric className={marketTone(row.excess1 ?? null)}>{formatMarketPercent(row.excess1 ?? null)}</TableCell>
          <TableCell>{[row.level_one, row.level_two].filter(Boolean).join(" · ") || "—"}</TableCell>
          <TableCell>{row.themes.length ? <div className="max-w-44">
            {row.themes.length > 3 ? <Popover><PopoverTrigger asChild>
              <Button type="button" variant="link" className="h-auto whitespace-normal p-0 text-left">{row.themes.slice(0, 3).join("、")} 等 {row.themes.length} 个</Button>
            </PopoverTrigger><PopoverContent aria-label={`${row.name}的已核验题材`} className="max-h-64 overflow-y-auto text-sm">{row.themes.join("、")}</PopoverContent></Popover>
              : row.themes.join("、")}
          </div> : "—"}</TableCell>
          <TableCell numeric>{percent.format(row.similarity)}</TableCell>
          <TableCell numeric><MemberPriceEvidence row={row} /></TableCell>
          <TableCell numeric>{row.theme_similarity == null ? "—" : percent.format(row.theme_similarity)}</TableCell>
          <TableCell numeric>{row.industry_similarity == null ? "—" : percent.format(row.industry_similarity)}</TableCell>
        </TableRow>)}
      </DataTable>
    </div>
  </div>;
}
