import type { ReactNode } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { Badge } from "@/components/ui/badge";
import { PagedItems } from "@/components/ui/paged-items";

import { money, orderKey, type Signal } from "./model";
import type { Trade } from "./replay-ledger";

export function SignalFills({ signal, trades, correct, context = "plan", record }: {
  signal: Signal;
  trades: Trade[];
  correct?: (trade: Trade) => ReactNode;
  context?: "plan" | "ledger" | "journal";
  record?: ReactNode;
}) {
  const key = orderKey(signal);
  const fills = trades.filter(t => t.day === signal.due && orderKey(t) === key)
    .sort((a, b) => (a.traded_at ?? "9999").localeCompare(b.traded_at ?? "9999"));
  if (!fills.length && context === "plan") return null;
  const qty = fills.reduce((sum, t) => sum + t.qty, 0);
  const delta = signal.qty - qty;
  const unit = signal.symbol.startsWith("5") ? "份" : "股";
  return (
    <section aria-label={(signal.name || signal.symbol) + "实际成交"} className="col-span-full grid min-w-0 gap-2 border-t pt-2 text-xs tabular-nums">
      <InlineGroup justify="between">
        <InlineGroup>
          <strong>{signal.due} · 实际成交 {fills.length} 笔</strong>
          {context === "journal" && <span>已成交 {qty} / {signal.qty} {unit}</span>}
          {(context !== "plan" || !delta) && <span className={delta < 0 ? "text-warning" : "text-muted-foreground"}>
            {delta < 0 ? "超出计划" : "剩余"} {Math.abs(delta)} {unit}
          </span>}
          {fills.length > 1 && <span>总费用 {money(fills.reduce((sum, t) => sum + t.fee, 0))} 元</span>}
        </InlineGroup>
        {delta > 0 && record}
      </InlineGroup>
      <PagedItems key={signal.due + key} items={fills} size={5} label="分笔成交">
        {items => items.map((t, i) => (
          <div key={t.trade_ref ?? t.external_id ?? i} className="grid min-w-0 gap-1 rounded-md bg-muted/50 px-3 py-2">
            <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-2">
              <InlineGroup>
                <strong>{t.traded_at?.slice(11, 19) || "时间未记录"}</strong>
                <span>成交价 {t.price} 元</span>
                <strong>{t.qty} {unit}</strong>
                <span>费用 {money(t.fee)} 元</span>
                {t.corrected && <Badge variant="outline">已更正</Badge>}
              </InlineGroup>
              {t.trade_ref && correct?.(t)}
            </div>
            <InlineGroup className="text-muted-foreground">
              {t.external_id && <span className="break-all">成交编号 {t.external_id}</span>}
              {t.commission != null && <span>佣金 {t.commission}</span>}
              {t.tax != null && <span>印花税 {t.tax}</span>}
              {t.transfer_fee != null && <span>过户费 {t.transfer_fee}</span>}
              {t.other_fee != null && <span>其他费用 {t.other_fee}</span>}
              {Number(t.financing_amount) > 0 && <span>{t.side === "买入" ? "融资借入" : "卖券还本"} {money(Number(t.financing_amount))} 元</span>}
            </InlineGroup>
          </div>
        ))}
      </PagedItems>
    </section>
  );
}
