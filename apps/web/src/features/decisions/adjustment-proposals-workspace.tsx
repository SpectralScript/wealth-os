"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { AccountSelect } from "@/features/portfolio/account-select";
import { createProposal, fetchProposal, fetchProposals, type ProposalCreate } from "@/lib/api/adjustment-proposals";
import { fetchActualAccounts, fetchActualPortfolios } from "@/lib/api/portfolio-opening";
import { fetchPortfolioRisk, fetchPortfolioRisks } from "@/lib/api/portfolio-risks";
import { formatChinaDateTime } from "@/lib/time";

import { AdjustmentProposalResult } from "./adjustment-proposal-result";

type Selection = { portfolio?: string; account?: string; risk?: string; proposal?: string };
type Access = { owner: string; token: string; canWrite: boolean };

export function AdjustmentProposalsWorkspace({ initial }: { initial: Selection }) {
  const session = useSession();
  if (session.status === "loading") return <LoadingState>正在恢复登录状态</LoadingState>;
  if (!session.user || !session.accessToken) return <LoginRequiredState>登录后查看本人账户的调整建议。</LoginRequiredState>;
  const roles = [...session.user.roles].sort();
  const access = {
    token: session.accessToken,
    owner: `${session.user.id}:${roles.join(",")}`,
    canWrite: roles.includes("admin") || roles.includes("trader"),
  };
  return <Workspace key={`${access.owner}:${initial.portfolio}:${initial.account}:${initial.risk}:${initial.proposal}`}
    initial={initial} access={access} />;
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
    enabled: Boolean(portfolio),
    retry: false,
  });
  const accountOptions = accounts.data ?? [];
  const account = selection.account ? accountOptions.find((row) => row.id === selection.account) : accountOptions[0];
  return <PageStack>
    <PageIntroCard title="调整建议" description="从固定估值和已核对风险出发，比较不同换手约束下的目标权重与成本。" />
    {portfolios.isPending && <LoadingState>正在读取真实组合</LoadingState>}
    {portfolios.isError && <ApiErrorAlert error={portfolios.error} onRetry={() => void portfolios.refetch()} />}
    {portfolios.isSuccess && !portfolioOptions.length && <EmptyState title="暂无真实组合"
      action={<Button asChild variant="outline"><Link href="/portfolio/accounts">前往组合账户</Link></Button>}>
      先登记真实账户并完成估值与风险核对。
    </EmptyState>}
    {portfolioOptions.length > 0 && <Card><CardContent>
      <FieldGroup className="grid gap-4 sm:grid-cols-2">
        <AccountSelect id="proposal-portfolio" label="真实组合" value={portfolio?.id} options={portfolioOptions}
          onChange={(id) => setSelection({ portfolio: id })} />
        <AccountSelect id="proposal-account" label="真实账户" value={account?.id} options={accountOptions}
          onChange={(id) => setSelection({ portfolio: portfolio?.id, account: id })} />
      </FieldGroup>
    </CardContent></Card>}
    {portfolio && accounts.isPending && <LoadingState>正在读取真实账户</LoadingState>}
    {portfolio && accounts.isError && <ApiErrorAlert error={accounts.error} onRetry={() => void accounts.refetch()} />}
    {((portfolios.isSuccess && selection.portfolio && !portfolio) ||
      (accounts.isSuccess && !account)) && portfolioOptions.length > 0 && <EmptyState title="所选账户不可用">
      请选择本人真实账户。
    </EmptyState>}
    {portfolio && account && <AccountProposals key={account.id} access={access} portfolio={portfolio.id}
      account={account.id} initial={selection} supported={account.currency === "CNY" && portfolio.base_currency === "CNY"} />}
  </PageStack>;
}

function AccountProposals({ access, portfolio, account, initial, supported }: {
  access: Access; portfolio: string; account: string; initial: Selection; supported: boolean;
}) {
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState(initial.proposal);
  const [cursor, setCursor] = useState<string | null>(null);
  const historyKey = ["adjustment-proposals", access.owner, account];
  const detailKey = ["adjustment-proposal", access.owner, account];
  const history = useQuery({
    queryKey: [...historyKey, cursor],
    queryFn: ({ signal }) => fetchProposals(access.token, portfolio, account, cursor, signal),
    retry: false,
  });
  const detail = useQuery({
    queryKey: [...detailKey, selected],
    queryFn: ({ signal }) => fetchProposal(access.token, portfolio, account, selected!, signal),
    enabled: Boolean(selected), retry: false,
    refetchInterval: (query) => {
      const value = query.state.data;
      return value?.run_status === "QUEUED" || value?.run_status === "RUNNING" ? 1500
        : value?.eligibility === "current" ? 15000 : false;
    },
  });
  const submit = useMutation({
    mutationFn: (payload: ProposalCreate) => createProposal(access.token, payload),
    onSuccess: (report) => {
      queryClient.setQueryData([...detailKey, report.id], report);
      setSelected(report.id);
      setCursor(null);
      void queryClient.invalidateQueries({ queryKey: historyKey });
    },
  });
  return <>
    {!supported && <EmptyState title="当前账户币种暂不可用">调整候选当前支持 CNY 本币账户。</EmptyState>}
    {supported && access.canWrite && <ProposalForm access={access} portfolio={portfolio} account={account}
      initialRisk={initial.risk} onSubmit={(payload) => submit.mutate(payload)} submitting={submit.isPending} />}
    {!access.canWrite && <p className="text-sm text-muted-foreground">当前角色可核对历史建议。</p>}
    {submit.isError && <ApiErrorAlert error={submit.error} />}
    {selected && detail.isPending && <LoadingState>正在读取调整建议</LoadingState>}
    {detail.isError && <ApiErrorAlert error={detail.error} onRetry={() => void detail.refetch()} />}
    {detail.isSuccess && <AdjustmentProposalResult report={detail.data} portfolio={portfolio} account={account} />}
    {history.isPending && <LoadingState>正在读取建议历史</LoadingState>}
    {history.isError && <ApiErrorAlert error={history.error} onRetry={() => void history.refetch()} />}
    {history.isSuccess && <Card>
      <CardHeader><CardTitle asChild><h2>建议历史</h2></CardTitle></CardHeader>
      <CardContent className="flex flex-col items-start gap-3">
        {!history.data.items.length && <p className="text-muted-foreground">暂无已登记建议。</p>}
        {history.data.items.map((row) => <Button key={row.id} variant={selected === row.id ? "secondary" : "outline"}
          aria-pressed={selected === row.id} onClick={() => setSelected(row.id)}>
          {formatChinaDateTime(row.created_at)} · {row.id.slice(0, 8)}
        </Button>)}
        {history.data.next_cursor && <Button variant="outline" onClick={() => setCursor(history.data.next_cursor ?? null)}>更多建议</Button>}
        {cursor && <Button variant="outline" onClick={() => setCursor(null)}>返回最新建议</Button>}
      </CardContent>
    </Card>}
  </>;
}

const fields = [
  { key: "cash", label: "现金权重上限（%）", max: 100, step: "0.0001" },
  { key: "turnover", label: "主方案单向换手上限（%）", max: 100, step: "0.0001" },
  { key: "limited", label: "低换手方案单向换手上限（%）", max: 100, step: "0.0001" },
  { key: "cost", label: "线性成本费率（bps）", max: 1000, step: "0.01" },
] as const;

function ProposalForm({ access, portfolio, account, initialRisk, onSubmit, submitting }: {
  access: Access; portfolio: string; account: string; initialRisk?: string;
  onSubmit: (payload: ProposalCreate) => void; submitting: boolean;
}) {
  const [riskId, setRiskId] = useState(initialRisk);
  const [cursor, setCursor] = useState<string | null>(null);
  const [values, setValues] = useState({ cash: "95", turnover: "15", limited: "1", cost: "10" });
  const riskList = useQuery({
    queryKey: ["portfolio-risks", access.owner, account, cursor],
    queryFn: ({ signal }) => fetchPortfolioRisks(access.token, portfolio, account, cursor, signal),
    retry: false,
  });
  const risk = useQuery({
    queryKey: ["portfolio-risk", access.owner, account, riskId],
    queryFn: ({ signal }) => fetchPortfolioRisk(access.token, portfolio, account, riskId!, signal),
    enabled: Boolean(riskId), retry: false,
    refetchInterval: (query) => query.state.data?.coverage === "pending" ? 1500
      : query.state.data?.decision === "exception_active" ? 15000 : false,
  });
  const riskReady = risk.data?.decision === "within_limits" || risk.data?.decision === "exception_active";
  const riskChoices = (riskList.data?.items ?? []).map((row) => ({
    id: row.id, name: `${formatChinaDateTime(row.valued_at)} · ${row.id.slice(0, 8)}`,
  }));
  if (riskId && risk.data && !riskChoices.some((row) => row.id === riskId)) {
    riskChoices.push({ id: riskId, name: `${formatChinaDateTime(risk.data.valued_at)} · ${riskId.slice(0, 8)}` });
  }
  const valid = riskReady && fields.every(({ key, max }) =>
    (key === "cost" ? /^\d{1,4}(?:\.\d{1,2})?$/ : /^\d{1,3}(?:\.\d{1,4})?$/).test(values[key])
    && Number(values[key]) <= max) && Number(values.limited) < Number(values.turnover);
  const riskParams = new URLSearchParams({ portfolio, account });
  if (riskId) riskParams.set("assessment", riskId);
  return <Card>
    <CardHeader><CardTitle asChild><h2>登记调整候选</h2></CardTitle></CardHeader>
    <CardContent className="flex flex-col gap-4">
      {riskList.isPending && <LoadingState>正在读取固定风险</LoadingState>}
      {riskList.isError && <ApiErrorAlert error={riskList.error} onRetry={() => void riskList.refetch()} />}
      {riskList.isSuccess && riskChoices.length === 0 && <EmptyState title="暂无固定风险记录"
        action={<Button asChild variant="outline"><Link href={`/risk/exposures?${riskParams}`}>前往组合风险</Link></Button>}>
        先核对同一冻结账本的组合风险。
      </EmptyState>}
      {riskChoices.length > 0 && <form className="flex flex-col items-start gap-4" onSubmit={(event) => {
        event.preventDefault();
        if (submitting || !valid || !riskId || !risk.data?.result_hash) return;
        onSubmit({
          portfolio_id: portfolio, account_id: account, risk_id: riskId, risk_result_hash: risk.data.result_hash,
          policy: {
            cash_ceiling: (Number(values.cash) / 100).toFixed(6),
            turnover_ceiling: (Number(values.turnover) / 100).toFixed(6),
            limited_turnover_ceiling: (Number(values.limited) / 100).toFixed(6),
            linear_cost_bps: values.cost,
          },
        });
      }}>
        <AccountSelect id="proposal-risk" label="固定风险记录" options={riskChoices} value={riskId} onChange={setRiskId} disabled={submitting} />
        <div className="flex flex-wrap gap-2">
          {riskList.data?.next_cursor && <Button variant="outline" type="button" size="sm"
            onClick={() => { setRiskId(undefined); setCursor(riskList.data?.next_cursor ?? null); }}>更多风险记录</Button>}
          {cursor && <Button variant="outline" type="button" size="sm"
            onClick={() => { setRiskId(undefined); setCursor(null); }}>返回最新风险</Button>}
          <Button asChild variant="outline" size="sm"><Link href={`/risk/exposures?${riskParams}`}>核对来源风险</Link></Button>
        </div>
        {riskId && risk.isPending && <LoadingState>正在读取所选风险结果</LoadingState>}
        {risk.isError && <ApiErrorAlert error={risk.error} onRetry={() => void risk.refetch()} />}
        {risk.data && !riskReady && <p role="status">当前风险尚未就绪、已失效或仍待人工处置。</p>}
        {riskReady && <>
          <FieldGroup className="grid gap-4 sm:grid-cols-2">
            {fields.map(({ key, label, max, step }) => <Field key={key}>
              <FieldLabel htmlFor={`proposal-${key}`}>{label}</FieldLabel>
              <Input id={`proposal-${key}`} type="number" inputMode="decimal" min="0" max={max} step={step}
                required disabled={submitting} value={values[key]}
                onChange={(event) => setValues((current) => ({ ...current, [key]: event.target.value }))} />
            </Field>)}
          </FieldGroup>
          {Number(values.limited) >= Number(values.turnover) &&
            <p role="status" className="text-sm text-destructive">低换手方案上限须小于主方案上限。</p>}
          <Button disabled={!valid || submitting} type="submit">{submitting ? "正在登记…" : "生成调整候选"}</Button>
        </>}
      </form>}
    </CardContent>
  </Card>;
}
