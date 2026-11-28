import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

type PageContainerProps = {
  children: ReactNode;
  className?: string;
};

type PageStackProps = {
  children: ReactNode;
  className?: string;
};

type CardGridProps = {
  children: ReactNode;
  className?: string;
};

export function PageContainer({ children, className }: PageContainerProps) {
  return (
    <div
      className={cn(
        "mx-auto w-full min-w-0 max-w-[88rem] px-4 sm:px-6 2xl:px-8",
        className,
      )}
    >
      {children}
    </div>
  );
}

export function PageStack({ children, className }: PageStackProps) {
  return (
    <section className={cn("flex min-w-0 flex-col gap-5", className)}>
      {children}
    </section>
  );
}

export function CardGrid({ children, className }: CardGridProps) {
  return (
    <div
      className={cn(
        "grid min-w-0 items-stretch gap-4 [&>*]:min-w-0 [&>*]:h-full",
        className,
      )}
    >
      {children}
    </div>
  );
}
