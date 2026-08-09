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
      <header className="sticky top-0 z-10 border-b border-border bg-background/86 backdrop-blur">
        <PageContainer className="flex h-14 items-center justify-between gap-4">
          <Link className="flex min-w-0 items-center gap-3" href="/">
            <BrandMark className="size-9" />
            <span className="flex min-w-0 flex-col gap-0.5">
              <span className="truncate text-sm font-semibold leading-none text-foreground">WealthOS</span>
              <span className="truncate text-xs text-muted-foreground">WealthAtlas 数字平台</span>
            </span>
          </Link>
          <nav className="flex shrink-0 items-center gap-2" aria-label="公开页面入口">
            <Button asChild className="hidden sm:inline-flex" size="sm" variant="ghost">
              <Link href="/">首页</Link>
            </Button>
            <Button asChild size="sm" variant="ghost">
              <Link href="/login">登录</Link>
            </Button>
            <Button asChild size="sm" variant="outline">
              <Link href="/register">创建账号</Link>
            </Button>
          </nav>
        </PageContainer>
      </header>
      <PageContainer className="py-6 sm:py-8">{children}</PageContainer>
    </div>
  );
}
