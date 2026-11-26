"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useSession } from "@/features/auth/session-context";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import {
  fetchAccountLots, fetchAccountPositions, fetchActualAccounts, fetchActualPortfolios,
  fetchOpeningHistory, fetchOpeningVersion, type ActualAccount, type OpeningVersion,
} from "@/lib/api/portfolio-opening";
import { formatChinaDateTime } from "@/lib/time";

import { AccountSelect } from "./account-select";
import { OpenActualAccount, OpeningDialog } from "./opening-form";

type Mode = "accounts" | "positions";
type Props = { mode: Mode; initialPortfolio?: string; initialAccount?: string; initialVersion?: number };
type Access = { token: string; owner: string; canWrite: boolean };

function portfolioHref(mode: Mode, account: ActualAccount, version?: number) {
  const params = new URLSearchParams({ portfolio: account.portfolio_id, account: account.id });
  if (version) params.set("version", String(version));
  return `/portfolio/${mode}?${params}${version ? "#opening-history" : ""}`;
}

export function PortfolioBaseline(props: Props) {
  const session = useSession();
  if (session.status === "loading") return <LoadingState>正在恢复登录状态</LoadingState>;
  if (!session.accessToken || !session.user) return <LoginRequiredState>登录后查看本人组合账本。</LoginRequiredState>;
  const roles = [...session.user.roles].sort();
  const access = {
    token: session.accessToken, owner: `${session.user.id}:${roles.join(",")}`,
    canWrite: roles.some((role) => role === "admin" || role === "trader"),
  };
  return <BaselineWorkspace key={`${access.owner}:${props.initialPortfolio ?? ""}:${props.initialAccount ?? ""}:${props.initialVersion ?? ""}`}
    {...props} access={access} />;
}

function BaselineWorkspace({ mode, initialPortfolio, initialAccount, initialVersion, access }: Props & { access: Access }) {
  const client = useQueryClient();
  const [selection, setSelection] = useState({ portfolio: initialPortfolio, account: initialAccount });
  const { token, owner, canWrite } = access;
  const portfolioKey = ["actual-portfolios", owner];
  const portfolios = useQuery({ queryKey: portfolioKey, queryFn: ({ signal }) => fetchActualPortfolios(token, signal), retry: false });
  const list = portfolios.isError ? [] : portfolios.data ?? [];
  const portfolio = list.find((row) => row.id === selection.portfolio) ?? (!selection.portfolio ? list[0] : undefined);
  const accountKey = ["actual-accounts", owner, portfolio?.id];
  const accounts = useQuery({
    queryKey: accountKey, queryFn: ({ signal }) => fetchActualAccounts(token, portfolio?.id ?? "", signal),
    enabled: Boolean(portfolio), retry: false,
  });
  const rows = accounts.isError ? [] : accounts.data ?? [];
  const account = rows.find((row) => row.id === selection.account) ?? (!selection.account ? rows[0] : undefined);
  const isAccountPage = mode === "accounts";
  function saved(value: ActualAccount) {
    setSelection({ portfolio: value.portfolio_id, account: value.id });
    void Promise.all([
      client.invalidateQueries({ queryKey: portfolioKey }),
      client.invalidateQueries({ queryKey: ["actual-accounts", owner, value.portfolio_id] }),
    ]);
  }
  return <PageStack>
    <PageIntroCard title={isAccountPage ? "组合账户" : "真实持仓"}
      description={isAccountPage ? "查看本人真实账户，登记已核对的期初余额、持仓和成本批次。" : "按真实账户核对现有持仓、可用数量与成本批次。"}
      actions={isAccountPage && canWrite ? <OpenActualAccount token={token} onSaved={saved} /> : undefined} />
    {portfolios.isPending ? <LoadingState>正在读取真实组合</LoadingState> : null}
    {portfolios.isError ? <ApiErrorAlert error={portfolios.error} onRetry={() => void portfolios.refetch()} /> : null}
    {portfolios.isSuccess && !list.length ? <EmptyState title="暂无真实组合"
      action={isAccountPage ? undefined : <Button asChild variant="outline"><Link href="/portfolio/accounts">前往组合账户</Link></Button>}>
      {isAccountPage && canWrite ? "先建立真实组合及首个账户。" : "此处显示本人已登记的真实账本。"}
    </EmptyState> : null}
    {list.length ? <Card>
      <CardContent>
        <FieldGroup className="grid gap-4 sm:grid-cols-2">
          <AccountSelect id="actual-portfolio-select" label="真实组合" value={portfolio?.id} options={list}
            onChange={(id) => setSelection({ portfolio: id, account: undefined })} />
          <AccountSelect id="actual-account-select" label="真实账户" value={account?.id} options={rows}
            onChange={(id) => setSelection({ portfolio: portfolio?.id, account: id })} />
        </FieldGroup>
        {portfolio && isAccountPage && canWrite ? <div className="mt-4"><OpenActualAccount token={token} portfolio={portfolio.id} onSaved={saved} /></div> : null}
      </CardContent>
    </Card> : null}
    {list.length && !portfolio && selection.portfolio && !portfolios.isFetching ?
      <EmptyState title="未找到所选组合">请重新选择本人组合。</EmptyState> : null}
    {portfolio && accounts.isPending ? <LoadingState>正在读取真实账户</LoadingState> : null}
    {portfolio && accounts.isError ? <ApiErrorAlert error={accounts.error} onRetry={() => void accounts.refetch()} /> : null}
    {portfolio && accounts.isSuccess && !account && selection.account && !accounts.isFetching ?
      <EmptyState title="未找到所选账户">请重新选择当前组合内的账户。</EmptyState> : null}
    {account ? <>
      <AccountBalance mode={mode} account={account} baseCurrency={portfolio?.base_currency} />
      {isAccountPage ?
        <OpeningHistoryPanel key={account.id} access={access} account={account}
          initialVersion={account.id === initialAccount ? initialVersion : undefined} /> :
        <ActualHoldings key={account.id} access={access} account={account} />}
    </> : null}
  </PageStack>;
}

function AccountBalance({ mode, account, baseCurrency }: { mode: Mode; account: ActualAccount; baseCurrency?: string }) {
  return <Card>
    <CardHeader><CardTitle asChild><h2 className="break-words">{account.name}</h2></CardTitle></CardHeader>
    <CardContent className="flex flex-col gap-4">
      <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        <div><dt className="text-muted-foreground">账户币种</dt><dd>{account.currency}</dd></div>
        {baseCurrency ? <div><dt className="text-muted-foreground">基准币种</dt><dd>{baseCurrency}</dd></div> : null}
        <div><dt className="text-muted-foreground">账面现金</dt><dd className="break-words font-medium tabular-nums">{account.cash_balance}</dd></div>
        <div><dt className="text-muted-foreground">可用现金</dt><dd className="break-words font-medium tabular-nums">{account.available_cash}</dd></div>
      </dl>
      <div><Button asChild variant="outline"><Link href={portfolioHref(mode === "accounts" ? "positions" : "accounts", account)}>
        {mode === "accounts" ? "查看账户持仓" : "返回账户与期初"}
      </Link></Button></div>
    </CardContent>
  </Card>;
}

function OpeningHistoryPanel({ access, account, initialVersion }: {
  access: Access; account: ActualAccount; initialVersion?: number;
}) {
  const client = useQueryClient();
  const [version, setVersion] = useState(initialVersion);
  const [before, setBefore] = useState<number | null>(null);
  const [notice, setNotice] = useState("");
  const { token, owner, canWrite } = access;
  const portfolio = account.portfolio_id;
  const key = ["opening-history", owner, account.id];
  const latest = useQuery({
    queryKey: [...key, null], queryFn: ({ signal }) => fetchOpeningHistory(token, portfolio, account.id, null, signal), retry: false,
  });
  const older = useQuery({
    queryKey: [...key, before], queryFn: ({ signal }) => fetchOpeningHistory(token, portfolio, account.id, before, signal),
    enabled: before !== null, retry: false,
  });
  const precise = useQuery({
    queryKey: [...key, "version", version],
    queryFn: ({ signal }) => fetchOpeningVersion(token, portfolio, account.id, version ?? 1, signal),
    enabled: version !== undefined, retry: false,
  });
  const current = latest.isError ? undefined : latest.data?.items[0];
  const page = before === null ? latest : older;
  const detail = version === undefined ? current : precise.isError ? undefined : precise.data;
  function saved(record: OpeningVersion) {
    setBefore(null);
    setVersion(undefined);
    setNotice(`已记录第 ${record.version} 版期初事实。`);
    void Promise.all([
      client.invalidateQueries({ queryKey: key }),
      client.invalidateQueries({ queryKey: ["actual-accounts", owner, portfolio] }),
      client.invalidateQueries({ queryKey: ["actual-positions", owner, account.id] }),
      client.invalidateQueries({ queryKey: ["actual-lots", owner, account.id] }),
    ]);
  }
  return <Card id="opening-history" className="scroll-mt-32">
    <CardHeader><div className="flex flex-wrap items-center justify-between gap-3">
      <CardTitle asChild><h2>期初与修正历史</h2></CardTitle>
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" disabled={latest.isFetching} onClick={() => void latest.refetch()}>刷新期初</Button>
        {canWrite && latest.isSuccess ? <OpeningDialog
          key={current?.version ?? 0} account={account} token={token} current={current} onSaved={saved} /> : null}
      </div>
    </div></CardHeader>
    <CardContent className="flex min-w-0 flex-col gap-4">
      {notice ? <p role="status" className="text-sm">{notice}</p> : null}
      {page.isPending || (version !== undefined && precise.isPending) ? <LoadingState>正在读取期初版本</LoadingState> : null}
      {page.isError ? <ApiErrorAlert error={page.error} onRetry={() => void page.refetch()} /> : null}
      {version !== undefined && precise.isError ? <ApiErrorAlert error={precise.error} onRetry={() => void precise.refetch()} /> : null}
      {latest.isSuccess && !current ? <EmptyState title="尚未确认期初事实">核对来源凭据后可确认余额和成本批次。</EmptyState> : null}
      {page.data?.items.length ? <nav aria-label="期初版本" className="flex flex-wrap gap-2">
        {page.data.items.map((row) => <Button key={row.id} size="sm" variant="outline"
          aria-pressed={row.version === (version ?? current?.version)}
          onClick={() => setVersion(row.version)}>第 {row.version} 版</Button>)}
        {before !== null ? <Button size="sm" variant="outline" onClick={() => setBefore(null)}>返回最新</Button> : null}
        {page.data.next_before ? <Button size="sm" variant="outline" onClick={() => setBefore(page.data.next_before)}>更早版本</Button> : null}
      </nav> : null}
      {detail ? <OpeningFacts record={detail} current={detail.version === current?.version} /> : null}
    </CardContent>
  </Card>;
}

function OpeningFacts({ record, current }: { record: OpeningVersion; current: boolean }) {
  return <div className="flex min-w-0 flex-col gap-3">
    <div className="flex flex-wrap items-center gap-2">
      <h3 className="font-semibold">期初事实第 {record.version} 版</h3><Badge variant="outline">{current ? "最新确认" : "历史版本"}</Badge>
    </div>
    <dl className="grid gap-3 break-words text-sm sm:grid-cols-2">
      <div><dt className="text-muted-foreground">期初日期与确认时间</dt><dd>{record.effective_on} · {formatChinaDateTime(record.recorded_at)}</dd></div>
      <div><dt className="text-muted-foreground">期初现金余额与可用现金</dt><dd>{record.cash_balance} / {record.available_cash} {record.currency}</dd></div>
      <div><dt className="text-muted-foreground">来源凭据</dt><dd>{record.source_reference}</dd></div>
      <div><dt className="text-muted-foreground">{record.version === 1 ? "核对说明" : "修正说明"}</dt><dd className="whitespace-pre-wrap">{record.reason}</dd></div>
    </dl>
    {record.holdings.length ? <ul className="divide-y">{record.holdings.map((holding) => <li className="break-words py-2 text-sm" key={holding.instrument_id}>
      <p className="font-medium">{holding.market} · {holding.symbol} · {holding.instrument_name}</p>
      <p>数量 {holding.quantity} · 可用 {holding.available_quantity} · 期初参考价 {holding.reference_price}</p>
      <ul className="list-disc pl-4 text-muted-foreground">{holding.lots.map((lot, index) =>
        <li key={index}>{lot.opened_on} · 批次数量 {lot.quantity} · 总成本 {lot.cost_basis} {record.currency}</li>
      )}</ul>
    </li>)}</ul> : <p className="text-sm text-muted-foreground">此版本无期初持仓。</p>}
  </div>;
}

function ActualHoldings({ access, account }: { access: Access; account: ActualAccount }) {
  const { token, owner } = access;
  const positions = useQuery({
    queryKey: ["actual-positions", owner, account.id],
    queryFn: ({ signal }) => fetchAccountPositions(token, account.portfolio_id, account.id, signal), retry: false,
  });
  const lots = useQuery({
    queryKey: ["actual-lots", owner, account.id],
    queryFn: ({ signal }) => fetchAccountLots(token, account.portfolio_id, account.id, signal), retry: false,
  });
  const items = positions.isError ? undefined : positions.data;
  const batch = lots.isError ? undefined : lots.data;
  const symbols = new Map(items?.map((row) => [row.instrument_id, row.symbol]));
  return <>
    <Card>
      <CardHeader><CardTitle asChild><h2>账户持仓</h2></CardTitle></CardHeader>
      <CardContent className="min-w-0">
        {positions.isPending ? <LoadingState>正在读取持仓</LoadingState> : null}
        {positions.isError ? <ApiErrorAlert error={positions.error} onRetry={() => void positions.refetch()} /> : null}
        {items && !items.length ? <EmptyState title="暂无持仓">可从账户页核对该账户的期初事实。</EmptyState> : null}
        {items?.length ? <Table>
          <TableHeader><TableRow><TableHead>证券</TableHead><TableHead>数量</TableHead><TableHead>可用数量</TableHead><TableHead>单位成本</TableHead></TableRow></TableHeader>
          <TableBody>{items.map((item) => <TableRow key={item.id}><TableCell>{item.market} · {item.symbol}</TableCell>
            <TableCell>{item.quantity}</TableCell><TableCell>{item.available_quantity}</TableCell><TableCell>{item.average_cost} {account.currency}</TableCell></TableRow>)}</TableBody>
        </Table> : null}
      </CardContent>
    </Card>
    <Card>
      <CardHeader><CardTitle asChild><h2>有效成本批次</h2></CardTitle></CardHeader>
      <CardContent className="min-w-0">
        {lots.isPending ? <LoadingState>正在读取成本批次</LoadingState> : null}
        {lots.isError ? <ApiErrorAlert error={lots.error} onRetry={() => void lots.refetch()} /> : null}
        {batch && !batch.length ? <EmptyState title="暂无有效批次">该账户当前没有开放的成本批次。</EmptyState> : null}
        {batch?.length ? <Table>
          <TableHeader><TableRow><TableHead>证券</TableHead><TableHead>取得时间</TableHead><TableHead>剩余数量</TableHead><TableHead>剩余成本</TableHead><TableHead>来源</TableHead></TableRow></TableHeader>
          <TableBody>{batch.map((item) => {
            const version = item.provenance.opening_version;
            return <TableRow key={item.id}>
              <TableCell>{symbols.get(item.instrument_id) ?? item.instrument_id}</TableCell>
              <TableCell>{formatChinaDateTime(item.opened_at)}</TableCell>
              <TableCell>{item.remaining_quantity}</TableCell>
              <TableCell>{item.remaining_cost_basis} {item.currency}</TableCell>
              <TableCell>{item.source_type === "opening_fact" && typeof version === "number" ?
                <Button asChild size="sm" variant="outline"><Link href={portfolioHref("accounts", account, version)}>期初第 {version} 版</Link></Button>
                : item.source_type === "external_fact_import" && item.source_id
                  ? <Button asChild size="sm" variant="outline"><Link href={`/decisions/external-facts?${new URLSearchParams({
                    portfolio: account.portfolio_id, account: account.id, batch: item.source_id,
                  })}#statement-review`}>对应账单</Link></Button>
                  : "其他账本事实"}</TableCell>
            </TableRow>;
          })}</TableBody>
        </Table> : null}
      </CardContent>
    </Card>
  </>;
}
