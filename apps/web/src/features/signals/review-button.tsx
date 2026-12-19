"use client";

import { Button } from "@/components/ui/button";
import { stockSymbol, type EventContext } from "./context";
import { useInstrumentMarketDialog } from "../market/instrument-market-dialog";

export function ReviewButton({
  symbol: raw,
  name,
  event,
  onOpen,
}: {
  onOpen?: () => void;
  symbol: string;
  name?: string;
  event: EventContext;
}) {
  const symbol = stockSymbol(raw);
  const details = useInstrumentMarketDialog();
  if (!details || !/^\d{6}\.(SH|SZ)$/.test(symbol) || !/^\d{4}-\d{2}-\d{2}$/.test(event.day)) return null;
  return (
    <Button
      type="button"
      size="sm"
      variant="outline"
      onClick={() => {
        details.open({ kind: "stock", symbol, name: name ?? symbol, event }, "chart");
        onOpen?.();
      }}
    >
      回看日 K
    </Button>
  );
}
