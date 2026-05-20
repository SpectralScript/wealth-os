import Link from "next/link";

import { BrandMark } from "@/components/layout/brand-mark";
import { Button } from "@/components/ui/button";

type AppShellProps = {
  children: React.ReactNode;
};

export function AppShell({ children }: AppShellProps) {
  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-10 border-b border-border bg-background/86 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-7xl items-center justify-between gap-4 px-5 sm:px-6 lg:px-8">
          <Link className="flex min-w-0 items-center gap-3" href="/">
            <BrandMark className="size-9" />
            <span className="flex min-w-0 flex-col gap-0.5">
              <span className="truncate text-sm font-semibold leading-none text-foreground">WealthQuant</span>
              <span className="truncate text-xs text-muted-foreground">个人投资系统</span>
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
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-5 py-8 sm:px-6 lg:px-8">{children}</main>
    </div>
  );
}
