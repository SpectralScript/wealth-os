import type { ReactNode } from "react";

import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";

type PageIntroCardProps = {
  aside?: ReactNode;
  asidePlacement?: "side" | "below";
  className?: string;
  description: string;
  testId?: string;
  title: string;
};

export function PageIntroCard({
  aside,
  asidePlacement = "side",
  className,
  description,
  testId,
  title,
}: PageIntroCardProps) {
  return (
    <Card
      className={cn("border-border/70 bg-muted/25 shadow-none", className)}
      data-testid={testId}
    >
      <CardHeader
        className={cn(
          "flex flex-col gap-3 px-5 py-4 sm:px-6",
          asidePlacement === "side" && "lg:flex-row lg:items-center lg:justify-between",
        )}
      >
        <div className="min-w-0">
          <CardTitle className="text-xl font-semibold tracking-tight sm:text-2xl">
            {title}
          </CardTitle>
          <CardDescription className="mt-1 max-w-3xl leading-6">
            {description}
          </CardDescription>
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
