"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { DataPlatformClient } from "@/lib/api/data-platform";
import { fetchPortfolioPerformance } from "@/lib/api/portfolio-performance";
import type { ValuationHistory } from "@/lib/api/portfolio-valuations";
import { formatChinaDateTime } from "@/lib/time";

import { AccountSelect } from "./account-select";
import { PerformanceResult } from "./performance-result";

const BENCHMARK_ITEM = "cn_index_daily_bars";

export function PortfolioPerformance({ owner, token, portfolio, account, valuations }: {
  owner: string; token: string; portfolio: string; account: string; valuations: ValuationHistory["items"];
}) {
  const [early, setEarly] = useState("");
  const [late, setLate] = useState("");
  const [benchmark, setBenchmark] = useState("");
  const [symbol, setSymbol] = useState("");
  const [cursor, setCursor] = useState<string | null>(null);
  const versions = useQuery({
    queryKey: ["performance-benchmark-versions", owner, cursor],
    queryFn: ({ signal }) => new DataPlatformClient(token).listFixedDataVersions(BENCHMARK_ITEM, cursor, signal),
    enabled: valuations.length >= 2,
    retry: false,
  });
  const result = useMutation({
    mutationFn: () => fetchPortfolioPerformance(token, {
      portfolio_id: portfolio, account_id: account, start_valuation_id: early, end_valuation_id: late,
      benchmark_reference_id: benchmark, benchmark_symbol: symbol.trim().toUpperCase(),
    }),
  });
  const initial = valuations.find((row) => row.id === early);
  const terminal = valuations.find((row) => row.id === late);
  const options = valuations.map((row) => ({
    id: row.id, name: `${formatChinaDateTime(row.valued_at)} · ${row.total_equity} CNY · ${row.id.slice(0, 8)}`,
  }));
  const references = (versions.isError ? [] : versions.data?.items ?? []).map((row) => ({ id: row.id, name: row.label }));
  const canRun = Boolean(initial && terminal && initial.valued_at < terminal.valued_at
    && references.some((option) => option.id === benchmark) && /^[A-Z0-9][A-Z0-9._-]{0,39}$/i.test(symbol.trim()));
  return <>
    <Card id="portfolio-period">
      <CardHeader>
        <CardTitle asChild><h2>区间绩效与归因</h2></CardTitle>
        <CardDescription>选择同一份已确认账单对应的期初和期末估值，以及同一期间的价格指数。</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {valuations.length < 2 && <EmptyState title="至少需要两份已保存的估值"
          action={<Button asChild variant="outline"><a href="#freeze-valuation">查看估值输入</a></Button>}>
          先保存同一账户的期初与期末估值。
        </EmptyState>}
        {valuations.length >= 2 && versions.isPending && <LoadingState>正在读取固定基准版本</LoadingState>}
        {versions.isError && <ApiErrorAlert error={versions.error} onRetry={() => void versions.refetch()} />}
        {versions.isSuccess && references.length === 0 && <EmptyState title="暂无获授权的指数日行情"
          action={<Button asChild variant="outline"><Link href="/data/assets?feature=access&item=cn_index_daily_bars">查看指数数据</Link></Button>}>
          先登记含区间两端收盘点位的固定版本。
        </EmptyState>}
        {valuations.length >= 2 && references.length > 0 && <form className="flex flex-col gap-4" onSubmit={(event) => {
          event.preventDefault();
          if (canRun && !result.isPending) result.mutate();
        }}>
          <FieldGroup className="grid gap-4 sm:grid-cols-2">
            <AccountSelect id="performance-start" label="期初估值" value={early} options={options} disabled={result.isPending}
              onChange={(value) => { setEarly(value); result.reset(); }} />
            <AccountSelect id="performance-end" label="期末估值" value={late} options={options} disabled={result.isPending}
              onChange={(value) => { setLate(value); result.reset(); }} />
            <AccountSelect id="performance-benchmark" label="固定基准版本" value={benchmark} options={references} disabled={result.isPending}
              onChange={(value) => { setBenchmark(value); result.reset(); }} />
            <Field>
              <FieldLabel htmlFor="performance-symbol">指数代码</FieldLabel>
              <Input id="performance-symbol" placeholder="例如 000300.SH" value={symbol} maxLength={40} disabled={result.isPending}
                onChange={(event) => { setSymbol(event.target.value); result.reset(); }} />
            </Field>
          </FieldGroup>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={!canRun || result.isPending}>{result.isPending ? "正在计算…" : "查看固定区间绩效"}</Button>
            {versions.data?.next_cursor && <Button type="button" variant="outline" disabled={result.isPending}
              onClick={() => { setBenchmark(""); setCursor(versions.data!.next_cursor); result.reset(); }}>更多基准版本</Button>}
            {cursor && <Button type="button" variant="outline" disabled={result.isPending}
              onClick={() => { setBenchmark(""); setCursor(null); result.reset(); }}>返回首批基准</Button>}
          </div>
        </form>}
        {initial && terminal && initial.valued_at >= terminal.valued_at
          && <p className="text-muted-foreground">期末估值须晚于期初估值。</p>}
        {result.isError && <ApiErrorAlert error={result.error} onRetry={() => { if (canRun) result.mutate(); }} />}
      </CardContent>
    </Card>
    {result.data && canRun && <PerformanceResult report={result.data} />}
  </>;
}
