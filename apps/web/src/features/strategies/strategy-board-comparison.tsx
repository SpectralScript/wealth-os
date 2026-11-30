import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

type ComparisonItem = {
  label: string;
  value: number | null | undefined;
  tone?: "primary" | "context";
  history?: (value: string) => ReactNode;
};

export function StrategyBoardComparison({ title, items, format, maximum, signed, note }: {
  title: string;
  items: readonly ComparisonItem[];
  format: (value: number) => string;
  maximum?: number;
  signed?: boolean;
  note?: ReactNode;
}) {
  const values = items.flatMap(({ value }) => value != null && Number.isFinite(value) ? [value] : []);
  const bound = Math.max(maximum ?? 0, ...values.map((value) => Math.abs(value)));
  const centered = signed ?? values.some((value) => value < 0);
  const zero = centered ? 50 : 0;

  return <figure aria-label={title} className="flex min-w-0 flex-col gap-2">
    <figcaption className="text-sm font-semibold">{title}</figcaption>
    <dl className="flex flex-col gap-2.5">
      {items.map(({ label, value, tone = "primary", history }) => {
        const available = value != null && Number.isFinite(value);
        const width = available && bound > 0 ? Math.abs(value) / bound * (centered ? 50 : 100) : 0;
        return <div key={label} className="grid min-w-0 grid-cols-[minmax(0,1fr)_auto] items-baseline gap-x-3 gap-y-1.5 text-sm">
          <dt className="min-w-0 text-muted-foreground">{label}</dt>
          <dd className="font-medium tabular-nums">{history ? history(available ? format(value) : "—") : available ? format(value) : "—"}</dd>
          {available ? <div aria-hidden="true" className="relative col-span-2 h-2 rounded-full bg-muted">
            <span className={cn("absolute inset-y-0 rounded-full", tone === "primary" ? "bg-primary" : "bg-muted-foreground/65")}
              style={{ width: `${width}%`, left: `${value < 0 ? zero - width : zero}%` }} />
            {centered ? <span className="absolute inset-y-[-2px] left-1/2 w-px bg-muted-foreground/70" /> : null}
          </div> : null}
        </div>;
      })}
    </dl>
    {bound > 0 && values.length ? <div aria-hidden="true" className="flex justify-between text-[11px] tabular-nums text-muted-foreground">
      <span>{format(centered ? -bound : 0)}</span>{centered ? <span>{format(0)}</span> : null}<span>{format(bound)}</span>
    </div> : null}
    {note ? <p className="text-xs leading-relaxed text-muted-foreground">{note}</p> : null}
  </figure>;
}

const signedPercent = new Intl.NumberFormat("zh-CN", { style: "percent", maximumFractionDigits: 2, signDisplay: "exceptZero" });
const signedNumber = new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2, signDisplay: "exceptZero" });

export const formatSignedPercent = (value: number) => signedPercent.format(value);
export const formatPoints = (value: number) => `${signedNumber.format(value * 100)} 个百分点`;
