import type { OpenApiSchemas } from "@/types/openapi.generated";

export type StockListingBoard = OpenApiSchemas["StockListingBoard"];

const exchangeNames = {
  SH: "上交所", SS: "上交所", SZ: "深交所", BJ: "北交所",
  CSI: "中证", SI: "申万", WI: "Wind",
} as const;

const boardNames: Partial<Record<StockListingBoard, string>> = {
  main: "主板", chinext: "创业板", star: "科创板", beijing: "北交所",
};

export function marketVenueLabel(symbol: string): string | undefined {
  const venue = symbol.toUpperCase().split(".").at(-1);
  return venue && Object.hasOwn(exchangeNames, venue) ? exchangeNames[venue as keyof typeof exchangeNames] : undefined;
}

export function stockBoardLabel(board?: StockListingBoard | null): string | undefined {
  return board ? boardNames[board] : undefined;
}

export function stockListingLabel(symbol: string, board?: StockListingBoard | null): string {
  const exchange = marketVenueLabel(symbol);
  const listing = stockBoardLabel(board);
  return exchange && listing && exchange !== listing ? `${exchange} · ${listing}` : exchange ?? listing ?? "";
}
