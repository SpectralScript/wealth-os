"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { ActionLink } from "@/components/layout/action-link";
import { InlineGroup } from "@/components/layout/inline-group";
import { ContentLayout } from "@/components/ui/content-layout";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";

import { WorkspaceBoardHeader, WorkspaceBoardHighlights } from "@/components/layout/workspace-board-layout";
import { TextareaField } from "@/components/ui/input-field";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableColumns, TableHead, TableRow } from "@/components/ui/table";
import { saveComparisonView, type ComparisonSave, type FactorComparison } from "@/lib/api/factor-comparisons";

import { comparisonRows, loadComparisonExport } from "./factor-export";
import { JsonDownloadButton } from "@/features/program-runs/json-download-button";
import { formatGroupReturn } from "./factor-group-format";

type Filters = Omit<ComparisonSave, "left_manifest_hash" | "right_manifest_hash">;
type MetricKey = keyof NonNullable<FactorComparison["left_metrics"]>;

export const comparisonJudgments = {
  watch: "继续观察",
  shortlist_left: "左侧列入候选",
  shortlist_right: "右侧列入候选",
  defer: "暂缓筛选",
} satisfies Record<Filters["judgment"], string>;

const metricGroups = { all: "全部指标", predictive: "预测有效性", returns: "分组毛收益" };
const keyMetrics = new Set<MetricKey>(["rank_ic", "rank_icir", "long_short_return"]);
const signed = new Intl.NumberFormat("zh-CN", { signDisplay: "exceptZero", maximumFractionDigits: 4 });

export function FactorComparisonResult({ token, owner, result, refreshing }: {
  token: string; owner: string; result: FactorComparison; refreshing: boolean;
}) {
  const { left, right, differences } = result;
  const pair = `${left.manifest_hash}:${right.manifest_hash}:${result.saved_view?.updated_at ?? ""}`;
  return (
    <Card>
      <WorkspaceBoardHeader title="固定结果比较" />
      <CardContent layout="stack">
        <ContentLayout layout="pair">
          <RunIdentity label="左侧" run={left} />
          <RunIdentity label="右侧" run={right} />
        </ContentLayout>
        {differences.length ? (
          <Alert>
            <AlertTitle>当前两条评估不可比</AlertTitle>
            <AlertDescription>
              <p>以下口径或覆盖有差异。请另选两条同口径评估。</p>
              <ul className="list-disc pl-5">{differences.map((difference) => <li key={difference}>{difference}</li>)}</ul>
            </AlertDescription>
          </Alert>
        ) : (
          <>
            {result.saved_view_stale ? (
              <Alert><AlertTitle>此筛选视图引用的结果文件已变更</AlertTitle><AlertDescription>核对本次结果后可保存新的筛选视图。</AlertDescription></Alert>
            ) : null}
            <ComparisonForm key={pair} token={token} owner={owner} result={result} refreshing={refreshing} />
          </>
        )}
      </CardContent>
    </Card>
  );
}

function RunIdentity({ label, run }: { label: string; run: FactorComparison["left"] }) {
  const stockLabel = useStockLabel();
  return (
    <Card variant="inset" density="compact">
      <CardHeader><CardTitle className="break-all">{label} · {run.factor}</CardTitle></CardHeader>
      <CardContent className="grid min-w-0 gap-1.5 text-sm">
      <p className="break-words text-muted-foreground">{run.start} 至 {run.end}（不含） · {run.horizon} 个交易日</p>
      <p className="break-words text-muted-foreground">{run.symbols.map((code) => stockLabel(code)).join("、")} · {run.direction === 1 ? "正向" : "反向"} · {run.groups} 组</p>
      <ActionLink href={`/tasks/runs?operation=factor.evaluate&status=SUCCEEDED&runId=${run.run_id}#run-detail`}>
        查看{label}原运行 · {run.run_id.slice(0, 8)}
      </ActionLink>
      </CardContent>
    </Card>
  );
}

function ComparisonForm({ token, owner, result, refreshing }: {
  token: string; owner: string; result: FactorComparison; refreshing: boolean;
}) {
  const id = useId();
  const { left, right, saved_view: saved, left_metrics: leftMetrics, right_metrics: rightMetrics } = result;
  const [filters, setFilters] = useState<Filters>(() => ({
    metric_group: saved?.metric_group ?? "all",
    available_only: saved?.available_only ?? false,
    judgment: saved?.judgment ?? "watch",
    note: saved?.note ?? "",
  }));
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: (body: ComparisonSave) => saveComparisonView(token, left.run_id, right.run_id, body),
    onSuccess: () => client.invalidateQueries({ queryKey: ["factor-comparison-views", owner] }),
  });
  if (!leftMetrics || !rightMetrics) return null;
  const rows = comparisonRows(result, filters);
  const highlights = rows.filter(({ key }) => keyMetrics.has(key));

  function setFilter<K extends keyof Filters>(field: K, value: Filters[K]) {
    save.reset();
    setFilters((current) => ({ ...current, [field]: value }));
  }

  return (
    <form className="flex min-w-0 flex-col gap-4 border-t pt-4" onSubmit={(event) => {
      event.preventDefault();
      if (!save.isPending && !refreshing) save.mutate({ ...filters, note: filters.note.trim(), left_manifest_hash: left.manifest_hash, right_manifest_hash: right.manifest_hash });
    }}>
      <p className="text-sm text-muted-foreground">已核对固定样本口径。差值按右侧减左侧计算，分组毛收益未计入费用与滑点。</p>
      <FieldGroup className="grid items-end gap-4 sm:grid-cols-2">
        <Field>
          <FieldLabel htmlFor={`${id}-metrics`}>指标筛选</FieldLabel>
          <Select value={filters.metric_group} disabled={save.isPending} onValueChange={(value) => setFilter("metric_group", value as Filters["metric_group"])}>
            <SelectTrigger id={`${id}-metrics`}><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>
              {Object.entries(metricGroups).map(([value, label]) => <SelectItem key={value} value={value}>{label}</SelectItem>)}
            </SelectGroup></SelectContent>
          </Select>
        </Field>
        <Field orientation="horizontal" className="sm:pb-2">
          <Checkbox id={`${id}-available`} checked={filters.available_only} disabled={save.isPending} onCheckedChange={(value) => setFilter("available_only", value === true)} />
          <FieldLabel htmlFor={`${id}-available`}>仅显示两侧均有值的指标</FieldLabel>
        </Field>
      </FieldGroup>
      {highlights.length ? <Card variant="flat" density="flush" className="overflow-hidden">
        <WorkspaceBoardHighlights className="sm:grid-cols-3" items={highlights.map(({ key, label, unit, left, right }) => ({
          label, value: difference(left, right, unit),
          detail: `左侧 ${metricValue(key, left)} · 右侧 ${metricValue(key, right)}`,
        }))} />
      </Card> : null}
      {rows.length ? (
        <Table aria-label="可比因子指标" scrollLabel="横向滚动查看全部比较指标">
          <TableColumns columns={["指标", { label: "左侧", numeric: true }, { label: "右侧", numeric: true }, { label: "差值", numeric: true }]} />
          <TableBody>{rows.map(({ key, label, unit, left: leftValue, right: rightValue }) => (
            <TableRow key={key}>
              <TableHead scope="row" className="whitespace-normal">{label}</TableHead>
              <TableCell numeric>{metricValue(key, leftValue)}</TableCell>
              <TableCell numeric>{metricValue(key, rightValue)}</TableCell>
              <TableCell numeric className="font-medium">{difference(leftValue, rightValue, unit)}</TableCell>
            </TableRow>
          ))}</TableBody>
        </Table>
      ) : <EmptyState title="没有匹配的指标">可调整指标筛选查看原结果。</EmptyState>}
      <FieldGroup className="grid gap-4 sm:grid-cols-[minmax(0,12rem)_minmax(0,1fr)]">
        <Field>
          <FieldLabel htmlFor={`${id}-judgment`}>研究判断</FieldLabel>
          <Select value={filters.judgment} disabled={save.isPending} onValueChange={(value) => setFilter("judgment", value as Filters["judgment"])}>
            <SelectTrigger id={`${id}-judgment`}><SelectValue /></SelectTrigger>
            <SelectContent><SelectGroup>
              {Object.entries(comparisonJudgments).map(([value, label]) => <SelectItem key={value} value={value}>{label}</SelectItem>)}
            </SelectGroup></SelectContent>
          </Select>
        </Field>
        <TextareaField label="筛选依据（可选）" id={`${id}-note`} value={filters.note} maxLength={1000} disabled={save.isPending} onChange={(event) => setFilter("note", event.target.value)} />
      </FieldGroup>
      <InlineGroup spacing="default">
        <Button type="submit" disabled={save.isPending || refreshing}>{save.isPending ? "正在保存…" : "保存筛选视图"}</Button>
        {save.isSuccess || saved ? <p role="status" className="text-sm text-muted-foreground">{save.isSuccess ? "筛选视图和判断已保存。" : "已载入上次保存的筛选视图。"}</p> : null}
      </InlineGroup>
      {save.isError ? <ApiErrorAlert error={save.error} /> : null}
      <JsonDownloadButton
        key={`${filters.metric_group}:${filters.available_only}`}
        disabled={!rows.length || refreshing}
        label="下载筛选结果 JSON"
        load={() => loadComparisonExport(token, result, filters)}
      />
    </form>
  );
}

function metricValue(key: MetricKey, value: number | null) {
  if (key === "long_short_return") return formatGroupReturn(value);
  return value == null ? "—" : String(value === 0 ? 0 : value);
}

function difference(left: number | null, right: number | null, unit: ReturnType<typeof comparisonRows>[number]["unit"]) {
  if (left == null || right == null) return "—";
  const delta = right - left;
  return unit === "return_fraction" ? `${signed.format(delta * 100)} 个百分点` : signed.format(delta);
}
