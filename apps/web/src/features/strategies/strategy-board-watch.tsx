"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useDeferredValue, useId, useRef, useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { readMarketEquitySnapshot } from "@/features/market/market-monitor-client";
import { fetchInstruments } from "@/lib/api/market";
import { addStrategyWatch, readStrategyWatch, removeStrategyWatch, strategyWatchKey, type StrategyWatchCode, type StrategyWatchTarget } from "@/lib/api/strategy-watch";

import { instrumentPath, isEtfBoard } from "./strategy-board-config";
import { formatBoardValue } from "./strategy-board-market";
import { StrategyBoardInstrument } from "./strategy-board-instrument";

export type BoardAccess = { token: string; owner: string; canResearch: boolean };

export function StrategyBoardWatch({ code, access }: { code: StrategyWatchCode; access: BoardAccess }) {
  const client = useQueryClient();
  const key = strategyWatchKey(access.owner, code);
  const details = useRef<HTMLDivElement>(null);
  const [selected, setSelected] = useState("");
  const [editing, setEditing] = useState(false);
  const [notice, setNotice] = useState("");
  const watch = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => readStrategyWatch(access.token, code, signal),
    staleTime: 30_000,
  });
  const targets = watch.data?.targets ?? [];
  const etf = isEtfBoard(code);
  const symbols = targets.flatMap((row) => row.eligible && row.quote_symbol ? [row.quote_symbol] : []).sort();
  const focused = targets.find((row) => row.instrument_id === selected) ?? targets[0];
  const quotes = useQuery({
    queryKey: ["strategy-board-quotes", access.owner, symbols],
    queryFn: ({ signal }) => readMarketEquitySnapshot(access.token, { symbols }, signal),
    enabled: !etf && symbols.length > 0,
    staleTime: 60_000,
  });
  const remove = useMutation({
    mutationFn: (target: StrategyWatchTarget) => removeStrategyWatch(access.token, code, target.instrument_id),
    onSuccess: (result, target) => {
      client.setQueryData(key, result);
      setNotice(`已停止跟踪 ${target.name}`);
    },
  });
  return <div className="flex min-w-0 flex-col gap-4">
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle asChild><h2>跟踪标的</h2></CardTitle>
          {watch.data ? <Dialog open={editing} onOpenChange={setEditing}>
            <DialogTrigger asChild><Button size="sm" disabled={targets.length >= watch.data.capacity}>添加跟踪标的</Button></DialogTrigger>
            <DialogContent className="max-h-[80dvh] overflow-y-auto">
              <DialogHeader>
                <DialogTitle>添加跟踪标的</DialogTitle>
                <DialogDescription>从证券目录选择{etf ? "已登记的 ETF" : "已登记的 A 股股票"}。</DialogDescription>
              </DialogHeader>
              <AddTarget access={access} code={code} tracked={targets} onSaved={(name) => {
                setEditing(false);
                setNotice(`已添加 ${name}`);
              }} />
            </DialogContent>
          </Dialog> : null}
        </div>
        <CardDescription>
          {watch.data ? `${targets.length} / ${watch.data.capacity} 个标的` : "保存至当前策略"}
          {quotes.data?.trade_date ? ` · 股票收盘行情 ${quotes.data.trade_date}` : ""}
        </CardDescription>
      </CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-3">
        {notice ? <p role="status" className="text-sm text-muted-foreground">{notice}</p> : null}
        {watch.isPending ? <LoadingState>正在读取跟踪标的</LoadingState>
          : watch.isError ? <ApiErrorAlert error={watch.error} onRetry={() => void watch.refetch()} />
          : targets.length === 0 ? <EmptyState title="尚无跟踪标的">先添加想观察的证券。发现值得验证的机会后，再创建研究项目。</EmptyState>
          : <Table aria-label="策略跟踪标的">
            <TableHeader><TableRow>
              <TableHead>标的</TableHead>
              {!etf ? <><TableHead>收盘价</TableHead><TableHead>当日涨跌幅</TableHead></> : null}
              <TableHead>操作</TableHead>
            </TableRow></TableHeader>
            <TableBody>{targets.map((row) => {
              const quote = row.quote_symbol && row.eligible ? quotes.data?.items?.[row.quote_symbol] : undefined;
              return <TableRow key={row.instrument_id} data-state={row.instrument_id === focused?.instrument_id ? "selected" : undefined}>
                <TableCell>
                  <Link href={instrumentPath(row)} className="font-medium underline underline-offset-4">{row.name}</Link>
                  <span className="block text-xs text-muted-foreground">{row.quote_symbol ?? row.symbol}{row.eligible ? "" : " · 需复核证券状态"}</span>
                </TableCell>
                {!etf ? <>
                  <TableCell className="tabular-nums">{formatBoardValue(quote?.close)}</TableCell>
                  <TableCell className="tabular-nums">{formatBoardValue(quote?.return_ratio, "percent")}</TableCell>
                </> : null}
                <TableCell>
                  <div className="flex flex-wrap gap-1">
                    <Button type="button" size="sm" variant="outline" aria-label={`查看 ${row.name} 指标`}
                      aria-pressed={row.instrument_id === focused?.instrument_id} onClick={() => {
                        setSelected(row.instrument_id);
                        details.current?.focus();
                      }}>查看指标</Button>
                    {access.canResearch ? <Button asChild size="sm" variant="outline">
                      <Link href={`/research/projects/new?strategy=${code}&instrument=${encodeURIComponent(row.instrument_id)}`}>发起研究</Link>
                    </Button> : null}
                    <Button type="button" size="sm" variant="ghost" disabled={remove.isPending} aria-label={`停止跟踪 ${row.name}`}
                      onClick={() => { setNotice(""); remove.mutate(row); }}>移除</Button>
                  </div>
                </TableCell>
              </TableRow>;
            })}</TableBody>
          </Table>}
        {quotes.isError ? <ApiErrorAlert error={quotes.error} onRetry={() => void quotes.refetch()} /> : null}
        {quotes.data && ["unavailable", "unconfigured", "permission"].includes(quotes.data.quotes_status ?? "") ?
          <p className="text-sm text-muted-foreground">股票收盘行情当前不可用，仍可查看跟踪标的和历史详情。</p> : null}
        {remove.isError ? <ApiErrorAlert error={remove.error} /> : null}
      </CardContent>
    </Card>
    {focused ? <div ref={details} tabIndex={-1} className="flex min-w-0 scroll-mt-24 flex-col gap-4 focus-visible:outline-2">
      <StrategyBoardInstrument key={focused.instrument_id} access={access} code={code} target={focused}
        quote={focused.quote_symbol ? quotes.data?.items?.[focused.quote_symbol] : undefined} />
    </div> : null}
  </div>;
}

function AddTarget({ access, code, tracked, onSaved }: {
  access: BoardAccess; code: StrategyWatchCode; tracked: StrategyWatchTarget[]; onSaved: (name: string) => void;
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
      onSaved(item.name);
    },
  });
  const items = matching.data?.items.filter((item) => ["CN", "CN_A"].includes(item.market.code.toUpperCase()));
  return <div className="flex flex-col gap-3">
    <FieldGroup><Field>
      <FieldLabel htmlFor={id}>证券代码或名称</FieldLabel>
      <Input id={id} value={text} onChange={(event) => setText(event.target.value)} autoComplete="off" maxLength={80} />
    </Field></FieldGroup>
    {text.trim().length >= 2 && (text.trim() !== search || matching.isPending)
      ? <LoadingState>正在匹配证券</LoadingState>
      : matching.isError ? <ApiErrorAlert error={matching.error} onRetry={() => void matching.refetch()} />
      : items?.length ? <ul className="flex flex-col divide-y">
        {items.map((item) => {
          const included = tracked.some((row) => row.instrument_id === item.id);
          const inactive = ["pending", "delisted"].includes(item.listing_status);
          return <li key={item.id} className="flex items-center justify-between gap-2 py-2">
            <div className="min-w-0"><span className="block break-words text-sm font-medium">{item.name}</span>
              <span className="text-xs text-muted-foreground">{item.symbol}</span></div>
            <Button type="button" size="sm" variant="outline" aria-label={`跟踪 ${item.name}`}
              disabled={included || inactive || save.isPending} onClick={() => save.mutate({ id: item.id, name: item.name })}>
              {included ? "已跟踪" : inactive ? "不可新增" : "跟踪"}
            </Button>
          </li>;
        })}
      </ul> : search.length >= 2 ? <EmptyState title="没有符合当前策略的证券" /> : null}
    {save.isError ? <ApiErrorAlert error={save.error} /> : null}
  </div>;
}
