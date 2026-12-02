"use client";

import { useQuery } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";
import dynamic from "next/dynamic";
import { useId, useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DataTable } from "@/components/ui/data-table";
import { FactGrid } from "@/components/ui/fact-grid";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { TableCell, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useSession } from "@/features/auth/session-context";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import {
  fetchPolicyCapitalEtf, fetchPolicyCapitalNotices, fetchPolicyCapitalStock, fetchPolicyCapitalWatchlist,
} from "@/lib/api/policy-capital";
import { formatChinaDateTime } from "@/lib/time";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { beijingStockMessage, isBeijingStock } from "./stock-listing";

const Chart = dynamic(() => import("@/features/metrics/metric-series-chart").then((module) => module.MetricSeriesChart), { ssr: false });
const Archive = dynamic(() => import("./policy-capital-workspace").then((module) => module.PolicyCapitalWorkspace));
const csrc = "https://www.csrc.gov.cn/csrc/c100028/common_xq_list.shtml";
const stockDocumentation = "https://tushare.pro/document/2?doc_id=62";
const etfDocumentation = "https://tushare.pro/document/2?doc_id=207";
const feedLifetime = 5 * 60_000;
const watchStocks = [["601398.SH", "工商银行"], ["601939.SH", "建设银行"], ["601988.SH", "中国银行"], ["601288.SH", "农业银行"]] as const;
const tierLabels = { stabilization: "稳市主体", capital_operator: "国资运营", long_term: "长期配置" } as const;
const units = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 });
const signedUnits = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2, signDisplay: "exceptZero" });
const percents = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
function formatQuantity(value: string | number | null | undefined, unit: "股" | "份", signed = false) {
  if (value == null) return "—";
  const number = Number(value);
  const [scale, prefix] = Math.abs(number) >= 1e8 ? [1e8, "亿"] : Math.abs(number) >= 1e4 ? [1e4, "万"] : [1, ""];
  return `${(signed ? signedUnits : units).format(number / scale)} ${prefix}${unit}`;
}
const chartValue = (value: string | number | null | undefined) => value == null ? null : Number(value) / 1e8;

type Access = { token: string; owner: string };
type Status = OpenApiSchemas["PolicyCapitalNoticesFeed"]["status"];

export function PolicyCapitalMonitor() {
  const { status, accessToken, user } = useSession();
  if (status === "loading") return <LoadingState>正在恢复登录状态</LoadingState>;
  if (!accessToken || !user) return <LoginRequiredState>登录后查看政策资金监测。</LoginRequiredState>;
  const access = { token: accessToken, owner: user.id };
  return <Tabs defaultValue="holdings" className="min-w-0">
    <TabsList aria-label="政策资金证据">
      <TabsTrigger value="holdings">实名持股</TabsTrigger>
      <TabsTrigger value="notices">官方公告</TabsTrigger>
      <TabsTrigger value="etf">ETF 份额</TabsTrigger>
      <TabsTrigger value="archive">历史研究</TabsTrigger>
    </TabsList>
    <TabsContent value="holdings" className="mt-3"><StockHoldings {...access} /></TabsContent>
    <TabsContent value="notices" className="mt-3"><Notices {...access} /></TabsContent>
    <TabsContent value="etf" className="mt-3"><EtfShares {...access} /></TabsContent>
    <TabsContent value="archive" className="mt-3"><Archive /></TabsContent>
  </Tabs>;
}

function SourceLink({ href, children }: { href: string; children: string }) {
  return <Button asChild variant="outline" size="sm"><a href={href} target="_blank" rel="noreferrer">
    {children}<ExternalLink aria-hidden="true" />
  </a></Button>;
}

function FeedState({ status, connector, retry }: { status?: Status; connector: "tushare" | "csrc_public"; retry: () => void }) {
  if (status === "unconfigured" || status === "permission") return <EmptyState
    title={status === "permission" ? "数据源凭证或接口权限不足" : "数据源尚未启用"}
    actionItems={[{ href: `/data/sources?connector=${connector}`, label: "查看数据源配置" }]} />;
  if (status === "unavailable") return <EmptyState title="上游数据暂时不可用">
    <Button type="button" variant="outline" size="sm" onClick={retry}>重试读取</Button>
  </EmptyState>;
  return null;
}

function Notices({ token, owner }: Access) {
  const [page, setPage] = useState(1);
  const query = useQuery({ queryKey: ["policy-capital-notices", owner, page],
    queryFn: ({ signal }) => fetchPolicyCapitalNotices(token, page, signal), staleTime: feedLifetime,
    refetchInterval: page === 1 ? 30 * 60_000 : false, retry: false });
  const feed = query.data;
  const items = feed?.items ?? [];
  return <Card>
    <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
      <div className="min-w-0"><CardTitle asChild><h2>官方公告与政策表态</h2></CardTitle>
        <CardDescription>按证监会官网要闻标题追踪相关机构。实际增减持及数量以原文为准。</CardDescription></div>
      <div className="flex flex-wrap gap-2">
        <Button type="button" size="sm" variant="outline" disabled={query.isFetching} onClick={() => void query.refetch()}>刷新公告</Button>
        <SourceLink href={csrc}>证监会官网</SourceLink>
      </div>
    </CardHeader>
    <CardContent className="grid gap-3">
      {query.isPending ? <LoadingState>正在读取监管公告</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      <FeedState status={feed?.status} connector="csrc_public" retry={() => void query.refetch()} />
      {feed?.scanned_from && feed.scanned_to ? <p className="text-sm tabular-nums text-muted-foreground">
        本批扫描 {feed.scanned_from} 至 {feed.scanned_to} · 最近读取 {formatChinaDateTime(feed.checked_at)}
      </p> : null}
      {feed?.status === "empty" ? <EmptyState title="本批要闻未检索到相关公告">
        {feed.next_page ? "可继续查阅更早批次。" : undefined}
      </EmptyState> : null}
      {items.length ? <ul className="grid gap-3">
        {items.map((row) => <li key={row.url} className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 border-b pb-2 text-sm">
          <a href={row.url} target="_blank" rel="noreferrer" className="min-w-0 break-words font-medium text-primary underline underline-offset-4">{row.title}</a>
          <time dateTime={row.published_at} className="text-xs tabular-nums text-muted-foreground">{formatChinaDateTime(row.published_at)}</time>
        </li>)}
      </ul> : null}
      {page > 1 || feed?.next_page ? <div className="flex flex-wrap justify-end gap-2">
        <Button size="sm" variant="outline" disabled={page === 1 || query.isFetching} onClick={() => setPage(Math.max(1, page - 5))}>较新批次</Button>
        <Button size="sm" variant="outline" disabled={!feed?.next_page || query.isFetching}
          onClick={() => { if (feed?.next_page) setPage(feed.next_page); }}>查更早公告</Button>
      </div> : null}
    </CardContent>
  </Card>;
}

function StockHoldings({ token, owner }: Access) {
  const id = useId();
  const [symbol, setSymbol] = useState<string>(watchStocks[0][0]);
  const [input, setInput] = useState<string>(watchStocks[0][0]);
  const [invalid, setInvalid] = useState(false);
  const query = useQuery({ queryKey: ["policy-capital-stock", owner, symbol],
    queryFn: ({ signal }) => fetchPolicyCapitalStock(token, symbol, signal), staleTime: feedLifetime,
    refetchInterval: 60 * 60_000, retry: false });
  const feed = query.data;
  const items = feed?.items ?? [];
  const select = (next: string) => { setSymbol(next); setInput(next); setInvalid(false); };
  return <Card>
    <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
      <div className="min-w-0"><CardTitle asChild><h2>个股实名持股</h2></CardTitle>
        <CardDescription>追踪近两年定期报告中的前十大流通股东，按已登记主体精确匹配。主体类型用于识别股东，持股用途以原披露为准。</CardDescription></div>
      <SourceLink href={stockDocumentation}>TuShare 数据说明</SourceLink>
    </CardHeader>
    <CardContent className="grid gap-4">
      <form className="grid gap-2" onSubmit={(event) => {
        event.preventDefault();
        const normalized = input.trim().toUpperCase();
        if (!/^\d{6}\.(SH|SZ)$/.test(normalized)) { setInvalid(true); return; }
        if (normalized === symbol) void query.refetch();
        select(normalized);
      }}>
        <FieldGroup className="gap-2 sm:grid sm:grid-cols-[minmax(11rem,15rem)_minmax(12rem,18rem)_auto] sm:items-start">
          <Field><FieldLabel htmlFor={`${id}-quick`}>常查标的</FieldLabel>
            <Select value={watchStocks.some(([code]) => code === symbol) ? symbol : "custom"} onValueChange={(code) => { if (code !== "custom") select(code); }}>
              <SelectTrigger id={`${id}-quick`} className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>{watchStocks.map(([code, name]) => <SelectItem key={code} value={code}>{name} · {code}</SelectItem>)}
                <SelectItem value="custom" disabled>自定义标的</SelectItem>
              </SelectGroup></SelectContent>
            </Select></Field>
          <Field><FieldLabel htmlFor={`${id}-stock`}>证券代码</FieldLabel>
            <Input id={`${id}-stock`} aria-describedby={`${id}-code-help`} aria-invalid={invalid} value={input} maxLength={14}
              onChange={(event) => { setInput(event.target.value); setInvalid(false); }} />
            <FieldDescription id={`${id}-code-help`} className={invalid ? "text-danger" : undefined}>
              {isBeijingStock(input) ? beijingStockMessage : invalid ? "请填写带交易所后缀的沪深 A 股代码。" : "例如 601398.SH、000001.SZ"}
            </FieldDescription></Field>
          <Button type="submit" size="sm" variant="outline" className="justify-self-start sm:mt-6" disabled={query.isFetching}>查询持股</Button>
        </FieldGroup>
      </form>
      {query.isPending ? <LoadingState>正在读取实名持股</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      <FeedState status={feed?.status} connector="tushare" retry={() => void query.refetch()} />
      {feed?.latest_report_on ? <FactGrid facts={[
        { label: "标的", value: feed.symbol }, { label: "最近报告期末", value: feed.latest_report_on },
        { label: "最近读取", value: formatChinaDateTime(feed.checked_at) },
      ]} /> : null}
      {feed && (feed.excluded_rows ?? 0) > 0 ? <p role="status" className="text-sm text-muted-foreground">
        已排除 {feed.excluded_rows} 条字段有缺失或存在冲突的记录。
      </p> : null}
      {feed?.status === "empty" || feed?.status === "partial" && !items.length ? <EmptyState title="可用披露中暂无匹配的实名股东" /> : null}
      {items.length ? <>
        <p className="text-xs text-muted-foreground">变动与上一季度的同口径实名披露相比，可能包含股本变化。离开披露名单后，后续持仓无法从这份榜单确认。</p>
        <DataTable rows={items} aria-label="实名持股明细" scrollLabel="横向浏览实名持股" pageSize={12} resetKey={symbol}
          columns={[{ label: "股东" }, { label: "报告期末" }, { label: "公告日" }, { label: "持股数", className: "text-right" },
            { label: "流通股占比", className: "text-right" }, { label: "较上季变动", className: "text-right" }]}>
          {(rows) => rows.map((row) => <TableRow key={`${row.entity.id}:${row.report_on}`}>
            <TableCell className="min-w-44 whitespace-normal"><span className="font-medium">{row.holder}</span>
              <span className="mt-0.5 block text-xs text-muted-foreground">主体类型 · {tierLabels[row.entity.tier as keyof typeof tierLabels] ?? "已登记主体"}</span></TableCell>
            <TableCell className="tabular-nums">{row.report_on}</TableCell><TableCell className="tabular-nums">{row.disclosed_on}</TableCell>
            <TableCell numeric>{formatQuantity(row.shares, "股")}</TableCell>
            <TableCell numeric>{row.float_ratio == null ? "—" : percents.format(Number(row.float_ratio))}</TableCell>
            <TableCell numeric>{formatQuantity(row.change_shares, "股", true)}</TableCell>
          </TableRow>)}
        </DataTable>
      </> : null}
    </CardContent>
  </Card>;
}

function EtfShares({ token, owner }: Access) {
  const id = useId();
  const [symbol, setSymbol] = useState("510300.SH");
  const [days, setDays] = useState("120");
  const list = useQuery({ queryKey: ["policy-capital-watchlist", owner], queryFn: ({ signal }) => fetchPolicyCapitalWatchlist(token, signal),
    staleTime: feedLifetime, retry: false });
  const query = useQuery({ queryKey: ["policy-capital-etf-shares", owner, symbol, days],
    queryFn: ({ signal }) => fetchPolicyCapitalEtf(token, symbol, days, signal), staleTime: feedLifetime,
    refetchInterval: 15 * 60_000, retry: false });
  const feed = query.data;
  const records = feed?.items ?? [];
  const latest = records.find(({ day }) => day === feed?.latest_observation);
  return <Card>
    <CardHeader className="flex-row flex-wrap items-start justify-between gap-3">
      <div className="min-w-0"><CardTitle asChild><h2>宽基 ETF 份额</h2></CardTitle>
        <CardDescription>观察产品总份额和相邻交易日变动。公开份额无法识别买卖账户，也可能受份额拆并影响。</CardDescription></div>
      <div className="flex flex-wrap gap-2">
        <Button type="button" size="sm" variant="outline" disabled={query.isFetching} onClick={() => void query.refetch()}>刷新份额</Button>
        <SourceLink href={etfDocumentation}>TuShare 数据说明</SourceLink>
      </div>
    </CardHeader>
    <CardContent className="grid min-w-0 gap-4">
      <FieldGroup className="gap-2 sm:grid sm:grid-cols-[minmax(13rem,19rem)_10rem]">
        <Field><FieldLabel htmlFor={`${id}-etf`}>宽基产品</FieldLabel>
          <Select value={symbol} onValueChange={setSymbol}>
            <SelectTrigger id={`${id}-etf`} className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent>{list.data?.baskets.map((basket) => <SelectGroup key={basket.index}>
              {basket.symbols.map((code) => <SelectItem key={code} value={code}>{basket.index} · {code}</SelectItem>)}
            </SelectGroup>) ?? <SelectGroup><SelectItem value="510300.SH">沪深300 · 510300.SH</SelectItem></SelectGroup>}</SelectContent>
          </Select></Field>
        <Field><FieldLabel htmlFor={`${id}-duration`}>载入区间</FieldLabel>
          <Select value={days} onValueChange={setDays}>
            <SelectTrigger id={`${id}-duration`} className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup><SelectItem value="120">近 120 天</SelectItem><SelectItem value="365">近一年</SelectItem></SelectGroup></SelectContent>
          </Select></Field>
      </FieldGroup>
      {list.isError ? <ApiErrorAlert error={list.error} onRetry={() => void list.refetch()} /> : null}
      {query.isPending ? <LoadingState>正在读取 ETF 份额</LoadingState> : null}
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
      <FeedState status={feed?.status} connector="tushare" retry={() => void query.refetch()} />
      {feed?.status === "empty" ? <EmptyState title="所选区间暂无可用份额" /> : null}
      {latest ? <>
        <FactGrid facts={[
          { label: "最新份额日期", value: latest.day }, { label: "总份额", value: formatQuantity(latest.shares, "份") },
          { label: "较前一交易日变动", value: formatQuantity(latest.change_shares, "份", true) },
          { label: "最近应查交易日", value: feed?.expected_session ?? "—" }, { label: "最近读取", value: formatChinaDateTime(feed?.checked_at) },
        ]} />
        {feed?.status === "partial" ? <p role="status" className="text-sm text-muted-foreground">部分交易日份额尚未齐备，缺口两侧的变动留空。</p> : null}
        <Chart key={`${symbol}:${days}`} label="ETF 份额历史" range={{ start: records[0].day, end: records.at(-1)!.day }} plots={[
          { id: "fund-shares", name: "基金总份额", unit: "number", unitLabel: "总份额（亿份）", chart: "line",
            points: records.map((row) => [row.day, chartValue(row.shares)]) },
          { id: "fund-change", name: "较前一交易日变动", unit: "number", unitLabel: "份额变动（亿份）", chart: "bar",
            color: "--market-rise", colorNegative: "--market-fall", points: records.map((row) => [row.day, chartValue(row.change_shares)]) },
        ]} />
      </> : null}
    </CardContent>
  </Card>;
}
