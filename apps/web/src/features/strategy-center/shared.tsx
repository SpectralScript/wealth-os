import type { ComponentProps } from "react";
import { ActionLink } from "@/components/layout/action-link";
import { cn } from "@/lib/utils";

export function Go({ className, ...props }: ComponentProps<typeof ActionLink>) {
  return <ActionLink {...props} className={cn("min-h-10 px-4", className)} />;
}
