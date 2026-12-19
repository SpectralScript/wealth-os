"use client";

import { instrumentLink } from "@/features/market/instrument-link";
import { PagedItems } from "@/components/ui/paged-items";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { WorkspaceMetric } from "@/components/layout/workspace-panel";
import { useAccountScope } from "@/features/portfolio/use-account-scope";
import { MethodAllocations } from "./method-allocations";
import { AccountScopePanel } from "@/features/portfolio/account-scope-panel";
import { WorkspacePage } from "@/components/layout/workspace-page";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardHeading, CardTitle } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { StockList } from "@/features/market/stock-list";
import { Table, TableBody, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import { useSession } from "@/features/auth/session-context";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import {
  fetchAccountLots, fetchAccountPositions,
  fetchOpeningHistory, fetchOpeningVersion, type ActualAccount, type OpeningVersion,
} from "@/lib/api/portfolio-opening";
import { formatChinaDateTime } from "@/lib/time";

import { OpenActualAccount, OpeningDialog } from "./opening-form";

type Props = { initialPortfolio?: string; initialAccount?: string; initialVersion?: number };
type Access = { token: string; owner: string; canWrite: boolean };

function portfolioHref(account: ActualAccount, version?: number) {
  const params = new URLSearchParams({ portfolio: account.portfolio_id, account: account.id });
  if (version) params.set("version", String(version));
  return `/portfolio/accounts?${params}${version ? "#opening-history" : ""}`;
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

function BaselineWorkspace({ initialPortfolio, initialAccount, initialVersion, access }: Props & { access: Access }) {
  const client = useQueryClient();
  const [selection, setSelection] = useState({ portfolio: initialPortfolio, account: initialAccount });
  const { token, owner, canWrite } = access;
  const portfolioKey = ["actual-portfolios", owner];
  const accountScope = useAccountScope(access, selection);
  const { portfolios, portfolio, account } = accountScope;
  function saved(value: ActualAccount) {
    setSelection({ portfolio: value.portfolio_id, account: value.id });
    void Promise.all([
      client.invalidateQueries({ queryKey: portfolioKey }),
      client.invalidateQueries({ queryKey: ["actual-accounts", owner, value.portfolio_id] }),
    ]);
  }
  return <WorkspacePage title="账户与持仓" description="查看可用现金、持仓和成本批次，按需维护期初记录。"
    actions={canWrite && portfolios.isSuccess ? <OpenActualAccount key={portfolio?.id} token={token} portfolio={portfolio?.id} portfolioName={portfolio?.name} onSaved={saved} /> : undefined}
  >
    <AccountScopePanel current="/portfolio/accounts" prefix="actual" scope={accountScope}
      selection={selection} onChange={setSelection}>
      <EmptyState title="暂无真实组合"
        action={<Button asChild variant="outline"><Link href="/portfolio/resonance?mode=live">前往实盘跟踪</Link></Button>}>
        启动实盘时可同时建立账户。独立记账可在这里登记期初余额与持仓。
      </EmptyState>
    </AccountScopePanel>
    {account ? <>
      <AccountBalance account={account} baseCurrency={portfolio?.base_currency} />
      <AccountViews key={account.id} access={access} account={account}
        initialVersion={account.id === initialAccount ? initialVersion : undefined} />
    </> : null}
  </WorkspacePage>;
}

function AccountBalance({ account, baseCurrency }: { account: ActualAccount; baseCurrency?: string }) {
  return <Card>
    <CardHeader layout="toolbar">
      <div className="grid min-w-0 gap-1">
        <CardTitle asChild><h2 className="break-words">{account.name}</h2></CardTitle>
        <p className="text-xs text-muted-foreground">
          账户币种 {account.currency}{baseCurrency ? ` · 基准币种 ${baseCurrency}` : ""}
        </p>
      </div>
    </CardHeader>
    <CardContent layout="pair" spacing="compact">
      <WorkspaceMetric label="账面现金" value={account.cash_balance} />
      <WorkspaceMetric label="可用现金" value={account.available_cash} />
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
    setNotice(`已记录第 ${record.version} 版期初记录。`);
    void Promise.all([
      client.invalidateQueries({ queryKey: key }),
      client.invalidateQueries({ queryKey: ["actual-accounts", owner, portfolio] }),
      client.invalidateQueries({ queryKey: ["actual-positions", owner, account.id] }),
      client.invalidateQueries({ queryKey: ["actual-lots", owner, account.id] }),
    ]);
  }
  return <Card id="opening-history" className="scroll-mt-32">
    <CardHeader><InlineGroup justify="between" spacing="default">
      <CardTitle asChild><h2>期初与修正历史</h2></CardTitle>
      <InlineGroup align="stretch">
        <Button variant="outline" disabled={latest.isFetching} onClick={() => void latest.refetch()}>刷新期初</Button>
        {canWrite && latest.isSuccess ? <OpeningDialog
          key={current?.version ?? 0} account={account} token={token} current={current} onSaved={saved} /> : null}
      </InlineGroup>
    </InlineGroup></CardHeader>
    <CardContent layout="stack">
      {notice ? <p role="status" className="text-sm">{notice}</p> : null}
      {page.isPending || (version !== undefined && precise.isPending) ? <LoadingState>正在读取期初版本</LoadingState> : null}
      {page.isError ? <ApiErrorAlert error={page.error} onRetry={() => void page.refetch()} /> : null}
      {version !== undefined && precise.isError ? <ApiErrorAlert error={precise.error} onRetry={() => void precise.refetch()} /> : null}
      {latest.isSuccess && !current ? <EmptyState title="尚未确认期初记录">核对券商凭据后，可确认期初余额、持仓和成本。</EmptyState> : null}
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
  return <ContentLayout spacing="compact">
    <InlineGroup>
      <h3 className="font-semibold">期初记录第 {record.version} 版</h3><Badge variant="outline">{current ? "最新确认" : "历史版本"}</Badge>
    </InlineGroup>
    <dl className="grid gap-3 break-words text-sm sm:grid-cols-2">
      <div><dt className="text-muted-foreground">期初日期与确认时间</dt><dd>{record.effective_on} · {formatChinaDateTime(record.recorded_at)}</dd></div>
      <div><dt className="text-muted-foreground">期初现金余额与可用现金</dt><dd>{record.cash_balance} / {record.available_cash} {record.currency}</dd></div>
      <div><dt className="text-muted-foreground">来源凭据</dt><dd>{record.source_reference}</dd></div>
      <div><dt className="text-muted-foreground">{record.version === 1 ? "核对说明" : "修正说明"}</dt><dd className="whitespace-pre-wrap">{record.reason}</dd></div>
    </dl>
    {record.holdings.length ? <PagedItems key={record.version} items={record.holdings} label="期初持仓">{(visible) => <ul className="divide-y">{visible.map((holding) => <li className="break-words py-2 text-sm" key={holding.instrument_id}>
      <p className="font-medium">{holding.market} · {instrumentLink(holding.symbol, holding.instrument_name, holding.market)}</p>
      <p>数量 {holding.quantity} · 可用 {holding.available_quantity} · 期初参考价 {holding.reference_price}</p>
      <ul className="list-disc pl-4 text-muted-foreground">{holding.lots.map((lot, index) =>
        <li key={index}>{lot.opened_on} · 批次数量 {lot.quantity} · 总成本 {lot.cost_basis} {record.currency}</li>
      )}</ul>
    </li>)}</ul>}</PagedItems> : <p className="text-sm text-muted-foreground">此版本无期初持仓。</p>}
  </ContentLayout>;
}

function AccountViews({ access, account, initialVersion }: {
  access: Access; account: ActualAccount; initialVersion?: number;
}) {
  const [view, setView] = useState(initialVersion ? "opening" : "positions");
  const [showMethods, setShowMethods] = useState(false);
  const { token, owner } = access;
  const positions = useQuery({
    queryKey: ["actual-positions", owner, account.id],
    queryFn: ({ signal }) => fetchAccountPositions(token, account.portfolio_id, account.id, signal), retry: false,
  });
  const lots = useQuery({
    queryKey: ["actual-lots", owner, account.id], enabled: view === "lots",
    queryFn: ({ signal }) => fetchAccountLots(token, account.portfolio_id, account.id, signal), retry: false,
  });
  const items = positions.isError ? undefined : positions.data;
  const batch = lots.isError ? undefined : lots.data;
  const symbols = new Map(items?.map((row) => [row.instrument_id, instrumentLink(row.symbol, undefined, row.market)]));
  return <Tabs value={view} activationMode="manual" onValueChange={(next) => {
    setView(next);
    if (next === "methods") setShowMethods(true);
  }}>
    <TabsList level={2} aria-label={account.name + "账户明细"}>
      <TabsTrigger value="positions">持仓</TabsTrigger>
      <TabsTrigger value="lots">成本批次</TabsTrigger>
      <TabsTrigger value="methods">投资归属</TabsTrigger>
      <TabsTrigger value="opening">期初记录</TabsTrigger>
    </TabsList>
    <TabsContent value="positions" forceMount hidden={view !== "positions"}>
      <Card>
        <CardHeading level={2} title="账户持仓" />
        <CardContent>
          {positions.isPending ? <LoadingState>正在读取持仓</LoadingState> : null}
          {positions.isError ? <ApiErrorAlert error={positions.error} onRetry={() => void positions.refetch()} /> : null}
          {items && !items.length ? <EmptyState title="暂无持仓" action={
            <Button variant="outline" onClick={() => setView("opening")}>核对期初记录</Button>
          } /> : null}
          {items?.length ? <StockList scope="account-positions" label="账户持仓" rows={items} rowKey={item => item.id}
            pageSize={20} resetKey={account.id} columns={[
              { id: "security", label: "证券", value: item => item.symbol, render: item => <>{item.market} · {instrumentLink(item.symbol, undefined, item.market)}</> },
              { id: "quantity", label: "数量", numeric: true, value: item => Number(item.quantity), render: item => item.quantity },
              { id: "available", label: "可用数量", numeric: true, value: item => Number(item.available_quantity), render: item => item.available_quantity },
              { id: "cost", label: "单位成本", numeric: true, value: item => Number(item.average_cost), render: item => `${item.average_cost} ${account.currency}` },
              { id: "industry", label: "行业", detail: true, value: item => item.industry, render: item => item.industry ?? "—" },
              { id: "price", label: "账面单价", numeric: true, detail: true, value: item => Number(item.last_price), render: item => `${item.last_price} ${account.currency}` },
              { id: "marketValue", label: "持仓市值", numeric: true, detail: true, value: item => Number(item.market_value), render: item => `${item.market_value} ${account.currency}` },
              { id: "updated", label: "账本更新时间", detail: true, value: item => Date.parse(item.updated_at), render: item => formatChinaDateTime(item.updated_at) },
            ]} /> : null}
        </CardContent>
      </Card>
    </TabsContent>
    <TabsContent value="lots">
      <Card>
        <CardHeading level={2} title="有效成本批次" />
        <CardContent>
          {lots.isPending ? <LoadingState>正在读取成本批次</LoadingState> : null}
          {lots.isError ? <ApiErrorAlert error={lots.error} onRetry={() => void lots.refetch()} /> : null}
          {batch && !batch.length ? <EmptyState title="暂无有效批次">该账户暂无仍有持仓余额的成本批次。</EmptyState> : null}
          {batch?.length ? <PagedItems items={batch} label="成本批次">{(visible) => (
            <Table scrollLabel="成本批次表格滚动区">
              <TableColumns columns={["证券", "取得时间", { label: "剩余数量", numeric: true }, { label: "剩余成本", numeric: true }, "来源"]} />
              <TableBody>{visible.map((item) => {
                const version = item.provenance.opening_version;
                return <TableRow key={item.id}>
                  <TableCell>{symbols.get(item.instrument_id) ?? item.instrument_id}</TableCell>
                  <TableCell>{formatChinaDateTime(item.opened_at)}</TableCell>
                  <TableCell numeric>{item.remaining_quantity}</TableCell>
                  <TableCell numeric>{item.remaining_cost_basis} {item.currency}</TableCell>
                  <TableCell>{item.source_type === "opening_fact" && typeof version === "number" ?
                    <Button asChild size="sm" variant="outline"><Link href={portfolioHref(account, version)} onClick={() => { if (initialVersion === version) setView("opening"); }}>期初第 {version} 版</Link></Button>
                    : item.source_type === "external_fact_import" && item.source_id
                      ? <Button asChild size="sm" variant="outline"><Link href={`/decisions/external-facts?${new URLSearchParams({
                        portfolio: account.portfolio_id, account: account.id, batch: item.source_id,
                      })}#statement-review`}>对应账单</Link></Button>
                      : "其他账本记录"}</TableCell>
                </TableRow>;
              })}</TableBody>
            </Table>
          )}</PagedItems> : null}
        </CardContent>
      </Card>
    </TabsContent>
    <TabsContent value="methods" forceMount hidden={view !== "methods"}>
      {showMethods && <MethodAllocations account={account} {...access} embedded />}
    </TabsContent>
    <TabsContent value="opening">
      <OpeningHistoryPanel access={access} account={account} initialVersion={initialVersion} />
    </TabsContent>
  </Tabs>;
}
