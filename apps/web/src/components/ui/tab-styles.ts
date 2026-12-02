import { cn } from "@/lib/utils";

export type TabLevel = 1 | 2;

export function tabListClasses(level: TabLevel) {
  return cn(
    "flex min-w-0 flex-wrap items-center justify-start gap-x-0.5 gap-y-1 text-muted-foreground",
    level === 1
      ? "w-full border-b border-border sm:gap-x-1.5"
      : "w-fit max-w-full rounded-lg border border-border/80 bg-muted/65 p-1 sm:gap-x-1",
  );
}

export function tabItemClasses(level: TabLevel) {
  return cn(
    "relative inline-flex max-w-full min-w-0 shrink-0 items-center justify-center gap-1.5 whitespace-normal break-words",
    "px-2 text-center text-xs font-medium leading-snug transition-colors motion-reduce:transition-none sm:px-3",
    "hover:text-foreground data-[state=active]:font-semibold data-[state=active]:text-primary",
    "focus-visible:z-[1] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50",
    "data-[state=active]:after:absolute data-[state=active]:after:inset-x-2",
    "data-[state=active]:after:rounded-t data-[state=active]:after:bg-primary sm:data-[state=active]:after:inset-x-3",
    level === 1
      ? "min-h-11 rounded-t-md py-2.5 hover:bg-muted/60 sm:text-sm data-[state=active]:bg-accent/60 data-[state=active]:after:-bottom-px data-[state=active]:after:h-0.5"
      : "min-h-9 rounded-md px-2.5 py-1.5 hover:bg-card/60 data-[state=active]:bg-card data-[state=active]:shadow-panel data-[state=active]:after:bottom-0.5 data-[state=active]:after:h-px",
  );
}
