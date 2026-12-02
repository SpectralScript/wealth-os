"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useId, useRef, useState } from "react";
import { ChevronRight, Home, LogOut, UserCircle } from "lucide-react";

import { BrandMark } from "@/components/layout/brand-mark";
import { PageFinder } from "@/components/layout/page-finder";
import { PageContainer } from "@/components/layout/page-layout";
import { getWorkbenchLocation, homePage, workbenchGroups } from "@/components/layout/workbench-navigation";
import { Breadcrumb, BreadcrumbItem, BreadcrumbList, BreadcrumbPage, BreadcrumbSeparator } from "@/components/ui/breadcrumb";
import {
  Sidebar, SidebarContent, SidebarFooter, SidebarGroup, SidebarGroupContent, SidebarHeader,
  SidebarInset, SidebarMenu, SidebarMenuButton, SidebarMenuItem, SidebarProvider,
  SidebarSeparator, SidebarTrigger, useSidebar,
} from "@/components/ui/sidebar";
import { useSession } from "@/features/auth/session-context";
import { MarketDock } from "@/features/market/instrument-market-dialog";

type Location = ReturnType<typeof getWorkbenchLocation>;

function SidebarNavigation({ pathname, location }: { pathname: string; location: Location }) {
  const { isMobile, setOpenMobile } = useSidebar();
  const [openGroup, setOpenGroup] = useState(location.group?.key);
  const id = useId();

  function closeMobileNavigation() {
    if (isMobile) setOpenMobile(false);
  }

  return (
    <nav aria-label="主导航">
      <SidebarGroup>
        <SidebarGroupContent>
          <SidebarMenu className="gap-1">
            <SidebarMenuItem>
              <SidebarMenuButton asChild isActive={pathname === homePage.href} className="h-10">
                <Link aria-current={pathname === homePage.href ? "page" : undefined}
                  href={homePage.href} onClick={closeMobileNavigation}>
                  <Home /><span>{homePage.label}</span>
                </Link>
              </SidebarMenuButton>
            </SidebarMenuItem>
            {workbenchGroups.map((group) => {
              const Icon = group.icon;
              const expanded = openGroup === group.key;
              const panelId = `${id}-${group.key}`;
              return (
                <SidebarMenuItem key={group.key}>
                  <SidebarMenuButton
                    aria-controls={panelId}
                    aria-expanded={expanded}
                    className="h-10 font-medium"
                    isActive={location.group?.key === group.key}
                    onClick={() => setOpenGroup(expanded ? undefined : group.key)}
                    type="button"
                  >
                    <Icon /><span className="flex-1">{group.label}</span>
                    <ChevronRight aria-hidden className={expanded ? "rotate-90" : undefined} />
                  </SidebarMenuButton>
                  <div className="ml-4 border-l border-sidebar-border py-1 pl-2" hidden={!expanded} id={panelId}>
                    {expanded && (
                      <SidebarMenu aria-label={group.label}>
                        {group.pages.map((page) => (
                          <SidebarMenuItem key={page.href}>
                            <SidebarMenuButton asChild isActive={location.active?.href === page.href} size="sm"
                              className="min-h-8 max-md:min-h-10">
                              <Link aria-current={pathname === page.href ? "page" : undefined}
                                href={page.href} onClick={closeMobileNavigation} prefetch={false}>
                                <span>{page.label}</span>
                              </Link>
                            </SidebarMenuButton>
                          </SidebarMenuItem>
                        ))}
                      </SidebarMenu>
                    )}
                  </div>
                </SidebarMenuItem>
              );
            })}
          </SidebarMenu>
        </SidebarGroupContent>
      </SidebarGroup>
    </nav>
  );
}

function NavigationBreadcrumb({ location }: { location: Location }) {
  return (
    <Breadcrumb aria-label="所在页面" className="min-w-0 flex-1">
      <BreadcrumbList className="min-w-0 flex-nowrap">
        {location.group ? <>
          <BreadcrumbItem className={location.parent ? "hidden shrink-0 md:inline-flex" : "hidden shrink-0 sm:inline-flex"}>
            {location.group.label}
          </BreadcrumbItem>
          <BreadcrumbSeparator className={location.parent ? "hidden md:block" : "hidden sm:block"} />
        </> : null}
        {location.parent ? <>
          <BreadcrumbItem className="hidden shrink-0 sm:inline-flex">
            <Link className="hover:text-foreground hover:underline" href={location.parent.href}>{location.parent.label}</Link>
          </BreadcrumbItem>
          <BreadcrumbSeparator className="hidden sm:block" />
        </> : null}
        <BreadcrumbItem className="min-w-0">
          <BreadcrumbPage className="truncate">{location.current}</BreadcrumbPage>
        </BreadcrumbItem>
      </BreadcrumbList>
    </Breadcrumb>
  );
}

export function MainShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { signOut, user } = useSession();
  const [isSigningOut, setIsSigningOut] = useState(false);
  const contentRef = useRef<HTMLDivElement>(null);
  const location = getWorkbenchLocation(pathname);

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
      <Sidebar aria-label="主侧边栏" collapsible="offcanvas">
        <SidebarHeader className="h-[var(--workspace-bar-height)] shrink-0 justify-center border-b px-3 py-0">
          <SidebarMenu>
            <SidebarMenuItem>
              <SidebarMenuButton asChild size="lg" className="h-10 gap-2.5">
                <Link href="/home">
                  <BrandMark className="size-8" />
                  <span className="text-[0.9375rem] font-semibold tracking-tight">WealthOS</span>
                </Link>
              </SidebarMenuButton>
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarHeader>

        <SidebarContent className="pt-2">
          <SidebarNavigation key={location.group?.key ?? "home"} location={location} pathname={pathname} />
        </SidebarContent>

        <SidebarSeparator />

        <SidebarFooter className="px-3 py-3">
          <SidebarMenu>
            <SidebarMenuItem className="flex min-w-0 items-center gap-2 px-2 py-1.5 text-sm text-muted-foreground">
              <UserCircle aria-hidden className="size-4 shrink-0" />
              <span className="truncate">{user?.display_name ?? user?.email}</span>
            </SidebarMenuItem>
            <SidebarMenuItem>
              <SidebarMenuButton disabled={isSigningOut} onClick={handleLogout} type="button">
                <LogOut />
                <span>{isSigningOut ? "正在退出…" : "退出登录"}</span>
              </SidebarMenuButton>
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarFooter>
      </Sidebar>

      <SidebarInset className="min-w-0">
        <header aria-label="页面导航" className="sticky top-0 z-10 flex min-h-[var(--workspace-bar-height)] border-b border-border bg-card shadow-panel">
          <PageContainer className="flex items-center gap-2.5 py-2 sm:gap-3">
            <SidebarTrigger aria-label="切换侧边栏" className="size-9 shrink-0 border border-transparent hover:border-border max-sm:size-10" />
            <NavigationBreadcrumb location={location} />
            <PageFinder />
          </PageContainer>
        </header>
        <PageContainer className="flex items-start gap-[var(--workspace-gap)] py-4 has-[[data-market-dock]]:max-w-[100rem] max-xl:flex-col sm:py-6">
          <div className="w-full min-w-0 flex-1 scroll-mt-20" id="main-content" ref={contentRef} tabIndex={-1}>{children}</div>
          <MarketDock />
        </PageContainer>
      </SidebarInset>
    </SidebarProvider>
  );
}
