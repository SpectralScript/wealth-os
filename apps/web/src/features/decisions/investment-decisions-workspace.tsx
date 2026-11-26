"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRef, useState } from "react";

import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Pager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Textarea } from "@/components/ui/textarea";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { AccountSelect } from "@/features/portfolio/account-select";
import { createRequestId } from "@/lib/api/core";
import { fetchDecision, fetchDecisions, withdrawDecision, type DecisionRead } from "@/lib/api/investment-decisions";
import { fetchActualAccounts, fetchActualPortfolios } from "@/lib/api/portfolio-opening";
import { formatChinaDateTime } from "@/lib/time";

import { InvestmentDecisionEvidence, lifecycleLabel, outcomeLabel, scenarioLabel } from "./investment-decision-evidence";
import { InvestmentDecisionForm } from "./investment-decision-form";

type Selection = { portfolio?: string; account?: string; proposal?: string; decision?: string };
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
  const portfolios = useQuery({
    queryKey: ["actual-portfolios", access.owner],
    queryFn: ({ signal }) => fetchActualPortfolios(access.token, signal),
    retry: false,
  });
  const portfolioOptions = portfolios.data ?? [];
  const portfolio = selection.portfolio ? portfolioOptions.find((row) => row.id === selection.portfolio) : portfolioOptions[0];
  const accounts = useQuery({
    queryKey: ["actual-accounts", access.owner, portfolio?.id],
    queryFn: ({ signal }) => fetchActualAccounts(access.token, portfolio!.id, signal),
    enabled: Boolean(portfolio), retry: false,
  });
  const accountOptions = accounts.data ?? [];
  const account = selection.account ? accountOptions.find((row) => row.id === selection.account) : accountOptions[0];
  return <PageStack>
    <PageIntroCard title="决定记录" description="核对调整候选与证据，记录本人接受、拒绝或推迟的理由。" />
    {portfolios.isPending && <LoadingState>正在读取真实组合</LoadingState>}
    {portfolios.isError && <ApiErrorAlert error={portfolios.error} onRetry={() => void portfolios.refetch()} />}
    {portfolios.isSuccess && !portfolioOptions.length && <EmptyState title="暂无真实组合"
      action={<Button asChild variant="outline"><Link href="/portfolio/accounts">前往组合账户</Link></Button>}>
      先登记真实账户与调整建议。
    </EmptyState>}
    {portfolioOptions.length > 0 && <Card><CardContent>
      <FieldGroup className="grid gap-4 sm:grid-cols-2">
        <AccountSelect id="decision-portfolio" label="真实组合" value={portfolio?.id} options={portfolioOptions}
          onChange={(id) => setSelection({ portfolio: id })} />
        <AccountSelect id="decision-account" label="真实账户" value={account?.id} options={accountOptions}
          onChange={(id) => setSelection({ portfolio: portfolio?.id, account: id })} />
      </FieldGroup>
    </CardContent></Card>}
    {portfolio && accounts.isPending && <LoadingState>正在读取真实账户</LoadingState>}
    {portfolio && accounts.isError && <ApiErrorAlert error={accounts.error} onRetry={() => void accounts.refetch()} />}
    {((portfolios.isSuccess && selection.portfolio && !portfolio) || (accounts.isSuccess && !account))
      && portfolioOptions.length > 0 && <EmptyState title="所选账户不可用">请选择本人真实账户。</EmptyState>}
    {portfolio && account && <AccountDecisions key={account.id} access={access} portfolio={portfolio.id}
      account={account.id} initial={selection} />}
  </PageStack>;
}

function AccountDecisions({ access, portfolio, account, initial }: {
  access: Access; portfolio: string; account: string; initial: Selection;
}) {
  const client = useQueryClient();
  const [selected, setSelected] = useState(initial.decision);
  const [cursor, setCursor] = useState("");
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
    {selected && detail.isPending && <LoadingState>正在读取冻结决定</LoadingState>}
    {detail.isError && <ApiErrorAlert error={detail.error} onRetry={() => void detail.refetch()} />}
    {detail.data && <DecisionRecord key={detail.data.id} record={detail.data} access={access}
      onPick={setSelected} onReplace={() => setReplacement(detail.data)} onSaved={save} />}
    {history.isPending && <LoadingState>正在读取决定历史</LoadingState>}
    {history.isError && <ApiErrorAlert error={history.error} onRetry={() => void history.refetch()} />}
    {history.data && <Card>
      <CardHeader><CardTitle asChild><h2>决定历史</h2></CardTitle></CardHeader>
      <CardContent className="flex flex-col items-start gap-3">
        {history.data.items.length === 0 && <p className="text-sm text-muted-foreground">暂无正式决定。</p>}
        {history.data.items.map((item) => <Button type="button" key={item.id}
          variant={selected === item.id ? "secondary" : "outline"} aria-pressed={selected === item.id}
          onClick={() => setSelected(item.id)} className="h-auto max-w-full whitespace-normal text-left">
          {formatChinaDateTime(item.confirmed_at)} · {outcomeLabel[item.outcome]} · {lifecycleLabel[item.lifecycle]} · {item.id.slice(0, 8)}
        </Button>)}
        {(cursor || history.data.next_cursor) && <Pager cursor={cursor} next={history.data.next_cursor ?? null} onChange={setCursor} />}
      </CardContent>
    </Card>}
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
      <CardHeader><div className="flex flex-wrap items-center gap-2">
        <CardTitle asChild><h2 id="confirmed-decision-title" tabIndex={-1}>正式投资决定</h2></CardTitle>
        <Badge>{outcomeLabel[record.outcome]}</Badge>
        <Badge variant="outline">{lifecycleLabel[record.lifecycle]}</Badge>
      </div></CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-4">
        <dl className="grid gap-3 text-sm sm:grid-cols-2">
          <div><dt className="text-muted-foreground">本人确认时间</dt><dd>{formatChinaDateTime(record.confirmed_at)}</dd></div>
          {record.scenario && <div><dt className="text-muted-foreground">接受方案</dt><dd>{scenarioLabel[record.scenario]}</dd></div>}
          <div className="sm:col-span-2"><dt className="text-muted-foreground">决定理由</dt>
            <dd className="whitespace-pre-wrap break-words">{record.reason}</dd></div>
          {record.retired_at && <div><dt className="text-muted-foreground">处置时间</dt><dd>{formatChinaDateTime(record.retired_at)}</dd></div>}
          {record.withdrawal_reason && <div className="sm:col-span-2"><dt className="text-muted-foreground">撤回理由</dt>
            <dd className="whitespace-pre-wrap break-words">{record.withdrawal_reason}</dd></div>}
        </dl>
        <div className="flex flex-wrap gap-2">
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
        </div>
        {withdrawing && record.lifecycle === "current" && <form className="flex flex-col items-start gap-3"
          onSubmit={(event) => { event.preventDefault(); if (reason.trim() && !withdrawal.isPending) withdrawal.mutate(reason.trim()); }}>
          <FieldGroup><Field><FieldLabel htmlFor="decision-withdraw-reason">撤回理由</FieldLabel>
            <Textarea id="decision-withdraw-reason" value={reason} maxLength={1000} required disabled={withdrawal.isPending}
              onChange={(event) => setReason(event.target.value)} /></Field></FieldGroup>
          {withdrawal.isError && <ApiErrorAlert error={withdrawal.error} />}
          <Button variant="destructive" type="submit" disabled={!reason.trim() || withdrawal.isPending}>确认撤回</Button>
        </form>}
      </CardContent>
    </Card>
    <InvestmentDecisionEvidence preview={record} anchor="decision-history-proposal" />
  </>;
}
