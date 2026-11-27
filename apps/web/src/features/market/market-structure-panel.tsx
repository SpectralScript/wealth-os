"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent } from "@/components/ui/tabs";
import { useSession } from "@/features/auth/session-context";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import { MarketWorkspaceTabs } from "./market-workspace-layout";
import { formatMarketNumber, formatMarketPercent, marketTone, readMarketStructure } from "./market-monitor-client";

type Group = OpenApiSchemas["SectorGroupRead"];
type Sector = OpenApiSchemas["SectorStructureRead"];
type Style = OpenApiSchemas["MarketStyleRead"];
const sectorViews = [
  { value: "industries", label: "行业主线" },
  { value: "themes", label: "主题观察" },
  { value: "styles", label: "风格对照" },
] as const;
const sortOptions = {
  absolute: "绝对收益", relative: "相对收益", breadth: "MA20 以上占比",
  persistence: "强势持续率", amount: "成交额",
} as const;
type SortMetric = keyof typeof sortOptions;
const counts = new Intl.NumberFormat("zh-CN");
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 1 });
const progressText = (value?: number | null) => value == null ? "—" : percent.format(value);
const pointsText = (value?: number | null) => value == null ? "—" : formatMarketNumber(value * 100, true);

export function MarketStructurePanel() {
  const id = useId();
  const { accessToken, user } = useSession();
  const details = useInstrumentMarketDialog();
  const [period, setPeriod] = useState("20");
  const query = useQuery({
    queryKey: ["market-monitor-structure", user?.id],
    queryFn: ({ signal }) => readMarketStructure(accessToken!, signal),
    enabled: !!accessToken, retry: false, staleTime: 60_000,
    refetchInterval: (query) => query.state.data?.status === "loading" ? 4_000 : 300_000,
  });
  const data = query.data;
  const available = !!data?.trade_date;
  const pending = query.isPending || data?.status === "loading";
  const open = (row: { name: string; symbol: string }) => details?.open({
    kind: row.symbol === "CN-A-EW" ? "equal-weight" : "index", name: row.name, symbol: row.symbol,
  });
  return <section id="market-structure" aria-labelledby={`${id}-title`} className="grid min-w-0 scroll-mt-24 gap-3">
    <Card className="min-w-0 shadow-none">
      {!available || !data ? <>
        <CardHeader className="px-4 py-3"><CardTitle asChild className="text-base"><h2 id={`${id}-title`}>板块结构</h2></CardTitle></CardHeader>
        <CardContent className="px-4 pb-4">
          {pending ? <LoadingState>正在核验板块行情与历史成分…</LoadingState> :
            data?.status === "unconfigured" ? <EmptyState title="TuShare 数据源尚未启用"
              action={<Button asChild variant="outline" size="sm"><Link href="/data/sources">查看数据源</Link></Button>} /> :
              <EmptyState title="暂无可用的板块结构"
                action={<Button variant="outline" size="sm" onClick={() => void query.refetch()}>重试</Button>} />}
        </CardContent>
      </> : <Tabs defaultValue="industries" activationMode="manual" className="min-w-0">
        <CardHeader className="gap-3 px-4 py-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <CardTitle asChild className="text-base"><h2 id={`${id}-title`}>板块结构</h2></CardTitle>
              <p className="text-xs text-muted-foreground">{data.trade_date} 收盘</p>
            </div>
            <FieldGroup className="w-auto">
              <Field orientation="horizontal" className="w-auto gap-2">
                <FieldLabel htmlFor={`${id}-period`} className="shrink-0">收益周期</FieldLabel>
                <Select value={period} onValueChange={setPeriod}>
                  <SelectTrigger id={`${id}-period`} className="h-8 w-auto"><SelectValue /></SelectTrigger>
                  <SelectContent><SelectGroup>
                    {["5", "20", "60"].map((value) => <SelectItem key={value} value={value}>{value} 日</SelectItem>)}
                  </SelectGroup></SelectContent>
                </Select>
              </Field>
            </FieldGroup>
          </div>
          {pending || query.isError || data.status === "incomplete" ? <p className="text-xs text-muted-foreground" role="status">
            {pending ? "正在更新板块数据，先显示已核验结果。" : "部分日线或成分尚未核齐，缺失指标留空。"}
          </p> : null}
        </CardHeader>
        <div className="px-4"><MarketWorkspaceTabs label="板块分类" views={sectorViews} /></div>
        <TabsContent value="industries" className="mt-0">
          <SectorTable group={data.industries} period={period} dates={data.rank_dates} tradeDate={data.trade_date ?? ""}
            reference={data.reference_returns[period]} onOpen={open} />
        </TabsContent>
        <TabsContent value="themes" className="mt-0">
          <SectorTable group={data.themes} period={period} dates={data.rank_dates} tradeDate={data.trade_date ?? ""}
            reference={data.reference_returns[period]} themes onOpen={open} />
        </TabsContent>
        <TabsContent value="styles" className="mt-0">
          <StyleTable rows={data.styles} period={period} onOpen={open} />
        </TabsContent>
      </Tabs>}
    </Card>
  </section>;
}

function SectorTable({ group, period, dates, tradeDate, reference, themes = false, onOpen }: {
  group: Group; period: string; dates: string[]; tradeDate: string; reference?: number | null;
  themes?: boolean; onOpen: (row: Sector) => void;
}) {
  const id = useId();
  const [sort, setSort] = useState<SortMetric>("absolute");
  const [positive, setPositive] = useState(false);
  const [keyword, setKeyword] = useState("");
  const search = keyword.trim().toUpperCase();
  function value(row: Sector) {
    return {
      absolute: row.strengths[period]?.absolute_return,
      relative: row.strengths[period]?.relative_return,
      breadth: row.internals?.above_ma20,
      persistence: row.persistence.ratio,
      amount: row.internals?.amount_cny,
    }[sort];
  }
  const rows = group.rows
    .filter((row) => !search || row.name.toUpperCase().includes(search) || row.symbol.toUpperCase().includes(search))
    .filter((row) => !positive || ((row.strengths[period]?.absolute_return ?? 0) > 0 &&
      (row.strengths[period]?.relative_return ?? 0) > 0))
    .sort((a, b) => (value(b) ?? -Infinity) - (value(a) ?? -Infinity));
  return <>
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-4 py-2.5">
      <p className="text-xs text-muted-foreground">
        {themes ? "中证主题观察组" : "申万 2021 一级行业"} · 中证全指同期 {formatMarketPercent(reference ?? null)}
      </p>
      <FieldGroup className="w-auto flex-row flex-wrap items-center gap-x-3 gap-y-2">
        <Input type="search" aria-label={themes ? "筛选主题" : "筛选行业"} placeholder="名称或代码"
          className="h-8 w-40" value={keyword} onChange={(event) => setKeyword(event.target.value)} />
        <Field orientation="horizontal" className="w-auto gap-2">
          <FieldLabel htmlFor={`${id}-sort`}>排序</FieldLabel>
          <Select value={sort} onValueChange={(value: SortMetric) => setSort(value)}>
            <SelectTrigger className="h-8 w-auto" id={`${id}-sort`}><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>{Object.entries(sortOptions).map(([key, label]) => (
              <SelectItem key={key} value={key}>{label}</SelectItem>
            ))}</SelectGroup></SelectContent>
          </Select>
        </Field>
        <Field orientation="horizontal" className="w-auto gap-2">
          <Checkbox id={`${id}-positive`} checked={positive} onCheckedChange={(state) => setPositive(state === true)} />
          <FieldLabel htmlFor={`${id}-positive`}>仅看绝对与相对均为正</FieldLabel>
        </Field>
      </FieldGroup>
    </div>
    {rows.length ? <div className="min-w-0 [&>div]:max-h-[35rem]">
      <Table aria-label={themes ? "主题强度与内部广度" : "行业强度与内部广度"}
        className="min-w-[54rem] [&_td]:px-3 [&_td]:py-2 [&_th]:h-9 [&_th]:whitespace-nowrap [&_th]:px-3">
        <TableHeader className="sticky top-0 z-10 bg-muted"><TableRow>
          <TableHead className="pl-4">{themes ? "主题" : "行业"}</TableHead>
          <TableHead className="text-right">绝对收益</TableHead>
          <TableHead className="text-right">相对收益（百分点）</TableHead>
          <TableHead className="text-right">上涨占比</TableHead>
          <TableHead className="text-right">MA20 以上</TableHead>
          <TableHead className="text-right">广度五日变化</TableHead>
          <TableHead className="text-right">成交额</TableHead>
          <TableHead className="pr-4">近 10 日前 {group.top_k}</TableHead>
        </TableRow></TableHeader>
        <TableBody>{rows.map((row) => {
          const result = row.strengths[period];
          const details = row.internals;
          return <TableRow key={row.symbol} className="tabular-nums">
            <TableCell className="pl-4">
              <Button size="sm" variant="link" className="h-auto p-0 text-foreground" onClick={() => onOpen(row)}>{row.name}</Button>
              {row.trade_date !== tradeDate ? <span className="block text-xs text-muted-foreground">
                {row.trade_date ? `${row.trade_date} · 延迟` : "暂无指数行情"}
              </span> : null}
              {themes && row.membership_date ? <span className="block text-xs text-muted-foreground">成分 {row.membership_date}</span> : null}
            </TableCell>
            <TableCell className={cn("text-right font-medium", marketTone(result?.absolute_return ?? null))}>
              {formatMarketPercent(result?.absolute_return ?? null)}
            </TableCell>
            <TableCell className={cn("text-right", marketTone(result?.relative_return ?? null))}>{pointsText(result?.relative_return)}</TableCell>
            <TableCell className="text-right">{progressText(details?.advance_ratio)}
              {details?.advance_eligible ? <span className="block text-xs text-muted-foreground">{counts.format(details.advance_eligible)} 只有效</span> : null}
            </TableCell>
            <TableCell className="text-right">{progressText(details?.above_ma20)}
              {details?.ma20_eligible ? <span className="block text-xs text-muted-foreground">{counts.format(details.ma20_eligible)} 只有效</span> : null}
            </TableCell>
            <TableCell className={cn("text-right", marketTone(details?.above_ma20_change_5 ?? null))}>
              {pointsText(details?.above_ma20_change_5)}
              {row.breadth_weakening ? <Badge variant="secondary" className="ml-2">指数涨、广度降</Badge> : null}
            </TableCell>
            <TableCell className="text-right">{details?.amount_cny == null ? "—" : `${formatMarketNumber(details.amount_cny / 1e8)} 亿`}</TableCell>
            <TableCell className="pr-4"><RankStrip ranks={row.persistence.ranks} days={dates} top={group.top_k} ratio={row.persistence.ratio} /></TableCell>
          </TableRow>;
        })}</TableBody>
      </Table>
    </div> : <CardContent className="p-4">
      <EmptyState title={group.rows.length ? "没有条件匹配的板块" : "暂无可用的板块数据"}
        action={search || positive ? <Button variant="outline" size="sm" onClick={() => { setKeyword(""); setPositive(false); }}>
          清除筛选
        </Button> : undefined} />
    </CardContent>}
    <p className="px-4 py-3 text-xs leading-relaxed text-muted-foreground">
      近 10 个交易日逐日按 5 日收益排名，深色代表进入组内前 {group.top_k}。广度变化以百分点计。
      {themes ? " 主题采用各观察日最近可用的成分权重快照，主题间可有重叠。" : " 行业广度按当日生效的申万成分及有效日线计算。"}
    </p>
  </>;
}

function RankStrip({ ranks, days, top, ratio }: {
  ranks: readonly (number | null)[]; days: readonly string[]; top: number; ratio: number | null;
}) {
  const names = ranks.map((rank, index) => `${days[index]} ${rank == null ? "缺失" : `第 ${rank} 名`}`);
  return <div className="flex items-center gap-2">
    <div role="img" aria-label={names.join("，")} className="flex gap-0.5">
      {ranks.map((rank, index) => <span key={days[index]} title={names[index]} aria-hidden="true"
        className={cn("h-3 w-2 rounded-sm", rank == null ? "border border-dashed border-border" :
          rank <= top ? "bg-primary/85" : "bg-muted-foreground/20")} />)}
    </div>
    <span className="text-xs tabular-nums">{progressText(ratio)}</span>
  </div>;
}

function StyleTable({ rows, period, onOpen }: {
  rows: readonly Style[]; period: string; onOpen: (row: { name: string; symbol: string }) => void;
}) {
  return <>
    <Table aria-label="市场风格同期收益对照" className="min-w-[36rem] [&_td]:px-3 [&_td]:py-2 [&_th]:h-9">
      <TableHeader><TableRow>
        <TableHead className="pl-4">风格</TableHead><TableHead>第一基准</TableHead><TableHead>第二基准</TableHead>
        <TableHead className="pr-4 text-right">第一减第二（百分点）</TableHead>
      </TableRow></TableHeader>
      <TableBody>{rows.map((row) => {
        const outcome = row.windows[period];
        return <TableRow key={row.key} className="tabular-nums">
          <TableHead scope="row" className="pl-4">{row.name}</TableHead>
          <TableCell>
            <Button size="sm" variant="link" className="h-auto p-0 text-foreground"
              onClick={() => onOpen({ name: row.first_name, symbol: row.first_symbol })}>{row.first_name}</Button>
            <span className={cn("block", marketTone(outcome?.first_return ?? null))}>{formatMarketPercent(outcome?.first_return ?? null)}</span>
          </TableCell>
          <TableCell>
            <Button size="sm" variant="link" className="h-auto p-0 text-foreground"
              onClick={() => onOpen({ name: row.second_name, symbol: row.second_symbol })}>{row.second_name}</Button>
            <span className={cn("block", marketTone(outcome?.second_return ?? null))}>{formatMarketPercent(outcome?.second_return ?? null)}</span>
          </TableCell>
          <TableCell className={cn("pr-4 text-right font-medium", marketTone(outcome?.spread ?? null))}>{pointsText(outcome?.spread)}</TableCell>
        </TableRow>;
      })}</TableBody>
    </Table>
    <p className="px-4 py-3 text-xs text-muted-foreground">每组使用固定基准和相同交易日区间。</p>
  </>;
}
