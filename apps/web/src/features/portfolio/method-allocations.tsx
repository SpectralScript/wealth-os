"use client";

import { instrumentLink } from "@/features/market/instrument-link";
import { useStockLabel } from "@/features/market/stock-label";
import { PagedItems } from "@/components/ui/paged-items";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { InputField } from "@/components/ui/input-field";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { SelectField } from "@/components/ui/select-field";
import { Table, TableBody, TableCell, TableColumns, TableRow } from "@/components/ui/table";
import { createRequestId } from "@/lib/api/core";
import { readMethods, saveMethods, type ActualAccount, type AllocationCommand, type AllocationView } from "@/lib/api/portfolio-opening";
import { formatChinaDateTime } from "@/lib/time";

const methods = { manual: "主观投资", quant: "量化交易", unassigned: "未分配" };
const kinds = { lot: "成本批次", dividend: "税后股息", interest: "融资利息", adjustment: "现金对账差额" };
type Props = { account: ActualAccount; token: string; owner: string; canWrite: boolean };

export function MethodAllocations(props: Props & { embedded?: boolean }) {
  const [open, setOpen] = useState(Boolean(props.embedded));
  const [version, setVersion] = useState<number | null>(null);
  const { account, token, owner } = props;
  const query = useQuery({
    queryKey: ["methods", owner, account.id, version],
    enabled: open, retry: false, refetchOnWindowFocus: false,
    queryFn: ({ signal }) => readMethods(account, token, version, signal),
  });
  return <Card density="compact">
    <CardHeader layout="toolbar">
      <CardTitle asChild><h2>投资方法归属</h2></CardTitle>
      {!props.embedded && <Button size="sm" variant="outline" aria-expanded={open} onClick={() => setOpen(!open)}>
        {open ? "收起归属" : "核对资金与批次"}
      </Button>}
    </CardHeader>
    {open && <CardContent layout="grid">
      {query.isPending && <LoadingState>核对已确认账本</LoadingState>}
      {query.isError && <ApiErrorAlert error={query.error} onRetry={() => void query.refetch()} />}
      {query.data && <AllocationEditor key={`${version}-${query.data.version}-${query.data.basis}`}
        {...props} view={query.data} historical={version !== null} navigate={setVersion} reload={() => void query.refetch()} />}
    </CardContent>}
  </Card>;
}

function AllocationEditor({ view, historical, navigate, reload, account, token, owner, canWrite }: Props & {
  view: AllocationView; historical: boolean; navigate: (version: number | null) => void; reload: () => void;
}) {
  const stockLabel = useStockLabel();
  const client = useQueryClient();
  const [draft, setDraft] = useState<AllocationCommand>({
    version: view.version, basis: view.basis, reason: "",
    manual: view.totals[0].cash, quant: view.totals[1].cash,
    assignments: Object.fromEntries(view.items.map((row) => [row.id, row.method ?? "unassigned"])),
  });
  const request = useRef<{ body: string; key: string } | null>(null);
  const save = useMutation({
    mutationFn: () => {
      const body = JSON.stringify(draft);
      if (request.current?.body !== body) request.current = { body, key: createRequestId() };
      return saveMethods(account, token, draft, request.current.key);
    },
    onSuccess: (data) => {
      client.setQueryData(["methods", owner, account.id, null], data);
      void client.invalidateQueries({ queryKey: ["methods", owner, account.id, null] });
    },
  });
  const editable = canWrite && !historical;
  const invalid = [draft.manual, draft.quant].some((value) => !/^\d+(\.\d{1,4})?$/.test(String(value))) ||
    Math.round(Number(draft.manual) * 10000) + Math.round(Number(draft.quant) * 10000) > Math.round(Number(view.available) * 10000);
  return <>
    <CardDescription>
      {historical ? "历史快照" : "当前账本"} · {view.currency} · 余额 {view.balance} · 可用 {view.available}。
      仅用于分析，实盘策略仍按整个绑定账户计算。已实现净额包含扣费后卖出损益、税后股息和已付利息，不含浮盈和未偿负债。
    </CardDescription>
    {view.recorded_at && <p role="status" className="text-sm">第 {view.version} 版 · {formatChinaDateTime(view.recorded_at)} · {view.reason}</p>}
    {view.changed && <p role="status" className="text-sm text-warning">账本已有变化，现金已转为未分配。请核对新增批次和余额。</p>}
    <Table aria-label="已确认的投资方法归属">
      <TableColumns columns={["方法", { label: "可用现金", numeric: true }, { label: "持仓成本", numeric: true }, { label: "已实现净额", numeric: true }]} />
      <TableBody>{view.totals.map((row) => <TableRow key={row.method}><TableCell>{methods[row.method]}</TableCell>
        <TableCell numeric>{row.cash}</TableCell><TableCell numeric>{row.cost}</TableCell><TableCell numeric>{row.realized}</TableCell>
      </TableRow>)}</TableBody>
    </Table>
    <InlineGroup align="stretch">
      {view.version > 1 && <Button variant="outline" size="sm" disabled={save.isPending} onClick={() => navigate(view.version - 1)}>上一版</Button>}
      {view.changed && <Button variant="outline" size="sm" onClick={() => navigate(view.version)}>上次确认快照</Button>}
      {historical ? <Button variant="outline" size="sm" onClick={() => navigate(null)}>回到当前</Button> :
        <Button variant="outline" size="sm" disabled={save.isPending} onClick={reload}>刷新账本</Button>}
    </InlineGroup>
    {editable && <FieldGroup layout="filters">
      {(["manual", "quant"] as const).map((key) => <Field key={key}>
        <FieldLabel htmlFor={"cash-" + key}>{methods[key]}可用现金（{view.currency}）</FieldLabel>
        <Input id={"cash-" + key} inputMode="decimal" disabled={save.isPending} value={draft[key]}
          onChange={(event) => setDraft({ ...draft, [key]: event.target.value })} />
      </Field>)}
    </FieldGroup>}
    {invalid && <p role="alert" className="text-sm text-danger">请填写非负金额，最多四位小数，合计不得超过可用现金。</p>}
    {view.items.length > 0 && <PagedItems items={view.items} label="批次归属">{(visible) => (
      <Table scrollLabel="按批次核对投资方法" aria-label="批次归属">
        <TableColumns columns={["标的与日期", { label: "剩余数量", numeric: true }, { label: "剩余成本", numeric: true }, { label: "已实现净额", numeric: true }, "归属"]} />
        <TableBody>{visible.map((row) => <TableRow key={row.id}>
          <TableCell>{instrumentLink(row.symbol)} · {kinds[row.kind]}<p className="text-xs text-muted-foreground">{row.date} · {row.id.slice(0,8)}</p></TableCell>
          <TableCell numeric>{row.kind === "lot" ? row.quantity : "—"}</TableCell>
          <TableCell numeric>{row.kind === "lot" ? row.cost : "—"}</TableCell>
          <TableCell numeric>{row.realized}</TableCell>
          <TableCell>{editable ? <SelectField className="min-w-32 [&_label]:sr-only" id={"method-" + row.id}
            label={stockLabel(row.symbol) + " " + row.date + " " + row.id + " 归属"} options={methods}
            disabled={save.isPending} value={draft.assignments[row.id]} onChange={(method) =>
              setDraft({ ...draft, assignments: { ...draft.assignments, [row.id]: method as keyof typeof methods } })} />
            : methods[row.method ?? "unassigned"]}</TableCell>
        </TableRow>)}</TableBody>
      </Table>
    )}</PagedItems>}
    {editable && <FieldGroup>
      <InputField label="归属依据" id="allocation-reason" maxLength={1000} value={draft.reason} disabled={save.isPending}
        onChange={(event) => setDraft({ ...draft, reason: event.target.value })} />
      {save.isError && <ApiErrorAlert error={save.error} />}
      <Button className="w-fit" disabled={!draft.reason.trim() || invalid || save.isPending} onClick={() => save.mutate()}>
        {save.isPending ? "正在确认" : "确认归属并保存新版本"}
      </Button>
    </FieldGroup>}
  </>;
}
