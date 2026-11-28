import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState, type ReactNode } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Field, FieldDescription, FieldGroup, FieldLabel, FieldLegend, FieldSet } from "@/components/ui/field";
import { LoadingState } from "@/components/ui/feedback-state";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { marketV5Names } from "@/features/market/market-mechanisms";
import { ApiClientError } from "@/lib/api/core";
import { fetchResearchProjects } from "@/lib/api/research-projects";
import { fetchConclusions } from "@/lib/api/research-synthesis";
import { saveStrategyEvidence, type StrategyEvidence, type StrategyEvidenceCommand } from "@/lib/api/strategy-versions";

import {
  edgeConditionLabels, edgeLayerLabels, familyLabels, outcomeLabels, revenueLabels, stageDescriptions, stageLabels,
  type EdgeCheck, type EdgeConditions, type EdgeHypothesis,
  type EvidenceCheck, type EvidenceRevision, type EvidenceStage,
} from "./strategy-evidence-labels";

const stages = Object.keys(stageLabels) as EvidenceStage[];
const edgeLayers = Object.keys(edgeLayerLabels) as EdgeCheck["layer"][];
const conditionFields = Object.keys(edgeConditionLabels) as (keyof EdgeConditions)[];
const layerHelp = {
  information_fundamentals: "核对公开信息或经营变化，以及市场定价证据。",
  statistics_behavior: "核对历史样本、反例和条件收益。",
  timing_selection: "用同口径对照衡量确认的增益、延迟与错失。",
  risk_execution: "用同口径对照衡量成本、执行约束与退出取舍。",
} satisfies Record<EdgeCheck["layer"], string>;
const emptyConditions: EdgeConditions = {
  universe: "", market_environment: "", signal: "", execution: "", holding_and_exit: "", costs_and_constraints: "",
};
const none = "none";

type Choice = { id: string; title: string };
type RoutingScope = NonNullable<StrategyEvidenceCommand["routing_scope"]>;
const routingMarkets: RoutingScope["markets"] = ["M1", "M2", "M3", "M4", "M5"];

export function StrategyEvidenceForm({ token, owner, id, current, allowedSources, currentLayers, definitions, certification, queryKey, onCancel, onSaved }: {
  token: string; owner: string; id: string; current: EvidenceRevision | null; queryKey: string[];
  allowedSources: StrategyEvidence["revenue_sources_by_family"]; currentLayers: StrategyEvidence["edge_layers"];
  definitions: StrategyEvidence["routing_definitions"];
  certification: StrategyEvidence["certification"];
  onCancel: () => void; onSaved: () => void;
}) {
  const field = useId();
  const client = useQueryClient();
  const [project, setProject] = useState(current?.assessment.project_id ?? "");
  const [family, setFamily] = useState<StrategyEvidenceCommand["family"] | "">(current?.assessment.family ?? "");
  const [subStrategy, setSubStrategy] = useState<RoutingScope["sub_strategy"] | "">(current?.assessment.routing_scope?.sub_strategy ?? "");
  const [markets, setMarkets] = useState<RoutingScope["markets"]>(current?.assessment.routing_scope?.markets ?? []);
  const [checks, setChecks] = useState(current?.assessment.checks ?? []);
  const originalEdge = current?.assessment.edge_hypothesis;
  const [revenue, setRevenue] = useState<EdgeHypothesis["revenue_source"] | "">(originalEdge?.revenue_source ?? "");
  const [conditions, setConditions] = useState(originalEdge?.conditions ?? emptyConditions);
  const [benchmark, setBenchmark] = useState(originalEdge?.benchmark ?? "");
  const [layerChecks, setLayerChecks] = useState(originalEdge?.checks ?? []);
  const [disposition, setDisposition] = useState<StrategyEvidenceCommand["disposition"]>("observe");
  const [reason, setReason] = useState("");
  const [riskReview, setRiskReview] = useState(current?.assessment.certification_risk_conclusion_id ?? "");

  const projects = useInfiniteQuery({
    queryKey: ["strategy-evidence-projects", owner], initialPageParam: "",
    queryFn: ({ pageParam, signal }) => fetchResearchProjects(token, pageParam, signal),
    getNextPageParam: (page) => page.next_cursor ?? undefined, retry: false, gcTime: 0,
  });
  const conclusions = useInfiniteQuery({
    queryKey: ["strategy-evidence-conclusions", owner, project], initialPageParam: "",
    queryFn: ({ pageParam, signal }) => fetchConclusions(token, project, pageParam, signal),
    getNextPageParam: (page) => page.next_cursor ?? undefined,
    enabled: Boolean(project), retry: false, gcTime: 0,
  });
  const save = useMutation({
    mutationFn: (command: StrategyEvidenceCommand) => saveStrategyEvidence(token, id, command),
    onSuccess: (result) => {
      client.setQueryData([...queryKey, ""], result);
      void client.invalidateQueries({ queryKey: ["strategy-research-route", owner] });
      onSaved();
    },
  });

  const projectOptions = projects.data?.pages.flatMap((page) => page.items) ?? [];
  const fallbackProject = project === current?.assessment.project_id && !projectOptions.some((item) => item.id === project);
  const approved = conclusions.data?.pages.flatMap((page) => page.items)
    .filter((item) => item.status === "approved").map((item) => ({ id: item.id, title: `${item.title} · 第 ${item.version} 版` })) ?? [];
  const approvedIds = new Set(approved.map((item) => item.id));
  const hasEdge = Boolean(revenue || benchmark.trim() || layerChecks.length || conditionFields.some((field) => conditions[field].trim()));
  const edgeComplete = Boolean(revenue && benchmark.trim() && conditionFields.every((field) => conditions[field].trim()));
  const complete = edgeComplete && checks.length === stages.length && layerChecks.length === edgeLayers.length
    && [...checks, ...layerChecks].every((item) => item.outcome === "passed");
  const certificationMatches = certification.registration?.study.project_id === project
    && certification.registration?.study.sub_strategy === subStrategy;
  const canReviewCandidate = Boolean(complete && certificationMatches && certification.level >= "L5"
    && certification.finding?.origin === "managed" && certification.finding.report.checks.every((item) => item.passed)
    && riskReview);
  const canSave = Boolean(project && family && reason.trim() && (!subStrategy || markets.length) && (!hasEdge || edgeComplete)
    && (disposition === "observe" || canReviewCandidate));
  const busy = save.isPending;

  function changeCheck(stage: EvidenceStage, conclusion: string) {
    setDisposition("observe");
    setChecks((previous) => {
      const other = previous.filter((item) => item.stage !== stage);
      return conclusion === none ? other : [...other, { stage, conclusion_id: conclusion, outcome: "inconclusive" }];
    });
  }

  return (
    <form className="flex min-w-0 flex-col gap-4" onSubmit={(event) => {
      event.preventDefault();
      if (!canSave || !family || busy) return;
      save.mutate({
        expected_revision: current?.revision ?? 0, family, project_id: project, checks, disposition, reason: reason.trim(),
        ...(riskReview ? { certification_risk_conclusion_id: riskReview } : {}),
        ...(subStrategy ? { routing_scope: { sub_strategy: subStrategy, markets } } : {}),
        ...(edgeComplete && revenue ? { edge_hypothesis: { revenue_source: revenue, conditions, benchmark, checks: layerChecks } } : {}),
      });
    }}>
      <FieldGroup className="grid gap-4 sm:grid-cols-2">
        <Field>
          <FieldLabel htmlFor={`${field}-family`}>策略类型</FieldLabel>
          <ChoiceSelect id={`${field}-family`} value={family} placeholder="选择策略类型" disabled={busy} autoFocus
            onChange={(value) => {
              setFamily(value as StrategyEvidenceCommand["family"]);
              setSubStrategy(""); setMarkets([]); setRevenue(""); setLayerChecks([]); setDisposition("observe");
            }}>
            {Object.entries(familyLabels).map(([value, label]) => <SelectItem key={value} value={value}>{label}</SelectItem>)}
          </ChoiceSelect>
        </Field>
        <Field>
          <FieldLabel htmlFor={`${field}-project`}>研究项目</FieldLabel>
          <ChoiceSelect id={`${field}-project`} value={project} placeholder="选择本人研究项目" disabled={busy}
            onChange={(value) => { setProject(value); setChecks([]); setLayerChecks([]); setRiskReview(""); setDisposition("observe"); }}>
            {fallbackProject && current ? <SelectItem value={project}>{current.project_title}</SelectItem> : null}
            {projectOptions.map((item) => <SelectItem key={item.id} value={item.id}>{item.title}</SelectItem>)}
          </ChoiceSelect>
        </Field>
      </FieldGroup>
      {family ? <FieldGroup>
        <Field>
          <FieldLabel htmlFor={`${field}-sub-strategy`}>路由子策略（可选）</FieldLabel>
          <ChoiceSelect id={`${field}-sub-strategy`} value={subStrategy || none} disabled={busy}
            describedBy={`${field}-sub-help`} onChange={(value) => {
              setSubStrategy(value === none ? "" : value as RoutingScope["sub_strategy"]);
              if (value === "A1" && revenue !== "information_repricing" || value === "A2" && revenue !== "enterprise_value_growth") setRevenue("");
              if (value === none) setMarkets([]);
              setDisposition("observe");
            }}>
            <SelectItem value={none}>暂不参与策略路由</SelectItem>
            {definitions.filter((item) => item.family === family).map((item) => (
              <SelectItem value={item.code} key={item.code}>{item.code} · {item.title}</SelectItem>
            ))}
          </ChoiceSelect>
          <FieldDescription id={`${field}-sub-help`}>保存后可以在策略路由查看该版本的市场适用范围和证据状态。</FieldDescription>
        </Field>
        {subStrategy ? <FieldSet className="gap-2">
          <FieldLegend variant="label">适用市场状态</FieldLegend>
          <FieldDescription>按研究方案至少勾选一种状态。市场风险独立核验。</FieldDescription>
          <FieldGroup className="grid gap-2 sm:grid-cols-2">
            {routingMarkets.map((market) => <Field key={market} orientation="horizontal" className="items-center gap-2">
              <Checkbox id={`${field}-${market}`} checked={markets.includes(market)} disabled={busy}
                onCheckedChange={(checked) => {
                  setMarkets((previous) => checked === true ? [...previous, market] : previous.filter((item) => item !== market));
                  setDisposition("observe");
                }} />
              <FieldLabel htmlFor={`${field}-${market}`}>{market} · {marketV5Names[market]}</FieldLabel>
            </Field>)}
          </FieldGroup>
        </FieldSet> : null}
      </FieldGroup> : null}
      {projects.isPending ? <LoadingState>正在读取研究项目</LoadingState> : null}
      {projects.isError ? <ApiErrorAlert error={projects.error} onRetry={() => void projects.refetch()} /> : null}
      {projects.hasNextPage ? <Button type="button" variant="outline" size="sm" className="w-fit"
        disabled={projects.isFetching || busy} onClick={() => void projects.fetchNextPage()}>加载更多项目</Button> : null}
      {!project && projects.data && !projectOptions.length ? (
        <Button asChild variant="link" className="w-fit px-0"><Link href="/research/projects">前往研究项目</Link></Button>
      ) : null}
      {project ? <>
        {conclusions.isPending ? <LoadingState>正在读取研究结论</LoadingState> : null}
        {conclusions.isError ? <ApiErrorAlert error={conclusions.error} onRetry={() => void conclusions.refetch()} /> : null}
        <div className="flex flex-wrap items-center gap-2">
          <Button asChild variant="link" className="h-auto px-0">
            <Link href={`/research/projects/${project}#conclusions`}>查看项目结论</Link>
          </Button>
          {conclusions.hasNextPage ? <Button type="button" variant="outline" size="sm"
            disabled={conclusions.isFetching || busy} onClick={() => void conclusions.fetchNextPage()}>加载更多结论</Button> : null}
        </div>
        <FieldGroup className="gap-4">
          {stages.map((stage) => {
            const check = checks.find((item) => item.stage === stage);
            const used = new Set(checks.filter((item) => item.stage !== stage).map((item) => item.conclusion_id));
            const saved = current?.findings.find((item) => item.check.conclusion_id === check?.conclusion_id);
            const retained = saved && !approvedIds.has(saved.check.conclusion_id)
              ? { id: saved.check.conclusion_id, title: `${saved.title} · 已关联` } : undefined;
            return <EvidenceCheckFields key={stage} field={`${field}-${stage}`} label={stageLabels[stage]}
              description={stageDescriptions[stage]} check={check}
              available={approved.filter((item) => !used.has(item.id))} retained={retained} busy={busy}
              onConclusion={(value) => changeCheck(stage, value)} onOutcome={(outcome) => {
                setDisposition("observe");
                setChecks((previous) => previous.map((item) => item.stage === stage ? { ...item, outcome } : item));
              }} />;
          })}
        </FieldGroup>
      </> : null}
      {family ? <details className="min-w-0" open={hasEdge || undefined}>
        <summary className="cursor-pointer text-sm font-medium">交易条件与四层优势</summary>
        <FieldGroup className="mt-3 gap-4">
          <Field>
            <FieldLabel htmlFor={`${field}-revenue`}>主要收益来源</FieldLabel>
            <ChoiceSelect id={`${field}-revenue`} value={revenue || none} disabled={busy}
              onChange={(value) => {
                setRevenue(value === none ? "" : value as EdgeHypothesis["revenue_source"]);
                setDisposition("observe");
              }}>
              <SelectItem value={none}>待确定收益来源</SelectItem>
              {(allowedSources[family] ?? []).filter((source) => (
                subStrategy === "A1" ? source === "information_repricing" : subStrategy === "A2" ? source === "enterprise_value_growth" : true
              )).map((source) => <SelectItem key={source} value={source}>{revenueLabels[source]}</SelectItem>)}
            </ChoiceSelect>
          </Field>
          <FieldGroup className="grid gap-3 sm:grid-cols-2">
            {conditionFields.map((name) => <Field key={name}>
              <FieldLabel htmlFor={`${field}-${name}`}>{edgeConditionLabels[name]}</FieldLabel>
              <Textarea id={`${field}-${name}`} value={conditions[name]} rows={2} maxLength={1000} disabled={busy}
                onChange={(event) => {
                  setConditions({ ...conditions, [name]: event.target.value }); setDisposition("observe");
                }} />
            </Field>)}
          </FieldGroup>
          <Field>
            <FieldLabel htmlFor={`${field}-benchmark`}>比较基准</FieldLabel>
            <Textarea id={`${field}-benchmark`} value={benchmark} rows={2} maxLength={1000} disabled={busy}
              aria-describedby={`${field}-benchmark-help`} onChange={(event) => {
                setBenchmark(event.target.value); setDisposition("observe");
              }} />
            <FieldDescription id={`${field}-benchmark-help`}>写明基准、收益口径及对齐区间。净收益与相对基准收益分别复核。</FieldDescription>
          </Field>
          {project ? edgeLayers.map((layer) => {
            const check = layerChecks.find((item) => item.layer === layer);
            const used = new Set(layerChecks.filter((item) => item.layer !== layer).map((item) => item.conclusion_id));
            const title = currentLayers.find((item) => item.layer === layer)?.conclusion_title;
            const retained = check && !approvedIds.has(check.conclusion_id)
              ? { id: check.conclusion_id, title: title ? `${title} · 已关联` : "已关联的结论" } : undefined;
            return <EvidenceCheckFields key={layer} field={`${field}-${layer}`} label={edgeLayerLabels[layer]}
              description={layerHelp[layer]} check={check} available={approved.filter((item) => !used.has(item.id))}
              retained={retained} busy={busy} onConclusion={(value) => {
                setDisposition("observe");
                setLayerChecks((previous) => {
                  const other = previous.filter((item) => item.layer !== layer);
                  return value === none ? other : [...other, { layer, conclusion_id: value, outcome: "inconclusive" }];
                });
              }} onOutcome={(outcome) => {
                setDisposition("observe");
                setLayerChecks((previous) => previous.map((item) => item.layer === layer ? { ...item, outcome } : item));
              }} />;
          }) : null}
          {hasEdge && !edgeComplete ? <p className="text-sm text-muted-foreground">
            保存交易假设前，请填齐收益来源、六项交易条件和比较基准。
          </p> : null}
        </FieldGroup>
      </details> : null}
      <FieldGroup>
        {project && certificationMatches && certification.finding?.origin === "managed" ? <Field>
          <FieldLabel htmlFor={`${field}-risk-review`}>独立人工风险结论</FieldLabel>
          <ChoiceSelect id={`${field}-risk-review`} value={riskReview || none} disabled={busy}
            onChange={(value) => { setRiskReview(value === none ? "" : value); setDisposition("observe"); }}>
            <SelectItem value={none}>待关联已批准结论</SelectItem>
            {approved.map((item) => <SelectItem key={item.id} value={item.id}>{item.title}</SelectItem>)}
          </ChoiceSelect>
        </Field> : null}
        <Field>
          <FieldLabel htmlFor={`${field}-disposition`}>复核处置</FieldLabel>
          <ChoiceSelect id={`${field}-disposition`} value={disposition} disabled={busy}
            describedBy={`${field}-rule`} onChange={(value) => setDisposition(value as typeof disposition)}>
            <SelectItem value="observe">研究观察</SelectItem>
            <SelectItem value="candidate" disabled={!canReviewCandidate}>登记成熟策略候选</SelectItem>
          </ChoiceSelect>
          <FieldDescription id={`${field}-rule`}>登记候选需要四项验证、四层优势、正式认证报告和独立人工风险结论。</FieldDescription>
        </Field>
        <Field>
          <FieldLabel htmlFor={`${field}-reason`}>复核依据</FieldLabel>
          <Textarea id={`${field}-reason`} value={reason} onChange={(event) => setReason(event.target.value)}
            aria-describedby={`${field}-reason-help`} maxLength={1000} required disabled={busy} />
          <FieldDescription id={`${field}-reason-help`}>记录本次判断依据及适用范围，例如策略参数、样本区间和主要限制。</FieldDescription>
        </Field>
      </FieldGroup>
      {save.isError ? <ApiErrorAlert error={save.error} /> : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={!canSave || busy}>{busy ? "正在保存" : "保存复核"}</Button>
        <Button type="button" variant="outline" disabled={busy} onClick={onCancel}>取消编辑</Button>
        {save.error instanceof ApiClientError && save.error.status === 409 ? (
          <Button type="button" variant="outline" onClick={() => {
            onCancel();
            void client.invalidateQueries({ queryKey });
          }}>返回并刷新复核</Button>
        ) : null}
      </div>
    </form>
  );
}

function EvidenceCheckFields({ field, label, description, check, available, retained, busy, onConclusion, onOutcome }: {
  field: string; label: string; description: string; check?: Pick<EvidenceCheck, "conclusion_id" | "outcome">;
  available: Choice[]; retained?: Choice;
  busy: boolean; onConclusion: (value: string) => void; onOutcome: (value: EvidenceCheck["outcome"]) => void;
}) {
  return <div className="grid min-w-0 gap-2 sm:grid-cols-[2fr_1fr] sm:items-end">
    <Field>
      <FieldLabel htmlFor={field}>{label}</FieldLabel>
      <FieldDescription id={`${field}-description`}>{description}</FieldDescription>
      <ChoiceSelect id={field} value={check?.conclusion_id ?? none} describedBy={`${field}-description`}
        disabled={busy} onChange={onConclusion}>
        <SelectItem value={none}>待补证据</SelectItem>
        {retained ? <SelectItem value={retained.id}>{retained.title}</SelectItem> : null}
        {available.map((item) => <SelectItem key={item.id} value={item.id}>{item.title}</SelectItem>)}
      </ChoiceSelect>
    </Field>
    <Field>
      <FieldLabel htmlFor={`${field}-outcome`}>{label}结果</FieldLabel>
      <ChoiceSelect id={`${field}-outcome`} value={check?.outcome ?? ""} placeholder="待选结论"
        disabled={busy || !check} onChange={(value) => onOutcome(value as EvidenceCheck["outcome"])}>
        {Object.entries(outcomeLabels).map(([value, label]) => <SelectItem key={value} value={value}>{label}</SelectItem>)}
      </ChoiceSelect>
    </Field>
  </div>;
}

function ChoiceSelect({ id, value, onChange, placeholder, disabled, autoFocus, describedBy, children }: {
  id: string; value: string; onChange: (value: string) => void; placeholder?: string;
  disabled?: boolean; autoFocus?: boolean; describedBy?: string; children: ReactNode;
}) {
  return <Select value={value} onValueChange={onChange} disabled={disabled}>
    <SelectTrigger id={id} autoFocus={autoFocus} aria-describedby={describedBy} className="w-full min-w-0"><SelectValue placeholder={placeholder} /></SelectTrigger>
    <SelectContent><SelectGroup>{children}</SelectGroup></SelectContent>
  </Select>;
}
