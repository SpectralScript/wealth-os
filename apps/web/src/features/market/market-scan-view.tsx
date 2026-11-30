import { Grid2X2, Table2 } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { ValueTrack } from "@/components/visualization/value-track";
import { cn } from "@/lib/utils";

import { marketTone } from "./market-monitor-client";

export type MarketScanView = "table" | "tiles";

export function MarketScanViewSwitch({ value, onChange }: { value?: MarketScanView; onChange: (view: MarketScanView) => void }) {
  return <div role="group" aria-label="结果显示方式" className="flex w-fit items-center gap-0.5 rounded-md bg-muted p-0.5">
    <Button type="button" size="sm" variant={value === "table" ? "secondary" : "ghost"} aria-pressed={value === "table"}
      className="aria-pressed:bg-background aria-pressed:shadow-sm"
      onClick={() => onChange("table")}><Table2 aria-hidden="true" />表格</Button>
    <Button type="button" size="sm" variant={value === "tiles" ? "secondary" : "ghost"} aria-pressed={value === "tiles"}
      className="aria-pressed:bg-background aria-pressed:shadow-sm"
      onClick={() => onChange("tiles")}><Grid2X2 aria-hidden="true" />强弱图</Button>
  </div>;
}

type Movement = {
  id: string;
  name: string;
  value: number | null;
  display: string;
  secondary?: string;
  note?: string;
  preview?: ReactNode;
  open: () => void;
};

function movementClass(value: number | null, scale: number, directional: boolean) {
  if (value === null || value === 0) return "bg-muted/30";
  const intensity = Math.abs(value) / scale;
  if (!directional) return intensity >= 0.65 ? "bg-primary/15" : intensity >= 0.3 ? "bg-primary/10" : "bg-primary/5";
  if (value > 0) return intensity >= 0.65 ? "bg-market-rise/15" : intensity >= 0.3 ? "bg-market-rise/10" : "bg-market-rise/5";
  return intensity >= 0.65 ? "bg-market-fall/15" : intensity >= 0.3 ? "bg-market-fall/10" : "bg-market-fall/5";
}

export function MarketMovementTiles({ items, metric, directional = true }: { items: Movement[]; metric: string; directional?: boolean }) {
  const scale = Math.max(0, ...items.map((item) => Math.abs(item.value ?? 0)));
  return <section aria-label={metric} className="grid gap-2 p-3 sm:p-4">
    <p className="text-xs text-muted-foreground">{metric} · 条长及色深按当前结果的幅度显示</p>
    <ul className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-4">
      {items.map((item) => <li key={item.id} className="min-w-0">
        <Button type="button" variant="outline" onClick={item.open}
          className={cn("grid h-full min-h-24 w-full grid-cols-1 content-start justify-items-start gap-1 whitespace-normal px-3 py-2.5 text-left",
            movementClass(item.value, scale, directional))}>
          <span className="min-w-0 max-w-full break-words font-semibold">{item.name}</span>
          <span className="flex min-w-0 flex-wrap items-baseline gap-x-2 gap-y-0.5 tabular-nums">
            <span className={cn("text-lg font-semibold leading-none", directional && marketTone(item.value))}>{item.display}</span>
            {item.secondary ? <span className="text-xs font-normal">{item.secondary}</span> : null}
          </span>
          <ValueTrack value={item.value} scale={scale} signed={directional} className="my-0.5 w-full" />
          {item.preview}
          {item.note ? <span className="text-xs font-normal text-muted-foreground">{item.note}</span> : null}
        </Button>
      </li>)}
    </ul>
  </section>;
}
