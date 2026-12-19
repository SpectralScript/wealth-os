"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { ContentLayout } from "@/components/ui/content-layout";
import { InlineGroup } from "@/components/layout/inline-group";
import { useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRef, useState } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeading } from "@/components/ui/card";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { AccountSelect } from "@/features/portfolio/account-select";
import { fetchProposal, fetchProposals } from "@/lib/api/adjustment-proposals";
import { ApiClientError, createRequestId } from "@/lib/api/core";
import { confirmDecision, previewDecision, type DecisionCreate, type DecisionRead, type DecisionSources } from "@/lib/api/investment-decisions";
import { readOpportunity, readOpportunityQueue } from "@/lib/api/research-opportunities";
import { fetchResearchProjects } from "@/lib/api/research-projects";
import { fetchConclusions } from "@/lib/api/research-synthesis";
import { formatChinaDateTime } from "@/lib/time";

import { InvestmentDecisionEvidence, outcomeLabel, scenarioLabel } from "./investment-decision-evidence";

const none = "none";
const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
const outcomes = ["approved", "rejected", "deferred"] as const;

export function InvestmentDecisionForm({ token, owner, portfolio, account, initialProposal, initialOpportunity, replaces, onCancelReplace, onSaved }: {
  token: string; owner: string; portfolio: string; account: string; initialProposal?: string; initialOpportunity?: string;
  replaces?: DecisionRead; onCancelReplace: () => void; onSaved: (value: DecisionRead) => void;
}) {
  const stockLabel = useStockLabel();
  const [proposal, setProposal] = useState(replaces?.proposal_id ?? initialProposal);
  const [proposalCursor, setProposalCursor, proposalCursorPath] = useCursorPager();
  const [research, setResearch] = useState<{ project?: string; conclusion?: string }>({});
  const [opportunity, setOpportunity] = useState(initialOpportunity ?? "");
  const [opportunityCursor, setOpportunityCursor, opportunityCursorPath] = useCursorPager();
  const [projectCursor, setProjectCursor, projectCursorPath] = useCursorPager();
  const [conclusionCursor, setConclusionCursor, conclusionCursorPath] = useCursorPager();
  const [quantRun, setQuantRun] = useState("");
  const [outcome, setOutcome] = useState<DecisionCreate["outcome"]>();
  const [scenario, setScenario] = useState<DecisionCreate["scenario"]>();
  const [reason, setReason] = useState("");
  const request = useRef<{ body: string; key: string } | null>(null);

  const proposals = useQuery({
    queryKey: ["adjustment-proposals", owner, account, proposalCursor || null],
    queryFn: ({ signal }) => fetchProposals(token, portfolio, account, proposalCursor || null, signal),
    retry: false,
  });
  const proposalOptions = (proposals.data?.items ?? []).map((item) => ({
    id: item.id, name: `${formatChinaDateTime(item.created_at)} · ${item.id.slice(0, 8)}`,
  }));
  const selectedMissing = Boolean(proposal && !proposalOptions.some((item) => item.id === proposal));
  const linked = useQuery({
    queryKey: ["adjustment-proposal", owner, account, proposal],
    enabled: selectedMissing,
    queryFn: ({ signal }) => fetchProposal(token, portfolio, account, proposal!, signal),
    retry: false,
  });
  if (selectedMissing && linked.data) {
    proposalOptions.push({ id: linked.data.id, name: `${formatChinaDateTime(linked.data.created_at)} · ${linked.data.id.slice(0, 8)}` });
  }
  const projects = useQuery({
    queryKey: ["decision-research-projects", owner, projectCursor],
    queryFn: ({ signal }) => fetchResearchProjects(token, projectCursor, signal),
    retry: false,
  });
  const opportunities = useQuery({
    queryKey: ["decision-opportunities", owner, research.project, opportunityCursor],
    queryFn: ({ signal }) => readOpportunityQueue(token, research.project ?? "", "", opportunityCursor, signal),
    enabled: Boolean(proposal), retry: false,
  });
  const listed = opportunities.data?.items ?? [];
  const missing = Boolean(opportunity && !listed.some((row) => row.id === opportunity));
  const linkedOpportunity = useQuery({
    queryKey: ["decision-opportunity", owner, opportunity],
    queryFn: ({ signal }) => readOpportunity(token, opportunity, null, signal),
    enabled: missing && opportunities.isSuccess, retry: false,
  });
  const choices = missing && linkedOpportunity.data ? [linkedOpportunity.data, ...listed] : listed;
  const conclusions = useQuery({
    queryKey: ["decision-research-conclusions", owner, research.project, conclusionCursor],
    queryFn: ({ signal }) => fetchConclusions(token, research.project!, conclusionCursor, signal),
    enabled: Boolean(research.project),
    retry: false,
  });
  const preview = useMutation({ mutationFn: (payload: DecisionSources) => previewDecision(token, payload) });
  const submit = useMutation({
    mutationFn: (payload: DecisionCreate) => {
      const body = JSON.stringify(payload);
      if (request.current?.body !== body) request.current = { body, key: createRequestId() };
      return confirmDecision(token, payload, request.current.key);
    },
    onSuccess: onSaved,
  });
  const busy = preview.isPending || submit.isPending;
  const canPreview = Boolean(proposal && proposalOptions.some((row) => row.id === proposal))
    && (!opportunity || choices.some((row) => row.id === opportunity))
    && (!research.project || Boolean(research.conclusion)) && (!quantRun.trim() || uuid.test(quantRun.trim()));
  const evidence = preview.data;
  const allowed = evidence?.evidence.approvable_scenarios ?? [];
  const changeSource = () => {
    preview.reset();
    submit.reset();
    setOutcome(undefined);
    setScenario(undefined);
  };
  function requestPreview() {
    if (!proposal || !canPreview || busy) return;
    changeSource();
    preview.mutate({
      portfolio_id: portfolio, account_id: account, proposal_id: proposal,
      opportunity_id: opportunity || null,
      research_project_id: research.project, research_conclusion_id: research.conclusion, quant_run_id: quantRun.trim() || null,
    });
  }
  function confirm() {
    if (!evidence || !preview.variables || !outcome || !reason.trim() || busy) return;
    if (outcome === "approved" && !allowed.some((item) => item === scenario)) return;
    submit.mutate({
      ...preview.variables, evidence_hash: evidence.evidence_hash, outcome,
      scenario: outcome === "approved" ? scenario : null, reason: reason.trim(), replaces_id: replaces?.id,
    });
  }
  const scope = new URLSearchParams({ portfolio, account });
  return <>
    <Card id="decision-review-form">
      <CardHeading level={2} title={replaces ? "取代当前决定" : "核对并记录决定"} />
      <CardContent layout="stack">
        {replaces && <InlineGroup spacing="default">
          <p className="text-sm">原决定 · {replaces.id.slice(0, 8)} · {outcomeLabel[replaces.outcome]}</p>
          <Button type="button" size="sm" variant="outline" onClick={onCancelReplace} disabled={busy}>取消取代</Button>
        </InlineGroup>}
        {proposals.isPending && <LoadingState>正在读取可引用建议</LoadingState>}
        {proposals.isError && <ApiErrorAlert error={proposals.error} onRetry={() => void proposals.refetch()} />}
        {linked.isError && <ApiErrorAlert error={linked.error} onRetry={() => void linked.refetch()} />}
        {proposals.isSuccess && !proposalOptions.length && !selectedMissing && <EmptyState title="暂无可引用的调整建议"
          action={<Button asChild variant="outline"><Link href={`/decisions/proposals?${scope}`}>前往调整建议</Link></Button>}>
          请先为当前账户生成调整方案。
        </EmptyState>}
        {proposalOptions.length > 0 && <form className="flex flex-col gap-4" onSubmit={(event) => {
          event.preventDefault();
          requestPreview();
        }}>
          <FieldGroup className="grid items-start gap-4 sm:grid-cols-2">
            <ContentLayout spacing="tight">
              <AccountSelect id="decision-proposal" label="调整建议" value={proposal} options={proposalOptions}
                disabled={busy} onChange={(value) => { changeSource(); setProposal(value); }} />
              {(proposalCursor || proposals.data?.next_cursor) && <Pager label="调整建议" path={proposalCursorPath} next={proposals.data?.next_cursor ?? null}
                onChange={setProposalCursor} disabled={busy} />}
            </ContentLayout>
            <Field>
              <FieldLabel htmlFor="decision-quant">固定量化运行 ID（可选）</FieldLabel>
              <Input id="decision-quant" value={quantRun} maxLength={36} disabled={busy}
                aria-invalid={Boolean(quantRun.trim() && !uuid.test(quantRun.trim()))}
                onChange={(event) => { changeSource(); setQuantRun(event.target.value); }} />
              <FieldDescription><Link href="/tasks/runs" className="underline">在运行控制台查看固定量化结果</Link></FieldDescription>
            </Field>
            <ContentLayout spacing="tight">
              <AccountSelect id="decision-project" label="研究项目（可选）" value={research.project ?? none}
                options={[{ id: none, name: "本次不附研究结论" }, ...(projects.data?.items ?? []).map((row) => ({ id: row.id, name: row.title }))]}
                onChange={(value) => { changeSource(); setOpportunity(""); setOpportunityCursor(""); setResearch(value === none ? {} : { project: value }); setConclusionCursor(""); }} disabled={busy} />
              {(projectCursor || projects.data?.next_cursor) && <Pager label="研究项目" path={projectCursorPath} next={projects.data?.next_cursor ?? null}
                onChange={(value) => { setOpportunity(""); setOpportunityCursor(""); setResearch({}); changeSource(); setProjectCursor(value); }} disabled={busy} />}
              {projects.isError && <ApiErrorAlert error={projects.error} onRetry={() => void projects.refetch()} />}
            </ContentLayout>
            <ContentLayout spacing="tight">
              <AccountSelect id="decision-opportunity" label="研究机会（可选）" value={opportunity || none}
                options={[{ id: none, name: "不关联机会" }, ...choices.map((row) => ({
                  id: row.id, name: `${stockLabel(row.symbol)} · ${row.headline} · 第 ${row.revision} 版`,
                }))]}
                onChange={(id) => { changeSource(); setOpportunity(id === none ? "" : id); }}
                disabled={busy || !proposal || opportunities.isPending} />
              {(opportunityCursor || opportunities.data?.next_cursor) && <Pager label="研究机会" path={opportunityCursorPath}
                next={opportunities.data?.next_cursor ?? null} disabled={busy}
                onChange={(value) => { changeSource(); setOpportunity(""); setOpportunityCursor(value); }} />}
              {missing && linkedOpportunity.isFetching && <LoadingState>正在核对引用的研究机会</LoadingState>}
              {linkedOpportunity.isError && <ApiErrorAlert error={linkedOpportunity.error} onRetry={() => void linkedOpportunity.refetch()} />}
              {opportunities.isError && <ApiErrorAlert error={opportunities.error} onRetry={() => void opportunities.refetch()} />}
            </ContentLayout>
            {research.project && <ContentLayout spacing="tight">
              <AccountSelect id="decision-conclusion" label="获批结论版本" value={research.conclusion}
                options={(conclusions.data?.items ?? []).filter((row) => row.status === "approved").map((row) => ({
                  id: row.id, name: `${row.title} · 第 ${row.version} 版`,
                }))}
                onChange={(value) => { changeSource(); setResearch({ project: research.project, conclusion: value }); }} disabled={busy} />
              {conclusions.isPending && <LoadingState>正在读取研究结论</LoadingState>}
              {conclusions.isSuccess && !conclusions.data.items.some((row) => row.status === "approved") &&
                <p className="text-sm text-muted-foreground">该页暂无获批结论版本。</p>}
              {(conclusionCursor || conclusions.data?.next_cursor) && <Pager label="研究结论" path={conclusionCursorPath} next={conclusions.data?.next_cursor ?? null}
                onChange={(value) => { setResearch({ project: research.project }); changeSource(); setConclusionCursor(value); }} disabled={busy} />}
              {conclusions.isError && <ApiErrorAlert error={conclusions.error} onRetry={() => void conclusions.refetch()} />}
            </ContentLayout>}
          </FieldGroup>
          <div><Button type="submit" disabled={busy || !canPreview}>{preview.isPending ? "正在核对…" : "预览决定证据"}</Button></div>
        </form>}
        {preview.isError && <ApiErrorAlert error={preview.error} onRetry={requestPreview} />}
      </CardContent>
    </Card>
    {evidence && <>
      <InvestmentDecisionEvidence preview={evidence} />
      <Card>
        <CardHeading level={2} title="确认人工决定" />
        <CardContent>
          <form className="flex flex-col gap-4" onSubmit={(event) => { event.preventDefault(); confirm(); }}>
            <FieldGroup layout="pair">
              <AccountSelect id="decision-outcome" label="人工选择" disabled={busy} value={outcome}
                options={outcomes.filter((value) => value !== "approved" || allowed.length > 0).map((value) => ({ id: value, name: outcomeLabel[value] }))}
                onChange={(value) => { const chosen = outcomes.find((item) => item === value); setOutcome(chosen); setScenario(chosen === "approved" && allowed.length === 1 ? allowed[0] : undefined); }} />
              {outcome === "approved" && <AccountSelect id="decision-scenario" label="接受方案" disabled={busy} value={scenario ?? undefined}
                options={allowed.map((id) => ({ id, name: scenarioLabel[id] }))}
                onChange={(value) => setScenario(allowed.find((item) => item === value))} />}
              <Field className="sm:col-span-2">
                <FieldLabel htmlFor="decision-reason">决定理由</FieldLabel>
                <Textarea id="decision-reason" value={reason} maxLength={1000} required disabled={busy}
                  onChange={(event) => setReason(event.target.value)} />
              </Field>
            </FieldGroup>
            {!allowed.length && <p role="status" className="text-sm text-muted-foreground">当前没有可接受方案，可记录拒绝或推迟。</p>}
            {submit.isError && <ApiErrorAlert error={submit.error} onRetry={confirm} />}
            {submit.error instanceof ApiClientError && submit.error.status === 409 &&
              <div><Button type="button" variant="outline" onClick={requestPreview}>重新预览证据</Button></div>}
            <div><Button type="submit" disabled={busy || !reason.trim() || !outcome || (outcome === "approved" && !scenario)}>
              {submit.isPending ? "正在记录…" : replaces ? "确认并取代原决定" : "确认并保存决定"}
            </Button></div>
          </form>
        </CardContent>
      </Card>
    </>}
  </>;
}
