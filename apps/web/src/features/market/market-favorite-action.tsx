"use client";

import { useIsMutating, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Star } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useNotifications } from "@/components/ui/notification";
import { useSession } from "@/features/auth/session-context";
import { ApiClientError } from "@/lib/api/core";
import { deleteMarketFavorite, putMarketFavorite, readMarketFavorites, type MarketFavorite, type MarketFavoriteTarget } from "@/lib/api/watchlists";
import { cn } from "@/lib/utils";

export const marketFavoriteKey = (account: string) => ["market-favorites", account] as const;

export function useMarketFavorites() {
  const { accessToken, user } = useSession();
  return useQuery({
    queryKey: marketFavoriteKey(user?.id ?? "anonymous"),
    queryFn: ({ signal }) => readMarketFavorites(accessToken!, signal),
    enabled: Boolean(accessToken && user),
    staleTime: 60_000,
  });
}

function favoriteIdentity({ kind, symbol }: MarketFavoriteTarget) {
  const canonical = kind === "stock-group" || kind === "market-board" ? symbol.toLowerCase() : symbol.toUpperCase();
  return `${kind}:${canonical}`;
}

export function MarketFavoriteButton({ target, iconOnly = false }: {
  target: MarketFavoriteTarget; iconOnly?: boolean;
}) {
  const { accessToken, user } = useSession();
  const { notify } = useNotifications();
  const client = useQueryClient();
  const queryKey = marketFavoriteKey(user?.id ?? "anonymous");
  const favorites = useMarketFavorites();
  const identity = favoriteIdentity(target);
  const mutationKey = [...queryKey, identity];
  const included = Boolean(favorites.data?.some((item) => favoriteIdentity(item) === identity));
  const saving = useIsMutating({ mutationKey, exact: true }) > 0;
  const toggle = useMutation({
    mutationKey,
    mutationFn: async (remove: boolean) => {
      if (!remove) return putMarketFavorite(accessToken!, { ...target, name: target.name.slice(0, 160) });
      await deleteMarketFavorite(accessToken!, target);
      return null;
    },
    onSuccess: async (favorite) => {
      await client.cancelQueries({ queryKey, exact: true });
      client.setQueryData<MarketFavorite[]>(queryKey, (items) => {
        const remaining = (items ?? []).filter((item) => favoriteIdentity(item) !== identity);
        return favorite ? [favorite, ...remaining] : remaining;
      });
      void client.invalidateQueries({ queryKey, exact: true });
    },
    onError: (error) => {
      notify({ message: error instanceof ApiClientError ? error.message : "自选更新失败，请重试。", variant: "error" });
    },
  });

  if (!accessToken || !user) return null;

  const label = favorites.isError && !favorites.data ? "重新读取自选" : included ? "移出自选" : "加入自选";
  return <Button type="button" size={iconOnly ? "icon" : "sm"} variant={iconOnly ? "ghost" : "outline"}
    className={cn(iconOnly && "size-7", included ? "text-primary" : iconOnly && "text-muted-foreground")}
    aria-label={`${label} · ${target.name}`} title={label} aria-pressed={included}
    aria-busy={saving || favorites.isPending} disabled={saving || favorites.isPending}
    onClick={() => {
      if (client.isMutating({ mutationKey, exact: true })) return;
      if (!favorites.data) void favorites.refetch();
      else toggle.mutate(included);
    }}>
    <Star aria-hidden="true" className={included ? "fill-current" : undefined} />
    {iconOnly ? null : "自选"}
  </Button>;
}
