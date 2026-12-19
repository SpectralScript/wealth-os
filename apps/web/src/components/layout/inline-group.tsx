import type { ComponentPropsWithoutRef } from "react";

import { cn } from "@/lib/utils";

type InlineGroupProps = ComponentPropsWithoutRef<"div"> & {
  align?: "center" | "stretch" | "start" | "end" | "baseline";
  spacing?: "compact" | "default";
  justify?: "between" | "end";
};

const alignment = {
  center: "items-center",
  start: "items-start",
  end: "items-end",
  baseline: "items-baseline",
  stretch: "items-stretch",
};

export function InlineGroup({ align = "center", justify, spacing = "compact", className, ...props }: InlineGroupProps) {
  return (
    <div
      data-slot="inline-group"
      data-spacing={spacing}
      className={cn(
        "flex min-w-0 flex-wrap",
        spacing === "compact" ? "gap-2" : "gap-3",
        alignment[align],
        justify === "between" && "justify-between",
        justify === "end" && "justify-end",
        className,
      )}
      {...props}
    />
  );
}
