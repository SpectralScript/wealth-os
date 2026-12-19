"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { type CSSProperties, useId, useRef, useState } from "react";
import { Rows3, Rows2, Star, CirclePlay, ChevronRight, Home, LogOut, UserCircle } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useWorkspacePreferences } from "./use-workspace-preferences";
import { AccountNavigation } from "@/components/layout/account-navigation";
import { accountHref } from "@/components/layout/account-pages";
import { BrandMark } from "@/components/layout/brand-mark";
import { marketWorkspaces } from "@/components/layout/main-navigation";
import { WorkspaceRouteTabs } from "./workspace-page";
import { PageSectionLinks } from "./page-section-links";
import { PageOutline } from "./page-outline";
import { MarketInstrumentSearchButton } from "@/features/market/market-instrument-search";
import { PageFinder } from "@/components/layout/page-finder";
import { PageContainer } from "@/components/layout/page-layout";
import {
  getWorkbenchLocation,
  homePage,
  strategyPage,
  strategyPath,
  workbenchGroups,
} from "@/components/layout/workbench-navigation";
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarSeparator,
  SidebarTrigger,
  useSidebar,
} from "@/components/ui/sidebar";
import { useSession } from "@/features/auth/session-context";
import { MarketDock } from "@/features/market/instrument-market-dialog";
import { cn } from "@/lib/utils";

type Location = ReturnType<typeof getWorkbenchLocation>;

function SidebarNavigation({ favorites, pathname, location, scope }: { favorites: { href: string; label: string }[]; scope: string; pathname: string; location: Location }) {
  const { isMobile, setOpenMobile } = useSidebar();
  const [showAll, setShowAll] = useState(false);
  const [openGroup, setOpenGroup] = useState(location.group?.key);
  const id = useId();
  function renderPage(page: { href: string; label: string }) {
    const selected = location.active?.href === page.href;
    const exactPage = !location.active?.tabs && pathname === page.href;
    return (
      <SidebarMenuItem key={page.href}>
        <SidebarMenuButton
          asChild
          isActive={selected}
          size="sm"
          className="min-h-9 px-3 text-sm xl:min-h-10 xl:text-[0.9375rem] max-md:min-h-10"
        >
          <Link
            aria-current={selected ? (exactPage ? "page" : "location") : undefined}
            href={accountHref(page.href, scope)}
            onClick={closeMobileNavigation}
            prefetch={false}
          >
            <span>{page.label}</span>
          </Link>
        </SidebarMenuButton>
      </SidebarMenuItem>
    );
  }

  function renderGroup(group: (typeof workbenchGroups)[number]) {
    const Icon = group.icon;
    const expanded = openGroup === group.key;
    const panelId = `${id}-${group.key}`;
    return (
      <SidebarMenuItem key={group.key}>
        <SidebarMenuButton
          aria-controls={panelId}
          aria-expanded={expanded}
          className="h-11 gap-3 px-3 text-[0.9375rem] xl:h-12 xl:gap-4 xl:text-base font-medium data-[active=true]:bg-transparent [&>svg:first-child]:size-5"
          isActive={location.group?.key === group.key}
          onClick={() => setOpenGroup(expanded ? undefined : group.key)}
          type="button"
        >
          <Icon />
          <span className="flex-1">{group.label}</span>
          <ChevronRight aria-hidden className={cn("text-muted-foreground motion-safe:transition-transform", expanded && "rotate-90")} />
        </SidebarMenuButton>
        <div className="ml-[1.375rem] my-1 border-l border-primary/25 pl-2" hidden={!expanded} id={panelId}>
          {expanded && (
            <SidebarMenu aria-label={group.label}>
              {group.pages.map(renderPage)}
            </SidebarMenu>
          )}
        </div>
      </SidebarMenuItem>
    );
  }

  function closeMobileNavigation() {
    if (isMobile) setOpenMobile(false);
  }

  return (
    <>
      {favorites.length > 0 && (
        <nav aria-label="常用页面" className="mx-3 border-b border-sidebar-border pb-3 pt-2 xl:mx-4">
          <div className="mb-2 flex items-center gap-2 px-3 text-xs font-medium text-muted-foreground">
            <Star aria-hidden className="size-4 text-primary" />常用页面
          </div>
          <SidebarMenu>
            {favorites.slice(0, showAll ? undefined : 3).map((page) => (
              <SidebarMenuItem key={page.href}>
                <SidebarMenuButton asChild className="h-10 gap-3 px-3 text-sm">
                  <Link href={accountHref(page.href, scope)} prefetch={false} onClick={closeMobileNavigation}>
                    <ChevronRight aria-hidden className="text-muted-foreground" /><span>{page.label}</span>
                  </Link>
                </SidebarMenuButton>
              </SidebarMenuItem>
            ))}
          </SidebarMenu>
          {favorites.length > 3 && (
            <Button type="button" variant="outline" size="sm" aria-expanded={showAll} onClick={() => setShowAll(!showAll)}>
              {showAll ? "收起" : `查看全部 ${favorites.length} 项`}
            </Button>
          )}
        </nav>
      )}
      <nav aria-label="主导航">
        <SidebarGroup className="px-3 xl:px-4">
          <SidebarGroupContent>
            <SidebarMenu className="gap-1">
              <SidebarMenuItem>
                <SidebarMenuButton asChild isActive={pathname === homePage.href} className="h-11 gap-3 px-3 text-[0.9375rem] xl:h-12 xl:gap-4 xl:text-base [&>svg]:size-5">
                  <Link
                    aria-current={pathname === homePage.href ? "page" : undefined}
                    href={homePage.href}
                    onClick={closeMobileNavigation}
                  >
                    <Home />
                    <span>{homePage.label}</span>
                  </Link>
                </SidebarMenuButton>
              </SidebarMenuItem>
              <SidebarMenuItem>
                <SidebarMenuButton asChild isActive={pathname === strategyPath} className="h-11 gap-3 px-3 text-[0.9375rem] xl:h-12 xl:gap-4 xl:text-base [&>svg]:size-5">
                  <Link
                    href={strategyPage.href}
                    aria-current={pathname === strategyPath ? "page" : undefined}
                    onClick={closeMobileNavigation}
                  >
                    <CirclePlay />
                    <span>{strategyPage.label}</span>
                  </Link>
                </SidebarMenuButton>
              </SidebarMenuItem>
              <SidebarMenuItem aria-hidden className="mx-3 my-2 border-t border-sidebar-border" />
              {workbenchGroups.map(renderGroup)}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </nav>
    </>
  );
}

function NavigationBreadcrumb({ location, children }: { location: Location; children: React.ReactNode }) {
  return (
    <Breadcrumb aria-label="所在页面" className="min-w-0 flex-1">
      <BreadcrumbList className="min-w-0 flex-nowrap">
        {location.group ? (
          <>
            <BreadcrumbItem
              className={location.parent ? "hidden shrink-0 xl:inline-flex" : "hidden shrink-0 lg:inline-flex"}
            >
              {location.group.label}
            </BreadcrumbItem>
            <BreadcrumbSeparator className={location.parent ? "hidden xl:block" : "hidden lg:block"} />
          </>
        ) : null}
        {location.tab && !location.parent && (
          <>
            <BreadcrumbItem className="hidden shrink-0 xl:inline-flex">{location.active.label}</BreadcrumbItem>
            <BreadcrumbSeparator className="hidden xl:block" />
          </>
        )}
        {location.parent ? (
          <>
            <BreadcrumbItem className="hidden shrink-0 lg:inline-flex">
              <Link className="hover:text-foreground hover:underline" href={location.parent.href}>
                {location.parent.label}
              </Link>
            </BreadcrumbItem>
            <BreadcrumbSeparator className="hidden lg:block" />
          </>
        ) : null}
        <BreadcrumbItem className="min-w-0">
          <BreadcrumbPage className="truncate font-semibold">{location.current}</BreadcrumbPage>
          <PageOutline>{children}</PageOutline>
        </BreadcrumbItem>
      </BreadcrumbList>
    </Breadcrumb>
  );
}

export function MainShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { signOut, user } = useSession();
  const [scope, setScope] = useState("");
  const [isSigningOut, setIsSigningOut] = useState(false);
  const contentRef = useRef<HTMLDivElement>(null);
  const location = getWorkbenchLocation(pathname);
  const prefs = useWorkspacePreferences(user?.id, pathname);
  const starLabel = prefs.favorite ? "移出常用页面" : "加入常用页面";
  const densityLabel = prefs.compact ? "切换到舒适视图" : "切换到紧凑视图";
  const pageWidth = pathname === marketWorkspaces.anomalies.href ? "full" : "default";

  async function handleLogout() {
    setIsSigningOut(true);
    await signOut();
    router.replace("/login");
  }

  return (
    <SidebarProvider style={{ "--sidebar-width": "clamp(14rem, 17.5vw, 16.75rem)" } as CSSProperties}>
      <a
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-background focus:px-4 focus:py-2 focus:text-foreground"
        href="#main-content"
        onClick={(event) => {
          if (!contentRef.current) return;
          event.preventDefault();
          contentRef.current.focus({ preventScroll: true });
          contentRef.current.scrollIntoView({ block: "start" });
        }}
      >
        跳到主要内容
      </a>
      <Sidebar aria-label="主侧边栏" collapsible="offcanvas">
        <SidebarHeader className="h-[var(--workspace-bar-height)] shrink-0 justify-center border-b border-sidebar-border px-3 py-0">
          <SidebarMenu>
            <SidebarMenuItem>
              <SidebarMenuButton asChild size="lg" className="h-12 gap-2.5">
                <Link href="/home">
                  <BrandMark className="size-8" />
                  <span className="text-[1.375rem] xl:text-2xl font-semibold tracking-tight">WealthOS</span>
                </Link>
              </SidebarMenuButton>
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarHeader>

        <SidebarContent className={cn("pt-2", prefs.compact &&
          "md:[&_[data-sidebar=menu-button]]:h-9 md:[&_[data-sidebar=menu-button]]:min-h-9 md:[&_[data-sidebar=menu-button]]:text-sm")}>
          <SidebarNavigation favorites={prefs.favoritePages} scope={scope} key={location.active?.href ?? pathname} location={location} pathname={pathname} />
        </SidebarContent>

        <SidebarSeparator />

        <SidebarFooter className={cn("px-4 py-4", process.env.NODE_ENV === "development" && "pb-14")}>
          <div className="flex min-w-0 items-center gap-2 pl-2 text-sm text-sidebar-foreground">
            <UserCircle aria-hidden className="size-8 shrink-0 rounded-full bg-accent p-1.5 text-primary" />
            <span className="flex-1 truncate">{user?.display_name ?? user?.email}</span>
            <Button variant="ghost" size="icon" disabled={isSigningOut} onClick={handleLogout} type="button"
              title="退出登录" aria-label={isSigningOut ? "正在退出…" : "退出登录"}>
              <LogOut aria-hidden />
            </Button>
          </div>
        </SidebarFooter>
      </Sidebar>

      <SidebarInset data-workspace-density={prefs.compact ? "compact" : "default"} className="min-w-0">
        <header
          aria-label="页面导航"
          className="sticky top-0 z-10 flex min-h-[var(--workspace-bar-height)] border-b border-border bg-card"
        >
          <PageContainer width={pageWidth} className="flex items-center gap-2 py-2 sm:gap-3">
            <SidebarTrigger
              aria-label="切换侧边栏"
              className="size-9 shrink-0 border border-transparent [&_svg]:size-5 hover:border-border max-sm:size-10"
            />
            <span aria-hidden className="hidden h-5 border-l lg:block" />
            <NavigationBreadcrumb location={location} key={pathname}>
              <div className="grid shrink-0 border-t pt-1 md:hidden">
                {prefs.canFavorite && (
                  <Button variant="ghost" className="justify-start px-3" aria-pressed={prefs.favorite} onClick={prefs.toggleFavorite}>
                    <Star aria-hidden className={prefs.favorite ? "fill-current text-primary" : undefined} />{starLabel}
                  </Button>
                )}
                <Button variant="ghost" className="justify-start px-3" aria-pressed={prefs.compact} onClick={prefs.toggleCompact}>
                  {prefs.compact ? <Rows2 aria-hidden /> : <Rows3 aria-hidden />}{densityLabel}
                </Button>
              </div>
            </NavigationBreadcrumb>
            <div className="flex shrink-0 items-center gap-1 sm:gap-2">
              {prefs.canFavorite && (
                <Button variant="ghost" size="icon" className="hidden md:inline-flex" aria-label={starLabel} title={starLabel}
                  aria-pressed={prefs.favorite} onClick={prefs.toggleFavorite}>
                  <Star aria-hidden className={cn("size-[1.125rem]", prefs.favorite && "fill-current text-primary")} />
                </Button>
              )}
              <Button variant="ghost" size="icon" className="hidden md:inline-flex" aria-label={densityLabel} title={densityLabel}
                aria-pressed={prefs.compact} onClick={prefs.toggleCompact}>
                {prefs.compact ? <Rows2 aria-hidden /> : <Rows3 aria-hidden />}
              </Button>
              <span aria-hidden className="mx-1 hidden h-5 border-l md:block" />
              <MarketInstrumentSearchButton globalSearch />
              <PageFinder scope={scope} favorites={prefs.favorites} recent={prefs.recent} />
            </div>
          </PageContainer>
        </header>
        <PageContainer
          width={pageWidth}
          className={cn(
            "flex items-start gap-[var(--workspace-gap)] max-xl:flex-col",
            prefs.compact ? "py-3" : "py-4 sm:py-6 xl:py-8",
            pageWidth === "default" && "has-[[data-market-dock]]:max-w-[100rem]",
          )}
        >
          <div className="w-full min-w-0 flex-1 scroll-mt-20" id="main-content" ref={contentRef} tabIndex={-1}>
            <WorkspaceRouteTabs.Provider value={location.tab && location.active.tabs && (
              <PageSectionLinks
                label={location.active.label}
                variant="tabs"
                activeHref={accountHref(location.tab.href, scope)}
                items={location.active.tabs.map(({ href, label }) => ({ href: accountHref(href, scope), label }))}
              />
            )}>
              <AccountNavigation.Provider value={setScope}>{children}</AccountNavigation.Provider>
            </WorkspaceRouteTabs.Provider>
          </div>
          <MarketDock />
        </PageContainer>
      </SidebarInset>
    </SidebarProvider>
  );
}
