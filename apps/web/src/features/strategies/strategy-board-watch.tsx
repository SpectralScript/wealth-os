"use client";

import { InstrumentLink, instrumentLink } from "@/features/market/instrument-link";
import { WorkspaceGroup } from "@/components/layout/page-layout";
import { ContentLayout } from "@/components/ui/content-layout";
import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, RefreshCw } from "lucide-react";
import Link from "next/link";
import { useDeferredValue, useId, useRef, useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { InputField } from "@/components/ui/input-field";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { useListPagination } from "@/components/ui/data-table";
import { TablePagination } from "@/components/ui/table-pagination";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { readMarketEquitySnapshot, readMarketObservation } from "@/features/market/market-monitor-client";
import { fetchInstruments } from "@/lib/api/market";
import { addStrategyWatch, readStrategyWatch, removeStrategyWatch, strategyWatchKey, type StrategyWatchCode, type StrategyWatchTarget } from "@/lib/api/strategy-watch";

import { isEtfBoard, strategyResearchProjectPath } from "./strategy-board-config";
import { MetricHistoryButton } from "@/features/metrics/metric-history";
import { StrategyBoardInstrument } from "./strategy-board-instrument";
import { strategyComparisonLimit } from "./strategy-comparison-data";
import { StrategyWatchComparison } from "./strategy-watch-comparison";
import { formatObservation, instrumentHistorySubject, observationStatus, summaryMeasures, usesResidual } from "./strategy-observation-metrics";

export type BoardAccess = { token: string; owner: string; canResearch: boolean };

export function StrategyBoardWatch({ code, access }: { code: StrategyWatchCode; access: BoardAccess }) {
  const client = useQueryClient();
  const key = strategyWatchKey(access.owner, code);
  const details = useRef<HTMLDivElement>(null);
  const [selected, setSelected] = useState("");
  const [compared, setCompared] = useState<string[]>();
  const [editing, setEditing] = useState(false);
  const [notice, setNotice] = useState("");
  const watch = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => readStrategyWatch(access.token, code, signal),
    staleTime: 30_000,
  });
  const targets = watch.data?.targets ?? [];
  const comparable = targets.filter((target) => target.eligible && target.quote_symbol);
  const compareIds = compared?.filter((id) => comparable.some((target) => target.instrument_id === id))
    ?? comparable.slice(0, 3).map((target) => target.instrument_id);
  const etf = isEtfBoard(code);
  const kind = etf ? "fund" : "stock";
  const { page: shownPage, setPage, pageSize, props: pagination } = useListPagination(targets.length, 6);
  const visible = targets.slice(shownPage * pageSize, (shownPage + 1) * pageSize);
  const focusedIndex = Math.max(0, visible.findIndex((row) => row.instrument_id === selected));
  const focused = visible[focusedIndex];
  const symbols = visible.flatMap((row) => row.eligible && row.quote_symbol ? [row.quote_symbol] : []).sort();
  const usesQuotes = code.startsWith("A") || code === "E2" || code.startsWith("F");
  const observations = useQueries({ queries: visible.map((row) => {
    const instrumentId = usesResidual(code) ? row.instrument_id : undefined;
    return {
      queryKey: ["market-observation", access.owner, kind, row.quote_symbol ?? row.instrument_id, instrumentId],
      queryFn: ({ signal }) => readMarketObservation(access.token, kind, row.quote_symbol!, signal, instrumentId),
      enabled: Boolean(row.eligible && row.quote_symbol), staleTime: 2 * 60_000, retry: false,
    };
  }) });
  const quotes = useQuery({
    queryKey: ["strategy-board-quotes", access.owner, symbols],
    queryFn: ({ signal }) => readMarketEquitySnapshot(access.token, { symbols }, signal),
    enabled: usesQuotes && symbols.length > 0,
    staleTime: 60_000,
    retry: false,
  });
  const remove = useMutation({
    mutationFn: (target: StrategyWatchTarget) => removeStrategyWatch(access.token, code, target.instrument_id),
    onSuccess: (result, target) => {
      client.setQueryData(key, result);
      setCompared((ids) => ids?.filter((id) => id !== target.instrument_id));
      setNotice(`已停止跟踪 ${target.name}`);
    },
  });
  function matchingQuote(row: StrategyWatchTarget, tradeDate?: string) {
    return row.eligible && row.quote_symbol && (tradeDate == null || tradeDate === quotes.data?.trade_date)
      ? quotes.data?.items?.[row.quote_symbol] : undefined;
  }

  const focusedResult = observations[focusedIndex];
  const headings = summaryMeasures(code, {});
  return <div id="strategy-watch" className="flex min-w-0 scroll-mt-24 flex-col gap-4">
    <WorkspaceGroup aria-label="标的跟踪与历史比较">
      <Card>
        <CardHeader className="bg-muted/30">
          <InlineGroup justify="between" spacing="default">
            <div className="grid min-w-0 gap-1">
              <CardTitle asChild><h2>跟踪标的</h2></CardTitle>
              <CardDescription>
                {watch.data ? `${targets.length} / ${watch.data.capacity} 个标的 · 添加后自动计算本策略指标` : "保存至当前策略"}
              </CardDescription>
            </div>
            <InlineGroup align="stretch">
              {symbols.length ? <Button type="button" size="sm" variant="outline" disabled={observations.some((query) => query.isFetching)}
                onClick={() => {
                  visible.forEach((row, index) => { if (row.eligible && row.quote_symbol) void observations[index].refetch(); });
                  if (usesQuotes) void quotes.refetch();
                }}><RefreshCw aria-hidden="true" />刷新本页指标</Button> : null}
              {watch.data ? <Dialog open={editing} onOpenChange={setEditing}>
                <DialogTrigger asChild><Button size="sm" disabled={targets.length >= watch.data.capacity}><Plus aria-hidden="true" />添加跟踪标的</Button></DialogTrigger>
                <DialogContent>
                  <DialogHeader>
                    <DialogTitle>添加跟踪标的</DialogTitle>
                    <DialogDescription>搜索并选择{etf ? "已登记的 ETF" : "已登记的 A 股股票"}。</DialogDescription>
                  </DialogHeader>
                  <AddTarget access={access} code={code} tracked={targets} onSaved={(item, index) => {
                    setEditing(false);
                    setSelected(item.id);
                    const comparisonFull = compareIds.length >= strategyComparisonLimit;
                    if (!comparisonFull && !compareIds.includes(item.id)) setCompared([...compareIds, item.id]);
                    setPage(Math.floor(Math.max(0, index) / pageSize));
                    setNotice(`已添加 ${item.name}。${comparisonFull ? "比较已满，可先移出一个标的再加入。" : ""}`);
                  }} />
                </DialogContent>
              </Dialog> : null}
            </InlineGroup>
          </InlineGroup>
        </CardHeader>
        <CardContent layout="stack" spacing="compact">
          {notice ? <p role="status" className="text-sm text-muted-foreground">{notice}</p> : null}
          {watch.isPending ? <LoadingState>正在读取跟踪标的</LoadingState>
            : watch.isError ? <ApiErrorAlert error={watch.error} onRetry={() => void watch.refetch()} />
            : targets.length === 0 ? <EmptyState title="尚无跟踪标的">先添加想观察的证券。发现值得验证的机会后，再创建研究项目。</EmptyState>
            : <><Table role="table" className="block md:table" aria-label="策略跟踪标的">
              <TableHeader className="sr-only md:not-sr-only md:table-header-group"><TableRow>
                <TableHead>标的</TableHead>
                {headings.map(({ label }) => <TableHead className="whitespace-normal text-right" key={label}>{label}</TableHead>)}
                <TableHead>数据状态</TableHead>
                <TableHead>操作</TableHead>
              </TableRow></TableHeader>
              <TableBody className="grid md:table-row-group">{visible.map((row, index) => {
                const query = observations[index];
                const observation = query.data?.observation;
                const quote = matchingQuote(row, observation?.trade_date);
                const metrics = summaryMeasures(code, { observation, quote, residual: query.data?.residual });
                const populated = metrics.filter(({ value }) => value != null).length;
                const state = !row.eligible || !row.quote_symbol ? "需核对证券"
                  : query.isError ? "读取失败"
                  : query.isPending ? "正在计算"
                  : query.data && query.data.status !== "ok" ? observationStatus[query.data.status]
                  : !observation || !populated ? "指标数据不足" : populated < metrics.length ? "部分指标可用" : "已更新";
                return <TableRow key={row.instrument_id} role="row" className="grid grid-cols-3 gap-x-2 px-2 py-1 md:table-row"
                  data-state={row.instrument_id === focused?.instrument_id ? "selected" : undefined}>
                  <TableCell role="cell" className="col-span-2 min-w-0 whitespace-normal px-1 md:px-2">
                    <InstrumentLink symbol={row.symbol} name={row.name} market={row.market} className="font-medium">
                      {row.name}
                      <span className="block text-xs">{row.quote_symbol ?? row.symbol}</span>
                    </InstrumentLink>
                    {!row.eligible && <span className="block text-xs text-muted-foreground">需复核证券状态</span>}
                  </TableCell>
                  {metrics.map(({ key, label, unit, value }) => <TableCell numeric role="cell" className="min-w-0 whitespace-normal px-1 text-left md:px-3 md:text-right" key={key}>
                    <span aria-hidden="true" className="mb-1 block min-h-8 text-xs leading-tight text-muted-foreground md:hidden">{label}</span>
                    <MetricHistoryButton className="-ml-1 md:ml-0 md:-mr-1" subject={instrumentHistorySubject(row, kind, key)} metric={{ key, label, unit }}>
                      {formatObservation(value, unit)}
                    </MetricHistoryButton>
                  </TableCell>)}
                  <TableCell role="cell" className="col-start-3 row-start-1 whitespace-normal px-1 text-right md:px-2 md:text-left"><Badge variant="outline">{state}</Badge>
                    {observation ? <span className="mt-1 block text-xs text-muted-foreground">{observation.trade_date}</span> : null}
                  </TableCell>
                  <TableCell role="cell" className="col-span-3 px-1 md:px-2">
                    <div className="flex flex-wrap gap-1">
                      <Button type="button" size="sm" variant="outline" aria-label={`查看 ${row.name} 指标`}
                        aria-pressed={row.instrument_id === focused?.instrument_id} onClick={() => {
                          setSelected(row.instrument_id);
                          details.current?.focus();
                        }}>查看指标</Button>
                      {access.canResearch ? <Button asChild size="sm" variant="outline">
                        <Link href={strategyResearchProjectPath(code, row.instrument_id)}>发起研究</Link>
                      </Button> : null}
                      <Button type="button" size="sm" variant="ghost" disabled={remove.isPending} aria-label={`停止跟踪 ${row.name}`}
                        onClick={() => { setNotice(""); remove.mutate(row); }}>移除</Button>
                    </div>
                  </TableCell>
                </TableRow>;
              })}</TableBody>
            </Table>{targets.length > 6 ? <TablePagination label="策略跟踪标的" {...pagination} /> : null}</>}
          {quotes.isError ? <ApiErrorAlert error={quotes.error} onRetry={() => void quotes.refetch()} /> : null}
          {quotes.data && ["unavailable", "unconfigured", "permission"].includes(quotes.data.quotes_status ?? "") ?
            <p className="text-sm text-muted-foreground">估值、换手率等行情快照暂不可用，可继续查看历史日线和由日线计算的指标。</p> : null}
          {remove.isError ? <ApiErrorAlert error={remove.error} /> : null}
        </CardContent>
      </Card>
      {comparable.length ? <StrategyWatchComparison access={access} code={code} kind={kind}
        targets={comparable} selectedIds={compareIds} onChange={setCompared} /> : null}
    </WorkspaceGroup>
    {focused && focusedResult ? <div ref={details} tabIndex={-1} className="flex min-w-0 scroll-mt-24 flex-col gap-4 focus-visible:outline-2">
      <StrategyBoardInstrument key={focused.instrument_id} access={access} code={code} target={focused}
        observationQuery={focusedResult} quote={matchingQuote(focused, focusedResult.data?.observation?.trade_date)} />
    </div> : null}
  </div>;
}

function AddTarget({ access, code, tracked, onSaved }: {
  access: BoardAccess; code: StrategyWatchCode; tracked: StrategyWatchTarget[];
  onSaved: (item: { id: string; name: string }, index: number) => void;
}) {
  const client = useQueryClient();
  const id = useId();
  const [text, setText] = useState("");
  const search = useDeferredValue(text.trim());
  const matching = useQuery({
    queryKey: ["strategy-watch-search", access.owner, code, search],
    queryFn: ({ signal }) => fetchInstruments(access.token, {
      q: search, kind: isEtfBoard(code) ? "etf" : "stock", limit: 12,
    }, signal),
    enabled: search.length >= 2,
  });
  const save = useMutation({
    mutationFn: ({ id }: { id: string; name: string }) => addStrategyWatch(access.token, code, id),
    onSuccess: (data, item) => {
      client.setQueryData(strategyWatchKey(access.owner, code), data);
      onSaved(item, data.targets.findIndex((row) => row.instrument_id === item.id));
    },
  });
  const items = matching.data?.items.filter((item) => ["CN", "CN_A"].includes(item.market.code.toUpperCase()));
  return <ContentLayout spacing="compact">
    <FieldGroup><InputField label="证券代码或名称" id={id} value={text} onChange={(event) => setText(event.target.value)} autoComplete="off" maxLength={80} /></FieldGroup>
    {text.trim().length >= 2 && (text.trim() !== search || matching.isPending)
      ? <LoadingState>正在匹配证券</LoadingState>
      : matching.isError ? <ApiErrorAlert error={matching.error} onRetry={() => void matching.refetch()} />
      : items?.length ? <ul className="flex flex-col divide-y">
        {items.map((item) => {
          const included = tracked.some((row) => row.instrument_id === item.id);
          const inactive = ["pending", "delisted"].includes(item.listing_status);
          return <li key={item.id} className="flex items-center justify-between gap-2 py-2">
            <div className="min-w-0">{instrumentLink(item.symbol, item.name, item.market.code)}</div>
            <Button type="button" size="sm" variant="outline" aria-label={`跟踪 ${item.name}`}
              disabled={included || inactive || save.isPending} onClick={() => save.mutate({ id: item.id, name: item.name })}>
              {included ? "已跟踪" : inactive ? "不可新增" : "跟踪"}
            </Button>
          </li>;
        })}
      </ul> : search.length >= 2 ? <EmptyState title="没有符合当前策略的证券" /> : null}
    {save.isError ? <ApiErrorAlert error={save.error} /> : null}
  </ContentLayout>;
}
