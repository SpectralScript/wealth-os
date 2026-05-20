import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";

type AppShellProps = {
  children: React.ReactNode;
};

export function AppShell({ children }: AppShellProps) {
  return (
    <div className="min-h-screen">
      <header className="border-b border-border/80 bg-background/86 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-5 py-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <Badge className="size-9 rounded-lg p-0 text-sm">WQ</Badge>
            <div>
              <p className="text-sm font-semibold text-foreground">WealthQuant</p>
              <p className="text-xs text-muted-foreground">个人投资工作台</p>
            </div>
          </div>
          <nav className="flex items-center gap-2" aria-label="账户入口">
            <Button asChild variant="ghost">
              <Link href="/login">登录系统</Link>
            </Button>
            <Button asChild variant="outline">
              <Link href="/register">创建账号</Link>
            </Button>
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-5 py-8 sm:px-6 lg:px-8">{children}</main>
    </div>
  );
}
