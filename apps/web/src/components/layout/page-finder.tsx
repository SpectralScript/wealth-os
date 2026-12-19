"use client";

import { ArrowRight, Search, Home, RotateCcw } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { accountHref } from "@/components/layout/account-pages";
import { searchableWorkbenchGroups, workbenchGroups } from "@/components/layout/workbench-navigation";
import { Button } from "@/components/ui/button";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { Dialog, DialogContent, DialogDescription, DialogTitle, DialogTrigger } from "@/components/ui/dialog";

function scorePage(label: string, term: string, keywords: string[] = []) {
  const query = term.normalize("NFKC").trim().toLowerCase();
  if (!query) return 1;
  const title = label.normalize("NFKC").toLowerCase();
  const text = [title, ...keywords].join(" ").normalize("NFKC").toLowerCase();
  if (title === query || title.startsWith(`${query} ·`)) return 1;
  if (title.startsWith(query)) return 0.9;
  if (title.includes(query)) return 0.8;
  return query.split(/\s+/).every((part) => text.includes(part)) ? 0.5 : 0;
}

const catalog = searchableWorkbenchGroups.map(group => {
  const icon = workbenchGroups.find(item => item.label === group.label)?.icon ?? Home;
  return { ...group, pages: group.pages.map(page => ({ ...page, section: group.label, icon })) };
});
const byPath = new Map(catalog.flatMap(group => group.pages.map(page => [page.href, page] as const)));

export function PageFinder({ scope = "", favorites = [], recent = [] }: {
  scope?: string; favorites?: string[]; recent?: string[];
}) {
  const [query, setQuery] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const shortcuts = [
    { label: "常用页面", pages: favorites.flatMap(path => byPath.get(path) ?? []) },
    { label: "最近访问", pages: recent.flatMap(path => byPath.get(path) ?? []) },
  ];
  const groups = query.trim() ? [{
    label: "搜索结果",
    pages: catalog.flatMap(group => group.pages)
      .map(page => ({ page, score: scorePage(page.label, query, [
        page.section, page.href, page.keywords ?? "", page.description ?? "",
      ]) }))
      .filter(({ score }) => score > 0)
      .sort((a, b) => b.score - a.score)
      .map(({ page }) => page),
  }] : [
    ...shortcuts,
    ...catalog.map(group => ({
      ...group, pages: group.pages.filter(page => !favorites.includes(page.href) && !recent.includes(page.href)),
    })),
  ];
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [shortcut, setShortcut] = useState("Ctrl K");
  const opener = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (/Mac|iPhone|iPad/.test(navigator.platform)) setShortcut("⌘ K");
    function onKeyDown(event: KeyboardEvent) {
      if (
        !(event.metaKey || event.ctrlKey) || event.key.toLowerCase() !== "k" ||
        event.isComposing || event.altKey || event.shiftKey || event.repeat || event.defaultPrevented
      ) return;
      if (event.target instanceof Element && event.target.closest('[role="dialog"]')) return;
      event.preventDefault();
      opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
      setOpen(true);
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, []);

  return (
    <Dialog onOpenChange={next => { setOpen(next); if (!next) setQuery(""); }} open={open}>
      <DialogTrigger asChild>
        <Button aria-keyshortcuts="Meta+K Control+K" aria-label="查找页面" className="gap-2 border-border bg-muted/50 px-2.5 max-lg:size-10 text-muted-foreground sm:h-9 lg:min-w-48 xl:h-10 xl:min-w-56 xl:text-[0.9375rem] lg:justify-start lg:px-3"
          size="sm" variant="outline">
          <Search data-icon="inline-start" />
          <span className="hidden lg:inline">查找页面</span>
          <kbd aria-hidden className="ml-auto hidden rounded border bg-card px-1.5 py-0.5 font-sans text-xs lg:inline">{shortcut}</kbd>
        </Button>
      </DialogTrigger>
      <DialogContent layout="custom"
        size="form" className="gap-0 overflow-hidden p-0"
        onCloseAutoFocus={(event) => {
          if (opener.current?.isConnected && opener.current !== document.body) {
            event.preventDefault();
            opener.current.focus();
          }
          opener.current = null;
        }}
      >
        <DialogTitle className="sr-only">查找页面</DialogTitle>
        <DialogDescription className="sr-only">按名称、策略代码或用途搜索工作区</DialogDescription>
        <Command shouldFilter={false} label="搜索页面">
          <CommandInput ref={input} value={query} onValueChange={setQuery} className="h-14 pr-10 text-base" placeholder="搜索页面、策略代码或用途" />
          <CommandList className="max-h-[min(25rem,55dvh)] p-1">
            <CommandEmpty>
              <p>没有找到相关页面</p>
              <Button type="button" variant="outline" size="sm" onClick={() => { setQuery(""); input.current?.focus(); }}>
                <RotateCcw aria-hidden />清除搜索
              </Button>
            </CommandEmpty>
            {groups.filter((group) => group.pages.length).map((group) => (
              <CommandGroup heading={group.label} key={group.label}>
                {group.pages.map((page) => (
                  <CommandItem
                    key={page.href}
                    onSelect={() => { setOpen(false); setQuery(""); router.push(accountHref(page.href, scope)); }}
                    className="group min-h-11 cursor-pointer gap-3 rounded-md px-3 py-2"
                    value={page.href}
                  >
                    <span className="grid size-8 shrink-0 place-items-center rounded-md bg-muted text-primary group-data-[selected=true]:bg-card">
                      <page.icon aria-hidden />
                    </span>
                    <span className="grid min-w-0 flex-1 gap-0.5">
                      <span className="font-medium">{page.label}</span>
                      {page.description && <span className="text-xs leading-5 text-muted-foreground">{page.description}</span>}
                    </span>
                    {group.label !== page.section && <span className="shrink-0 text-xs text-muted-foreground">{page.section}</span>}
                    <ArrowRight aria-hidden className="text-primary opacity-0 group-data-[selected=true]:opacity-100" />
                  </CommandItem>
                ))}
              </CommandGroup>
            ))}
          </CommandList>
        </Command>
        <div aria-hidden className="hidden justify-end gap-5 border-t bg-muted/40 px-4 py-3 text-xs text-muted-foreground sm:flex">
          <span>↑ ↓ 选择</span><span>Enter 打开</span><span>Esc 关闭</span>
        </div>
      </DialogContent>
    </Dialog>
  );
}
