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
      <Card className="w-full max-w-[27rem] shadow-panel">
        <CardHeader className="gap-5 px-5 pt-5 sm:px-7 sm:pt-7">
          <div className="flex min-w-0 items-center justify-between gap-3">
            <Link className="flex min-w-0 items-center gap-2.5" href="/">
              <BrandMark className="size-9 shrink-0" />
              <span className="text-sm font-semibold tracking-tight text-foreground">WealthOS</span>
            </Link>
            <Button asChild size="sm" variant="ghost">
              <Link href={alternateHref}>{alternateLabel}</Link>
            </Button>
          </div>
          <PageHeader title={title} surface="plain" />
        </CardHeader>
        <CardContent className="px-5 pb-6 sm:px-7 sm:pb-8">{children}</CardContent>
      </Card>
    </main>
  );
}
