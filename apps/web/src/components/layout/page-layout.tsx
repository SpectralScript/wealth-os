import { Slot } from "@radix-ui/react-slot";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

type LayoutProps = {
  children: ReactNode;
  className?: string;
};

export function PageContainer({ children, className }: LayoutProps) {
  return (
    <div
      data-slot="page-container"
      className={cn(
        "mx-auto w-full min-w-0 max-w-[88rem]",
        className,
      )}
    >
      {children}
    </div>
  );
}

export function PageStack({ children, className }: LayoutProps) {
  return (
    <section data-slot="page-stack" className={cn("flex min-w-0 flex-col", className)}>
      {children}
    </section>
  );
}

export function CardGrid({ children, className, align = "stretch" }: LayoutProps & { align?: "start" | "stretch" }) {
  return (
    <div
      data-slot="workspace-grid"
      className={cn(
        "grid min-w-0 [&>*]:min-w-0",
        align === "stretch" ? "items-stretch [&>*]:h-full" : "items-start",
        className,
      )}
    >
      {children}
    </div>
  );
}

const splitColumns = {
  left: "xl:grid-cols-[minmax(16rem,1fr)_minmax(0,2.5fr)]",
  right: "xl:grid-cols-[minmax(0,2.5fr)_minmax(16rem,1fr)]",
  balanced: "lg:grid-cols-2",
  chart: "2xl:grid-cols-[minmax(0,2.25fr)_minmax(16rem,1fr)]",
  catalog: "md:grid-cols-[minmax(10rem,0.7fr)_minmax(0,1fr)] xl:grid-cols-[minmax(11rem,0.65fr)_minmax(13rem,0.8fr)_minmax(0,2fr)]",
} as const;

export function WorkspaceSplit({ asChild, children, className, sidebar = "right", columns = sidebar }: LayoutProps & {
  asChild?: boolean;
  sidebar?: "left" | "right";
  columns?: keyof typeof splitColumns | "single";
}) {
  const Component = asChild ? Slot : "div";
  return <Component data-workspace-split="" className={cn(
    "grid min-w-0 items-start [&>*]:min-w-0",
    columns !== "single" && splitColumns[columns],
    className,
  )}>{children}</Component>;
}
