"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import { useMutation } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { DatePickerField } from "@/components/ui/date-picker-field";
import { InputField, TextareaField } from "@/components/ui/input-field";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Field, FieldGroup, FieldLabel, FieldLegend, FieldSet } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { createRequestId } from "@/lib/api/core";
import { confirmOpening, createActualAccount, createActualPortfolio, type ActualAccount, type OpeningCurrency, type OpeningInput, type OpeningVersion } from "@/lib/api/portfolio-opening";

const marketForCurrency: Record<string, string> = { CNY: "CN", HKD: "HK", USD: "US" };
const currencies: OpeningCurrency[] = ["CNY", "HKD", "USD"];

function CurrencyField({ id, title, value, onChange, disabled }: {
  id: string; title: string; value: OpeningCurrency; onChange: (value: OpeningCurrency) => void; disabled: boolean;
}) {
  return <Field>
    <FieldLabel htmlFor={id}>{title}</FieldLabel>
    <Select value={value} onValueChange={(next) => onChange(next as OpeningCurrency)} disabled={disabled}>
      <SelectTrigger id={id} className="w-full"><SelectValue /></SelectTrigger>
      <SelectContent><SelectGroup>{currencies.map((currency) => <SelectItem key={currency} value={currency}>{currency}</SelectItem>)}</SelectGroup></SelectContent>
    </Select>
  </Field>;
}

export function OpenActualAccount({ token, portfolio, portfolioName, onSaved }: {
  token: string; portfolio?: string; portfolioName?: string; onSaved: (account: ActualAccount) => void;
}) {
  const [open, setOpen] = useState(false);
  const title = "新增账户";
  return <Dialog open={open} onOpenChange={setOpen}>
    <DialogTrigger asChild><Button>{title}</Button></DialogTrigger>
    <DialogContent>
      <DialogHeader><DialogTitle>{title}</DialogTitle><DialogDescription>用于独立记账。跟踪实盘策略时可在启动时直接建账。</DialogDescription></DialogHeader>
      <AccountForm token={token} portfolioName={portfolioName} portfolio={portfolio} onSaved={(account) => { setOpen(false); onSaved(account); }} />
    </DialogContent>
  </Dialog>;
}

function AccountForm({ token, portfolio: existing, portfolioName, onSaved }: {
  token: string; portfolio?: string; portfolioName?: string; onSaved: (account: ActualAccount) => void;
}) {
  const [separate, setSeparate] = useState(false);
  const portfolio = separate ? undefined : existing;
  const [base, setBase] = useState<OpeningCurrency>("CNY");
  const [currency, setCurrency] = useState<OpeningCurrency>("CNY");
  const mutation = useMutation({
    mutationFn: async (fields: FormData) => {
      const account = { name: String(fields.get("account")), currency };
      return portfolio ? createActualAccount(token, portfolio, account)
        : (await createActualPortfolio(token, { name: String(fields.get("portfolio") ?? "").trim() || account.name, base_currency: base, account })).account;
    },
    onSuccess: onSaved,
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    mutation.mutate(new FormData(event.currentTarget));
  }
  return <form className="flex flex-col gap-4" onSubmit={submit}>
    <FieldGroup className="gap-4">
      {existing && <Field>
        <FieldLabel htmlFor="account-destination">所属组合</FieldLabel>
        <Select value={separate ? "new" : "existing"} onValueChange={(value) => setSeparate(value === "new")} disabled={mutation.isPending}>
          <SelectTrigger id="account-destination" className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>
            <SelectItem value="existing">{portfolioName}</SelectItem>
            <SelectItem value="new">新建独立组合</SelectItem>
          </SelectGroup></SelectContent>
        </Select>
      </Field>}
      {!portfolio ? <>
        <InputField label="组合名称（选填）" id="actual-portfolio-name" name="portfolio" placeholder="默认使用账户名称" maxLength={120} disabled={mutation.isPending} />
        <CurrencyField id="actual-base" title="基准币种" value={base} onChange={setBase} disabled={mutation.isPending} />
      </> : null}
      <InputField label="账户名称" id="actual-account-name" name="account" required maxLength={120} disabled={mutation.isPending} />
      <CurrencyField id="actual-currency" title="账户币种" value={currency} onChange={setCurrency} disabled={mutation.isPending} />
    </FieldGroup>
    {mutation.isError ? <ApiErrorAlert error={mutation.error} /> : null}
    <Button type="submit" className="w-fit" disabled={mutation.isPending}>保存真实账户</Button>
  </form>;
}

type LotDraft = { key: string; opened_on: string; quantity: string; cost_basis: string };
type HoldingDraft = { key: string; market: string; symbol: string; quantity: string; available_quantity: string; reference_price: string; lots: LotDraft[] };

function newLot(): LotDraft {
  return { key: createRequestId(), opened_on: "", quantity: "", cost_basis: "" };
}

function newHolding(currency: string): HoldingDraft {
  return { key: createRequestId(), market: marketForCurrency[currency] ?? "", symbol: "", quantity: "", available_quantity: "", reference_price: "", lots: [newLot()] };
}

export function OpeningDialog({ account, token, current, onSaved }: {
  account: ActualAccount; token: string; current?: OpeningVersion; onSaved: (record: OpeningVersion) => void;
}) {
  const [open, setOpen] = useState(false);
  const title = current ? "登记期初修正" : "登记期初";
  return <Dialog open={open} onOpenChange={setOpen}>
    <DialogTrigger asChild><Button>{title}</Button></DialogTrigger>
    <DialogContent size="form">
      <DialogHeader><DialogTitle>{title}</DialogTitle><DialogDescription>
        {current ? "修正沿用原期初日期，确认后保留前一版本及其凭据。"
          : "根据已核对凭据填写账户币种的余额、持仓和成本批次。"}
      </DialogDescription></DialogHeader>
      <OpeningForm account={account} token={token} current={current} onSaved={(record) => { setOpen(false); onSaved(record); }} />
    </DialogContent>
  </Dialog>;
}

function OpeningForm({ account, token, current, onSaved }: {
  account: ActualAccount; token: string; current?: OpeningVersion; onSaved: (record: OpeningVersion) => void;
}) {
  const [effective, setEffective] = useState(current?.effective_on ?? "");
  const [holdings, setHoldings] = useState<HoldingDraft[]>(() => current?.holdings.map((holding) => ({
    ...holding, key: createRequestId(), lots: holding.lots.map((lot) => ({ ...lot, key: createRequestId() })),
  })) ?? []);
  const [key] = useState(createRequestId);
  const mutation = useMutation({
    mutationFn: (input: OpeningInput) => confirmOpening(token, account.portfolio_id, account.id, input, key),
    onSuccess: onSaved,
  });
  const disabled = mutation.isPending;
  const ready = Boolean(effective) && holdings.every((item) => item.lots.every((lot) => Boolean(lot.opened_on)));
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!ready) return;
    const fields = new FormData(event.currentTarget);
    mutation.mutate({
      expected_version: current?.version ?? 0, effective_on: effective,
      cash_balance: String(fields.get("cash")), available_cash: String(fields.get("available")),
      source_reference: String(fields.get("source")), reason: String(fields.get("reason")),
      holdings: holdings.map((item) => ({
        market: item.market, symbol: item.symbol, quantity: item.quantity, available_quantity: item.available_quantity,
        reference_price: item.reference_price, lots: item.lots.map((lot) => ({
          opened_on: lot.opened_on, quantity: lot.quantity, cost_basis: lot.cost_basis,
        })),
      })),
    });
  }
  function change(value: HoldingDraft) {
    setHoldings((items) => items.map((item) => item.key === value.key ? value : item));
  }
  return <form className="flex min-w-0 flex-col gap-4" onSubmit={submit}>
    <FieldGroup className="gap-4">
      <DatePickerField label="期初日期（北京时间）" id="opening-date" aria-label="期初日期（北京时间）" value={effective} onChange={setEffective} disabled={disabled || Boolean(current)} />
      <ContentLayout layout="pair">
        <Field><FieldLabel htmlFor="opening-cash">现金余额（{account.currency}）</FieldLabel>
          <Input id="opening-cash" name="cash" inputMode="decimal" type="number" min={0} step="0.0001" required disabled={disabled} defaultValue={current?.cash_balance} /></Field>
        <Field><FieldLabel htmlFor="opening-available">可用现金（{account.currency}）</FieldLabel>
          <Input id="opening-available" name="available" inputMode="decimal" type="number" min={0} step="0.0001" required disabled={disabled} defaultValue={current?.available_cash} /></Field>
      </ContentLayout>
      <InputField label="来源凭据编号或定位" id="opening-source" name="source" required maxLength={120} disabled={disabled} defaultValue={current?.source_reference} />
      <TextareaField label={current ? "修正说明" : "核对说明"} id="opening-reason" name="reason" required maxLength={1000} disabled={disabled} />
      <FieldSet className="gap-3">
        <FieldLegend variant="label">期初持仓及成本批次</FieldLegend>
        {holdings.length === 0 ? <p className="text-sm text-muted-foreground">无期初持仓时可只确认现金。</p> : null}
        {holdings.map((item) => <HoldingForm key={item.key} item={item} disabled={disabled} change={change}
          remove={() => setHoldings((rows) => rows.filter((row) => row.key !== item.key))} />)}
        <Button variant="outline" className="w-fit" type="button" disabled={disabled || holdings.length >= 100}
          onClick={() => setHoldings((rows) => [...rows, newHolding(account.currency)])}>添加持仓</Button>
      </FieldSet>
    </FieldGroup>
    {mutation.isError ? <ApiErrorAlert error={mutation.error} /> : null}
    <Button type="submit" className="w-fit" disabled={disabled || !ready}>{current ? "确认修正" : "确认期初记录"}</Button>
  </form>;
}

function HoldingForm({ item, change, remove, disabled }: {
  item: HoldingDraft; change: (value: HoldingDraft) => void; remove: () => void; disabled: boolean;
}) {
  const fields = [
    { key: "market", label: "市场代码" }, { key: "symbol", label: "证券代码" },
    { key: "quantity", label: "持仓数量", numeric: true },
    { key: "available_quantity", label: "可用数量", numeric: true },
    { key: "reference_price", label: "期初参考价", numeric: true },
  ] as const;
  return <Card className="py-4">
    <CardContent className="flex min-w-0 flex-col gap-3 px-4">
      <FieldGroup layout="pair">
        {fields.map((field) => <Field key={field.key}>
          <FieldLabel htmlFor={`${item.key}-${field.key}`}>{field.label}</FieldLabel>
          <Input id={`${item.key}-${field.key}`} required value={item[field.key]} disabled={disabled}
            {...("numeric" in field ? { type: "number", min: 0, step: "0.0001", inputMode: "decimal" as const } : { maxLength: 40 })}
            onChange={(event) => change({ ...item, [field.key]: event.target.value })} />
        </Field>)}
      </FieldGroup>
      <FieldSet className="gap-2">
        <FieldLegend variant="label">成本批次</FieldLegend>
        {item.lots.map((lot, index) => {
          function update(values: Partial<LotDraft>) {
            change({ ...item, lots: item.lots.map((row) => row.key === lot.key ? { ...row, ...values } : row) });
          }
          return <FieldGroup key={lot.key} layout="triple">
            <DatePickerField label="取得日期" id={`${lot.key}-opened`} aria-label={`批次 ${index + 1} 取得日期`} value={lot.opened_on} onChange={(opened_on) => update({ opened_on })} disabled={disabled} />
            <InputField label="批次数量" id={`${lot.key}-quantity`} type="number" min="0.0001" step="0.0001" required disabled={disabled}
              value={lot.quantity} onChange={(event) => update({ quantity: event.target.value })} />
            <InputField label="批次总成本" id={`${lot.key}-cost`} type="number" min={0} step="0.0001" required disabled={disabled}
              value={lot.cost_basis} onChange={(event) => update({ cost_basis: event.target.value })} />
            {item.lots.length > 1 ? <Button type="button" size="sm" variant="outline" className="w-fit sm:col-span-3" disabled={disabled}
              onClick={() => change({ ...item, lots: item.lots.filter((row) => row.key !== lot.key) })}>移除此批次</Button> : null}
          </FieldGroup>;
        })}
      </FieldSet>
      <InlineGroup align="stretch">
        <Button type="button" size="sm" variant="outline" disabled={disabled || item.lots.length >= 20}
          onClick={() => change({ ...item, lots: [...item.lots, newLot()] })}>添加成本批次</Button>
        <Button type="button" size="sm" variant="outline" disabled={disabled} onClick={remove}>移除此持仓</Button>
      </InlineGroup>
    </CardContent>
  </Card>;
}
