"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { FieldGroup } from "@/components/ui/field";
import { InputField } from "@/components/ui/input-field";

type Book = {
  balance: number;
  cash: number;
  debt?: number;
  credit?: number;
  broker?: { current: boolean; credit?: number; unpaid_interest?: number } | null;
};

export const units = (value: number | string) => Math.round(Number(value) * 10000);
export const decimal = (value: number) => String(value / 10000);
export function tradeEffect(buy: boolean, qty: string, price: string, fees: number) {
  return (buy ? -1 : 1) * Math.round(Number(qty) * units(price)) - units(fees);
}

type Overrides = Partial<Record<"balance" | "cash" | "frozen" | "debt" | "credit", string>>;

export function estimateSettlement(
  book: Book, activity: number, borrow: string, repay: string, paid: string,
  unpaid: string | undefined, overrides: Overrides = {},
) {
  const loan = units(borrow) - units(repay);
  const previousInterest = units(book.broker?.unpaid_interest ?? 0);
  const newInterest = unpaid == null ? Math.max(0, previousInterest - units(paid)) : units(unpaid);
  const expected = units(book.balance) + activity + loan - units(paid);
  const balance = overrides.balance ?? decimal(expected);
  const difference = units(balance) - expected;
  // 可用与冻结只固定最后手改的一项，另一项跟随余额变化。
  const priorFrozen = Math.max(0, units(book.balance) - units(book.cash));
  const frozen = overrides.frozen ?? (overrides.cash !== undefined
    ? decimal(Math.max(0, units(balance) - units(overrides.cash)))
    : decimal(Math.min(priorFrozen, Math.max(0, units(balance)))));
  const cash = overrides.cash ?? decimal(Math.max(0, units(balance) - units(frozen)));
  const debt = overrides.debt ?? decimal(Math.max(0, units(book.debt ?? 0) + loan + newInterest - previousInterest));
  // 券商剩余额度和策略融资上限分开记账。
  const priorCredit = book.broker?.current ? book.broker.credit ?? book.credit : book.credit;
  const restored = Math.min(units(repay), Math.max(0, units(book.debt ?? 0) - previousInterest + units(borrow)));
  const credit = overrides.credit ?? decimal(Math.max(0, units(priorCredit ?? 0) - units(borrow) + restored));
  return { balance, cash, frozen, debt, credit, difference, expected };
}

export function useSettlement(
  book: Book | undefined, activity: number, borrow: string, repay: string, paid: string,
  unpaid?: string,
) {
  const [overrides, set] = useState<Overrides>({});
  const [reason, setReason] = useState("");
  const result = estimateSettlement(
    book ?? { balance: 0, cash: 0 }, activity, borrow, repay, paid, unpaid,
    book ? overrides : { balance: "", ...overrides },
  );
  const { difference, expected, balance, cash, frozen } = result;
  const error = book && (!Number.isSafeInteger(expected) || expected < 0)
    ? "现金不足，请核对成交、资金方式或补录入金。"
    : units(cash) > units(balance) ? "可用现金不能超过现金余额。"
    : units(frozen) > units(balance) ? "冻结资金不能超过现金余额。" : "";
  return {
    ...result, estimated: Boolean(book), overrides, error, reason, setReason,
    change: (key: keyof Overrides, value: string) => set(prev => {
      const next = { ...prev, [key]: value };
      if (key === "cash") delete next.frozen;
      if (key === "frozen") delete next.cash;
      return next;
    }),
    reset: () => { set({}); setReason(""); },
    adjustment: difference && book ? { cash_adjustment: decimal(difference), adjustment_reason: reason.trim() } : {},
  };
}

export function cashBreakdown(balance: string | number, cash: string | number, currency = "元") {
  const frozen = units(balance) - units(cash);
  if (!Number.isFinite(frozen) || frozen < 0) return ` · 可用现金 ${cash} ${currency}`;
  return frozen > 0 ? ` · 可用现金 ${cash} ${currency} · 冻结资金 ${decimal(frozen)} ${currency}` : "";
}

export function SettlementFields({ result, finance, quick = false, reconcile = true, trading = true }: {
  result: ReturnType<typeof useSettlement>; finance: boolean; quick?: boolean; reconcile?: boolean; trading?: boolean;
}) {
  const { overrides, difference, expected, error } = result;
  const [expanded, setExpanded] = useState(false);
  const hasDifference = units(result.frozen) > 0 || units(result.balance) !== units(result.cash)
    || result.cash === "" || result.frozen === "";
  const details = expanded || hasDifference;
  const ids = { balance: "manual-balance", cash: "manual-cash-available", frozen: "manual-frozen", debt: "debt", credit: "credit" };
  function field(key: keyof Overrides, label: string) {
    const id = quick ? "quick-" + key : ids[key];
    return <InputField id={id} name={id} label={label} required type="number" min="0" step="0.0001"
      value={result[key]} onChange={e => {
        if (key === "cash" || key === "frozen") setExpanded(true);
        result.change(key, e.target.value);
      }} description={overrides[key] !== undefined ? "已手动修改" : undefined}/>;
  }
  return <div className="grid gap-3 rounded-lg border bg-muted/20 p-3 tabular-nums">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <span className="text-sm font-medium">资金核对</span>
      {Object.keys(overrides).length
        ? <Button type="button" variant="outline" size="sm" onClick={() => { setExpanded(false); result.reset(); }}>{result.estimated ? "恢复资金试算" : "重置资金"}</Button>
        : <span className="text-xs text-muted-foreground">{result.estimated ? "自动计算 · 可按券商实值修改" : "按券商实值填写"}</span>}
    </div>
    {field("balance", trading ? "成交后现金余额（元）" : "现金余额（元）")}
    {!hasDifference && <Button type="button" variant="link" size="sm" className="h-auto w-fit p-0"
      aria-expanded={details} onClick={() => {
        if (expanded && overrides.cash !== undefined) result.change("frozen", "0");
        setExpanded(!expanded);
      }}>
      {details ? "收起资金明细" : "调整可用现金或冻结资金"}
    </Button>}
    {details && <FieldGroup layout="pair">
      {field("cash", "可用现金（元）")}
      {field("frozen", "冻结资金（元）")}
    </FieldGroup>}
    {finance && <FieldGroup layout="pair">
      {field("debt", quick ? "期末总负债" : "期末融资总负债（元）")}
      {field("credit", quick ? "券商剩余可融金额" : "剩余可融资额度（元）")}
    </FieldGroup>}
    {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    {reconcile && Boolean(difference) && !error && result.balance !== "" &&
      <InputField id={quick ? "quick-reason" : "manual-reason"} label="现金差额原因" required maxLength={1000}
        value={result.reason} onChange={e => result.setReason(e.target.value)}
        description={`试算余额 ${decimal(expected)} 元，差额 ${decimal(difference)} 元将计入损益。出入金请单独记账。`}/>}
  </div>;
}
