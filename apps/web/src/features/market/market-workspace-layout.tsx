"use client";

import { type ReactNode, useEffect, useSyncExternalStore } from "react";

import { TabsList, TabsTrigger } from "@/components/ui/tabs";

type MarketView = { value: string; label: string };

export function MarketWorkspaceHeader({ title, context, actions }: {
  title: string;
  context?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <header className="flex min-w-0 flex-wrap items-center justify-between gap-x-6 gap-y-3">
      <div className="flex min-w-0 flex-wrap items-baseline gap-x-4 gap-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {context ? <p className="text-sm text-muted-foreground tabular-nums">{context}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
    </header>
  );
}

export function MarketWorkspaceTabs({ label, views }: { label: string; views: readonly MarketView[] }) {
  return (
    <TabsList aria-label={label} className="h-auto w-full flex-wrap justify-start gap-x-1 rounded-none border-b bg-transparent p-0 pb-px">
      {views.map(({ value, label }) => (
        <TabsTrigger key={value} value={value}
          className="rounded-none border-b-2 border-transparent px-3 py-2.5 data-[state=active]:border-primary data-[state=active]:bg-transparent data-[state=active]:shadow-none sm:px-4">
          {label}
        </TabsTrigger>
      ))}
    </TabsList>
  );
}

function subscribeToLocation(notify: () => void) {
  window.addEventListener("hashchange", notify);
  window.addEventListener("popstate", notify);
  return () => {
    window.removeEventListener("hashchange", notify);
    window.removeEventListener("popstate", notify);
  };
}

const currentAnchor = () => window.location.hash.slice(1);
const serverAnchor = () => "";

export function useMarketWorkspaceView(views: readonly MarketView[], aliases: Readonly<Record<string, string>> = {}) {
  const anchor = useSyncExternalStore(subscribeToLocation, currentAnchor, serverAnchor);
  const value = views.find((view) => view.value === (aliases[anchor] ?? anchor))?.value ?? views[0].value;

  useEffect(() => {
    if (value === anchor || !anchor) return;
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
  }, [anchor, value]);

  function setValue(next: string) {
    if (currentAnchor() === next) return;
    window.history.pushState(null, "", `#${next}`);
    window.dispatchEvent(new HashChangeEvent("hashchange"));
  }

  return { anchor, value, setValue };
}
