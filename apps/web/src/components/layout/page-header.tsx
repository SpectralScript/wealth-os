import type { ReactNode } from "react";
import Link from "next/link";

import { Button, type ButtonProps } from "@/components/ui/button";
import { InlineGroup } from "@/components/layout/inline-group";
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
        "grid min-w-0 items-center gap-4",
        aside && asidePlacement === "side" && "xl:grid-cols-[minmax(0,1fr)_minmax(12rem,16rem)]",
        className,
      )}
      data-slot="page-header"
      data-testid={testId}
    >
      <div className="flex min-h-9 min-w-0 flex-wrap items-center justify-between gap-x-5 gap-y-3">
        <div className="grid min-w-0 max-w-full gap-1.5 sm:flex-[1_1_20rem]">
          <h1 className="break-words text-2xl font-bold leading-tight tracking-tight sm:text-[1.75rem] xl:text-[1.875rem]">
            {title}
          </h1>
          {description ? (
            <div className="max-w-prose break-words text-sm leading-relaxed text-muted-foreground">
              {description}
            </div>
          ) : null}
        </div>
        {actionContent ? (
          <InlineGroup aria-label={actionsLabel} className="max-w-full" role="group">
            {actionContent}
          </InlineGroup>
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
      className="h-auto min-h-9 whitespace-normal break-words text-center"
      key={`${item.href}-${item.label}`}
      size="sm"
      variant={item.variant ?? (index === 0 ? "default" : "outline")}
    >
      <Link href={item.href}>{item.label}</Link>
    </Button>
  ));
}
