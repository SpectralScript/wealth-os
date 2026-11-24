"use client";

import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import { useMemo, useState } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Fact } from "@/features/program-runs/run-presenters";
import { DataPlatformClient } from "@/lib/api/data-platform";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { FactorReadError } from "./factor-read-error";
import type { FactorPlotMode } from "./factor-value-plot";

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
  return <FactorObservations data={query.data} />;
}

function FactorObservations({ data }: { data: OpenApiSchemas["FactorValuesRead"] }) {
  const [date, setDate] = useState("all");
  const [symbol, setSymbol] = useState("all");
  const [mode, setMode] = useState<FactorPlotMode>("distribution");
  const [missingOnly, setMissingOnly] = useState(false);
  const [page, setPage] = useState(0);
  const dates = [...new Set(data.rows.map((row) => row.sample_date))];
  const rows = useMemo(() => data.rows.filter((row) =>
    (date === "all" || row.sample_date === date) &&
    (symbol === "all" || row.entity_id === symbol) &&
    (!missingOnly || row.value == null)
  ), [data.rows, date, symbol, missingOnly]);
  const available = rows.filter((row) => row.value != null).length;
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
              每个点对应一条有值观测。当前切片有 {rows.length} 行，其中 {available} 行有值。点可能重叠，明细可逐行核对。
            </p>
          </figcaption>
          {available ? <Plot rows={rows} mode={mode} unit={data.unit} /> : (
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
                <TableHead>因子可知时间（UTC）</TableHead><TableHead>因子状态与样本排除</TableHead>
              </TableRow></TableHeader>
              <TableBody>
                {rows.slice(currentPage * PAGE_SIZE, (currentPage + 1) * PAGE_SIZE).map((row) => (
                  <TableRow key={`${row.sample_date}:${row.entity_id}`}>
                    <TableCell>{row.sample_date}</TableCell>
                    <TableCell>{row.entity_id}</TableCell>
                    <TableCell className="tabular-nums">{row.value ?? "—"}</TableCell>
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
