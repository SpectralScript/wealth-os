import type { ReactNode } from "react";

export function MarketAnalysisRow({ label, children }: { label: string; children: ReactNode }) {
  return <section aria-label={label} className="flex min-w-0 items-center gap-2 px-2 text-xs sm:px-3">
    <span className="w-16 shrink-0 whitespace-nowrap font-medium">{label}</span>
    <div className="min-w-0 flex-1 overflow-x-auto overscroll-x-contain [scrollbar-width:thin]">
      <div className="flex w-max items-center gap-1 whitespace-nowrap px-0.5 py-0.5">{children}</div>
    </div>
  </section>;
}
