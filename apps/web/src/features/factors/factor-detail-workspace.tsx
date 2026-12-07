"use client";

import { useQuery } from "@tanstack/react-query";
import { useRef, useState } from "react";

import { WorkspaceBoardHeader, WorkspaceBoardHighlights, WorkspaceBoardNotice } from "@/components/layout/workspace-board-layout";
import { type WorkspaceBoardColumn, WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import {
  WorkspaceDetailBody, WorkspaceDetailDescription, WorkspaceDetailDialogContent, WorkspaceDetailHeader,
  WorkspaceDetailIdentity, WorkspaceDetailTabs, WorkspaceDetailTitle,
} from "@/components/layout/workspace-detail-layout";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Dialog } from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Fact, FactGrid } from "@/components/ui/fact-grid";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { SelectField } from "@/components/ui/select-field";
import { TabsContent } from "@/components/ui/tabs";
import { useSession } from "@/features/auth/session-context";
import { ApiClientError } from "@/lib/api/core";
import { fetchFactorDetail } from "@/lib/api/factor-catalog";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { type FactorParameters, factorObjectLabels } from "./factor-catalog-query";
import { FactorObjectTags, FactorStatus, FactorUsageTags, factorCategoryLabel, factorCoverageLabel, factorPresentationStatus } from "./factor-presentation";
import { FactorReadError } from "./factor-read-error";
import { FactorEvaluationDimensions } from "./factor-evaluation-dimensions";
import { FactorLifecycleWorkspace } from "./factor-lifecycle-workspace";
import { FactorResearchWorkspace } from "./factor-research-workspace";

type Entry = OpenApiSchemas["FactorCatalogEntryRead"];
type Detail = OpenApiSchemas["FactorDetailRead"];
type Metadata = Detail["metadata"];
const roles: Record<Metadata["roles"][number], string> = {
  alpha_candidate: "Alpha 候选", risk_exposure: "风险暴露", control: "样本控制",
  environment: "环境特征", trend_indicator: "趋势指标",
};
const directions: Record<Metadata["expected_direction"], string> = {
  positive: "正向", negative: "负向", conditional: "条件性", non_monotonic: "非单调", unknown: "待研究",
};
const missingPolicies: Record<Metadata["input_missing_policies"][number], string> = {
  error: "报错", drop_output: "舍弃该观测", propagate: "保留缺失", constant: "使用定义中的常数",
};
const availabilityRules: Record<string, string> = {
  all_input_known_at_lte_reference_time: "使用决策时点前已可知的输入",
  max_input_known_at_and_observation_end: "观察结束且所需输入均已可知",
};
const windows: Record<string, string> = { trading_sessions: "个交易日", observations: "次观测", calendar_days: "个自然日" };
const frequencies: Record<string, string> = {
  daily: "日频", minute: "分钟", report: "报告期", interval: "有效期间", snapshot: "快照", quarterly: "季度",
};
const adjustments: Record<string, string> = { raw: "未复权", forward_adjusted: "前复权", backward_adjusted: "后复权", total_return: "总收益" };
const units: Record<string, string> = {
  ratio: "比率", score: "分", count: "次", CNY: "元", standard_deviations: "标准差倍数",
  log_return_per_session: "每交易日对数变化",
};
const views = [
  { value: "overview", label: "概览" }, { value: "dependencies", label: "数据依赖" }, { value: "evaluation", label: "因子评估" },
  { value: "lifecycle", label: "生命周期" },
] as const;

export function FactorDetailWorkspace({ name, entry, selection, onClose, onSelect, onRestoreFocus }: {
  name: string;
  entry?: Entry;
  selection?: FactorParameters;
  onClose: () => void;
  onSelect: (name: string) => void;
  onRestoreFocus: () => void;
}) {
  const { accessToken, user } = useSession();
  const missingDefinition = entry?.definition === null;
  const query = useQuery({
    queryKey: ["factor-detail", user?.id, name, selection?.window, selection?.valueTransform],
    queryFn: ({ signal }) => selection?.window || selection?.valueTransform
      ? fetchFactorDetail(accessToken!, name, signal, selection)
      : fetchFactorDetail(accessToken!, name, signal),
    enabled: Boolean(accessToken) && !missingDefinition,
    retry: false,
  });
  const [tab, setTab] = useState("overview");
  const body = useRef<HTMLDivElement>(null);
  function switchView(value: string) {
    setTab(value);
    if (body.current) body.current.scrollTop = 0;
  }
  const detail = query.data;
  const coverage = detail?.coverage ?? entry?.coverage;
  const factor = detail?.factor ?? entry?.definition;
  const category = detail?.factor.category ?? entry?.category;
  const objects = detail?.object_types ?? entry?.object_types ?? [];
  const status = factorPresentationStatus(factor ?? null);
  const title = coverage ? factorCoverageLabel(coverage) : "因子详情";
  const [parametersOpen, setParametersOpen] = useState(false);
  const parameters = detail?.parameter_options ?? [];
  const activeParameter = parameters.find((option) => option.definition_id === detail?.factor.name);
  return <Dialog open onOpenChange={(open) => { if (!open) onClose(); }}>
    <WorkspaceDetailDialogContent onCloseAutoFocus={(event) => {
      event.preventDefault();
      onRestoreFocus();
    }}>
      <WorkspaceDetailHeader className="grid gap-1.5">
        <WorkspaceDetailIdentity className="pr-10">
          <div className="grid min-w-0 gap-1">
            <WorkspaceDetailTitle aria-label={title}>{coverage?.name ?? title}</WorkspaceDetailTitle>
            <WorkspaceDetailDescription className={coverage || category ? "break-words [overflow-wrap:anywhere]" : "sr-only"}>
              {[coverage?.code, category ? factorCategoryLabel(category) : null].filter(Boolean).join(" · ") || "因子口径、数据依赖和评估结果"}
            </WorkspaceDetailDescription>
          </div>
        </WorkspaceDetailIdentity>
        <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
          {coverage ? <FactorStatus status={status} /> : null}
          {objects.length ? <FactorObjectTags objects={objects} /> : null}
          {parameters.length > 1 ? <Popover open={parametersOpen} onOpenChange={setParametersOpen}>
            <PopoverTrigger asChild>
              <Button size="sm" variant="outline" className="min-h-8">
                因子参数{activeParameter ? ` · ${activeParameter.label}` : ""}
              </Button>
            </PopoverTrigger>
            <PopoverContent align="start" aria-label="选择因子参数" className="grid max-h-72 w-48 gap-1 overflow-y-auto p-2">
              {parameters.map((option) => <Button key={option.definition_id} size="sm"
                variant={option === activeParameter ? "secondary" : "ghost"} className="justify-start"
                aria-pressed={option === activeParameter} onClick={() => {
                  setParametersOpen(false);
                  if (option !== activeParameter) onSelect(option.definition_id);
                }}>{option.label}</Button>)}
            </PopoverContent>
          </Popover> : null}
        </div>
      </WorkspaceDetailHeader>
      <WorkspaceDetailTabs label="因子详情视图" views={views} value={tab} onValueChange={switchView}>
        <WorkspaceDetailBody ref={body}>
          {!detail && !missingDefinition ? (
            query.isError ? query.error instanceof ApiClientError && query.error.status === 404
              ? <EmptyState title="未找到该因子">请关闭详情后从目录选择其他因子。</EmptyState>
              : <FactorReadError error={query.error} retry={() => void query.refetch()} />
              : <LoadingState>正在读取因子详情</LoadingState>
          ) : null}
          {coverage ? <TabsContent value="overview" className="mt-0">
            <FactorOverview coverage={coverage} detail={detail} factor={factor} onSelect={onSelect} />
          </TabsContent> : null}
          <TabsContent value="dependencies" className="mt-0">
            {detail ? <FactorDependencies key={name} detail={detail} /> : missingDefinition ? (
              <EmptyState title="缺少标准数据依赖">{coverage?.note}</EmptyState>
            ) : null}
          </TabsContent>
          <TabsContent forceMount value="evaluation" className="mt-0 data-[state=inactive]:hidden">
            {detail ? <FactorResearchWorkspace key={detail.factor.definition_hash} detail={detail} visible={tab === "evaluation"} /> : null}
            {missingDefinition ? <div className="grid gap-4">
              <EmptyState title="当前不支持评估">{coverage?.note}</EmptyState>
              <FactorEvaluationDimensions supported={false} />
            </div> : null}
          </TabsContent>
          <TabsContent value="lifecycle" className="mt-0">
            {detail ? <FactorLifecycleWorkspace definition={detail.factor.name}
              definitionHash={detail.factor.definition_hash} />
              : missingDefinition ? <EmptyState title="候选因子">{coverage?.note}</EmptyState> : null}
          </TabsContent>
        </WorkspaceDetailBody>
      </WorkspaceDetailTabs>
    </WorkspaceDetailDialogContent>
  </Dialog>;
}

function FactorOverview({ detail, coverage, factor, onSelect }: {
  detail?: Detail;
  coverage: Entry["coverage"];
  factor?: Entry["definition"];
  onSelect: (name: string) => void;
}) {
  const metadata = detail?.metadata;
  const note = coverage.note.trim();
  const meaning = (metadata?.description || factor?.meaning)?.trim();
  const hypothesis = detail?.hypothesis === meaning ? null : detail?.hypothesis;
  const separateMeaning = meaning && meaning !== coverage.formula && (!metadata || meaning !== note);
  const reason = factor ? factor.availability_reason : note;
  const scope = detail?.parameters.output_scope;
  const eligible = detail?.parameters.eligible_group_types;
  const basis = scope === "industry_market" ? "按固定行业集合汇总" : scope === "market" ? "市场整体"
    : Array.isArray(eligible) && eligible.includes("index") ? "按指数成分集合计算" : null;
  const unit = detail?.fields.find((field) => field.name === detail.output_column)?.unit;
  const readings = detail ? [
    { label: "观测窗口", value: `${detail.window_length} ${windows[detail.window_unit] ?? "期"}` },
    { label: "输出单位", value: unit ? units[unit] ?? unit : "未注明" },
    ...(adjustments[detail.adjustment] ? [{ label: "价格口径", value: adjustments[detail.adjustment] }] : []),
    ...(basis && detail.object_types.includes("market_board") ? [{ label: "市场板块口径", value: basis }] : []),
    ...(metadata?.output_frequency ? [{ label: "样本输出频率", value: frequencies[metadata.output_frequency] ?? metadata.output_frequency }] : []),
    ...(metadata?.native_frequency && metadata.native_frequency !== metadata.output_frequency
      ? [{ label: "原生输出频率", value: frequencies[metadata.native_frequency] ?? metadata.native_frequency }] : []),
  ] : [];
  return <div className="grid gap-[var(--workspace-gap)] lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
    <div className="grid content-start gap-4">
      <Card className="min-w-0 overflow-hidden">
        <WorkspaceBoardHeader title="计算口径" />
        <CardContent className="grid gap-3">
          <p className="break-words text-base font-semibold leading-relaxed sm:text-lg">{coverage.formula || "未登记计算口径"}</p>
          {note && note !== reason && note !== coverage.formula && (!separateMeaning || note !== meaning) ? (
            <p className="text-sm leading-6 text-muted-foreground">{note}</p>
          ) : null}
        </CardContent>
      </Card>
      {separateMeaning || hypothesis || metadata || detail?.assumptions.length || detail?.invalidation_conditions.length ? <Card>
        <WorkspaceBoardHeader title="研究含义" />
        <CardContent className="grid gap-3 text-sm leading-6">
          {separateMeaning ? <p>{meaning}</p> : null}
          {hypothesis ? <dl><Fact label="研究假设">{hypothesis}</Fact></dl> : null}
          {metadata ? <FactGrid className="max-sm:[&>div:last-child]:col-span-full" facts={[
            { label: "预期方向", value: directions[metadata.expected_direction] },
            { label: "候选预测周期", value: metadata.candidate_horizons.length
              ? `${metadata.candidate_horizons.join("、")} 个交易日` : "待登记" },
          ]} /> : null}
          {detail?.assumptions.length || detail?.invalidation_conditions.length ? <dl className="grid gap-3">
            {detail.assumptions.length ? <Fact label="适用条件">{detail.assumptions.join("、")}</Fact> : null}
            {detail.invalidation_conditions.length ? <Fact label="失效条件">{detail.invalidation_conditions.join("、")}</Fact> : null}
          </dl> : null}
          {metadata?.sources.length ? <dl><Fact label="因子来源">
            {metadata.sources.map(({ title, url }) => url
              ? <a key={title} className="block text-primary underline-offset-4 hover:underline" href={url}>{title}</a>
              : <span key={title} className="block">{title}</span>)}
          </Fact></dl> : null}
        </CardContent>
      </Card> : null}
    </div>
    <div className="grid content-start gap-4">
      {readings.length || coverage.usage_tags?.length ? <Card density="flush" className="overflow-hidden">
        <WorkspaceBoardHeader title="使用范围" />
        {readings.length ? <WorkspaceBoardHighlights items={readings} /> : null}
        {metadata?.roles.length || coverage.usage_tags?.length ? <CardContent className="p-3 sm:px-4">
          {metadata?.roles.length ? <div className="flex flex-wrap gap-1" role="group" aria-label="研究用途">
            {metadata.roles.map((role) => <Badge key={role} variant="secondary">{roles[role]}</Badge>)}
          </div> : <FactorUsageTags tags={coverage.usage_tags} />}
        </CardContent> : null}
      </Card> : null}
      {detail && metadata ? <Card>
        <WorkspaceBoardHeader title="定义与观察规则" />
        <CardContent className="grid gap-3">
          <FactGrid className="sm:grid-cols-2" facts={[
            { label: "因子标识", value: metadata.factor_id },
            { label: "定义版本", value: `v${detail.version}` },
            { label: "最少观测数", value: detail.minimum_observations },
            { label: "窗口末端滞后", value: `${detail.window_end_lag} ${windows[detail.window_unit] ?? "期"}` },
            ...(metadata.observation_timing ? [{ label: "观察时点", value: metadata.observation_timing === "market_open" ? "开盘决策" : "日终决策" }] : []),
            ...(metadata.availability_rule ? [{ label: "可知时间规则", value: availabilityRules[metadata.availability_rule] ?? metadata.availability_rule }] : []),
            ...(metadata.input_missing_policies.length ? [{
              label: "输入缺失策略", value: metadata.input_missing_policies.map((policy) => missingPolicies[policy]).join("、"),
            }] : []),
            ...(metadata.warmup_sessions != null ? [{ label: "预热窗口", value: `${metadata.warmup_sessions} 个交易日` }] : []),
            ...(metadata.requires_history_start ? [{ label: "复算条件", value: "使用同一历史起点" }] : []),
          ]} />
        </CardContent>
      </Card> : null}
      {reason ? <Card density="flush" className="overflow-hidden"><WorkspaceBoardNotice>{reason}</WorkspaceBoardNotice></Card> : null}
      {detail?.consolidation && !detail.window_template ? <Alert>
        <AlertTitle>此口径已归并</AlertTitle><AlertDescription>{detail.consolidation.reason}</AlertDescription>
        <Button variant="link" className="h-auto w-fit px-0" onClick={() => onSelect(detail.consolidation!.preferred)}>查看首选因子</Button>
      </Alert> : null}
    </div>
  </div>;
}

function FactorDependencies({ detail }: { detail: Detail }) {
  const [object, setObject] = useState(detail.object_types[0]);
  const inputs = object === "etf" && detail.etf_dependencies.length ? detail.etf_dependencies : detail.dependencies;
  const sources = [...new Set(inputs.flatMap((input) => input.sources))];
  const frequencyLabel = (value: string | null) => value ? frequencies[value] ?? value : "—";
  const lagLabel = (value: number | null) => value == null ? "—" : `${value} 个交易日`;
  const columns: WorkspaceBoardColumn<Detail["dependencies"][number]>[] = [
    { id: "source", label: "标准数据", cellClassName: "whitespace-normal [overflow-wrap:anywhere]", render: (row) => row.sources.join("、") || "—" },
    { id: "column", label: "所需字段", cellClassName: "min-w-36 whitespace-normal [overflow-wrap:anywhere]", render: (row) => row.column },
    { id: "frequency", label: "原生频率", render: (row) => frequencyLabel(row.frequency) },
    { id: "lag", label: "最短观察滞后", numeric: true, render: (row) => lagLabel(row.observation_lag_sessions) },
  ];
  return <Card density="flush" className="overflow-hidden">
    <WorkspaceBoardHeader title="所需标准数据" meta={`${sources.length} 项标准数据 · ${inputs.length} 个输入字段`}
      actions={detail.etf_dependencies.length ? <SelectField className="grid w-52 grid-cols-[auto_minmax(0,1fr)] items-center gap-2" label="依赖适用对象" value={object}
        options={detail.object_types.map((value) => ({ value, label: factorObjectLabels[value] }))}
        onChange={(value) => setObject(value as typeof object)} /> : null}
    />
    {inputs.length ? <>
      <div className="hidden sm:block">
        <WorkspaceBoardTable label="因子依赖" rows={inputs} columns={columns}
          rowKey={(row) => `${row.column}:${row.sources.join(":")}`} />
      </div>
      <ul aria-label="因子依赖" className="divide-y border-t sm:hidden">
        {inputs.map((row) => <li key={`${row.column}:${row.sources.join(":")}`} className="p-3">
          <dl className="grid grid-cols-2 gap-x-2 gap-y-2.5 text-sm [overflow-wrap:anywhere]">
            <div className="col-span-2"><Fact label="标准数据">{row.sources.join("、") || "—"}</Fact></div>
            <div className="col-span-2"><Fact label="所需字段">{row.column}</Fact></div>
            <Fact label="原生频率">{frequencyLabel(row.frequency)}</Fact>
            <Fact label="最短观察滞后">{lagLabel(row.observation_lag_sessions)}</Fact>
          </dl>
        </li>)}
      </ul>
    </> : <CardContent><EmptyState title="暂无已登记的数据依赖" /></CardContent>}
    {detail.metadata.intermediate_factors.length ? <CardContent className="border-t">
      <dl><Fact label="计算中间指标">{detail.metadata.intermediate_factors.join("、")}</Fact></dl>
    </CardContent> : null}
  </Card>;
}
