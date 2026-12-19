"use client";

import { useId, useState } from "react";
import { Button } from "@/components/ui/button";
import { FieldGroup, FieldLegend, FieldSet } from "@/components/ui/field";
import { InputField } from "@/components/ui/input-field";
import { SelectField } from "@/components/ui/select-field";
import { DatePickerField } from "@/components/ui/date-picker-field";
import type { OpenApiSchemas } from "@/types/openapi.generated";

export type Contract = OpenApiSchemas["FinancingContract"];
type Source = { contracts?: Contract[] | null; unpaid_interest?: number };
export const contractLabels = { active: "未展期", pending: "展期审核中", extended: "展期已确认", rejected: "展期未通过" };

export const budgetAnnualPercent = "4";

export function estimatedInterest(principal: string, days: string, percent: string) {
  const [amount, count, rate] = [principal, days, percent].map(Number);
  if (!principal || !days || !percent || !Number.isInteger(count) || count < 0 ||
      !Number.isFinite(amount * count * rate) || amount < 0 || rate < 0) return "—";
  // 本金与年利率各保留四位，按自然日单利一次取分，不改写券商实收。
  const numerator = BigInt(Math.round(amount * 10000)) * BigInt(count) * BigInt(Math.round(rate * 10000));
  const denominator = BigInt(365 * 100000000);
  return (Number((numerator + denominator / BigInt(2)) / denominator) / 100).toFixed(2);
}

function InterestEstimate({ principal }: { principal: number }) {
  const [amount, setAmount] = useState<string>();
  const [period, setPeriod] = useState("1");
  const [rate, setRate] = useState(budgetAnnualPercent);
  const base = amount ?? String(Number(principal.toFixed(4)));
  return <details className="text-sm tabular-nums">
    <summary className="cursor-pointer">融资利息试算 · 年化 {rate || "—"}% · {period || "—"} 天约 {estimatedInterest(base, period, rate)} 元</summary>
    <FieldGroup layout="triple" className="my-2">
      <InputField label="试算本金（元）" type="number" min="0" step="0.0001" value={base} onChange={e=>setAmount(e.target.value)}/>
      <InputField label="计息天数" type="number" min="0" step="1" value={period} onChange={e=>setPeriod(e.target.value)}/>
      <InputField label="试算年利率（%）" type="number" min="0" step="0.0001" value={rate} onChange={e=>setRate(e.target.value)}/>
    </FieldGroup>
    <p className="text-xs text-muted-foreground">预算年化 {budgetAnnualPercent}%。按本金不变、每年 365 天估算，仅供核对。已付和未付利息按券商明细录入。</p>
  </details>;
}

export function useContracts(source?: Source | null, borrowed = 0, paid = "", repaid = "") {
  const [manual, set] = useState<Contract[]>();
  const previous = source?.contracts ?? [];
  const single = previous.length === 1 && Number(repaid) > 0;
  const remaining = single ? Number((Number(previous[0].principal) - Number(repaid)).toFixed(4)) : 0;
  const items = manual ?? (!single ? previous : remaining > 0
    ? [{ ...previous[0], principal: String(remaining) }] : []);
  const [override, change] = useState<string>();
  const interest = override ?? String(Number(Math.max(0, (source?.unpaid_interest ?? 0) - Number(paid)).toFixed(4)));
  const edited = manual !== undefined || single;
  const id = useId();
  const update = (rows: Contract[]) => set(rows);
  const fields = items.length || edited ? { contracts: items, unpaid_interest: interest || "0" } : {};
  const editor = (
    <FieldSet>
      <FieldLegend>券商未清融资合约</FieldLegend>
      <InterestEstimate principal={borrowed || items.reduce((sum, item) => sum + Number(item.principal), 0)}/>
      <p className="text-sm text-muted-foreground">按对账日的券商明细填写。部分还款后更新剩余本金，结清后移除。展期获批后再更新到期日。缺少明细时，红利股债配置系列的融资策略暂停新增融资。</p>
      {single && !manual && <p className="text-sm">已按本次还本金额更新唯一一笔未清合约，请核对。</p>}
      {manual && <Button type="button" variant="outline" size="sm" onClick={() => set(undefined)}>恢复合约试算</Button>}
      {items.map((v, i) => {
        const patch = (data: Partial<Contract>) => update(items.map((row,j) => i === j ? {...row,...data} : row));
        const key = id + "-" + i;
        return <FieldGroup layout="pair" key={key}>
          <InputField required label="合约编号" value={v.contract_id} onChange={e => patch({contract_id:e.target.value})}/>
          <InputField required label="证券代码" value={v.symbol} onChange={e => patch({symbol:e.target.value.trim().toUpperCase()})}/>
          <DatePickerField id={key+"-open"} label="融资买入日" value={v.opened} onChange={opened=>patch({opened})}/>
          <DatePickerField id={key+"-end"} label="有效到期日" value={v.maturity} onChange={maturity=>patch({maturity})}/>
          <InputField required label="剩余本金（元）" type="number" step="0.0001" min="0.0001" value={v.principal} onChange={e=>patch({principal:e.target.value})}/>
          <SelectField label="展期状态" options={contractLabels} value={v.status} onChange={status=>patch({status:status as Contract["status"]})}/>
          <Button type="button" variant="outline" onClick={()=>update(items.filter((_,j)=>i!==j))}>移除合约 {i+1}</Button>
        </FieldGroup>;
      })}
      <Button type="button" variant="outline" disabled={items.length>=250} onClick={()=>update([...items,{contract_id:"",symbol:"",opened:"",maturity:"",principal:"",status:"active"}])}>添加未清合约</Button>
      {items.length || edited ? <InputField label="期末未付利息（元）" type="number" step="0.0001" min="0" value={interest} onChange={e=>change(e.target.value)} description="未清本金加未付利息须与期末总负债相等。"/> : null}
    </FieldSet>
  );
  const summary = items.length || edited ? <p className="text-sm">未清合约 {items.length} 笔，未付利息 {interest || 0} 元。{items.map(v=> <span key={v.contract_id}>{v.contract_id} · {v.symbol} · {v.opened} 至 {v.maturity} · {v.principal} 元 · {contractLabels[v.status]}。 </span>)}</p> : null;
  return { fields, editor, summary };
}
