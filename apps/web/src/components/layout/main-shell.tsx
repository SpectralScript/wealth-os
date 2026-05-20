"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import {
  BarChart3,
  ClipboardCheck,
  Database,
  Home,
  LogOut,
  RefreshCw,
  Search,
  Settings,
  UserCircle,
  Wallet,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarRail,
  SidebarSeparator,
  SidebarTrigger,
} from "@/components/ui/sidebar";
import { useSession } from "@/features/auth/session-context";

const primaryNavItems = [
  { href: "/dashboard", label: "首页", icon: Home, paths: ["/dashboard"] },
  {
    href: "/research",
    label: "研究",
    icon: Search,
    paths: ["/research", "/markets", "/instruments", "/watchlists", "/news", "/strategies", "/backtests"],
  },
  { href: "/trading", label: "交易", icon: Wallet, paths: ["/trading", "/portfolio", "/orders", "/risk"] },
  { href: "/reviews", label: "复盘", icon: ClipboardCheck, paths: ["/reviews", "/performance"] },
  { href: "/data", label: "数据", icon: Database, paths: ["/data", "/market-data"] },
  { href: "/settings", label: "设置", icon: Settings, paths: ["/settings", "/brokers", "/system"] },
];

const managementNavItems = [
  { href: "/research?tab=market-rules", label: "市场规则", icon: BarChart3 },
  { href: "/data?tab=quality", label: "质量监控", icon: Database },
  { href: "/settings?tab=account-security", label: "会话安全", icon: UserCircle },
];

const workflowContext = {
  dashboard: {
    title: "首页",
    defaultDetail: "今日投资工作台",
    tabs: {},
  },
  research: {
    title: "研究中心",
    defaultDetail: "研究概览",
    tabs: {
      overview: "研究概览",
      "market-rules": "市场规则",
      "instrument-pool": "标的管理",
      "event-radar": "事件监测",
      "signal-desk": "信号管理",
      "strategy-validation": "策略验证",
    },
  },
  trading: {
    title: "交易中心",
    defaultDetail: "交易概览",
    tabs: {
      overview: "交易概览",
      positions: "账户与持仓",
      portfolio: "账户与持仓",
      plans: "交易计划",
      orders: "交易计划",
      execution: "订单执行",
      records: "成交记录",
      risk: "风控与安全",
    },
  },
  reviews: {
    title: "复盘中心",
    defaultDetail: "复盘总览",
    tabs: {
      overview: "复盘总览",
      journal: "每日复盘",
      trades: "交易归因",
      performance: "绩效分析",
    },
  },
  data: {
    title: "数据中心",
    defaultDetail: "数据项目",
    tabs: {
      overview: "数据项目",
      sources: "数据源管理",
      sync: "数据同步",
      quality: "质量监控",
    },
  },
  settings: {
    title: "设置中心",
    defaultDetail: "设置概览",
    tabs: {
      overview: "设置概览",
      "account-security": "账户安全",
      identity: "账户安全",
      sessions: "账户安全",
      "trading-access": "交易接入",
      accounts: "交易接入",
      brokers: "交易接入",
      system: "系统运行",
    },
  },
} as const;

type MainShellProps = {
  children: React.ReactNode;
};

function isNavItemActive(pathname: string, paths: string[]) {
  return paths.some((path) => pathname === path || pathname.startsWith(`${path}/`));
}

function getMainContext(pathname: string) {
  if (pathname === "/dashboard" || pathname === "/") {
    return workflowContext.dashboard;
  }
  if (pathname.startsWith("/research") || pathname.startsWith("/markets") || pathname.startsWith("/instruments") || pathname.startsWith("/watchlists") || pathname.startsWith("/news") || pathname.startsWith("/strategies") || pathname.startsWith("/backtests")) {
    return workflowContext.research;
  }
  if (pathname.startsWith("/trading") || pathname.startsWith("/portfolio") || pathname.startsWith("/orders") || pathname.startsWith("/risk")) {
    return workflowContext.trading;
  }
  if (pathname.startsWith("/reviews") || pathname.startsWith("/performance")) {
    return workflowContext.reviews;
  }
  if (pathname.startsWith("/data") || pathname.startsWith("/market-data")) {
    return workflowContext.data;
  }
  if (pathname.startsWith("/settings") || pathname.startsWith("/brokers") || pathname.startsWith("/system")) {
    return workflowContext.settings;
  }

  return workflowContext.dashboard;
}

function getContextDetail(context: ReturnType<typeof getMainContext>, tab: string | null) {
  if (!tab) {
    return context.defaultDetail;
  }

  return context.tabs[tab as keyof typeof context.tabs] ?? context.defaultDetail;
}

export function MainShell({ children }: MainShellProps) {
  const pathname = usePathname();
  const router = useRouter();
  const searchParams = useSearchParams();
  const { signOut, user } = useSession();
  const [isSigningOut, setIsSigningOut] = useState(false);
  const activeTab = searchParams.get("tab");
  const context = getMainContext(pathname);
  const contextDetail = getContextDetail(context, activeTab);

  async function handleLogout() {
    setIsSigningOut(true);
    await signOut();
    router.replace("/login");
  }

  return (
    <SidebarProvider>
      <Sidebar aria-label="主侧边栏" collapsible="icon">
        <SidebarHeader>
          <SidebarMenu>
            <SidebarMenuItem>
              <SidebarMenuButton asChild size="lg" tooltip="WealthQuant">
                <Link href="/dashboard">
                  <Badge className="size-8 shrink-0 rounded-lg p-0 text-sm">WQ</Badge>
                  <span className="flex flex-col gap-0.5">
                    <span className="font-semibold leading-none">WealthQuant</span>
                    <span className="text-xs text-sidebar-foreground/70">个人投资工作台</span>
                  </span>
                </Link>
              </SidebarMenuButton>
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarHeader>

        <SidebarContent>
          <SidebarGroup>
            <SidebarGroupLabel>工作流</SidebarGroupLabel>
            <SidebarGroupContent aria-label="一级导航">
              <SidebarMenu>
                {primaryNavItems.map((item) => {
                  const isActive = isNavItemActive(pathname, item.paths);
                  const Icon = item.icon;

                  return (
                    <SidebarMenuItem key={item.href}>
                      <SidebarMenuButton asChild isActive={isActive} tooltip={item.label}>
                        <Link aria-current={isActive ? "page" : undefined} href={item.href}>
                          <Icon />
                          <span>{item.label}</span>
                        </Link>
                      </SidebarMenuButton>
                    </SidebarMenuItem>
                  );
                })}
              </SidebarMenu>
            </SidebarGroupContent>
          </SidebarGroup>

          <SidebarGroup>
            <SidebarGroupLabel>常用入口</SidebarGroupLabel>
            <SidebarGroupContent>
              <SidebarMenu>
                {managementNavItems.map((item) => {
                  const Icon = item.icon;

                  return (
                    <SidebarMenuItem key={item.href}>
                      <SidebarMenuButton asChild tooltip={item.label}>
                        <Link href={item.href}>
                          <Icon />
                          <span>{item.label}</span>
                        </Link>
                      </SidebarMenuButton>
                    </SidebarMenuItem>
                  );
                })}
              </SidebarMenu>
            </SidebarGroupContent>
          </SidebarGroup>
        </SidebarContent>

        <SidebarSeparator />

        <SidebarFooter>
          <SidebarMenu>
            <SidebarMenuItem>
              <SidebarMenuButton asChild tooltip={user?.display_name ?? user?.email ?? "当前用户"}>
                <Link href="/settings?tab=account-security">
                  <UserCircle />
                  <span>{user?.display_name ?? user?.email}</span>
                </Link>
              </SidebarMenuButton>
            </SidebarMenuItem>
            <SidebarMenuItem>
              <SidebarMenuButton
                disabled={isSigningOut}
                onClick={handleLogout}
                tooltip="退出登录"
              >
                <LogOut />
                <span>{isSigningOut ? "正在退出..." : "退出登录"}</span>
              </SidebarMenuButton>
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarFooter>
        <SidebarRail />
      </Sidebar>

      <SidebarInset>
        <header
          aria-label="上下文操作栏"
          className="sticky top-0 z-10 border-b border-border bg-background/86 backdrop-blur"
        >
          <div className="flex h-14 items-center gap-3 px-5 sm:px-6 lg:px-8">
            <SidebarTrigger aria-label="切换侧边栏" />
            <div className="flex min-w-0 flex-1 items-center gap-3">
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-foreground">{context.title}</p>
                <p className="truncate text-xs text-muted-foreground">{contextDetail}</p>
              </div>
              <Badge className="hidden shrink-0 sm:inline-flex" variant="secondary">
                当前工作区
              </Badge>
            </div>
            <Button
              className="ml-auto"
              onClick={() => router.refresh()}
              size="sm"
              type="button"
              variant="outline"
            >
              <RefreshCw data-icon="inline-start" />
              刷新当前页面
            </Button>
          </div>
        </header>
        <div className="mx-auto w-full max-w-7xl px-5 py-8 sm:px-6 lg:px-8">{children}</div>
      </SidebarInset>
    </SidebarProvider>
  );
}
