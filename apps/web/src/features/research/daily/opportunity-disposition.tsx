import { useInfiniteQuery, useMutation, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useId, useState, type FormEvent } from "react";

import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Field, FieldDescription, FieldGroup, FieldLabel, FieldLegend, FieldSet } from "@/components/ui/field";
import { Textarea } from "@/components/ui/textarea";
import { fetchAdvantageStudies } from "@/lib/api/advantage-research";
import { createRequestId } from "@/lib/api/core";
import { fetchHoldingStudies, fetchHoldingStudy } from "@/lib/api/holding-research";
import { type Opportunity, type OpportunityDraft } from "@/lib/api/research-opportunities";
import { transitionOpportunity } from "@/lib/api/research-opportunities";
import { fetchActualAccounts, fetchActualPortfolios } from "@/lib/api/portfolio-opening";
import { fetchPortfolioRisks } from "@/lib/api/portfolio-risks";
import { fetchProtectionStudies } from "@/lib/api/protection-research";
import { fetchResearchEvidencePage } from "@/lib/api/research-judgments";
import { fetchConclusions } from "@/lib/api/research-synthesis";
import { fetchStrategyDirectory } from "@/lib/api/strategy-versions";
import { formatChinaDateTime } from "@/lib/time";

import { Choice, type SelectOption } from "./opportunity-choice";
import { opportunityStates, type DailyAccess } from "./opportunity-labels";

type Links = OpportunityDraft["links"];

export function OpportunityDispositionForm({ card, access, onSaved }: {
  card: Opportunity; access: DailyAccess; onSaved: (value: Opportunity) => void;
}) {
  const id = useId();
  const [target, setTarget] = useState(card.state);
  const [links, setLinks] = useState(card.links);
  const [key, setKey] = useState(createRequestId);
  const project = `/research/projects/${card.project_id}`;
  const scope = [access.owner, card.project_id];
  const review = ["confirming", "review", "paper"].includes(card.state) || ["confirming", "review", "paper"].includes(target);
  const attribution = target === "reviewed";
  const holding = target === "monitoring" || Boolean(card.links.holding);
  const facts = usePages(["daily-facts", ...scope], (cursor, signal) =>
    fetchResearchEvidencePage(access.token, card.project_id, cursor, signal), review || attribution);
  const conclusions = usePages(["daily-conclusions", ...scope], (cursor, signal) =>
    fetchConclusions(access.token, card.project_id, cursor, signal), review || attribution);
  const advantage = usePages(["daily-advantage", ...scope], (cursor, signal) =>
    fetchAdvantageStudies(access.token, card.project_id, cursor, signal), review);
  const versions = useInfiniteQuery({
    queryKey: ["daily-strategy-versions", access.owner], initialPageParam: 0, enabled: review, retry: false,
    queryFn: ({ pageParam, signal }) => fetchStrategyDirectory(access.token, pageParam, signal),
    getNextPageParam: (page) => page.next_offset ?? undefined,
  });
  const factOptions = facts.data?.pages.flatMap((page) => page.items.filter((item) => item.category === "fact" &&
    item.source.state === "available").map((item) => ({ id: item.id, label: item.title }))) ?? [];
  const conclusionOptions = conclusions.data?.pages.flatMap((page) => page.items
    .filter((item) => item.status === "approved" && item.hypothesis_id === card.original.hypothesis_id)
    .map((item) => ({ id: item.id, label: `${item.title} · 第 ${item.version} 版` }))) ?? [];
  const advantageOptions = advantage.data?.pages.flatMap((page) => page.items.filter((item) =>
    item.plan.kind === "edge" && item.plan.strategy === card.primary && item.origin === "project_evidence")
    .map((item) => ({ id: item.id, label: item.title }))) ?? [];
  const versionOptions = versions.data?.pages.flatMap((page) => page.items.map((item) => ({
    id: item.id, label: `${item.receipt.reference.name} · ${item.receipt.reference.version}`,
  }))) ?? [];
  const save = useMutation({
    mutationFn: (command: OpportunityDraft) => transitionOpportunity(access.token, card.id, command, key),
    onSuccess: onSaved,
  });

  function update<K extends keyof Links>(field: K, value: Links[K]) {
    setLinks((previous) => ({ ...previous, [field]: value }));
    setKey(createRequestId());
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const reason = String(new FormData(event.currentTarget).get("reason") ?? "").trim();
    if (!reason || save.isPending || (target === "monitoring" && !links.holding)) return;
    save.mutate({ target, links, reason, expected_revision: card.revision });
  }

  const linkedFacts = links.facts ?? [];
  return <form className="flex flex-col gap-4 rounded-md border p-3" onSubmit={submit} onChange={() => setKey(createRequestId())}>
    <Picker label="更新后的状态" value={target} options={[card.state, ...card.transitions].map((state) => ({
      id: state, label: state === card.state ? `保持现状 · ${opportunityStates[state]}` : opportunityStates[state],
    }))} change={(value) => { setTarget(value as OpportunityDraft["target"]); setKey(createRequestId()); }} disabled={save.isPending} />
    {review && <FieldSet disabled={save.isPending} className="gap-3">
      <FieldLegend variant="label" className="text-sm font-semibold">关联审核依据</FieldLegend>
      <FieldGroup className="grid gap-3 sm:grid-cols-2">
        <Picker label="策略版本" value={links.strategy_version_id} options={versionOptions} clear
        disabled={card.holds_paper_slot || Boolean(card.links.holding)} change={(value) => update("strategy_version_id", value || null)} />
        <Picker label="条件优势研究" value={links.edge_study_id} options={advantageOptions} clear
          change={(value) => update("edge_study_id", value || null)} />
        <Picker label="右侧确认依据" value={links.confirmation_id} options={factOptions} clear
          disabled={card.holds_paper_slot || Boolean(card.links.holding)}
          change={(value) => update("confirmation_id", value || null)} />
        <Picker label="模拟成交可行性依据" value={links.execution_id} options={factOptions} clear
          change={(value) => update("execution_id", value || null)} />
        <Picker label="历史收益与尾部风险结论" value={links.return_conclusion_id} options={conclusionOptions} clear
          change={(value) => update("return_conclusion_id", value || null)} />
        <Picker label="人工风险审核结论" value={links.human_risk_conclusion_id} options={conclusionOptions} clear
          change={(value) => update("human_risk_conclusion_id", value || null)} />
      </FieldGroup>
      <FieldSet className="grid gap-2">
        <FieldLegend variant="label" className="mb-1 text-sm font-medium">经营、产业和事件依据 · {linkedFacts.length}/8</FieldLegend>
        {linkedFacts.map((fact) => <Field orientation="horizontal" className="gap-2" key={fact}>
          <Checkbox id={`${id}-fact-${fact}`} checked onCheckedChange={() => update("facts", linkedFacts.filter((item) => item !== fact))} />
          <FieldLabel htmlFor={`${id}-fact-${fact}`}>{factOptions.find((item) => item.id === fact)?.label ?? "已关联的依据"}</FieldLabel>
        </Field>)}
        {linkedFacts.length < 8 && <Picker label="添加可核实的事实证据" value="" options={factOptions.filter((item) => !linkedFacts.includes(item.id))}
          change={(value) => update("facts", [...linkedFacts, value])} />}
      </FieldSet>
      <More label="查看更多事实证据" query={facts} />
      <More label="读取更多结论" query={conclusions} />
      <More label="读取更多条件优势研究" query={advantage} />
      <More label="读取更多策略版本" query={versions} />
      <RiskPicker access={access} value={links.risk} change={(value) => update("risk", value)} />
      <p className="flex flex-wrap gap-3 text-sm">
        <Link className="underline underline-offset-4" href={`${project}#conclusions`}>项目证据与人工复核</Link>
        <Link className="underline underline-offset-4" href="/risk/exposures">固定风险评估</Link>
      </p>
    </FieldSet>}
    {holding && <HoldingPicker access={access} card={card} value={links.holding} change={(value) => update("holding", value)} disabled={save.isPending} />}
    {attribution && <FieldSet disabled={save.isPending} className="gap-3">
      <FieldLegend variant="label" className="text-sm font-semibold">独立复盘依据</FieldLegend>
      <Picker label="归因复核结论" value={links.attribution_conclusion_id} options={conclusionOptions} clear
        change={(value) => update("attribution_conclusion_id", value || null)} />
      <Picker label="复盘依据" value={links.attribution_evidence_id} options={factOptions} clear
        change={(value) => update("attribution_evidence_id", value || null)} />
      <More label="查看更多事实证据" query={facts} />
      <More label="读取更多结论" query={conclusions} />
    </FieldSet>}
    <Field><FieldLabel htmlFor={`${id}-reason`}>更新理由</FieldLabel>
      <Textarea id={`${id}-reason`} name="reason" required maxLength={1000} disabled={save.isPending} />
      <FieldDescription>随当前证据状态记入历史。</FieldDescription>
    </Field>
    {save.isError && <ApiErrorAlert error={save.error} />}
    <Button className="self-start" type="submit" disabled={save.isPending || (target === "monitoring" && !links.holding)}>
      {save.isPending ? "正在保存" : "保存更新"}
    </Button>
  </form>;
}

function RiskPicker({ access, value, change }: {
  access: DailyAccess; value?: Links["risk"]; change: (value: Links["risk"]) => void;
}) {
  const [portfolio, setPortfolio] = useState(value?.portfolio_id ?? "");
  const [account, setAccount] = useState(value?.account_id ?? "");
  const portfolios = useQuery({ queryKey: ["actual-portfolios", access.owner], retry: false,
    queryFn: ({ signal }) => fetchActualPortfolios(access.token, signal) });
  const accounts = useQuery({ queryKey: ["actual-accounts", access.owner, portfolio], enabled: Boolean(portfolio), retry: false,
    queryFn: ({ signal }) => fetchActualAccounts(access.token, portfolio, signal) });
  const reports = usePages(["daily-risk", access.owner, portfolio, account], (cursor, signal) =>
    fetchPortfolioRisks(access.token, portfolio, account, cursor || null, signal), Boolean(portfolio && account));
  return <div className="grid gap-3 rounded-md border p-3 sm:grid-cols-3">
    <Picker label="风险评估组合" value={portfolio} options={(portfolios.data ?? []).map((row) => ({ id: row.id, label: row.name }))}
      change={(next) => { setPortfolio(next); setAccount(""); change(null); }} clear />
    <Picker label="组合账户" value={account} options={(accounts.data ?? []).map((row) => ({ id: row.id, label: row.name }))}
      change={(next) => { setAccount(next); change(null); }} disabled={!portfolio} clear />
    <Picker label="固定风险评估" value={value?.assessment_id} clear disabled={!account}
      options={reports.data?.pages.flatMap((page) => page.items.map((row) => ({
        id: row.id, label: `${formatChinaDateTime(row.valued_at)} 估值 · ${formatChinaDateTime(row.created_at)} 记录`,
      }))) ?? []} change={(assessment_id) => change(assessment_id ? { portfolio_id: portfolio, account_id: account, assessment_id } : null)} />
    {portfolios.isError && <ApiErrorAlert error={portfolios.error} onRetry={() => void portfolios.refetch()} />}
    {accounts.isError && <ApiErrorAlert error={accounts.error} onRetry={() => void accounts.refetch()} />}
    <More label="读取更多固定评估" query={reports} />
  </div>;
}

function HoldingPicker({ access, card, value, change, disabled }: {
  access: DailyAccess; card: Opportunity; value?: Links["holding"]; change: (value: Links["holding"]) => void; disabled: boolean;
}) {
  const id = card.project_id;
  const [study, setStudy] = useState(value?.study_id ?? "");
  const arm = card.original.planned_protection_arm;
  const locked = Boolean(card.links.holding);
  const studies = usePages(["daily-holding", access.owner, id], (cursor, signal) =>
    fetchHoldingStudies(access.token, id, cursor, signal), true);
  const detail = useQuery({
    queryKey: ["daily-holding-detail", access.owner, id, study], enabled: Boolean(study), retry: false,
    queryFn: ({ signal }) => fetchHoldingStudy(access.token, id, study, signal),
  });
  const protection = usePages(["daily-protection", access.owner, id, study], (cursor, signal) =>
    fetchProtectionStudies(access.token, id, study, cursor, signal), Boolean(study && arm));
  return <FieldSet disabled={disabled} className="gap-3">
    <FieldLegend variant="label" className="text-sm font-semibold">持有研究回放</FieldLegend>
    <FieldGroup className="grid gap-3 sm:grid-cols-2">
      <Picker label="前向持有研究" value={study} options={studies.data?.pages.flatMap((page) => page.items.filter((row) =>
        row.design === "prospective" && row.strategy === card.primary && row.hypothesis_id === card.original.hypothesis_id)
        .map((row) => ({ id: row.id, label: row.title }))) ?? []} disabled={locked} clear
        change={(next) => { setStudy(next); change(null); }} />
      <Picker label="本证券模拟入场案例" value={value?.case_id} options={detail.data?.report?.cases
        .filter((row) => row.symbol === card.symbol && row.entry)
        .map((row) => ({ id: row.case_id, label: row.case_id })) ?? []} disabled={locked || !study} clear
        change={(case_id) => change(case_id ? { case_id, study_id: study } : null)} />
      {arm && <Picker label={`退出研究 · ${arm}`} value={value?.protection_id} options={protection.data?.pages.flatMap((page) =>
        page.items.filter((row) => row.origin !== "synthetic").map((row) => ({ id: row.id, label: row.title }))) ?? []}
        disabled={!value || Boolean(card.links.holding?.protection_id)} clear
        change={(next) => value && change({ ...value, protection_id: next || null, protection_arm: next ? arm : null })} />}
    </FieldGroup>
    {detail.isError && <ApiErrorAlert error={detail.error} onRetry={() => void detail.refetch()} />}
    <More label="读取更多持有研究" query={studies} />
    <More label="读取更多退出研究" query={protection} />
    <Link className="text-sm underline underline-offset-4" href={`/research/projects/${id}#holding-studies`}>查看项目中的持有与退出研究</Link>
  </FieldSet>;
}

function Picker({ label, value, options, change, clear, disabled }: {
  label: string; value?: string | null; options: SelectOption[]; change: (value: string) => void; clear?: boolean; disabled?: boolean;
}) {
  const id = useId();
  const available = value && !options.some((row) => row.id === value) ? [{ id: value, label: "已关联记录" }, ...options] : options;
  return <Field><FieldLabel htmlFor={id}>{label}</FieldLabel>
    <Choice id={id} value={value ?? ""} options={available} placeholder={options.length ? "选择记录" : "暂无可选记录"}
      onChange={change} clear={clear} disabled={disabled || !available.length} />
  </Field>;
}

function usePages<T extends { next_cursor?: string | null }>(
  key: string[], load: (cursor: string, signal: AbortSignal) => Promise<T>, enabled: boolean,
) {
  return useInfiniteQuery({ queryKey: key, queryFn: ({ pageParam, signal }) => load(pageParam, signal),
    initialPageParam: "", getNextPageParam: (page) => page.next_cursor ?? undefined, retry: false, enabled });
}

function More({ label, query }: { label: string; query: {
  isError: boolean; error: Error | null; hasNextPage: boolean; isFetchingNextPage: boolean; fetchNextPage: () => unknown; refetch: () => unknown;
} }) {
  if (query.isError) return <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />;
  return query.hasNextPage ? <Button type="button" size="sm" variant="outline" disabled={query.isFetchingNextPage}
    onClick={() => void query.fetchNextPage()}>{label}</Button> : null;
}
