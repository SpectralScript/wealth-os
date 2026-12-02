"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { SelectField } from "@/components/ui/select-field";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { PagePagination } from "@/components/ui/table-pagination";
import { useSession } from "@/features/auth/session-context";
import { getJson } from "@/lib/api/core";
import { cn } from "@/lib/utils";
import type { OpenApiSchemas } from "@/types/openapi.generated";

type Relationships = OpenApiSchemas["StockClusterRelationships"];
type Link = OpenApiSchemas["StockClusterLinkRead"];
export type LinkMember = OpenApiSchemas["StockClusterLinkMember"];
type Metric = "correlation" | "recent_correlation" | "prior_correlation" | "earlier_correlation";
const windows: Record<Metric, string> = {
  correlation: "双窗合成", recent_correlation: "近 20 日", prior_correlation: "前 20 日", earlier_correlation: "第 41–80 日",
};
const matrixSize = 32;
const number = new Intl.NumberFormat("zh-CN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const metricValue = (value: number | null | undefined) => value == null ? "—" : number.format(value);
const linkKey = (a: string, b: string) => a < b ? `${a}/${b}` : `${b}/${a}`;

function paint(value: number | null | undefined) {
  if (value == null) return undefined;
  const token = value >= 0 ? "--chart-2" : "--chart-4";
  return `color-mix(in oklab, hsl(var(${token})) ${8 + Math.abs(value) * 44}%, hsl(var(--card)))`;
}

function LinkMatrix({ symbols, members, links, metric, focus, peer, onSelect }: {
  symbols: string[];
  members: Map<string, LinkMember>;
  links: Map<string, Link>;
  metric: Metric;
  focus: string;
  peer: string | undefined;
  onSelect: (left: string, right: string) => void;
}) {
  return <Table density="compact" aria-label="股票联动矩阵" scrollLabel="滚动查看两两股票联动"
    containerClassName="max-h-80 border-b border-border lg:max-h-[31rem]" className="w-max min-w-full border-separate border-spacing-0">
    <TableHeader className="sticky top-0 z-20 bg-muted">
      <TableRow>
        <TableHead scope="col" className="sticky left-0 z-10 min-w-24 bg-muted px-2 py-2">股票</TableHead>
        {symbols.map((symbol) => <TableHead key={symbol} scope="col" className="min-w-11 border-l border-border px-1 py-2 text-center">
          <span className="block max-w-14 truncate" title={`${members.get(symbol)?.name} ${symbol}`}>{members.get(symbol)?.name}</span>
        </TableHead>)}
      </TableRow>
    </TableHeader>
    <TableBody>
      {symbols.map((left) => <TableRow key={left}>
        <TableHead scope="row" className={cn("sticky left-0 z-10 border-b border-border px-2 py-1.5 font-medium text-foreground",
          left === focus ? "bg-muted" : "bg-card")}>
          <span className="block max-w-28 truncate" title={left}>{members.get(left)?.name}</span>
        </TableHead>
        {symbols.map((right) => {
          const value = links.get(linkKey(left, right))?.[metric];
          const active = left !== right && linkKey(left, right) === linkKey(focus, peer ?? "");
          return <TableCell key={right} numeric className="border-b border-l border-border p-0 text-center">
            {left === right ? <span className="block h-8 bg-muted/65 leading-8 text-muted-foreground" aria-label="同一只股票">·</span>
              : <Button type="button" variant="ghost" size="sm" tabIndex={-1} aria-pressed={active}
                aria-label={`${members.get(left)?.name}与${members.get(right)?.name}，${value == null ? "可比样本不足" : metricValue(value)}`}
                onClick={() => onSelect(left, right)}
                className={cn("h-8 w-full rounded-none px-1 text-xs font-medium tabular-nums hover:bg-muted", active && "ring-2 ring-inset ring-primary")}
                style={{ backgroundColor: paint(value) }}>{metricValue(value)}</Button>}
          </TableCell>;
        })}
      </TableRow>)}
    </TableBody>
  </Table>;
}

function PairFacts({ left, right, link, themes, onCompare }: {
  left: LinkMember; right: LinkMember; link: Link | undefined; themes: Relationships["themes"];
  onCompare: (members: readonly [LinkMember, LinkMember]) => void;
}) {
  const rightThemes = new Set(right.theme_codes);
  const shared = [...new Set(left.theme_codes.filter((code) => rightThemes.has(code)).map((code) => themes[code]).filter(Boolean))];
  const commonIndustry = left.level_one && left.level_one === right.level_one
    ? [left.level_one, left.level_two && left.level_two === right.level_two ? left.level_two : null].filter(Boolean).join(" · ")
    : null;
  const evidence = [
    { label: windows.recent_correlation, value: link?.recent_correlation, count: link?.recent_observations },
    { label: windows.prior_correlation, value: link?.prior_correlation, count: link?.prior_observations },
    { label: windows.earlier_correlation, value: link?.earlier_correlation, count: link?.earlier_observations },
  ];
  return <Card variant="flat" density="compact">
    <CardHeader layout="section">
      <CardTitle asChild><h4>{left.name} × {right.name}</h4></CardTitle>
      <p className="text-xs text-muted-foreground">{left.symbol} · {right.symbol}</p>
    </CardHeader>
    <CardContent className="grid gap-2.5 text-sm" aria-live="polite">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span>双窗相关 <strong className="tabular-nums">{metricValue(link?.correlation)}</strong></span>
        {link ? <Badge variant="secondary">{link.stable ? "双窗达标" : "双窗未达标"}</Badge> : null}
      </div>
      <dl className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-2 gap-y-1.5">
        {evidence.map(({ label, value, count }) => <div className="contents" key={label}>
          <dt className="text-muted-foreground">{label}</dt>
          <dd className="text-right tabular-nums">{metricValue(value)}{count == null ? "" : ` · ${count} 日`}</dd>
        </div>)}
      </dl>
      {commonIndustry ? <span className="text-xs text-muted-foreground">共同申万行业 {commonIndustry}</span> : null}
      {shared.length ? <div className="flex flex-wrap gap-1.5" aria-label="共同题材">
        {shared.slice(0, 3).map((name) => <Badge variant="outline" key={name}>{name}</Badge>)}
        {shared.length > 3 ? <Popover>
          <PopoverTrigger asChild><Button type="button" variant="link" className="h-auto p-0 text-xs">共同题材 {shared.length} 个</Button></PopoverTrigger>
          <PopoverContent aria-label="全部共同题材" collisionPadding={8} className="max-h-64 w-[min(20rem,calc(100vw-2rem))] overflow-y-auto text-sm">
            {shared.join("、")}
          </PopoverContent>
        </Popover> : null}
      </div> : <span className="text-xs text-muted-foreground">暂无可核对的共同题材</span>}
      {left.excess_path.length && right.excess_path.length ? <Button variant="outline" size="sm" type="button" className="justify-self-start"
        onClick={() => onCompare([left, right])}>对比两只股票走势</Button> : null}
    </CardContent>
  </Card>;
}

export function StockClusterRelationships({ day, id, initialFocus, total, onCompare }: {
  day: string; id: string; initialFocus?: string; total: number;
  onCompare: (members: readonly [LinkMember, LinkMember]) => void;
}) {
  const { accessToken, user } = useSession();
  const [page, setPage] = useState(0);
  const [anchor, setAnchor] = useState(initialFocus);
  const [paired, setPaired] = useState<string>();
  const [metric, setMetric] = useState<Metric>("correlation");
  const params = new URLSearchParams({ limit: String(matrixSize), offset: String(page * matrixSize) });
  const requestFocus = total > matrixSize ? anchor : initialFocus;
  if (requestFocus) params.set("focus", requestFocus);
  const query = useQuery({
    queryKey: ["stock-cluster-links", user?.id, day, id, params.toString()],
    queryFn: ({ signal }) => getJson<Relationships>(
      `/api/v1/market-monitor/stock-clusters/${day}/${encodeURIComponent(id)}/relationships?${params}`, accessToken!, signal,
    ),
    enabled: Boolean(accessToken),
    placeholderData: keepPreviousData,
    staleTime: 10 * 60_000,
  });
  const data = query.data;
  const members = new Map(data?.members.map((member) => [member.symbol, member]));
  const links = new Map(data?.links.map((link) => [linkKey(link.left, link.right), link]));
  const focus = anchor && members.has(anchor) ? anchor : data?.focus;
  const peers = (data?.members ?? []).filter((member) => member.symbol !== focus);
  const order = peers.map((member) => {
    const link = focus == null ? undefined : links.get(linkKey(focus, member.symbol));
    return { member, value: link?.[metric] ?? null };
  }).sort((a, b) => (b.value ?? -2) - (a.value ?? -2) || a.member.symbol.localeCompare(b.member.symbol));
  const peer = paired && peers.some((member) => member.symbol === paired) ? paired : order[0]?.member.symbol;
  const left = focus ? members.get(focus) : undefined;
  const right = peer ? members.get(peer) : undefined;
  const opts = (values: LinkMember[]) => values.map((member) => ({ value: member.symbol, label: `${member.name} ${member.symbol}` }));
  const choosePair = (a: string, b: string) => { setAnchor(a); setPaired(b); };
  return <Card variant="inset" density="compact">
    <CardHeader layout="section">
      <CardTitle asChild><h3>成员联动矩阵</h3></CardTitle>
      <CardDescription>每格是两只股票剥离市场波动后的走势相关。可点击矩阵，或选择两只股票核对，空值表示可比样本不足。</CardDescription>
    </CardHeader>
    <CardContent className="grid gap-4">
      {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
        : !data ? <LoadingState>正在读取股票配对证据…</LoadingState>
        : !focus || !left || !right ? <EmptyState title="当前群组暂无可比较的成员" />
        : <>
          <FieldGroup layout="filters" className="sm:grid-cols-3">
            <SelectField label="观察窗口" value={metric} options={windows} onChange={(value) => setMetric(value as Metric)} />
            <SelectField label="焦点股票" value={focus} options={opts(data.members)}
              onChange={(value) => { setAnchor(value); setPaired(undefined); }} />
            <SelectField label="对比股票" value={right.symbol} options={opts(order.map(({ member }) => member))} onChange={setPaired} />
          </FieldGroup>
          <div className="grid min-w-0 items-start gap-4 lg:grid-cols-[minmax(0,1fr)_17rem]" aria-busy={query.isPlaceholderData}>
            <div className="grid min-w-0 gap-2">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
                {[-1, 0, 1].map((value) => <span className="inline-flex items-center gap-1" key={value}>
                  <span className="size-3 rounded-sm border" style={{ backgroundColor: paint(value) }} />{value > 0 ? "+1 同向" : value === 0 ? "0" : "−1 反向"}
                </span>)}
              </div>
              <LinkMatrix symbols={data.matrix_symbols} members={members} links={links} metric={metric} focus={focus} peer={peer}
                onSelect={choosePair} />
              {total > matrixSize ? <PagePagination label="联动矩阵" page={page} hasNext={(page + 1) * matrixSize < total}
                disabled={query.isPlaceholderData} onPageChange={setPage}
                description={`成员 ${page * matrixSize + 1}–${Math.min((page + 1) * matrixSize, total)} / ${total}`} /> : null}
            </div>
            <div className="grid min-w-0 gap-3">
              <PairFacts left={left} right={right} themes={data.themes} onCompare={onCompare}
                link={links.get(linkKey(left.symbol, right.symbol))} />
              <div className="grid gap-1.5">
                <h4 className="text-sm font-medium">{left.name}的相关性排名</h4>
                {order.filter(({ value }) => value != null).slice(0, 4).map(({ member, value }) =>
                  <Button key={member.symbol} type="button" variant={member.symbol === peer ? "secondary" : "ghost"} size="sm"
                    className="grid grid-cols-[minmax(0,1fr)_4rem_auto] justify-start gap-2 px-2 text-left font-normal"
                    onClick={() => setPaired(member.symbol)}>
                    <span className="truncate">{member.name}</span>
                    <span className="h-1.5 overflow-hidden rounded-full bg-muted" aria-hidden="true">
                      <span className={cn("block h-full rounded-full", (value ?? 0) < 0 ? "bg-chart-4" : "bg-chart-2")}
                        style={{ width: `${Math.abs(value ?? 0) * 100}%` }} />
                    </span>
                    <span className="tabular-nums">{metricValue(value)}</span>
                  </Button>)}
                {order.every(({ value }) => value == null) ? <p className="text-sm text-muted-foreground">该窗口暂无可比相关。</p> : null}
              </div>
            </div>
          </div>
        </>}
    </CardContent>
  </Card>;
}
