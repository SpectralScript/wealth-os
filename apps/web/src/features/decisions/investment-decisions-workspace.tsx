"use client";

import { DetailFlow } from "@/components/layout/detail-flow";
import { TextareaField } from "@/components/ui/input-field";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRef, useState } from "react";

import { FactGrid } from "@/components/ui/fact-grid";
import { InlineGroup } from "@/components/layout/inline-group";
import { useAccountScope } from "@/features/portfolio/use-account-scope";
import { AccountScopePanel } from "@/features/portfolio/account-scope-panel";
import { WorkspacePage } from "@/components/layout/workspace-page";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardHeading, CardTitle } from "@/components/ui/card";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { createRequestId } from "@/lib/api/core";
import { fetchDecision, fetchDecisions, withdrawDecision, type DecisionRead } from "@/lib/api/investment-decisions";
import { formatChinaDateTime } from "@/lib/time";

import { InvestmentDecisionEvidence, lifecycleLabel, outcomeLabel, scenarioLabel } from "./investment-decision-evidence";
import { InvestmentDecisionForm } from "./investment-decision-form";

type Selection = { opportunity?: string; portfolio?: string; account?: string; proposal?: string; decision?: string };
type Access = { token: string; owner: string; canWrite: boolean };

export function InvestmentDecisionsWorkspace({ initial }: { initial: Selection }) {
  const session = useSession();
  if (session.status === "loading") return <LoadingState>正在恢复登录状态</LoadingState>;
  if (!session.user || !session.accessToken) return <LoginRequiredState>登录后查看本人的投资决定。</LoginRequiredState>;
  const roles = [...session.user.roles].sort();
  const access = { token: session.accessToken, owner: `${session.user.id}:${roles.join(",")}`,
    canWrite: roles.includes("admin") || roles.includes("trader") };
  return <Workspace key={JSON.stringify([access.owner, initial])} initial={initial} access={access} />;
}

function Workspace({ initial, access }: { initial: Selection; access: Access }) {
  const [selection, setSelection] = useState(initial);
  const accountScope = useAccountScope(access, selection);
  const { portfolio, account } = accountScope;
  return <WorkspacePage title="决策记录" description="记录采纳、拒绝或暂缓调整的理由，供后续复盘核对。">
    <AccountScopePanel current="/decisions/records" prefix="decision" scope={accountScope}
      selection={selection} onChange={setSelection}>
      <EmptyState title="暂无真实组合"
        action={<Button asChild variant="outline"><Link href="/portfolio/accounts">前往组合账户</Link></Button>}>
        先登记真实账户与调整建议。
      </EmptyState>
    </AccountScopePanel>
    {portfolio && account && <AccountDecisions key={account.id} access={access} portfolio={portfolio.id}
      account={account.id} initial={selection} />}
  </WorkspacePage>;
}

function AccountDecisions({ access, portfolio, account, initial }: {
  access: Access; portfolio: string; account: string; initial: Selection;
}) {
  const client = useQueryClient();
  const [selected, setSelected] = useState(initial.decision);
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const [replace, setReplace] = useState<DecisionRead>();
  const [formVersion, setFormVersion] = useState(0);
  const historyKey = ["investment-decisions", access.owner, account];
  const detailKey = ["investment-decision", access.owner, account];
  const history = useQuery({
    queryKey: [...historyKey, cursor],
    queryFn: ({ signal }) => fetchDecisions(access.token, portfolio, account, cursor, signal), retry: false,
  });
  const detail = useQuery({
    queryKey: [...detailKey, selected],
    queryFn: ({ signal }) => fetchDecision(access.token, portfolio, account, selected!, signal),
    enabled: Boolean(selected), retry: false,
  });
  function save(record: DecisionRead) {
    client.setQueryData([...detailKey, record.id], record);
    setSelected(record.id);
    setCursor("");
    void client.invalidateQueries({ queryKey: historyKey });
    if (record.replaces_id) void client.invalidateQueries({ queryKey: [...detailKey, record.replaces_id] });
  }
  function setReplacement(record: DecisionRead) {
    setReplace(record);
    requestAnimationFrame(() => {
      const form = document.getElementById("decision-review-form");
      form?.scrollIntoView({ block: "start" });
      document.getElementById("decision-proposal")?.focus({ preventScroll: true });
    });
  }
  return <>
    {access.canWrite ? <InvestmentDecisionForm key={`${formVersion}:${replace?.id ?? ""}`} token={access.token}
      owner={access.owner} portfolio={portfolio} account={account} initialProposal={initial.proposal}
      initialOpportunity={formVersion === 0 && !replace ? initial.opportunity : undefined}
      replaces={replace} onCancelReplace={() => setReplace(undefined)} onSaved={(record) => {
        save(record);
        setReplace(undefined);
        setFormVersion((value) => value + 1);
        requestAnimationFrame(() => {
          const heading = document.getElementById("confirmed-decision-title");
          heading?.scrollIntoView({ block: "center" });
          heading?.focus({ preventScroll: true });
        });
      }} /> : <p className="text-sm text-muted-foreground">当前角色可查阅本人账户的决定历史。</p>}
    <DetailFlow title={detail.data ? "决定 · " + formatChinaDateTime(detail.data.confirmed_at) : "决定详情"} backLabel="返回决定历史" onBack={() => setSelected(undefined)}
      detail={selected ? <>
    {selected && detail.isPending && <LoadingState>正在读取冻结决定</LoadingState>}
    {detail.isError && <ApiErrorAlert error={detail.error} onRetry={() => void detail.refetch()} />}
    {detail.data && <DecisionRecord key={detail.data.id} record={detail.data} access={access}
      onPick={setSelected} onReplace={() => setReplacement(detail.data)} onSaved={save} />}
      </> : null}>
    {history.isPending && <LoadingState>正在读取决定历史</LoadingState>}
    {history.isError && <ApiErrorAlert error={history.error} onRetry={() => void history.refetch()} />}
    {history.data && <Card>
      <CardHeading level={2} title="决定历史" />
      <CardContent className="flex flex-col items-start gap-3">
        {history.data.items.length === 0 && <p className="text-sm text-muted-foreground">暂无正式决定。</p>}
        {history.data.items.map((item) => <Button type="button" key={item.id}
          variant={selected === item.id ? "secondary" : "outline"} aria-pressed={selected === item.id}
          onClick={() => setSelected(item.id)} className="h-auto max-w-full whitespace-normal text-left">
          {formatChinaDateTime(item.confirmed_at)} · {outcomeLabel[item.outcome]} · {lifecycleLabel[item.lifecycle]} · {item.id.slice(0, 8)}
        </Button>)}
        {(cursor || history.data.next_cursor) && <Pager label="决策记录" path={cursorPath} next={history.data.next_cursor ?? null} disabled={history.isFetching} onChange={setCursor} />}
      </CardContent>
    </Card>}
    </DetailFlow>
  </>;
}

function DecisionRecord({ record, access, onPick, onReplace, onSaved }: {
  record: DecisionRead; access: Access; onPick: (id: string) => void; onReplace: () => void;
  onSaved: (value: DecisionRead) => void;
}) {
  const [withdrawing, setWithdrawing] = useState(false);
  const [reason, setReason] = useState("");
  const request = useRef<{ reason: string; key: string } | null>(null);
  const { portfolio_id: portfolio, account_id: account } = record.evidence;
  const withdrawal = useMutation({
    mutationFn: (value: string) => {
      if (request.current?.reason !== value) request.current = { reason: value, key: createRequestId() };
      return withdrawDecision(access.token, portfolio, account, record.id,
        { evidence_hash: record.evidence_hash, reason: value }, request.current.key);
    },
    onSuccess: (value) => { setWithdrawing(false); onSaved(value); },
  });
  const links = new URLSearchParams({ portfolio, account });
  const { replaces_id: prior, replaced_by_id: successor } = record;
  return <>
    <Card id="confirmed-decision">
      <CardHeader><InlineGroup>
        <CardTitle asChild><h2 id="confirmed-decision-title" tabIndex={-1}>正式投资决定</h2></CardTitle>
        <Badge>{outcomeLabel[record.outcome]}</Badge>
        <Badge variant="outline">{lifecycleLabel[record.lifecycle]}</Badge>
      </InlineGroup></CardHeader>
      <CardContent layout="stack">
        <FactGrid columns={2} className="gap-3 text-sm">
          <div><dt className="text-muted-foreground">本人确认时间</dt><dd>{formatChinaDateTime(record.confirmed_at)}</dd></div>
          {record.scenario && <div><dt className="text-muted-foreground">接受方案</dt><dd>{scenarioLabel[record.scenario]}</dd></div>}
          <div className="sm:col-span-2"><dt className="text-muted-foreground">决定理由</dt>
            <dd className="whitespace-pre-wrap break-words">{record.reason}</dd></div>
          {record.retired_at && <div><dt className="text-muted-foreground">更新状态时间</dt><dd>{formatChinaDateTime(record.retired_at)}</dd></div>}
          {record.withdrawal_reason && <div className="sm:col-span-2"><dt className="text-muted-foreground">撤回理由</dt>
            <dd className="whitespace-pre-wrap break-words">{record.withdrawal_reason}</dd></div>}
        </FactGrid>
        <InlineGroup align="stretch">
          <Button asChild variant="outline" size="sm"><Link href={`/reviews/decisions?${links}&decision=${record.id}`}>核验结果与复盘</Link></Button>
          <Button asChild variant="outline" size="sm"><Link href={`/decisions/records?${links}&decision=${record.id}#confirmed-decision`}>决定固定链接</Link></Button>
          {prior && <Button asChild variant="outline" size="sm"><Link href={`/decisions/records?${links}&decision=${prior}#confirmed-decision`}
            onNavigate={() => onPick(prior)}>查看原决定</Link></Button>}
          {successor && <Button asChild variant="outline" size="sm"><Link href={`/decisions/records?${links}&decision=${successor}#confirmed-decision`}
            onNavigate={() => onPick(successor)}>查看后继决定</Link></Button>}
          {access.canWrite && record.lifecycle === "current" && <>
            <Button type="button" variant="outline" size="sm" onClick={onReplace} disabled={withdrawal.isPending}>发起取代</Button>
            <Button type="button" variant="outline" size="sm" onClick={() => setWithdrawing((value) => !value)}
              aria-expanded={withdrawing} disabled={withdrawal.isPending}>撤回决定</Button>
          </>}
        </InlineGroup>
        {withdrawing && record.lifecycle === "current" && <form className="flex flex-col items-start gap-3"
          onSubmit={(event) => { event.preventDefault(); if (reason.trim() && !withdrawal.isPending) withdrawal.mutate(reason.trim()); }}>
          <FieldGroup><TextareaField label="撤回理由" id="decision-withdraw-reason" value={reason} maxLength={1000} required disabled={withdrawal.isPending}
            onChange={(event) => setReason(event.target.value)} /></FieldGroup>
          {withdrawal.isError && <ApiErrorAlert error={withdrawal.error} />}
          <Button variant="destructive" type="submit" disabled={!reason.trim() || withdrawal.isPending}>确认撤回</Button>
        </form>}
      </CardContent>
    </Card>
    <InvestmentDecisionEvidence preview={record} anchor="decision-history-proposal" />
  </>;
}
