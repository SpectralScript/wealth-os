"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Pager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { lifecycleLabel, outcomeLabel as decisionChoice } from "@/features/decisions/investment-decision-evidence";
import { AccountSelect } from "@/features/portfolio/account-select";
import { fetchOutcome, fetchOutcomes, type OutcomeRead } from "@/lib/api/decision-outcomes";
import { fetchDecision, fetchDecisions, type DecisionRead } from "@/lib/api/investment-decisions";
import { fetchActualAccounts, fetchActualPortfolios } from "@/lib/api/portfolio-opening";
import { formatChinaDateTime } from "@/lib/time";

import { DecisionOutcomeEvidence, outcomeLabel } from "./decision-outcome-evidence";
import { DecisionOutcomeForm } from "./decision-outcome-form";

type Selection = { portfolio?: string; account?: string; decision?: string; outcome?: string };
type Access = { token: string; owner: string; canWrite: boolean };

export function DecisionOutcomesWorkspace({ initial }: { initial: Selection }) {
  const session = useSession();
  if (session.status === "loading") return <LoadingState>正在恢复登录状态</LoadingState>;
  if (!session.user || !session.accessToken) return <LoginRequiredState>登录后核对本人账户的决定与外部事实。</LoginRequiredState>;
  const roles = [...session.user.roles].sort();
  return <Workspace key={JSON.stringify([session.user.id, roles, initial])} initial={initial} access={{
    token: session.accessToken, owner: `${session.user.id}:${roles.join(",")}`,
    canWrite: roles.includes("admin") || roles.includes("trader"),
  }} />;
}

function Workspace({ initial, access }: { initial: Selection; access: Access }) {
  const [selection, setSelection] = useState(initial);
  const portfolios = useQuery({
    queryKey: ["actual-portfolios", access.owner],
    queryFn: ({ signal }) => fetchActualPortfolios(access.token, signal), retry: false,
  });
  const portfolioOptions = portfolios.data ?? [];
  const portfolio = selection.portfolio ? portfolioOptions.find((item) => item.id === selection.portfolio) : portfolioOptions[0];
  const accounts = useQuery({
    queryKey: ["actual-accounts", access.owner, portfolio?.id],
    queryFn: ({ signal }) => fetchActualAccounts(access.token, portfolio!.id, signal),
    enabled: Boolean(portfolio), retry: false,
  });
  const accountOptions = accounts.data ?? [];
  const account = selection.account ? accountOptions.find((item) => item.id === selection.account) : accountOptions[0];
  return <PageStack>
    <PageIntroCard title="决定复盘" description="将当时的决定与已确认成交对照，记录执行差异和后续行动。" />
    {portfolios.isPending && <LoadingState>正在读取真实组合</LoadingState>}
    {portfolios.isError && <ApiErrorAlert error={portfolios.error} onRetry={() => void portfolios.refetch()} />}
    {portfolios.isSuccess && !portfolioOptions.length && <EmptyState title="暂无真实组合"
      action={<Button asChild variant="outline"><Link href="/portfolio/accounts">前往组合账户</Link></Button>}>
      先登记本人账户并保存正式决定。
    </EmptyState>}
    {portfolioOptions.length > 0 && <Card><CardContent>
      <FieldGroup className="grid gap-4 sm:grid-cols-2">
        <AccountSelect id="outcome-portfolio" label="真实组合" value={portfolio?.id} options={portfolioOptions}
          onChange={(id) => setSelection({ portfolio: id })} />
        <AccountSelect id="outcome-account" label="真实账户" value={account?.id} options={accountOptions}
          onChange={(id) => setSelection({ portfolio: portfolio?.id, account: id })} />
      </FieldGroup>
    </CardContent></Card>}
    {portfolio && accounts.isPending && <LoadingState>正在读取真实账户</LoadingState>}
    {portfolio && accounts.isError && <ApiErrorAlert error={accounts.error} onRetry={() => void accounts.refetch()} />}
    {((portfolios.isSuccess && selection.portfolio && !portfolio) || (accounts.isSuccess && !account)) &&
      portfolioOptions.length > 0 && <EmptyState title="所选账户不可用">请选择本人真实账户。</EmptyState>}
    {account && portfolio && <AccountReview key={account.id} access={access} portfolio={portfolio.id}
      account={account.id} initial={selection} />}
  </PageStack>;
}

function AccountReview({ access, portfolio, account, initial }: {
  access: Access; portfolio: string; account: string; initial: Selection;
}) {
  const [selected, setSelected] = useState(initial.decision);
  const [cursor, setCursor] = useState("");
  const history = useQuery({
    queryKey: ["investment-decisions", access.owner, account, cursor],
    queryFn: ({ signal }) => fetchDecisions(access.token, portfolio, account, cursor, signal), retry: false,
  });
  const detail = useQuery({
    queryKey: ["investment-decision", access.owner, account, selected],
    queryFn: ({ signal }) => fetchDecision(access.token, portfolio, account, selected!, signal),
    enabled: Boolean(selected), retry: false,
  });
  const options = (history.data?.items ?? []).map((row) => ({
    id: row.id, name: `${formatChinaDateTime(row.confirmed_at)} · ${decisionChoice[row.outcome]} · ${row.id.slice(0, 8)}`,
  }));
  if (detail.data && !options.some((item) => item.id === detail.data.id)) {
    options.push({ id: detail.data.id, name: `${formatChinaDateTime(detail.data.confirmed_at)} · ${decisionChoice[detail.data.outcome]}` });
  }
  const params = new URLSearchParams({ portfolio, account });
  return <>
    <Card><CardContent className="flex flex-col gap-3">
      {history.isPending && <LoadingState>正在读取正式决定</LoadingState>}
      {history.isError && <ApiErrorAlert error={history.error} onRetry={() => void history.refetch()} />}
      {history.isSuccess && !options.length && !selected && <EmptyState title="暂无可复盘决定"
        action={<Button asChild variant="outline"><Link href={`/decisions/records?${params}`}>前往决定记录</Link></Button>}>
        保存正式决定后，即可关联已确认成交。
      </EmptyState>}
      {options.length > 0 && <AccountSelect id="outcome-decision" label="正式决定" options={options}
        value={selected} onChange={setSelected} />}
      {(cursor || history.data?.next_cursor) && <Pager cursor={cursor} next={history.data?.next_cursor ?? null} onChange={setCursor} />}
    </CardContent></Card>
    {selected && detail.isPending && <LoadingState>正在读取冻结决定</LoadingState>}
    {detail.isError && <ApiErrorAlert error={detail.error} onRetry={() => void detail.refetch()} />}
    {detail.data && <DecisionReview key={detail.data.id} decision={detail.data} access={access}
      initialOutcome={initial.decision === detail.data.id ? initial.outcome : undefined} />}
  </>;
}

function DecisionReview({ decision, access, initialOutcome }: {
  decision: DecisionRead; access: Access; initialOutcome?: string;
}) {
  const client = useQueryClient();
  const { portfolio_id: portfolio, account_id: account } = decision.evidence;
  const [cursor, setCursor] = useState("");
  const [selected, setSelected] = useState(initialOutcome);
  const [draft, setDraft] = useState<{ replaces?: string }>();
  const listKey = ["decision-outcomes", access.owner, account, decision.id];
  const detailKey = ["decision-outcome", access.owner, account];
  const current = useQuery({
    queryKey: [...listKey, ""],
    queryFn: ({ signal }) => fetchOutcomes(access.token, portfolio, account, decision.id, "", signal), retry: false,
  });
  const older = useQuery({
    queryKey: [...listKey, cursor],
    queryFn: ({ signal }) => fetchOutcomes(access.token, portfolio, account, decision.id, cursor, signal),
    enabled: Boolean(cursor), retry: false,
  });
  const history = cursor ? older : current;
  const latest = current.data?.items.find((row) => !row.superseded_at);
  const identity = selected ?? latest?.id;
  const detail = useQuery({
    queryKey: [...detailKey, identity],
    queryFn: ({ signal }) => fetchOutcome(access.token, portfolio, account, identity!, signal),
    enabled: Boolean(identity), retry: false,
  });
  const shown = detail.data?.decision_id === decision.id ? detail.data : undefined;
  const params = new URLSearchParams({ portfolio, account, decision: decision.id });
  function saved(record: OutcomeRead) {
    client.setQueryData([...detailKey, record.id], record);
    void client.invalidateQueries({ queryKey: listKey });
    if (record.replaces_id) void client.invalidateQueries({ queryKey: [...detailKey, record.replaces_id] });
    setSelected(record.id);
    setCursor("");
    setDraft(undefined);
    requestAnimationFrame(() => {
      const title = document.getElementById("recorded-outcome-title");
      title?.scrollIntoView({ block: "center" });
      title?.focus({ preventScroll: true });
    });
  }
  return <>
    <Card><CardHeader><CardTitle asChild><h2>原人工决定</h2></CardTitle></CardHeader>
      <CardContent className="flex min-w-0 flex-col items-start gap-3">
        <div className="flex flex-wrap gap-2"><Badge>{decisionChoice[decision.outcome]}</Badge>
          <Badge variant="outline">{lifecycleLabel[decision.lifecycle]}</Badge></div>
        <p className="break-words text-sm">{decision.reason}</p>
        <Button asChild variant="outline" size="sm"><Link href={`/decisions/records?${params}#confirmed-decision`}>查看原决定与输入</Link></Button>
      </CardContent>
    </Card>
    {current.isPending && <LoadingState>正在读取当前复盘</LoadingState>}
    {current.isError && <ApiErrorAlert error={current.error} onRetry={() => void current.refetch()} />}
    {access.canWrite && current.isSuccess && !draft && <div>
      <Button type="button" onClick={() => setDraft({ replaces: latest?.id })}>{latest ? "发起追加复核" : "开始核验"}</Button>
    </div>}
    {access.canWrite && draft && <DecisionOutcomeForm token={access.token} owner={access.owner}
      decision={decision} replaces={draft.replaces} onSaved={saved}
      onCancel={() => setDraft(undefined)} onConflict={() => void current.refetch()}
      onUseLatest={current.data && draft.replaces !== latest?.id
        ? () => setDraft({ replaces: latest?.id }) : undefined} />}
    {identity && detail.isPending && <LoadingState>正在读取固定复盘</LoadingState>}
    {detail.isError && <ApiErrorAlert error={detail.error} onRetry={() => void detail.refetch()} />}
    {detail.data && !shown && <EmptyState title="核验记录与所选决定不匹配">请选择该决定名下的历史记录。</EmptyState>}
    {shown && <RecordedOutcome record={shown} params={params} onPick={setSelected} />}
    {history.isPending && Boolean(cursor) && <LoadingState>正在读取更多复盘</LoadingState>}
    {history.isError && Boolean(cursor) && <ApiErrorAlert error={history.error} onRetry={() => void history.refetch()} />}
    {history.data && <Card><CardHeader><CardTitle asChild><h2>核验历史</h2></CardTitle></CardHeader>
      <CardContent className="flex flex-col items-start gap-3">
        {!history.data.items.length && <p className="text-sm text-muted-foreground">暂无已保存的结果核验。</p>}
        {history.data.items.map((row) => <Button type="button" key={row.id} aria-pressed={identity === row.id}
          variant={identity === row.id ? "secondary" : "outline"} onClick={() => setSelected(row.id)}
          className="h-auto max-w-full whitespace-normal text-left">
          {formatChinaDateTime(row.recorded_at)} · {outcomeLabel[row.status]} · {row.superseded_at ? "历史" : "当前"}
        </Button>)}
        {(cursor || history.data.next_cursor) && <Pager cursor={cursor} next={history.data.next_cursor ?? null} onChange={setCursor} />}
      </CardContent>
    </Card>}
  </>;
}

function RecordedOutcome({ record, params, onPick }: {
  record: OutcomeRead; params: URLSearchParams; onPick: (value: string) => void;
}) {
  const prior = record.replaces_id;
  const successor = record.replaced_by_id;
  const href = (id: string) => `/reviews/decisions?${params}&outcome=${id}#recorded-outcome`;
  return <>
    <Card id="recorded-outcome">
      <CardHeader><div className="flex flex-wrap items-center gap-2">
        <CardTitle asChild><h2 id="recorded-outcome-title" tabIndex={-1}>已保存的结果核验</h2></CardTitle>
        <Badge>{outcomeLabel[record.status]}</Badge>
        <Badge variant="outline">{record.superseded_at ? "历史版本" : "当前版本"}</Badge>
      </div></CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-4">
        {!!record.reversed_posting_ids.length && <Alert variant="destructive">
          <AlertTitle>关联成交的确认回执已冲销</AlertTitle>
          <AlertDescription>保留核验当时的成交和结论。可基于当前有效事实追加复核。</AlertDescription>
        </Alert>}
        <dl className="grid gap-3 text-sm sm:grid-cols-2">
          <div><dt className="text-muted-foreground">核验时间</dt><dd>{formatChinaDateTime(record.recorded_at)}</dd></div>
          <div><dt className="text-muted-foreground">核验依据</dt><dd className="whitespace-pre-wrap break-words">{record.assessment}</dd></div>
          {record.difference && <div><dt className="text-muted-foreground">差异与原因</dt><dd className="whitespace-pre-wrap break-words">{record.difference}</dd></div>}
          <div><dt className="text-muted-foreground">复盘结论</dt><dd className="whitespace-pre-wrap break-words">{record.review}</dd></div>
        </dl>
        {record.actions.length > 0 && <section aria-label="已记录的改进行动" className="flex min-w-0 flex-col gap-2">
          <h3 className="font-medium">改进行动</h3>
          <ul className="flex flex-col gap-2 text-sm">{record.actions.map((row) => <li key={row.id} className="break-words">
            {row.description}{row.due_on && ` · 截止 ${row.due_on}`}
          </li>)}</ul>
        </section>}
        <div className="flex flex-wrap gap-2">
          <Button asChild variant="outline" size="sm"><Link href={href(record.id)}>核验固定链接</Link></Button>
          {prior && <Button asChild variant="outline" size="sm"><Link href={href(prior)} onNavigate={() => onPick(prior)}>查看上次核验</Link></Button>}
          {successor && <Button asChild variant="outline" size="sm"><Link href={href(successor)} onNavigate={() => onPick(successor)}>查看后续复核</Link></Button>}
        </div>
      </CardContent>
    </Card>
    <DecisionOutcomeEvidence record={record} reversed={record.reversed_posting_ids} />
  </>;
}
