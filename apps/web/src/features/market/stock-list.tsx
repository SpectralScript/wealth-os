"use client";

import { useState, type ComponentProps } from "react";

import { WorkspaceBoardTable, type WorkspaceBoardColumn } from "@/components/layout/workspace-board-table";
import type { TableSort } from "@/components/ui/data-table";

import { canReadEquityQuote, StockMetricValue, StockSnapshotStatus, useStockColumns, useStockSnapshot } from "./stock-columns";
import { marketVenueLabel, stockBoardLabel, type StockListingBoard } from "./stock-listing";

type StockListProps<Row> = Omit<ComponentProps<typeof WorkspaceBoardTable<Row, string>>, "columnView" | "controlledSort"> & {
  scope: string;
  fixedIds?: readonly string[];
  symbol?: (row: Row) => string | undefined;
  board?: (row: Row) => StockListingBoard | null | undefined;
  /** 未传时使用最新日线，历史列表缺少日期时显式传 null。 */
  tradeDate?: string | null;
};

export function StockList<Row>({ scope, columns, fixedIds = [], symbol, board, tradeDate, info, initialSort, ...props }: StockListProps<Row>) {
  const [sort, setSort] = useState<TableSort<string> | undefined>(initialSort);
  const locked = new Set([columns[0]?.id, ...fixedIds, props.serverPage?.sort?.column]);
  const excluded = new Set(columns.map(column => column.label).filter(label => typeof label === "string"));
  const business = columns.flatMap(column => locked.has(column.id) || typeof column.label !== "string"
    ? [] : [{ id: `biz:${column.id}`, label: column.label, detail: column.detail }]);
  const basic: WorkspaceBoardColumn<Row>[] = [];
  function addBasic(id: string, label: string, value: (row: Row) => string | undefined) {
    if (!excluded.has(label)) basic.push({ id, label, value, sortable: !props.serverPage, render: row => value(row) ?? "—" });
  }
  if (symbol) {
    addBasic("stock:code", "股票代码", symbol);
    addBasic("stock:venue", "交易所", row => marketVenueLabel(symbol(row) ?? ""));
  }
  if (board) addBasic("stock:board", "上市板块", row => stockBoardLabel(board(row)));

  const fields = useStockColumns({
    scope, label: props.label, excluded, daily: Boolean(symbol) && tradeDate !== null,
    initial: business.filter(field => !field.detail).map(field => field.id),
    sections: [
      { label: "业务字段", metrics: business },
      { label: "基础信息", metrics: basic.map(({ id, label }) => ({ id, label: String(label) })) },
    ],
  });
  const code = (row: Row) => symbol?.(row)?.trim().toUpperCase().replace(/\.SS$/, ".SH") ?? "";
  const symbols = fields.include ? [...new Set(props.rows.map(code).filter(canReadEquityQuote))].sort() : [];
  const overflow = symbols.length > 8000;
  const snapshot = useStockSnapshot(overflow ? [] : symbols, fields.include, tradeDate ?? undefined);
  const visible = columns.filter(column => locked.has(column.id) || typeof column.label !== "string"
    || fields.selected.has(`biz:${column.id}`)).map(column => ({ ...column, detail: false }));
  const result: WorkspaceBoardColumn<Row>[] = [...visible, ...basic.filter(column => fields.selected.has(column.id))];
  for (const { id, label, format } of fields.metrics) {
    if (id === "weight") continue;
    const value = (row: Row) => snapshot.data?.items?.[code(row)]?.[id];
    result.push({ id: `daily:${id}`, label, numeric: true, firstDirection: "descending", sortable: !props.serverPage,
      value, render: row => <StockMetricValue value={value(row)} format={format} /> });
  }
  return <>
    {overflow ? <p role="status">请将股票范围缩小至 8,000 只以内再查看日线指标。</p>
      : fields.include && !symbols.length ? <p role="status" className="text-xs text-muted-foreground">当前列表没有可读取日线指标的 A 股。</p>
        : <StockSnapshotStatus data={snapshot.data} fetching={snapshot.isFetching} failed={snapshot.isError}
            retry={() => void snapshot.refetch()} />}
    <WorkspaceBoardTable<Row, string> {...props} columns={result} info={<>{info}{fields.menu}</>}
      controlledSort={{ value: result.some(column => column.id === sort?.column) ? sort : undefined, onChange: setSort }} />
  </>;
}
