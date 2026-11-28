"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import {
  ChevronDown,
  ChevronRight,
  Ellipsis,
  LogOut,
  PanelLeftClose,
  UserCircle,
} from "lucide-react";

import { BrandMark } from "@/components/layout/brand-mark";
import { PageContainer } from "@/components/layout/page-layout";
import { MarketDock } from "@/features/market/instrument-market-dialog";
import {
  getActiveItem,
  getActiveItemKey,
  getActiveTabFromPath,
  getActiveTabValue,
  getContextDetail,
  getDailyActionItems,
  getMainContext,
  getSubItemHref,
  mainNavigationRegistry,
  primaryNavItems,
  type PrimaryNavKey,
} from "@/components/layout/main-navigation";
import { Button } from "@/components/ui/button";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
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
  const [open, setOpen] = useState(false);

  return (
    <>
      <div className="hidden xl:block">
        <DailyActionLinks activeItemKey={activeItemKey} />
      </div>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <Button aria-label="打开快捷入口" className="xl:hidden" size="icon" type="button" variant="outline">
            <Ellipsis />
          </Button>
        </PopoverTrigger>
        <PopoverContent align="end" aria-label="快捷入口" className="w-44 p-1.5">
          <DailyActionLinks activeItemKey={activeItemKey} onNavigate={() => setOpen(false)} />
        </PopoverContent>
      </Popover>
    </>
  );
}

function DailyActionLinks({ activeItemKey, onNavigate }: { activeItemKey: PrimaryNavKey; onNavigate?: () => void }) {
  const dailyActions = getDailyActionItems(activeItemKey);

  return (
    <nav aria-label="每日关键入口" className="flex min-w-0 flex-col gap-1 xl:flex-row xl:items-center">
      {dailyActions.map((item) => {
        const Icon = item.icon;

        return (
          <Button asChild className="justify-start" key={item.href} size="sm" variant="ghost">
            <Link href={item.href} onClick={onNavigate}>
              <Icon />
              {item.label}
            </Link>
          </Button>
        );
      })}
    </nav>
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
                ) : hasSecondaryMenu ? (
                  <SidebarMenuButton
                    aria-controls={subNavId}
                    aria-expanded={isOpen}
                    aria-label={`${isOpen ? "收起" : "展开"}${item.label}菜单`}
                    data-navigation-key={item.key}
                    isActive={isActive}
                    onClick={() => toggleSection(item.key)}
                    tooltip={item.label}
                    type="button"
                  >
                    <Icon />
                    <span className="min-w-0 flex-1 truncate">{item.label}</span>
                    {isOpen ? (
                      <ChevronDown className="ml-auto group-data-[collapsible=icon]:hidden" />
                    ) : (
                      <ChevronRight className="ml-auto group-data-[collapsible=icon]:hidden" />
                    )}
                  </SidebarMenuButton>
                ) : (
                  <SidebarMenuButton asChild isActive={isActive} tooltip={item.label}>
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
                {hasSecondaryMenu && isOpen ? (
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
  const contentRef = useRef<HTMLDivElement>(null);
  const context = getMainContext(pathname);
  const activeItem = getActiveItem(pathname);
  const activeItemKey = getActiveItemKey(pathname);
  const activeTab = getActiveTabFromPath(activeItem, pathname);
  const contextDetail = getContextDetail(context, activeTab);
  const hasDistinctContextDetail = contextDetail !== context.title;
  const moduleHref = mainNavigationRegistry.find((item) => item.key === activeItemKey && !item.disabled)?.canonicalHref;

  async function handleLogout() {
    setIsSigningOut(true);
    await signOut();
    router.replace("/login");
  }

  return (
    <SidebarProvider>
      <a className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-background focus:px-4 focus:py-2 focus:text-foreground"
        href="#main-content" onClick={(event) => {
          if (!contentRef.current) return;
          event.preventDefault();
          contentRef.current.focus({ preventScroll: true });
          contentRef.current.scrollIntoView({ block: "start" });
        }}>
        跳到主要内容
      </a>
      <Sidebar aria-label="主侧边栏" collapsible="icon">
        <SidebarHeader>
          <SidebarMenu>
            <SidebarMenuItem>
              <SidebarMenuButton asChild size="lg" tooltip="WealthOS">
                <Link href="/home">
                  <BrandMark className="size-8" />
                  <span className="font-semibold">WealthOS</span>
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
                <Link href="/settings/security">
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
          className="sticky top-0 z-10 border-b border-border bg-background/95 backdrop-blur"
        >
          <PageContainer className="flex min-h-14 items-center gap-2 py-2">
            <div className="flex min-w-0 flex-1 items-center gap-3">
              <SidebarTrigger aria-label="切换侧边栏" />
              <Breadcrumb aria-label="所在页面" className="min-w-0 flex-1">
                <BreadcrumbList className="min-w-0 flex-nowrap">
                  {hasDistinctContextDetail ? (
                    <>
                      <BreadcrumbItem className="hidden min-w-0 sm:inline-flex">
                        {moduleHref && moduleHref !== pathname ? (
                          <Link className="truncate font-medium hover:text-foreground hover:underline"
                            href={moduleHref}>{context.title}</Link>
                        ) : <span className="truncate">{context.title}</span>}
                      </BreadcrumbItem>
                      <BreadcrumbSeparator className="hidden sm:block" />
                    </>
                  ) : null}
                  <BreadcrumbItem className="min-w-0">
                    <BreadcrumbPage className="truncate">{contextDetail}</BreadcrumbPage>
                  </BreadcrumbItem>
                </BreadcrumbList>
              </Breadcrumb>
            </div>
            <div className="flex shrink-0 items-center gap-2">
              {activeItemKey === "home" ? null : (
                <DailyInvestmentActions activeItemKey={activeItemKey} />
              )}
              <GlobalAiDrawer contextDetail={contextDetail} contextTitle={context.title} />
            </div>
          </PageContainer>
        </header>
        <PageContainer className="flex items-start gap-4 py-5 has-[[data-market-dock]]:max-w-[100rem] max-xl:flex-col sm:py-6">
          <div className="w-full min-w-0 flex-1 scroll-mt-20" id="main-content" ref={contentRef} tabIndex={-1}>{children}</div>
          <MarketDock />
        </PageContainer>
      </SidebarInset>
    </SidebarProvider>
  );
}
