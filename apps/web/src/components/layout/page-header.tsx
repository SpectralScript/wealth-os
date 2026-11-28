import type { ReactNode } from "react";
import Link from "next/link";

import { Button, type ButtonProps } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export type PageHeaderActionItem = {
  href: string;
  label: string;
  variant?: ButtonProps["variant"];
};

type PageHeaderProps = {
  actionItems?: PageHeaderActionItem[];
  actions?: ReactNode;
  actionsLabel?: string;
  aside?: ReactNode;
  asidePlacement?: "side" | "below";
  className?: string;
  description?: ReactNode;
  testId?: string;
  title: string;
};

export function PageHeader({
  actionItems,
  actions,
  actionsLabel = "页面快捷入口",
  aside,
  asidePlacement = "side",
  className,
  description,
  testId,
  title,
}: PageHeaderProps) {
  const actionContent = actions ?? renderActionItems(actionItems);

  return (
    <header
      className={cn(
        "flex min-w-0 flex-col gap-3 border-b border-border/70 pb-4 sm:pb-5",
        aside && asidePlacement === "side" && "xl:flex-row xl:items-start xl:justify-between",
        className,
      )}
      data-testid={testId}
    >
      <div className="flex min-w-0 flex-1 flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="grid min-w-0 max-w-full gap-1">
          <h1 className="break-words text-2xl font-semibold leading-tight tracking-tight sm:text-[1.75rem]">
            {title}
          </h1>
          {description ? (
            <div className="max-w-prose break-words text-sm leading-relaxed text-muted-foreground">
              {description}
            </div>
          ) : null}
        </div>
        {actionContent ? (
          <div aria-label={actionsLabel} className="flex min-w-0 max-w-full flex-wrap items-center gap-2" role="group">
            {actionContent}
          </div>
        ) : null}
      </div>
      {aside ? (
        <div className={cn(
          "min-w-0 border-t border-border/70 pt-3 text-sm text-muted-foreground",
          asidePlacement === "side" && "xl:max-w-xs xl:border-l xl:border-t-0 xl:pl-4 xl:pt-0",
        )}>
          {aside}
        </div>
      ) : null}
    </header>
  );
}

function renderActionItems(actionItems: PageHeaderActionItem[] | undefined) {
  if (!actionItems || actionItems.length === 0) {
    return null;
  }

  return actionItems.map((item, index) => (
    <Button
      asChild
      key={`${item.href}-${item.label}`}
      size="sm"
      variant={item.variant ?? (index === 0 ? "default" : "outline")}
    >
      <Link href={item.href}>{item.label}</Link>
    </Button>
  ));
}
