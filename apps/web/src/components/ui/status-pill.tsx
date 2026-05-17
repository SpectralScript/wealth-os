import { cn } from "@/lib/utils";

import { Badge } from "./badge";

export type StatusTone = "ok" | "degraded" | "failed" | "neutral";

type StatusPillProps = {
  tone: StatusTone;
  children: React.ReactNode;
};

const toneClassName: Record<StatusTone, string> = {
  ok: "border-success/25 bg-success/10 text-success",
  degraded: "border-warning/30 bg-warning/10 text-amber-700",
  failed: "border-danger/30 bg-danger/10 text-danger",
  neutral: "border-border bg-muted text-muted-foreground",
};

export function StatusPill({ tone, children }: StatusPillProps) {
  return (
    <Badge
      variant="outline"
      className={cn(
        "inline-flex items-center gap-2 rounded-md px-2.5 py-1",
        toneClassName[tone],
      )}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden="true" />
      {children}
    </Badge>
  );
}
