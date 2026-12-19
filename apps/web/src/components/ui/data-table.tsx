"use client";

import { ArrowDown, ArrowUp, ChevronsUpDown } from "lucide-react";
import { useMemo, useState, type ComponentProps, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Table, TableBody, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { defaultPageSizes, TablePagination } from "@/components/ui/table-pagination";
import { cn } from "@/lib/utils";

export type TableSortValue = number | string | boolean | null | undefined;
export type TableSortDirection = "ascending" | "descending";

export type TableSort<Id extends string | number = string | number> = { column: Id; direction: TableSortDirection };
type Column<Row, Id extends string> = {
  id?: Id;
  label: ReactNode;
  value?: (row: Row, index: number) => TableSortValue;
  className?: string;
  firstDirection?: TableSortDirection;
  numeric?: boolean;
  sortable?: boolean;
};

const collator = new Intl.Collator("zh-CN", { numeric: true, sensitivity: "base" });

function missing(value: TableSortValue) {
  return value == null || (typeof value === "number" && !Number.isFinite(value));
}

function compare(left: TableSortValue, right: TableSortValue, direction: TableSortDirection) {
  if (missing(left)) return missing(right) ? 0 : 1;
  if (missing(right)) return -1;
  const result = typeof left === "number" && typeof right === "number"
    ? left - right : collator.compare(String(left), String(right));
  return direction === "ascending" ? result : -result;
}

export function sortTableRows<Row>(rows: readonly Row[], value: (row: Row, index: number) => TableSortValue, direction: TableSortDirection) {
  return rows.map((row, index) => ({ row, value: value(row, index) }))
    .sort((a, b) => compare(a.value, b.value, direction)).map(({ row }) => row);
}

export function TableSortHead({ direction, onSort, children, ...props }: ComponentProps<typeof TableHead> & {
  direction?: TableSortDirection;
  onSort?: () => void;
}) {
  const Icon = direction === "ascending" ? ArrowUp : direction === "descending" ? ArrowDown : ChevronsUpDown;
  return <TableHead scope="col" aria-sort={direction} {...props}>
    {onSort ? <Button type="button" variant="ghost" size="sm"
      className={cn("-mx-1.5 h-8 gap-1 whitespace-nowrap px-1.5 text-xs", direction && "text-foreground")}
      onClick={onSort}>
      {children}<Icon aria-hidden="true" className={cn("size-3.5 shrink-0", !direction && "opacity-50")} />
    </Button> : children}
  </TableHead>;
}

export function useListPagination(total: number, initialSize: number, resetKey?: string, initialIndex = 0) {
  const [pageSize, setSize] = useState(initialSize);
  const { index: page, start, setPage } = useTablePager(total, pageSize, resetKey, undefined, undefined, initialIndex);
  return {
    start, pageSize, setPage, page,
    props: { total, page, pageSize, onPageChange: setPage, onPageSizeChange: (value: number) => {
      setSize(value);
      setPage(0);
    }, pageSizeOptions: [initialSize, ...defaultPageSizes] },
  };
}

export function useTablePager(total: number, pageSize: number | undefined, resetKey?: string, controlledPage?: number, onPageChange?: (page: number) => void, initialIndex = 0) {
  const [state, setState] = useState({ key: resetKey, page: pageSize ? Math.floor(initialIndex / pageSize) : 0 });
  const pages = pageSize ? Math.max(1, Math.ceil(total / pageSize)) : 1;
  const index = Math.max(0, Math.min(controlledPage ?? (state.key === resetKey ? state.page : 0), pages - 1));
  if (controlledPage == null && (state.key !== resetKey || state.page !== index)) {
    setState({ key: resetKey, page: index });
  }
  return {
    index,
    start: pageSize ? index * pageSize : 0,
    pages,
    setPage: (page: number) => {
      if (onPageChange) onPageChange(page);
      else setState({ key: resetKey, page });
    },
  };
}

export type DataTableProps<Row, Id extends string = string> = Omit<ComponentProps<typeof Table>, "children"> & {
  rows: readonly Row[];
  columns: readonly Column<Row, Id>[];
  children: (rows: readonly Row[], start: number) => ReactNode;
  pageSize?: number;
  showPagination?: boolean;
  pageSizeOptions?: readonly number[];
  controlledPageSize?: number;
  pageIndex?: number;
  onPageChange?: (page: number) => void;
  onPageSizeChange?: (size: number) => void;
  initialSort?: TableSort;
  controlledSort?: { value?: TableSort<Id>; onChange: (sort: TableSort<Id>) => void };
  serverPage?: {
    total: number;
    sort?: TableSort<Id>;
    onSortChange?: (sort: TableSort<Id>) => void;
    pending?: boolean;
  };
  resetKey?: string;
  headerClassName?: string;
  headerRowClassName?: string;
  bodyClassName?: string;
};

export function DataTable<Row, Id extends string = string>({
  rows, columns, children, pageSize, controlledPageSize, pageIndex, onPageChange, onPageSizeChange, initialSort, resetKey,
  controlledSort, serverPage, pageSizeOptions, showPagination, headerClassName, headerRowClassName, bodyClassName, ...props
}: DataTableProps<Row, Id>) {
  const [localSort, setLocalSort] = useState(initialSort);
  const sort = serverPage ? serverPage.sort : controlledSort ? controlledSort.value : localSort;
  const [selectedSize, setSelectedSize] = useState<number>();
  const size = controlledPageSize ?? selectedSize ?? pageSize;
  const total = serverPage?.total ?? rows.length;
  const pager = useTablePager(total, size, resetKey, pageIndex, onPageChange);
  const value = !serverPage && sort && columns.find((column, index) => (column.id ?? index) === sort.column)?.value;
  const ordered = useMemo(() => {
    if (!value || !sort) return rows;
    return sortTableRows(rows, value, sort.direction);
  }, [rows, sort, value]);
  return <>
    <Table {...props}>
      <TableHeader className={headerClassName}><TableRow className={headerRowClassName}>
        {columns.map(({ id, label, value, firstDirection, className, numeric, sortable }, index) => {
          const column = id ?? index;
          const direction = sort?.column === column ? sort.direction : undefined;
          const canSort = sortable !== false && (serverPage
            ? Boolean(serverPage.onSortChange) && id != null : Boolean(value) && (!controlledSort || id != null));
          return <TableSortHead key={column} className={className} numeric={numeric} direction={direction} onSort={canSort ? () => {
            const next = direction === "ascending" ? "descending" : direction === "descending" ? "ascending" :
              firstDirection ?? "ascending";
            if (serverPage && id != null) serverPage.onSortChange?.({ column: id, direction: next });
            else if (controlledSort && id != null) controlledSort.onChange({ column: id, direction: next });
            else setLocalSort({ column, direction: next });
            pager.setPage(0);
          } : undefined}>{label}</TableSortHead>;
        })}
      </TableRow></TableHeader>
      <TableBody className={bodyClassName}>{children(!serverPage && size ? ordered.slice(pager.start, pager.start + size) : ordered, pager.start)}</TableBody>
    </Table>
    {size && pageSize && total > (serverPage || showPagination ? 0 : Math.min(size, pageSize)) ? <TablePagination label={props["aria-label"]}
      page={pager.index} pageCount={pager.pages} pageSize={size} total={total} disabled={serverPage?.pending}
      pageSizeOptions={pageSizeOptions ?? [pageSize, ...defaultPageSizes]}
      onPageChange={pager.setPage} onPageSizeChange={(serverPage || controlledPageSize != null) && !onPageSizeChange ? undefined : (next) => {
        if (onPageSizeChange) onPageSizeChange(next);
        else { setSelectedSize(next); pager.setPage(0); }
      }} /> : null}
  </>;
}
