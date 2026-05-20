import Image from "next/image";

import { cn } from "@/lib/utils";

type BrandMarkProps = {
  className?: string;
};

export function BrandMark({ className }: BrandMarkProps) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "inline-flex shrink-0 items-center justify-center overflow-hidden rounded-lg bg-primary shadow-sm ring-1 ring-border/60",
        className,
      )}
    >
      <Image alt="" className="size-full" height={128} src="/brand-mark.svg" width={128} />
    </span>
  );
}
