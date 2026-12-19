"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { ContentLayout } from "@/components/ui/content-layout";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";

import { WorkspaceBoardHeader } from "@/components/layout/workspace-board-layout";
import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Fact, FactGrid } from "@/components/ui/fact-grid";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Checkbox } from "@/components/ui/checkbox";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { SelectField } from "@/components/ui/select-field";

import type { ChartDateRange } from "@/features/metrics/chart-date-range";
import { initialIndicatorRange, olderIndicatorRange, useIndicatorPrefetch, type IndicatorHistoryControls } from "@/features/metrics/indicator-timeline";
import { savedFactorSeries } from "@/features/metrics/fixed-factor-history";
import { MetricChartButton } from "@/features/metrics/metric-history";
import { shiftHistoryDate } from "@/features/metrics/metric-history-query";

import { ApiClientError } from "@/lib/api/core";
import { DataPlatformClient } from "@/lib/api/data-platform";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { FactorReadError } from "./factor-read-error";
import type { FactorPlotLine, FactorPlotMode } from "./factor-value-plot";
import { FactorValueDistribution, factorValueInBin, isFiniteFactorValue, useFactorValueDistribution } from "./factor-value-distribution";

const Plot = dynamic(() => import("./factor-value-plot").then((module) => module.FactorValuePlot), {
  ssr: false,
  loading: () => <LoadingState>正在绘制因子值</LoadingState>,
});
type FactorObservationPage = { range: ChartDateRange; cursor: string | null };
const PAGE_SIZE = 10;
const percent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2 });
const count = new Intl.NumberFormat("zh-CN");

export function FactorValuesPanel({ token, owner, configuration, factor, instrument, availableFactors = [factor] }: {
  token: string; owner: string; configuration: string; factor: string; instrument?: string; availableFactors?: string[];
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
    ? <PagedFactorObservations key={query.data.dataset_id} token={token} owner={owner} initial={query.data}
      instrument={instrument} availableFactors={availableFactors} />
    : <FactorObservations key={factor} data={query.data} instrument={instrument} availableFactors={availableFactors} />;
}

function PagedFactorObservations({ token, owner, initial, instrument, availableFactors }: {
  token: string; owner: string; initial: OpenApiSchemas["FactorValuesRead"]; instrument?: string; availableFactors: string[];
}) {
  const stockLabel = useStockLabel();
  const latest = shiftHistoryDate(initial.end, -1);
  const range = initialIndicatorRange(latest, initial.start);
  const [symbol, setSymbol] = useState(instrument ?? "all");
  const valid = range.start <= range.end;
  const firstPage: FactorObservationPage = { range, cursor: null };
  const query = useInfiniteQuery({
    queryKey: ["factor-observation-pages", owner, initial.configuration_id, initial.dataset_id, initial.factor, range.start, latest, symbol],
    initialPageParam: firstPage,
    initialData: range.start === initial.start && symbol === "all" ? { pages: [initial], pageParams: [firstPage] } : undefined,
    enabled: valid,
    staleTime: Infinity,
    gcTime: 0,
    retry: false,
    queryFn: async ({ pageParam, signal }) => {
      const next = await new DataPlatformClient(token).getFactorValues(
        initial.configuration_id, initial.factor, signal,
        { start: pageParam.range.start, end: shiftHistoryDate(pageParam.range.end, 1),
          symbols: symbol === "all" ? undefined : [symbol], cursor: pageParam.cursor },
      );
      if (next.dataset_id !== initial.dataset_id || next.definition_hash !== initial.definition_hash) {
        throw new Error("固定观测身份已变化，请重新读取配置。");
      }
      return next;
    },
    getNextPageParam: (last, _pages, current, previous) => {
      const cursor = last.page?.next_cursor;
      if (cursor) return previous.some((page) => page.range.start === current.range.start && page.cursor === cursor)
        ? undefined : { range: current.range, cursor };
      const older = olderIndicatorRange(current.range.start, initial.start);
      return older ? { range: older, cursor: null } : undefined;
    },
  });
  const { fetchNextPage, hasNextPage, isError, isFetching, isFetchNextPageError } = query;
  const pageParams = query.data?.pageParams as FactorObservationPage[] | undefined;
  const lastWindow = pageParams?.at(-1)?.range;
  const hasCursor = Boolean(query.data?.pages.at(-1)?.page?.next_cursor);
  const settledWindow = hasCursor
    ? pageParams?.findLast((page) => page.range.start !== lastWindow?.start)?.range : lastWindow;
  const loadOlder = useCallback(() => { void fetchNextPage({ cancelRefetch: false }); }, [fetchNextPage]);
  useEffect(() => {
    if (valid && hasCursor && hasNextPage && !isFetching && !isError) loadOlder();
  }, [hasCursor, hasNextPage, isError, isFetching, loadOlder, valid]);
  useIndicatorPrefetch({
    pending: isFetching, hasMore: hasNextPage && !isError, loadOlder,
    shouldPrefetch: Boolean(lastWindow?.start === range.start && !hasCursor),
  });
  const history = {
    pending: isFetching || (hasCursor && hasNextPage && !isError),
    failed: isFetchNextPageError, hasMore: hasNextPage && !isError, loadOlder,
  };
  const data = useMemo(() => {
    if (!query.data?.pages[0] || !pageParams) return undefined;
    const first = query.data.pages[0];
    const pages = query.data.pages
      .map((page, index) => ({ page, start: pageParams[index].range.start }))
      .sort((a, b) => a.start.localeCompare(b.start))
      .map(({ page }) => page);
    return {
      ...first,
      rows: pages.flatMap((item) => item.rows),
      overlay: first.overlay ? { ...first.overlay, rows: pages.flatMap((item) => item.overlay?.rows ?? []) } : null,
      companions: first.companions?.map((line) => ({
        ...line,
        values: pages.flatMap((item) => item.companions?.find((part) => part.name === line.name)?.values ?? item.rows.map(() => null)),
      })),
    };
  }, [query.data, pageParams]);
  const fault = query.error instanceof ApiClientError ? query.error : null;
  const inaccessible = fault && (fault.isPermissionDenied || fault.status === 404 || fault.status === 409);
  if (inaccessible) return <FactorReadError error={fault} retry={() => void query.refetch()} />;
  return <ContentLayout>
    {!instrument ? <FieldGroup className="sm:max-w-xs">
      <Field><FieldLabel htmlFor="factor-range-symbol">读取证券</FieldLabel>
        <Select value={symbol} onValueChange={setSymbol}><SelectTrigger id="factor-range-symbol"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup><SelectItem value="all">全部固定证券</SelectItem>
            {initial.symbols.map((item) => <SelectItem key={item} value={item}>{stockLabel(item)}</SelectItem>)}
          </SelectGroup></SelectContent>
        </Select>
      </Field>
    </FieldGroup> : null}
    {!valid ? <Alert><AlertTitle>该研究样本没有有效的日期</AlertTitle></Alert> :
      query.isPending ? <LoadingState>正在读取近期固定观测</LoadingState> :
      data ? <FactorObservations key={symbol} data={data} managedRange={{ start: settledWindow?.start ?? range.start, end: latest }}
        history={history} availableFactors={availableFactors} sourceReport={initial} instrument={symbol === "all" ? undefined : symbol} /> : null}
    {query.isError ? <FactorReadError error={query.error} retry={() => {
      if (isFetchNextPageError) loadOlder();
      else void query.refetch();
    }} /> : null}
  </ContentLayout>;
}

function FactorObservations({ data, managedRange, history, availableFactors, sourceReport = data, instrument }: {
  data: OpenApiSchemas["FactorValuesRead"]; managedRange?: ChartDateRange; availableFactors: string[];
  sourceReport?: OpenApiSchemas["FactorValuesRead"]; instrument?: string; history?: IndicatorHistoryControls;
}) {
  const stockLabel = useStockLabel();
  const latest = shiftHistoryDate(sourceReport.end, -1);
  const range = managedRange ?? { start: sourceReport.start, end: latest };
  const [date, setDate] = useState("all");
  const [symbol, setSymbol] = useState(instrument ?? "all");
  const chartLines = Boolean(data.page) || Boolean(data.companions?.length) || data.factor === "sma_20d" || data.factor === "rsi_20d";
  const [mode, setMode] = useState<FactorPlotMode | "histogram">(chartLines && range.start !== range.end ? "time" : "histogram");
  const [missingOnly, setMissingOnly] = useState(false);
  const [bin, setBin] = useState<string | null>(null);
  const details = useRef<HTMLHeadingElement>(null);
  const missingId = useId();
  const inRange = useMemo(() => data.rows.filter(({ sample_date }) => sample_date >= range.start && sample_date <= range.end),
    [data.rows, range.start, range.end]);
  const dates = useMemo(() => [...new Set(inRange.map((row) => row.sample_date))].sort().reverse(), [inRange]);
  const selectedDate = dates.includes(date) ? date : "all";
  const chosenSymbol = instrument ?? (symbol === "all" ? sourceReport.symbols[0] : symbol);
  const rows = useMemo(() => inRange.filter((row) =>
    (selectedDate === "all" || row.sample_date === selectedDate) &&
    (symbol === "all" || row.entity_id === symbol) &&
    (!missingOnly || !isFiniteFactorValue(row.value))
  ), [inRange, selectedDate, symbol, missingOnly]);
  const distribution = useFactorValueDistribution(rows, mode === "histogram");
  const selectedBin = distribution?.bins.find((entry) => entry.id === bin && entry.count > 0);
  const detailRows = useMemo(() => selectedBin ? rows.filter(({ value }) => factorValueInBin(value, selectedBin)) : rows,
    [rows, selectedBin]);
  const { available, excluded } = useMemo(() => {
    let available = 0, excluded = 0;
    for (const row of rows) {
      if (isFiniteFactorValue(row.value)) available += 1;
      if (!row.dataset_eligible) excluded += 1;
    }
    return { available, excluded };
  }, [rows]);
  const price = data.overlay;
  const priceByKey = useMemo(() => new Map(
    price?.rows.map((row) => [`${row.sample_date}:${row.entity_id}`, row.value]) ?? [],
  ), [price]);
  const lines = useMemo<FactorPlotLine[] | undefined>(() => {
    if (!chartLines) return undefined;
    const name = data.factor === "sma_20d" ? "SMA20" : data.factor === "rsi_20d" ? "RSI20" : seriesLabel(data.factor);
    const main = { name, rows: data.rows, unit: data.unit };
    const related = data.companions?.map((line) => ({
      name: seriesLabel(line.name), unit: line.unit, rows: data.rows.map((row, index) => ({ ...row, value: line.values[index] ?? null })),
    })) ?? [];
    return price ? [{ name: "后复权收盘价", rows: price.rows, unit: price.unit }, main, ...related] : [main, ...related];
  }, [chartLines, data.companions, data.factor, data.rows, data.unit, price]);
  const rowIndex = useMemo(() => new Map(data.rows.map((row, index) => [
    `${row.sample_date}:${row.entity_id}`, index,
  ])), [data.rows]);
  const unit = data.unit ?? "库未声明";
  const chartTitle = mode === "time" ? "因子值走势" : mode === "distribution" ? "按证券查看因子值" : "因子值分布";
  return (
    <section className="flex min-w-0 flex-col gap-5 pt-2" aria-label="固定因子值与覆盖">
      <FactGrid columns={2} className="gap-3">
        <Fact label="固定区间（左闭右开）">{data.start} 至 {data.end}</Fact>
        <Fact label="固定证券">{data.symbols.map((code) => stockLabel(code)).join("、")}</Fact>
        <Fact label="因子值单位">{unit}</Fact>
        {data.page ? <Fact label="固定截止时间">{data.page.observed_through}</Fact> : null}
        <Fact label="历史口径">{data.history_mode === "current_restated" ? "当前重述" : data.history_mode === "complete" ? "完整历史" : data.history_mode}</Fact>
      </FactGrid>

      <Card variant="flat" density="compact" className="min-w-0">
        <WorkspaceBoardHeader title="固定样本覆盖" headingLevel={3} description="按锁定样本计算。下方观测筛选仅作用于已加载明细。" />
        <CardContent layout="grid" spacing="compact">
          {data.coverage.length ? <ContentLayout layout="pair" spacing="compact">
            {data.coverage.map((item) => <div key={item.year} className="grid gap-1 text-sm">
              <p>{item.year} 年 · {item.expected ? <strong>{item.available}/{item.expected}（{percent.format(item.coverage)}）</strong> : "无预期样本"}</p>
              {item.expected ? <span aria-hidden="true" className="h-1 overflow-hidden rounded-full bg-muted">
                <span className="block h-full rounded-full bg-primary" style={{ width: `${Math.min(100, Math.max(0, item.coverage * 100))}%` }} />
              </span> : null}
              <p className="text-xs text-muted-foreground">缺失 {item.missing} · 时点未可知 {item.not_known} · 重复 {item.duplicate}</p>
            </div>)}
          </ContentLayout> : <p className="text-sm text-muted-foreground">库未返回所选因子的覆盖记录。</p>}
          {!data.dataset_ready ? (
            <Alert>
              <AlertTitle>整组数据集尚未就绪</AlertTitle>
              <AlertDescription>
                {data.readiness_blockers.length ? <ul className="flex list-disc flex-col gap-1 pl-4">{data.readiness_blockers.map((item) => <li key={item}>{item}</li>)}</ul> : null}
              </AlertDescription>
            </Alert>
          ) : null}
        </CardContent>
      </Card>

      <Card variant="flat" density="compact" className="min-w-0">
        <WorkspaceBoardHeader title="固定样本观测" headingLevel={3}
          description={`${selectedDate === "all" ? `${range.start} 至 ${range.end}` : selectedDate} · 已加载范围${data.unit ? ` · ${data.unit}` : ""}`} />
        <CardContent layout="grid">
          {chosenSymbol ? <div>
            <MetricChartButton title="固定因子同图比较" initial={[savedFactorSeries(sourceReport, chosenSymbol, sourceReport.factor, stockLabel(chosenSymbol))]}
              choices={sourceReport.symbols.flatMap((entity) => availableFactors.map((factor) => savedFactorSeries(sourceReport, entity, factor, stockLabel(entity))))}
              range={range}>同图比较其他因子</MetricChartButton>
          </div> : null}
          <FieldGroup layout="toolbar">
            <SelectField label="数值图表" className="sm:w-40" value={mode}
              options={{ histogram: "样本分布", time: "时间序列", distribution: "按证券散点" }}
              onChange={(value) => { setMode(value === "time" || value === "distribution" ? value : "histogram"); setBin(null); }} />
            <SelectField label="样本日" className="sm:w-40" value={selectedDate}
              options={[{ value: "all", label: "全部样本日" }, ...dates.map((day) => ({ value: day, label: day }))]}
              onChange={(value) => { setDate(value); setBin(null); }} />
            {!instrument ? <SelectField label="证券" className="sm:w-40" value={symbol}
              options={[{ value: "all", label: "全部证券" }, ...data.symbols.map((item) => ({ value: item, label: stockLabel(item) }))]}
              onChange={(value) => { setSymbol(value); setBin(null); }} /> : null}
            <Field orientation="horizontal" className="gap-2 self-end py-2">
              <Checkbox id={missingId} checked={missingOnly} onCheckedChange={(checked) => { setMissingOnly(checked === true); setBin(null); }} />
              <FieldLabel htmlFor={missingId}>仅看无可用值</FieldLabel>
            </Field>
          </FieldGroup>
          <Card variant="inset" density="compact" className="min-w-0">
            <WorkspaceBoardHeader title={chartTitle} headingLevel={3}
              description={mode === "histogram" ? `当前切片有 ${count.format(excluded)} 条整组排除观测。图表计入所有有值观测。`
                : `已加载 ${count.format(rows.length)} 条观测，其中 ${count.format(available)} 条有值，${count.format(excluded)} 条整组排除。`} />
            <CardContent>
              {distribution ? <FactorValueDistribution distribution={distribution} selected={selectedBin} onSelect={setBin}
                onInspect={() => details.current?.focus()} />
                : mode !== "histogram" && (available || mode === "time")
                  ? <Plot rows={rows} mode={mode} unit={data.unit} lines={lines} range={range} history={history} pointsScale={data.factor === "rsi_20d"} />
                  : <EmptyState title={rows.length ? "该切片没有可绘制的值" : "该切片没有匹配的观测"}>
                    {rows.length ? "下方明细保留缺失状态和样本排除原因。" : "调整日期、证券或缺失筛选可查看其他观测。"}
                  </EmptyState>}
            </CardContent>
          </Card>
          {mode !== "time" && history?.hasMore && !history.failed ? <Button type="button" size="sm" variant="outline"
            className="w-fit" disabled={history.pending} onClick={history.loadOlder}>
            {history.pending ? "正在加载历史数据" : "加载更早的样本"}
          </Button> : null}
          {detailRows.length ? <Card variant="flat" density="flush" className="min-w-0 overflow-hidden">
            <WorkspaceBoardHeader title="因子值明细" headingLevel={3} headingRef={details} />
            <WorkspaceBoardTable label="因子值明细" rows={detailRows} pageSize={PAGE_SIZE}
            showPagination={detailRows.length > PAGE_SIZE} resetKey={`${mode}:${symbol}:${selectedDate}:${missingOnly}:${selectedBin?.id ?? "all"}`}
            rowKey={(row) => `${row.sample_date}:${row.entity_id}`}
            columns={[
              { id: "date", label: "样本日", render: (row) => row.sample_date },
              { id: "object", label: "证券", render: (row) => stockLabel(row.entity_id) },
              { id: "value", label: "因子值", numeric: true, render: (row) => isFiniteFactorValue(row.value) ? row.value : "—" },
              ...(price ? [{ id: "price", label: "后复权收盘价", numeric: true, render: (row: (typeof rows)[number]) =>
                priceByKey.get(`${row.sample_date}:${row.entity_id}`) ?? "—" }] : []),
              ...(data.companions?.map((line) => ({ id: line.name, label: seriesLabel(line.name), numeric: true,
                render: (row: (typeof rows)[number]) => line.values[rowIndex.get(`${row.sample_date}:${row.entity_id}`) ?? -1] ?? "—" })) ?? []),
              { id: "known", label: "因子可知时间（UTC）", render: (row) => row.feature_known_at?.replace("T", " ").replace(/(?:Z|\+00:00)$/, "") ?? "—" },
              { id: "status", label: "因子状态与样本排除", cellClassName: "min-w-40 whitespace-normal", render: (row) => <>
                {featureStatus(row)}
                {!row.dataset_eligible ? <div className="break-words text-muted-foreground">
                  整组样本排除{row.exclusion_reasons.length ? ` · ${row.exclusion_reasons.join("、")}` : ""}
                </div> : null}
              </> },
            ]} />
          </Card> : null}
        </CardContent>
      </Card>
      <dl className="grid min-w-0 gap-3 border-t pt-4 sm:grid-cols-2">
        <Fact label="锁定的数据集">{data.dataset_id}</Fact>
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
    kdj_k_9_3_3: "KDJ · K 值", kdj_d_9_3_3: "KDJ · D 值", kdj_j_9_3_3: "KDJ · J 值",
    operating_cash_yield: "经营现金流收益率",
    industry_size_neutral_value: "行业和规模中性价值",
  } as Record<string, string>)[name] ?? name;
}
