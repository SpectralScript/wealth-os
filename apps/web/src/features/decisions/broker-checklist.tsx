"use client";

import { instrumentLink } from "@/features/market/instrument-link";
import { useState } from "react";
import { InlineGroup } from "@/components/layout/inline-group";
import { Button } from "@/components/ui/button";
import { FieldGroup } from "@/components/ui/field";
import { InputField } from "@/components/ui/input-field";
import { SelectField } from "@/components/ui/select-field";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { useStockLabel } from "@/features/market/stock-label";
import { todayChinaIsoDate } from "@/lib/time";
import { ManualFactsDialog } from "./manual-fact-form";
import type { ComponentProps } from "react";

type Line = { symbol: string; side: "buy" | "sell"; quantity: string; available: string; status: string };
const blank = (): Line => ({ symbol: "", side: "sell", quantity: "", available: "", status: "待核对" });
const valid = (v: string) => /^\d{1,12}(\.\d{1,4})?$/.test(v) && Number(v) > 0;
export function inspect(lines: Line[], cash: string) {
  const symbols = new Set<string>();
  let cost = 0;
  for (const r of lines) {
    if (!/^\d{6}\.(SZ|SH)$/.test(r.symbol)) return "请输入带交易所后缀的六位证券代码。";
    if (symbols.has(r.symbol)) return "同一证券有重复或相反计划，请先合并核对。";
    symbols.add(r.symbol);
    if (!/^\d{1,9}$/.test(r.quantity) || Number(r.quantity) <= 0 || !valid(r.available))
      return "请补全正整数数量及资金或可卖额度。";
    if (r.side === "buy") {
      if (Number(r.quantity) % 100 !== 0) return "买入数量与基准的百股或百份口径不符。";
      cost += Math.round(Number(r.available) * 10000);
    } else if (!Number.isInteger(Number(r.available)) || Number(r.quantity) > Number(r.available))
      return "卖出数量超过可卖额度或额度不是整数。";
  }
  if (cost && (!valid(cash) || cost > Math.round(Number(cash) * 10000)))
    return "请核对资金。含费预算不能超过可用现金，不预支卖出款。";
  return "";
}
export function BrokerChecklist(
  props: Omit<ComponentProps<typeof ManualFactsDialog>, "prefill" | "triggerLabel">,
) {
  const [date] = useState(todayChinaIsoDate);
  const [lines, setLines] = useState<Line[]>([blank()]);
  const [cash, setCash] = useState("");
  const label = useStockLabel();
  const problem = inspect(lines, cash);
  const confirmed = lines.filter((r) => r.status === "部分成交" || r.status === "全部成交");
  const locked = lines.some((l) => l.status !== "待核对");
  function change(i: number, patch: Partial<Line>) {
    setLines(lines.map((r, j) => (i === j ? { ...r, ...patch } : r)));
  }
  return (
    <details className="text-sm">
      <summary className="cursor-pointer font-medium">手动核对清单</summary>
      <div className="grid gap-3 pt-3">
        <p>
          {props.accountName} · {date} ·
          仅核对本人已有决定。草稿只在本页保留，刷新、切换账户或进入账单复核后清空。
        </p>
          <InputField
            label="已核对可用现金（元）"
            disabled={locked}
            inputMode="decimal"
            value={cash}
            onChange={(e) => setCash(e.target.value)}
          />
        <ol className="divide-y">
          {lines.map((r, i) => (
            <li key={i} className="grid gap-3 py-3">
              <strong>
                第 {i + 1} 笔 · {r.symbol ? instrumentLink(r.symbol) : "待填写"}
              </strong>
              <FieldGroup layout="pair">
                <InputField
                  label="证券代码"
                  description="六位代码后加 .SH 或 .SZ"
                  disabled={locked}
                  value={r.symbol}
                  onChange={(e) => change(i, { symbol: e.target.value.trim().toUpperCase() })}
                />
                <SelectField
                  label="方向"
                  disabled={locked}
                  options={{ sell: "卖出", buy: "买入" }}
                  value={r.side}
                  onChange={(v) =>
                    change(i, { side: v === "sell" ? "sell" : "buy", available: "", quantity: "" })
                  }
                />
                <InputField
                  label="计划数量（股或份）"
                  disabled={locked}
                  inputMode="numeric"
                  value={r.quantity}
                  onChange={(e) => change(i, { quantity: e.target.value })}
                />
                <InputField
                  label={r.side === "buy" ? "含费预算（元）" : "已核对可卖数量（股或份）"}
                  disabled={locked}
                  inputMode="decimal"
                  value={r.available}
                  onChange={(e) => change(i, { available: e.target.value })}
                />
              </FieldGroup>
              <InlineGroup>
                <SelectField
                  label="券商 App 状态"
                  disabled={!!problem}
                  options={["待核对", "已委托", "未成交", "部分成交", "全部成交"].map((value) => ({
                    value,
                    label: value,
                  }))}
                  value={r.status}
                  onChange={(status) => change(i, { status })}
                />
                {!locked && lines.length > 1 && (
                  <Button variant="outline" onClick={() => setLines(lines.filter((_, j) => i !== j))}>
                    移除此笔
                  </Button>
                )}
              </InlineGroup>
            </li>
          ))}
        </ol>
        {!locked && (
          <InlineGroup>
            <Button variant="outline" onClick={() => setLines([...lines, blank()])}>
              增加一笔
            </Button>
          </InlineGroup>
        )}
        {problem ? (
          <Alert>
            <AlertDescription>{problem}</AlertDescription>
          </Alert>
        ) : (
          <p role="status">
            共 {lines.length} 笔，买入预算合计{" "}
            {lines.reduce((s, r) => s + (r.side === "buy" ? Number(r.available) : 0), 0).toFixed(2)}{" "}
            元。请在券商 App 另行核对日期、价格、权限、可卖数量和未撤委托。状态不会下单或入账。
          </p>
        )}
        {confirmed.length > 0 && (
          <>
            <p>
              选择首笔后可在同一批次添加多笔。按实际回单逐笔登记成交编号、数量、均价、税费及剩余可卖量。未成交部分不登记。已导入或已登记的成交不要重复录入。
            </p>
            <InlineGroup>
              {confirmed.map((r) => (
                <ManualFactsDialog
                  key={r.symbol}
                  {...props}
                  prefill={{ market: "CN", symbol: r.symbol, side: r.side }}
                  triggerLabel={
                    "按回单录入 " + label(r.symbol,undefined,"CN") + " " + (r.side === "buy" ? "买入" : "卖出") + "成交"
                  }
                />
              ))}
            </InlineGroup>
          </>
        )}
      </div>
    </details>
  );
}
