"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Star } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { marketBoardSection, marketIndexSections, marketWatchlistPage, marketWorkspaces } from "@/components/layout/main-navigation";
import { PageHeader } from "@/components/layout/page-header";
import { PageStack } from "@/components/layout/page-layout";
import { ApiErrorAlert } from "@/components/ui/api-error";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { useTablePager } from "@/components/ui/data-table";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { useNotifications } from "@/components/ui/notification";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { PagePagination } from "@/components/ui/table-pagination";
import { Tabs, TabsContent } from "@/components/ui/tabs";
import { useSession } from "@/features/auth/session-context";
import { ApiClientError } from "@/lib/api/core";
import { updateWatchlist, watchlistStockSymbol, type MarketFavorite, type StockWatchlist, type StockWatchlistMember } from "@/lib/api/watchlists";

import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import { MarketFavoriteButton, useMarketFavorites } from "./market-favorite-action";
import { MarketPageQuoteCell, marketPageQuoteKey, pageQuoteTarget, useMarketPageQuotes } from "./market-page-quotes";
import { cacheStockGroup, stockGroupKey, useStockGroups } from "./market-stock-group-state";
import { MarketWorkspaceTabs } from "./market-workspace-layout";

type LegacyFavorite = {
  kind: "stock" | "other";
  name: string;
  symbol: string;
  item: StockWatchlistMember;
};
type VisibleMarketFavorite = MarketFavorite & { kind: Exclude<MarketFavorite["kind"], "market-board"> };
type FavoriteRow = LegacyFavorite | VisibleMarketFavorite;
const labels: Record<FavoriteRow["kind"], string> = {
  stock: "股票", fund: "场内基金", index: "指数", industry: "行业板块", theme: "题材板块",
  "stock-group": "自定义板块", "equal-weight": "全市场等权指数", other: "其他",
};
const views = [
  { value: "all", label: "全部" }, { value: "security", label: "证券" },
  { value: "index", label: "指数" }, { value: "collection", label: "板块" },
] as const;
type View = typeof views[number]["value"];
const categories: Record<FavoriteRow["kind"], Exclude<View, "all">> = {
  stock: "security", fund: "security", other: "security",
  index: "index", "equal-weight": "index",
  industry: "collection", theme: "collection", "stock-group": "collection",
};
const pageSize = 20;

function existingStockFavorites(group?: StockWatchlist) {
  const items = new Map<string, LegacyFavorite>();
  for (const item of group?.items ?? []) {
    const symbol = watchlistStockSymbol(item);
    const key = symbol ?? item.id;
    if (!items.has(key) || item.display_name) {
      items.set(key, { kind: symbol ? "stock" : "other", name: item.display_name ?? item.symbol, symbol: symbol ?? item.symbol, item });
    }
  }
  return [...items.values()];
}

function quoteTarget(row: FavoriteRow) {
  switch (row.kind) {
    case "stock": case "fund": case "index": return pageQuoteTarget(row.kind, row.symbol);
    case "industry": case "theme": return pageQuoteTarget("index", row.symbol);
    default: return null;
  }
}

export function MarketFavoritesWorkspace() {
  const { accessToken, user } = useSession();
  const { notify } = useNotifications();
  const client = useQueryClient();
  const details = useInstrumentMarketDialog();
  const stockGroups = useStockGroups(true);
  const favorites = useMarketFavorites();
  const group = stockGroups.data?.find((item) => item.is_default);
  const account = user?.id ?? "anonymous";
  const [view, setView] = useState<View>("all");
  const visibleFavorites = favorites.data?.filter((row): row is VisibleMarketFavorite => row.kind !== "market-board") ?? [];
  const rows = [...existingStockFavorites(group), ...visibleFavorites]
    .filter((row) => view === "all" || categories[row.kind] === view)
    .sort((left, right) => Date.parse("item" in right ? right.item.created_at : right.created_at)
      - Date.parse("item" in left ? left.item.created_at : left.created_at));
  const pager = useTablePager(rows.length, pageSize, view);
  const shown = rows.slice(pager.start, pager.start + pageSize);
  const quotes = useMarketPageQuotes(shown.flatMap((row) => quoteTarget(row) ?? []));
  const removeStock = useMutation({
    scope: { id: `market-default-stock-group:${account}` },
    mutationFn: (row: LegacyFavorite) => updateWatchlist(accessToken!, group!.id, {
      remove_item_ids: row.kind === "stock"
        ? group!.items.filter((item) => watchlistStockSymbol(item) === row.symbol).map((item) => item.id)
        : [row.item.id],
    }),
    onSuccess: async (saved) => {
      await client.cancelQueries({ queryKey: stockGroupKey(account), exact: true });
      cacheStockGroup(client, account, saved);
    },
    onError: (error) => {
      notify({ message: error instanceof ApiClientError ? error.message : "自选更新失败，请重试。", variant: "error" });
    },
  });

  function open(row: FavoriteRow) {
    const { kind, symbol, name } = row;
    if (kind === "other") return;
    if (kind === "industry" || kind === "theme") {
      details?.open({ kind: "board", symbol, name, boardKind: kind });
    } else if (kind === "stock-group") {
      details?.open({ kind, symbol, name }, "chart");
    } else {
      details?.open({ kind, symbol, name });
    }
  }

  const loading = stockGroups.isPending || favorites.isPending;
  const partial = stockGroups.isError || favorites.isError;
  return <PageStack>
    <PageHeader title={marketWatchlistPage.label}
      actionItems={[{ href: marketWorkspaces.instruments.href, label: `查看${marketWorkspaces.instruments.label}`, variant: "outline" },
        { href: marketWorkspaces.indices.href, label: `查看${marketWorkspaces.indices.label}`, variant: "outline" }]} />
    <Tabs value={view} activationMode="manual" onValueChange={(value) => setView(value as View)}>
      <MarketWorkspaceTabs label="自选分类" views={views} />
      <TabsContent value={view} className="mt-3">
        <Card density="compact"><CardContent className="grid gap-3">
          {stockGroups.isError ? <ApiErrorAlert error={stockGroups.error} onRetry={() => void stockGroups.refetch()} /> : null}
          {favorites.isError ? <ApiErrorAlert error={favorites.error} onRetry={() => void favorites.refetch()} /> : null}
          {loading ? <LoadingState inline>正在读取自选</LoadingState> : null}
          {!rows.length && !loading && !partial ? <EmptyState title="此分类暂无自选"
            actionItems={view === "security" ? [{ label: `查看${marketWorkspaces.instruments.label}`, href: marketWorkspaces.instruments.href }]
              : view === "collection" ? [{ label: "查看行业板块", href: marketIndexSections.industries.href },
                { label: "查看题材板块", href: marketIndexSections.themes.href }]
                : [{ label: `查看${marketBoardSection.label}`, href: marketBoardSection.href }]}>
            在行情详情或板块列表点亮星标后，可在这里跟踪。
          </EmptyState> : null}
          {shown.length ? <>
            <Table aria-label="自选对象" scrollLabel="自选对象表格滚动区" density="compact" className="min-w-[24rem]">
              <TableHeader><TableRow>
                <TableHead scope="col">名称</TableHead><TableHead scope="col" numeric>最新价或点位 / 涨跌幅</TableHead>
                <TableHead scope="col">类型</TableHead><TableHead scope="col" className="text-right">自选</TableHead>
              </TableRow></TableHeader>
              <TableBody>{shown.map((row) => {
                const target = quoteTarget(row);
                const href = row.kind === "other" ? `${marketWorkspaces.instruments.href}?q=${encodeURIComponent(row.symbol)}` : null;
                return <TableRow key={`${row.kind}:${"item" in row ? row.item.id : row.symbol}`}>
                  <TableHead scope="row" className="min-w-24">
                    <Button asChild={Boolean(href)} variant="link" size="sm" className="h-auto whitespace-normal p-0 text-left"
                      onClick={href ? undefined : () => open(row)}>
                      {href ? <Link href={href}>{row.name}</Link> : row.name}
                    </Button>
                    {row.kind !== "stock-group" && row.name !== row.symbol
                      ? <span className="block text-xs text-muted-foreground">{row.symbol}</span> : null}
                  </TableHead>
                  <MarketPageQuoteCell quote={target ? quotes[marketPageQuoteKey(target.kind, target.symbol)] : undefined} fund={target?.kind === "fund"} />
                  <TableCell className="text-xs">{labels[row.kind]}</TableCell>
                  <TableCell className="text-right">
                    {"item" in row ? <Button type="button" size="icon" variant="ghost" className="size-7 text-primary"
                      aria-label={`移出自选 · ${row.name}`} title="移出自选" disabled={removeStock.isPending}
                      onClick={() => removeStock.mutate(row)}><Star className="fill-current" aria-hidden="true" /></Button>
                      : <MarketFavoriteButton target={row} iconOnly />}
                  </TableCell>
                </TableRow>;
              })}</TableBody>
            </Table>
            <PagePagination label="自选对象" page={pager.index} hasNext={pager.index + 1 < pager.pages}
              description={`第 ${pager.index + 1} 页，共 ${rows.length} 项`} onPageChange={pager.setPage} />
          </> : null}
        </CardContent></Card>
      </TabsContent>
    </Tabs>
  </PageStack>;
}
