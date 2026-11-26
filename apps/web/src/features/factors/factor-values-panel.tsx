"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import { useMemo, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { DatePicker } from "@/components/ui/date-picker";
import { Checkbox } from "@/components/ui/checkbox";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Fact } from "@/features/program-runs/run-presenters";
import { ApiClientError } from "@/lib/api/core";
import { DataPlatformClient } from "@/lib/api/data-platform";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { FactorReadError } from "./factor-read-error";
import type { FactorPlotLine, FactorPlotMode } from "./factor-value-plot";

const Plot = dynamic(() => import("./factor-value-plot").then((module) => module.FactorValuePlot), {
  ssr: false,
  loading: () => <LoadingState>正在绘制因子值</LoadingState>,
});
const PAGE_SIZE = 10;
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });

export function FactorValuesPanel({ token, owner, configuration, factor }: {
  token: string; owner: string; configuration: string; factor: string;
}) {
  const query = useQuery({
    queryKey: ["fixed-factor-values", owner, configuration, factor],
    queryFn: ({ signal }) => new DataPlatformClient(token).getFactorValues(configuration, factor, signal),
    retry: false,
    gcTime: 0,
  });
  if (query.isError) return <FactorReadError error={query.error} retry={() => void query.refetch()} />;
  if (query.isPending) return <LoadingState>正在读取固定因子值与覆盖</LoadingState>;
  return query.data.page
    ? <PagedFactorObservations key={query.data.dataset_id} token={token} owner={owner} initial={query.data} />
    : <FactorObservations data={query.data} />;
}

function PagedFactorObservations({ token, owner, initial }: {
  token: string; owner: string; initial: OpenApiSchemas["FactorValuesRead"];
}) {
  const [from, setFrom] = useState(initial.start);
  const [to, setTo] = useState(initial.end);
  const [symbol, setSymbol] = useState("all");
  const completeRange = from === initial.start && to === initial.end && symbol === "all";
  const valid = from >= initial.start && to <= initial.end && from < to;
  const query = useInfiniteQuery({
    queryKey: ["factor-observation-pages", owner, initial.configuration_id, initial.dataset_id, initial.factor, from, to, symbol],
    initialPageParam: null as string | null,
    initialData: completeRange ? { pages: [initial], pageParams: [null] } : undefined,
    enabled: valid,
    staleTime: Infinity,
    gcTime: 0,
    retry: false,
    queryFn: async ({ pageParam, signal }) => {
      const next = await new DataPlatformClient(token).getFactorValues(
        initial.configuration_id, initial.factor, signal,
        { start: from, end: to, symbols: symbol === "all" ? undefined : [symbol], cursor: pageParam },
      );
      if (next.dataset_id !== initial.dataset_id || next.definition_hash !== initial.definition_hash) {
        throw new Error("固定观测身份已变化，请重新读取配置。");
      }
      return next;
    },
    getNextPageParam: (last) => last.page?.next_cursor,
  });
  const data = useMemo(() => {
    const pages = query.data?.pages;
    const first = pages?.[0];
    if (!first || !pages) return undefined;
    return {
      ...first,
      rows: pages.flatMap((item) => item.rows),
      overlay: first.overlay ? { ...first.overlay, rows: pages.flatMap((item) => item.overlay?.rows ?? []) } : null,
      companions: first.companions?.map((line) => ({
        ...line,
        values: pages.flatMap((item) => item.companions?.find((part) => part.name === line.name)?.values ?? item.rows.map(() => null)),
      })),
    };
  }, [query.data]);
  const fault = query.error instanceof ApiClientError ? query.error : null;
  const inaccessible = fault && (fault.isPermissionDenied || fault.status === 404 || fault.status === 409);
  if (inaccessible) return <FactorReadError error={fault} retry={() => void query.refetch()} />;
  return <div className="flex min-w-0 flex-col gap-4">
    <FieldGroup className="grid gap-3 sm:grid-cols-3">
      <Field><FieldLabel htmlFor="factor-range-start">读取开始日</FieldLabel><DatePicker id="factor-range-start" aria-label="读取开始日" value={from} onChange={setFrom} /></Field>
      <Field><FieldLabel htmlFor="factor-range-end">读取结束日（不含）</FieldLabel><DatePicker id="factor-range-end" aria-label="读取结束日（不含）" value={to} onChange={setTo} /></Field>
      <Field><FieldLabel htmlFor="factor-range-symbol">读取证券</FieldLabel>
        <Select value={symbol} onValueChange={setSymbol}><SelectTrigger id="factor-range-symbol"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup><SelectItem value="all">全部固定证券</SelectItem>
            {initial.symbols.map((item) => <SelectItem key={item} value={item}>{item}</SelectItem>)}
          </SelectGroup></SelectContent>
        </Select>
      </Field>
    </FieldGroup>
    {!valid ? <Alert><AlertTitle>请选择固定区间内的有效日期范围</AlertTitle></Alert> :
      query.isPending ? <LoadingState>正在读取此范围的固定观测</LoadingState> :
      data ? <FactorObservations key={JSON.stringify([from, to, symbol])} data={data} /> : null}
    {valid && query.isError ? <FactorReadError error={query.error} retry={() => {
      if (query.isFetchNextPageError) void query.fetchNextPage();
      else void query.refetch();
    }} /> : null}
    {valid && query.hasNextPage && !query.isError ? <Button type="button" variant="outline" className="w-fit"
      disabled={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>
      {query.isFetchingNextPage ? "正在读取下一批…" : "读取下一批观测"}
    </Button> : null}
  </div>;
}

function FactorObservations({ data }: { data: OpenApiSchemas["FactorValuesRead"] }) {
  const [date, setDate] = useState("all");
  const [symbol, setSymbol] = useState("all");
  const chartLines = Boolean(data.page) || Boolean(data.companions?.length) || data.factor === "sma_20d" || data.factor === "rsi_20d";
  const defaultMode = data.start !== data.end && (!data.page || data.rows.some((row) => row.sample_date !== data.rows[0]?.sample_date)) ? "time" : "distribution";
  const [mode, setMode] = useState<FactorPlotMode>(chartLines ? defaultMode : "distribution");
  const [missingOnly, setMissingOnly] = useState(false);
  const [page, setPage] = useState(0);
  const dates = [...new Set(data.rows.map((row) => row.sample_date))];
  const rows = useMemo(() => data.rows.filter((row) =>
    (date === "all" || row.sample_date === date) &&
    (symbol === "all" || row.entity_id === symbol) &&
    (!missingOnly || row.value == null)
  ), [data.rows, date, symbol, missingOnly]);
  const available = rows.filter((row) => row.value != null).length;
  const excluded = rows.filter((row) => !row.dataset_eligible).length;
  const price = data.overlay;
  const priceByKey = useMemo(() => new Map(
    price?.rows.map((row) => [`${row.sample_date}:${row.entity_id}`, row.value]) ?? [],
  ), [price]);
  const lines = useMemo<FactorPlotLine[] | undefined>(() => {
    if (!chartLines) return undefined;
    const name = data.factor === "sma_20d" ? "SMA20" : data.factor === "rsi_20d" ? "RSI20" : seriesLabel(data.factor);
    const main = { name, rows: data.rows };
    const related = data.companions?.map((line) => ({
      name: seriesLabel(line.name), rows: data.rows.map((row, index) => ({ ...row, value: line.values[index] ?? null })),
    })) ?? [];
    return price ? [{ name: "后复权收盘价", rows: price.rows }, { ...main, dashed: true }, ...related] : [main, ...related];
  }, [chartLines, data.companions, data.factor, data.rows, price]);
  const rowIndex = useMemo(() => new Map(data.rows.map((row, index) => [
    `${row.sample_date}:${row.entity_id}`, index,
  ])), [data.rows]);
  const hasPricePoint = rows.some((row) => priceByKey.get(`${row.sample_date}:${row.entity_id}`) != null);
  const hasCompanionPoint = rows.some((row) => {
    const index = rowIndex.get(`${row.sample_date}:${row.entity_id}`) ?? -1;
    return data.companions?.some((line) => line.values[index] != null);
  });
  const pageCount = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  const currentPage = Math.min(page, pageCount - 1);
  const unit = data.unit ?? "库未声明";
  const chartTitle = mode === "distribution" ? "因子值分布" : "因子值随日期变化";
  return (
    <section className="flex min-w-0 flex-col gap-5 pt-2" aria-label="固定因子值与覆盖">
      <dl className="grid min-w-0 gap-3 sm:grid-cols-2">
        <Fact label="固定区间（左闭右开）">{data.start} 至 {data.end}</Fact>
        <Fact label="固定证券">{data.symbols.join("、")}</Fact>
        <Fact label="因子值单位">{unit}</Fact>
        {data.page ? <Fact label="固定截止时间">{data.page.observed_through}</Fact> : null}
        {data.page ? <Fact label="来源固定回执">{data.page.source_retrieved_at ?? "该版本无来源回执"}</Fact> : null}
        <Fact label="历史口径">{data.history_mode === "current_restated" ? "当前重述" : data.history_mode === "complete" ? "完整历史" : data.history_mode}</Fact>
      </dl>

      <section className="flex min-w-0 flex-col gap-3 border-t pt-4" aria-label="冻结区间覆盖">
        <h3 className="font-medium">冻结区间覆盖</h3>
        {data.coverage.length ? data.coverage.map((item) => (
          <div key={item.year} className="flex flex-col gap-1 text-sm">
            <p>{item.year} 年 · {item.expected ? <strong>{item.available}/{item.expected}（{percent.format(item.coverage)}）</strong> : "无预期样本"}</p>
            <p className="text-muted-foreground">缺失 {item.missing} · 时点未可知 {item.not_known} · 重复 {item.duplicate}</p>
          </div>
        )) : <p className="text-sm text-muted-foreground">库未返回所选因子的覆盖记录。</p>}
        <p className="text-xs text-muted-foreground">覆盖来自冻结策略下的股票池与因子，筛选只影响下方图表及明细。</p>
        {!data.dataset_ready ? (
          <Alert>
            <AlertTitle>整组 Dataset 仍有就绪阻断</AlertTitle>
            <AlertDescription>
              {data.readiness_blockers.length ? <ul className="flex list-disc flex-col gap-1 pl-4">{data.readiness_blockers.map((item) => <li key={item}>{item}</li>)}</ul> : null}
            </AlertDescription>
          </Alert>
        ) : null}
      </section>

      <div className="flex min-w-0 flex-col gap-4 border-t pt-4">
        <FieldGroup className="grid gap-3 sm:grid-cols-3">
          <Field className="min-w-0">
            <FieldLabel htmlFor="factor-value-date">样本日</FieldLabel>
            <Select value={date} onValueChange={(value) => { setDate(value); setPage(0); }}>
              <SelectTrigger id="factor-value-date" className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup><SelectItem value="all">全部样本日</SelectItem>
                {dates.map((date) => <SelectItem key={date} value={date}>{date}</SelectItem>)}
              </SelectGroup></SelectContent>
            </Select>
          </Field>
          <Field className="min-w-0">
            <FieldLabel htmlFor="factor-value-symbol">证券</FieldLabel>
            <Select value={symbol} onValueChange={(value) => { setSymbol(value); setPage(0); }}>
              <SelectTrigger id="factor-value-symbol" className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup><SelectItem value="all">全部证券</SelectItem>
                {data.symbols.map((symbol) => <SelectItem key={symbol} value={symbol}>{symbol}</SelectItem>)}
              </SelectGroup></SelectContent>
            </Select>
          </Field>
          <Field className="min-w-0">
            <FieldLabel htmlFor="factor-value-mode">图表</FieldLabel>
            <Select value={mode} onValueChange={(value) => setMode(value === "time" ? "time" : "distribution")}>
              <SelectTrigger id="factor-value-mode" className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>
                <SelectItem value="distribution">原值分布</SelectItem>
                <SelectItem value="time">按日期查看</SelectItem>
              </SelectGroup></SelectContent>
            </Select>
          </Field>
        </FieldGroup>
        <Field orientation="horizontal" className="gap-2">
          <Checkbox id="factor-missing-only" checked={missingOnly} onCheckedChange={(checked) => { setMissingOnly(checked === true); setPage(0); }} />
          <FieldLabel htmlFor="factor-missing-only">仅看无可用值</FieldLabel>
        </Field>
        <figure className="min-w-0" aria-label={chartTitle}>
          <figcaption className="flex flex-col gap-1">
            <h3 className="font-medium">{chartTitle}</h3>
            <p className="text-xs text-muted-foreground">
              每个点对应一条有值观测。当前切片有 {rows.length} 行，其中 {available} 行有值，整组排除 {excluded} 行。点可能重叠，明细可逐行核对。
            </p>
          </figcaption>
          {available || (mode === "time" && (hasPricePoint || hasCompanionPoint)) ? (
            <Plot rows={rows} mode={mode} unit={data.unit} lines={lines} pointsScale={data.factor === "rsi_20d"} />
          ) : (
            <EmptyState title={rows.length ? "该切片没有可绘制的值" : "该切片没有匹配的观测"}>
              {rows.length ? "下方明细保留缺失状态和样本排除原因。" : "调整日期、证券或缺失筛选可查看其他观测。"}
            </EmptyState>
          )}
        </figure>
        {rows.length ? (
          <>
            <Table aria-label="因子值明细" className="min-w-[46rem]">
              <TableHeader><TableRow>
                <TableHead>样本日</TableHead><TableHead>证券</TableHead><TableHead>因子值</TableHead>
                {price ? <TableHead>后复权收盘价</TableHead> : null}
                {data.companions?.map((line) => <TableHead key={line.name}>{seriesLabel(line.name)}</TableHead>)}
                <TableHead>因子可知时间（UTC）</TableHead><TableHead>因子状态与样本排除</TableHead>
              </TableRow></TableHeader>
              <TableBody>
                {rows.slice(currentPage * PAGE_SIZE, (currentPage + 1) * PAGE_SIZE).map((row) => (
                  <TableRow key={`${row.sample_date}:${row.entity_id}`}>
                    <TableCell>{row.sample_date}</TableCell>
                    <TableCell>{row.entity_id}</TableCell>
                    <TableCell className="tabular-nums">{row.value ?? "—"}</TableCell>
                    {price ? <TableCell className="tabular-nums">{priceByKey.get(`${row.sample_date}:${row.entity_id}`) ?? "—"}</TableCell> : null}
                    {data.companions?.map((line) => <TableCell key={line.name} className="tabular-nums">
                      {line.values[rowIndex.get(`${row.sample_date}:${row.entity_id}`) ?? -1] ?? "—"}
                    </TableCell>)}
                    <TableCell>{row.feature_known_at?.replace("T", " ").replace(/(?:Z|\+00:00)$/, "") ?? "—"}</TableCell>
                    <TableCell className="whitespace-normal">
                      {featureStatus(row)}
                      {!row.dataset_eligible ? <div className="break-words text-muted-foreground">整组样本排除{row.exclusion_reasons.length ? ` · ${row.exclusion_reasons.join("、")}` : ""}</div> : null}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            {pageCount > 1 ? <div className="flex flex-wrap items-center gap-2" aria-label="因子值明细分页">
              <Button type="button" variant="outline" size="sm" disabled={currentPage === 0} onClick={() => setPage(currentPage - 1)}>上一页</Button>
              <span className="text-sm tabular-nums">{currentPage + 1} / {pageCount}</span>
              <Button type="button" variant="outline" size="sm" disabled={currentPage + 1 >= pageCount} onClick={() => setPage(currentPage + 1)}>下一页</Button>
            </div> : null}
          </>
        ) : null}
      </div>
      <dl className="grid min-w-0 gap-3 border-t pt-4 sm:grid-cols-2">
        <Fact label="固定 Dataset">{data.dataset_id}</Fact>
        <Fact label="覆盖策略">{data.policy_hash}</Fact>
        <Fact label="公共快照">{data.snapshot_id}</Fact>
        <Fact label="因子定义">{data.definition_hash}</Fact>
        {price ? <Fact label="叠加价格定义">{price.definition_hash}</Fact> : null}
      </dl>
    </section>
  );
}

function featureStatus(row: OpenApiSchemas["FactorValueRowRead"]) {
  if (row.feature_status == null) return "公共组成项无记录";
  if (row.feature_status === "missing_or_insufficient_history") return "缺失或历史不足";
  if (row.feature_status === "available") return row.value == null ? "该样本日无可用值" : "有值";
  return row.feature_status;
}

function seriesLabel(name: string): string {
  return ({
    adx_14d: "ADX14", plus_di_14d: "+DI14", minus_di_14d: "−DI14",
    kdj_k_9_3_3: "K 线", kdj_d_9_3_3: "D 线", kdj_j_9_3_3: "J 线",
    operating_cash_yield: "经营现金流收益率",
    industry_size_neutral_value: "行业和规模中性价值",
  } as Record<string, string>)[name] ?? name;
}
