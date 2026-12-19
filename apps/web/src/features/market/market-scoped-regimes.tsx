"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import { useId, useState } from "react";

import { FactGrid } from "@/components/ui/fact-grid";
import { InlineGroup } from "@/components/layout/inline-group";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { DataTable } from "@/components/ui/data-table";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { TableCell, TableRow } from "@/components/ui/table";
import { ValueTrack } from "@/components/visualization/value-track";
import { MetricHistoryButton, type HistorySubject } from "@/features/metrics/metric-history";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { marketV5Label, scopedRegimeLabel } from "./market-mechanisms";
import { localRegimeCodes, RegimeRules } from "./market-regime-decision";
import { readLocalMarketRegime } from "./market-monitor-client";
import { beijingStockMessage, isBeijingStock } from "./stock-listing";
import { useMarketQuery } from "./market-workspace-layout";

type Scope = "industry" | "theme" | "stock" | "fund";
type Sector = OpenApiSchemas["ScopedRegimeRead"];
const distributionCodes = [...localRegimeCodes, "M0"] as const;
const format = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2, signDisplay: "exceptZero" });
const display = (amount: number | null | undefined) => amount == null ? "待齐" : format.format(amount);

function StatusTags({ labels, scope }: { labels: readonly string[]; scope: Scope }) {
  return <div className="flex flex-wrap gap-1.5">{(labels.length ? labels : ["M0"]).map((code) =>
    <Badge key={code} variant={code === "M0" ? "outline" : "secondary"}>{scopedRegimeLabel(code, scope)}</Badge>)}</div>;
}

function ScopedRegimeReading({ state, scope, tradeDate }: { state: Sector; scope: Scope; tradeDate?: string | null }) {
  const security = scope === "stock" || scope === "fund";
  const subject: HistorySubject = { scope: security ? "price" : scope === "industry" ? "sector" : "theme",
    symbol: state.symbol, name: state.name, asOf: tradeDate ?? undefined };
  if (security) subject.kind = scope;
  const measures = [
    { key: security ? "momentum20" : "absolute20", label: "20 日绝对收益", value: state.absolute_return20, subject },
    { key: "slope20", label: "20 日趋势变化率", value: state.trend_rate20,
      subject: { ...subject, scope: "price", kind: security ? scope : "index" } satisfies HistorySubject },
    ...(!security ? [{ key: "relativeLog20", label: "20 日较中证全指对数收益差", value: state.relative_log_return20, subject }] : []),
  ];
  return <ContentLayout layout="grid" spacing="compact">
    <InlineGroup aria-live="polite">
      <h4 className="min-w-0 font-medium">{state.name}{state.symbol !== state.name ? ` · ${state.symbol}` : ""}</h4>
      <StatusTags scope={scope} labels={state.labels} />
      {tradeDate ? <time dateTime={tradeDate} className="text-xs tabular-nums text-muted-foreground">{tradeDate} 收盘</time> : null}
    </InlineGroup>
    <FactGrid columns={3} className="gap-2 text-sm">{measures.map(({ key, label, value, subject }) => <div key={key}>
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="tabular-nums"><MetricHistoryButton subject={subject} metric={{ key, label, unit: "percent" }}>
        {display(value)}
      </MetricHistoryButton></dd>
    </div>)}</FactGrid>
    <RegimeRules key={`${scope}:${state.symbol}`} label="局部状态判定"
      active={state.labels.find((code) => code !== "M0")}
      entries={localRegimeCodes.map((code) => ({ code, name: scopedRegimeLabel(code, scope),
        rules: Object.values(state.rules?.[code] ?? {}),
        status: state.labels.includes(code) ? ["当日命中", "ok"] : undefined }))} />
  </ContentLayout>;
}

export function MarketSectorRegimes({ sectors, themes, tradeDate, market }: {
  sectors: Sector[]; themes: Sector[]; tradeDate?: string | null; market: string;
}) {
  const id = useId();
  const [scope, setScope] = useState<"industry" | "theme">("industry");
  const [filter, setFilter] = useState<(typeof distributionCodes)[number] | "">("");
  const [symbol, setSymbol] = useState("");
  const rows = scope === "industry" ? sectors : themes;
  const selected = rows.find((row) => row.symbol === symbol);
  const filtered = filter ? rows.filter(({ labels }) => labels.includes(filter)) : rows;
  const changeScope = (next: "industry" | "theme") => {
    setScope(next);
    setFilter("");
    setSymbol("");
  };
  return <Card asChild variant="flat">
    <section id="market-sector-regime" aria-labelledby="market-sector-regime-title" className="scroll-mt-24">
      <CardHeader>
        <CardTitle asChild><h3 id="market-sector-regime-title">行业与题材状态</h3></CardTitle>
        <CardDescription>板块按自身趋势、成分股广度和排名独立判断。全市场当前为 {marketV5Label(market)}。</CardDescription>
      </CardHeader>
      <CardContent layout="grid" spacing="compact">
        <InlineGroup align="stretch" role="group" aria-label="板块范围">
          <Button type="button" size="sm" variant={scope === "industry" ? "secondary" : "outline"}
            aria-pressed={scope === "industry"} onClick={() => changeScope("industry")}>申万一级行业</Button>
          <Button type="button" size="sm" variant={scope === "theme" ? "secondary" : "outline"}
            aria-pressed={scope === "theme"} onClick={() => changeScope("theme")}>题材</Button>
        </InlineGroup>
        {rows.length ? <>
          <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4" role="group" aria-label="按局部状态筛选">
            {distributionCodes.map((code) => {
              const count = rows.filter(({ labels }) => labels.includes(code)).length;
              return <Button key={code} type="button" variant={filter === code ? "secondary" : "outline"}
                className="grid h-auto min-w-0 justify-items-stretch gap-1.5 whitespace-normal px-2.5 py-2 text-left"
                aria-pressed={filter === code} onClick={() => {
                  setFilter(filter === code ? "" : code);
                  setSymbol("");
                }}>
                <span className="flex flex-wrap justify-between gap-1 text-xs"><span>{scopedRegimeLabel(code, scope)}</span>
                  <span className="tabular-nums">{count}／{rows.length}</span></span>
                <ValueTrack value={count} scale={rows.length} />
              </Button>;
            })}
          </div>
          <Field className="sm:max-w-sm">
            <FieldLabel htmlFor={id}>查找板块</FieldLabel>
            <Select value={selected ? symbol : ""} onValueChange={setSymbol} disabled={!filtered.length}>
              <SelectTrigger id={id} className="w-full"><SelectValue placeholder="选择板块查看判定" /></SelectTrigger>
              <SelectContent><SelectGroup>{filtered.map((row) => <SelectItem value={row.symbol} key={row.symbol}>
                {row.name}
              </SelectItem>)}</SelectGroup></SelectContent>
            </Select>
          </Field>
          {selected ? <Card variant="inset" density="compact"><CardContent>
            <ScopedRegimeReading state={selected} scope={scope} tradeDate={tradeDate} />
          </CardContent></Card> : null}
          {filtered.length ? <DataTable rows={filtered} pageSize={6} resetKey={`${scope}:${filter}`}
            scrollLabel="板块状态列表" aria-label="板块状态列表"
            columns={[{ label: "板块", value: (row) => row.name }, { label: "当日状态" },
              { label: "20 日绝对收益", className: "text-right", value: (row) => row.absolute_return20 }]}>
            {(visible) => visible.map((row) => <TableRow key={row.symbol}>
              <TableCell><Button type="button" variant="link" size="sm" className="h-auto p-0"
                aria-pressed={symbol === row.symbol} onClick={() => setSymbol(row.symbol)}>{row.name}</Button></TableCell>
              <TableCell><StatusTags scope={scope} labels={row.labels} /></TableCell>
              <TableCell numeric>{display(row.absolute_return20)}</TableCell>
            </TableRow>)}
          </DataTable> : <EmptyState title="当前没有处于该状态的板块"
            action={<Button size="sm" variant="outline" onClick={() => setFilter("")}>查看全部</Button>} />}
        </> : <EmptyState title={scope === "industry" ? "当前没有可用行业快照" : "当前没有可用题材快照"} />}
      </CardContent>
    </section>
  </Card>;
}

type SecurityKind = "stock" | "fund";
type Lookup = { symbol: string; kind: SecurityKind };
const symbolPattern = /^\d{6}\.(SH|SZ|BJ)$/;

export function MarketSecurityRegime({ token, owner, tradeDate, market }: {
  token: string; owner?: string; tradeDate?: string | null; market: string;
}) {
  const query = useMarketQuery();
  const kind = query.get("securityKind") === "fund" ? "fund" : "stock";
  const symbol = query.get("security")?.toUpperCase() ?? "";
  return <SecurityLookup key={`${kind}:${symbol}`} token={token} owner={owner} tradeDate={tradeDate}
    market={market} initial={{ kind, symbol: symbolPattern.test(symbol) ? symbol : "" }} />;
}

function SecurityLookup({ token, owner, tradeDate, initial, market }: {
  token: string; owner?: string; tradeDate?: string | null; initial: Lookup; market: string;
}) {
  const stockLabel = useStockLabel();
  const id = useId();
  const [draft, setDraft] = useState(initial.symbol);
  const [kind, setKind] = useState(initial.kind);
  const [selection, setSelection] = useState(initial);
  const input = draft.trim().toUpperCase();
  const valid = symbolPattern.test(input) && !isBeijingStock(input);
  const unsupported = selection.kind === "stock" && isBeijingStock(selection.symbol);
  const query = useQuery({
    queryKey: ["market-local-regime", owner, tradeDate, selection.symbol, selection.kind],
    queryFn: ({ signal }) => selection.kind === "fund"
      ? readLocalMarketRegime(token, selection.symbol, signal, selection.kind)
      : readLocalMarketRegime(token, selection.symbol, signal),
    enabled: Boolean(tradeDate && selection.symbol && !isBeijingStock(selection.symbol)), retry: false,
  });
  const data = query.data;
  const sameDay = Boolean(tradeDate && data?.trade_date === tradeDate);
  return <Card asChild variant="flat">
    <section id="market-security-regime" aria-labelledby="market-security-regime-title" className="scroll-mt-24">
      <CardHeader>
        <CardTitle asChild><h3 id="market-security-regime-title">证券局部状态</h3></CardTitle>
        <CardDescription>以同一收盘日的有效价格历史判断局部上行、修复或下行。{market === "M6" ? "系统性风险已否决新增研究机会。" : "局部状态仍受全市场风险约束。"}</CardDescription>
      </CardHeader>
      <CardContent layout="grid" spacing="compact">
        <form onSubmit={(event) => {
          event.preventDefault();
          if (valid) setSelection({ symbol: input, kind });
        }}>
          <FieldGroup className="grid gap-2 sm:grid-cols-[minmax(8rem,0.65fr)_minmax(0,1fr)]">
            <Field><FieldLabel htmlFor={`${id}-kind`}>证券类型</FieldLabel>
              <Select value={kind} onValueChange={(next) => setKind(next === "fund" ? "fund" : "stock")}>
                <SelectTrigger id={`${id}-kind`}><SelectValue /></SelectTrigger>
                <SelectContent><SelectGroup><SelectItem value="stock">沪深 A 股</SelectItem>
                  <SelectItem value="fund">场内基金</SelectItem></SelectGroup></SelectContent>
              </Select>
            </Field>
            <Field><FieldLabel htmlFor={id}>{kind === "stock" ? "个股状态" : "场内基金代码"}</FieldLabel>
              <div className="flex gap-2">
                <Input id={id} value={draft} onChange={(event) => setDraft(event.target.value)} maxLength={9}
                  placeholder={kind === "stock" ? "600000.SH" : "510300.SH"} aria-describedby={`${id}-help`} />
                <Button type="submit" variant="outline" disabled={!valid || !tradeDate || query.isFetching}>查看</Button>
              </div>
              <FieldDescription id={`${id}-help`}>{kind === "stock" && isBeijingStock(input) ? beijingStockMessage : "输入带交易所后缀的证券代码。"}</FieldDescription>
            </Field>
          </FieldGroup>
        </form>
        {selection.symbol && !unsupported && !isBeijingStock(selection.symbol) && (query.isPending ?
          tradeDate ? <LoadingState>正在读取 {stockLabel(selection.symbol)} 的收盘状态</LoadingState> :
            <EmptyState title="等待全市场收盘快照" /> :
          query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> :
          sameDay && data?.state ? <ScopedRegimeReading state={data.state} scope={selection.kind} tradeDate={data.trade_date} /> :
            <EmptyState title={data?.status === "unavailable" ? "证券行情暂不可用" : data?.status === "unconfigured" ? "行情数据源尚未启用" :
              data?.status === "pending" || !sameDay ? "等待同日收盘数据" : "缺少该证券的收盘样本"}
              action={data?.status === "unavailable" || data?.status === "pending" ? <Button variant="outline" size="sm"
                onClick={() => void query.refetch()}>重试</Button> : undefined}>
              请核对代码或等待收盘行情补齐。
            </EmptyState>)}
      </CardContent>
    </section>
  </Card>;
}
