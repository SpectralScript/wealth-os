"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  CalendarCheck,
  ChevronDown,
  ChevronRight,
  LogOut,
  PanelLeftClose,
  UserCircle,
} from "lucide-react";

import { BrandMark } from "@/components/layout/brand-mark";
import { PageContainer } from "@/components/layout/page-layout";
import {
  dailyActionGuidance,
  getActiveItem,
  getActiveItemKey,
  getActiveTabFromPath,
  getActiveTabValue,
  getContextDetail,
  getDailyActionItems,
  getMainContext,
  getPrimaryHref,
  getSubItemHref,
  primaryNavItems,
  type PrimaryNavKey,
} from "@/components/layout/main-navigation";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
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
import { GlobalAiDrawer } from "@/features/ai/global-ai-drawer";
import { useSession } from "@/features/auth/session-context";

type MainShellProps = {
  children: React.ReactNode;
};

type SidebarNavigationProps = {
  pathname: string;
};

function DailyInvestmentActions({ activeItemKey }: { activeItemKey: PrimaryNavKey }) {
  const dailyActions = getDailyActionItems(activeItemKey);

  return (
    <Card
      aria-label="每日投资操作"
      className="flex min-w-0 flex-1 flex-col gap-2 rounded-lg border border-border/80 bg-card/90 px-3 py-2 shadow-sm lg:max-w-3xl 2xl:flex-row 2xl:items-center 2xl:justify-between"
    >
      <div className="flex min-w-0 items-center gap-2">
        <Badge className="shrink-0 rounded-md" variant="secondary">
          <CalendarCheck className="mr-1 size-3.5" />
          今日操作
        </Badge>
        <p className="hidden min-w-0 truncate text-xs text-muted-foreground sm:block lg:hidden 2xl:block">
          {dailyActionGuidance[activeItemKey]}
        </p>
      </div>
      <nav aria-label="每日关键入口" className="flex min-w-0 shrink-0 flex-wrap items-center gap-1">
        {dailyActions.map((item) => {
          const Icon = item.icon;

          return (
            <Button asChild key={item.href} size="sm" variant="ghost">
              <Link href={item.href}>
                <Icon />
                {item.label}
              </Link>
            </Button>
          );
        })}
      </nav>
    </Card>
  );
}

function SidebarNavigation({ pathname }: SidebarNavigationProps) {
  const { isMobile, setOpenMobile, toggleSidebar } = useSidebar();
  const activeItemKey = getActiveItemKey(pathname);
  const [openSections, setOpenSections] = useState<Set<string>>(() => (
    activeItemKey === "home" ? new Set() : new Set([activeItemKey])
  ));
  useEffect(() => {
    const activeItem = primaryNavItems.find((item) => item.key === activeItemKey);
    if (!activeItem?.tabs.length || activeItem.disabled) {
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

  function closeMobileNavigation() {
    if (isMobile) {
      setOpenMobile(false);
    }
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
            const isActive = activeItemKey === item.key;
            const Icon = item.icon;
            const activeSubItem = getActiveTabValue(item, pathname);
            const isOpen = openSections.has(item.key);
            const subNavId = `${item.key}-sub-nav`;
            const disabledReasonId = `${item.key}-disabled-reason`;
            const hasSecondaryMenu = !item.disabled && item.tabs.length > 0;

            return (
              <SidebarMenuItem key={item.key}>
                {item.disabled ? (
                  <SidebarMenuButton
                    aria-current={isActive ? "page" : undefined}
                    aria-describedby={disabledReasonId}
                    aria-disabled="true"
                    data-navigation-key={item.key}
                    isActive={isActive}
                    tooltip={item.label}
                    type="button"
                  >
                    <Icon />
                    <span>{item.label}</span>
                  </SidebarMenuButton>
                ) : (
                  <SidebarMenuButton
                    asChild
                    className={hasSecondaryMenu ? "pr-14" : undefined}
                    isActive={isActive}
                    tooltip={item.label}
                  >
                    <Link
                      aria-current={isActive ? "page" : undefined}
                      data-navigation-key={item.key}
                      href={item.href ?? "/home"}
                      onClick={closeMobileNavigation}
                    >
                      <Icon />
                      <span>{item.label}</span>
                    </Link>
                  </SidebarMenuButton>
                )}
                {item.disabled ? (
                  <span className="sr-only" id={disabledReasonId}>
                    {item.disabledReason}
                  </span>
                ) : null}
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
                                  onClick={closeMobileNavigation}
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
  const activeItemKey = getActiveItemKey(pathname);
  const activeTab = getActiveTabFromPath(activeItem, pathname);
  const contextDetail = getContextDetail(context, activeTab);
  const primaryHref = getPrimaryHref(activeItem);
  const hasDistinctContextDetail = contextDetail !== context.title;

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
              <SidebarMenuButton asChild size="lg" tooltip="WealthOS">
                <Link href="/home">
                  <BrandMark className="size-8" />
                  <span className="flex flex-col gap-0.5">
                    <span className="font-semibold leading-none">WealthOS</span>
                    <span className="text-xs text-sidebar-foreground/70">WealthAtlas 数字平台</span>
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

      <SidebarInset className="min-w-0">
        <header
          aria-label="上下文操作栏"
          className="sticky top-0 z-10 border-b border-border bg-background/86 backdrop-blur"
        >
          <div className="flex min-h-16 flex-col gap-2 px-4 py-3 sm:px-6 lg:flex-row lg:items-center lg:px-8">
            <div className="flex min-w-0 flex-1 items-center gap-3">
              <SidebarTrigger aria-label="切换侧边栏" />
              <Breadcrumb aria-label="所在页面" className="min-w-0 flex-1">
                <BreadcrumbList className="min-w-0 flex-nowrap">
                  {hasDistinctContextDetail ? (
                    <>
                      <BreadcrumbItem className="min-w-0">
                        {primaryHref ? (
                          <BreadcrumbLink asChild className="truncate font-medium">
                            <Link href={primaryHref}>{context.title}</Link>
                          </BreadcrumbLink>
                        ) : (
                          <span aria-disabled="true" className="truncate font-medium">
                            {context.title}
                          </span>
                        )}
                      </BreadcrumbItem>
                      <BreadcrumbSeparator />
                    </>
                  ) : null}
                  <BreadcrumbItem className="min-w-0">
                    <BreadcrumbPage className="truncate">{contextDetail}</BreadcrumbPage>
                  </BreadcrumbItem>
                </BreadcrumbList>
              </Breadcrumb>
            </div>
            <div className="flex min-w-0 items-center justify-end gap-2">
              {activeItemKey === "home" ? null : (
                <DailyInvestmentActions activeItemKey={activeItemKey} />
              )}
              <GlobalAiDrawer contextDetail={contextDetail} contextTitle={context.title} />
            </div>
          </div>
        </header>
        <PageContainer className="py-6 lg:py-8">{children}</PageContainer>
      </SidebarInset>
    </SidebarProvider>
  );
}
