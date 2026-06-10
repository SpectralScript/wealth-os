import Link from "next/link";
import { ArrowRight } from "lucide-react";

import { Button } from "@/components/ui/button";
import { EmptyState, type EmptyStateActionItem } from "@/components/ui/feedback-state";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import { cn } from "@/lib/utils";

export type ActionListItem = {
  title: string;
  description: string;
  label: string;
  actionLabel?: string;
  tone: StatusTone;
  href?: string;
};

type ActionListProps = {
  items: ActionListItem[];
  emptyActionItems?: EmptyStateActionItem[];
  emptyActionsLabel?: string;
  emptyDescription?: string;
  emptyTitle?: string;
  className?: string;
};

export function ActionList({
  emptyActionItems,
  emptyActionsLabel = "待办空态恢复路径",
  items,
  emptyDescription = "暂无待处理事项。",
  emptyTitle = "暂无待处理动作",
  className,
}: ActionListProps) {
  if (items.length === 0) {
    return (
      <EmptyState
        actionItems={emptyActionItems}
        actionsLabel={emptyActionsLabel}
        title={emptyTitle}
      >
        {emptyDescription}
      </EmptyState>
    );
  }

  return (
    <div className={cn("flex flex-col gap-3", className)}>
      {items.map((item) => (
        <ActionListRow item={item} key={`${item.href ?? "action"}-${item.title}`} />
      ))}
    </div>
  );
}

function ActionListRow({ item }: { item: ActionListItem }) {
  const content = (
    <>
      <span className="min-w-0">
        <span className="flex flex-wrap items-center gap-2">
          <StatusPill tone={item.tone}>{item.label}</StatusPill>
          <span className="font-semibold text-foreground">{item.title}</span>
        </span>
        <span className="mt-2 block text-sm leading-6 text-muted-foreground">
          {item.description}
        </span>
      </span>
      {item.href ? (
        <Button asChild size="sm" variant="ghost">
          <span>
            {item.actionLabel ?? "处理"}
            <ArrowRight data-icon="inline-end" />
          </span>
        </Button>
      ) : null}
    </>
  );
  const className = "flex flex-col gap-3 rounded-md border border-border bg-muted/20 p-4 transition sm:flex-row sm:items-start sm:justify-between";

  if (!item.href) {
    return <div className={className}>{content}</div>;
  }

  return (
    <Link className={cn(className, "hover:border-primary/40 hover:bg-muted/35")} href={item.href}>
      {content}
    </Link>
  );
}
