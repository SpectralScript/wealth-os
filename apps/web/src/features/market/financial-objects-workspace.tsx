"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { PagePagination } from "@/components/ui/table-pagination";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useSession } from "@/features/auth/session-context";
import { fetchFinancialObjectKinds, fetchInstruments } from "@/lib/api/market";

import { capabilityLabels, tradingAccessLabels } from "./financial-object-labels";

const pageSize = 24;
const listedKinds = new Set(["stock", "etf", "fund", "index", "bond", "depositary_receipt", "other"]);

export function FinancialObjectsWorkspace({ initialSearch }: { initialSearch: string }) {
  const { accessToken, user } = useSession();
  const id = useId();
  const [text, setText] = useState(initialSearch);
  const [search, setSearch] = useState(initialSearch.trim());
  const [kind, setKind] = useState("all");
  const [page, setPage] = useState(0);
  const kinds = useQuery({
    queryKey: ["financial-object-kinds"],
    queryFn: () => fetchFinancialObjectKinds(accessToken!),
    enabled: Boolean(accessToken),
    staleTime: 300_000,
  });
  const selectedKind = kinds.data?.find((item) => item.kind === kind)?.kind;
  const instruments = useQuery({
    queryKey: ["research-instruments", user?.id, search, selectedKind, page],
    queryFn: () => fetchInstruments(accessToken, {
      q: search, kind: selectedKind, limit: pageSize, offset: page * pageSize, sort: "symbol",
    }),
    enabled: Boolean(accessToken),
    placeholderData: keepPreviousData,
  });
  const labels = new Map(kinds.data?.map((item) => [item.kind, item.name]));
  return <PageStack>
    <PageHeader title="证券资料" description="按代码或名称查找股票、基金和指数，查看交易属性和历史行业归属。"
      actionItems={[
        { label: "行情分析", href: "/market/instruments", variant: "outline" },
        { label: "研究项目", href: "/research/projects", variant: "outline" },
      ]} />
    <Card>
      <CardHeader><CardTitle>证券目录</CardTitle></CardHeader>
      <CardContent className="flex flex-col gap-4">
        <form className="flex flex-wrap items-end gap-3" onSubmit={(event) => {
          event.preventDefault();
          setSearch(text.trim());
          setPage(0);
        }}>
          <Field className="w-full sm:w-64">
            <FieldLabel htmlFor={`${id}-search`}>代码或名称</FieldLabel>
            <Input id={`${id}-search`} value={text} maxLength={160} onChange={(event) => setText(event.target.value)} />
          </Field>
          <Field className="w-full sm:w-44">
            <FieldLabel htmlFor={`${id}-kind`}>证券类型</FieldLabel>
            <Select value={kind} onValueChange={(value) => { setKind(value); setPage(0); }}>
              <SelectTrigger id={`${id}-kind`}><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup><SelectItem value="all">全部类型</SelectItem>
                {kinds.data?.filter((item) => listedKinds.has(item.kind)).map((item) => (
                  <SelectItem key={item.kind} value={item.kind}>{item.name}</SelectItem>
                ))}
              </SelectGroup></SelectContent>
            </Select>
          </Field>
          <Button type="submit">查询</Button>
        </form>
        {instruments.isPending ? <LoadingState>正在读取证券目录</LoadingState>
          : instruments.isError ? <ApiErrorAlert error={instruments.error} onRetry={() => void instruments.refetch()} />
          : !instruments.data.items.length ? <EmptyState title="没有符合条件的证券">可调整名称、代码或证券类型。</EmptyState>
          : <>
            <Table aria-label="证券目录" scrollLabel="证券目录表格滚动区">
              <TableHeader><TableRow>
                <TableHead scope="col">证券</TableHead><TableHead scope="col">类型</TableHead>
                <TableHead scope="col">交易属性</TableHead><TableHead scope="col">交易所</TableHead>
              </TableRow></TableHeader>
              <TableBody>{instruments.data.items.map((item) => {
                const object = item.research_object;
                const href = `/research/instruments/${encodeURIComponent(item.market.code)}/${encodeURIComponent(item.symbol)}`;
                return <TableRow key={item.id}>
                  <TableCell><Link className="font-medium underline underline-offset-4" href={href}>{item.name}</Link>
                    <span className="block text-xs text-muted-foreground">{item.symbol}</span>
                  </TableCell>
                  <TableCell>{object ? (labels.get(object.kind) ?? item.instrument_type) : "待确认"}</TableCell>
                  <TableCell>{object ? tradingAccessLabels[object.trading_access] : "待核实"}</TableCell>
                  <TableCell>{item.exchange.code}</TableCell>
                </TableRow>;
              })}</TableBody>
            </Table>
            <PagePagination label="证券对象" page={page} hasNext={Boolean(instruments.data.has_next)} disabled={instruments.isPlaceholderData}
              description={`第 ${page + 1} 页，共 ${instruments.data.total} 项`} onPageChange={setPage} />
          </>}
      </CardContent>
    </Card>
    <Card>
      <CardHeader><CardTitle>各类证券与研究对象的属性</CardTitle></CardHeader>
      <CardContent>
        {kinds.isPending ? <LoadingState>正在读取对象定义</LoadingState>
          : kinds.isError ? <ApiErrorAlert error={kinds.error} onRetry={() => void kinds.refetch()} />
          : <Table aria-label="各类证券与研究对象的属性">
            <TableHeader><TableRow>
              <TableHead scope="col">对象</TableHead><TableHead scope="col">交易属性</TableHead><TableHead scope="col">支持的查询</TableHead>
            </TableRow></TableHeader>
            <TableBody>{kinds.data.map((item) => <TableRow key={item.kind}>
              <TableCell className="font-medium">{item.name}</TableCell>
              <TableCell>{tradingAccessLabels[item.trading_access]}</TableCell>
              <TableCell>{item.capabilities.filter((item) => item !== "tradable").map((item) => capabilityLabels[item]).join("、") || "—"}</TableCell>
            </TableRow>)}</TableBody>
          </Table>}
      </CardContent>
    </Card>
  </PageStack>;
}
