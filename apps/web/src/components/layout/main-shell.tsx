"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  ClipboardCheck,
  Database,
  ChevronDown,
  ChevronRight,
  Home,
  LogOut,
  PanelLeftClose,
  Search,
  Settings,
  UserCircle,
  Wallet,
} from "lucide-react";

import { BrandMark } from "@/components/layout/brand-mark";
import { Badge } from "@/components/ui/badge";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupAction,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuAction,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarMenuSub,
  SidebarMenuSubButton,
  SidebarMenuSubItem,
  SidebarProvider,
  SidebarRail,
  SidebarSeparator,
  SidebarTrigger,
  useSidebar,
} from "@/components/ui/sidebar";
import { useSession } from "@/features/auth/session-context";

type NavTabItem = {
  value: string;
  label: string;
  aliases?: readonly string[];
  href?: string;
};

type PrimaryNavItem = {
  key: string;
  href?: string;
  label: string;
  icon: typeof Home;
  paths: readonly string[];
  tabs: readonly NavTabItem[];
};

const primaryNavItems = [
  { key: "dashboard", href: "/dashboard", label: "今日总览", icon: Home, paths: ["/dashboard"], tabs: [] },
  {
    key: "research",
    href: "/research",
    label: "研究",
    icon: Search,
    paths: ["/research", "/markets", "/instruments", "/watchlists", "/news", "/strategies", "/backtests"],
    tabs: [
      { value: "overview", label: "研究概览" },
      { value: "market-rules", label: "市场规则" },
      { value: "instrument-pool", label: "标的管理" },
      { value: "event-radar", label: "事件监测" },
      { value: "signal-desk", label: "信号管理" },
      { value: "strategy-validation", label: "策略验证" },
    ],
  },
  {
    key: "trading",
    href: "/trading",
    label: "交易",
    icon: Wallet,
    paths: ["/trading", "/portfolio", "/orders", "/risk"],
    tabs: [
      { value: "overview", label: "交易概览" },
      { value: "positions", label: "账户与持仓", aliases: ["portfolio"] },
      { value: "plans", label: "交易计划", aliases: ["orders"] },
      { value: "execution", label: "订单执行" },
      { value: "records", label: "成交记录" },
      { value: "risk", label: "风控与安全" },
    ],
  },
  {
    key: "reviews",
    href: "/reviews",
    label: "复盘",
    icon: ClipboardCheck,
    paths: ["/reviews", "/performance"],
    tabs: [
      { value: "overview", label: "复盘总览" },
      { value: "journal", label: "每日复盘" },
      { value: "trades", label: "交易归因" },
      { value: "performance", label: "绩效分析" },
    ],
  },
  {
    key: "data",
    href: "/data",
    label: "数据",
    icon: Database,
    paths: ["/data", "/market-data"],
    tabs: [
      { value: "items", label: "数据项管理" },
      { value: "sources", label: "数据源管理" },
      { value: "runs", label: "同步与运行记录" },
    ],
  },
  {
    key: "settings",
    href: "/settings",
    label: "设置",
    icon: Settings,
    paths: ["/settings", "/brokers", "/system"],
    tabs: [
      { value: "overview", label: "设置概览" },
      { value: "account-security", label: "账户安全", aliases: ["identity", "sessions"] },
      { value: "trading-access", label: "交易接入", aliases: ["accounts", "brokers"] },
      { value: "system", label: "系统运行" },
    ],
  },
] as const satisfies readonly PrimaryNavItem[];

const centerContext = {
  home: {
    title: "首页",
    defaultDetail: "公开概览",
    tabs: {},
  },
  dashboard: {
    title: "今日总览",
    defaultDetail: "今日总览",
    tabs: {},
  },
  research: {
    title: "研究",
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
    title: "交易",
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
    title: "复盘",
    defaultDetail: "复盘总览",
    tabs: {
      overview: "复盘总览",
      journal: "每日复盘",
      trades: "交易归因",
      performance: "绩效分析",
    },
  },
  data: {
    title: "数据",
    defaultDetail: "数据项管理",
    tabs: {
      items: "数据项管理",
      sources: "数据源管理",
      runs: "同步与运行记录",
    },
  },
  settings: {
    title: "设置",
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

function isNavItemActive(pathname: string, paths: readonly string[]) {
  return paths.some((path) => pathname === path || pathname.startsWith(`${path}/`));
}

function getMainContext(pathname: string) {
  if (pathname === "/") {
    return centerContext.home;
  }
  if (pathname === "/dashboard") {
    return centerContext.dashboard;
  }
  if (pathname.startsWith("/research") || pathname.startsWith("/markets") || pathname.startsWith("/instruments") || pathname.startsWith("/watchlists") || pathname.startsWith("/news") || pathname.startsWith("/strategies") || pathname.startsWith("/backtests")) {
    return centerContext.research;
  }
  if (pathname.startsWith("/trading") || pathname.startsWith("/portfolio") || pathname.startsWith("/orders") || pathname.startsWith("/risk")) {
    return centerContext.trading;
  }
  if (pathname.startsWith("/reviews") || pathname.startsWith("/performance")) {
    return centerContext.reviews;
  }
  if (pathname.startsWith("/data") || pathname.startsWith("/market-data")) {
    return centerContext.data;
  }
  if (pathname.startsWith("/settings") || pathname.startsWith("/brokers") || pathname.startsWith("/system")) {
    return centerContext.settings;
  }

  return centerContext.dashboard;
}

function getContextDetail(context: ReturnType<typeof getMainContext>, tab: string | null) {
  if (!tab) {
    return context.defaultDetail;
  }

  return context.tabs[tab as keyof typeof context.tabs] ?? context.defaultDetail;
}

function getActiveTabValue(
  item: (typeof primaryNavItems)[number],
  pathname: string,
) {
  if (!item.tabs.length) {
    return null;
  }
  const tab = getActiveTabFromPath(item, pathname);
  if (!tab) {
    return item.tabs[0].value;
  }

  return item.tabs.find((subItem) => {
    const aliases: readonly string[] = "aliases" in subItem ? subItem.aliases : [];
    return subItem.value === tab || aliases.includes(tab);
  })?.value ?? item.tabs[0].value;
}

function getActiveItemKey(pathname: string) {
  return primaryNavItems.find((item) => isNavItemActive(pathname, item.paths))?.key ?? "dashboard";
}

function getActiveItem(pathname: string) {
  return primaryNavItems.find((item) => isNavItemActive(pathname, item.paths)) ?? primaryNavItems[0];
}

function getPrimaryHref(item: PrimaryNavItem) {
  return item.href ?? item.tabs[0]?.href ?? "/dashboard";
}

function getSubItemHref(item: PrimaryNavItem, subItem: NavTabItem) {
  return subItem.href ?? (item.href ? `${item.href}/${subItem.value}` : undefined);
}

function getActiveTabFromPath(item: PrimaryNavItem, pathname: string) {
  const legacyTab = getLegacyTabFromPath(pathname);
  if (legacyTab) {
    return legacyTab;
  }
  if (!item.href || pathname === item.href || !pathname.startsWith(`${item.href}/`)) {
    return null;
  }
  return pathname.slice(item.href.length + 1).split("/")[0] ?? null;
}

function getLegacyTabFromPath(pathname: string) {
  if (pathname.startsWith("/markets")) {
    return "market-rules";
  }
  if (pathname.startsWith("/instruments") || pathname.startsWith("/watchlists")) {
    return "instrument-pool";
  }
  if (pathname.startsWith("/news")) {
    return "event-radar";
  }
  if (pathname.startsWith("/strategies") || pathname.startsWith("/backtests")) {
    return "strategy-validation";
  }
  if (pathname.startsWith("/portfolio")) {
    return "positions";
  }
  if (pathname.startsWith("/orders")) {
    return "plans";
  }
  if (pathname.startsWith("/risk")) {
    return "risk";
  }
  if (pathname.startsWith("/performance")) {
    return "performance";
  }
  if (pathname.startsWith("/market-data")) {
    return "items";
  }
  if (pathname.startsWith("/brokers")) {
    return "trading-access";
  }
  if (pathname.startsWith("/system")) {
    return "system";
  }
  return null;
}

type SidebarNavigationProps = {
  pathname: string;
};

function SidebarNavigation({ pathname }: SidebarNavigationProps) {
  const { toggleSidebar } = useSidebar();
  const activeItemKey = getActiveItemKey(pathname);
  const [openSections, setOpenSections] = useState<Set<string>>(() => (
    activeItemKey === "dashboard" ? new Set() : new Set([activeItemKey])
  ));
  useEffect(() => {
    const activeItem = primaryNavItems.find((item) => item.key === activeItemKey);
    if (!activeItem?.tabs.length) {
      return;
    }

    setOpenSections((current) => {
      if (current.has(activeItemKey)) {
        return current;
      }

      const next = new Set(current);
      next.add(activeItemKey);
      return next;
    });
  }, [activeItemKey]);

  function toggleSection(sectionKey: string) {
    setOpenSections((current) => {
      const next = new Set(current);
      if (next.has(sectionKey)) {
        next.delete(sectionKey);
      } else {
        next.add(sectionKey);
      }
      return next;
    });
  }

  return (
    <SidebarGroup>
      <SidebarGroupLabel>主导航</SidebarGroupLabel>
      <SidebarGroupAction aria-label="收起侧边栏" onClick={toggleSidebar} type="button">
        <PanelLeftClose />
      </SidebarGroupAction>
      <SidebarGroupContent aria-label="一级导航">
        <SidebarMenu>
          {primaryNavItems.map((item) => {
            const isActive = isNavItemActive(pathname, item.paths);
            const Icon = item.icon;
            const activeSubItem = getActiveTabValue(item, pathname);
            const isOpen = openSections.has(item.key);
            const subNavId = `${item.key}-sub-nav`;
            const hasSecondaryMenu = item.tabs.length > 0;

            return (
              <SidebarMenuItem key={item.key}>
                {hasSecondaryMenu ? (
                  <SidebarMenuButton
                    aria-controls={subNavId}
                    aria-expanded={isOpen}
                    className="pr-14"
                    isActive={isActive}
                    onClick={() => toggleSection(item.key)}
                    tooltip={item.label}
                    type="button"
                  >
                    <Icon />
                    <span>{item.label}</span>
                  </SidebarMenuButton>
                ) : (
                  <SidebarMenuButton asChild isActive={isActive} tooltip={item.label}>
                    <Link
                      aria-current={isActive ? "page" : undefined}
                      href={item.href ?? "/dashboard"}
                    >
                      <Icon />
                      <span>{item.label}</span>
                    </Link>
                  </SidebarMenuButton>
                )}
                {hasSecondaryMenu ? (
                  <>
                    <SidebarMenuAction
                      aria-controls={subNavId}
                      aria-expanded={isOpen}
                      aria-label={`${isOpen ? "收起" : "展开"}${item.label}菜单`}
                      className="right-1"
                      onClick={() => toggleSection(item.key)}
                      type="button"
                    >
                      {isOpen ? <ChevronDown /> : <ChevronRight />}
                    </SidebarMenuAction>
                    <SidebarMenuBadge
                      aria-label={`${item.label}包含 ${item.tabs.length} 个入口`}
                      className="right-7 p-0"
                    >
                      <Badge
                        className="h-5 min-w-5 justify-center rounded-md px-1 text-xs tabular-nums"
                        variant="secondary"
                      >
                        {item.tabs.length}
                      </Badge>
                    </SidebarMenuBadge>
                    {isOpen ? (
                      <SidebarMenuSub aria-label={`${item.label}二级导航`} id={subNavId}>
                        {item.tabs.map((subItem) => {
                          const isSubItemActive = isActive && activeSubItem === subItem.value;

                          return (
                            <SidebarMenuSubItem key={subItem.value}>
                              <SidebarMenuSubButton asChild isActive={isSubItemActive} size="sm">
                                <Link
                                  aria-current={isSubItemActive ? "page" : undefined}
                                  href={getSubItemHref(item, subItem) ?? "#"}
                                >
                                  <span>{subItem.label}</span>
                                </Link>
                              </SidebarMenuSubButton>
                            </SidebarMenuSubItem>
                          );
                        })}
                      </SidebarMenuSub>
                    ) : null}
                  </>
                ) : null}
              </SidebarMenuItem>
            );
          })}
        </SidebarMenu>
      </SidebarGroupContent>
    </SidebarGroup>
  );
}

export function MainShell({ children }: MainShellProps) {
  const pathname = usePathname();
  const router = useRouter();
  const { signOut, user } = useSession();
  const [isSigningOut, setIsSigningOut] = useState(false);
  const context = getMainContext(pathname);
  const activeItem = getActiveItem(pathname);
  const activeTab = getActiveTabFromPath(activeItem, pathname);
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
                  <BrandMark className="size-8" />
                  <span className="flex flex-col gap-0.5">
                    <span className="font-semibold leading-none">WealthQuant</span>
                    <span className="text-xs text-sidebar-foreground/70">个人投资系统</span>
                  </span>
                </Link>
              </SidebarMenuButton>
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarHeader>

        <SidebarContent>
          <SidebarNavigation pathname={pathname} />
        </SidebarContent>

        <SidebarSeparator />

        <SidebarFooter>
          <SidebarMenu>
            <SidebarMenuItem>
              <SidebarMenuButton asChild tooltip={user?.display_name ?? user?.email ?? "当前用户"}>
                <Link href="/settings/account-security">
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
            <Breadcrumb aria-label="所在页面" className="min-w-0 flex-1">
              <BreadcrumbList className="min-w-0 flex-nowrap">
                <BreadcrumbItem className="min-w-0">
                  <BreadcrumbLink asChild className="truncate font-medium">
                    <Link href={getPrimaryHref(activeItem)}>{context.title}</Link>
                  </BreadcrumbLink>
                </BreadcrumbItem>
                <BreadcrumbSeparator />
                <BreadcrumbItem className="min-w-0">
                  <BreadcrumbPage className="truncate">{contextDetail}</BreadcrumbPage>
                </BreadcrumbItem>
              </BreadcrumbList>
            </Breadcrumb>
          </div>
        </header>
        <div className="mx-auto w-full max-w-7xl px-5 py-8 sm:px-6 lg:px-8">{children}</div>
      </SidebarInset>
    </SidebarProvider>
  );
}
