"use client";

import { ChevronLeft, ChevronRight, ChevronsLeft, ChevronsRight, MoveHorizontal } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export function TableScrollRegion({ children, label, tableName, className }: {
  children: ReactNode;
  label?: string;
  tableName?: string;
  className?: string;
}) {
  const id = useId();
  const viewport = useRef<HTMLDivElement>(null);
  const [position, setPosition] = useState({ left: 0, width: 100 });

  useEffect(() => {
    const region = viewport.current;
    const table = region?.firstElementChild;
    if (!region || !table) return;

    function measure() {
      if (!region) return;
      const { clientWidth, scrollWidth, scrollLeft } = region;
      const width = !clientWidth || scrollWidth <= clientWidth + 1 ? 100 : 100 * clientWidth / scrollWidth;
      const left = width === 100 ? 0 : Math.max(0, Math.min(100 - width, 100 * scrollLeft / scrollWidth));
      setPosition((prev) => prev.left === left && prev.width === width ? prev : { left, width });
    }

    measure();
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(measure);
    observer?.observe(region);
    observer?.observe(table);
    region.addEventListener("scroll", measure, { passive: true });
    return () => {
      observer?.disconnect();
      region.removeEventListener("scroll", measure);
    };
  }, []);

  function move(direction: number) {
    const region = viewport.current;
    if (!region) return;
    // 让冻结首列之外的可见内容保留一段重叠，便于跨列对照。
    const first = region.querySelector("thead th");
    const frozen = first && getComputedStyle(first).position === "sticky" ? first.clientWidth : 0;
    region.scrollBy({ left: direction * Math.max(1, (region.clientWidth - frozen) * 0.8),
      behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth" });
  }

  function edge(end: boolean) {
    const region = viewport.current;
    if (region) region.scrollLeft = end ? region.scrollWidth - region.clientWidth : 0;
  }

  const overflow = position.width < 100;
  const name = label ?? (overflow ? tableName ?? "表格内容" : undefined);
  return (
    <>
      {overflow && (
        <div role="group" aria-label={`${tableName ?? label ?? "表格"}横向浏览`}
          className="flex min-w-0 flex-wrap items-center gap-1 bg-muted/30 px-2 py-1 sm:gap-2 text-xs text-muted-foreground">
          <MoveHorizontal aria-hidden className="size-4 shrink-0" />
          <span className="hidden shrink-0 sm:inline">横向浏览</span>
          <div aria-hidden className="relative mx-1 h-1.5 min-w-6 flex-1 rounded-full bg-muted">
            <div className="absolute h-full rounded-full bg-primary/80"
              style={{ width: position.width + "%", left: position.left + "%" }} />
          </div>
          {[
            { title: "跳到首列", icon: ChevronsLeft, left: true, run: () => edge(false) },
            { title: "向左查看列", icon: ChevronLeft, left: true, run: () => move(-1) },
            { title: "向右查看列", icon: ChevronRight, left: false, run: () => move(1) },
            { title: "跳到末列", icon: ChevronsRight, left: false, run: () => edge(true) },
          ].map(({ title, icon: Icon, left, run }) => (
            <Button key={title} size="icon" variant="ghost" type="button" className="size-9 text-primary sm:size-8"
              aria-controls={id} aria-label={title} title={title}
              disabled={left ? position.left < 0.01 : position.left + position.width > 99.99} onClick={run}>
              <Icon aria-hidden />
            </Button>
          ))}
        </div>
      )}
      <div ref={viewport} id={id} aria-label={name} role={name ? "region" : undefined} tabIndex={name ? 0 : undefined}
        onKeyDown={event => {
          if (!overflow || event.target !== event.currentTarget || event.altKey || event.ctrlKey ||
            event.metaKey || event.shiftKey || !["Home", "End"].includes(event.key)) return;
          event.preventDefault();
          edge(event.key === "End");
        }}
        className={cn("relative w-full min-w-0 overflow-auto overscroll-x-contain",
          name && "focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ring",
          className)}>
        {children}
      </div>
    </>
  );
}
