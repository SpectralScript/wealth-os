"use client";

import { useEffect, useRef, useState, type Key, type ReactNode } from "react";

import { DataTable, type DataTableProps, type TableSort } from "@/components/ui/data-table";
import { TableCell, TableHead, TableRow } from "@/components/ui/table";
import { cn } from "@/lib/utils";

import { marketBoardFrozenColumn } from "./market-board-layout";
import { MarketBoardChoices, MarketBoardResultsBar } from "./market-board-controls";
import styles from "./market-board-layout.module.css";
import { formatMarketPercent, marketTone } from "./market-monitor-client";

export type MarketBoardColumn<Row, Id extends string = string> = DataTableProps<Row, Id>["columns"][number] & {
  id: Id;
  detail?: boolean;
  render: (row: Row) => ReactNode;
  cellClassName?: string | ((row: Row) => string | undefined);
};

export function MarketBoardTable<Row, Id extends string>({
  label, columns, rowKey, summary, columnView, info, renderPage, serverPage, controlledSort, initialSort, containerClassName, className, ...props
}: Omit<DataTableProps<Row, Id>, "aria-label" | "children" | "columns" | "density" | "scrollLabel" | "initialSort"> & {
  label: string;
  columns: readonly MarketBoardColumn<Row, Id>[];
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
    className: cn(index === 0 && `${marketBoardFrozenColumn} min-w-32 bg-muted sm:min-w-36`, column.className),
  }));
  const renderRow = (row: Row) => <TableRow key={rowKey(row)}>
    {visible.map(({ id, numeric, render, cellClassName }, index) => {
      const cellClass = typeof cellClassName === "function" ? cellClassName(row) : cellClassName;
      return index === 0
        ? <TableHead key={id} scope="row" className={cn(marketBoardFrozenColumn, "max-w-36 bg-card py-1 pr-1 align-middle sm:max-w-72", cellClass)}>{render(row)}</TableHead>
        : <TableCell key={id} numeric={numeric} className={cellClass}>{render(row)}</TableCell>;
    })}
  </TableRow>;

  return <>
    <MarketBoardResultsBar status={summary} actions={hasDetails || info ? <>
      {info}
      {hasDetails ? <MarketBoardChoices label="表格列视图" value={expanded ? "all" : "focus"}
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

export function MarketBoardChange({ value, children }: { value?: number | null; children?: ReactNode }) {
  return <span className={cn("inline-block rounded-sm px-1.5 py-0.5 whitespace-nowrap font-medium tabular-nums", marketTone(value ?? null),
    value != null && value > 0 && "bg-market-rise/10", value != null && value < 0 && "bg-market-fall/10")}>
    {children ?? formatMarketPercent(value ?? null)}
  </span>;
}
