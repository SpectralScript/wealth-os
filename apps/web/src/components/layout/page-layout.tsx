import { Slot } from "@radix-ui/react-slot";
import type { ComponentPropsWithoutRef, ReactNode } from "react";

import { Card } from "@/components/ui/card";
import { cn } from "@/lib/utils";

type LayoutProps = {
  children: ReactNode;
  className?: string;
};

export function PageContainer({ children, className, width = "default" }: LayoutProps & {
  width?: "default" | "full";
}) {
  return (
    <div
      data-slot="page-container"
      className={cn(
        "mx-auto w-full min-w-0",
        width === "full" ? "max-w-none [--workspace-gutter:1rem]" : "max-w-[88rem]",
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

type GroupProps = ComponentPropsWithoutRef<"section">;

export function WorkspaceGroup({ children, className, ...props }: GroupProps) {
  return (
    <Card asChild className={className}>
      <section data-workspace-group="stack" {...props}>{children}</section>
    </Card>
  );
}

type CardGridProps = GroupProps & {
  align?: "start" | "stretch";
  layout?: "pair" | "triple" | "directory" | "metrics" | "fields" | "aside" | "summary" | "breadth";
  embedded?: boolean;
};

export function CardGrid({ children, className, align = "stretch", layout, embedded, ...props }: CardGridProps) {
  const grid = (
    <section data-workspace-group="grid" {...props}>
      <div
        data-slot="workspace-grid"
        data-grid-layout={layout}
        className={cn(
          "grid min-w-0 [&>*]:min-w-0",
          align === "stretch" ? "items-stretch [&>*]:h-full" : "items-start",
          className,
        )}
      >
        {children}
      </div>
    </section>
  );
  return embedded ? grid : <Card asChild>{grid}</Card>;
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
