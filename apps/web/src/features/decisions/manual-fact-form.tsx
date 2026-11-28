"use client";

import { useMutation } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { DatePicker } from "@/components/ui/date-picker";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Field, FieldDescription, FieldGroup, FieldLabel, FieldLegend, FieldSet } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { createRequestId } from "@/lib/api/core";
import { recordManualFacts, type BatchDetail, type ManualFactBatch } from "@/lib/api/external-facts";

const types = { buy: "买入成交", sell: "卖出成交", dividend: "现金分红", deposit: "入金", withdrawal: "出金" } as const;
type EntryType = keyof typeof types;
type DraftRow = { id: number; type: EntryType };
type Prefill = { market?: string; symbol?: string };
type Props = {
  token: string; portfolio: string; account: string; currency: string; accountName: string;
  prefill?: Prefill; onSaved: (batch: BatchDetail) => void;
};

function submittedEntry(data: FormData, date: string, row: DraftRow): ManualFactBatch["entries"][number] {
  const read = (name: string) => String(data.get(`manual-${row.id}-${name}`) ?? "").trim();
  const external_id = read("external_id");
  const clock = read("time");
  const time = `${date}T${clock.length === 5 ? `${clock}:00` : clock}+08:00`;
  if (row.type === "deposit" || row.type === "withdrawal") {
    return { kind: "cash_flow", external_id, cash_flow_type: row.type, occurred_at: time, amount: read("amount") };
  }
  const security = { external_id, market: read("market"), symbol: read("symbol") };
  if (row.type === "dividend") {
    return { kind: "dividend", ...security, gross_cash_amount: read("gross"), tax: read("tax") || "0" };
  }
  return { kind: "trade", ...security, traded_at: time, side: row.type, quantity: read("quantity"), price: read("price"),
    available_quantity: read("available"), commission: read("commission") || "0", tax: read("tax") || "0", other_fee: read("other_fee") || "0" };
}

export function ManualFactsDialog(props: Props) {
  const [open, setOpen] = useState(false);
  return <Dialog open={open} onOpenChange={setOpen}>
    <DialogTrigger asChild><Button>手工录入账户流水</Button></DialogTrigger>
    <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto sm:max-w-2xl">
      <DialogHeader>
        <DialogTitle>手工录入账户流水</DialogTitle>
        <DialogDescription>{props.accountName} · {props.currency}。按券商 App 实际记录填写，同一天的流水放在同一批次核对。</DialogDescription>
      </DialogHeader>
      <ManualForm {...props} onSaved={(batch) => {
        props.onSaved(batch);
        if (batch.status !== "blocked") setOpen(false);
      }} />
    </DialogContent>
  </Dialog>;
}

function ManualForm({ token, portfolio, account, prefill, onSaved }: Props) {
  const [date, setDate] = useState("");
  const [rows, setRows] = useState<DraftRow[]>([{ id: 0, type: "buy" }]);
  const next = useRef(1);
  const [key, setKey] = useState(createRequestId);
  const command = useMutation({
    mutationFn: (input: ManualFactBatch) => recordManualFacts(token, input, key),
    onSuccess: (batch) => { setKey(createRequestId()); onSaved(batch); },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!date) return;
    const data = new FormData(event.currentTarget);
    command.mutate({ portfolio_id: portfolio, account_id: account, record_date: date,
      cash_balance: String(data.get("manual-balance")), available_cash: String(data.get("manual-cash-available")),
      entries: rows.map((row) => submittedEntry(data, date, row)) });
  }
  return <form className="flex flex-col gap-5" onSubmit={submit}>
    <FieldSet disabled={command.isPending} className="gap-4">
      <FieldGroup className="grid gap-4 sm:grid-cols-3">
        <Field><FieldLabel htmlFor="manual-date">记账日期</FieldLabel>
          <DatePicker id="manual-date" aria-label="记账日期" value={date} onChange={setDate} /></Field>
        <EntryField id="manual-balance" label="券商期末现金余额" numeric hint="填写券商现金项目中的余额。" />
        <EntryField id="manual-cash-available" label="券商期末可用现金" numeric />
      </FieldGroup>
      {rows.map((row, index) => <EntryForm key={row.id} row={row} index={index} prefill={row.id === 0 ? prefill : undefined}
        onType={(type) => setRows((items) => items.map((item) => item.id === row.id ? { ...item, type } : item))}
        onRemove={rows.length > 1 ? () => setRows((items) => items.filter((item) => item.id !== row.id)) : undefined} />)}
      <Button type="button" variant="outline" className="w-fit" disabled={rows.length >= 250}
        onClick={() => {
          const row: DraftRow = { id: next.current++, type: "buy" };
          setRows((items) => [...items, row]);
        }}>添加一笔</Button>
    </FieldSet>
    {command.isError ? <ApiErrorAlert error={command.error} /> : null}
    {command.data?.status === "blocked" ? <Alert variant="destructive">
      <AlertTitle>先核对实际记录</AlertTitle><AlertDescription><ul className="list-disc pl-4">
        {command.data.findings.filter((row) => row.severity === "blocking").map((row, index) => <li key={`${row.code}:${index}`}>
          {row.row_number ? `第 ${row.row_number - 1} 笔 · ` : ""}{row.message}
        </li>)}
      </ul></AlertDescription>
    </Alert> : null}
    <Button type="submit" className="w-fit" disabled={!date || command.isPending}>
      {command.isPending ? "正在核对" : "保存并核对"}
    </Button>
  </form>;
}

function EntryForm({ row, index, prefill, onType, onRemove }: {
  row: DraftRow; index: number; prefill?: Prefill; onType: (type: EntryType) => void; onRemove?: () => void;
}) {
  const id = `manual-${row.id}`;
  const trade = row.type === "buy" || row.type === "sell";
  const cashFlow = row.type === "deposit" || row.type === "withdrawal";
  return <FieldSet className="gap-3 border-t pt-3">
    <FieldLegend>第 {index + 1} 笔</FieldLegend>
    <FieldGroup className="grid gap-4 sm:grid-cols-2">
      <Field><FieldLabel htmlFor={`${id}-kind`}>流水类型</FieldLabel>
        <Select value={row.type} onValueChange={(value) => onType(value as EntryType)}>
          <SelectTrigger id={`${id}-kind`} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{Object.entries(types).map(([value, name]) => <SelectItem key={value} value={value}>{name}</SelectItem>)}</SelectGroup></SelectContent>
        </Select></Field>
      <EntryField id={`${id}-external_id`} label={trade ? "券商成交编号" : "券商流水编号"} />
      {cashFlow ? <EntryField id={`${id}-amount`} label="实际金额" numeric positive /> : <>
        <EntryField id={`${id}-market`} label="市场代码" defaultValue={prefill?.market || "CN"} />
        <EntryField id={`${id}-symbol`} label="证券代码" defaultValue={prefill?.symbol} />
      </>}
      {row.type !== "dividend" ? <EntryField id={`${id}-time`} label={trade ? "成交时间（北京时间）" : "到账时间（北京时间）"} time /> : null}
      {trade ? <>
        <EntryField id={`${id}-quantity`} label="成交数量" numeric positive />
        <EntryField id={`${id}-price`} label="成交单价" numeric positive />
        <EntryField id={`${id}-available`} label="该笔成交后可卖数量" numeric hint="填写券商显示的可卖数量。已清仓时填 0。" />
        <EntryField id={`${id}-commission`} label="佣金" numeric optional />
        <EntryField id={`${id}-tax`} label="印花税" numeric optional />
        <EntryField id={`${id}-other_fee`} label="其他费用" numeric optional />
      </> : null}
      {row.type === "dividend" ? <>
        <EntryField id={`${id}-gross`} label="税前分红" numeric positive />
        <EntryField id={`${id}-tax`} label="分红预扣税" numeric optional />
      </> : null}
    </FieldGroup>
    {onRemove ? <Button type="button" variant="ghost" size="sm" className="w-fit" onClick={onRemove}>移除第 {index + 1} 笔</Button> : null}
  </FieldSet>;
}

function EntryField({ id, label, numeric, positive, optional, time, hint, defaultValue }: {
  id: string; label: string; numeric?: boolean; positive?: boolean; optional?: boolean; time?: boolean; hint?: string; defaultValue?: string;
}) {
  return <Field><FieldLabel htmlFor={id}>{label}{optional ? "（可选）" : ""}</FieldLabel>
    <Input id={id} name={id} type={time ? "time" : numeric ? "number" : "text"} defaultValue={defaultValue}
      min={numeric ? (positive ? "0.0001" : "0") : undefined} step={time ? "1" : numeric ? "0.0001" : undefined}
      maxLength={numeric || time ? undefined : 80} required={!optional} aria-describedby={hint ? `${id}-hint` : undefined} />
    {hint ? <FieldDescription id={`${id}-hint`}>{hint}</FieldDescription> : null}
  </Field>;
}
