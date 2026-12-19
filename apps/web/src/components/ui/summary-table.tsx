"use client";

import type { ReactNode } from "react";

import { cn } from "@/lib/utils";
import { PagedItems } from "./paged-items";
import { Table, TableBody, TableCell, TableColumns, TableRow } from "./table";

const fieldWidths = {
  1: "max-xl:col-span-1",
  2: "max-xl:col-span-2",
  3: "max-xl:col-span-3",
  4: "max-xl:col-span-full",
};

export function SummaryTable({
  title,
  headers,
  rows,
  numeric = [],
  compact = false,
  mobileColumns,
  fieldSpans,
}: {
  title: string;
  headers: readonly string[];
  rows: readonly (readonly ReactNode[])[];
  numeric?: readonly number[];
  compact?: boolean;
  mobileColumns?: number;
  fieldSpans?: readonly (keyof typeof fieldWidths)[];
}) {
  const columnClass = (index: number) => {
    if (!mobileColumns) return undefined;
    return index >= mobileColumns ? "max-lg:hidden" : "max-lg:min-w-0 max-lg:px-1.5 max-lg:[overflow-wrap:anywhere]";
  };
  return (
    <PagedItems items={rows} label={title}>{(visible) => (
      <Table
        aria-label={title}
        scrollLabel={title}
        className={cn(
          compact
            ? "[&_td]:h-11 [&_th]:h-11 xl:text-[0.9375rem] xl:[&_th]:text-sm"
            : headers.length >= 5
              ? "min-w-[44rem]"
              : undefined,
          fieldSpans && "max-xl:block max-xl:min-w-0 max-xl:[&_thead]:sr-only",
        )}
        density={compact ? "compact" : "default"}
      >
        <TableColumns columns={headers.map((label, index) => ({
          label, numeric: numeric.includes(index), className: columnClass(index) ?? "whitespace-nowrap",
        }))} />
        <TableBody className={fieldSpans && "max-xl:block"}>
          {visible.length ? (
            visible.map((row, i) => (
              <TableRow key={i} className={fieldSpans && "max-xl:grid max-xl:grid-cols-4 max-xl:gap-x-3 max-xl:gap-y-2 max-xl:py-2"}>
                {row.map((v, j) => (
                  <TableCell key={headers[j]} numeric={numeric.includes(j)} className={cn(
                    columnClass(j),
                    fieldSpans && "max-xl:min-w-0 max-xl:whitespace-normal max-xl:p-0 max-xl:text-left max-xl:[overflow-wrap:anywhere]",
                    fieldSpans && fieldWidths[fieldSpans[j] ?? 2],
                  )}>
                    {fieldSpans && <span aria-hidden className="mb-1 block text-xs text-muted-foreground xl:hidden">{headers[j]}</span>}
                    {v ?? "—"}
                  </TableCell>
                ))}
              </TableRow>
            ))
          ) : (
            <TableRow>
              <TableCell colSpan={headers.length}>暂无记录</TableCell>
            </TableRow>
          )}
        </TableBody>
      </Table>
    )}</PagedItems>
  );
}
