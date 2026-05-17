"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { StatusPill } from "@/components/ui/status-pill";
import {
  addWatchlistItem,
  createWatchlist,
  deleteWatchlistItem,
  fetchInstrumentProfile,
  fetchWatchlists,
  updateWatchlistItem,
} from "@/lib/api-client";
import type { InstrumentDataFreshnessRead } from "@/types/market";
import type {
  WatchlistItemCreate,
  WatchlistItemRead,
  WatchlistItemUpdate,
  WatchlistRead,
} from "@/types/watchlist";

type LoadState =
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type WatchlistOverviewProps = {
  accessToken: string | null;
  showIntro?: boolean;
};

type ItemFormState = {
  market: string;
  symbol: string;
  note: string;
  priority: string;
  targetPrice: string;
  stopLossPrice: string;
};

const emptyItemForm: ItemFormState = {
  market: "",
  symbol: "",
  note: "",
  priority: "0",
  targetPrice: "",
  stopLossPrice: "",
};

function optionalText(value: string) {
  const trimmed = value.trim();
  return trimmed ? trimmed : null;
}

function itemKey(market: string, symbol: string) {
  return `${market}:${symbol}`;
}

function freshnessTone(status: string) {
  if (status === "fresh") {
    return "ok";
  }
  if (status === "stale") {
    return "degraded";
  }
  if (status === "missing") {
    return "failed";
  }
  return "neutral";
}

function watchlistFreshnessText(dataFreshness: InstrumentDataFreshnessRead) {
  if (dataFreshness.status === "fresh") {
    return `数据正常：${dataFreshness.latest_trade_date ?? "-"}`;
  }
  if (dataFreshness.status === "stale") {
    return `数据滞后：${dataFreshness.latest_trade_date ?? "-"} / 预期 ${
      dataFreshness.expected_latest_trade_date ?? "-"
    }`;
  }
  if (dataFreshness.status === "missing") {
    return `数据缺失：预期 ${dataFreshness.expected_latest_trade_date ?? "-"}`;
  }
  return "数据状态未知";
}

async function loadWatchlistFreshness(
  accessToken: string,
  watchlists: WatchlistRead[],
): Promise<Record<string, InstrumentDataFreshnessRead>> {
  const items = Array.from(
    new Map(
      watchlists
        .flatMap((watchlist) => watchlist.items)
        .map((item) => [itemKey(item.market, item.symbol), item]),
    ).values(),
  );
  const results = await Promise.allSettled(
    items.map(async (item) => {
      const profile = await fetchInstrumentProfile(accessToken, item.market, item.symbol);
      return [itemKey(item.market, item.symbol), profile.data_freshness] as const;
    }),
  );

  return Object.fromEntries(
    results
      .filter(
        (
          result,
        ): result is PromiseFulfilledResult<
          readonly [string, InstrumentDataFreshnessRead]
        > => result.status === "fulfilled",
      )
      .map((result) => result.value),
  );
}

export function WatchlistOverview({ accessToken, showIntro = true }: WatchlistOverviewProps) {
  const [watchlists, setWatchlists] = useState<WatchlistRead[]>([]);
  const [freshnessByInstrument, setFreshnessByInstrument] = useState<
    Record<string, InstrumentDataFreshnessRead>
  >({});
  const [state, setState] = useState<LoadState>({ status: "loading" });
  const [watchlistName, setWatchlistName] = useState("");
  const [watchlistDescription, setWatchlistDescription] = useState("");
  const [itemForms, setItemForms] = useState<Record<string, ItemFormState>>({});
  const [editingItemId, setEditingItemId] = useState<string | null>(null);
  const [editForm, setEditForm] = useState<ItemFormState>(emptyItemForm);
  const [isMutating, setIsMutating] = useState(false);
  const [mutationMessage, setMutationMessage] = useState<string | null>(null);
  const [mutationError, setMutationError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;

    async function loadWatchlists() {
      if (!accessToken) {
        return;
      }

      setState({ status: "loading" });
      try {
        const nextWatchlists = await fetchWatchlists(accessToken);
        const nextFreshnessByInstrument = await loadWatchlistFreshness(accessToken, nextWatchlists);
        if (mounted) {
          setWatchlists(nextWatchlists);
          setFreshnessByInstrument(nextFreshnessByInstrument);
          setState({ status: "ready" });
        }
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "自选股加载失败。",
          });
        }
      }
    }

    void loadWatchlists();

    return () => {
      mounted = false;
    };
  }, [accessToken]);

  async function handleCreateWatchlist(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken) {
      return;
    }

    const name = watchlistName.trim();
    if (!name) {
      return;
    }

    setIsMutating(true);
    setMutationError(null);
    setMutationMessage(null);
    try {
      const created = await createWatchlist(accessToken, {
        name,
        description: optionalText(watchlistDescription),
      });
      setWatchlists((current) => [...current, created]);
      setWatchlistName("");
      setWatchlistDescription("");
      setMutationMessage("自选股列表已创建。");
    } catch (error: unknown) {
      setMutationError(error instanceof Error ? error.message : "自选股列表创建失败。");
    } finally {
      setIsMutating(false);
    }
  }

  function updateItemForm(watchlistId: string, patch: Partial<ItemFormState>) {
    setItemForms((current) => ({
      ...current,
      [watchlistId]: {
        ...(current[watchlistId] ?? emptyItemForm),
        ...patch,
      },
    }));
  }

  function startEditingItem(item: WatchlistItemRead) {
    setEditingItemId(item.id);
    setEditForm({
      market: item.market,
      symbol: item.symbol,
      note: item.note ?? "",
      priority: String(item.priority),
      targetPrice: item.target_price ?? "",
      stopLossPrice: item.stop_loss_price ?? "",
    });
  }

  function patchWatchlistItemInState(watchlistId: string, updatedItem: WatchlistItemRead) {
    setWatchlists((current) =>
      current.map((watchlist) =>
        watchlist.id === watchlistId
          ? {
              ...watchlist,
              items: watchlist.items.map((item) =>
                item.id === updatedItem.id ? updatedItem : item,
              ),
            }
          : watchlist,
      ),
    );
  }

  async function handleAddItem(event: FormEvent<HTMLFormElement>, watchlistId: string) {
    event.preventDefault();
    if (!accessToken) {
      return;
    }

    const form = itemForms[watchlistId] ?? emptyItemForm;
    const market = form.market.trim();
    const symbol = form.symbol.trim();
    if (!market || !symbol) {
      return;
    }

    const payload: WatchlistItemCreate = {
      market,
      symbol,
      note: optionalText(form.note),
      priority: Number(form.priority || 0),
      target_price: optionalText(form.targetPrice),
      stop_loss_price: optionalText(form.stopLossPrice),
    };

    setIsMutating(true);
    setMutationError(null);
    setMutationMessage(null);
    try {
      const created = await addWatchlistItem(accessToken, watchlistId, payload);
      const profile = await fetchInstrumentProfile(accessToken, created.market, created.symbol).catch(
        () => null,
      );
      setWatchlists((current) =>
        current.map((watchlist) =>
          watchlist.id === watchlistId
            ? { ...watchlist, items: [...watchlist.items, created] }
            : watchlist,
        ),
      );
      if (profile) {
        setFreshnessByInstrument((current) => ({
          ...current,
          [itemKey(created.market, created.symbol)]: profile.data_freshness,
        }));
      }
      setItemForms((current) => ({ ...current, [watchlistId]: emptyItemForm }));
      setMutationMessage("自选股标的已添加。");
    } catch (error: unknown) {
      setMutationError(error instanceof Error ? error.message : "自选股标的添加失败。");
    } finally {
      setIsMutating(false);
    }
  }

  async function handleDeleteItem(watchlistId: string, itemId: string) {
    if (!accessToken) {
      return;
    }

    setIsMutating(true);
    setMutationError(null);
    setMutationMessage(null);
    try {
      await deleteWatchlistItem(accessToken, watchlistId, itemId);
      setWatchlists((current) =>
        current.map((watchlist) =>
          watchlist.id === watchlistId
            ? {
                ...watchlist,
                items: watchlist.items.filter((item) => item.id !== itemId),
              }
            : watchlist,
        ),
      );
      setMutationMessage("自选股标的已移除。");
    } catch (error: unknown) {
      setMutationError(error instanceof Error ? error.message : "自选股标的移除失败。");
    } finally {
      setIsMutating(false);
    }
  }

  async function handleUpdateItem(event: FormEvent<HTMLFormElement>, watchlistId: string) {
    event.preventDefault();
    if (!accessToken || !editingItemId) {
      return;
    }

    const payload: WatchlistItemUpdate = {
      note: optionalText(editForm.note),
      priority: Number(editForm.priority || 0),
      target_price: optionalText(editForm.targetPrice),
      stop_loss_price: optionalText(editForm.stopLossPrice),
    };

    setIsMutating(true);
    setMutationError(null);
    setMutationMessage(null);
    try {
      const updated = await updateWatchlistItem(accessToken, watchlistId, editingItemId, payload);
      patchWatchlistItemInState(watchlistId, updated);
      setEditingItemId(null);
      setEditForm(emptyItemForm);
      setMutationMessage("自选股标的已更新。");
    } catch (error: unknown) {
      setMutationError(error instanceof Error ? error.message : "自选股标的更新失败。");
    } finally {
      setIsMutating(false);
    }
  }

  return (
    <section className="space-y-6">
      {showIntro ? (
        <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <StatusPill tone="degraded">重点跟踪</StatusPill>
              <h1 className="mt-4 text-3xl font-semibold text-foreground">自选股</h1>
              <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
                管理自己的观察清单，记录关注理由、价格阈值和后续动作，从列表直接进入证券画像。
              </p>
            </div>
            <div className="text-right text-sm text-muted-foreground">
              <p className="font-medium text-foreground">日常用途</p>
              <p className="mt-1">价格提醒和备注</p>
              <p className="mt-1">证券画像入口</p>
            </div>
          </div>
        </div>
      ) : null}

      <form
        className="grid gap-3 rounded-lg border border-border bg-white p-4 shadow-sm lg:grid-cols-[1fr_1.4fr_auto] lg:items-end"
        onSubmit={handleCreateWatchlist}
      >
        <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
          列表名称
          <Input
            onChange={(event) => setWatchlistName(event.target.value)}
            placeholder="例如：核心持仓"
            value={watchlistName}
          />
        </label>
        <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
          列表说明
          <Input
            onChange={(event) => setWatchlistDescription(event.target.value)}
            placeholder="可选"
            value={watchlistDescription}
          />
        </label>
        <Button disabled={isMutating || !watchlistName.trim()} type="submit">
          创建列表
        </Button>
      </form>

      {mutationError ? (
        <div className="rounded-lg border border-danger/25 bg-white p-5 text-sm text-danger shadow-sm">
          {mutationError}
        </div>
      ) : null}

      {mutationMessage ? (
        <div className="rounded-lg border border-success/25 bg-white p-5 text-sm text-success shadow-sm">
          {mutationMessage}
        </div>
      ) : null}

      {state.status === "error" ? (
        <div className="rounded-lg border border-danger/25 bg-white p-5 text-sm text-danger shadow-sm">
          {state.error}
        </div>
      ) : null}

      {state.status === "loading" ? (
        <div className="rounded-lg border border-border bg-white p-5 text-sm text-muted-foreground shadow-sm">
          正在加载自选股...
        </div>
      ) : null}

      <div className="space-y-5">
        {watchlists.map((watchlist) => {
          const itemForm = itemForms[watchlist.id] ?? emptyItemForm;
          return (
            <section
              className="overflow-hidden rounded-lg border border-border bg-white shadow-sm"
              key={watchlist.id}
            >
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border p-5">
                <div>
                  <h2 className="text-lg font-semibold text-foreground">{watchlist.name}</h2>
                  {watchlist.description ? (
                    <p className="mt-2 text-sm text-muted-foreground">{watchlist.description}</p>
                  ) : null}
                </div>
                <span className="text-sm text-muted-foreground">
                  {watchlist.items.length} 个标的
                </span>
              </div>

              {watchlist.items.map((item) => {
                const dataFreshness = freshnessByInstrument[itemKey(item.market, item.symbol)];
                return editingItemId === item.id ? (
                  <form
                    className="grid gap-3 border-b border-border bg-muted/20 px-5 py-4 text-sm last:border-b-0 lg:grid-cols-[1fr_0.8fr_0.8fr_0.8fr_auto] lg:items-end"
                    key={item.id}
                    onSubmit={(event) => void handleUpdateItem(event, watchlist.id)}
                  >
                    <div>
                      <p className="font-medium text-foreground">
                        {item.market} / {item.symbol}
                      </p>
                      <p className="mt-1 text-xs text-muted-foreground">证券代码不可在此处修改</p>
                    </div>
                    <label className="flex flex-col gap-2 font-medium text-foreground">
                      编辑备注
                      <Input
                        onChange={(event) =>
                          setEditForm((current) => ({ ...current, note: event.target.value }))
                        }
                        value={editForm.note}
                      />
                    </label>
                    <label className="flex flex-col gap-2 font-medium text-foreground">
                      编辑优先级
                      <Input
                        max={10}
                        min={0}
                        onChange={(event) =>
                          setEditForm((current) => ({ ...current, priority: event.target.value }))
                        }
                        type="number"
                        value={editForm.priority}
                      />
                    </label>
                    <label className="flex flex-col gap-2 font-medium text-foreground">
                      编辑目标价
                      <Input
                        onChange={(event) =>
                          setEditForm((current) => ({
                            ...current,
                            targetPrice: event.target.value,
                          }))
                        }
                        value={editForm.targetPrice}
                      />
                    </label>
                    <label className="flex flex-col gap-2 font-medium text-foreground">
                      编辑止损价
                      <Input
                        onChange={(event) =>
                          setEditForm((current) => ({
                            ...current,
                            stopLossPrice: event.target.value,
                          }))
                        }
                        value={editForm.stopLossPrice}
                      />
                    </label>
                    <div className="flex flex-wrap gap-2">
                      <Button
                        aria-label={`保存 ${item.market} / ${item.symbol}`}
                        disabled={isMutating}
                      >
                        保存
                      </Button>
                      <Button
                        aria-label={`取消编辑 ${item.market} / ${item.symbol}`}
                        disabled={isMutating}
                        onClick={() => setEditingItemId(null)}
                        type="button"
                        variant="outline"
                      >
                        取消
                      </Button>
                    </div>
                  </form>
                ) : (
                  <article
                    className="grid gap-3 border-b border-border px-5 py-4 text-sm last:border-b-0 lg:grid-cols-[1fr_1.2fr_0.8fr_auto] lg:items-center"
                    key={item.id}
                  >
                    <div>
                      <p className="font-medium text-foreground">
                        {item.market} / {item.symbol}
                      </p>
                      {item.note ? (
                        <p className="mt-1 text-muted-foreground">{item.note}</p>
                      ) : null}
                      {dataFreshness ? (
                        <div className="mt-2 flex flex-wrap gap-2">
                          <StatusPill tone={freshnessTone(dataFreshness.status)}>
                            {watchlistFreshnessText(dataFreshness)}
                          </StatusPill>
                          {dataFreshness.open_quality_issue_count > 0 ? (
                            <span className="inline-flex items-center rounded-md border border-border px-2.5 py-1 text-xs font-semibold text-muted-foreground">
                              {dataFreshness.open_quality_issue_count} 个开放质量问题
                            </span>
                          ) : null}
                        </div>
                      ) : null}
                    </div>
                    <div className="text-muted-foreground">
                      <p>目标价：{item.target_price ?? "-"}</p>
                      <p className="mt-1">止损价：{item.stop_loss_price ?? "-"}</p>
                    </div>
                    <div className="text-muted-foreground">优先级 {item.priority}</div>
                    <div className="flex flex-wrap gap-2">
                      <Link
                        className="inline-flex h-10 items-center justify-center rounded-md border border-border px-3 font-medium text-primary hover:bg-muted"
                        href={`/instruments/${encodeURIComponent(item.market)}/${encodeURIComponent(
                          item.symbol,
                        )}`}
                      >
                        查看画像
                      </Link>
                      <Button
                        aria-label={`编辑 ${item.market} / ${item.symbol}`}
                        disabled={isMutating}
                        onClick={() => startEditingItem(item)}
                        type="button"
                        variant="outline"
                      >
                        编辑
                      </Button>
                      <Button
                        aria-label={`移除 ${item.market} / ${item.symbol}`}
                        disabled={isMutating}
                        onClick={() => void handleDeleteItem(watchlist.id, item.id)}
                        type="button"
                        variant="outline"
                      >
                        移除
                      </Button>
                    </div>
                  </article>
                );
              })}

              {state.status === "ready" && watchlist.items.length === 0 ? (
                <p className="p-5 text-sm text-muted-foreground">该列表暂无标的。</p>
              ) : null}

              <form
                className="grid gap-3 border-t border-border bg-muted/20 p-4 md:grid-cols-2 xl:grid-cols-[0.7fr_1fr_1fr_0.7fr_0.8fr_0.8fr_auto] xl:items-end"
                onSubmit={(event) => void handleAddItem(event, watchlist.id)}
              >
                <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
                  市场代码
                  <Input
                    onChange={(event) =>
                      updateItemForm(watchlist.id, { market: event.target.value })
                    }
                    placeholder="CN"
                    value={itemForm.market}
                  />
                </label>
                <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
                  证券代码
                  <Input
                    onChange={(event) =>
                      updateItemForm(watchlist.id, { symbol: event.target.value })
                    }
                    placeholder="600000.SS"
                    value={itemForm.symbol}
                  />
                </label>
                <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
                  备注
                  <Input
                    onChange={(event) =>
                      updateItemForm(watchlist.id, { note: event.target.value })
                    }
                    placeholder="可选"
                    value={itemForm.note}
                  />
                </label>
                <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
                  优先级
                  <Input
                    max={10}
                    min={0}
                    onChange={(event) =>
                      updateItemForm(watchlist.id, { priority: event.target.value })
                    }
                    type="number"
                    value={itemForm.priority}
                  />
                </label>
                <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
                  目标价
                  <Input
                    onChange={(event) =>
                      updateItemForm(watchlist.id, { targetPrice: event.target.value })
                    }
                    placeholder="可选"
                    value={itemForm.targetPrice}
                  />
                </label>
                <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
                  止损价
                  <Input
                    onChange={(event) =>
                      updateItemForm(watchlist.id, { stopLossPrice: event.target.value })
                    }
                    placeholder="可选"
                    value={itemForm.stopLossPrice}
                  />
                </label>
                <Button disabled={isMutating || !itemForm.market.trim() || !itemForm.symbol.trim()}>
                  添加标的
                </Button>
              </form>
            </section>
          );
        })}

        {state.status === "ready" && watchlists.length === 0 ? (
          <div className="rounded-lg border border-border bg-white p-5 text-sm text-muted-foreground shadow-sm">
            暂无自选股列表。
          </div>
        ) : null}
      </div>
    </section>
  );
}
