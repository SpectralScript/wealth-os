"use client";

import { useCallback, useState } from "react";

import { Pagination } from "./table-pagination";

// 将路径留在查询所在组件，加载期间分页栏卸载也能返回上一页。
export function useCursorPager<T extends string | null = string>(initial: T = "" as T) {
  const [path, setPath] = useState<T[]>([initial]);
  const change = useCallback((value: T) => {
    setPath((previous) => {
      const index = previous.indexOf(value);
      return index < 0 ? [...previous, value] : previous.slice(0, index + 1);
    });
  }, []);
  return [path[path.length - 1], change, path] as const;
}

export function Pager<T extends string | null>({
  path, next, onChange, disabled, label = "记录", previousLabel, nextLabel,
}: {
  path: readonly T[];
  next: string | null | undefined;
  onChange: (value: NoInfer<T> | string) => void;
  disabled?: boolean;
  label?: string;
  previousLabel?: string;
  nextLabel?: string;
}) {
  const page = path.length - 1;
  const more = !!next && !path.some((cursor) => cursor === next);
  if (!page && !more) return null;
  return <Pagination label={label} page={page} last={page + Number(more)} openEnded={more}
    previousLabel={previousLabel} nextLabel={nextLabel} disabled={disabled}
    status={more ? `第 ${page + 1} 页` : `第 ${page + 1} 页，共 ${path.length} 页`}
    onPageChange={(target) => onChange(target === path.length && next ? next : path[target])} />;
}
