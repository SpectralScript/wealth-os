import type { OpenApiSchemas } from "@/types/openapi.generated";

export type BoardIndex = OpenApiSchemas["BoardIndexRead"];

export type SectorBoardTarget = {
  kind: "board"; boardKind: "industry" | "theme"; name: string; symbol: string; listing_board?: never;
  index?: BoardIndex | null;
};

export type CalculatedBoardIndexTarget = {
  kind: "board-index"; board: SectorBoardTarget; name: string; symbol: string; listing_board?: never;
};

export function boardChartTarget(board: SectorBoardTarget, index: BoardIndex) {
  const details = { symbol: index.symbol, name: board.name, board: { ...board, index } };
  return index.kind === "published" ? { ...details, kind: "index" } as const : { ...details, kind: "board-index" } as const;
}
