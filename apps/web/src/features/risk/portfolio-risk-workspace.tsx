"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { AccountSelect } from "@/features/portfolio/account-select";
import { DataPlatformClient } from "@/lib/api/data-platform";
import { fetchActualAccounts, fetchActualPortfolios } from "@/lib/api/portfolio-opening";
import { createPortfolioRisk, fetchPortfolioRisk, fetchPortfolioRisks, type PortfolioRiskRead } from "@/lib/api/portfolio-risks";
import { fetchValuations, type ValuationHistory } from "@/lib/api/portfolio-valuations";
import { formatChinaDateTime } from "@/lib/time";

import { PortfolioRiskResult } from "./portfolio-risk-result";

type Selection = { portfolio?: string; account?: string; valuation?: string; assessment?: string };
type Access = { token: string; owner: string; canWrite: boolean; canApprove: boolean };
type Mode = "exposures" | "exceptions";

export function PortfolioRiskWorkspace({ initial, mode }: { initial: Selection; mode: Mode }) {
  const session = useSession();
  if (session.status === "loading") return <LoadingState>正在恢复登录状态</LoadingState>;
  if (!session.user || !session.accessToken) return <LoginRequiredState>登录后查看本人组合风险。</LoginRequiredState>;
  const roles = [...session.user.roles].sort();
  const access = {
    token: session.accessToken, owner: `${session.user.id}:${roles.join(",")}`,
    canWrite: roles.includes("admin") || roles.includes("trader"), canApprove: roles.includes("admin"),
  };
  return <Workspace key={`${access.owner}:${initial.portfolio}:${initial.account}:${initial.valuation}:${initial.assessment}`}
    initial={initial} access={access} mode={mode} />;
}

function Workspace({ initial, access, mode }: { initial: Selection; access: Access; mode: Mode }) {
  const [selection, setSelection] = useState(initial);
  const portfolios = useQuery({
    queryKey: ["actual-portfolios", access.owner],
    queryFn: ({ signal }) => fetchActualPortfolios(access.token, signal),
    retry: false,
  });
  const portfolioOptions = portfolios.isError ? [] : portfolios.data ?? [];
  const portfolio = selection.portfolio ? portfolioOptions.find((row) => row.id === selection.portfolio) : portfolioOptions[0];
  const accounts = useQuery({
    queryKey: ["actual-accounts", access.owner, portfolio?.id],
    queryFn: ({ signal }) => fetchActualAccounts(access.token, portfolio!.id, signal),
    enabled: Boolean(portfolio), retry: false,
  });
  const accountOptions = accounts.isError ? [] : accounts.data ?? [];
  const account = selection.account ? accountOptions.find((row) => row.id === selection.account) : accountOptions[0];
  const unavailable = (portfolios.isSuccess && selection.portfolio && !portfolio)
    || (accounts.isSuccess && selection.account && !account);
  return <PageStack>
    <PageIntroCard title={mode === "exposures" ? "组合风险与暴露" : "组合风险例外"}
      description="核对同一固定估值的暴露、技术风险与业务处置。" />
    {portfolios.isPending && <LoadingState>正在读取真实组合</LoadingState>}
    {portfolios.isError && <ApiErrorAlert error={portfolios.error} onRetry={() => void portfolios.refetch()} />}
    {portfolios.isSuccess && !portfolioOptions.length && <EmptyState title="暂无真实组合"
      action={<Button asChild variant="outline"><Link href="/portfolio/accounts">前往组合账户</Link></Button>}>
      先登记并冻结实际组合估值。
    </EmptyState>}
    {portfolioOptions.length > 0 && <Card><CardContent>
      <FieldGroup className="grid gap-4 sm:grid-cols-2">
        <AccountSelect id="risk-portfolio" label="真实组合" value={portfolio?.id} options={portfolioOptions}
          onChange={(id) => setSelection({ portfolio: id })} />
        <AccountSelect id="risk-account" label="真实账户" value={account?.id} options={accountOptions}
          onChange={(id) => setSelection({ portfolio: portfolio?.id, account: id })} />
      </FieldGroup>
    </CardContent></Card>}
    {portfolio && accounts.isPending && <LoadingState>正在读取真实账户</LoadingState>}
    {portfolio && accounts.isError && <ApiErrorAlert error={accounts.error} onRetry={() => void accounts.refetch()} />}
    {unavailable && portfolioOptions.length > 0 && <EmptyState title="所选账户不可用">请选择本人真实账户。</EmptyState>}
    {account && portfolio && <AccountRisk key={`${account.id}:${mode}`} access={access} portfolio={portfolio.id}
      account={account.id} initial={selection} mode={mode}
      allowedCurrency={account.currency === "CNY" && portfolio.base_currency === "CNY"} />}
  </PageStack>;
}

function AccountRisk({ access, portfolio, account, initial, mode, allowedCurrency }: {
  access: Access; portfolio: string; account: string; initial: Selection; mode: Mode; allowedCurrency: boolean;
}) {
  const client = useQueryClient();
  const [selected, setSelected] = useState(initial.assessment);
  const [cursor, setCursor] = useState<string | null>(null);
  const historyKey = ["portfolio-risks", access.owner, account];
  const detailKey = ["portfolio-risk", access.owner, account];
  const configurations = useQuery({
    queryKey: ["portfolio-risk-valuations", access.owner, account],
    queryFn: ({ signal }) => fetchValuations(access.token, portfolio, account, null, signal),
    enabled: mode === "exposures" && allowedCurrency && access.canWrite, retry: false,
  });
  const history = useQuery({
    queryKey: [...historyKey, cursor],
    queryFn: ({ signal }) => fetchPortfolioRisks(access.token, portfolio, account, cursor, signal),
    retry: false,
  });
  const detail = useQuery({
    queryKey: [...detailKey, selected],
    queryFn: ({ signal }) => fetchPortfolioRisk(access.token, portfolio, account, selected!, signal),
    enabled: Boolean(selected), retry: false,
    refetchInterval: (query) => query.state.data?.coverage === "pending" ? 1500
      : query.state.data?.decision === "exception_active" ? 15000 : false,
  });
  const accountParams = new URLSearchParams({ portfolio, account });
  function saved(report: PortfolioRiskRead) {
    client.setQueryData([...detailKey, report.id], report);
    setSelected(report.id);
    void client.invalidateQueries({ queryKey: historyKey });
  }
  return <>
    {mode === "exceptions" && <div><Button asChild variant="outline">
      <Link href={`/risk/exposures?${accountParams}`}>返回组合风险</Link>
    </Button></div>}
    {!allowedCurrency && <EmptyState title="该账户暂不支持固定风险计算">
      当前风险窗口支持单一交易所的 CNY 本币账户。
    </EmptyState>}
    {configurations.isFetching && !configurations.data && <LoadingState>正在读取已确认估值</LoadingState>}
    {configurations.isError && <ApiErrorAlert error={configurations.error} onRetry={() => void configurations.refetch()} />}
    {configurations.isSuccess && <RiskFreezeForm access={access} portfolio={portfolio} account={account}
      initialValuation={initial.valuation} history={configurations.data} onSaved={saved} />}
    {selected && detail.isPending && <LoadingState>正在读取固定风险记录</LoadingState>}
    {selected && detail.isError && <ApiErrorAlert error={detail.error} onRetry={() => void detail.refetch()} />}
    {detail.isSuccess && <PortfolioRiskResult report={detail.data} token={access.token} canApprove={access.canApprove} onApproved={saved} />}
    {history.isPending && <LoadingState>正在读取风险记录</LoadingState>}
    {history.isError && <ApiErrorAlert error={history.error} onRetry={() => void history.refetch()} />}
    {history.isSuccess && <Card>
      <CardHeader><CardTitle asChild><h2>风险记录</h2></CardTitle></CardHeader>
      <CardContent className="flex flex-col gap-3">
        {!history.data.items.length && <p className="text-muted-foreground">暂无已登记风险。</p>}
        {history.data.items.map((row) => <div key={row.id}>
          <Button variant={selected === row.id ? "secondary" : "outline"} aria-pressed={selected === row.id}
            type="button" onClick={() => setSelected(row.id)}>
            {formatChinaDateTime(row.valued_at)} · {row.id.slice(0, 8)}
          </Button>
        </div>)}
        {history.data.next_cursor && <div><Button variant="outline" onClick={() => setCursor(history.data.next_cursor ?? null)}>更多记录</Button></div>}
        {cursor && <div><Button variant="outline" onClick={() => setCursor(null)}>返回最新记录</Button></div>}
      </CardContent>
    </Card>}
  </>;
}

function RiskFreezeForm({ access, portfolio, account, initialValuation, history, onSaved }: {
  access: Access; portfolio: string; account: string; initialValuation?: string; history: ValuationHistory;
  onSaved: (report: PortfolioRiskRead) => void;
}) {
  const [valuation, setValuation] = useState(initialValuation ?? "");
  const [price, setPrice] = useState("");
  const [calendar, setCalendar] = useState("");
  const [securityLimit, setSecurityLimit] = useState("");
  const [volLimit, setVolLimit] = useState("");
  const choices = history.items.filter((row) => row.checkpoint_id === history.checkpoint?.id).map((row) => ({
    id: row.id, name: `${formatChinaDateTime(row.valued_at)} · ${row.total_equity} CNY · ${row.id.slice(0, 8)}`,
  }));
  const prices = useVersions("cn_a_daily_bars", access, choices.length > 0);
  const calendars = useVersions("cn_a_trade_calendar", access, choices.length > 0);
  const freeze = useMutation({
    mutationFn: () => createPortfolioRisk(access.token, {
      portfolio_id: portfolio, account_id: account, valuation_id: valuation, price_reference_id: price,
      calendar_reference_id: calendar, limits: {
        single_security_weight: (Number(securityLimit) / 100).toFixed(6),
        annualized_volatility: (Number(volLimit) / 100).toFixed(6),
      },
    }),
    onSuccess: onSaved,
  });
  const valid = choices.some((row) => row.id === valuation) && prices.options.some((row) => row.id === price)
    && calendars.options.some((row) => row.id === calendar) && validLimit(securityLimit) && validLimit(volLimit);
  return <Card>
    <CardHeader><CardTitle asChild><h2>冻结风险输入</h2></CardTitle>
      <CardDescription>选择当前有效的估值与同一交易所的固定日历和原始日收盘价。</CardDescription>
    </CardHeader>
    <CardContent className="flex flex-col gap-4">
      {choices.length === 0 && <EmptyState title="暂无当前账本的固定估值"
        action={<Button asChild variant="outline"><Link href={`/portfolio/performance?${new URLSearchParams({ portfolio, account })}`}>前往固定估值</Link></Button>}>
        先按当前确认账本保存估值。
      </EmptyState>}
      {choices.length > 0 && (prices.query.isPending || calendars.query.isPending) && <LoadingState>正在读取固定行情与日历</LoadingState>}
      {prices.query.isError && <ApiErrorAlert error={prices.query.error} onRetry={() => void prices.query.refetch()} />}
      {calendars.query.isError && <ApiErrorAlert error={calendars.query.error} onRetry={() => void calendars.query.refetch()} />}
      {choices.length > 0 && (prices.query.isSuccess && !prices.options.length || calendars.query.isSuccess && !calendars.options.length)
        && <EmptyState title="缺少已授权的固定行情或日历"
          action={<Button asChild variant="outline"><Link href="/data/assets?feature=access">查看固定数据版本</Link></Button>}>
          登记覆盖风险窗口的日行情及交易日历后重试。
        </EmptyState>}
      {choices.length > 0 && prices.options.length > 0 && calendars.options.length > 0 && <form className="flex flex-col gap-4"
        onSubmit={(event) => { event.preventDefault(); if (valid && !freeze.isPending) freeze.mutate(); }}>
        <FieldGroup className="grid gap-4 sm:grid-cols-2">
          <AccountSelect id="risk-valuation" label="固定估值" options={choices} value={valuation} onChange={setValuation} disabled={freeze.isPending} />
          <div className="flex flex-col gap-2">
            <AccountSelect id="risk-price" label="固定行情窗口" options={prices.options} value={price} onChange={setPrice} disabled={freeze.isPending} />
            <VersionPages pages={prices} disabled={freeze.isPending} onChange={() => setPrice("")} />
          </div>
          <div className="flex flex-col gap-2">
            <AccountSelect id="risk-calendar" label="固定交易日历" options={calendars.options} value={calendar} onChange={setCalendar} disabled={freeze.isPending} />
            <VersionPages pages={calendars} disabled={freeze.isPending} onChange={() => setCalendar("")} />
          </div>
          <Field><FieldLabel htmlFor="risk-security-limit">单证券权重上限（%）</FieldLabel>
            <Input id="risk-security-limit" inputMode="decimal" value={securityLimit}
              disabled={freeze.isPending} onChange={(event) => setSecurityLimit(event.target.value)} />
          </Field>
          <Field><FieldLabel htmlFor="risk-vol-limit">年化波动率上限（%）</FieldLabel>
            <Input id="risk-vol-limit" inputMode="decimal" value={volLimit}
              disabled={freeze.isPending} onChange={(event) => setVolLimit(event.target.value)} />
          </Field>
        </FieldGroup>
        <div><Button type="submit" disabled={!valid || freeze.isPending}>{freeze.isPending ? "正在冻结…" : "冻结并计算风险"}</Button></div>
      </form>}
      {freeze.isError && <ApiErrorAlert error={freeze.error} />}
    </CardContent>
  </Card>;
}

function validLimit(value: string) {
  return /^\d{1,3}(?:\.\d{1,4})?$/.test(value) && Number(value) > 0 && Number(value) <= 100;
}

function useVersions(item: string, access: Access, enabled: boolean) {
  const [cursor, setCursor] = useState<string | null>(null);
  const query = useQuery({
    queryKey: ["risk-window-versions", access.owner, item, cursor],
    queryFn: ({ signal }) => new DataPlatformClient(access.token).listFixedDataVersions(item, cursor, signal),
    enabled, retry: false,
  });
  const options = (query.isError ? [] : query.data?.items ?? []).map((row) => ({ id: row.id, name: row.label }));
  return { query, options, cursor, setCursor };
}

function VersionPages({ pages, disabled, onChange }: {
  pages: ReturnType<typeof useVersions>; disabled: boolean; onChange: () => void;
}) {
  const next = pages.query.data?.next_cursor;
  return <div className="flex flex-wrap gap-2">
    {next && <Button type="button" variant="outline" size="sm" disabled={disabled}
      onClick={() => { onChange(); pages.setCursor(next); }}>更多版本</Button>}
    {pages.cursor && <Button type="button" variant="outline" size="sm" disabled={disabled}
      onClick={() => { onChange(); pages.setCursor(null); }}>返回首批版本</Button>}
  </div>;
}
