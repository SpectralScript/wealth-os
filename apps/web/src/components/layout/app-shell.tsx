type AppShellProps = {
  children: React.ReactNode;
};

const navItems = ["Dashboard", "Watchlist", "Strategies", "Risk", "Reviews"];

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
              <p className="text-xs text-muted-foreground">Personal Trading System</p>
            </div>
          </div>
          <nav className="hidden items-center gap-1 md:flex" aria-label="Primary navigation">
            {navItems.map((item) => (
              <span
                className="rounded-md px-3 py-2 text-sm font-medium text-muted-foreground"
                key={item}
              >
                {item}
              </span>
            ))}
          </nav>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-5 py-8 sm:px-6 lg:px-8">{children}</main>
    </div>
  );
}
