import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

import { ValueTrack } from "./value-track";

export function SignedRankList({ label, items }: {
  label: string;
  items: readonly { id: string; name: ReactNode; value: number | null | undefined; display: ReactNode }[];
}) {
  const scale = items.reduce((max, item) => item.value != null && Number.isFinite(item.value)
    ? Math.max(max, Math.abs(item.value)) : max, 0);
  return <ul aria-label={label} className="grid min-w-0 gap-1 divide-y divide-border/55">
    {items.map(({ id, name, value, display }) => <li key={id}
      className="grid min-w-0 grid-cols-[minmax(4.5rem,1.05fr)_minmax(2rem,1fr)_max-content] items-center gap-x-2 py-1.5 sm:gap-x-3">
      <span className="min-w-0 break-words text-sm font-medium">{name}</span>
      <ValueTrack value={value} scale={scale} signed />
      <span className={cn("text-right text-sm font-medium tabular-nums",
        value != null && value > 0 && "text-market-rise",
        value != null && value < 0 && "text-market-fall")}>{display}</span>
    </li>)}
  </ul>;
}
