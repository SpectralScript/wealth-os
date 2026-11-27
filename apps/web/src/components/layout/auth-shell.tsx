import Link from "next/link";

import { BrandMark } from "@/components/layout/brand-mark";
import { Button } from "@/components/ui/button";

type AuthShellProps = {
  children: React.ReactNode;
  title: string;
  alternateHref: string;
  alternateLabel: string;
};

export function AuthShell({
  children,
  title,
  alternateHref,
  alternateLabel,
}: AuthShellProps) {
  return (
    <main className="flex min-h-screen items-center justify-center px-5 py-10">
      <div className="w-full max-w-md">
        <div className="mb-6 flex items-center justify-between gap-4">
          <Link className="flex items-center gap-3" href="/">
            <BrandMark className="size-9" />
            <span className="text-sm font-semibold text-foreground">WealthOS</span>
          </Link>
          <Button asChild size="sm" variant="ghost">
            <Link href={alternateHref}>{alternateLabel}</Link>
          </Button>
        </div>
        <h1 className="mb-6 text-3xl font-semibold text-foreground">{title}</h1>
        {children}
      </div>
    </main>
  );
}
