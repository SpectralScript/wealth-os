import { InputField } from "@/components/ui/input-field";
import { Button } from "@/components/ui/button";
import { Field, FieldLabel } from "@/components/ui/field";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

export function tradePrincipal(buy: boolean, amount?: string, quantity = "", price = "") {
  if (!buy || amount === undefined) return amount;
  return String(Math.round(Number(quantity) * Math.round(Number(price) * 10000)) / 10000);
}

export function financingTotals(rows: { buy: boolean; amount?: string }[]) {
  let borrowed = 0,
    repaid = 0;
  for (const row of rows) {
    const value = Math.round(Number(row.amount || 0) * 10000);
    if (row.buy) borrowed += value;
    else repaid += value;
  }
  return { borrow: String(borrowed / 10000), repay: String(repaid / 10000) };
}

export function TradeFunding({
  id,
  buy,
  amount,
  change,
  suggestion,
}: {
  id: string;
  buy: boolean;
  amount?: string;
  change: (amount?: string) => void;
  suggestion?: string;
}) {
  const financed = amount !== undefined;
  return (
    <>
      <Field>
        <FieldLabel htmlFor={id + "-method"}>{buy ? "买入资金" : "卖出处理"}</FieldLabel>
        <Select value={financed ? "margin" : "cash"} onValueChange={(v) => change(v === "cash" ? undefined : "")}>
          <SelectTrigger id={id + "-method"} className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="cash">{buy ? "现金买入" : "普通卖出"}</SelectItem>
            <SelectItem value="margin">{buy ? "融资买入" : "卖券还款"}</SelectItem>
          </SelectContent>
        </Select>
      </Field>
      {financed && buy && (
        <Field>
          <FieldLabel htmlFor={id + "-principal"}>整笔融资本金（元）</FieldLabel>
          <output id={id + "-principal"} className="text-sm tabular-nums" aria-live="polite">
            {Number(amount) > 0 ? amount : "待填写数量和价格"}
          </output>
        </Field>
      )}
      {financed && !buy && (
        <InputField label="实际归还本金（元）"
          id={id + "-amount"}
          required
          type="number"
          step="0.0001"
          min="0.0001"
          value={amount}
          onChange={(e) => change(e.target.value)}
        />
      )}
      {!buy && suggestion && (
        <Button type="button" variant="outline" size="sm" className="self-end" onClick={() => change(suggestion)}>
          按净额还本 {suggestion} 元
        </Button>
      )}
    </>
  );
}
