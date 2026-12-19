import type { ComponentPropsWithoutRef } from "react";

import { cn } from "@/lib/utils";

const gaps = { tight: "gap-2", compact: "gap-3", default: "gap-4", roomy: "gap-5" };
const layouts = {
  stack: "flex flex-col",
  grid: "grid",
  pair: "grid sm:grid-cols-2",
  summary: "grid md:grid-cols-2 xl:grid-cols-4",
};

export type ContentLayoutProps = {
  layout?: keyof typeof layouts;
  spacing?: keyof typeof gaps;
};

export function contentLayoutClasses(layout: keyof typeof layouts, spacing: keyof typeof gaps = "default") {
  return cn("min-w-0", layouts[layout], gaps[spacing], layout !== "stack" && "[&>*]:min-w-0");
}

export function ContentLayout({ layout = "stack", spacing = "default", className, ...props }:
  ComponentPropsWithoutRef<"div"> & ContentLayoutProps) {
  return <div data-slot="content-layout" data-spacing={spacing}
    className={cn(contentLayoutClasses(layout, spacing), className)} {...props} />;
}
