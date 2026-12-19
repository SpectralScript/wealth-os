import Link from "next/link";
import type { ComponentPropsWithoutRef } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function ActionLink({ className, ...props }: ComponentPropsWithoutRef<typeof Link>) {
  return (
    <Button
      asChild
      variant="outline"
      size="sm"
      className={cn(
        "h-auto min-h-9 w-fit max-w-full whitespace-normal break-words py-2 text-center text-foreground",
        className,
      )}
    >
      <Link {...props} />
    </Button>
  );
}
