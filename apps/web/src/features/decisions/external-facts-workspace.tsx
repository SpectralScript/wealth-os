"use client";

import { instrumentLink } from "@/features/market/instrument-link";
import { BrokerChecklist } from "./broker-checklist";
import { WorkspaceGroup } from "@/components/layout/page-layout";
import { ContentLayout } from "@/components/ui/content-layout";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { FactGrid } from "@/components/ui/fact-grid";
import { InlineGroup } from "@/components/layout/inline-group";
import { useAccountScope } from "@/features/portfolio/use-account-scope";
import { AccountScopePanel } from "@/features/portfolio/account-scope-panel";
import { WorkspacePage } from "@/components/layout/workspace-page";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Pager, useCursorPager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { fetchExternalFact, fetchExternalFacts, recheckStatement, withdrawStatement, type Batch, type BatchDetail, type FactRow } from "@/lib/api/external-facts";
import {  type ActualAccount } from "@/lib/api/portfolio-opening";
import { formatChinaDateTime } from "@/lib/time";

import { StatementDecisionDialog, UploadStatementDialog } from "./external-fact-forms";
import { cashBreakdown } from "./settlement";
import { ManualFactsDialog } from "./manual-fact-form";

const statuses = { review: "待人工确认", blocked: "存在阻断", confirmed: "已确认", reversed: "已冲销" };
const rowLabels = { broker_check: "券商对账", balance: "现金余额", position: "持仓", trade: "成交", cash_flow: "资金流水", corporate_action: "公司行动" };

type Selection = { portfolio?: string; account?: string; batch?: string };
type Props = Selection & { prefill?: { market?: string; symbol?: string } };
type Access = { token: string; owner: string; canWrite: boolean };

function batchHref(account: ActualAccount, batch: string) {
  const params = new URLSearchParams({ portfolio: account.portfolio_id, account: account.id, batch });
  return `/decisions/external-facts?${params}#statement-review`;
}

export function ExternalFactsWorkspace(props: Props) {
  const session = useSession();
  if (session.status === "loading") return <LoadingState>正在恢复登录状态</LoadingState>;
  if (!session.accessToken || !session.user) return <LoginRequiredState>登录后查看本人账户的券商流水。</LoginRequiredState>;
  const roles = [...session.user.roles].sort();
  const access = {
    token: session.accessToken, owner: `${session.user.id}:${roles.join(",")}`,
    canWrite: roles.some((role) => role === "admin" || role === "trader"),
  };
  return <Workspace key={`${access.owner}:${props.portfolio ?? ""}:${props.account ?? ""}:${props.batch ?? ""}`} {...props} access={access} />;
}

function Workspace({ portfolio, account, batch, prefill, access }: Props & { access: Access }) {
  const [selection, setSelection] = useState<Selection>({ portfolio, account, batch });
  const accountScope = useAccountScope(access, selection);
  const { account: active } = accountScope;
  return <WorkspacePage title="流水与对账" description="核对券商成交、费用、分红和出入金，确认后入账。实盘已录入的成交无需重复登记。">
    <AccountScopePanel current="/decisions/external-facts" prefix="external" scope={accountScope}
      selection={selection} onChange={setSelection}>
      <EmptyState title="暂无真实组合" action={
        <Button asChild variant="outline"><Link href="/portfolio/accounts">查看组合账户</Link></Button>
      }>先登记真实账户与期初记录。</EmptyState>
    </AccountScopePanel>
    {active ? <BatchWorkspace key={active.id} account={active} access={access}
      initialBatch={selection.batch} prefill={prefill} /> : null}
  </WorkspacePage>;
}

function BatchWorkspace({ access, account, initialBatch, prefill }: {
  access: Access; account: ActualAccount; initialBatch?: string; prefill?: Props["prefill"];
}) {
  const client = useQueryClient();
  const [cursor, setCursor, cursorPath] = useCursorPager();
  const [selected, setSelected] = useState(initialBatch);
  const { token, owner, canWrite } = access;
  const { id, portfolio_id: portfolio } = account;
  const key = ["external-fact-batches", owner, id];
  const list = useQuery({
    queryKey: [...key, "page", cursor],
    queryFn: ({ signal }) => fetchExternalFacts(token, portfolio, id, cursor, signal), retry: false,
  });
  const detail = useQuery({
    queryKey: [...key, "detail", selected],
    queryFn: ({ signal }) => fetchExternalFact(token, portfolio, id, selected ?? "", signal),
    enabled: Boolean(selected), retry: false,
  });
  const withdraw = useMutation({mutationFn: (value: Batch) => withdrawStatement(token,value), onSuccess:saved});
  const recheck = useMutation({
    mutationFn: (value: Batch) => recheckStatement(token, value), onSuccess: saved,
  });
  function saved(value: BatchDetail) {
    client.setQueryData([...key, "detail", value.id], value);
    setSelected(value.id);
    void Promise.all([
      client.invalidateQueries({ queryKey: key }),
      client.invalidateQueries({ queryKey: ["resonance"] }),
      client.invalidateQueries({ queryKey: ["actual-accounts", owner, portfolio] }),
      client.invalidateQueries({ queryKey: ["actual-positions", owner, id] }),
      client.invalidateQueries({ queryKey: ["actual-lots", owner, id] }),
    ]);
  }
  const page = list.isError ? undefined : list.data;
  const checked = detail.isError ? undefined : detail.data;
  return <WorkspaceGroup aria-label="流水与账单复核">
    {!selected && <Card>
      <CardHeader><InlineGroup justify="between" spacing="default">
        <CardTitle asChild><h2>账户流水批次</h2></CardTitle>
        {canWrite ? <InlineGroup align="stretch">
          <ManualFactsDialog token={token} portfolio={portfolio} account={id} currency={account.currency}
            openingCash={{ balance: Number(account.cash_balance), cash: Number(account.available_cash) }}
            accountName={account.name} onSaved={saved} prefill={prefill} />
          <UploadStatementDialog token={token} portfolio={portfolio} account={id} onSaved={saved} />
        </InlineGroup> : null}
      </InlineGroup></CardHeader>
      <CardContent layout="stack">
        {canWrite && account.currency === "CNY" ? <BrokerChecklist token={token} portfolio={portfolio} account={id} currency={account.currency} accountName={account.name} onSaved={saved} /> : null}
        {list.isPending ? <LoadingState>正在读取账户流水</LoadingState> : null}
        {list.isError ? <ApiErrorAlert error={list.error} onRetry={() => void list.refetch()} /> : null}
        {page && !page.items.length ? <EmptyState title="暂无账户流水">可手工录入，也可导入与当前账户余额衔接、币种一致的 CSV 账单。</EmptyState> : null}
        {page?.items.length ? <ul className="divide-y">{page.items.map((item) => <li key={item.id} className="flex min-w-0 flex-wrap items-center justify-between gap-2 py-3">
          <div className="min-w-0">
            <p className="break-words font-medium">{item.source_file_name}</p>
            <p className="text-sm text-muted-foreground">{item.period_end ?? "日期待核对"} · {item.row_count} 行</p>
          </div>
          <InlineGroup>
            <Badge variant={item.status === "blocked" ? "destructive" : "secondary"}>{statuses[item.status]}</Badge>
            <Button asChild size="sm" variant="outline"><Link href={batchHref(account, item.id)}>查看批次</Link></Button>
          </InlineGroup>
        </li>)}</ul> : null}
        {page && (cursor || page.next_cursor) ? <Pager label="外部事实" path={cursorPath} next={page.next_cursor} onChange={setCursor} disabled={list.isFetching} /> : null}
      </CardContent>
    </Card>}
    {selected ? <Card id="statement-review" className="scroll-mt-32">
      <CardHeader><InlineGroup justify="between" spacing="default">
        <CardTitle asChild><h2>账单复核</h2></CardTitle>
        <InlineGroup align="stretch">
          <Button variant="outline" onClick={() => {
            setSelected(undefined);
            const url = new URL(window.location.href);
            url.searchParams.delete("batch");
            url.hash = "";
            window.history.replaceState(null, "", url);
          }}>返回流水批次</Button>
          <Button variant="outline" onClick={() => void detail.refetch()} disabled={detail.isFetching}>刷新记录</Button>
          {canWrite && checked?.status === "review" && <Button variant="outline" disabled={withdraw.isPending} onClick={()=>withdraw.mutate(checked)}>撤回待确认记录</Button>}
          {canWrite && checked && (checked.status === "review" || checked.status === "blocked") ?
            <Button variant="outline" disabled={recheck.isPending} onClick={() => recheck.mutate(checked)}>重新核对</Button> : null}
        </InlineGroup>
      </InlineGroup></CardHeader>
      <CardContent layout="stack">
        {detail.isPending ? <LoadingState>正在读取账单明细</LoadingState> : null}
        {detail.isError ? <ApiErrorAlert error={detail.error} onRetry={() => void detail.refetch()} /> : null}
        {withdraw.isError && <ApiErrorAlert error={withdraw.error} />}
        {recheck.isError ? <ApiErrorAlert error={recheck.error} /> : null}
        {checked ? <BatchFacts account={account} batch={checked} /> : null}
        {canWrite && checked ? <InlineGroup align="stretch">
          {checked.status === "review" ? <StatementDecisionDialog key={`confirm:${checked.review_version}`} token={token} batch={checked} action="confirm" onSaved={saved} /> : null}
          {checked.status === "confirmed" ? <StatementDecisionDialog key={`reverse:${checked.review_version}`} token={token} batch={checked} action="reverse" onSaved={saved} /> : null}
        </InlineGroup> : null}
      </CardContent>
    </Card> : null}
  </WorkspaceGroup>;
}

export function BatchFacts({ account, batch, showFinancing = true }: { showFinancing?: boolean; account: Pick<ActualAccount, "id" | "portfolio_id">; batch: BatchDetail }) {
  const params = new URLSearchParams({ portfolio: account.portfolio_id, account: account.id });
  return <>
    <InlineGroup>
      <h3 className="break-words font-semibold">{batch.source_file_name}</h3>
      <Badge variant={batch.status === "blocked" ? "destructive" : "secondary"}>{statuses[batch.status]}</Badge>
    </InlineGroup>
    <FactGrid columns={2} className="gap-3 text-sm">
      <div><dt className="text-muted-foreground">账单期间</dt><dd>{batch.period_start ?? "待核对"} 至 {batch.period_end ?? "待核对"} · {batch.currency}</dd></div>
      <div className="min-w-0"><dt className="text-muted-foreground">{batch.source_kind === "manual" ? "手工原文 SHA-256" : "源文件 SHA-256"}</dt><dd className="break-all">{batch.source_sha256}</dd></div>
      {batch.manual_balances ? <div>
        <dt className="text-muted-foreground">券商期末现金</dt>
        <dd>余额 {batch.manual_balances.cash_balance} {batch.currency}{cashBreakdown(batch.manual_balances.cash_balance, batch.manual_balances.available_cash, batch.currency)}</dd>
      </div> : null}
      {batch.baseline_id ? <div>
        <dt className="text-muted-foreground">匹配依据</dt>
        <dd className="break-all">{batch.baseline_kind === "opening" ? "已确认期初" : "已确认外部账单"} · {batch.baseline_id}</dd>
      </div> : null}
    </FactGrid>
    <div><Button asChild size="sm" variant="outline"><Link href={`/portfolio/accounts?${params}`}>查看真实账户</Link></Button></div>
    {batch.findings.length ? <Alert variant={batch.blocking_count ? "destructive" : "default"}>
      <AlertTitle>{batch.blocking_count ? "先处理阻断差异" : batch.status === "review" ? "实际金额需人工核对" : "已记录人工复核差异"}</AlertTitle>
      <AlertDescription>
        <ul className="list-disc pl-4">{batch.findings.map((item, index) => (
          <li className="break-words" key={`${item.code}:${index}`}>{item.row_number ? `第 ${item.row_number} 行 · ` : ""}{item.message}</li>
        ))}</ul>
        {batch.blocking_count ? <p>{batch.source_kind === "manual"
          ? "可重新核对本批次，也可补正后保存新批次。"
          : "来源数据补齐后可重新核对。改正账单内容时请导入修订文件，原批次继续保留。"}</p> : null}
      </AlertDescription>
    </Alert> : null}
    {batch.rows.length ? <Table className="block sm:table">
      <TableHeader className="sr-only sm:not-sr-only sm:table-header-group">
        <TableRow><TableHead>行号</TableHead><TableHead>日期</TableHead><TableHead>类型</TableHead><TableHead>账单明细</TableHead></TableRow>
      </TableHeader>
      <TableBody className="block sm:table-row-group">{batch.rows.map((row) => <TableRow key={row.source_row_hash}
        className="grid grid-cols-[auto_auto_1fr] items-baseline gap-x-3 gap-y-1 py-3 sm:table-row sm:py-0">
        <TableCell className="whitespace-nowrap p-0 text-muted-foreground sm:p-4"><span className="sm:sr-only">行 </span>{row.row_number}</TableCell>
        <TableCell className="whitespace-nowrap p-0 text-muted-foreground sm:p-4">{row.record_date}</TableCell>
        <TableCell className="min-w-0 p-0 font-medium sm:whitespace-nowrap sm:p-4">{rowLabels[row.record_type as keyof typeof rowLabels] ?? row.record_type}</TableCell>
        <TableCell className="col-span-3 min-w-0 whitespace-normal break-words p-0 sm:p-4">{describeRow(row, showFinancing)}</TableCell>
      </TableRow>)}</TableBody>
    </Table> : null}
    {batch.postings.length ? <ContentLayout spacing="tight">
      <h4 className="text-sm font-semibold">账本回执</h4>
      <ul className="divide-y text-sm">{batch.postings.map((posting) => <li key={posting.id} className="break-words py-2">
        <p className="font-medium">{posting.action === "confirm" ? "确认" : "冲销"} · 现金变动 {posting.cash_delta} {posting.currency}</p>
        <p className="text-muted-foreground">{formatChinaDateTime(posting.recorded_at)} · {posting.reason}</p>
        {posting.reverses_id ? <p className="text-muted-foreground">原确认回执 {posting.reverses_id}</p> : null}
      </li>)}</ul>
    </ContentLayout> : null}
  </>;
}

function describeRow(row: FactRow, showFinancing: boolean) {
  const data = row.normalized_data;
  const security = instrumentLink(String(data.symbol ?? "待识别"), undefined, String(data.market || "CN"));
  if (row.record_type === "broker_check") {
    const contracts = Array.isArray(data.contracts) ? data.contracts.map((v) =>
      <span key={v.contract_id}> · 合约 {v.contract_id} · {v.symbol} · {v.opened} 至 {v.maturity} · 剩余本金 {v.principal} 元 · {({active:"未展期",pending:"展期审核中",extended:"展期已确认",rejected:"展期未通过"} as Record<string,string>)[v.status]}</span>) : null;
    const holdings = Object.entries(data.sellable ?? {}).map(([code, qty]) => <span key={code}> · {instrumentLink(code)} 可卖 {String(qty)} 股</span>);
    if (!showFinancing) return <>
      {data.cash_adjustment != null ? `现金对账差额 ${data.cash_adjustment} 元 · ${data.adjustment_reason}` : "现金与持仓核对"}
      {holdings}
    </>;
    return <>{`${data.financing_limit==null?"":"融资总上限 "+data.financing_limit+" 元 · "}融资负债 ${data.debt} 元 · 剩余额度 ${data.credit} 元 · 本批借入 ${data.borrowed} 元 · 归还 ${data.repaid} 元 · 已付利息 ${data.interest_paid} 元`}{data.cash_adjustment != null ? ` · 现金对账差额 ${data.cash_adjustment} 元 · ${data.adjustment_reason}` : null}{holdings}{contracts}{data.unpaid_interest!=null ? " · 未付利息 "+data.unpaid_interest+" 元" : null}</>;
  }
  if (row.record_type === "balance") return `余额 ${data.cash_balance}${cashBreakdown(String(data.cash_balance), String(data.available_cash), String(data.currency ?? ""))}`;
  if (row.record_type === "position") return <>{security}{` · 数量 ${data.quantity} · 单位成本 ${data.average_cost}`}</>;
  if (row.record_type === "trade") return <>{security}{` · ${data.side === "buy" ? "买入" : "卖出"} ${data.quantity} · 成交单价 ${data.price} · 费用 ${data.fee}（佣金 ${data.commission}、印花税 ${data.tax}、过户费 ${data.transfer_fee ?? "—"}、其他 ${data.other_fee}） · 成交净额 ${data.net_cash_effect}${!showFinancing || data.financing_amount == null ? "" : Number(data.financing_amount) > 0 ? (data.side === "buy" ? " · 融资借入 " : " · 卖券还本 ")+data.financing_amount+" 元" : data.side === "buy" ? " · 现金买入" : " · 普通卖出"}`}</>;
  if (row.record_type === "cash_flow") return `${data.cash_flow_type === "deposit" ? "入金" : "出金"} · ${data.amount}`;
  if (row.record_type === "corporate_action") {
    const expected = data.expected_entitlement;
    const reference = expected && typeof expected === "object" && "gross" in expected && "tax" in expected
      ? ` · 匹配权益税前金额 ${expected.gross}、预扣税 ${expected.tax}` : "";
    return <>{security}{` · 实际税前金额 ${data.actual_gross_cash}、预扣税 ${data.actual_tax}、净现金 ${data.actual_net_cash}${reference}`}</>;
  }
  return "待核对";
}
