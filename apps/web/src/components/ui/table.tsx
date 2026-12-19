import * as React from "react"

import { TableScrollRegion } from "./table-scroll-region"
import { cn } from "@/lib/utils"

const Table = React.forwardRef<
  HTMLTableElement,
  React.HTMLAttributes<HTMLTableElement> & { containerClassName?: string; scrollLabel?: string; density?: "default" | "compact" }
>(({ className, containerClassName, scrollLabel, density = "default", ...props }, ref) => (
  <TableScrollRegion label={scrollLabel} tableName={props["aria-label"]} className={containerClassName}>
    <table
      ref={ref}
      data-slot="data-table"
      data-density={density}
      className={cn("w-full caption-bottom text-sm tabular-nums", className)}
      {...props}
    />
  </TableScrollRegion>
))
Table.displayName = "Table"

const TableHeader = React.forwardRef<
  HTMLTableSectionElement,
  React.HTMLAttributes<HTMLTableSectionElement>
>(({ className, ...props }, ref) => (
  <thead ref={ref} className={cn("bg-muted/75 [&_tr]:border-b", className)} {...props} />
))
TableHeader.displayName = "TableHeader"

const TableBody = React.forwardRef<
  HTMLTableSectionElement,
  React.HTMLAttributes<HTMLTableSectionElement>
>(({ className, ...props }, ref) => (
  <tbody
    ref={ref}
    className={cn("[&_tr:last-child]:border-0", className)}
    {...props}
  />
))
TableBody.displayName = "TableBody"

const TableFooter = React.forwardRef<
  HTMLTableSectionElement,
  React.HTMLAttributes<HTMLTableSectionElement>
>(({ className, ...props }, ref) => (
  <tfoot
    ref={ref}
    className={cn(
      "border-t bg-muted/50 font-medium [&>tr]:last:border-b-0",
      className
    )}
    {...props}
  />
))
TableFooter.displayName = "TableFooter"

const TableRow = React.forwardRef<
  HTMLTableRowElement,
  React.HTMLAttributes<HTMLTableRowElement>
>(({ className, ...props }, ref) => (
  <tr
    ref={ref}
    className={cn(
      "border-b border-border/80 transition-colors hover:bg-accent/50 data-[state=selected]:bg-accent",
      className
    )}
    {...props}
  />
))
TableRow.displayName = "TableRow"

const TableHead = React.forwardRef<
  HTMLTableCellElement,
  React.ThHTMLAttributes<HTMLTableCellElement> & { numeric?: boolean }
>(({ className, numeric, ...props }, ref) => (
  <th
    ref={ref}
    data-slot="table-head"
    className={cn(
      "text-left align-middle text-xs font-semibold leading-snug text-muted-foreground [&:has([role=checkbox])]:pr-0",
      numeric && "whitespace-nowrap text-right",
      className
    )}
    {...props}
  />
))
TableHead.displayName = "TableHead"

type TableColumn = string | { label: string; numeric?: boolean; className?: string }

function TableColumns({ columns }: { columns: readonly TableColumn[] }) {
  return (
    <TableHeader>
      <TableRow>
        {columns.map((column, index) => {
          const { label, numeric, className } = typeof column === "string" ? { label: column } : column
          return <TableHead key={`${index}-${label}`} scope="col" numeric={numeric} className={className}>{label}</TableHead>
        })}
      </TableRow>
    </TableHeader>
  )
}

const TableCell = React.forwardRef<
  HTMLTableCellElement,
  React.TdHTMLAttributes<HTMLTableCellElement> & { numeric?: boolean }
>(({ className, numeric, ...props }, ref) => (
  <td
    ref={ref}
    data-slot="table-cell"
    className={cn("align-middle [&:has([role=checkbox])]:pr-0", numeric && "whitespace-nowrap text-right tabular-nums", className)}
    {...props}
  />
))
TableCell.displayName = "TableCell"

const TableCaption = React.forwardRef<
  HTMLTableCaptionElement,
  React.HTMLAttributes<HTMLTableCaptionElement>
>(({ className, ...props }, ref) => (
  <caption
    ref={ref}
    className={cn("mt-4 text-sm text-muted-foreground", className)}
    {...props}
  />
))
TableCaption.displayName = "TableCaption"

export {
  Table,
  TableHeader,
  TableBody,
  TableFooter,
  TableHead,
  TableRow,
  TableCell,
  TableCaption,
  TableColumns,
}
