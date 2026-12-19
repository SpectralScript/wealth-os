import type { ReactNode } from "react";
import { CheckCircle2, CircleAlert, Clock3, type LucideIcon } from "lucide-react";

import { cn } from "@/lib/utils";

const markers = {
  next: "bg-primary ring-4 ring-primary/10",
  future: "border-2 border-muted-foreground/60 bg-background",
  neutral: "bg-muted-foreground/60",
  success: "text-success",
  error: "text-destructive",
  pending: "text-primary",
  warning: "bg-warning",
};

export type NodeTone = keyof typeof markers;

const icons: Partial<Record<NodeTone, LucideIcon>> = {
  success: CheckCircle2,
  error: CircleAlert,
  pending: Clock3,
};

export function ScheduleNode({ time, caption, tone, children }: {
  time: ReactNode;
  caption?: string;
  tone: NodeTone;
  children: ReactNode;
}) {
  const Icon = icons[tone];
  return (
    <li className={cn(
      "group/node grid gap-x-2 text-sm",
      caption ? "grid-cols-[3.5rem_1rem_minmax(0,1fr)]" : "grid-cols-[3rem_1rem_minmax(0,1fr)]",
    )}>
      <div className="grid content-start justify-items-end gap-0.5 tabular-nums">
        <span className={cn("font-semibold leading-5", caption && "text-xs leading-5", tone === "next" && "text-primary")}>
          {time}
        </span>
        {caption && <span className="text-xs text-muted-foreground">{caption}</span>}
      </div>
      <span aria-hidden className="relative flex justify-center">
        <span className="absolute inset-y-0 border-l group-first/node:top-2.5 group-last/node:bottom-auto group-last/node:h-2.5 group-only/node:hidden" />
        {Icon ? (
          <Icon className={cn("relative mt-0.5 size-4 rounded-full bg-background", markers[tone])} />
        ) : (
          <span className={cn("relative mt-1.5 size-2 rounded-full", markers[tone])} />
        )}
      </span>
      <div className="grid min-w-0 content-start gap-1 pb-5 group-last/node:pb-0">
        {children}
      </div>
    </li>
  );
}
