import type { ComponentProps } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function ListDetailButton({ selected, className, ...props }: Omit<ComponentProps<typeof Button>, "variant"> & { selected: boolean }) {
  return <Button type="button" {...props} aria-pressed={selected} variant={selected ? "secondary" : "ghost"}
    className={cn("h-auto w-full min-w-0 justify-start whitespace-normal border border-transparent px-3 py-3 text-left", selected && "border-primary/20 bg-primary/[0.08] text-primary hover:bg-primary/10", className)} />;
}
