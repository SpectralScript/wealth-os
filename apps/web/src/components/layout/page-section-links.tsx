import Link from "next/link";
import type { ReactNode } from "react";

import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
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
  const navigation = (
    <nav aria-label={label} className={cn("min-w-0", className)} data-tab-level={tabNavigation ? 1 : undefined}>
      <ul className={tabNavigation ? tabListClasses(1) : "flex min-w-0 flex-wrap items-center gap-2"}>
        {items.map((item) => {
          const active = item.href === activeHref;
          const className = tabNavigation ? tabItemClasses(1) : cn(
            buttonVariants({ variant: active ? "secondary" : "outline", size: "sm" }),
            "h-auto min-h-9 max-w-full whitespace-normal break-words",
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
  if (tabNavigation) return navigation;
  return <Card variant="flat" density="compact"><CardContent>{navigation}</CardContent></Card>;
}
