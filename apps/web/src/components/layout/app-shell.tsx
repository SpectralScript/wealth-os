import Link from "next/link";

import { BrandMark } from "@/components/layout/brand-mark";
import { PageContainer } from "@/components/layout/page-layout";
import { Button } from "@/components/ui/button";

type AppShellProps = {
  children: React.ReactNode;
};

export function AppShell({ children }: AppShellProps) {
  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-10 border-b border-border bg-background/95 backdrop-blur">
        <PageContainer className="flex h-[var(--workspace-bar-height)] items-center justify-between gap-2">
          <Link className="flex min-w-0 items-center gap-1 sm:gap-2" href="/">
            <BrandMark className="size-9" />
            <span className="truncate font-semibold tracking-tight sm:text-xl">WealthOS</span>
          </Link>
          <nav className="flex shrink-0 items-center gap-2" aria-label="公开页面入口">
            <Button asChild size="sm" variant="ghost">
              <Link href="/login">登录系统</Link>
            </Button>
            <Button asChild size="sm" variant="outline">
              <Link href="/register">创建账号</Link>
            </Button>
          </nav>
        </PageContainer>
      </header>
      <main>
        <PageContainer className="py-5 sm:py-6">{children}</PageContainer>
      </main>
    </div>
  );
}
