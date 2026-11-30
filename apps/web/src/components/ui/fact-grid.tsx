import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

type FactProps = { label: ReactNode; className?: string } & (
  { value: ReactNode; children?: never } | { children: ReactNode; value?: never }
);

export function Fact({ label, value, children, className }: FactProps) {
  return <div className={cn("flex min-w-0 flex-col gap-1", className)}>
    <dt className="text-xs leading-5 text-muted-foreground">{label}</dt>
    <dd className="min-w-0 whitespace-pre-wrap text-sm font-medium leading-5 tabular-nums [overflow-wrap:anywhere]">
      {children ?? value}
    </dd>
  </div>;
}

export function FactGrid({ facts, className }: {
  facts: readonly { label: string; value: ReactNode }[];
  className?: string;
}) {
  return <dl className={cn("grid min-w-0 gap-x-5 gap-y-4 min-[360px]:grid-cols-2 sm:grid-cols-3", className)}>
    {facts.map(({ label, value }) => <Fact key={label} label={label} value={value} />)}
  </dl>;
}
