"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { type ReactNode, type Ref, useCallback, useEffect, useId, useMemo, useRef, useState } from "react";

import { WorkspaceBoardHeader, WorkspaceBoardHighlights, WorkspaceBoardNotice } from "@/components/layout/workspace-board-layout";
import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { SelectField } from "@/components/ui/select-field";
import { useSession } from "@/features/auth/session-context";
import { JsonDownloadButton } from "@/features/program-runs/json-download-button";
import { fetchFactorPreview } from "@/lib/api/factor-catalog";
import { ApiClientError } from "@/lib/api/core";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { factorObjectLabels } from "./factor-catalog-query";
import { FactorPublicationView } from "./factor-publication-view";
import { FactorReadError } from "./factor-read-error";
import { FactorHorizonComparison, FactorResearchEvaluation } from "./factor-research-evaluation";
import { FactorSavedEvaluations } from "./factor-saved-evaluations";
import { FactorValueDistribution, factorValueInBin, formatFactorValue, isFiniteFactorValue, useFactorValueDistribution } from "./factor-value-distribution";
import { FactorIcScope } from "./factor-ic-scope";
import { marketEnvironments } from "./factor-lifecycle-workspace";

const Plot = dynamic(() => import("./factor-value-plot").then((module) => module.FactorValuePlot), {
  ssr: false, loading: () => <LoadingState>正在绘制因子值</LoadingState>,
});
type Detail = OpenApiSchemas["FactorDetailRead"];
type Study = OpenApiSchemas["FactorResearchRead"];
type ObjectType = Detail["object_types"][number];
type Observation = OpenApiSchemas["FactorResearchRowRead"];
const emptyObservations: Observation[] = [];
type ValuesRequest = {
  token: string; owner: string; objectType: ObjectType | null; refreshReport: () => void;
};
type ReportHorizon = NonNullable<OpenApiSchemas["FactorPreviewSelectionCreate"]["horizon"]>;
const defaultReportHorizon: ReportHorizon = 20;
const reportHorizons: ReportHorizon[] = [1, 5, 20, 60];

const isTransient = (error: unknown) => error != null
  && (!(error instanceof ApiClientError) || (error.retryable && !error.isPermissionDenied));

export function FactorResearchWorkspace({ detail, visible, history, setHistory }: {
  detail: Detail;
  visible: boolean;
  history?: "published" | "archive";
  setHistory: (view?: "published" | "archive") => void;
}) {
  const { accessToken, user } = useSession();
  const definition = detail.factor.name;
  const objectTypes = detail.object_types ?? [];
  const [objectType, setObjectType] = useState<Detail["object_types"][number] | null>(null);
  const [reportHorizon, setReportHorizon] = useState<ReportHorizon>(defaultReportHorizon);
  const valuesDetails = useRef<HTMLDetailsElement>(null);
  const evaluation = useQuery({
    queryKey: ["factor-dynamic-evaluation", user?.id, definition, detail.factor.definition_hash, objectType],
    queryFn: ({ signal }) => fetchFactorPreview(accessToken!, definition, {
      view: "report",
      ...(objectType ? { object_type: objectType } : {}),
    }, signal),
    enabled: Boolean(visible && !history && accessToken && user && !detail.factor.availability_reason),
    staleTime: 30_000, retry: false,
    refetchOnWindowFocus: visible && !history, refetchOnReconnect: visible && !history,
    refetchInterval: (query) => {
      if (!visible || history) return false;
      if (query.state.error) return isTransient(query.state.error) ? 15_000 : false;
      if (query.state.data?.state === "pending") return 5_000;
      if (query.state.data?.expansion === "retry") return 60_000;
      if (query.state.data?.sample_profile === "sampled") return 10_000;
      return query.state.data?.sample_profile === "recent" ? 30_000 : 300_000;
    },
  });
  const study = evaluation.isError && !isTransient(evaluation.error) ? undefined : evaluation.data;
  const report = study?.evaluation;
  const periods = useMemo(() => report ? [report, ...(study?.horizon_views ?? [])] : [], [report, study?.horizon_views]);
  const hasResult = study?.state === "available" || Boolean(report);
  const selected = report?.horizon === reportHorizon ? report
    : study?.horizon_views?.find((view) => view.horizon === reportHorizon);
  const selectHorizon = useCallback((horizon: number) => setReportHorizon(
    reportHorizons.find((value) => value === horizon) ?? defaultReportHorizon,
  ), []);
  const horizonComparison = report?.horizon_comparison?.length ? <FactorHorizonComparison
    result={report} activeHorizon={reportHorizon} onSelect={selectHorizon} /> : null;
  const sampleGaps = evaluation.data?.sample_gaps ?? [];
  const needsStandardData = sampleGaps.length > 0 && sampleGaps.every((gap) => gap.missing_inputs.length > 0);
  const emptyTitle = evaluation.data?.state === "unsupported" ? "当前不支持动态评估"
    : needsStandardData ? "缺少评估所需的标准数据" : "暂无有效评估样本";
  const publishedComparison = <Button asChild size="sm" variant="outline" className="w-fit self-end">
    <Link href={`/quant/factors/correlations?definition=${encodeURIComponent(definition)}`}>查看已发布比较</Link>
  </Button>;
  if (!visible || !accessToken || !user) return null;
  return <ContentLayout layout="grid">
    <Card variant="flat" density="compact" className="overflow-hidden">
      {!history && study?.sample_profile === "sampled" ? <WorkspaceBoardNotice tone="info">
        {study.message || "当前评估仅覆盖代表性样本。"}
      </WorkspaceBoardNotice> : null}
      <CardContent className="flex flex-wrap items-end justify-between gap-3">
        {!history && !detail.factor.availability_reason && <FieldGroup layout="toolbar" className="w-auto max-sm:grid max-sm:w-full max-sm:grid-cols-2">
          {objectTypes.length > 1 ? <SelectField id="factor-evaluation-object" label="评估对象"
            className="sm:w-48" value={objectType ?? "auto"}
            options={[{ value: "auto", label: "自动选择" }, ...objectTypes.map((value) => ({
              value, label: factorObjectLabels[value],
            }))]}
            onChange={(value) => setObjectType(objectTypes.find((type) => type === value) ?? null)} /> : null}
          <SelectField id="factor-evaluation-horizon" label="报告预测周期"
            className={objectTypes.length > 1 ? "sm:w-36" : "max-sm:col-span-full sm:w-36"} value={String(reportHorizon)}
            options={reportHorizons.map((horizon) => ({ value: String(horizon), label: `${horizon} 日` }))}
            onChange={(value) => selectHorizon(Number(value))} />
          {study && hasResult && (study.rows.length > 0 || Boolean(study.value_rows_total)) ? <Button type="button" size="sm"
            variant="outline" className="h-auto min-h-9 w-fit max-w-full self-end whitespace-normal" onClick={() => {
              const details = valuesDetails.current;
              if (!details) return;
              details.open = true;
              details.querySelector("summary")?.focus();
            }}>打开因子值明细</Button> : null}
        </FieldGroup>}
        <div className="flex min-w-0 flex-wrap items-center gap-2" role="group" aria-label="报告来源">
          <Button variant={!history ? "secondary" : "outline"} size="sm" aria-pressed={!history}
            onClick={() => setHistory(undefined)}>当前评估</Button>
          <Button variant={history === "published" ? "secondary" : "outline"} size="sm" aria-pressed={history === "published"}
            onClick={() => setHistory("published")}>查看已发布历史报告</Button>
          <Button variant={history === "archive" ? "secondary" : "outline"} size="sm" aria-pressed={history === "archive"}
            onClick={() => setHistory("archive")}>查看历史评估归档</Button>
          {publishedComparison}
        </div>
      </CardContent>
    </Card>
    {!history && <section aria-label="评估详情" className="grid min-w-0 gap-3">
      {detail.factor.availability_reason
        ? <EmptyState title="当前不支持动态评估">{detail.factor.availability_reason}</EmptyState>
        : <>
          {evaluation.isError
            ? <FactorReadError error={evaluation.error} retry={() => void evaluation.refetch()} /> : null}
          {study && hasResult
            ? <StudySnapshot detail={detail} study={selected === report ? study : {
              ...study, evaluation: selected ?? null, evaluation_message: null,
            }} valuesRequest={{ token: accessToken, owner: user.id, objectType, refreshReport: evaluation.refetch }}
              periods={periods} onPeriod={selectHorizon} horizonComparison={horizonComparison} valuesRef={valuesDetails} dynamicEvaluation />
            : !evaluation.isError && (study?.state === "pending"
              ? <LoadingState>正在准备当前授权样本的评估结果</LoadingState>
              : !study ? <LoadingState>正在读取因子评估</LoadingState>
                : <EmptyState title={emptyTitle}>
                  {!needsStandardData ? <p>{study.message}</p> : null}
                  <StudySampleGaps study={study} />
                </EmptyState>)}
        </>}
    </section>}
    {history === "published" && <Card><CardContent>
      <FactorPublicationView key={definition} definition={definition} kind="study"
        label="已发布研究报告" emptyTitle="暂无已发布研究报告">
        {(report) => report.study ? <StudySnapshot study={report.study} detail={detail}
          download={<JsonDownloadButton label="下载研究报告" load={async () => ({
            filename: `${definition}-${report.id.slice(-12)}.json`, payload: report,
          })} />} /> : null}
      </FactorPublicationView>
    </CardContent></Card>}
    {history === "archive" && <FactorSavedEvaluations token={accessToken} owner={user.id}
      factor={definition} candidateHorizons={detail.metadata.candidate_horizons} />}
  </ContentLayout>;
}

function StudySnapshot({ study, detail, periods, onPeriod, dynamicEvaluation, download, valuesRequest, horizonComparison, valuesRef }: {
  study: Study; detail: Detail; dynamicEvaluation?: boolean; download?: React.ReactNode; valuesRequest?: ValuesRequest;
  horizonComparison?: ReactNode;
  periods?: Study["horizon_views"];
  onPeriod?: (period: number) => void;
  valuesRef?: Ref<HTMLDetailsElement>;
}) {
  const scope = study.scope;
  const size = scope?.group_codes?.length || scope?.symbols?.length;
  const poolLabel = scope && [
    factorObjectLabels[scope.object_type],
    study.sample_profile === "sampled" ? "代表性样本" : scope.market_wide ? "全市场" : null,
    size ? `入池 ${size.toLocaleString("zh-CN")} 项` : null,
  ].filter(Boolean).join(" · ");
  const unit = detail.fields.find((field) => field.name === detail.output_column)?.unit ?? null;
  const refreshed = study.evaluated_at ? new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai", dateStyle: "medium", timeStyle: "short", hour12: false,
  }).format(new Date(study.evaluated_at)) : null;
  return <ContentLayout layout="grid" spacing="compact">
    {study.definition_hash && study.definition_hash !== detail.factor.definition_hash
      ? <p className="text-sm text-muted-foreground">此报告使用历史因子定义。</p> : null}
    {study.evaluation ? <FactorResearchEvaluation result={study.evaluation} title={dynamicEvaluation ? "动态评估" : undefined}
      periods={periods} onPeriod={onPeriod} poolLabel={poolLabel ?? undefined}
      scopeView={<FactorIcScope study={study} />}
      scope={scope ? factorObjectLabels[scope.object_type] : undefined}
      scopeDetail={scope ? [
        study.closed_through ? `行情截至 ${study.closed_through} 收盘` : null,
        scope.market_wide ? "按历史交易日确定全市场样本" : null,
        refreshed ? `${refreshed} 更新` : null,
        scope.market_environment && scope.market_environment !== "all" ? marketEnvironments[scope.market_environment] : null,
        scope.direction === -1 ? "反向" : "正向"].filter(Boolean).join(" · ") : undefined}
      candidateHorizons={dynamicEvaluation ? [] : detail.metadata.candidate_horizons}
      showComparisons={!dynamicEvaluation} actions={download} feasibility={study.feasibility} horizonComparison={horizonComparison} />
      : dynamicEvaluation ? <EmptyState title="暂无可评估的远期收益">当前授权范围的因子值可在下方查看。</EmptyState> : null}
    {!study.evaluation ? horizonComparison : null}
    {study.evaluation_message ? <p className="text-sm text-muted-foreground">{study.evaluation_message}</p> : null}
    {dynamicEvaluation ? <StudySampleGaps study={study} /> : null}
    {study.rows.length || (valuesRequest && study.value_rows_total)
      ? <ValueDetails study={study} unit={unit} definition={detail.factor.name} request={valuesRequest} detailsRef={valuesRef} /> : null}
  </ContentLayout>;
}

function StudySampleGaps({ study }: { study: OpenApiSchemas["FactorResearchRead"] }) {
  const gaps = study.sample_gaps ?? [];
  if (!gaps.length) return null;
  return <ul className="grid gap-1 text-sm text-muted-foreground">
    {gaps.map(({ object_type, missing_inputs, message }) => <li key={object_type}>
      {factorObjectLabels[object_type]} · {missing_inputs.length
        ? `缺少标准数据 ${missing_inputs.join("、")}`
        : message || "当前授权区间内缺少有效对象或历史观测"}
      {missing_inputs.length > 0 && message ? <p>{message}</p> : null}
    </li>)}
  </ul>;
}

function ValueDetails({ study, unit, definition, request, detailsRef }: {
  study: Study; unit: string | null; definition: string; request?: ValuesRequest; detailsRef?: Ref<HTMLDetailsElement>;
}) {
  const [open, setOpen] = useState(false);
  const values = useQuery({
    queryKey: ["factor-preview-values", request?.owner, definition, request?.objectType,
      study.definition_hash, study.evaluated_at, study.sample_profile],
    queryFn: ({ signal }) => fetchFactorPreview(request!.token, definition, {
      view: "values",
      ...(request?.objectType ? { object_type: request.objectType } : {}),
    }, signal),
    enabled: open && Boolean(request) && !study.rows.length,
    staleTime: Infinity,
    retry: false,
  });
  const refresh = request?.refreshReport;
  const replaced = Boolean(study.evaluated_at && values.data && (
    values.data.evaluated_at !== study.evaluated_at || values.data.sample_profile !== study.sample_profile
  ));
  useEffect(() => {
    if (replaced) refresh?.();
  }, [replaced, refresh]);
  const rows = study.rows.length ? study.rows : values.data?.rows ?? [];
  const total = study.value_rows_total;
  return <details className="min-w-0 rounded-lg border bg-card p-3" ref={detailsRef} onToggle={(event) => setOpen(event.currentTarget.open)}>
    <summary className={buttonVariants({ variant: "outline", size: "sm", className: "cursor-pointer" })}>查看因子值曲线与明细</summary>
    {open ? <Card variant="flat" className="mt-3 min-w-0">
      <CardContent>
        {values.isError ? <FactorReadError error={values.error} retry={() => void values.refetch()} />
          : values.isFetching || replaced ? <LoadingState>正在读取当前报告的因子值</LoadingState>
            : rows.length ? <>
              {total && total > rows.length ? <p className="mb-3 text-sm text-muted-foreground">
                已加载 {rows.length.toLocaleString("zh-CN")} 条因子观测，报告共 {total.toLocaleString("zh-CN")} 条。下方统计使用已加载观测。
              </p> : null}
              <ValueObservations rows={rows} unit={unit} />
            </> : <EmptyState title="暂无可显示的因子值" />}
      </CardContent>
    </Card> : null}
  </details>;
}

function ValueObservations({ rows, unit }: { rows: Observation[]; unit: string | null }) {
  const stockLabel = useStockLabel();
  const [mode, setMode] = useState<"time" | "distribution">("time");
  const [symbol, setSymbol] = useState("");
  const [search, setSearch] = useState("");
  const [missingOnly, setMissingOnly] = useState(false);
  const [bin, setBin] = useState<string | null>(null);
  const details = useRef<HTMLHeadingElement>(null);
  const id = useId();
  const bySymbol = useMemo(() => {
    const index = new Map<string, typeof rows>();
    for (const row of rows) {
      const matches = index.get(row.entity_id);
      if (matches) matches.push(row);
      else index.set(row.entity_id, [row]);
    }
    return index;
  }, [rows]);
  const symbols = useMemo(() => [...bySymbol.keys()].sort(), [bySymbol]);
  const first = symbols.find((key) => bySymbol.get(key)?.some((row) => isFiniteFactorValue(row.value))) ?? symbols[0];
  const selected = bySymbol.has(symbol) ? symbol : mode === "distribution" ? "all" : first;
  const matching = symbols.filter((key) => stockLabel(key).toLowerCase().includes(search.trim().toLowerCase()));
  const choices = [...new Set([...(selected && selected !== "all" ? [selected] : []), ...matching.slice(0, 40)])];
  const scopedRows = selected === "all" ? rows : bySymbol.get(selected) ?? emptyObservations;
  const visibleRows = useMemo(() => missingOnly ? scopedRows.filter(({ value }) => !isFiniteFactorValue(value)) : scopedRows,
    [missingOnly, scopedRows]);
  const distribution = useFactorValueDistribution(visibleRows, mode === "distribution");
  const selectedBin = distribution?.bins.find((entry) => entry.id === bin && entry.count > 0);
  const detailRows = useMemo(() => selectedBin ? visibleRows.filter(({ value }) => factorValueInBin(value, selectedBin)) : visibleRows,
    [selectedBin, visibleRows]);
  const stats = useMemo(() => {
    let start = "", end = "", minimum = Infinity, maximum = -Infinity, valid = 0;
    for (const row of scopedRows) {
      if (!start || row.sample_date < start) start = row.sample_date;
      if (row.sample_date > end) end = row.sample_date;
      if (!isFiniteFactorValue(row.value)) continue;
      valid += 1;
      minimum = Math.min(minimum, row.value);
      maximum = Math.max(maximum, row.value);
    }
    return { start, end, valid, minimum, maximum };
  }, [scopedRows]);
  return <ContentLayout layout="grid">
    <FieldGroup layout="toolbar">
      <SelectField className="sm:w-36" label="数值图表" value={mode}
        options={{ time: "时间序列", distribution: "样本分布" }}
        onChange={(value) => { setMode(value === "distribution" ? "distribution" : "time"); setBin(null); }} />
      {symbols.length > 40 ? <Field className="sm:w-44">
        <FieldLabel htmlFor={id}>查找样本对象</FieldLabel>
        <Input type="search" id={id} value={search} onChange={(event) => setSearch(event.target.value)} placeholder="输入名称或代码" />
      </Field> : null}
      {symbols.length > 1 ? <SelectField className="sm:w-40" label="样本对象" value={selected ?? ""}
        description={search && !matching.length ? "已加载明细中没有匹配对象。" : undefined}
        options={[
          ...(mode === "distribution" ? [{ value: "all", label: "全部已加载对象" }] : []),
          ...choices.map((value) => ({ value, label: stockLabel(value) })),
        ]} onChange={(value) => { setSymbol(value); setBin(null); }} /> : null}
      {missingOnly || scopedRows.length > stats.valid ? <Field orientation="horizontal" className="gap-2 self-end py-2">
        <Checkbox id={`${id}-missing`} checked={missingOnly} onCheckedChange={(value) => { setMissingOnly(value === true); setBin(null); }} />
        <FieldLabel htmlFor={`${id}-missing`}>仅看无可用值</FieldLabel>
      </Field> : null}
    </FieldGroup>
    <Card variant="inset" density="flush" className="overflow-hidden">
      <WorkspaceBoardHeader title={mode === "time" ? "因子值走势" : "因子值分布"} headingLevel={3}
        description={stats.start ? `${stats.start} 至 ${stats.end} · 当前明细范围${unit ? ` · ${unit}` : ""}` : undefined} />
      {mode === "time" && !missingOnly ? <WorkspaceBoardHighlights className="sm:grid-cols-3" items={[
        { label: "有效观测", value: stats.valid.toLocaleString("zh-CN"), detail: `共 ${scopedRows.length.toLocaleString("zh-CN")} 条` },
        { label: "最小值", value: formatFactorValue(stats.minimum) },
        { label: "最大值", value: formatFactorValue(stats.maximum) },
      ]} /> : null}
      <CardContent className="px-3 py-3">
        {distribution ? <FactorValueDistribution distribution={distribution} selected={selectedBin} onSelect={setBin}
          onInspect={() => details.current?.focus()} />
          : mode === "time" && stats.valid > 0 && !missingOnly
            ? <Plot rows={visibleRows} mode="time" unit={unit} range={{ start: stats.start, end: stats.end }} />
            : <EmptyState title={missingOnly ? "正在查看无可用值的观测" : "当前明细暂无有效因子值"}>
              {missingOnly ? "可在下方按日期和对象核对观测。" : undefined}
            </EmptyState>}
      </CardContent>
    </Card>
    <Card variant="flat" density="flush" className="min-w-0 overflow-hidden">
      <WorkspaceBoardHeader title="因子值明细" headingLevel={3} headingRef={details} />
      <WorkspaceBoardTable label="因子计算结果" rows={detailRows} pageSize={20} showPagination={detailRows.length > 20}
        resetKey={`${selected}:${missingOnly}:${selectedBin?.id ?? "all"}`}
        rowKey={(row) => `${row.sample_date}:${row.entity_id}`}
        columns={[
          { id: "date", label: "日期", render: (row) => row.sample_date },
          { id: "object", label: "对象", render: (row) => stockLabel(row.entity_id) },
          { id: "value", label: "因子值", numeric: true, render: (row) => isFiniteFactorValue(row.value) ? row.value : "—" },
        ]} />
    </Card>
  </ContentLayout>;
}
