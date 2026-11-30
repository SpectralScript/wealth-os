"use client";

import { useEffect, useSyncExternalStore } from "react";

import { TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";

type MarketView = { value: string; label: string };

export function MarketWorkspaceTabs({ label, views, pageNavigation = false }: {
  label: string; views: readonly MarketView[]; pageNavigation?: boolean;
}) {
  return (
    <TabsList aria-label={label} className={cn(
      "h-auto w-full flex-wrap justify-start gap-x-1 rounded-none border-b bg-transparent p-0 pb-px",
      pageNavigation && "xl:sticky xl:top-[var(--workspace-bar-height)] xl:z-[8] xl:bg-background",
      pageNavigation && (views.length === 4 ? "max-sm:grid max-sm:grid-cols-2" : views.length === 6 && "max-sm:grid max-sm:grid-cols-3"),
    )}>
      {views.map(({ value, label }) => (
        <TabsTrigger key={value} value={value}
          className={cn(
            "min-h-10 rounded-none border-b-2 border-transparent px-3 py-2.5 data-[state=active]:border-primary data-[state=active]:bg-primary/[0.045] data-[state=active]:text-primary data-[state=active]:shadow-none sm:px-4",
            pageNavigation && "max-sm:min-w-0 max-sm:flex-1 max-sm:basis-24 max-sm:px-2",
          )}>
          {label}
        </TabsTrigger>
      ))}
    </TabsList>
  );
}

function subscribeToLocation(notify: () => void) {
  window.addEventListener("hashchange", notify);
  window.addEventListener("popstate", notify);
  window.addEventListener("market-query-change", notify);
  return () => {
    window.removeEventListener("hashchange", notify);
    window.removeEventListener("popstate", notify);
    window.removeEventListener("market-query-change", notify);
  };
}

const currentAnchor = () => window.location.hash.slice(1);
const serverAnchor = () => "";
const noAliases = {};

const currentQuery = () => window.location.search;

export function useMarketQuery() {
  const query = useSyncExternalStore(subscribeToLocation, currentQuery, serverAnchor);
  return new URLSearchParams(query);
}

export function updateMarketQuery(values: Record<string, string | undefined>) {
  const url = new URL(window.location.href);
  for (const [key, value] of Object.entries(values)) {
    if (value) url.searchParams.set(key, value);
    else url.searchParams.delete(key);
  }
  if (url.search === currentQuery()) return;
  window.history.replaceState(null, "", url);
  window.dispatchEvent(new Event("market-query-change"));
}

export function openMarketViewInCurrentPage(href: string) {
  const next = new URL(href, window.location.href);
  if (next.origin !== window.location.origin || next.pathname !== window.location.pathname) return false;
  if (next.href !== window.location.href) {
    window.history.pushState(null, "", next);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  }
  return true;
}

export function useMarketWorkspaceView(views: readonly MarketView[], aliases: Readonly<Record<string, string>> = noAliases,
  defaultValue = views[0].value) {
  const anchor = useSyncExternalStore(subscribeToLocation, currentAnchor, serverAnchor);
  const value = views.find((view) => view.value === (aliases[anchor] ?? anchor))?.value ?? defaultValue;

  useEffect(() => {
    if (value === anchor || !Object.hasOwn(aliases, anchor)) return;
    function visitAnchor() {
      const target = document.getElementById(anchor);
      if (!target || target.closest("[hidden]")) return false;
      if (document.activeElement === document.body) {
        target.tabIndex = -1;
        target.focus({ preventScroll: true });
      }
      target.scrollIntoView({ block: "start" });
      return true;
    }

    if (visitAnchor()) return;
    const observer = new MutationObserver(() => {
      if (visitAnchor()) observer.disconnect();
    });
    observer.observe(document.getElementById("main-content") ?? document.body, { childList: true, subtree: true });
    return () => observer.disconnect();
  }, [aliases, anchor, value]);

  function setValue(next: string) {
    if (currentAnchor() === next) return;
    window.history.pushState(null, "", `#${next}`);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  }

  return { anchor, value, setValue };
}
