"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { useSession } from "@/features/auth/session-context";

const navItems = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/watchlist", label: "Watchlist" },
  { href: "/strategies", label: "Strategies" },
  { href: "/risk", label: "Risk" },
  { href: "/reviews", label: "Reviews" },
  { href: "/settings/sessions", label: "Sessions" },
];

type MainShellProps = {
  children: React.ReactNode;
};

export function MainShell({ children }: MainShellProps) {
  const router = useRouter();
  const { signOut, user } = useSession();
  const [isSigningOut, setIsSigningOut] = useState(false);

  async function handleLogout() {
    setIsSigningOut(true);
    await signOut();
    router.replace("/login");
  }

  return (
    <div className="min-h-screen">
      <header className="border-b border-border bg-white/86 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-col gap-4 px-5 py-4 sm:px-6 lg:px-8 md:flex-row md:items-center md:justify-between">
          <Link className="flex items-center gap-3" href="/dashboard">
            <span className="flex size-9 items-center justify-center rounded-lg bg-primary text-sm font-semibold text-white">
              WQ
            </span>
            <span>
              <span className="block text-sm font-semibold text-foreground">WealthQuant</span>
              <span className="block text-xs text-muted-foreground">Authenticated workspace</span>
            </span>
          </Link>
          <nav className="flex flex-wrap items-center gap-1" aria-label="Main navigation">
            {navItems.map((item) => (
              <Link
                className="rounded-md px-3 py-2 text-sm font-medium text-muted-foreground hover:bg-muted hover:text-foreground"
                href={item.href}
                key={item.href}
              >
                {item.label}
              </Link>
            ))}
          </nav>
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-sm text-muted-foreground">{user?.display_name ?? user?.email}</span>
            <Button disabled={isSigningOut} onClick={handleLogout} type="button" variant="outline">
              {isSigningOut ? "Signing out..." : "Sign out"}
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-5 py-8 sm:px-6 lg:px-8">{children}</main>
    </div>
  );
}
