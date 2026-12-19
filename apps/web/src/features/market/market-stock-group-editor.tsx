"use client";

import { useStockLabel } from "@/features/market/stock-label";
import { useMutation } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useId, useState } from "react";

import { InputField } from "@/components/ui/input-field";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { FieldDescription, FieldGroup } from "@/components/ui/field";
import { DataPlatformErrorState } from "@/features/data-platform/data-platform-presenters";
import {
  createWatchlist, updateWatchlist, watchlistStockSymbol, type StockWatchlist,
} from "@/lib/api/watchlists";

import { MarketInstrumentSearch } from "./market-instrument-search";
import type { MarketInstrumentMatch } from "./market-monitor-client";
import { maxStockGroupSize } from "./market-stock-group-state";

export function MarketStockGroupEditor({ group, token, names, onClose, onCloseAutoFocus, onSaved }: {
  group?: StockWatchlist;
  token: string;
  names: ReadonlyMap<string, string>;
  onClose: () => void;
  onCloseAutoFocus: (event: Event) => void;
  onSaved: (group: StockWatchlist) => void;
}) {
  const stockLabel = useStockLabel();
  const nameId = useId();
  const countId = useId();
  const [name, setName] = useState(group?.name ?? "");
  const [added, setAdded] = useState<MarketInstrumentMatch[]>([]);
  const [removed, setRemoved] = useState<string[]>([]);
  const kept = group?.items.filter((item) => !removed.includes(item.id)) ?? [];
  const currentSymbols = new Set(kept.map(watchlistStockSymbol).filter(Boolean));
  added.forEach((item) => currentSymbols.add(item.symbol));
  const full = currentSymbols.size >= maxStockGroupSize;
  const save = useMutation({
    mutationFn: () => group ? updateWatchlist(token, group.id, {
      ...(name.trim() !== group.name ? { name: name.trim() } : {}),
      add_stock_symbols: added.map((item) => item.symbol), remove_item_ids: removed,
    }) : createWatchlist(token, { name: name.trim(), stock_symbols: added.map((item) => item.symbol) }),
    onSuccess: onSaved,
  });

  function addItem(item: MarketInstrumentMatch) {
    if (full || currentSymbols.has(item.symbol)) return;
    // 还原本次移除的原条目，保留已有备注和价格阈值。
    const original = group?.items.find((row) => watchlistStockSymbol(row) === item.symbol);
    if (original) setRemoved((items) => items.filter((id) => id !== original.id));
    else setAdded((items) => [...items, item]);
  }

  return <Dialog open onOpenChange={(open) => { if (!open && !save.isPending) onClose(); }}>
    <DialogContent layout="custom" size="form" className="flex flex-col gap-0 overflow-hidden p-0" onCloseAutoFocus={onCloseAutoFocus}>
      <DialogHeader className="shrink-0 border-b px-5 py-4 pr-12">
        <DialogTitle>{group?.is_default ? "编辑自选股" : group ? "编辑股票分组" : "新建股票分组"}</DialogTitle>
        <DialogDescription className="sr-only">管理股票分组的自定义成分。</DialogDescription>
      </DialogHeader>
      <form className="flex min-h-0 flex-col overflow-hidden" onSubmit={(event) => {
        event.preventDefault();
        if (name.trim() && !save.isPending) save.mutate();
      }}>
        <div className="min-h-0 overflow-y-auto px-5 py-4">
          <FieldGroup className="gap-4">
            {group?.is_default ? null : <InputField label="分组名称" id={nameId} value={name} onChange={(event) => setName(event.target.value)} maxLength={120}
              placeholder="例如：半导体观察组" required autoComplete="off" />}
            <div className="grid gap-1.5">
              <MarketInstrumentSearch scope="stock" label="添加成分" showLabel keepQuery allowManual="unavailable"
                descriptionId={countId} onSelect={addItem} isOptionDisabled={(item) => full || currentSymbols.has(item.symbol)} />
              <FieldDescription id={countId}>{currentSymbols.size} / {maxStockGroupSize} 只 A 股</FieldDescription>
            </div>
          </FieldGroup>
          {(kept.length || added.length) ? <ul aria-label="已选成分" className="mt-3 flex flex-wrap gap-1.5">
            {kept.map((item) => {
              const symbol = watchlistStockSymbol(item);
              const label = stockLabel(symbol ?? item.symbol, (symbol && names.get(symbol)) || item.display_name);
              return <li key={item.id}><MemberChip label={label} remove={() => setRemoved((items) => [...items, item.id])} /></li>;
            })}
            {added.map((item) => <li key={item.symbol}><MemberChip label={stockLabel(item.symbol, item.name)}
              remove={() => setAdded((items) => items.filter((row) => row.symbol !== item.symbol))} /></li>)}
          </ul> : null}
          {save.isError ? <div className="mt-4"><DataPlatformErrorState error={save.error} /></div> : null}
        </div>
        <DialogFooter className="shrink-0 border-t px-5 py-3">
          <Button type="button" variant="outline" onClick={onClose} disabled={save.isPending}>取消</Button>
          <Button type="submit" disabled={!name.trim() || save.isPending}>{save.isPending ? "正在保存…" : "保存分组"}</Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>;
}

function MemberChip({ label, remove }: { label: string; remove: () => void }) {
  return <Badge variant="secondary" className="gap-1 py-0.5 pl-2 pr-0.5 font-normal">
    {label}<Button type="button" variant="ghost" size="icon" className="size-6"
      aria-label={`移除 ${label}`} onClick={remove}><X aria-hidden="true" /></Button>
  </Badge>;
}
