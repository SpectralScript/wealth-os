"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { type FormEvent, useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Pager } from "@/components/ui/cursor-pager";
import { DatePicker } from "@/components/ui/date-picker";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { createRequestId } from "@/lib/api/core";
import {
  createResearchHypothesis, falsifyResearchHypothesis, fetchResearchEvidencePage, fetchResearchHypotheses,
  fetchLeadingStudy, fetchRecoveryStudy, fetchResearchHypothesis, fetchReversalStudy, fetchRotationStudy, fetchSentimentStudy, supersedeResearchHypothesis, type ResearchHypothesis,
} from "@/lib/api/research-judgments";
import type { StrategyWatchCode } from "@/lib/api/strategy-watch";
import { familyShortLabels } from "@/features/strategies/strategy-evidence-labels";
import { formatChinaDateTime } from "@/lib/time";

import { evidenceKey, type JudgmentAccess } from "./research-evidence";
import { FundamentalPlanFields, initialFundamentalDraft, submittedFundamentalPlan } from "./fundamental-plan-fields";
import { FundamentalPlanSummary } from "./fundamental-plan-summary";
import { initialLeadingDraft, LeadingPlanFields, submittedLeadingPlan } from "./leading-plan-fields";
import { LeadingMomentumSummary } from "./leading-plan-summary";
import { initialRecoveryDraft, RecoveryPlanFields, submittedRecoveryPlan } from "./recovery-plan-fields";
import { MarketRecoverySummary } from "./recovery-plan-summary";
import { initialReversalDraft, ReversalPlanFields, submittedReversalPlan } from "./reversal-plan-fields";
import { ReversalSummary } from "./reversal-plan-summary";
import { initialSentimentDraft, SentimentPlanFields, submittedSentimentPlan } from "./sentiment-plan-fields";
import { SentimentStudy } from "./sentiment-study";
import { emptyPlan, submittedValidationPlan, ValidationPlanFields, ValidationPlanSummary } from "./research-validation-plan";
import { initialRotationDraft, RotationPlanFields, submittedRotationPlan } from "./rotation-plan-fields";
import { SectorRotationSummary } from "./rotation-plan-summary";

const researchFamilies = {
  general: "通用假设", fundamental: familyShortLabels.fundamental_revaluation, rotation: familyShortLabels.sector_etf_rotation,
  leading: familyShortLabels.leadership_momentum, recovery: familyShortLabels.market_rebound,
  reversal: familyShortLabels.stock_reversal, sentiment: familyShortLabels.sentiment_events,
} as const;
const familyByPrefix: Record<string, keyof typeof researchFamilies> = {
  A: "fundamental", B: "rotation", C: "leading", D: "recovery", E: "reversal", F: "sentiment",
};

const statuses = { active: "有效", expired: "已到期", falsified: "已证伪", superseded: "已取代" };
const actionLabels = { create: "新建假设", supersede: "取代此版本", falsify: "证伪此版本" };
const hypothesisKey = ({ owner, id }: JudgmentAccess) => ["research-hypotheses", owner, id];
const descriptions = {
  create: "填写可检验的陈述、期限与证伪条件。",
  supersede: "新版本将独立保存，原版本保留陈述、依据和处置历史。",
  falsify: "登记触发证伪的证据和理由，原版本将保留在历史中。",
};
type Action = { kind: "create"; strategy?: StrategyWatchCode }
  | { kind: "supersede" | "falsify"; version: ResearchHypothesis };

export function ResearchHypotheses({ access, focused, initialStrategy }: {
  access: JudgmentAccess; focused?: string; initialStrategy?: StrategyWatchCode;
}) {
  const { id, token, canManage } = access;
  const [cursor, setCursor] = useState("");
  const [notice, setNotice] = useState("");
  const query = useQuery({
    queryKey: [...hypothesisKey(access), focused ? "single" : "page", focused ?? cursor],
    queryFn: async ({ signal }) => focused
      ? { items: [await fetchResearchHypothesis(token, id, focused, signal)], next_cursor: null }
      : fetchResearchHypotheses(token, id, cursor, signal),
    retry: false,
  });
  const page = query.isError ? undefined : query.data;
  function saved(item: ResearchHypothesis) {
    setNotice(`「${item.title}」第 ${item.version} 版已保存。`);
  }

  return (
    <Card id="hypotheses" className="scroll-mt-32">
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <CardTitle asChild><h2>研究假设</h2></CardTitle>
          </div>
          <div className="flex flex-wrap gap-2">
            {focused ? <Button asChild variant="outline"><Link href={`/research/projects/${id}#hypotheses`}>查看全部假设</Link></Button> : null}
            <Button variant="outline" disabled={query.isFetching} onClick={() => void query.refetch()}>刷新假设</Button>
            {canManage ? <HypothesisDialog access={access} action={{ kind: "create", strategy: initialStrategy }} onSaved={(item) => {
              setCursor("");
              saved(item);
            }} /> : null}
          </div>
        </div>
      </CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-4">
        {notice ? <p role="status" className="text-sm">{notice}</p> : null}
        {query.isPending ? <LoadingState>正在读取研究假设</LoadingState> : null}
        {query.isError ? <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} /> : null}
        {page && !page.items.length ? <EmptyState title="暂无研究假设">可以先记录假设，再补充检验依据。</EmptyState> : null}
        {page?.items.length ? <ul className="divide-y">{page.items.map((item) => (
          <HypothesisItem key={item.id} access={access} item={item} onSaved={saved} />
        ))}</ul> : null}
        {page && !focused && (cursor || page.next_cursor) ? <Pager cursor={cursor} next={page.next_cursor} onChange={setCursor} disabled={query.isFetching} /> : null}
      </CardContent>
    </Card>
  );
}

function HypothesisItem({ access, item, onSaved }: {
  access: JudgmentAccess; item: ResearchHypothesis; onSaved: (item: ResearchHypothesis) => void;
}) {
  const base = `/research/projects/${access.id}`;
  const canDispose = access.canManage && (item.status === "active" || item.status === "expired");
  return (
    <li className="flex min-w-0 flex-col gap-3 py-4">
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="break-words font-semibold">{item.title}</h3>
        <Badge variant="outline">第 {item.version} 版</Badge>
        <Badge variant={item.status === "falsified" ? "destructive" : "secondary"}>{statuses[item.status]}</Badge>
      </div>
      <p className="whitespace-pre-wrap break-words text-sm">{item.statement}</p>
      <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
        <div className="min-w-0"><dt className="text-muted-foreground">证伪条件</dt><dd className="whitespace-pre-wrap break-words">{item.falsification}</dd></div>
        <div><dt className="text-muted-foreground">检验期限</dt><dd>{item.expires_on} 日末（北京时间）</dd>
          {item.expired_at ? <dd>到期于 {formatChinaDateTime(item.expired_at)}</dd> : null}</div>
        {item.disposal_reason ? <div className="min-w-0 sm:col-span-2">
          <dt className="text-muted-foreground">处置原因 · {formatChinaDateTime(item.disposed_at)}</dt>
          <dd className="whitespace-pre-wrap break-words">{item.disposal_reason}</dd>
        </div> : null}
      </dl>
      {item.validation_plan ? <ValidationPlanSummary plan={item.validation_plan} /> : null}
      {item.fundamental_plan ? <FundamentalPlanSummary item={item} projectUrl={base} /> : null}
      {item.leading_review ? <LeadingMomentumSummary access={access} versionId={item.id} review={item.leading_review} /> : null}
      {item.sentiment_review ? <SentimentStudy access={access} versionId={item.id} review={item.sentiment_review} /> : null}
      {item.reversal_review ? <ReversalSummary access={access} versionId={item.id} review={item.reversal_review} /> : null}
      {item.recovery_review ? <MarketRecoverySummary access={access} versionId={item.id} review={item.recovery_review} /> : null}
      {item.rotation_review ? <SectorRotationSummary access={access} versionId={item.id} review={item.rotation_review} /> : null}
      <div className="flex flex-wrap gap-2">
        {item.basis_evidence_id ? <Button asChild size="sm" variant="outline"><Link href={`${base}?evidence=${item.basis_evidence_id}#evidence`}>查看版本依据</Link></Button> : null}
        {item.disposal_evidence_id ? <Button asChild size="sm" variant="outline"><Link href={`${base}?evidence=${item.disposal_evidence_id}#evidence`}>查看处置依据</Link></Button> : null}
        {item.predecessor_id ? <Button asChild size="sm" variant="outline"><Link href={`${base}?hypothesis=${item.predecessor_id}#hypotheses`}>查看上一版</Link></Button> : null}
        {item.successor_id ? <Button asChild size="sm" variant="outline"><Link href={`${base}?hypothesis=${item.successor_id}#hypotheses`}>查看后继版</Link></Button> : null}
        {canDispose ? <>
          <HypothesisDialog access={access} action={{ kind: "supersede", version: item }} onSaved={onSaved} />
          <HypothesisDialog access={access} action={{ kind: "falsify", version: item }} onSaved={onSaved} />
        </> : null}
      </div>
    </li>
  );
}

function HypothesisDialog({ access, action, onSaved }: {
  access: JudgmentAccess; action: Action; onSaved: (item: ResearchHypothesis) => void;
}) {
  const client = useQueryClient();
  const [open, setOpen] = useState(false);
  const label = actionLabels[action.kind];
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button size={action.kind === "create" ? "default" : "sm"} variant={action.kind === "create" ? "default" : "outline"}>{label}</Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader><DialogTitle>{label}</DialogTitle><DialogDescription>{descriptions[action.kind]}</DialogDescription></DialogHeader>
        <HypothesisForm access={access} action={action} onSaved={(item) => {
          setOpen(false);
          onSaved(item);
          void client.invalidateQueries({ queryKey: hypothesisKey(access) });
          if (item.reversal_review || (action.kind !== "create" && action.version.reversal_review)) {
            void client.invalidateQueries({ queryKey: ["residual-reversal-radar", access.owner] });
          }
          if (item.recovery_review || (action.kind !== "create" && action.version.recovery_review)) {
            void client.invalidateQueries({ queryKey: ["market-recovery-radar", access.owner] });
          }
          if (item.sentiment_review || (action.kind !== "create" && action.version.sentiment_review)) {
            void client.invalidateQueries({ queryKey: ["sentiment-board", access.owner] });
          }
        }} />
      </DialogContent>
    </Dialog>
  );
}

function HypothesisForm({ access, action, onSaved }: {
  access: JudgmentAccess; action: Action; onSaved: (item: ResearchHypothesis) => void;
}) {
  const { id, token } = access;
  const previous = action.kind !== "create" ? action.version : undefined;
  const strategy = action.kind === "create" ? action.strategy : undefined;
  const [deadline, setDeadline] = useState("");
  const [evidence, setEvidence] = useState("");
  const [cursor, setCursor] = useState("");
  const [key] = useState(createRequestId);
  const [plan, setPlan] = useState(emptyPlan);
  const [fundamentals, setFundamentals] = useState(() => {
    const draft = initialFundamentalDraft(previous?.fundamental_plan);
    return strategy === "A1" || strategy === "A2" ? { ...draft, mode: strategy } : draft;
  });
  const [leading, setLeading] = useState(() => initialLeadingDraft(previous?.leading_review?.shape
    ?? (strategy === "C1" || strategy === "C2" || strategy === "C3" ? strategy : undefined), undefined,
    previous?.leading_review?.profile ?? (strategy?.startsWith("C") ? "c_core" : "legacy")));
  const [rotation, setRotation] = useState(() => initialRotationDraft(previous?.rotation_review?.version
    ?? (strategy === "B1" ? "B-V2" : strategy === "B2" ? "B-V7" : undefined), undefined,
    previous?.rotation_review?.profile ?? (strategy === "B1" || strategy === "B2" ? "b_core" : "legacy")));
  const [recovery, setRecovery] = useState(() => initialRecoveryDraft(undefined, previous?.recovery_review?.scope
    ?? (strategy === "D1" || strategy === "D2" ? strategy : undefined)));
  const [reversal, setReversal] = useState(() => initialReversalDraft(undefined, previous?.reversal_review?.scope
    ?? (strategy === "E1" || strategy === "E2" ? strategy : undefined)));
  const [sentiment, setSentiment] = useState(() => initialSentimentDraft(undefined, previous?.sentiment_review?.scope
    ?? (strategy === "F1" || strategy === "F2" ? strategy : undefined)));
  const [family, setFamily] = useState<keyof typeof researchFamilies>(() => previous?.sentiment_review ? "sentiment" : previous?.reversal_review ? "reversal" : previous?.recovery_review ? "recovery"
    : previous?.leading_review ? "leading" : previous?.rotation_review ? "rotation" : previous?.fundamental_plan ? "fundamental"
    : strategy ? familyByPrefix[strategy[0]] : "general");
  const importSentiment = useQuery({
    queryKey: ["sentiment-events-study", access.owner, id, previous?.id],
    enabled: false,
    queryFn: ({ signal }) => fetchSentimentStudy(token, id, previous?.id ?? "", signal),
    retry: false,
  });
  const importReversal = useQuery({
    queryKey: ["residual-reversal-study", access.owner, id, previous?.id],
    enabled: false,
    queryFn: ({ signal }) => fetchReversalStudy(token, id, previous?.id ?? "", signal),
    retry: false,
  });
  const importRecovery = useQuery({
    queryKey: ["market-recovery-study", access.owner, id, previous?.id],
    enabled: false,
    queryFn: ({ signal }) => fetchRecoveryStudy(token, id, previous?.id ?? "", signal),
    retry: false,
  });
  const importPrevious = useQuery({
    queryKey: ["sector-rotation-study", access.owner, id, previous?.id],
    enabled: false,
    queryFn: ({ signal }) => fetchRotationStudy(token, id, previous?.id ?? "", signal),
    retry: false,
  });
  const importLeading = useQuery({
    queryKey: ["leading-momentum-study", access.owner, id, previous?.id],
    enabled: false,
    queryFn: ({ signal }) => fetchLeadingStudy(token, id, previous?.id ?? "", signal),
    retry: false,
  });
  const source = useQuery({
    queryKey: [...evidenceKey(access), "page", cursor],
    queryFn: ({ signal }) => fetchResearchEvidencePage(token, id, cursor, signal),
    retry: false,
  });
  const available = source.isError ? [] : source.data?.items.filter((item) =>
    item.source.state === "available" && item.category !== "question") ?? [];
  const evidenceId = available.some((item) => item.id === evidence) ? evidence : null;
  const changesDefinition = action.kind !== "falsify";
  const validation = submittedValidationPlan(plan);
  const fundamental = submittedFundamentalPlan(fundamentals);
  const rotationPlan = submittedRotationPlan(rotation);
  const leadingPlan = submittedLeadingPlan(leading);
  const recoveryPlan = submittedRecoveryPlan(recovery);
  const reversalPlan = submittedReversalPlan(reversal);
  const sentimentPlan = submittedSentimentPlan(sentiment);
  const canSave = (!changesDefinition || (Boolean(deadline) && (!plan.mode || Boolean(validation))))
    && (!changesDefinition || family !== "fundamental" || Boolean(fundamental))
    && (!changesDefinition || family !== "rotation" || Boolean(rotationPlan))
    && (!changesDefinition || family !== "leading" || Boolean(leadingPlan))
    && (!changesDefinition || family !== "recovery" || Boolean(recoveryPlan))
    && (!changesDefinition || family !== "reversal" || Boolean(reversalPlan))
    && (!changesDefinition || family !== "sentiment" || Boolean(sentimentPlan))
    && (action.kind === "create" || Boolean(evidenceId));
  const command = useMutation({
    mutationFn: (fields: FormData) => {
      const reason = String(fields.get("reason") ?? "");
      if (action.kind === "falsify" && evidenceId) {
        return falsifyResearchHypothesis(token, id, action.version.id, { reason, evidence_id: evidenceId });
      }
      const definition = {
        title: String(fields.get("title") ?? ""),
        statement: String(fields.get("statement") ?? ""),
        falsification: String(fields.get("falsification") ?? ""),
        expires_on: deadline,
        basis_evidence_id: evidenceId,
        ...(validation ? { validation_plan: validation } : {}),
        ...(family === "fundamental" && fundamental ? { fundamental_plan: fundamental } : {}),
        ...(family === "rotation" && rotationPlan ? { rotation_plan: rotationPlan } : {}),
        ...(family === "leading" && leadingPlan ? { leading_plan: leadingPlan } : {}),
        ...(family === "sentiment" && sentimentPlan ? { sentiment_plan: sentimentPlan } : {}),
        ...(family === "reversal" && reversalPlan ? { reversal_plan: reversalPlan } : {}),
        ...(family === "recovery" && recoveryPlan ? { recovery_plan: recoveryPlan } : {}),
      };
      if (action.kind === "supersede" && evidenceId) {
        return supersedeResearchHypothesis(token, id, action.version.id, { ...definition, reason, basis_evidence_id: evidenceId }, key);
      }
      return createResearchHypothesis(token, id, definition, key);
    },
    onSuccess: onSaved,
  });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (canSave) command.mutate(new FormData(event.currentTarget));
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <FieldGroup className="gap-4">
        {changesDefinition ? <>
          <Field><FieldLabel htmlFor="hypothesis-title">假设标题</FieldLabel>
            <Input id="hypothesis-title" name="title" defaultValue={previous?.title} required maxLength={160} disabled={command.isPending} /></Field>
          <Field><FieldLabel htmlFor="hypothesis-statement">假设陈述</FieldLabel>
            <Textarea id="hypothesis-statement" name="statement" defaultValue={previous?.statement} required maxLength={1000} disabled={command.isPending} /></Field>
          <Field><FieldLabel htmlFor="hypothesis-condition">证伪条件</FieldLabel>
            <Textarea id="hypothesis-condition" name="falsification" defaultValue={previous?.falsification} required maxLength={1000} disabled={command.isPending} /></Field>
          <Field><FieldLabel htmlFor="hypothesis-end">检验期限（北京时间日末）</FieldLabel>
            <DatePicker id="hypothesis-end" aria-label="检验期限（北京时间日末）" value={deadline} onChange={setDeadline} disabled={command.isPending} /></Field>
          <ValidationPlanFields token={token} owner={access.owner} draft={plan} onChange={setPlan} disabled={command.isPending} />
          <Field><FieldLabel htmlFor="hypothesis-family">研究方向</FieldLabel>
            <Select value={family} onValueChange={(value) => setFamily(value as typeof family)} disabled={command.isPending}>
              <SelectTrigger id="hypothesis-family" className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent><SelectGroup>{Object.entries(researchFamilies).map(([value, label]) =>
                <SelectItem key={value} value={value}>{label}</SelectItem>)}</SelectGroup></SelectContent>
            </Select>
          </Field>
          {family === "fundamental" ? <FundamentalPlanFields draft={fundamentals} onChange={setFundamentals} evidence={available} disabled={command.isPending} /> : null}
          {family === "rotation" ? <RotationPlanFields draft={rotation} onChange={setRotation} evidence={available} disabled={command.isPending}
            loading={importPrevious.isFetching} onLoad={previous?.rotation_review ? () => {
              void importPrevious.refetch().then(({ data }) => {
                if (data) setRotation((draft) => draft.packet ? draft : initialRotationDraft(draft.version, data.plan));
              });
            } : undefined} /> : null}
          {family === "leading" ? <LeadingPlanFields draft={leading} onChange={setLeading} evidence={available} disabled={command.isPending}
            loading={importLeading.isFetching} onLoad={previous?.leading_review ? () => {
              void importLeading.refetch().then(({ data }) => {
                if (data) setLeading((draft) => draft.packet ? draft : initialLeadingDraft(draft.shape, data.plan));
              });
            } : undefined} /> : null}
          {family === "recovery" ? <RecoveryPlanFields draft={recovery} onChange={setRecovery} evidence={available} disabled={command.isPending}
            loading={importRecovery.isFetching} onLoad={previous?.recovery_review ? () => {
              void importRecovery.refetch().then(({ data }) => {
                if (data) setRecovery((draft) => draft.packet ? draft : initialRecoveryDraft(data.plan));
              });
            } : undefined} /> : null}
          {family === "sentiment" ? <SentimentPlanFields draft={sentiment} onChange={setSentiment} evidence={available} disabled={command.isPending}
            loading={importSentiment.isFetching} onLoad={previous?.sentiment_review ? () => {
              void importSentiment.refetch().then(({ data }) => {
                if (data) setSentiment((draft) => draft.packet ? draft : initialSentimentDraft(data.plan));
              });
            } : undefined} /> : null}
          {family === "sentiment" && importSentiment.isError ? <ApiErrorAlert error={importSentiment.error} /> : null}
          {family === "reversal" ? <ReversalPlanFields draft={reversal} onChange={setReversal} evidence={available} disabled={command.isPending}
            loading={importReversal.isFetching} onLoad={previous?.reversal_review ? () => {
              void importReversal.refetch().then(({ data }) => {
                if (data) setReversal((draft) => draft.packet ? draft : initialReversalDraft(data.plan));
              });
            } : undefined} /> : null}
          {family === "reversal" && importReversal.isError ? <ApiErrorAlert error={importReversal.error} /> : null}
          {family === "recovery" && importRecovery.isError ? <ApiErrorAlert error={importRecovery.error} /> : null}
          {family === "rotation" && importPrevious.isError ? <ApiErrorAlert error={importPrevious.error} /> : null}
          {family === "leading" && importLeading.isError ? <ApiErrorAlert error={importLeading.error} /> : null}
        </> : null}
        <Field>
          <FieldLabel htmlFor="hypothesis-evidence">{action.kind === "create" ? "版本依据（可选）" : "处置依据"}</FieldLabel>
          <Select value={evidence} onValueChange={setEvidence} disabled={!available.length || command.isPending} required={action.kind !== "create"}>
            <SelectTrigger id="hypothesis-evidence" className="w-full"><SelectValue placeholder="选择来源可用的证据" /></SelectTrigger>
            <SelectContent><SelectGroup>
              {action.kind === "create" ? <SelectItem value="none">暂不登记依据</SelectItem> : null}
              {available.map((item) => <SelectItem value={item.id} key={item.id}>{item.direction === "support" ? "支持" : "反对"} · {item.title}</SelectItem>)}
            </SelectGroup></SelectContent>
          </Select>
          {source.isPending ? <LoadingState inline>正在读取证据</LoadingState> : null}
          {source.isError ? <ApiErrorAlert error={source.error} onRetry={() => void source.refetch()} /> : null}
          {source.data && !available.length ? <p className="text-sm text-muted-foreground">本页没有来源可用的证据。可以翻页或先登记证据。</p> : null}
          {source.data && (cursor || source.data.next_cursor) ? <Pager cursor={cursor} next={source.data.next_cursor} onChange={(value) => {
            setEvidence("");
            setCursor(value);
          }} disabled={command.isPending || source.isFetching} /> : null}
        </Field>
        {action.kind !== "create" ? <Field><FieldLabel htmlFor="hypothesis-reason">处置原因</FieldLabel>
          <Textarea id="hypothesis-reason" name="reason" required maxLength={1000} disabled={command.isPending} /></Field> : null}
      </FieldGroup>
      {command.isError ? <ApiErrorAlert error={command.error} /> : null}
      <Button type="submit" variant={action.kind === "falsify" ? "destructive" : "default"} className="w-fit" disabled={command.isPending || !canSave}>
        {command.isPending ? "正在保存" : action.kind === "falsify" ? "确认已证伪" : "保存假设"}
      </Button>
    </form>
  );
}
