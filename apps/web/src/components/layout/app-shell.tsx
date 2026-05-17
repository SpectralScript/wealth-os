import Link from "next/link";

type AppShellProps = {
  children: React.ReactNode;
};

const navItems = [
  { href: "/dashboard", label: "驾驶舱" },
  { href: "/data", label: "数据" },
  { href: "/watchlists", label: "自选股" },
  { href: "/strategies", label: "策略" },
  { href: "/risk", label: "风控" },
  { href: "/reviews", label: "复盘" },
];

export function AppShell({ children }: AppShellProps) {
  return (
    <div className="min-h-screen">
      <header className="border-b border-border/80 bg-white/82 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-5 py-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary text-sm font-semibold text-white">
              WQ
            </div>
            <div>
              <p className="text-sm font-semibold text-foreground">WealthQuant</p>
              <p className="text-xs text-muted-foreground">个人交易系统</p>
            </div>
          </div>
          <nav className="hidden items-center gap-1 md:flex" aria-label="主导航">
            {navItems.map((item) => (
              <Link
                className="rounded-md px-3 py-2 text-sm font-medium text-muted-foreground"
                href={item.href}
                key={item.href}
              >
                {item.label}
              </Link>
            ))}
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-5 py-8 sm:px-6 lg:px-8">{children}</main>
    </div>
  );
}
