import type { ComponentPropsWithoutRef, ReactNode } from "react";

import { cn } from "@/lib/utils";

type FactProps = { label: ReactNode; className?: string } & (
  { value: ReactNode; children?: never } | { children: ReactNode; value?: never }
);

export function Fact({ label, value, children, className }: FactProps) {
  return (
    <div className={cn("flex min-w-0 flex-col gap-1", className)}>
      <dt className="text-xs leading-5 text-muted-foreground">{label}</dt>
      <dd className="min-w-0 whitespace-pre-wrap text-sm font-medium leading-5 tabular-nums [overflow-wrap:anywhere]">
        {children ?? value}
      </dd>
    </div>
  );
}

const columns = {
  auto: "min-[360px]:grid-cols-2 sm:grid-cols-3",
  2: "sm:grid-cols-2",
  3: "sm:grid-cols-3",
  4: "grid-cols-2 sm:grid-cols-4",
};

type FactGridProps = Omit<ComponentPropsWithoutRef<"dl">, "children"> & {
  columns?: keyof typeof columns;
} & (
    | { facts: readonly { label: string; value: ReactNode }[]; children?: never }
    | { children: ReactNode; facts?: never }
  );

export function FactGrid({ facts, children, columns: count = "auto", className, ...props }: FactGridProps) {
  return (
    <dl className={cn("grid min-w-0 gap-x-5 gap-y-4", columns[count], className)} {...props}>
      {facts ? facts.map(({ label, value }) => <Fact key={label} label={label} value={value} />) : children}
    </dl>
  );
}
