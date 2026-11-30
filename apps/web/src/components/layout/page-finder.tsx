"use client";

import { Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { searchableWorkbenchGroups } from "@/components/layout/workbench-navigation";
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

export function PageFinder() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const opener = useRef<HTMLElement | null>(null);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (
        !(event.metaKey || event.ctrlKey) || event.key.toLowerCase() !== "k" ||
        event.altKey || event.shiftKey || event.repeat || event.defaultPrevented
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
    <Dialog onOpenChange={setOpen} open={open}>
      <DialogTrigger asChild>
        <Button aria-keyshortcuts="Meta+K Control+K" aria-label="查找页面" className="gap-2 px-2.5 sm:px-3"
          size="sm" variant="outline">
          <Search data-icon="inline-start" />
          <span className="hidden sm:inline">查找页面</span>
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
        <Command filter={scorePage} label="搜索页面">
          <CommandInput className="pr-10" placeholder="搜索页面、策略代码或用途" />
          <CommandList className="max-h-[min(25rem,60dvh)] py-1">
            <CommandEmpty>没有找到相关页面</CommandEmpty>
            {searchableWorkbenchGroups.map((group) => (
              <CommandGroup heading={group.label} key={group.label}>
                {group.pages.map((page) => (
                  <CommandItem
                    key={page.href}
                    keywords={[group.label, page.href, page.keywords ?? "", page.description ?? ""]}
                    onSelect={() => { setOpen(false); router.push(page.href); }}
                    value={page.label}
                  >
                    <span>{page.label}</span>
                  </CommandItem>
                ))}
              </CommandGroup>
            ))}
          </CommandList>
        </Command>
      </DialogContent>
    </Dialog>
  );
}
