"use client";

import { useIsMutating, useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, FolderPlus, LoaderCircle, Plus, Star } from "lucide-react";
import Link from "next/link";
import { useId, useState } from "react";

import { marketIndexSections } from "@/components/layout/main-navigation";
import { Button } from "@/components/ui/button";
import { LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { useNotifications } from "@/components/ui/notification";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useSession } from "@/features/auth/session-context";
import { DataPlatformErrorState } from "@/features/data-platform/data-platform-presenters";
import { ApiClientError } from "@/lib/api/core";
import { createWatchlist, updateWatchlist, watchlistStockSymbol } from "@/lib/api/watchlists";
import { cn } from "@/lib/utils";

import { cacheStockGroup, maxStockGroupSize, stockGroupKey, useStockGroups } from "./market-stock-group-state";
import { openMarketViewInCurrentPage } from "./market-workspace-layout";

type Destination = { name: string } | { id: string };

export function MarketStockGroupActions({ symbol: rawSymbol, name, iconOnly = false, onNavigate }: {
  symbol: string;
  name: string;
  iconOnly?: boolean;
  onNavigate?: () => void;
}) {
  const { accessToken, user } = useSession();
  const { notify } = useNotifications();
  const client = useQueryClient();
  const account = user?.id ?? "anonymous";
  const symbol = watchlistStockSymbol({ market: "CN", symbol: rawSymbol });
  const nameId = useId();
  const [open, setOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [groupName, setGroupName] = useState("");
  const groups = useStockGroups(Boolean(symbol));
  const defaultGroup = groups.data?.find((group) => group.is_default);
  const defaultSymbols = new Set(defaultGroup?.items.map(watchlistStockSymbol).filter(Boolean));
  const included = Boolean(symbol && defaultSymbols.has(symbol));
  const full = !included && defaultSymbols.size >= maxStockGroupSize;
  const toggleKey = ["market-default-stock-group", account, symbol];
  const toggling = useIsMutating({ mutationKey: toggleKey, exact: true }) > 0;
  const toggle = useMutation({
    mutationKey: toggleKey,
    scope: { id: `market-default-stock-group:${account}` },
    mutationFn: ({ id, removeIds }: { id: string; removeIds: string[] }) => updateWatchlist(
      accessToken!, id, removeIds.length ? { remove_item_ids: removeIds } : {
        add_stock_symbols: [symbol!], stock_display_names: { [symbol!]: name.slice(0, 160) },
      },
    ),
    onSuccess: async (group, { removeIds }) => {
      await client.cancelQueries({ queryKey: stockGroupKey(account), exact: true });
      cacheStockGroup(client, account, group);
      notify({ message: removeIds.length ? `已将${name}移出自选股` : `已将${name}加入自选股`, variant: "success" });
    },
    onError: (error) => {
      void client.invalidateQueries({ queryKey: stockGroupKey(account), exact: true });
      notify({ message: error instanceof ApiClientError ? error.message : "自选股更新失败，请重试。", variant: "error" });
    },
  });
  const save = useMutation({
    mutationFn: (destination: Destination) => "id" in destination
      ? updateWatchlist(accessToken!, destination.id, { add_stock_symbols: [symbol!] })
      : createWatchlist(accessToken!, { name: destination.name, stock_symbols: [symbol!] }),
    onSuccess: (group) => {
      cacheStockGroup(client, account, group);
      setCreating(false);
      setGroupName("");
    },
  });

  if (!accessToken || !symbol) return null;

  const loadingDefault = !defaultGroup && groups.isFetching;
  const toggleTitle = toggling ? "正在更新自选股" : loadingDefault ? "正在读取自选股" :
    !defaultGroup ? "重新读取自选股" : full ? `自选股已满（${maxStockGroupSize} 只）` :
      included ? "移出自选股" : "加入自选股";
  const customGroups = groups.data?.filter((group) => !group.is_default);

  function toggleDefault() {
    if (loadingDefault || full || client.isMutating({ mutationKey: toggleKey, exact: true })) return;
    if (!defaultGroup) {
      void groups.refetch().then(({ data }) => {
        if (!data?.some((group) => group.is_default)) {
          notify({ message: "暂时无法读取自选股，请重试。", variant: "error" });
        }
      });
      return;
    }
    toggle.mutate({
      id: defaultGroup.id,
      removeIds: defaultGroup.items.filter((item) => watchlistStockSymbol(item) === symbol).map((item) => item.id),
    });
  }

  function changeOpen(next: boolean) {
    if (save.isPending) return;
    if (next) {
      save.reset();
      setGroupName("");
      setCreating(false);
    }
    setOpen(next);
  }
  const groupHref = save.data ? `${marketIndexSections.groups.href}?group=${encodeURIComponent(save.data.id)}` : null;

  function closeForNavigation() {
    setOpen(false);
    onNavigate?.();
  }

  return <div className="flex shrink-0 items-center gap-1">
    <Button type="button" variant={iconOnly ? "ghost" : "outline"} size={iconOnly ? "icon" : "sm"}
      className={cn(iconOnly && "size-8", included ? "text-primary" : iconOnly && "text-muted-foreground",
        (loadingDefault || full) && "opacity-50")}
      aria-label={`自选股 · ${name}`} aria-description={toggleTitle} aria-pressed={included}
      aria-busy={toggling || loadingDefault} aria-disabled={toggling || loadingDefault || full}
      title={toggleTitle} onClick={toggleDefault}>
      {toggling || loadingDefault ? <LoaderCircle aria-hidden="true" className="animate-spin motion-reduce:animate-none" /> :
        <Star aria-hidden="true" className={included ? "fill-current" : undefined} />}
      {iconOnly ? null : "自选股"}
    </Button>
    <Popover open={open} onOpenChange={changeOpen}>
      <PopoverTrigger asChild>
        <Button type="button" variant={iconOnly ? "ghost" : "outline"} size="icon"
          className={iconOnly ? "size-8 text-muted-foreground" : "size-9"}
          aria-label={`将${name}加入其他股票分组`} title="加入其他股票分组">
          <FolderPlus aria-hidden="true" />
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" collisionPadding={12} className="grid w-72 max-w-[calc(100vw-2rem)] gap-2 p-3" aria-label="加入其他股票分组">
        <div className="flex flex-wrap items-baseline justify-between gap-1">
          <h3 className="text-sm font-semibold">加入其他股票分组</h3>
          <span className="text-xs tabular-nums text-muted-foreground">{symbol}</span>
        </div>
        {groups.isPending ? <LoadingState>正在读取股票分组…</LoadingState> : groups.isError && !groups.data ?
          <DataPlatformErrorState error={groups.error} onRetry={() => void groups.refetch()} /> : null}
        {customGroups?.length ? <ul className="grid max-h-52 gap-0.5 overflow-auto">
          {customGroups.map((group) => {
            const symbols = new Set(group.items.map(watchlistStockSymbol).filter(Boolean));
            const included = symbols.has(symbol);
            const full = symbols.size >= maxStockGroupSize;
            return <li key={group.id}>
              <Button type="button" variant="ghost" size="sm"
                className="w-full justify-between gap-3 px-2"
                disabled={included || full || save.isPending} onClick={() => save.mutate({ id: group.id })}>
                <span className="min-w-0 truncate">{group.name}</span>
                <span className="flex shrink-0 items-center gap-1 text-xs tabular-nums text-muted-foreground">
                  {included ? <><Check aria-hidden="true" />已加入</> : full ? "已满" : `${symbols.size} 只`}
                </span>
              </Button>
            </li>;
          })}
        </ul> : null}
        {creating ? <form className="flex items-end gap-2" onSubmit={(event) => {
          event.preventDefault();
          if (groupName.trim() && !save.isPending) save.mutate({ name: groupName.trim() });
        }}>
          <FieldGroup className="min-w-0"><Field className="min-w-0 gap-1">
            <FieldLabel htmlFor={nameId}>分组名称</FieldLabel>
            <Input id={nameId} value={groupName} onChange={(event) => setGroupName(event.target.value)}
              maxLength={120} autoComplete="off" autoFocus className="h-8" />
          </Field></FieldGroup>
          <Button type="submit" size="sm" disabled={!groupName.trim() || save.isPending}>创建并加入</Button>
        </form> : <Button type="button" variant="ghost" size="sm" className="justify-start px-2"
          disabled={save.isPending} onClick={() => setCreating(true)}><Plus aria-hidden="true" />新建股票分组</Button>}
        {save.isPending ? <p role="status" className="text-xs text-muted-foreground">正在保存…</p> : null}
        {save.isError ? <DataPlatformErrorState error={save.error} /> : null}
        {save.data && groupHref ? <div className="flex min-w-0 flex-wrap items-baseline justify-between gap-1 border-t pt-2 text-xs">
          <span role="status" className="min-w-0 break-words">已加入「{save.data.name}」</span>
          <Link className="text-primary underline-offset-2 hover:underline" href={groupHref} prefetch={false}
            onNavigate={closeForNavigation} onClick={(event) => {
              if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.defaultPrevented) return;
              if (openMarketViewInCurrentPage(groupHref)) {
                event.preventDefault();
                closeForNavigation();
              }
            }}>查看股票分组</Link>
        </div> : null}
      </PopoverContent>
    </Popover>
  </div>;
}
