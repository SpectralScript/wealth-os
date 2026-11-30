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
  surface?: "page" | "feature" | "plain";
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
  surface = "page",
}: PageHeaderProps) {
  const actionContent = actions ?? renderActionItems(actionItems);

  return (
    <header
      className={cn(
        "grid min-w-0 gap-4",
        surface === "page" && "border-b pb-4 sm:pb-5",
        surface === "feature" && "rounded-2xl border bg-gradient-to-br from-card via-card to-primary/[0.08] px-5 py-6 shadow-sm sm:px-7 sm:py-8",
        aside && asidePlacement === "side" && "xl:grid-cols-[minmax(0,1fr)_minmax(12rem,17rem)]",
        className,
      )}
      data-slot="page-header"
      data-testid={testId}
    >
      <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-6 gap-y-3">
        <div className="grid w-fit min-w-0 max-w-full gap-1.5">
          <h1 className={cn("text-balance break-words text-[1.625rem] font-semibold leading-tight tracking-tight sm:text-[1.875rem]",
            surface === "feature" && "text-3xl sm:text-[2.125rem]")}>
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
      className="h-auto min-h-9 whitespace-normal break-words text-center"
      key={`${item.href}-${item.label}`}
      size="sm"
      variant={item.variant ?? (index === 0 ? "default" : "outline")}
    >
      <Link href={item.href}>{item.label}</Link>
    </Button>
  ));
}
