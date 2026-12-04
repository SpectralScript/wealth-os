"use client";

import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useState } from "react";

import { WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { useSession } from "@/features/auth/session-context";
import { JsonDownloadButton } from "@/features/program-runs/json-download-button";
import { fetchFactorPreview } from "@/lib/api/factor-catalog";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { factorObjectLabels } from "./factor-catalog-query";
import { FactorPublicationView } from "./factor-publication-view";
import { FactorReadError } from "./factor-read-error";
import { FactorHorizonComparison, FactorResearchEvaluation } from "./factor-research-evaluation";
import { FactorSavedEvaluations } from "./factor-saved-evaluations";
import { marketEnvironments } from "./factor-lifecycle-workspace";

const Plot = dynamic(() => import("./factor-value-plot").then((module) => module.FactorValuePlot), {
  ssr: false, loading: () => <LoadingState>正在绘制因子值</LoadingState>,
});
const display = (value: number | null | undefined) => value == null ? "—"
  : new Intl.NumberFormat("zh-CN", { maximumSignificantDigits: 6 }).format(value);
type Detail = OpenApiSchemas["FactorDetailRead"];
type ReportHorizon = NonNullable<OpenApiSchemas["FactorPreviewSelectionCreate"]["horizon"]>;
const defaultReportHorizon: ReportHorizon = 20;
const reportHorizons: ReportHorizon[] = [1, 5, 20, 60];

export function FactorResearchWorkspace({ detail, visible }: { detail: Detail; visible: boolean }) {
  const { accessToken, user } = useSession();
  const definition = detail.factor.name;
  const objectTypes = detail.object_types ?? [];
  const [objectType, setObjectType] = useState<Detail["object_types"][number] | null>(null);
  const [reportHorizon, setReportHorizon] = useState<ReportHorizon>(defaultReportHorizon);
  const [publishedOpen, setPublishedOpen] = useState(false);
  const [archiveOpen, setArchiveOpen] = useState(false);
  const evaluation = useQuery({
    queryKey: ["factor-dynamic-evaluation", user?.id, definition, detail.factor.definition_hash, objectType],
    queryFn: () => fetchFactorPreview(accessToken!, definition, {
      ...(objectType ? { object_type: objectType } : {}),
    }),
    enabled: Boolean(visible && accessToken && user && !detail.factor.availability_reason),
    staleTime: 30_000, retry: false,
    refetchOnWindowFocus: visible, refetchOnReconnect: visible,
    refetchInterval: (query) => {
      if (!visible) return false;
      if (query.state.data?.state === "pending") return 5_000;
      if (query.state.data?.sample_profile === "sampled") return 10_000;
      return query.state.data?.sample_profile === "recent" ? 30_000 : 300_000;
    },
  });
  const study = evaluation.data;
  const report = study?.evaluation;
  const selected = report?.horizon === reportHorizon ? report
    : study?.horizon_views?.find((view) => view.horizon === reportHorizon);
  const sampleGaps = evaluation.data?.sample_gaps ?? [];
  const needsStandardData = sampleGaps.length > 0 && sampleGaps.every((gap) => gap.missing_inputs.length > 0);
  const emptyTitle = evaluation.data?.state === "unsupported" ? "当前不支持动态评估"
    : needsStandardData ? "缺少评估所需的标准数据" : "暂无有效评估样本";
  if (!visible || !accessToken || !user) return null;
  return <div className="grid min-w-0 gap-4">
    {!detail.factor.availability_reason ? <FieldGroup layout="toolbar">
      {objectTypes.length > 1 ? <SelectField id="factor-evaluation-object" label="评估对象"
        className="sm:w-48" value={objectType ?? "auto"}
        options={[{ value: "auto", label: "自动选择" }, ...objectTypes.map((value) => ({
          value, label: factorObjectLabels[value],
        }))]}
        onChange={(value) => setObjectType(objectTypes.find((type) => type === value) ?? null)} /> : null}
      <SelectField id="factor-evaluation-horizon" label="报告预测周期"
        className="sm:w-36" value={String(reportHorizon)}
        options={reportHorizons.map((horizon) => ({ value: String(horizon), label: `${horizon} 日` }))}
        onChange={(value) => setReportHorizon(reportHorizons.find((horizon) => String(horizon) === value) ?? defaultReportHorizon)} />
    </FieldGroup> : null}
    {study?.sample_profile === "sampled" ? <p role="status" className="text-sm text-muted-foreground">
      {study.message || "当前显示代表性样本。全市场评估完成后会自动更新。"}
    </p> : null}
    {report?.horizon_comparison?.length ? <FactorHorizonComparison result={report} /> : null}
    <section aria-labelledby="factor-evaluation-details" className="grid min-w-0 gap-3">
      <h2 id="factor-evaluation-details" className="text-base font-semibold">评估详情</h2>
      {detail.factor.availability_reason ? <EmptyState title="当前不支持动态评估">{detail.factor.availability_reason}</EmptyState>
        : evaluation.isError ? <FactorReadError error={evaluation.error} retry={() => void evaluation.refetch()} />
          : !study || study.state === "pending"
            ? <LoadingState>Wealth Quant 正在评估当前授权样本</LoadingState>
            : study.state === "available" || report
              ? <StudySnapshot detail={detail} study={selected === report ? study : {
                ...study, evaluation: selected ?? null, evaluation_message: null,
              }} dynamicEvaluation />
              : <EmptyState title={emptyTitle}>
                {!needsStandardData ? <p>{study.message}</p> : null}
                <StudySampleGaps study={study} />
              </EmptyState>}
    </section>
    <Button asChild size="sm" variant="outline" className="w-fit">
      <Link href={`/quant/factors/correlations?definition=${encodeURIComponent(definition)}`}>查看已发布比较</Link>
    </Button>
    <details onToggle={(event) => setPublishedOpen(event.currentTarget.open)}>
      <summary className="cursor-pointer text-sm font-medium">查看已发布历史报告</summary>
      {publishedOpen ? <div className="mt-3"><FactorPublicationView key={definition} definition={definition} kind="study"
        label="已发布研究报告" emptyTitle="暂无已发布研究报告">
        {(report) => report.study ? <StudySnapshot study={report.study} detail={detail}
          download={<JsonDownloadButton label="下载研究报告" load={async () => ({
            filename: `${definition}-${report.id.slice(-12)}.json`, payload: report,
          })} />} /> : null}
      </FactorPublicationView></div> : null}
    </details>
    <details onToggle={(event) => setArchiveOpen(event.currentTarget.open)}>
      <summary className="cursor-pointer text-sm font-medium">查看历史评估归档</summary>
      {archiveOpen ? <div className="mt-3"><FactorSavedEvaluations token={accessToken} owner={user.id}
        factor={definition} candidateHorizons={detail.metadata.candidate_horizons} /></div> : null}
    </details>
  </div>;
}

function StudySnapshot({ study, detail, dynamicEvaluation, download }: {
  study: OpenApiSchemas["FactorResearchRead"]; detail: Detail; dynamicEvaluation?: boolean; download?: React.ReactNode;
}) {
  const scope = study.scope;
  const unit = detail.fields.find((field) => field.name === detail.output_column)?.unit ?? null;
  const refreshed = study.evaluated_at ? new Intl.DateTimeFormat("zh-CN", {
    timeZone: "Asia/Shanghai", dateStyle: "medium", timeStyle: "short", hour12: false,
  }).format(new Date(study.evaluated_at)) : null;
  return <div className="grid gap-3">
    {study.definition_hash && study.definition_hash !== detail.factor.definition_hash
      ? <p className="text-sm text-muted-foreground">此报告使用历史因子定义。</p> : null}
    {study.evaluation ? <FactorResearchEvaluation result={study.evaluation} title={dynamicEvaluation ? "动态评估" : undefined}
      scope={scope ? [factorObjectLabels[scope.object_type], `${scope.start} 至 ${scope.end}（不含）`,
        study.sample_profile === "sampled" ? "代表性样本"
          : study.sample_profile === "recent" ? "近期样本" : null,
        study.closed_through ? `行情截至 ${study.closed_through} 收盘` : null,
        scope.market_wide ? "按历史交易日确定全市场样本" : null,
        study.evaluation.charts?.latest_pair_date ? `最近成熟样本 ${study.evaluation.charts.latest_pair_date}` : null,
        refreshed ? `${refreshed} 更新` : null,
        scope.market_environment && scope.market_environment !== "all" ? marketEnvironments[scope.market_environment] : null,
        scope.direction === -1 ? "反向" : "正向"].filter(Boolean).join(" · ") : undefined}
      candidateHorizons={dynamicEvaluation ? [] : detail.metadata.candidate_horizons}
      showComparisons={!dynamicEvaluation} actions={download} feasibility={study.feasibility} />
      : dynamicEvaluation ? <EmptyState title="暂无可评估的远期收益">当前授权范围的因子值可在下方查看。</EmptyState> : null}
    {study.evaluation_message ? <p className="text-sm text-muted-foreground">{study.evaluation_message}</p> : null}
    {dynamicEvaluation ? <StudySampleGaps study={study} /> : null}
    {study.rows.length ? <ValueDetails rows={study.rows} unit={unit} total={study.value_rows_total} /> : null}
  </div>;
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

function ValueDetails({ rows, total, unit }: {
  rows: OpenApiSchemas["FactorResearchRowRead"][]; total?: number | null; unit: string | null;
}) {
  const [open, setOpen] = useState(false);
  return <details onToggle={(event) => setOpen(event.currentTarget.open)}>
    <summary className="cursor-pointer text-sm font-medium">查看因子值曲线与明细</summary>
    {open ? <Card variant="flat" className="mt-3 min-w-0">
      <CardContent>
        {total && total > rows.length ? <p className="mb-2 text-sm text-muted-foreground">
          展示前 {rows.length} 条因子观测，共 {total} 条。
        </p> : null}
        <ValueObservations rows={rows} unit={unit} />
      </CardContent>
    </Card> : null}
  </details>;
}

function ValueObservations({ rows, unit }: { rows: OpenApiSchemas["FactorResearchRowRead"][]; unit: string | null }) {
  const [mode, setMode] = useState<"time" | "distribution">("time");
  const dates = rows.map(({ sample_date }) => sample_date).sort();
  return <div className="grid gap-3">
    <SelectField className="max-w-48" label="数值图表" value={mode}
      options={{ time: "时间序列", distribution: "样本分布" }} onChange={(value) => setMode(value as typeof mode)} />
    {dates.length ? <Plot rows={rows} mode={mode} unit={unit} range={{ start: dates[0], end: dates[dates.length - 1] }} /> : null}
    <WorkspaceBoardTable label="因子计算结果" rows={rows} pageSize={20}
      rowKey={(row) => `${row.sample_date}:${row.entity_id}`}
      columns={[
        { id: "date", label: "日期", render: (row) => row.sample_date },
        { id: "object", label: "对象", render: (row) => row.entity_id },
        { id: "value", label: "因子值", numeric: true, render: (row) => display(row.value) },
      ]} />
  </div>;
}
