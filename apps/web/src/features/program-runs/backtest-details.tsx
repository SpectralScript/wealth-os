"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { fetchBacktestDetails } from "@/lib/api/program-runs";
import type { BacktestDetailSection, BacktestDetailsRead } from "@/types/program-run";

import { BacktestDetailEvidence, entryLabel, executionLabel, formatBacktestMoney, rowIdentity } from "./backtest-detail-evidence";

const sections = {
  sessions: { title: "持仓与现金", value: "收盘持仓", amount: "收盘现金", empty: "暂无会话记录" },
  fills: { title: "模拟成交", value: "申报 / 成交", amount: "执行状态", empty: "暂无模拟订单" },
  ledger: { title: "模拟账本", value: "数量变动", amount: "现金变动", empty: "暂无账本变动" },
};

export function BacktestDetails({ token, owner, runId, available }: {
  token: string; owner: string; runId: string; available: boolean;
}) {
  const router = useRouter();
  const params = useSearchParams();
  const requestedSection = params.get("backtestSection");
  const section = requestedSection && Object.hasOwn(sections, requestedSection)
    ? requestedSection as BacktestDetailSection : "sessions";
  const requestedPage = Number(params.get("backtestPage"));
  const page = Number.isInteger(requestedPage) && requestedPage > 0 && requestedPage <= 128
    ? requestedPage : 1;
  const target = params.get("backtestRow");
  const query = useQuery({
    queryKey: ["program-runs", owner, "backtest-details", runId, section, page],
    queryFn: ({ signal }) => fetchBacktestDetails(token, runId, section, page, signal),
    enabled: available,
    retry: false,
    gcTime: 0,
  });

  function href(next: BacktestDetailSection, nextPage: number, row?: string, anchor = "backtest-details") {
    const search = new URLSearchParams(params.toString());
    search.set("runId", runId);
    search.set("backtestSection", next);
    search.set("backtestPage", String(nextPage));
    if (row) search.set("backtestRow", row);
    else search.delete("backtestRow");
    return `/tasks/runs?${search.toString()}#${anchor}`;
  }

  useEffect(() => {
    if (target && query.data?.items.some((row) => rowIdentity(row) === target)) {
      document.getElementById(`backtest-${target}`)?.scrollIntoView({ block: "center" });
    }
  }, [query.data, target]);

  return (
    <Card id="backtest-details" className="scroll-mt-48">
      <CardHeader>
        <CardTitle>回测明细</CardTitle>
        <CardDescription>模拟持仓、现金与订单记录。金额单位为人民币元，数量单位为股。</CardDescription>
      </CardHeader>
      <CardContent>
        {!available ? <EmptyState title="尚无回测明细">回测完成并保存后可读取原生记录。</EmptyState> : (
          <Tabs value={section} onValueChange={(next) => {
            router.push(href(next as BacktestDetailSection, 1), { scroll: false });
          }}>
            <TabsList aria-label="回测明细分类">
              {Object.entries(sections).map(([key, { title }]) => <TabsTrigger key={key} value={key}>{title}</TabsTrigger>)}
            </TabsList>
            <TabsContent value={section} className="min-w-0">
              {query.isPending ? <LoadingState>正在验真并读取回测明细…</LoadingState>
                : query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />
                : <DetailPage data={query.data} target={target} href={href} />}
            </TabsContent>
          </Tabs>
        )}
      </CardContent>
    </Card>
  );
}

function DetailPage({ data, target, href }: {
  data: BacktestDetailsRead;
  target: string | null;
  href: (section: BacktestDetailSection, page: number, row?: string, anchor?: string) => string;
}) {
  const config = sections[data.section];
  const lastPage = Math.max(1, Math.ceil(data.total / data.page_size));
  return (
    <div className="flex min-w-0 flex-col gap-3">
      {data.items.length ? (
        <Table aria-label={`${config.title}明细`} className="text-xs [&_td]:px-1.5 [&_th]:px-1.5 sm:text-sm sm:[&_td]:px-3 sm:[&_th]:px-3">
          <TableHeader><TableRow>
            <TableHead>会话</TableHead><TableHead>{config.value}</TableHead>
            <TableHead>{config.amount}</TableHead><TableHead>证据</TableHead>
          </TableRow></TableHeader>
          <TableBody>{data.items.map((row) => {
            const identity = rowIdentity(row);
            return (
              <TableRow key={identity} id={`backtest-${identity}`} data-state={target === identity ? "selected" : undefined}>
                <TableCell>
                  <span className="whitespace-nowrap">{row.trade_date}</span>
                  {row.kind === "fill" ? <span className="block">{row.asset_id} · {row.side === "buy" ? "买入" : "卖出"}</span> : null}
                  {row.kind === "ledger" ? <span className="block">{entryLabel(row.event_type)} · {row.asset_id ?? "组合"}</span> : null}
                </TableCell>
                <TableCell>
                  {row.kind === "session" ? (row.positions.length ? row.positions.map((position) => (
                    <span key={position.asset_id} className="block">{position.asset_id} {position.quantity} 股</span>
                  )) : "空仓") : row.kind === "fill" ? `${row.requested_quantity} / ${row.filled_quantity}` : row.quantity_delta}
                </TableCell>
                <TableCell className="tabular-nums">
                  {row.kind === "fill" ? executionLabel(row)
                    : formatBacktestMoney(row.kind === "ledger" ? row.cash_delta : row.closing_cash)}
                </TableCell>
                <TableCell><BacktestDetailEvidence row={row} data={data} href={href(data.section, data.page, identity)} /></TableCell>
              </TableRow>
            );
          })}</TableBody>
        </Table>
      ) : (
        <EmptyState title={data.total ? "当前页没有明细" : config.empty}
          action={data.total ? <Button asChild variant="outline" size="sm">
            <Link href={href(data.section, 1)} scroll={false}>返回第一页</Link>
          </Button> : undefined}>
          {data.total ? "可返回第一页查看已保存记录。" : "该制品在当前分类没有原生记录，可切换其他分类核对。"}
        </EmptyState>
      )}
      {data.total ? (
        <nav aria-label="回测明细分页" className="flex flex-wrap items-center gap-2">
          <Button size="sm" variant="outline" asChild={data.page > 1} disabled={data.page <= 1}>
            {data.page > 1 ? <Link href={href(data.section, data.page - 1)} scroll={false}>上一页</Link> : "上一页"}
          </Button>
          <span role="status" className="text-xs text-muted-foreground">
            第 {data.page} / {lastPage} 页，共 {data.total} 条
          </span>
          <Button size="sm" variant="outline" asChild={data.page < lastPage} disabled={data.page >= lastPage}>
            {data.page < lastPage ? <Link href={href(data.section, data.page + 1)} scroll={false}>下一页</Link> : "下一页"}
          </Button>
        </nav>
      ) : null}
      <Link className="w-fit text-xs text-primary underline underline-offset-4"
        href={href(data.section, data.page, undefined, "run-detail")}>回到对应运行</Link>
    </div>
  );
}
