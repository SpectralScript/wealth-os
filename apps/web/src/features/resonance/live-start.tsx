import { instrumentLink } from "@/features/market/instrument-link";
import { useState } from "react";
import { InlineGroup } from "@/components/layout/inline-group";
import { DatePickerField } from "@/components/ui/date-picker-field";
import { InputField } from "@/components/ui/input-field";
import { Button } from "@/components/ui/button";
import { FieldDescription, FieldGroup } from "@/components/ui/field";
import { todayChinaIsoDate } from "@/lib/time";

type Stock = { symbol: string; qty: string; available: string; cost: string; price: string; bought: string };
export type Seed = {
  start?: string;
  cash: string;
  available: string;
  credit: string;
  debt: string;
  stocks: Stock[];
};
export const emptySeed: Seed = { cash: "", available: "", credit: "0", debt: "0", stocks: [] };
const valid = (v: string, positive = false) =>
  v !== "" &&
  Number.isFinite(Number(v)) &&
  (positive ? Number(v) > 0 : Number(v) >= 0) &&
  Number(v) <= 1e12 &&
  /^\d+(\.\d{1,4})?$/.test(v);
export function seedReady(s: Seed, finance: boolean) {
  return (
    (!s.start || s.start <= todayChinaIsoDate()) &&
    valid(s.cash) &&
    (!s.available || (valid(s.available) && Number(s.available) <= Number(s.cash))) &&
    (!finance || (valid(s.credit) && (!s.debt || valid(s.debt)))) &&
    Number(s.cash) + s.stocks.reduce((total, p) => total + Number(p.qty) * Number(p.price), 0) >
      (finance ? Number(s.debt) : 0) &&
    s.stocks.every(
      (p) =>
        /^\d{6}$/.test(p.symbol) &&
        Number.isInteger(Number(p.qty)) &&
        Number(p.qty) > 0 &&
        Number(p.qty) <= 1e8 &&
        (!p.available ||
          (valid(p.available) &&
            Number.isInteger(Number(p.available)) &&
            Number(p.available) <= Number(p.qty))) &&
        valid(p.cost, true) &&
        valid(p.price, true) &&
        p.bought &&
        p.bought < (s.start || todayChinaIsoDate()),
    )
  );
}
export function seedPayload(s: Seed, finance: boolean) {
  return {
    confirmed: true,
    ...(s.start ? { start_on: s.start } : {}),
    cash: s.cash,
    ...(s.available ? { available: s.available } : {}),
    ...(finance ? { credit: s.credit, debt: s.debt || "0" } : {}),
    stocks: s.stocks.map((p) => ({
      ...p,
      qty: Number(p.qty),
      available: p.available ? Number(p.available) : Number(p.qty),
    })),
  };
}
export function LiveStart({
  value: s,
  change,
  finance,
}: {
  value: Seed;
  change: (value: Seed) => void;
  finance: boolean;
}) {
  const [different, setDifferent] = useState(Boolean(s.available));
  function number(id: string, label: string, value: string, set: (v: string) => void, placeholder?: string) {
    return (
      <InputField
        label={label}
        id={id}
        type="number"
        min={0}
        step="0.0001"
        inputMode="decimal"
        value={value}
        placeholder={placeholder}
        onChange={(e) => set(e.target.value)}
      />
    );
  }
  return (
    <>
      <DatePickerField
        label="跟踪起始日"
        id="live-start"
        value={s.start || todayChinaIsoDate()}
        maxDate={todayChinaIsoDate()}
        onChange={(start) => change({ ...s, start })}
        description="可在盘前、盘中、盘后或休市日启动。起始日用于确认期初余额和补录真实成交，已结束的竞价不补做。"
      />
      {number(
        "live-cash",
        "策略起始现金（元）",
        s.cash,
        (cash) => change({ ...s, cash }),
        "填写实际分配给该策略的现金",
      )}
      <FieldDescription>不含股票市值{finance && "和融资额度"}。多个策略请分开分配资金。</FieldDescription>
      {different &&
        number(
          "live-available",
          "其中可用现金（元）",
          s.available,
          (available) => change({ ...s, available }),
          "默认全部可用",
        )}
      {different && Number(s.available) > Number(s.cash) && (
        <FieldDescription>可用现金不能超过起始现金。</FieldDescription>
      )}
      {finance && (
        <details>
          <summary>
            融资资料 · 剩余额度 {s.credit || "待填"} 元，负债 {s.debt || "0"} 元
          </summary>
          <FieldDescription>
            默认无负债、无可用融资额度，仅使用现金。请按券商实际情况确认或修改。
          </FieldDescription>
          <FieldGroup layout="pair">
            {number(
              "live-credit",
              "券商剩余可融（元）",
              s.credit,
              (credit) => change({ ...s, credit }),
              "无额度填 0",
            )}
            {number("live-debt", "已有融资负债（元）", s.debt, (debt) => change({ ...s, debt }), "默认 0")}
          </FieldGroup>
        </details>
      )}
      {s.stocks.map((p, i) => {
        const id = "opening-" + i + "-";
        function edit(patch: Partial<Stock>) {
          change({ ...s, stocks: s.stocks.map((v, j) => (i === j ? { ...v, ...patch } : v)) });
        }
        return (
          <FieldGroup key={id} className="grid gap-3 border-t pt-3 sm:grid-cols-2">
            <InputField
              label="证券代码"
              description={p.symbol.length === 6 ? instrumentLink(p.symbol) : undefined}
              value={p.symbol}
              id={id + "code"}
              maxLength={6}
              placeholder="6 位代码"
              onChange={(e) => edit({ symbol: e.target.value })}
            />
            <DatePickerField
              label="首次买入日"
              id={id + "day"}
              aria-label="首次买入日"
              maxDate={new Date(Date.parse(s.start || todayChinaIsoDate()) - 86400000).toISOString().slice(0, 10)}
              value={p.bought}
              onChange={(bought) => edit({ bought })}
            />
            {number(id + "qty", "持有数量（股或份）", p.qty, (qty) => edit({ qty }))}
            {number(
              id + "available",
              "可卖数量（股或份）",
              p.available,
              (available) => edit({ available }),
              "默认全部可卖",
            )}
            {number(id + "cost", "持仓成本价", p.cost, (cost) => edit({ cost }))}
            {number(id + "price", "期末参考价", p.price, (price) => edit({ price }))}
            <Button
              variant="ghost"
              size="sm"
              onClick={() => change({ ...s, stocks: s.stocks.filter((_, j) => i !== j) })}
            >
              移除持仓 {i + 1}
            </Button>
          </FieldGroup>
        );
      })}
      <FieldDescription>
        {s.stocks.length
          ? "按已有持仓启动，首次买入日须早于跟踪起始日。"
          : "空仓启动，不继承历史回放的持仓或委托。"}
        确认后建立独立账本，不连接券商下单。
      </FieldDescription>
      <InlineGroup align="stretch">
        <Button
          size="sm"
          variant="outline"
          disabled={s.stocks.length >= 100}
          onClick={() =>
            change({
              ...s,
              stocks: [...s.stocks, { symbol: "", qty: "", available: "", cost: "", price: "", bought: "" }],
            })
          }
        >
          添加已有持仓
        </Button>
        {!different && (
          <Button size="sm" variant="ghost" onClick={() => setDifferent(true)}>
            设置可用现金
          </Button>
        )}
      </InlineGroup>
    </>
  );
}
