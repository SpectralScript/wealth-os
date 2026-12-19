import { useEffect, useState } from "react";

import { searchableWorkbenchGroups, homePage, strategyPath } from "./workbench-navigation";

const pages = new Map(searchableWorkbenchGroups.flatMap((group) => group.pages)
  .filter(({ href }) => /^\/[\w/-]+$/.test(href) && href !== homePage.href && href !== strategyPath)
  .map((page) => [page.href, page]));
const defaults = { compact: false, favorites: [] as string[] };

function readPreferences(key: string) {
  try {
    const data = JSON.parse(localStorage.getItem(key) ?? "null");
    const favorites = new Set<unknown>(Array.isArray(data?.favorites) ? data.favorites : []);
    return {
      compact: data?.compact === true,
      favorites: [...favorites].filter((href): href is string => typeof href === "string" && pages.has(href)),
    };
  } catch {
    return defaults;
  }
}

export function useWorkspacePreferences(userId: string | undefined, pathname: string) {
  const key = userId ? `wealthos:workspace:${userId}` : "";
  const [state, setState] = useState({ key: "", ...defaults });
  useEffect(() => {
    setState({ key, ...(key ? readPreferences(key) : defaults) });
  }, [key]);

  // 只在当前主框架内记录已登记的路径，不保留查询参数和运行模式。
  const [history, setHistory] = useState({ key: "", paths: [] as string[] });
  useEffect(() => {
    setHistory(previous => {
      const paths = key && key === previous.key ? previous.paths : [];
      if (!key || !pages.has(pathname)) return { key, paths };
      return { key, paths: [pathname, ...paths.filter(path => path !== pathname)].slice(0, 6) };
    });
  }, [key, pathname]);

  function update(next: typeof defaults) {
    setState({ key, ...next });
    if (!key) return;
    try {
      localStorage.setItem(key, JSON.stringify(next));
    } catch {
      // 浏览器禁用存储时仍允许在本次使用中调整布局。
    }
  }

  const { compact, favorites } = state.key === key ? state : defaults;
  const favorite = favorites.includes(pathname);
  return {
    compact,
    favorites,
    favorite,
    canFavorite: pages.has(pathname),
    recent: history.key === key
      ? history.paths.filter(path => path !== pathname && !favorites.includes(path)).slice(0, 4)
      : [],
    favoritePages: favorites.flatMap((href) => pages.get(href) ?? []),
    toggleCompact: () => update({ compact: !compact, favorites }),
    toggleFavorite: () => update({
      compact,
      favorites: favorite ? favorites.filter((href) => href !== pathname) : [...favorites, pathname],
    }),
  };
}
