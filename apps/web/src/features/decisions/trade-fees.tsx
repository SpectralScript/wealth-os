import { Button } from "@/components/ui/button";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { InputField } from "@/components/ui/input-field";
import { DEFAULT_TRANSACTION_COSTS } from "../trading/trading-rebalance-model";

// 信用账户沪深股票现金买入、融资买入及卖出交割单反推的综合佣金，不拆分基础与增值服务。
export const creditStockBps = "2.854";
const profile = DEFAULT_TRANSACTION_COSTS.find(p => p.market === "CN")!;
const component = (code: string) => profile.fee_components!.find(c => c.code === code)!.rate;
const labels = { commission: "佣金", tax: "印花税", transfer_fee: "过户费", other_fee: "其他费用" };
type Key = keyof typeof labels;
export type FeeDraft = Partial<Record<Key, string>> & { rate?: string; extra?: string; minimum?: string; exempt?: boolean };
const keys = Object.keys(labels) as Key[];

// 数量、价格、万分费率各保留四位小数，最后逐项四舍五入到分。
function scaled(value: string) {
  const n = Number(value);
  return Number.isFinite(n) && n > 0 ? BigInt(Math.round(n * 10000)) : BigInt(0);
}

export function tradeFees(symbol: string, market: string, date: string, sell: boolean,
  qty: string, price: string, draft: FeeDraft, ordinary = false, name = "", fixedRates = false) {
  const code = symbol.trim().toUpperCase();
  const stock = /^(?:60\d{4}|68[89]\d{3})(?:\.SH)?$|^(?:00[0123]|30[01])\d{3}(?:\.SZ)?$|^920\d{3}(?:\.BJ)?$/.test(code);
  const fund = /^5\d{5}(?:\.SH)?$|^1[568]\d{4}(?:\.SZ)?$/.test(code);
  const supported = market.trim().toUpperCase() === "CN" && (fixedRates ? Boolean(date) : date >= "2015-08-01") && (stock || fund);
  const fundName = name.replace(/\s/g, "").toUpperCase();
  const freeByType = /^511/.test(code) ||
    (/^159/.test(code) && /债|货币|现金管理|交易货币/.test(fundName) && /ETF|交易型开放式/.test(fundName));
  const exempt = supported && fund && (draft.exempt ?? freeByType);
  const gross = scaled(qty) * scaled(price);
  const charge = (bps: string) => Number((gross * scaled(bps) + BigInt(5e13)) / BigInt(1e14)) / 100;
  // 涨乐普通账户手机、网上委托基础佣金，券商展示单位为千分之，表单统一用万分之。
  const creditStock = supported && stock && !ordinary && !code.startsWith("920");
  const presetRate = ordinary ? (stock ? "1.154" : "1") : creditStock ? creditStockBps : profile.commission_bps;
  const rate = exempt ? "0" : draft.rate ?? presetRate;
  const extra = exempt ? "0" : draft.extra ?? "0";
  const requested = Number(scaled(rate) + scaled(extra)) / 10000;
  const combined = Math.min(30, requested);
  const minimum = exempt ? "0" : draft.minimum ?? profile.min_commission;
  const stamp = !fixedRates && date < profile.effective_from! ? "10" : component("cn_stamp_duty");
  const transfer = !fixedRates && date < "2022-04-29" ? "0.2" : component("cn_transfer_fee");
  const values = {
    commission: draft.commission ?? String(supported && gross ? Math.max(Number(minimum), charge(String(combined))) : 0),
    tax: draft.tax ?? String(supported && sell && stock ? charge(stamp) : 0),
    transfer_fee: draft.transfer_fee ?? String(supported && stock ? charge(transfer) : 0),
    other_fee: draft.other_fee ?? "0",
  };
  const total = keys.reduce((sum, key) => sum + Math.round(Number(values[key]) * 10000), 0) / 10000;
  return { values, total, supported, exempt, ordinary, capped: requested > combined, creditStock, rate, extra, combined, minimum, stock, stamp, transfer };
}

export function TradeFees({ id, fees, draft, change, showFinancing = true }: {
  showFinancing?: boolean;
  id: string; fees: ReturnType<typeof tradeFees>; draft: FeeDraft; change: (next: FeeDraft) => void;
}) {
  const manual = keys.some(k => draft[k] !== undefined);
  return <div className="grid gap-2 text-sm tabular-nums">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <span>费用合计 <strong>{fees.total} 元</strong> · {manual ? "已手填" : fees.supported ? "自动估算" : "请手填"}</span>
      {manual && fees.supported && <Button type="button" size="sm" variant="ghost"
        onClick={() => change({ rate: draft.rate, extra: draft.extra, minimum: draft.minimum, exempt: draft.exempt })}>恢复自动计算</Button>}
    </div>
    <FieldGroup className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {keys.map(key => <InputField key={key} label={labels[key]} id={id + key} name={id + key}
        type="number" min="0" step="0.0001" required value={fees.values[key]}
        onChange={e => change({ ...draft, [key]: e.target.value })} />)}
    </FieldGroup>
    {fees.supported && <details className="text-xs text-muted-foreground">
      <summary className="cursor-pointer">
        {fees.exempt ? "债券 / 货币 ETF · 免佣" :
          (fees.stock ? "股票" : fees.ordinary ? "场内基金" : "信用户基金（暂估）") +
          " · 万 " + fees.combined + " · 最低 " + fees.minimum + " 元"} · 调整费率
      </summary>
      {!fees.stock && <SelectField label="场内买卖类别" className="my-2"
        value={fees.exempt ? "free" : "other"}
        options={{free:"债券或货币 ETF（免佣）", other:"其他场内基金"}}
        onChange={value => change({...draft, exempt: value === "free", commission: undefined})} />}
      {!fees.exempt && <>
        <FieldGroup layout="triple" className="my-2">
          <InputField label={fees.creditStock ? "综合佣金（万分之）" : "基础佣金（万分之）"} id={id+"rate"} type="number" min="0" step="0.0001" required
            value={fees.rate} onChange={e => change({ ...draft, commission: undefined, rate: e.target.value })}/>
          <InputField label={fees.creditStock ? "额外费率（万分之）" : "增值佣金（万分之）"} id={id+"extra"} type="number" min="0" step="0.0001" required
            value={fees.extra} onChange={e => change({ ...draft, commission: undefined, extra: e.target.value })}/>
          <InputField label="最低佣金（元）" id={id+"minimum"} type="number" min="0" step="0.01" required
            value={fees.minimum} onChange={e => change({ ...draft, commission: undefined, minimum: e.target.value })}/>
        </FieldGroup>
        {fees.capped && <p role="status">合计费率超过上限，按万分之 30 估算。</p>}
        {fees.creditStock
          ? "信用账户按交割单反推综合佣金，已含服务费无需重复填写。"
          : fees.ordinary ? "基础佣金与增值佣金合并计费。" : "暂用通用费率，请按信用账户交割单调整。"}
      </>}
      {fees.stock ? "卖出印花税万 "+fees.stamp+"，双向过户费万 "+fees.transfer+"。佣金已含过户费时将过户费填 0。" : "场内基金买卖不计印花税和过户费。"}
      {fees.exempt ? (showFinancing && !fees.ordinary && "融资利息另计。") : "合并收费请按交割单分摊。"}
    </details>}
  </div>;
}
