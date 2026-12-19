"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Pencil, Plus, Trash2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { useSession } from "@/features/auth/session-context";
import { DataPlatformErrorState } from "@/features/data-platform/data-platform-presenters";
import type { HistoryDataset } from "@/features/metrics/metric-history";
import { deleteWatchlist, readWatchlistConstituents, readWatchlistMarketStructure, watchlistStockSymbol, type StockWatchlist } from "@/lib/api/watchlists";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import { useInstrumentMarketDialog } from "./instrument-market-dialog";
import { MarketFavoriteButton, marketFavoriteKey } from "./market-favorite-action";
import { MarketStockGroupEditor } from "./market-stock-group-editor";
import { cacheStockGroup, invalidateStockGroupMarket, stockGroupKey, useStockGroups } from "./market-stock-group-state";
import { SectorPeriodSelect, SectorTable } from "./market-structure-panel";
import { MarketBoardHeader, MarketBoardNotice } from "./market-board-layout";
import { useMarketQuery } from "./market-workspace-layout";
import { SectorRotationComparison } from "./sector-rotation-comparison";

type Sector = OpenApiSchemas["SectorStructureRead"];
type Structure = OpenApiSchemas["StockGroupStructureRead"];
type GroupDialog = { mode: "create" } | { mode: "edit" | "delete"; group: StockWatchlist };

function groupHistory(row: Sector, market?: Structure): HistoryDataset {
  return {
    name: row.name, description: "按分组当前成分回看的收益、广度和组内排名。", frequency: "日线",
    points: (market?.comparison_dates ?? []).map((date, i) => ({ date, values: {
      ...market?.breadth_history?.[row.symbol]?.[date],
      ...Object.fromEntries(Object.entries(row.comparison?.absolute ?? {}).map(([days, values]) => [`absolute${days}`, values[i] ?? null])),
      ...Object.fromEntries(Object.entries(row.comparison?.relative ?? {}).map(([days, values]) => [`relative${days}`, values[i] ?? null])),
      rank: row.comparison?.ranks[i] ?? null,
    } })),
  };
}

export function MarketStockGroups({ active }: { active: boolean }) {
  const { accessToken, user } = useSession();
  const client = useQueryClient();
  const details = useInstrumentMarketDialog();
  const location = useMarketQuery();
  const linkedGroup = location.get("group");
  const linkedMember = location.get("member");
  const openedLink = useRef<string | undefined>(undefined);
  const opener = useRef<HTMLElement | null>(null);
  const createRef = useRef<HTMLButtonElement>(null);
  const [period, setPeriod] = useState("20");
  const [dialog, setDialog] = useState<GroupDialog>();
  const account = user?.id ?? "anonymous";
  const listKey = stockGroupKey(account);
  const groups = useStockGroups(active);
  const customGroups = groups.data?.filter((group) => !group.is_default);
  const specs = customGroups?.map((group) => [group.id, group.name, group.items.map(watchlistStockSymbol).filter(Boolean).sort()]);
  const market = useQuery({
    queryKey: ["market-stock-group-structure", account, specs],
    queryFn: ({ signal }) => readWatchlistMarketStructure(accessToken!, signal),
    enabled: active && Boolean(accessToken && customGroups?.length), staleTime: 60_000, retry: false,
  });
  const editId = dialog?.mode === "edit" ? dialog.group.id : undefined;
  const members = useQuery({
    queryKey: ["market-stock-group-constituents", account, editId],
    queryFn: ({ signal }) => readWatchlistConstituents(accessToken!, editId!, signal),
    enabled: Boolean(active && accessToken && editId), staleTime: 60_000, retry: false,
  });
  const remove = useMutation({
    mutationFn: (id: string) => deleteWatchlist(accessToken!, id),
    onSuccess: (_, id) => {
      client.setQueryData<StockWatchlist[]>(listKey, (items) => items?.filter((item) => item.id !== id));
      void client.invalidateQueries({ queryKey: listKey });
      void client.invalidateQueries({ queryKey: marketFavoriteKey(account), exact: true });
      invalidateStockGroupMarket(client, account, id);
      details?.remove({ kind: "stock-group", symbol: id, name: "" });
      setDialog(undefined);
    },
  });

  useEffect(() => {
    const group = groups.data?.find((item) => item.id === linkedGroup);
    const key = `${linkedGroup}:${linkedMember}`;
    if (!group) {
      openedLink.current = undefined;
      return;
    }
    if (!active || !details || openedLink.current === key) return;
    openedLink.current = key;
    if (linkedMember && group.items.some((item) => watchlistStockSymbol(item) === linkedMember)) {
      details.open({ kind: "stock", symbol: linkedMember, name: linkedMember });
    } else {
      details.open({ kind: "stock-group", symbol: group.id, name: group.name });
    }
  }, [active, details, groups.data, linkedGroup, linkedMember]);

  function openGroup(row: Sector) {
    details?.open({ kind: "stock-group", symbol: row.symbol, name: row.name }, "chart");
  }

  function openEditor(next: GroupDialog) {
    opener.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setDialog(next);
  }

  function restoreFocus(event: Event) {
    event.preventDefault();
    (opener.current?.isConnected ? opener.current : createRef.current)?.focus();
  }

  const data = market.data;
  const names = new Map(members.data?.constituents?.flatMap((item) => item.name ? [[item.symbol, item.name] as const] : []));
  const byId = new Map(customGroups?.map((group) => [group.id, group] as const));
  const rows = customGroups?.map((group) => data?.group.rows.find((row) => row.symbol === group.id) ?? {
    symbol: group.id, name: group.name, trade_date: null, strengths: {}, internals: null, persistence: { ranks: [], ratio: null },
  }) ?? [];
  const comparison = data ? { ...data.group, rows } : { top_k: 2, rows };
  const tradeDate = data?.trade_date ?? "";
  const reference = data?.reference_returns?.[period];
  const createButton = <Button ref={createRef} type="button" size="sm" onClick={() => openEditor({ mode: "create" })}>
    <Plus aria-hidden="true" />新建股票分组
  </Button>;

  return <ContentLayout layout="grid">
    <Card>
    <MarketBoardHeader title="自定义板块行情" meta={tradeDate ? `${tradeDate} 收盘` : undefined}
      actions={<><SectorPeriodSelect value={period} onChange={setPeriod} />{createButton}</>} />
    {data?.status === "incomplete" ? <MarketBoardNotice>部分日线或广度样本待核对，缺失指标留空。</MarketBoardNotice> : null}
    {customGroups?.length && market.isFetching ? <MarketBoardNotice tone="info">正在计算分组行情与成分广度…</MarketBoardNotice> : null}
    {groups.isPending ? <CardContent><LoadingState>正在读取股票分组…</LoadingState></CardContent> : null}
    {groups.isError && !groups.data ? <CardContent><DataPlatformErrorState error={groups.error} onRetry={() => void groups.refetch()} /></CardContent> : null}
    {market.isError ? <CardContent><DataPlatformErrorState error={market.error} onRetry={() => void market.refetch()} /></CardContent> : null}
    {data?.status === "unavailable" ? <CardContent><EmptyState title="暂时无法读取分组行情"
      action={<Button variant="outline" size="sm" onClick={() => void market.refetch()}>重试</Button>} /></CardContent> : null}
    {data?.status === "unconfigured" ? <CardContent><EmptyState title="TuShare 数据源尚未启用"
      actionItems={[{ href: "/data/sources", label: "查看数据源" }]} /></CardContent> : null}
    {rows.length ? <SectorTable group={comparison} period={period} dates={data?.rank_dates ?? []} tradeDate={tradeDate} reference={reference}
      onOpen={openGroup}
      custom={{ history: (row) => groupHistory(row, data), actions: (row) => {
        const group = byId.get(row.symbol);
        if (!group) return null;
        return <>
          <MarketFavoriteButton target={{ kind: "stock-group", symbol: group.id, name: group.name }} iconOnly />
          <Button type="button" size="icon" variant="ghost" className="size-7" aria-label={`编辑${group.name}`} title="编辑成分"
            onClick={() => openEditor({ mode: "edit", group })}><Pencil aria-hidden="true" /></Button>
          <Button type="button" size="icon" variant="ghost" className="size-7"
            aria-label={`删除${group.name}`} title="删除股票分组"
            onClick={() => { remove.reset(); openEditor({ mode: "delete", group }); }}><Trash2 aria-hidden="true" /></Button>
        </>;
      } }} /> : groups.data ? <CardContent><EmptyState title="暂无股票分组">新建分组后可添加 A 股并查看等权指数。</EmptyState></CardContent> : null}
    {accessToken && dialog && dialog.mode !== "delete" ? <MarketStockGroupEditor
      group={dialog.mode === "edit" ? dialog.group : undefined} token={accessToken} names={names}
      onClose={() => setDialog(undefined)} onCloseAutoFocus={restoreFocus}
      onSaved={(group) => {
        cacheStockGroup(client, account, group);
        void client.invalidateQueries({ queryKey: marketFavoriteKey(account), exact: true });
        setDialog(undefined);
      }} /> : null}
    {dialog?.mode === "delete" ? <Dialog open onOpenChange={(open) => { if (!open && !remove.isPending) setDialog(undefined); }}>
      <DialogContent onCloseAutoFocus={restoreFocus}>
        <DialogHeader><DialogTitle>删除股票分组</DialogTitle>
          <DialogDescription>删除「{dialog.group.name}」会移除该组的成分、备注和收藏记录。</DialogDescription>
        </DialogHeader>
        {remove.isError ? <DataPlatformErrorState error={remove.error} /> : null}
        <DialogFooter>
          <Button variant="outline" disabled={remove.isPending} onClick={() => setDialog(undefined)}>取消</Button>
          <Button variant="destructive" disabled={remove.isPending} onClick={() => remove.mutate(dialog.group.id)}>
            {remove.isPending ? "正在删除…" : "确认删除"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog> : null}
    </Card>
    {tradeDate && rows.length ? <SectorRotationComparison group={comparison} period={period} tradeDate={tradeDate}
      rankDates={data?.rank_dates ?? []} comparisonDates={data?.comparison_dates ?? []} reference={reference} stockGroups /> : null}
  </ContentLayout>;
}
