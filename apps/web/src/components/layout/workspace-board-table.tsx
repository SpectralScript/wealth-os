"use client";

import { useEffect, useRef, useState, type Key, type ReactNode } from "react";

import { DataTable, type DataTableProps, type TableSort } from "@/components/ui/data-table";
import { TableCell, TableHead, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";

import { WorkspaceBoardChoices, WorkspaceBoardResultsBar } from "./workspace-board-controls";
import styles from "./workspace-board-layout.module.css";

export function WorkspaceBoardDelta({ value, children }: { value?: number | null; children: ReactNode }) {
  return <span className={cn("inline-block whitespace-nowrap rounded-sm px-1.5 py-0.5 font-medium tabular-nums",
    value != null && value > 0 ? "bg-market-rise/10 text-market-rise"
      : value != null && value < 0 ? "bg-market-fall/10 text-market-fall" : "text-muted-foreground")}>
    {children}
  </span>;
}

export type WorkspaceBoardColumn<Row, Id extends string = string> = DataTableProps<Row, Id>["columns"][number] & {
  id: Id;
  detail?: boolean;
  render: (row: Row) => ReactNode;
  cellClassName?: string | ((row: Row) => string | undefined);
};

export function WorkspaceBoardTable<Row, Id extends string>({
  label, columns, rowKey, summary, columnView, info, renderPage, serverPage, controlledSort, initialSort, containerClassName, className, ...props
}: Omit<DataTableProps<Row, Id>, "aria-label" | "children" | "columns" | "density" | "scrollLabel" | "initialSort"> & {
  label: string;
  columns: readonly WorkspaceBoardColumn<Row, Id>[];
  rowKey: (row: Row) => Key;
  summary?: ReactNode;
  info?: ReactNode;
  columnView?: { expanded: boolean; onChange: (expanded: boolean) => void };
  initialSort?: TableSort<Id>;
  renderPage?: (rows: readonly Row[], renderRow: (row: Row) => ReactNode) => ReactNode;
}) {
  const [localExpanded, setLocalExpanded] = useState(false);
  const expanded = columnView?.expanded ?? localExpanded;
  const [localSort, setLocalSort] = useState(initialSort);
  const table = useRef<HTMLTableElement>(null);
  const sortState = controlledSort ?? { value: localSort, onChange: setLocalSort };
  const sort = serverPage ? serverPage.sort : sortState.value;
  useEffect(() => {
    if (table.current?.parentElement) table.current.parentElement.scrollTop = 0;
  }, [props.pageIndex, props.resetKey, sort?.column, sort?.direction]);
  const hasDetails = columns.some((column) => column.detail);
  const visible = columns.filter((column) => expanded || !column.detail || column.id === sort?.column);
  const headings = visible.map((column, index) => ({
    ...column,
    className: cn(index === 0 && `${styles.frozenName} min-w-32 bg-muted sm:min-w-36`, column.className),
  }));
  const renderRow = (row: Row) => <TableRow key={rowKey(row)}>
    {visible.map(({ id, numeric, render, cellClassName }, index) => {
      const cellClass = typeof cellClassName === "function" ? cellClassName(row) : cellClassName;
      return index === 0
        ? <TableHead key={id} scope="row" className={cn(styles.frozenName, "max-w-36 bg-card py-1 pr-1 align-middle sm:max-w-72", cellClass)}>{render(row)}</TableHead>
        : <TableCell key={id} numeric={numeric} className={cellClass}>{render(row)}</TableCell>;
    })}
  </TableRow>;

  return <>
    <WorkspaceBoardResultsBar status={summary} actions={hasDetails || info ? <>
      {info}
      {hasDetails ? <WorkspaceBoardChoices label="表格列视图" value={expanded ? "all" : "focus"}
        options={[{ value: "focus", label: "重点列" }, { value: "all", label: "全部列" }]}
        onChange={(value) => (columnView?.onChange ?? setLocalExpanded)(value === "all")} /> : null}
    </> : undefined} />
    <DataTable {...props} ref={table} aria-label={label} scrollLabel={`滚动查看${label}`} density="compact" columns={headings}
      className={cn(styles.catalogTable, "min-w-full", className)} containerClassName={cn("max-h-[35rem]", containerClassName)}
      headerClassName="sticky top-0 z-10 bg-muted" serverPage={serverPage} controlledSort={sortState}>
      {(rows) => renderPage ? renderPage(rows, renderRow) : rows.map(renderRow)}
    </DataTable>
  </>;
}
