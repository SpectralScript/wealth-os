"use client";

import { useRef, type ReactNode } from "react";

import { useListPagination } from "./data-table";
import { TablePagination } from "./table-pagination";

export function PagedItems<T>({ items, label, size = 10, initialIndex, children }: {
  items: readonly T[];
  label: string;
  size?: number;
  initialIndex?: number;
  children: (visible: readonly T[], offset: number) => ReactNode;
}) {
  const start = useRef<HTMLDivElement>(null);
  const initial = Math.max(1, Math.floor(size));
  const { pageSize, start: offset, props } = useListPagination(items.length, initial, undefined, initialIndex);
  if (items.length <= Math.min(initial, pageSize)) return children(items, 0);

  function focusList() {
    start.current?.focus({ preventScroll: true });
    start.current?.scrollIntoView?.({ block: "start" });
  }
  const visible = items.slice(offset, offset + pageSize);
  return (
    <div className="flex min-w-0 flex-col gap-3">
      <div ref={start} tabIndex={-1} role="group" aria-label={label}
        className="flex min-w-0 scroll-mt-28 flex-col gap-3 focus-visible:outline-offset-4 focus-visible:outline-ring">
        {children(visible, offset)}
      </div>
      <TablePagination label={label} {...props}
        onPageChange={(next) => { props.onPageChange(next); focusList(); }}
        onPageSizeChange={(next) => { props.onPageSizeChange(next); focusList(); }} />
    </div>
  );
}
