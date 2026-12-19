"use client";

import { useQueries, useQuery } from "@tanstack/react-query";
import { useSession } from "@/features/auth/session-context";

import { useStockGroups } from "@/features/market/market-stock-group-state";
import { getJson } from "@/lib/api/core";
import { fetchActualPortfolios } from "@/lib/api/portfolio-opening";
import type { OpenApiSchemas } from "@/types/openapi.generated";
import { stockSymbol } from "./context";

export function useRelations() {
  const { user, accessToken } = useSession();

  const lists = useStockGroups(true);
  const books = useQuery({
    queryKey: ["signal-books", user?.id],
    queryFn: ({ signal }) => fetchActualPortfolios(accessToken!, signal),
    enabled: Boolean(user && accessToken),
    staleTime: 60000,
    retry: false,
  });
  const positions = useQueries({
    queries: (books.isSuccess ? books.data : []).map((book) => ({
      queryKey: ["signal-positions", user?.id, book.id],
      queryFn: ({ signal }: { signal: AbortSignal }) =>
        getJson<OpenApiSchemas["PositionRead"][]>(
          "/api/v1/portfolios/" + encodeURIComponent(book.id) + "/positions",
          accessToken!,
          signal,
        ),
      enabled: Boolean(user && accessToken),
      staleTime: 60000,
      retry: false as const,
    })),
  });
  const watched = new Set([
    ...(lists.isSuccess
      ? lists.data.flatMap((l) =>
          l.items.filter((i) => ["CN", "CN_A"].includes(i.market.toUpperCase())).map((i) => stockSymbol(i.symbol)),
        )
      : []),
  ]);
  const held = new Set(
    positions.flatMap((q) =>
      q.isSuccess ? q.data.filter((p) => Number(p.quantity) > 0).map((p) => stockSymbol(p.symbol)) : [],
    ),
  );
  const queries = [lists, books, ...positions];
  return {
    pending: queries.some((q) => q.isPending),
    failed: queries.some((q) => q.isError),
    retry: () =>
      queries.forEach((q) => {
        if (q.isError) void q.refetch();
      }),
    tags: (symbol: string) =>
      [held.has(stockSymbol(symbol)) && "当前持仓", watched.has(stockSymbol(symbol)) && "自选"]
        .filter(Boolean)
        .join(" · "),
  };
}
