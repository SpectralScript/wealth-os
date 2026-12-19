"use client";

import { budgetAnnualPercent } from "./financing-contracts";
import { creditStockBps } from "./trade-fees";
import { useState } from "react";
import { SelectField } from "@/components/ui/select-field";
import { Button } from "@/components/ui/button";
import { InlineGroup } from "@/components/layout/inline-group";

type Account = {
  credit?: number;
  debt?: number;
  financing_limit?: number | null;
  broker?: { credit?: number; contracts?: readonly unknown[] | null } | null;
};

export function hasCreditAccount(book: Account | undefined, financing: boolean | undefined, marginTrade: boolean, project = false) {
  if (project) return Boolean(financing);
  const limit = book?.credit || book?.financing_limit || book?.broker?.credit;
  return Boolean(financing || marginTrade || book?.debt || book?.broker?.contracts?.length || limit);
}

export function FeeAccountField({ value, onChange, financing, creation }: {
  value: string; onChange: (account: string) => void; financing: boolean; creation?: boolean;
}) {
  return <SelectField label="账户类型" disabled={financing} value={financing ? "credit" : value}
    description={creation ? (financing ? "融资策略仅支持信用账户，创建后不可更改。" : "实盘创建后不可更改账户类型。") : undefined}
    onChange={onChange} options={{ credit: "信用账户 · 万 " + creditStockBps, ordinary: "普通账户 · 万 1.154" }} />;
}

export function useCommissionPreset(account: string, credit: boolean, fixed?: "credit" | "ordinary") {
  const key = "wealthos.commission.ordinary.v1." + account;
  const [selected, setSelected] = useState(() => {
    if (fixed) return false;
    try { return localStorage.getItem(key) === "zhangle"; } catch { return false; }
  });
  const [temporary, setTemporary] = useState(false);
  function toggle() {
    if (fixed) return;
    try {
      if (selected) localStorage.removeItem(key);
      else localStorage.setItem(key, "zhangle");
      setTemporary(false);
    } catch { setTemporary(true); }
    setSelected(!selected);
  }
  return { selected: fixed ? fixed === "ordinary" : selected && !credit, fixed, credit, temporary, toggle };
}

export function CommissionPreset({ preset, onChange }: {
  preset: ReturnType<typeof useCommissionPreset>; onChange?: () => void;
}) {
  const creditLabel = "信用账户 · 沪深股票佣金估算万 " + creditStockBps;
  if (preset.fixed === "ordinary") return <p className="text-xs text-muted-foreground">
    普通账户 · 股票万 1.154 · 场内开基万 1
  </p>;
  if (preset.fixed || preset.credit) return <p className="text-xs text-muted-foreground">
    {creditLabel}{preset.credit && <> · 融资预算年化 {budgetAnnualPercent}%</>}
  </p>;
  return <InlineGroup justify="between">
    <span className="text-xs text-muted-foreground">
      {preset.selected ? "普通账户 · 股票万 1.154 · 场内开基万 1" : creditLabel} · {preset.temporary ? "仅本次有效" : "本浏览器按账户记住选择"}
    </span>
    <Button type="button" size="sm" variant="outline" onClick={() => { preset.toggle(); onChange?.(); }}>
      {preset.selected ? "改用信用账户费率" : "使用涨乐普通账户费率"}
    </Button>
  </InlineGroup>;
}
