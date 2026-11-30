"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { ApiClientError } from "@/lib/api/core";
import { DataPlatformClient } from "@/lib/api/data-platform";
import { fetchActualAccounts, fetchActualPortfolios } from "@/lib/api/portfolio-opening";
import { fetchValuation, fetchValuations, freezeValuation, type ValuationCreate } from "@/lib/api/portfolio-valuations";
import { formatChinaDateTime } from "@/lib/time";

import { AccountSelect } from "./account-select";
import { PortfolioPerformance } from "./portfolio-performance";
import { ValuationReceipt } from "./valuation-receipt";

type Selection = { portfolio?: string; account?: string; valuation?: string };
type Access = { token: string; owner: string; canWrite: boolean };
const PRICE_ITEM = "cn_a_daily_bars";
const priceCatalog = "/data/assets?feature=access&item=cn_a_daily_bars";

export function PortfolioValuationWorkspace({ initial }: { initial: Selection }) {
  const session = useSession();
  if (session.status === "loading") return <LoadingState>正在恢复登录状态</LoadingState>;
  if (!session.user || !session.accessToken) return <LoginRequiredState>登录后查看本人组合估值。</LoginRequiredState>;
  const roles = [...session.user.roles].sort();
  const access = {
    token: session.accessToken,
    owner: `${session.user.id}:${roles.join(",")}`,
    canWrite: roles.some((role) => role === "admin" || role === "trader"),
  };
  return <Workspace key={`${access.owner}:${initial.portfolio}:${initial.account}:${initial.valuation}`} initial={initial} access={access} />;
}

function Workspace({ initial, access }: { initial: Selection; access: Access }) {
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
    enabled: Boolean(portfolio),
    retry: false,
  });
  const accountOptions = accounts.isError ? [] : accounts.data ?? [];
  const account = selection.account ? accountOptions.find((row) => row.id === selection.account) : accountOptions[0];
  const unavailable = (portfolios.isSuccess && selection.portfolio && !portfolio)
    || (accounts.isSuccess && selection.account && !account);
  const scope = account && portfolio ? `?${new URLSearchParams({ portfolio: portfolio.id, account: account.id })}` : "";
  return <PageStack>
    <PageHeader title="估值与绩效" description="按已确认的账本和指定版本的收盘价保存日终估值，供风控和复盘使用。"
      actionItems={[{ href: `/reviews/decisions${scope}`, label: "打开决策复盘", variant: "outline" }]} />
    {portfolios.isPending && <LoadingState>正在读取真实组合</LoadingState>}
    {portfolios.isError && <ApiErrorAlert error={portfolios.error} onRetry={() => void portfolios.refetch()} />}
    {portfolios.isSuccess && !portfolioOptions.length && <EmptyState title="暂无真实组合"
      action={<Button asChild variant="outline"><Link href="/portfolio/accounts">前往组合账户</Link></Button>}>
      登记真实账户及期初后，即可冻结估值。
    </EmptyState>}
    {portfolioOptions.length > 0 && <Card><CardContent>
      <FieldGroup className="grid gap-4 sm:grid-cols-2">
        <AccountSelect id="valuation-portfolio" label="真实组合" value={portfolio?.id} options={portfolioOptions}
          onChange={(id) => setSelection({ portfolio: id })} />
        <AccountSelect id="valuation-account" label="真实账户" value={account?.id} options={accountOptions}
          onChange={(id) => setSelection({ portfolio: portfolio?.id, account: id })} />
      </FieldGroup>
    </CardContent></Card>}
    {portfolio && accounts.isPending && <LoadingState>正在读取真实账户</LoadingState>}
    {portfolio && accounts.isError && <ApiErrorAlert error={accounts.error} onRetry={() => void accounts.refetch()} />}
    {unavailable && portfolioOptions.length > 0 && <EmptyState title="所选账户不可用">请选择本人真实账户。</EmptyState>}
    {portfolio && account && <AccountValuations key={account.id} access={access} portfolio={portfolio.id}
      account={account.id} currencySupported={account.currency === "CNY" && portfolio.base_currency === "CNY"}
      initialId={selection.valuation} />}
  </PageStack>;
}

function AccountValuations({ access, portfolio, account, currencySupported, initialId }: {
  access: Access; portfolio: string; account: string; currencySupported: boolean; initialId?: string;
}) {
  const queryClient = useQueryClient();
  const [selected, setSelected] = useState(initialId);
  const [cursor, setCursor] = useState<string | null>(null);
  const [priceCursor, setPriceCursor] = useState<string | null>(null);
  const [priceId, setPriceId] = useState("");
  const historyKey = ["portfolio-valuations", access.owner, account];
  const receiptKey = ["portfolio-valuation", access.owner, account];
  const history = useQuery({
    queryKey: [...historyKey, cursor],
    queryFn: ({ signal }) => fetchValuations(access.token, portfolio, account, cursor, signal),
    retry: false,
  });
  const versions = useQuery({
    queryKey: ["valuation-price-versions", access.owner, priceCursor],
    queryFn: ({ signal }) => new DataPlatformClient(access.token).listFixedDataVersions(PRICE_ITEM, priceCursor, signal),
    enabled: access.canWrite && currencySupported,
    retry: false,
  });
  const detail = useQuery({
    queryKey: [...receiptKey, selected],
    queryFn: ({ signal }) => fetchValuation(access.token, portfolio, account, selected!, signal),
    enabled: Boolean(selected),
    retry: false,
  });
  const freeze = useMutation({
    mutationFn: (payload: ValuationCreate) => freezeValuation(access.token, payload),
    onSuccess: (result) => {
      queryClient.setQueryData([...receiptKey, result.id], result);
      setSelected(result.id);
      setCursor(null);
      void queryClient.invalidateQueries({ queryKey: historyKey });
    },
    onError: (error) => {
      if (error instanceof ApiClientError && error.status === 409) void history.refetch();
    },
  });
  const checkpoint = history.isError ? null : history.data?.checkpoint;
  const accountsHref = `/portfolio/accounts?${new URLSearchParams({ portfolio, account })}`;
  const options = (versions.isError ? [] : versions.data?.items ?? []).map((row) => ({ id: row.id, name: row.label }));
  return <>
    {history.isPending && <LoadingState>正在读取账本时点及估值记录</LoadingState>}
    {history.isError && <ApiErrorAlert error={history.error} onRetry={() => void history.refetch()} />}
    {history.isSuccess && !checkpoint && <EmptyState title="尚无已确认期初"
      action={<Button asChild variant="outline"><Link href={accountsHref}>核对账户期初</Link></Button>}>
      完成期初确认后即可估值。
    </EmptyState>}
    {checkpoint && <Card id="freeze-valuation">
      <CardHeader>
        <CardTitle asChild><h2>冻结估值输入</h2></CardTitle>
        <CardDescription>{checkpoint.effective_on} 日终 · {checkpoint.external_import_id ? "已确认账单" : "已确认期初"}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {!currencySupported && <p>该账户需要跨币种固定汇率和估值契约。当前支持 CNY 本币组合。</p>}
        {currencySupported && !access.canWrite && <p>当前角色可查看已保存估值。</p>}
        {access.canWrite && currencySupported && <>
          {versions.isPending && <LoadingState>正在读取已授权的固定价格版本</LoadingState>}
          {versions.isError && <ApiErrorAlert error={versions.error} onRetry={() => void versions.refetch()} />}
          {versions.isSuccess && !options.length && <EmptyState title="暂无获授权的固定日收盘价"
            action={<Button asChild variant="outline"><Link href={priceCatalog}>查看固定数据版本</Link></Button>}>
            请先准备日行情版本并取得访问授权。
          </EmptyState>}
          {options.length > 0 && <form className="flex flex-col gap-4" onSubmit={(event) => {
            event.preventDefault();
            if (!priceId || freeze.isPending) return;
            freeze.mutate({ portfolio_id: portfolio, account_id: account, checkpoint_id: checkpoint.id, price_reference_id: priceId });
          }}>
            <FieldGroup>
              <AccountSelect id="valuation-price" label="固定价格版本" value={priceId} options={options} disabled={freeze.isPending}
                onChange={(id) => { setPriceId(id); freeze.reset(); }} />
            </FieldGroup>
            <div className="flex flex-wrap gap-2">
              <Button type="submit" disabled={!options.some((option) => option.id === priceId) || freeze.isPending}>
                {freeze.isPending ? "正在估值…" : "冻结并估值"}
              </Button>
              {versions.data?.next_cursor && <Button type="button" variant="outline" disabled={freeze.isPending}
                onClick={() => { setPriceId(""); setPriceCursor(versions.data!.next_cursor); }}>更多价格版本</Button>}
              {priceCursor && <Button type="button" variant="outline" disabled={freeze.isPending}
                onClick={() => { setPriceId(""); setPriceCursor(null); }}>返回首批价格版本</Button>}
            </div>
          </form>}
          {freeze.isError && <ApiErrorAlert error={freeze.error} />}
          {freeze.isSuccess && <p aria-live="polite">估值已保存。</p>}
        </>}
      </CardContent>
    </Card>}
    {selected && detail.isPending && <LoadingState>正在读取已保存的估值</LoadingState>}
    {selected && detail.isError && <ApiErrorAlert error={detail.error} onRetry={() => void detail.refetch()} />}
    {selected && !detail.isError && detail.data && <ValuationReceipt receipt={detail.data} currentCheckpoint={checkpoint?.id} />}
    {history.isSuccess && <Card>
      <CardHeader><CardTitle asChild><h2>估值记录</h2></CardTitle></CardHeader>
      <CardContent className="flex flex-col gap-3">
        {history.data.items.length === 0 && <p className="text-muted-foreground">暂无已保存估值。</p>}
        {history.data.items.length > 0 && <ul className="flex flex-col gap-2">
          {history.data.items.map((row) => <li key={row.id}>
            <Button variant={selected === row.id ? "secondary" : "outline"} type="button" aria-pressed={selected === row.id}
              onClick={() => setSelected(row.id)} className="h-auto max-w-full whitespace-normal text-left">
              {formatChinaDateTime(row.valued_at)} · {row.total_equity} CNY
            </Button>
          </li>)}
        </ul>}
        {history.data.next_cursor && <div><Button type="button" variant="outline" onClick={() => setCursor(history.data.next_cursor)}>更多估值</Button></div>}
        {cursor && <div><Button type="button" variant="outline" onClick={() => setCursor(null)}>返回最新记录</Button></div>}
      </CardContent>
    </Card>}
    {history.isSuccess && currencySupported && <PortfolioPerformance key={cursor ?? "latest"} owner={access.owner}
      token={access.token} portfolio={portfolio} account={account} valuations={history.data.items} />}
  </>;
}
