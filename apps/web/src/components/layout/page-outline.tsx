"use client";

import { ArrowUpToLine, ListTree } from "lucide-react";
import { useRef, useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

function visibleHeadings() {
  const headings = document.querySelectorAll<HTMLElement>("#main-content :is(h2, h3)");
  return Array.from(headings).filter((node) =>
    node.getClientRects().length && node.innerText.trim() &&
    !node.closest('[hidden], [aria-hidden="true"], [role="dialog"], .sr-only, table'),
  );
}

export function PageOutline({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  const [sections, setSections] = useState<HTMLElement[]>([]);
  const destination = useRef<HTMLElement | null>(null);
  const current = open ? sections.filter((node) => node.getBoundingClientRect().top <= 120).at(-1) : null;

  const nested = sections.some(node => node.tagName === "H2");

  function jump(node: HTMLElement | null) {
    destination.current = node;
    setOpen(false);
  }

  return (
    <Popover open={open} onOpenChange={(next) => {
      if (next) setSections(visibleHeadings());
      setOpen(next);
    }}>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="icon" aria-label="页面目录" title="页面目录"
          className="-ml-1 size-9 shrink-0 text-muted-foreground data-[state=open]:bg-accent data-[state=open]:text-primary">
          <ListTree aria-hidden />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="start" aria-label="页面目录" collisionPadding={12}
        className="flex max-h-[min(75dvh,var(--radix-popover-content-available-height))] w-[min(20rem,90vw)] flex-col gap-1 p-2"
        onCloseAutoFocus={(event) => {
          const target = destination.current;
          destination.current = null;
          if (!target?.isConnected) return;
          event.preventDefault();
          const focus = target.id === "main-content" ? target : target.querySelector<HTMLElement>("button:enabled, a[href]") ?? target;
          if (!focus.hasAttribute("tabindex") && focus.tabIndex < 0) {
            focus.tabIndex = -1;
            focus.addEventListener("blur", () => focus.removeAttribute("tabindex"), { once: true });
          }
          focus.focus({ preventScroll: true });
          if (target.id === "main-content") window.scrollTo({ top: 0 });
          else target.scrollIntoView({ block: "start" });
        }}>
        <Button variant="ghost" className="shrink-0 justify-start px-3" onClick={() => jump(document.getElementById("main-content"))}>
          <ArrowUpToLine aria-hidden />回到顶部
        </Button>
        {sections.length > 0 && (
          <nav aria-label="本页区块" className="min-h-0 overflow-y-auto overscroll-contain border-t pt-1">
            {sections.map((node, index) => (
              <Button key={index} variant="ghost" aria-current={current === node ? "location" : undefined}
                className={cn("h-auto min-h-10 w-full justify-start whitespace-normal px-3 text-left",
                  nested && node.tagName === "H3" && "pl-7 font-normal text-muted-foreground",
                  current === node && "bg-accent text-primary")} onClick={() => jump(node)}>
                <span className="w-5 shrink-0 text-xs tabular-nums text-muted-foreground">{String(index + 1).padStart(2, "0")}</span>
                <span className="min-w-0 [overflow-wrap:anywhere]">{node.innerText}</span>
              </Button>
            ))}
          </nav>
        )}
        {children}
      </PopoverContent>
    </Popover>
  );
}
