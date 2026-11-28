"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Pager } from "@/components/ui/cursor-pager";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { useSession } from "@/features/auth/session-context";
import { fetchExternalFact, fetchExternalFacts, recheckStatement, type Batch, type BatchDetail, type FactRow } from "@/lib/api/external-facts";
import { fetchActualAccounts, fetchActualPortfolios, type ActualAccount } from "@/lib/api/portfolio-opening";
import { formatChinaDateTime } from "@/lib/time";

import { StatementDecisionDialog, UploadStatementDialog } from "./external-fact-forms";
import { ManualFactsDialog } from "./manual-fact-form";

const statuses = { review: "待人工确认", blocked: "存在阻断", confirmed: "已确认", reversed: "已冲销" };
const rowLabels = { balance: "现金余额", position: "持仓", trade: "成交", cash_flow: "资金流水", corporate_action: "公司行动" };

type Mode = "external-facts" | "reconciliation";
type Selection = { portfolio?: string; account?: string; batch?: string };
type Props = Selection & { mode: Mode; prefill?: { market?: string; symbol?: string } };
type Access = { token: string; owner: string; canWrite: boolean };

function batchHref(mode: Mode, account: ActualAccount, batch: string) {
  const params = new URLSearchParams({ portfolio: account.portfolio_id, account: account.id, batch });
  return `/decisions/${mode}?${params}#statement-review`;
}

export function ExternalFactsWorkspace(props: Props) {
  const session = useSession();
  if (session.status === "loading") return <LoadingState>正在恢复登录状态</LoadingState>;
  if (!session.accessToken || !session.user) return <LoginRequiredState>登录后查看本人真实账户的外部事实。</LoginRequiredState>;
  const roles = [...session.user.roles].sort();
  const access = {
    token: session.accessToken, owner: `${session.user.id}:${roles.join(",")}`,
    canWrite: roles.some((role) => role === "admin" || role === "trader"),
  };
  return <Workspace key={`${access.owner}:${props.mode}:${props.portfolio ?? ""}:${props.account ?? ""}:${props.batch ?? ""}`} {...props} access={access} />;
}

function Workspace({ mode, portfolio, account, batch, prefill, access }: Props & { access: Access }) {
  const [selection, setSelection] = useState<Selection>({ portfolio, account, batch });
  const { token, owner } = access;
  const portfolios = useQuery({
    queryKey: ["actual-portfolios", owner], queryFn: ({ signal }) => fetchActualPortfolios(token, signal), retry: false,
  });
  const items = portfolios.isError ? [] : portfolios.data ?? [];
  const chosen = selection.portfolio ? items.find((item) => item.id === selection.portfolio) : items[0];
  const accounts = useQuery({
    queryKey: ["actual-accounts", owner, chosen?.id],
    queryFn: ({ signal }) => fetchActualAccounts(token, chosen?.id ?? "", signal),
    enabled: Boolean(chosen), retry: false,
  });
  const rows = accounts.isError ? [] : accounts.data ?? [];
  const active = selection.account ? rows.find((item) => item.id === selection.account) : rows[0];
  return <PageStack>
    <PageHeader
      title={mode === "external-facts" ? "券商流水" : "账单对账"}
      description={mode === "external-facts"
        ? "记录券商 App 已发生的买卖、费用、现金分红和出入金。人工确认后更新账户账本。"
        : "核对券商流水与现有账本的差异，人工确认后更新账本。"}
    />
    {portfolios.isPending ? <LoadingState>正在读取真实组合</LoadingState> : null}
    {portfolios.isError ? <ApiErrorAlert error={portfolios.error} onRetry={() => void portfolios.refetch()} /> : null}
    {portfolios.isSuccess && !items.length ? <EmptyState title="暂无真实组合" action={
      <Button asChild variant="outline"><Link href="/portfolio/accounts">查看组合账户</Link></Button>
    }>先登记真实账户与期初事实。</EmptyState> : null}
    {items.length ? <Card><CardContent>
      <FieldGroup className="grid gap-4 sm:grid-cols-2">
        <OwnerSelect id="external-portfolio" label="真实组合" options={items} value={chosen?.id}
          onChange={(value) => setSelection({ portfolio: value })} />
        <OwnerSelect id="external-account" label="真实账户" options={rows} value={active?.id}
          onChange={(value) => setSelection({ portfolio: chosen?.id, account: value })} />
      </FieldGroup>
    </CardContent></Card> : null}
    {chosen && accounts.isPending ? <LoadingState>正在读取真实账户</LoadingState> : null}
    {chosen && accounts.isError ? <ApiErrorAlert error={accounts.error} onRetry={() => void accounts.refetch()} /> : null}
    {portfolios.isSuccess && items.length && !chosen || accounts.isSuccess && selection.account && !active ?
      <EmptyState title="未找到所选账本">请选择本人名下的真实账户。</EmptyState> : null}
    {active ? <BatchWorkspace key={active.id} mode={mode} account={active} access={access}
      initialBatch={selection.batch} prefill={prefill} /> : null}
  </PageStack>;
}

function OwnerSelect({ id, label, options, value, onChange }: {
  id: string; label: string; options: { id: string; name: string }[]; value?: string; onChange: (value: string) => void;
}) {
  return <Field>
    <FieldLabel htmlFor={id}>{label}</FieldLabel>
    <Select value={value ?? ""} onValueChange={onChange} disabled={!options.length}>
      <SelectTrigger id={id} className="w-full"><SelectValue placeholder={`选择${label}`} /></SelectTrigger>
      <SelectContent><SelectGroup>{options.map((row) => <SelectItem key={row.id} value={row.id}>{row.name}</SelectItem>)}</SelectGroup></SelectContent>
    </Select>
  </Field>;
}

function BatchWorkspace({ mode, access, account, initialBatch, prefill }: {
  mode: Mode; access: Access; account: ActualAccount; initialBatch?: string; prefill?: Props["prefill"];
}) {
  const client = useQueryClient();
  const [cursor, setCursor] = useState("");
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
  const recheck = useMutation({
    mutationFn: (value: Batch) => recheckStatement(token, value), onSuccess: saved,
  });
  function saved(value: BatchDetail) {
    client.setQueryData([...key, "detail", value.id], value);
    setSelected(value.id);
    void Promise.all([
      client.invalidateQueries({ queryKey: key }),
      client.invalidateQueries({ queryKey: ["actual-accounts", owner, portfolio] }),
      client.invalidateQueries({ queryKey: ["actual-positions", owner, id] }),
      client.invalidateQueries({ queryKey: ["actual-lots", owner, id] }),
    ]);
  }
  const page = list.isError ? undefined : list.data;
  const checked = detail.isError ? undefined : detail.data;
  return <>
    <Card>
      <CardHeader><div className="flex flex-wrap items-center justify-between gap-3">
        <CardTitle asChild><h2>账户流水批次</h2></CardTitle>
        {canWrite ? <div className="flex flex-wrap gap-2">
          <ManualFactsDialog token={token} portfolio={portfolio} account={id} currency={account.currency}
            accountName={account.name} onSaved={saved} prefill={prefill} />
          <UploadStatementDialog token={token} portfolio={portfolio} account={id} onSaved={saved} />
        </div> : null}
      </div></CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-4">
        {list.isPending ? <LoadingState>正在读取账户流水</LoadingState> : null}
        {list.isError ? <ApiErrorAlert error={list.error} onRetry={() => void list.refetch()} /> : null}
        {page && !page.items.length ? <EmptyState title="暂无账户流水">可手工登记券商流水，也可导入与当前账本相接的本币 CSV。</EmptyState> : null}
        {page?.items.length ? <ul className="divide-y">{page.items.map((item) => <li key={item.id} className="flex min-w-0 flex-wrap items-center justify-between gap-2 py-3">
          <div className="min-w-0">
            <p className="break-words font-medium">{item.source_file_name}</p>
            <p className="text-sm text-muted-foreground">{item.period_end ?? "日期待核对"} · {item.row_count} 行</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant={item.status === "blocked" ? "destructive" : "secondary"}>{statuses[item.status]}</Badge>
            <Button asChild size="sm" variant="outline"><Link href={batchHref(mode, account, item.id)}>查看批次</Link></Button>
          </div>
        </li>)}</ul> : null}
        {page && (cursor || page.next_cursor) ? <Pager cursor={cursor} next={page.next_cursor} onChange={setCursor} disabled={list.isFetching} /> : null}
      </CardContent>
    </Card>
    {selected ? <Card id="statement-review" className="scroll-mt-32">
      <CardHeader><div className="flex flex-wrap items-center justify-between gap-3">
        <CardTitle asChild><h2>账单复核</h2></CardTitle>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => void detail.refetch()} disabled={detail.isFetching}>刷新记录</Button>
          {canWrite && checked && (checked.status === "review" || checked.status === "blocked") ?
            <Button variant="outline" disabled={recheck.isPending} onClick={() => recheck.mutate(checked)}>重新核对</Button> : null}
        </div>
      </div></CardHeader>
      <CardContent className="flex min-w-0 flex-col gap-4">
        {detail.isPending ? <LoadingState>正在读取账单明细</LoadingState> : null}
        {detail.isError ? <ApiErrorAlert error={detail.error} onRetry={() => void detail.refetch()} /> : null}
        {recheck.isError ? <ApiErrorAlert error={recheck.error} /> : null}
        {checked ? <BatchFacts account={account} batch={checked} /> : null}
        {canWrite && checked ? <div className="flex flex-wrap gap-2">
          {checked.status === "review" ? <StatementDecisionDialog key={`confirm:${checked.review_version}`} token={token} batch={checked} action="confirm" onSaved={saved} /> : null}
          {checked.status === "confirmed" ? <StatementDecisionDialog key={`reverse:${checked.review_version}`} token={token} batch={checked} action="reverse" onSaved={saved} /> : null}
        </div> : null}
      </CardContent>
    </Card> : null}
  </>;
}

function BatchFacts({ account, batch }: { account: ActualAccount; batch: BatchDetail }) {
  const params = new URLSearchParams({ portfolio: account.portfolio_id, account: account.id });
  return <>
    <div className="flex flex-wrap items-center gap-2">
      <h3 className="break-words font-semibold">{batch.source_file_name}</h3>
      <Badge variant={batch.status === "blocked" ? "destructive" : "secondary"}>{statuses[batch.status]}</Badge>
    </div>
    <dl className="grid min-w-0 gap-3 text-sm sm:grid-cols-2">
      <div><dt className="text-muted-foreground">账单期间</dt><dd>{batch.period_start ?? "待核对"} 至 {batch.period_end ?? "待核对"} · {batch.currency}</dd></div>
      <div className="min-w-0"><dt className="text-muted-foreground">{batch.source_kind === "manual" ? "手工原文 SHA-256" : "源文件 SHA-256"}</dt><dd className="break-all">{batch.source_sha256}</dd></div>
      {batch.manual_balances ? <div>
        <dt className="text-muted-foreground">券商期末现金</dt>
        <dd>余额 {batch.manual_balances.cash_balance} · 可用 {batch.manual_balances.available_cash} {batch.currency}</dd>
      </div> : null}
      {batch.baseline_id ? <div>
        <dt className="text-muted-foreground">匹配依据</dt>
        <dd className="break-all">{batch.baseline_kind === "opening" ? "已确认期初" : "已确认外部账单"} · {batch.baseline_id}</dd>
      </div> : null}
    </dl>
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
        <TableRow><TableHead>行号</TableHead><TableHead>日期</TableHead><TableHead>类型</TableHead><TableHead>归一化事实</TableHead></TableRow>
      </TableHeader>
      <TableBody className="block sm:table-row-group">{batch.rows.map((row) => <TableRow key={row.source_row_hash}
        className="grid grid-cols-[auto_auto_1fr] items-baseline gap-x-3 gap-y-1 py-3 sm:table-row sm:py-0">
        <TableCell className="whitespace-nowrap p-0 text-muted-foreground sm:p-4"><span className="sm:sr-only">行 </span>{row.row_number}</TableCell>
        <TableCell className="whitespace-nowrap p-0 text-muted-foreground sm:p-4">{row.record_date}</TableCell>
        <TableCell className="min-w-0 p-0 font-medium sm:whitespace-nowrap sm:p-4">{rowLabels[row.record_type as keyof typeof rowLabels] ?? row.record_type}</TableCell>
        <TableCell className="col-span-3 min-w-0 whitespace-normal break-words p-0 sm:p-4">{describeRow(row)}</TableCell>
      </TableRow>)}</TableBody>
    </Table> : null}
    {batch.postings.length ? <div className="flex flex-col gap-2">
      <h4 className="text-sm font-semibold">账本回执</h4>
      <ul className="divide-y text-sm">{batch.postings.map((posting) => <li key={posting.id} className="break-words py-2">
        <p className="font-medium">{posting.action === "confirm" ? "确认" : "冲销"} · 现金变动 {posting.cash_delta} {posting.currency}</p>
        <p className="text-muted-foreground">{formatChinaDateTime(posting.recorded_at)} · {posting.reason}</p>
        {posting.reverses_id ? <p className="text-muted-foreground">原确认回执 {posting.reverses_id}</p> : null}
      </li>)}</ul>
    </div> : null}
  </>;
}

function describeRow(row: FactRow) {
  const data = row.normalized_data;
  if (row.record_type === "balance") return `余额 ${data.cash_balance} · 可用 ${data.available_cash}`;
  if (row.record_type === "position") return `${data.symbol ?? "待识别"} · 数量 ${data.quantity} · 单位成本 ${data.average_cost}`;
  if (row.record_type === "trade") return `${data.symbol ?? "待识别"} · ${data.side === "buy" ? "买入" : "卖出"} ${data.quantity} · 成交单价 ${data.price} · 费用 ${data.fee}（佣金 ${data.commission}、税费 ${data.tax}、其他 ${data.other_fee}） · 现金变动 ${data.net_cash_effect}`;
  if (row.record_type === "cash_flow") return `${data.cash_flow_type === "deposit" ? "入金" : "出金"} · ${data.amount}`;
  if (row.record_type === "corporate_action") {
    const expected = data.expected_entitlement;
    const reference = expected && typeof expected === "object" && "gross" in expected && "tax" in expected
      ? ` · 匹配权益税前金额 ${expected.gross}、预扣税 ${expected.tax}` : "";
    return `${data.symbol ?? "待识别"} · 实际税前金额 ${data.actual_gross_cash}、预扣税 ${data.actual_tax}、净现金 ${data.actual_net_cash}${reference}`;
  }
  return "待核对";
}
