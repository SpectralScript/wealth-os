import { cn } from "@/lib/utils";

export function DivergingValue({ value, limit, percent = false }: {
  value: number | null;
  limit: number;
  percent?: boolean;
}) {
  if (value == null || !Number.isFinite(value)) return <>—</>;
  const width = limit > 0 ? Math.min(1, Math.abs(value) / limit) * 50 : 0;
  return (
    <span className="inline-flex flex-col-reverse items-end justify-end gap-2 pb-1 tabular-nums sm:min-w-36 sm:flex-row sm:items-center sm:pb-0">
      <span aria-hidden className="relative h-2 w-16 rounded-sm bg-muted sm:h-2.5 sm:w-24">
        <span className="absolute -inset-y-1 left-1/2 border-l border-muted-foreground" />
        <span className={cn("absolute inset-y-0", value < 0 ? "right-1/2 bg-chart-4" : "left-1/2 bg-primary")}
          style={{ width: width + "%" }} />
      </span>
      <span className={percent ? "min-w-20" : "min-w-14"}>{percent ? (value * 100).toFixed(2) + "%" : value.toFixed(3)}</span>
    </span>
  );
}
