"use client";

import { CommissionPreset, hasCreditAccount, useCommissionPreset } from "../decisions/commission-preset";

import { decimal, cashBreakdown, SettlementFields, useSettlement, tradeEffect, units } from "./settlement";
import { tradeFees, TradeFees, type FeeDraft } from "./trade-fees";
import { budgetAnnualPercent, estimatedInterest, useContracts } from "../decisions/financing-contracts";
import { InstrumentLink } from "@/features/market/instrument-link";
import { useStockLabel } from "@/features/market/stock-label";
import { TradeFunding, financingTotals, tradePrincipal } from "./trade-funding";
import { useMutation } from "@tanstack/react-query";
import { useRef, useState, type FormEvent, type ReactNode } from "react";

import { DatePickerField } from "@/components/ui/date-picker-field";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { Field, FieldDescription, FieldGroup, FieldLabel, FieldLegend, FieldSet } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { todayChinaIsoDate } from "@/lib/time";
import { createRequestId } from "@/lib/api/core";
import { recordManualFacts, type BatchDetail, type ManualFactBatch } from "@/lib/api/external-facts";

const types = { buy: "买入成交", sell: "卖出成交", dividend: "现金分红", deposit: "入金", withdrawal: "出金" } as const;
type EntryType = keyof typeof types;
type DraftRow = { id: number; type: EntryType; amount?:string; symbol?:string; market?:string; overrides?:FeeDraft; value?:string; dividendTax?:string; quantity?:string; price?:string };
type Prefill = {
  day?: string;
  correction?: { ref: string; principal?: string; day: string; time: string; externalId?: string; quantity: string; price: string; commission?: string; tax?: string; transferFee?: string; otherFee?: string };
  name?:string; margin?:boolean; market?: string; symbol?: string; side?: "buy" | "sell" };
type Props = {
  feeAccount?: "ordinary" | "credit";
  token: string; portfolio: string; account: string; currency: string; accountName: string;
  openingCash?: { balance: number; cash: number };
  reconciliation?: {
    batch?: string | null; as_of?: string | null; cash: number; balance: number; debt?: number; credit?: number; financing_limit?:number|null; broker?:{current:boolean;credit?:number; contracts?:import("./financing-contracts").Contract[]|null;unpaid_interest?:number;interest_offset?:number}|null;
    positions: {symbol:string; name?:string; ledger_symbol?:string; qty:number; available?:number;cost:number}[];
  };
  financing?:boolean;
  balancesOnly?: boolean;
  expected?: string;
  entryNotice?: (date: string) => string;
  triggerVariant?: "default" | "outline";
  triggerLabel?: string; prefill?: Prefill; onSaved: (batch: BatchDetail) => void;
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
    ...(read("available") ? { available_quantity: read("available") } : {}), commission: read("commission") || "0", tax: read("tax") || "0", transfer_fee: read("transfer_fee") || "0", other_fee: read("other_fee") || "0" };
}

export function ManualFactsDialog(props: Props) {
  const [open, setOpen] = useState(false);
  return <Dialog open={open} onOpenChange={setOpen}>
    <DialogTrigger asChild><Button variant={props.triggerVariant ?? (props.prefill?.correction ? "outline" : "default")} size={props.prefill?.correction ? "sm" : "default"}>{props.triggerLabel ?? "手工录入账户流水"}</Button></DialogTrigger>
    <DialogContent size={props.reconciliation ? "wide" : "form"}>
      <DialogHeader>
        <DialogTitle>{props.prefill?.correction ? "更正券商成交" : props.balancesOnly ? "核对资金与持仓" : "手工录入账户流水"}</DialogTitle>
        <DialogDescription>{props.accountName} · {props.currency}。{props.prefill?.correction ? "填写更正后的成交信息，资金按新旧成交差额自动计算。确认后替换原成交，保留原始凭据并重新计算持仓成本。" : props.balancesOnly ? "可同日更新可用资金和可卖数量。持股数或成本不符时，请先补录或冲销成交。" : !props.reconciliation ? "同一天的流水放在同一批次核对。" : "按券商 App 实际记录填写。同日分批录入时，只填写尚未确认的流水。"}</DialogDescription>
      </DialogHeader>
      <ManualForm {...props} onSaved={(batch) => {
        props.onSaved(batch);
        if (batch.status !== "blocked") setOpen(false);
      }} />
    </DialogContent>
  </Dialog>;
}

function ManualForm({ openingCash, feeAccount, token, portfolio, account, prefill, onSaved, reconciliation, balancesOnly, expected, financing, entryNotice }: Props) {
  const stockLabel = useStockLabel();
  const [book] = useState(reconciliation);
  const [borrowed, setBorrowed] = useState("");
  const [repaid, setRepaid] = useState("");
  const [paid, setPaid] = useState("");

  const correction = prefill?.correction;
  const [date, setDate] = useState(correction?.day ?? prefill?.day ?? (book ? todayChinaIsoDate() : ""));
  const originalFees = {
    commission: correction?.commission ?? "0", tax: correction?.tax ?? "0",
    transfer_fee: correction?.transferFee ?? "0", other_fee: correction?.otherFee ?? "0",
  };
  const [drafts, setRows] = useState<DraftRow[]>(balancesOnly ? [] : [{
    id: 0, quantity: correction?.quantity, price: correction?.price, type: prefill?.side ?? "buy",
    amount: correction && Number(correction.principal) > 0 ? correction.principal
      : feeAccount !== "ordinary" && prefill?.margin ? "" : undefined, symbol: prefill?.symbol, market: prefill?.market,
    overrides: correction ? originalFees : {},
  }]);
  const preset = useCommissionPreset(account, hasCreditAccount(book, financing, drafts.some(row => row.amount !== undefined), Boolean(feeAccount)), feeAccount);
  const cashTrade = preset.selected || (feeAccount != null && !financing);
  const rows = drafts.map(row => {
    const symbol = row.symbol ?? "";
    const market = row.market ?? "CN";
    const supplied = row.id === 0 && symbol === prefill?.symbol && market === (prefill.market || "CN") ? prefill.name : undefined;
    const name = stockLabel(symbol.trim(), supplied, market.trim(), "name");
    const fees = tradeFees(symbol, market, date, row.type === "sell", row.quantity ?? "", row.price ?? "",
      row.overrides ?? {}, preset.selected, name, Boolean(feeAccount));
    return { ...row, name, fees, amount: cashTrade ? undefined : tradePrincipal(row.type === "buy", row.amount, row.quantity, row.price) };
  });
  const { borrow, repay } = balancesOnly ? { borrow: borrowed, repay: repaid }
    : financingTotals(rows.map(row => ({ buy: row.type === "buy", amount: row.amount })));
  const contracts = useContracts(book?.broker, Number(borrow), paid, repay);
  const previous = correction ? tradeEffect(prefill?.side === "buy", correction.quantity, correction.price,
    Object.values(originalFees).reduce((sum, value) => sum + Number(value), 0)) : 0;
  const activity = rows.reduce((total, row) => {
    if (row.type === "buy" || row.type === "sell")
      return total + tradeEffect(row.type === "buy", row.quantity ?? "", row.price ?? "", row.fees.total);
    if (row.type === "dividend") return total + units(row.value ?? "") - units(row.dividendTax ?? "");
    return total + (row.type === "deposit" ? 1 : -1) * units(row.value ?? "");
  }, -previous);
  const stale = book && (book.batch !== reconciliation?.batch || book.balance !== reconciliation?.balance);
  const base = book ?? openingCash;
  const originalLoan = units(correction?.principal ?? 0) * (prefill?.side === "buy" ? 1 : -1);
  const updatedLoan = units(borrow) - units(repay);
  const change = updatedLoan - originalLoan;
  const loanFix = Boolean(correction && (originalLoan || updatedLoan));
  const asOf = book?.as_of && book.as_of > date ? book.as_of : date;
  function interestFor(amount: number, day: string) {
    if (!amount || !day || !asOf) return 0;
    const span = Math.max(0, (Date.parse(asOf) - Date.parse(day)) / 86400000);
    return Math.sign(amount) * units(estimatedInterest(decimal(Math.abs(amount)), String(span), budgetAnnualPercent));
  }
  const unpaid = loanFix && correction ? decimal(Math.max(0, units(book?.broker?.unpaid_interest ?? 0)
    + units(book?.broker?.interest_offset ?? 0) + interestFor(updatedLoan, date) - interestFor(originalLoan, correction.day))) : contracts.fields.unpaid_interest;
  const settlement = useSettlement(base, activity, loanFix ? decimal(Math.max(0, change)) : borrow,
    loanFix ? decimal(Math.max(0, -change)) : repay, loanFix ? "" : paid, unpaid);
  const showFinance = !cashTrade && Boolean(settlement.overrides.credit !== undefined || settlement.overrides.debt !== undefined ||
    balancesOnly || financing || book?.debt || book?.credit || book?.broker?.credit || book?.financing_limit || paid || rows.some(row => row.amount !== undefined));
  const next = useRef(1);
  const [key, setKey] = useState(createRequestId);
  const command = useMutation({
    mutationFn: (input: ManualFactBatch) => recordManualFacts(token, input, key),
    onSuccess: (batch) => { setKey(createRequestId()); onSaved(batch); },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!date || stale) return;
    const data = new FormData(event.currentTarget);
    command.mutate({ replaces_trade:correction?.ref, portfolio_id: portfolio, account_id: account, record_date: date,
      cash_balance: settlement.balance,
      available_cash: settlement.cash,
      ...(book ? {broker:{
        ...(loanFix ? {} : contracts.fields), ...settlement.adjustment, baseline: book.batch ?? null,
        debt: settlement.debt, credit: settlement.credit,
        borrowed: borrow || "0", repaid: repay || "0", interest_paid: loanFix ? "0" : paid || "0",
        sellable:balancesOnly ? Object.fromEntries(book.positions.map((p)=>[p.ledger_symbol ?? p.symbol,Number(data.get("sell-"+p.symbol))])) : {}
      }} : {}),
      entries: rows.map((row) => {
        const entry=submittedEntry(data,date,row);
        return book && entry.kind==="trade"?{...entry,financing_amount:row.amount??"0"}:entry;
      }) });
  }
  return <form className="flex flex-col gap-5" onSubmit={submit}>
    <FieldSet disabled={command.isPending} className="gap-4">
      {book ? <div className="text-sm text-muted-foreground tabular-nums">
        {entryNotice && date && <p role="status">{entryNotice(date)}</p>}
        {expected && <p className="font-medium text-foreground">{expected}</p>}
        当前账本{book.as_of ? " · "+book.as_of : ""} · 现金余额 {book.balance} 元{cashBreakdown(book.balance, book.cash)}{!cashTrade && <> · 融资负债 {book.debt ?? 0} 元</>}
      </div> : null}
      <FieldGroup layout="triple">
        <DatePickerField label="记账日期" id="manual-date" aria-label="记账日期" maxDate={book ? todayChinaIsoDate() : undefined} value={date} onChange={setDate} />
      </FieldGroup>
      {book ? <>
        {showFinance && !loanFix ? <>
        <FieldGroup layout="triple">
          {balancesOnly ? <>
          <EntryField id="borrowed" value={borrowed} onEdit={setBorrowed} label="本批融资借入（元）" numeric optional/>
          <EntryField id="repaid" value={repaid} onEdit={setRepaid} label="本批归还本金（元）" numeric optional/>
          </> : <p className="text-sm sm:col-span-2">本批借入 {borrow} 元 · 卖券还本 {repay} 元。融资买入按整笔本金计算，费用另扣现金。请核对券商期末负债和额度。</p>}
          <EntryField id="paid" value={paid} onEdit={setPaid} label="本批已付利息（元）" numeric optional/>
        </FieldGroup>
        </> : null}
        {balancesOnly && book.positions.length ? <FieldGroup layout="pair">
          {book.positions.map(p=><EntryField key={p.symbol} id={"sell-"+p.symbol} label={stockLabel(p.symbol,p.name,"CN")+" 可卖股数"} numeric defaultValue={String(p.available ?? 0)} hint={<><InstrumentLink symbol={p.symbol} name={p.name}/> · 持有 {p.qty} 股 · 成本 {p.cost} 元</>} />)}
        </FieldGroup>:null}
      </> : null}
      {rows.some(row => row.type === "buy" || row.type === "sell") && <CommissionPreset preset={preset} />}
      {rows.map((row, index) => <EntryForm showFinancing={!cashTrade} key={row.id} row={row} index={index} prefill={row.id === 0 ? prefill : undefined}
        onTrade={patch=>setRows(items=>items.map(item=>item.id===row.id?{...item,...patch}:item))}
        onFunding={book && !cashTrade ? amount=>setRows(items=>items.map(item=>item.id===row.id?{...item,amount}:item)):undefined}
        onType={(type) => setRows((items) => items.map((item) => item.id === row.id ? { ...item, type, amount:undefined } : item))}
        onRemove={rows.length > 1 ? () => setRows((items) => items.filter((item) => item.id !== row.id)) : undefined} />)}
      {!balancesOnly && !correction && <Button type="button" variant="outline" className="w-fit" disabled={rows.length >= 250}
        onClick={() => {
          const row: DraftRow = { id: next.current++, type: "buy" };
          setRows((items) => [...items, row]);
        }}>添加一笔</Button>}
      <SettlementFields trading={!balancesOnly && rows.some(row => row.type === "buy" || row.type === "sell")} result={settlement} finance={Boolean(book && showFinance && !loanFix)} reconcile={Boolean(book)} />
      {book && showFinance && (loanFix ? (
        <div className="grid gap-1 text-sm tabular-nums" aria-live="polite">
          <strong>更正后融资负债 {settlement.debt} 元 · 剩余可融额度 {settlement.credit} 元</strong>
          <span>本金变动 {decimal(change)} 元 · 预计未付利息 {unpaid} 元</span>
          <span className="text-xs text-muted-foreground">按年化 {budgetAnnualPercent}% 试算至 {asOf}，保留已付利息及后续真实成交。</span>
        </div>
      ) : contracts.editor)}
    </FieldSet>
    {stale && <p role="alert" className="text-sm text-destructive">账本已更新，请关闭后重新录入。</p>}
    {command.isError ? <ApiErrorAlert error={command.error} /> : null}
    {command.data?.status === "blocked" ? <Alert variant="destructive">
      <AlertTitle>先核对实际记录</AlertTitle><AlertDescription><ul className="list-disc pl-4">
        {command.data.findings.filter((row) => row.severity === "blocking").map((row, index) => <li key={`${row.code}:${index}`}>
          {row.row_number ? `第 ${row.row_number - 1} 笔 · ` : ""}{row.message}
        </li>)}
      </ul></AlertDescription>
    </Alert> : null}
    <DialogFooter className="sticky bottom-0 bg-card">
    <Button type="submit" className="w-full sm:w-fit" disabled={!date || stale || command.isPending || Boolean(settlement.error)}>
      {command.isPending ? "正在核对" : "保存并核对"}
    </Button>
    </DialogFooter>
  </form>;
}

function EntryForm({ showFinancing, row, index, prefill, onType, onRemove, onFunding, onTrade }: {
  showFinancing: boolean;
  onTrade:(patch:Partial<DraftRow>)=>void;
  onFunding?:(amount?:string)=>void;
  row: DraftRow & { name: string; fees: ReturnType<typeof tradeFees> }; index: number; prefill?: Prefill; onType: (type: EntryType) => void; onRemove?: () => void;
}) {
  const { symbol = "", market = "CN", overrides = {}, name } = row;
  const id = `manual-${row.id}`;
  const trade = row.type === "buy" || row.type === "sell";
  const cashFlow = row.type === "deposit" || row.type === "withdrawal";
  return <FieldSet className="gap-3 border-t pt-3">
    <FieldLegend>第 {index + 1} 笔</FieldLegend>
    <FieldGroup layout="pair">
      <Field><FieldLabel htmlFor={`${id}-kind`}>流水类型</FieldLabel>
        <Select value={row.type} onValueChange={(value) => onType(value as EntryType)}>
          <SelectTrigger id={`${id}-kind`} className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent><SelectGroup>{Object.entries(types).filter(([key])=>!prefill?.correction || key==="buy" || key==="sell").map(([value, name]) => <SelectItem key={value} value={value}>{name}</SelectItem>)}</SelectGroup></SelectContent>
        </Select></Field>
      {trade && onFunding && <TradeFunding id={id} buy={row.type==="buy"} amount={row.amount} change={onFunding}/>}
      <EntryField id={`${id}-external_id`} defaultValue={prefill?.correction?.externalId} label={trade ? "券商成交编号" : "券商流水编号"} />
      {cashFlow ? <EntryField id={`${id}-amount`} label="实际金额" value={row.value ?? ""} onEdit={value => onTrade({value})} numeric positive /> : <>
        <EntryField id={`${id}-market`} label="市场代码" value={market} onEdit={prefill?.correction ? undefined : market => onTrade({market})} />
        <EntryField id={`${id}-symbol`} label="证券代码" value={symbol} onEdit={prefill?.correction ? undefined : symbol => onTrade({symbol})} hint={symbol.trim() && market.trim() ? <InstrumentLink symbol={symbol.trim()} market={market.trim()}>{name===symbol.trim() ? "名称待核对 · "+symbol.trim() : name+" · "+symbol.trim()}</InstrumentLink> : undefined} />
      </>}
      {row.type !== "dividend" ? <EntryField id={`${id}-time`} defaultValue={prefill?.correction?.time} label={trade ? "成交时间（北京时间）" : "到账时间（北京时间）"} time /> : null}
      {trade ? <>
        <EntryField id={`${id}-quantity`} label="成交数量" numeric positive value={row.quantity??""} onEdit={quantity=>onTrade({quantity})} />
        <EntryField id={`${id}-price`} label="成交单价" numeric positive value={row.price??""} onEdit={price=>onTrade({price})} />
        {market.trim().toUpperCase() === "CN" && !/^(?!511010)[15]/.test(symbol.trim())
          ? <p className="text-xs text-muted-foreground">{symbol.trim().startsWith("511010") ? "国债 ETF 当日可卖，份额自动计算。" : "可卖股数自动计算，当日买入的股票下一交易日可卖。"}</p>
          : <EntryField id={`${id}-available`} label="当前可卖数量" numeric hint="请按券商显示的可卖数量填写。" />}
      </> : null}
      {row.type === "dividend" ? <>
        <EntryField id={`${id}-gross`} label="税前分红" value={row.value ?? ""} onEdit={value => onTrade({value})} numeric positive />
        <EntryField id={`${id}-tax`} label="分红预扣税" value={row.dividendTax ?? ""} onEdit={dividendTax => onTrade({dividendTax})} numeric optional />
      </> : null}
    </FieldGroup>
    {trade && <TradeFees showFinancing={showFinancing} id={id+"-"} draft={overrides} change={overrides => onTrade({overrides})} fees={row.fees} />}
    {onRemove ? <Button type="button" variant="ghost" size="sm" className="w-fit" onClick={onRemove}>移除第 {index + 1} 笔</Button> : null}
  </FieldSet>;
}

function EntryField({ id, label, numeric, positive, optional, time, hint, defaultValue, value, onEdit }: {
  value?:string; onEdit?:(value:string)=>void;
  id: string; label: string; numeric?: boolean; positive?: boolean; optional?: boolean; time?: boolean; hint?: ReactNode; defaultValue?: string;
}) {
  return <Field><FieldLabel htmlFor={id}>{label}{optional ? "（可选）" : ""}</FieldLabel>
    <Input id={id} name={id} value={value} readOnly={value !== undefined && !onEdit} onChange={onEdit?e=>onEdit(e.target.value):undefined} type={time ? "time" : numeric ? "number" : "text"} defaultValue={defaultValue}
      max={id.startsWith("sell-") ? 100000000 : undefined} min={numeric ? (positive ? "0.0001" : "0") : undefined} step={time || id.startsWith("sell-") ? "1" : numeric ? "0.0001" : undefined}
      maxLength={numeric || time ? undefined : 80} required={!optional} aria-describedby={hint ? `${id}-hint` : undefined} />
    {hint ? <FieldDescription id={`${id}-hint`}>{hint}</FieldDescription> : null}
  </Field>;
}
