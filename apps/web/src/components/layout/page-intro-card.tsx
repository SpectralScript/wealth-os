import type { ReactNode } from "react";
import Link from "next/link";

import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Button, type ButtonProps } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export type PageIntroActionItem = {
  href: string;
  label: string;
  variant?: ButtonProps["variant"];
};

type PageIntroCardProps = {
  actionItems?: PageIntroActionItem[];
  actions?: ReactNode;
  actionsLabel?: string;
  aside?: ReactNode;
  asidePlacement?: "side" | "below";
  className?: string;
  description?: string;
  testId?: string;
  title: string;
};

export function PageIntroCard({
  actionItems,
  actions,
  actionsLabel = "页面快捷入口",
  aside,
  asidePlacement = "side",
  className,
  description,
  testId,
  title,
}: PageIntroCardProps) {
  const actionContent = actions ?? renderActionItems(actionItems);

  return (
    <Card
      className={cn(
        "overflow-hidden border-border/80 border-l-2 border-l-primary/60 bg-card/85 shadow-sm",
        className,
      )}
      data-testid={testId}
    >
      <CardHeader
        className={cn(
          "flex flex-col gap-3 px-5 py-4 sm:px-6 sm:py-5",
          asidePlacement === "side" && "lg:flex-row lg:items-center lg:justify-between",
        )}
      >
        <div className="flex min-w-0 flex-1 flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-start sm:justify-between">
          <div className="min-w-0 flex-1 sm:basis-60">
            <CardTitle asChild className="break-words text-xl font-semibold tracking-tight sm:text-2xl">
              <h1>{title}</h1>
            </CardTitle>
            {description ? (
              <CardDescription className="mt-1 max-w-2xl break-words leading-6">
                {description}
              </CardDescription>
            ) : null}
          </div>
          {actionContent ? (
            <div
              aria-label={actionsLabel}
              className="flex max-w-full flex-wrap gap-2"
              role="group"
            >
              {actionContent}
            </div>
          ) : null}
        </div>
        {aside ? (
          <div
            className={cn(
              "shrink-0 border-t border-border/70 pt-3 text-sm text-muted-foreground",
              asidePlacement === "side" && "lg:border-l lg:border-t-0 lg:pl-5 lg:pt-0 lg:text-right",
            )}
          >
            {aside}
          </div>
        ) : null}
      </CardHeader>
    </Card>
  );
}

function renderActionItems(actionItems: PageIntroActionItem[] | undefined) {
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
