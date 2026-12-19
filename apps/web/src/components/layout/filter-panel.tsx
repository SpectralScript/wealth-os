"use client";

import { ChevronDown, ListFilter, RotateCcw } from "lucide-react";
import { useId, useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";

export function FilterPanel({ children, active, onReset, summary, collapseOnMobile = false }: {
  children: ReactNode;
  active: string[];
  onReset: () => void;
  summary: string;
  collapseOnMobile?: boolean;
}) {
  const id = useId();
  const [expanded, setExpanded] = useState(!collapseOnMobile);
  return (
    <Card density="compact">
      <CardContent layout="stack" spacing="compact">
        <div className="flex min-w-0 flex-wrap items-center justify-between gap-2">
          <Button size="sm" variant="outline" className="px-2 sm:hidden"
            aria-expanded={expanded} aria-controls={id} onClick={() => setExpanded(!expanded)}>
            <ListFilter aria-hidden />筛选
            <ChevronDown aria-hidden className={cn("transition-transform", expanded && "rotate-180")} />
          </Button>
          <span role="status" className="flex items-center gap-2 text-sm tabular-nums text-muted-foreground">
            <ListFilter aria-hidden className="hidden size-4 text-primary sm:block" />{summary}
          </span>
          {active.length > 0 && (
            <Button size="sm" variant="outline" onClick={onReset}>
              <RotateCcw aria-hidden />重置筛选
            </Button>
          )}
        </div>
        {!expanded && active.length > 0 && (
          <p className="text-sm text-foreground [overflow-wrap:anywhere] sm:hidden">{active.join(" · ")}</p>
        )}
        <div id={id} className={cn("grid min-w-0 gap-3", !expanded && "max-sm:hidden")}>{children}</div>
      </CardContent>
    </Card>
  );
}
