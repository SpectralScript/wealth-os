import Link from "next/link";
import type { ReactNode } from "react";

import { tabItemClasses, tabListClasses } from "@/components/ui/tab-styles";
import { cn } from "@/lib/utils";

export function PageSectionLinks({ label, items, activeHref, onNavigate, variant = "sections", className }: {
  label: string;
  items: readonly { href: string; label: string; icon?: ReactNode }[];
  activeHref?: string;
  onNavigate?: (href: string) => boolean;
  variant?: "sections" | "tabs";
  className?: string;
}) {
  const tabNavigation = variant === "tabs";
  return (
    <nav aria-label={label} className={cn("min-w-0", className)} data-tab-level={tabNavigation ? 1 : undefined}>
      <ul className={tabNavigation ? tabListClasses(1) : "flex min-w-0 flex-wrap items-center gap-x-4 gap-y-1"}>
        {items.map((item) => {
          const active = item.href === activeHref;
          const className = tabNavigation ? tabItemClasses(1) : cn(
            "inline-flex min-h-8 items-center rounded-sm text-xs font-medium text-muted-foreground underline-offset-4 hover:text-foreground hover:underline focus-visible:outline-2 focus-visible:outline-ring",
            active && "text-primary",
          );
          return <li key={item.href} className="min-w-0">{item.href.startsWith("#")
            ? <a className={className} href={item.href}>{item.icon}{item.label}</a>
            : <Link aria-current={active ? "page" : undefined} data-state={active ? "active" : undefined} className={className} href={item.href}
              onNavigate={onNavigate ? (event) => { if (onNavigate(item.href)) event.preventDefault(); } : undefined}>{item.icon}{item.label}</Link>}
          </li>;
        })}
      </ul>
    </nav>
  );
}
