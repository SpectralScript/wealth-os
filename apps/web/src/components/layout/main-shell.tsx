"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { useSession } from "@/features/auth/session-context";

const primaryNavItems = [
  { href: "/dashboard", label: "首页" },
  { href: "/markets", label: "市场" },
  { href: "/watchlists", label: "自选股" },
  { href: "/strategies", label: "策略" },
  { href: "/portfolio", label: "组合" },
  { href: "/orders", label: "订单" },
  { href: "/risk", label: "风险" },
];

const secondaryNavGroups = [
  {
    label: "研究",
    items: [
      { href: "/news", label: "新闻" },
      { href: "/backtests", label: "回测" },
      { href: "/reviews", label: "复盘" },
      { href: "/performance", label: "归因" },
    ],
  },
  {
    label: "数据",
    items: [
      { href: "/instruments", label: "证券库" },
      { href: "/data", label: "数据同步" },
      { href: "/market-data", label: "行情维护" },
    ],
  },
  {
    label: "管理",
    items: [
      { href: "/brokers", label: "账户" },
      { href: "/system", label: "系统" },
      { href: "/settings/sessions", label: "会话" },
    ],
  },
];

type MainShellProps = {
  children: React.ReactNode;
};

export function MainShell({ children }: MainShellProps) {
  const router = useRouter();
  const { signOut, user } = useSession();
  const [isSigningOut, setIsSigningOut] = useState(false);
  const [openSecondaryGroup, setOpenSecondaryGroup] = useState<string | null>(null);
  const secondaryNavRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    function handleOutsidePointerDown(event: MouseEvent) {
      if (!secondaryNavRef.current || !(event.target instanceof Node)) {
        return;
      }
      if (!secondaryNavRef.current.contains(event.target)) {
        setOpenSecondaryGroup(null);
      }
    }

    document.addEventListener("mousedown", handleOutsidePointerDown);
    return () => {
      document.removeEventListener("mousedown", handleOutsidePointerDown);
    };
  }, []);

  async function handleLogout() {
    setIsSigningOut(true);
    await signOut();
    router.replace("/login");
  }

  return (
    <div className="min-h-screen">
      <header className="border-b border-border bg-white/86 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-col gap-4 px-5 py-4 sm:px-6 lg:px-8 xl:flex-row xl:items-center xl:justify-between">
          <Link className="flex items-center gap-3" href="/dashboard">
            <span className="flex size-9 items-center justify-center rounded-lg bg-primary text-sm font-semibold text-white">
              WQ
            </span>
            <span>
              <span className="block text-sm font-semibold text-foreground">WealthQuant</span>
              <span className="block text-xs text-muted-foreground">个人投资工作台</span>
            </span>
          </Link>
          <nav className="flex flex-wrap items-center gap-2" aria-label="主导航">
            <div aria-label="一级导航" className="flex flex-wrap items-center gap-1">
              {primaryNavItems.map((item) => (
                <Link
                  className="rounded-md px-3 py-2 text-sm font-medium text-muted-foreground hover:bg-muted hover:text-foreground"
                  href={item.href}
                  key={item.href}
                >
                  {item.label}
                </Link>
              ))}
            </div>
            <div aria-label="二级导航" className="flex flex-wrap items-center gap-1" ref={secondaryNavRef}>
              {secondaryNavGroups.map((group) => (
                <details className="group relative" key={group.label} open={openSecondaryGroup === group.label}>
                  <summary
                    className="flex cursor-pointer list-none items-center gap-1 rounded-md px-3 py-2 text-sm font-medium text-muted-foreground hover:bg-muted hover:text-foreground [&::-webkit-details-marker]:hidden"
                    onClick={(event) => {
                      event.preventDefault();
                      setOpenSecondaryGroup((current) => (current === group.label ? null : group.label));
                    }}
                  >
                    {group.label}
                    <span className="text-xs text-muted-foreground transition group-open:rotate-180" aria-hidden="true">
                      ▾
                    </span>
                  </summary>
                  <div className="z-20 mt-2 min-w-36 rounded-lg border border-border bg-white p-1 shadow-panel md:absolute md:left-0 md:top-full">
                    {group.items.map((item) => (
                      <Link
                        className="block rounded-md px-3 py-2 text-sm font-medium text-muted-foreground hover:bg-muted hover:text-foreground"
                        href={item.href}
                        key={item.href}
                        onClick={() => setOpenSecondaryGroup(null)}
                      >
                        {item.label}
                      </Link>
                    ))}
                  </div>
                </details>
              ))}
            </div>
          </nav>
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-sm text-muted-foreground">{user?.display_name ?? user?.email}</span>
            <Button disabled={isSigningOut} onClick={handleLogout} type="button" variant="outline">
              {isSigningOut ? "正在退出..." : "退出登录"}
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-5 py-8 sm:px-6 lg:px-8">{children}</main>
    </div>
  );
}
