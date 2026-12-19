import { useId } from "react";

import { cn } from "@/lib/utils";

export function SeriesTrend({ values, className, wide = false, area = false, extent }: {
  values: number[];
  className?: string;
  extent?: number;
  wide?: boolean;
  area?: boolean;
}) {
  const gradient = useId();
  if (values.length < 2 || !values.every(Number.isFinite)) return null;
  const min = Math.min(...values);
  const span = Math.max(...values) - min;
  const y = (value: number) => {
    if (extent != null) return extent === 0 ? 16 : 16 - value / extent * 12;
    return span === 0 ? 16 : 28 - (value - min) * 24 / span;
  };
  const points = values.map((value, i) =>
    `${i * 92 / (values.length - 1) + 2},${y(value)}`).join(" ");
  return (
    <svg aria-hidden="true" viewBox="0 0 96 32" preserveAspectRatio={wide ? "none" : undefined}
      className={cn("h-7 w-20 max-w-full", className)}>
      {extent != null && <path d="M2,16 H94" fill="none" stroke="currentColor" strokeDasharray="2 2"
        vectorEffect="non-scaling-stroke" className="text-muted-foreground/60" />}
      {area && (
        <>
          <defs>
            <linearGradient id={gradient} x1="0" x2="0" y1="0" y2="1">
              <stop stopColor="currentColor" stopOpacity="0.2" />
              <stop offset="1" stopColor="currentColor" stopOpacity="0" />
            </linearGradient>
          </defs>
          <polygon points={`2,${extent == null ? 32 : 16} ${points} 94,${extent == null ? 32 : 16}`} fill={`url(#${gradient})`} />
        </>
      )}
      <polyline points={points} stroke="currentColor" strokeWidth="1.5" vectorEffect="non-scaling-stroke"
        strokeLinecap="round" strokeLinejoin="round" fill="none" />
    </svg>
  );
}
