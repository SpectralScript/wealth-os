import type { ReactNode } from "react";

import { EmptyState, type EmptyStateActionItem } from "@/components/ui/feedback-state";
import { cn } from "@/lib/utils";

export type EvidenceListItem = {
  label: string;
  value: ReactNode;
};

type EvidenceListProps = {
  items: EvidenceListItem[];
  title?: string;
  emptyTitle?: string;
  emptyDescription?: string;
  emptyActionItems?: EmptyStateActionItem[];
  emptyActionsLabel?: string;
  className?: string;
  gridClassName?: string;
  itemClassName?: string;
};

export function EvidenceList({
  items,
  title,
  emptyTitle = "暂无证据记录",
  emptyDescription = "暂无记录",
  emptyActionItems,
  emptyActionsLabel,
  className,
  gridClassName,
  itemClassName,
}: EvidenceListProps) {
  return (
    <div className={cn("rounded-md border border-border bg-muted/10 p-3", className)}>
      {title ? <p className="text-xs text-muted-foreground">{title}</p> : null}
      {items.length > 0 ? (
        <dl className={cn("grid gap-2", title ? "mt-2" : null, gridClassName)}>
          {items.map((item) => (
            <div
              className={cn("rounded-md border border-border bg-background px-3 py-2", itemClassName)}
              key={`${item.label}-${String(item.value)}`}
            >
              <dt className="text-xs text-muted-foreground">{item.label}</dt>
              <dd className="mt-1 break-words text-sm font-medium text-foreground">
                {item.value}
              </dd>
            </div>
          ))}
        </dl>
      ) : (
        <div className={title ? "mt-2" : undefined}>
          <EmptyState
            actionItems={emptyActionItems}
            actionsLabel={emptyActionsLabel}
            title={emptyTitle}
          >
            {emptyDescription}
          </EmptyState>
        </div>
      )}
    </div>
  );
}
