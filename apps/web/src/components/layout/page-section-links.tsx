import Link from "next/link";

import { cn } from "@/lib/utils";

export function PageSectionLinks({ label, items, activeHref }: {
  label: string;
  items: readonly { href: string; label: string }[];
  activeHref?: string;
}) {
  return (
    <nav aria-label={label} className="min-w-0 border-b">
      <ul className="flex min-w-0 flex-wrap items-center gap-x-1 gap-y-1 pb-2">
        {items.map((item) => {
          const active = item.href === activeHref;
          const className = cn(
            "inline-flex min-h-9 items-center rounded-md px-3 text-sm font-medium leading-snug transition-colors focus-visible:outline-2 focus-visible:outline-ring",
            active ? "bg-primary/10 text-primary" : "text-muted-foreground hover:bg-muted hover:text-foreground",
          );
          return <li key={item.href}>{item.href.startsWith("#")
            ? <a className={className} href={item.href}>{item.label}</a>
            : <Link aria-current={active ? "page" : undefined} className={className} href={item.href}>{item.label}</Link>}
          </li>;
        })}
      </ul>
    </nav>
  );
}
