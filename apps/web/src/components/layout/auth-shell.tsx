import Link from "next/link";

import { BrandMark } from "@/components/layout/brand-mark";
import { PageHeader } from "@/components/layout/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";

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
    <main className="grid min-h-svh place-items-center bg-gradient-to-br from-background via-background to-primary/[0.10] px-4 py-10">
      <Card className="w-full max-w-[27rem] overflow-hidden shadow-panel">
        <CardHeader className="gap-6 px-5 pt-0 sm:px-7">
          <div className="-mx-5 flex min-w-0 items-center justify-between gap-3 bg-sidebar px-5 py-4 text-sidebar-foreground sm:-mx-7 sm:px-7">
            <Link className="flex min-w-0 items-center gap-2.5" href="/">
              <BrandMark className="size-9 shrink-0" />
              <span className="text-xl font-semibold tracking-tight">WealthOS</span>
            </Link>
            <Button asChild size="sm" variant="ghost" className="text-sidebar-primary hover:bg-sidebar-accent hover:text-sidebar-accent-foreground">
              <Link href={alternateHref}>{alternateLabel}</Link>
            </Button>
          </div>
          <PageHeader title={title} />
        </CardHeader>
        <CardContent className="px-5 pb-6 sm:px-7 sm:pb-8">{children}</CardContent>
      </Card>
    </main>
  );
}
