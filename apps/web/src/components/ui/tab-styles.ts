import { cn } from "@/lib/utils";

export type TabLevel = 1 | 2;

export function tabListClasses(level: TabLevel) {
  return cn(
    "flex w-full min-w-0 flex-wrap items-center justify-start gap-y-1 border-b border-border text-muted-foreground",
    level === 1 ? "sm:gap-x-1.5" : "gap-x-1",
  );
}

export function tabItemClasses(level: TabLevel) {
  return cn(
    "relative inline-flex max-w-full min-w-0 shrink-0 items-center justify-center gap-1.5 whitespace-normal break-words",
    "rounded-t-md px-2 text-center text-xs font-medium leading-snug transition-colors motion-reduce:transition-none",
    "hover:bg-accent/60 hover:text-foreground data-[state=active]:font-semibold data-[state=active]:text-primary",
    "focus-visible:z-[1] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50",
    "data-[state=active]:after:absolute data-[state=active]:after:inset-x-0 data-[state=active]:after:-bottom-px",
    "data-[state=active]:after:rounded-t data-[state=active]:after:bg-primary",
    level === 1
      ? "min-h-11 bg-transparent data-[state=active]:bg-accent/70 py-2.5 sm:px-4 sm:text-[0.9375rem] xl:min-h-12 xl:px-5 xl:text-base data-[state=active]:after:h-[3px]"
      : "min-h-9 py-1.5 sm:px-3 sm:text-[0.8125rem] data-[state=active]:after:h-0.5",
  );
}
