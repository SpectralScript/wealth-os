import { cn } from "@/lib/utils";

export function ValueTrack({ value, scale = 1, signed = false, className }: {
  value: number | null | undefined;
  scale?: number;
  signed?: boolean;
  className?: string;
}) {
  const valid = value != null && Number.isFinite(value);
  const proportion = valid && scale > 0 ? Math.min(Math.abs(value) / scale, 1) : 0;
  const width = proportion * (signed ? 50 : 100);
  const negative = valid && value < 0;
  return <span aria-hidden="true" className={cn(
    "relative block h-2 overflow-hidden rounded-full bg-muted",
    !valid && "border border-dashed border-muted-foreground/45 bg-transparent",
    className,
  )}>
    {valid ? <>
      {signed ? <span className="absolute inset-y-0 left-1/2 w-px bg-muted-foreground/50" /> : null}
      <span className="absolute inset-y-0 rounded-full"
        style={{
          left: signed ? negative ? `${50 - width}%` : "50%" : 0, width: `${width}%`,
          backgroundColor: `hsl(var(${signed ? negative ? "--market-fall" : "--market-rise" : "--primary"}) / 0.8)`,
        }} />
    </> : null}
  </span>;
}
