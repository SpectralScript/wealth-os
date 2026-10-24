"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, ExternalLink, Search } from "lucide-react";
import { useDeferredValue, useMemo, useState } from "react";
import type { RefObject } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { LoadingState } from "@/components/ui/feedback-state";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { DataPlatformErrorState } from "@/features/data-platform/data-platform-presenters";
import { sourceConnectorName } from "@/features/data-platform/data-source-configuration-dialog";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";
import { cn } from "@/lib/utils";
import type {
  SourceConnectorApiCatalogRead,
  SourceConnectorRead,
} from "@/types/data-platform";

type ApiGroup = SourceConnectorApiCatalogRead["groups"][number];
type ApiItem = ApiGroup["apis"][number] & {
  groupCode: string;
  groupTitle: string;
};

type CategoryNode = {
  children: CategoryNode[];
  count: number;
  groupCode: string;
  key: string;
  label: string;
  path: string[];
};

const EMPTY_API_GROUPS: ApiGroup[] = [];
const API_LIST_PAGE_SIZE = 200;

export function SourceApiCatalogDialog({
  connector,
  onOpenChange,
  open,
  returnFocusRef,
}: {
  connector: SourceConnectorRead;
  onOpenChange: (open: boolean) => void;
  open: boolean;
  returnFocusRef: RefObject<HTMLButtonElement | null>;
}) {
  const { client } = useDataPlatformClient();
  const [categoryKey, setCategoryKey] = useState("all");
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set());
  const [query, setQuery] = useState("");
  const [selectedApiName, setSelectedApiName] = useState<string | null>(null);
  const [visibleApiLimit, setVisibleApiLimit] = useState(API_LIST_PAGE_SIZE);
  const deferredQuery = useDeferredValue(query.trim().toLocaleLowerCase("zh-CN"));
  const catalogQuery = useQuery({
    enabled: Boolean(client && open),
    queryFn: ({ signal }) =>
      client!.getSourceConnectorApis(connector.code, connector.revision, signal),
    queryKey: dataPlatformQueryKeys.sources.connectorApis(
      connector.code,
      connector.revision,
    ),
  });
  const groups = catalogQuery.data?.groups ?? EMPTY_API_GROUPS;
  const categories = useMemo(() => buildCategoryTree(groups), [groups]);
  const categoryByKey = useMemo(() => indexCategories(categories), [categories]);
  const allApis = useMemo(() => flattenApis(groups), [groups]);
  const filteredApis = useMemo(() => {
    const category = categoryByKey.get(categoryKey);
    return allApis.filter((api) => {
      if (category && !apiMatchesCategory(api, category)) {
        return false;
      }
      if (!deferredQuery) {
        return true;
      }
      return apiSearchText(api).includes(deferredQuery);
    });
  }, [allApis, categoryByKey, categoryKey, deferredQuery]);
  const selectedApi =
    filteredApis.find((api) => api.api_name === selectedApiName) ?? filteredApis[0] ?? null;
  const visibleApis = filteredApis.slice(0, visibleApiLimit);
  function selectCategory(node: CategoryNode) {
    setCategoryKey(node.key);
    setVisibleApiLimit(API_LIST_PAGE_SIZE);
    if (node.children.length > 0) {
      setExpanded((current) => toggleSetItem(current, node.key));
    }
  }

  return (
    <Dialog onOpenChange={onOpenChange} open={open}>
      <DialogContent
        className="h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-none overflow-hidden p-0 sm:h-[min(860px,calc(100dvh-3rem))] sm:max-w-[min(1180px,calc(100vw-3rem))]"
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          returnFocusRef.current?.focus();
        }}
      >
        <div className="flex min-h-0 flex-1 flex-col">
          <DialogHeader className="gap-3 px-5 pb-4 pt-5 sm:px-6 sm:pt-6">
            <div className="flex flex-wrap items-start justify-between gap-3 pr-8">
              <div className="flex min-w-0 flex-col gap-1.5">
                <DialogTitle>
                  {sourceConnectorName(connector.code)} 来源能力目录
                </DialogTitle>
                <DialogDescription>
                  直接展示当前库公开的数据类型、字段和已声明单位。目录不证明来源授权或数据已就绪，未声明的内容保留未知。
                </DialogDescription>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="secondary">{connector.version_label}</Badge>
                <Badge variant="secondary">{connector.api_count} 项能力定义</Badge>
              </div>
            </div>
            <div className="relative max-w-xl">
              <Search
                aria-hidden="true"
                className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
              />
              <Input
                aria-label="搜索来源能力"
                className="pl-9"
                onChange={(event) => {
                  setQuery(event.target.value);
                  setCategoryKey("all");
                  setVisibleApiLimit(API_LIST_PAGE_SIZE);
                }}
                placeholder="搜索接口名、用途或目录名称"
                value={query}
              />
            </div>
          </DialogHeader>

          {catalogQuery.isPending ? (
            <div className="flex flex-1 items-center justify-center border-y p-6">
              <LoadingState>正在加载来源能力目录…</LoadingState>
            </div>
          ) : null}
          {catalogQuery.isError ? (
            <div className="flex-1 border-y p-6">
              <DataPlatformErrorState
                error={catalogQuery.error}
                onRetry={() => void catalogQuery.refetch()}
              />
            </div>
          ) : null}
          {catalogQuery.isSuccess ? (
            <div
              aria-label="来源能力内容"
              className="grid min-h-0 flex-1 overflow-y-auto border-y focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring md:grid-cols-[260px_320px_minmax(0,1fr)] md:overflow-hidden"
              role="region"
              tabIndex={0}
            >
              <nav
                aria-label="来源能力分类"
                className="max-h-64 overflow-y-auto border-b p-3 md:max-h-none md:border-b-0 md:border-r"
              >
                <Button
                  className="h-auto w-full justify-between px-2 py-2"
                  onClick={() => {
                    setCategoryKey("all");
                    setVisibleApiLimit(API_LIST_PAGE_SIZE);
                  }}
                  size="sm"
                  type="button"
                  variant={categoryKey === "all" ? "secondary" : "ghost"}
                >
                  <span>全部能力</span>
                  <span className="text-xs text-muted-foreground">{allApis.length}</span>
                </Button>
                <div className="mt-1 flex flex-col gap-0.5">
                  {categories.map((node) => (
                    <CategoryTreeItem
                      expanded={expanded}
                      key={node.key}
                      node={node}
                      onSelect={selectCategory}
                      selectedKey={categoryKey}
                    />
                  ))}
                </div>
              </nav>

              <section
                aria-label="来源能力列表"
                className="max-h-80 overflow-y-auto border-b md:max-h-none md:border-b-0 md:border-r"
              >
                <div className="sticky top-0 z-10 border-b bg-background px-4 py-3 text-sm text-muted-foreground">
                  找到 {filteredApis.length} 个接口
                  {visibleApis.length < filteredApis.length
                    ? ` · 已显示 ${visibleApis.length} 个`
                    : null}
                </div>
                {filteredApis.length > 0 ? (
                  <div className="flex flex-col p-2">
                    {visibleApis.map((api) => (
                      <Button
                        className="h-auto min-w-0 justify-start whitespace-normal px-3 py-2.5 text-left [content-visibility:auto]"
                        key={`${api.groupCode}:${api.api_name}`}
                        onClick={() => setSelectedApiName(api.api_name)}
                        type="button"
                        variant={
                          selectedApi?.api_name === api.api_name ? "secondary" : "ghost"
                        }
                      >
                        <span className="flex min-w-0 flex-col gap-0.5">
                          <span className="line-clamp-2 break-words">{api.display_name}</span>
                          <span className="break-all font-mono text-xs font-normal text-muted-foreground">
                            {api.api_name}
                          </span>
                        </span>
                      </Button>
                    ))}
                    {visibleApis.length < filteredApis.length ? (
                      <Button
                        className="mt-2"
                        onClick={() =>
                          setVisibleApiLimit((current) => current + API_LIST_PAGE_SIZE)
                        }
                        type="button"
                        variant="outline"
                      >
                        继续显示更多接口
                      </Button>
                    ) : null}
                  </div>
                ) : (
                  <p className="p-6 text-center text-sm text-muted-foreground">
                    当前分类中没有匹配的接口，请调整搜索词或选择其他分类。
                  </p>
                )}
              </section>

              <section
                aria-label="来源能力详情"
                className="min-w-0 overflow-y-auto p-5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring"
                tabIndex={0}
              >
                {selectedApi ? (
                  <ApiDetails api={selectedApi} />
                ) : (
                  <Alert>
                    <AlertTitle>请选择来源能力</AlertTitle>
                    <AlertDescription>从左侧目录或中间列表选择接口后查看详情。</AlertDescription>
                  </Alert>
                )}
              </section>
            </div>
          ) : null}

          <DialogFooter className="px-5 py-4 sm:px-6">
            {catalogQuery.data?.package_documentation_url ? (
              <Button asChild type="button" variant="outline">
                <a
                  href={catalogQuery.data.package_documentation_url}
                  rel="noreferrer"
                  target="_blank"
                >
                  查看全部 API 官方文档
                  <ExternalLink aria-hidden="true" />
                </a>
              </Button>
            ) : null}
            <Button onClick={() => onOpenChange(false)} type="button" variant="outline">
              关闭
            </Button>
          </DialogFooter>
        </div>
      </DialogContent>
    </Dialog>
  );
}

function CategoryTreeItem({
  expanded,
  node,
  onSelect,
  selectedKey,
}: {
  expanded: Set<string>;
  node: CategoryNode;
  onSelect: (node: CategoryNode) => void;
  selectedKey: string;
}) {
  const isExpanded = expanded.has(node.key);
  return (
    <div>
      <Button
        aria-expanded={node.children.length > 0 ? isExpanded : undefined}
        className={cn(
          "h-auto w-full justify-start whitespace-normal py-1.5 pr-2 text-left",
          selectedKey === node.key && "font-semibold",
        )}
        onClick={() => onSelect(node)}
        size="sm"
        style={{ paddingLeft: `${8 + node.path.length * 14}px` }}
        type="button"
        variant={selectedKey === node.key ? "secondary" : "ghost"}
      >
        {node.children.length > 0 ? (
          isExpanded ? (
            <ChevronDown aria-hidden="true" />
          ) : (
            <ChevronRight aria-hidden="true" />
          )
        ) : (
          <span aria-hidden="true" className="size-4 shrink-0" />
        )}
        <span className="min-w-0 flex-1 break-words">{node.label}</span>
        <span className="text-xs font-normal text-muted-foreground">{node.count}</span>
      </Button>
      {isExpanded && node.children.length > 0 ? (
        <div>
          {node.children.map((child) => (
            <CategoryTreeItem
              expanded={expanded}
              key={child.key}
              node={child}
              onSelect={onSelect}
              selectedKey={selectedKey}
            />
          ))}
        </div>
      ) : null}
    </div>
  );
}

function ApiDetails({ api }: { api: ApiItem }) {
  return (
    <div className="flex min-w-0 flex-col gap-5">
      <div className="flex flex-col gap-2">
        <p className="break-words text-xs text-muted-foreground">
          {[api.groupTitle, ...api.category_path].join(" / ")}
        </p>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h3 className="break-words text-lg font-semibold">{api.display_name}</h3>
            <p className="mt-1 break-all font-mono text-sm text-muted-foreground">
              {api.api_name}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Badge variant="secondary">{api.schema_hash ? "库标准定义" : "原始只读接口"}</Badge>
            {api.source_replica_asset_keys.length > 0 ? (
              <Badge variant="outline">已建立 L1 来源副本</Badge>
            ) : null}
          </div>
        </div>
      </div>

      {api.source_replica_asset_keys.length > 0 ? (
        <div className="flex flex-col gap-2">
          <h4 className="text-sm font-medium">L1 来源副本</h4>
          <div className="flex flex-wrap gap-2">
            {api.source_replica_asset_keys.map((assetKey) => (
              <Badge className="font-mono font-normal" key={assetKey} variant="outline">
                {assetKey}
              </Badge>
            ))}
          </div>
        </div>
      ) : null}

      {api.referenced_by.length > 0 ? <div className="flex flex-col gap-2">
        <h4 className="text-sm font-medium">引用此 API 的标准数据</h4>
        <ul className="divide-y rounded-md border">
          {api.referenced_by.map((reference) => (
            <li
              className="flex flex-wrap items-center justify-between gap-2 px-3 py-2.5"
              key={`${api.api_name}:${reference.item_code}`}
            >
              <span className="text-sm">{reference.item_name}</span>
              <Badge className="font-mono font-normal" variant="outline">
                {reference.item_code}
              </Badge>
            </li>
          ))}
        </ul>
      </div> : null}

      <div className="flex flex-col gap-2">
        <h4 className="text-sm font-medium">接口用途</h4>
        <p className="break-words text-sm leading-6 text-muted-foreground">
          {api.description}
        </p>
      </div>

      <div className="flex min-w-0 flex-col gap-2">
        <h4 className="text-sm font-medium">标准字段与单位</h4>
        {api.schema_hash ? <p className="break-all font-mono text-xs text-muted-foreground">{api.schema_hash}</p> : null}
        {api.history_mode ? <p className="text-xs text-muted-foreground">修订口径：{api.history_mode}</p> : null}
        {(api.data_fields?.length ?? 0) > 0 ? (
          <Table>
            <TableHeader><TableRow>
              <TableHead>字段</TableHead><TableHead>类型</TableHead>
              <TableHead>可空</TableHead><TableHead>单位</TableHead>
            </TableRow></TableHeader>
            <TableBody>{(api.data_fields ?? []).map((field) => (
              <TableRow key={field.name}>
                <TableCell className="break-all font-mono text-xs">{field.name}</TableCell>
                <TableCell className="break-all text-xs">{field.type}</TableCell>
                <TableCell>{field.nullable ? "是" : "否"}</TableCell>
                <TableCell>{field.unit ?? "未声明"}</TableCell>
              </TableRow>
            ))}</TableBody>
          </Table>
        ) : <p className="text-sm text-muted-foreground">公共目录未声明字段与单位，不能据此推断原始响应结构。</p>}
      </div>

      <div className="flex flex-col gap-2">
        <h4 className="text-sm font-medium">输入参数</h4>
        {api.parameters.length > 0 ? (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>参数</TableHead>
                <TableHead>类型</TableHead>
                <TableHead>说明</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {api.parameters.map((parameter) => (
                <TableRow key={`${api.api_name}:${parameter.name}`}>
                  <TableCell className="whitespace-nowrap font-mono text-xs">
                    {parameter.name}
                  </TableCell>
                  <TableCell className="whitespace-nowrap text-xs">
                    {parameter.type}
                  </TableCell>
                  <TableCell className="min-w-48 text-sm text-muted-foreground">
                    {parameter.description}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        ) : (
          <p className="text-sm text-muted-foreground">公共目录未声明输入参数，请以对应调用契约为准。</p>
        )}
      </div>

      {api.documentation_url ? (
        <div>
          <Button asChild variant="outline">
            <a href={api.documentation_url} rel="noreferrer" target="_blank">
              查看来源 API 文档
              <ExternalLink aria-hidden="true" />
            </a>
          </Button>
        </div>
      ) : null}
    </div>
  );
}

function buildCategoryTree(groups: ApiGroup[]): CategoryNode[] {
  return groups.map((group) => {
    const root: MutableCategoryNode = {
      children: new Map(),
      count: 0,
      groupCode: group.code,
      key: `group:${group.code}`,
      label: group.title,
      path: [],
    };
    for (const api of group.apis) {
      root.count += 1;
      let current = root;
      const path: string[] = [];
      for (const segment of api.category_path) {
        path.push(segment);
        const key = `group:${group.code}/${path.join("/")}`;
        let child = current.children.get(segment);
        if (!child) {
          child = {
            children: new Map(),
            count: 0,
            groupCode: group.code,
            key,
            label: segment,
            path: [...path],
          };
          current.children.set(segment, child);
        }
        child.count += 1;
        current = child;
      }
    }
    return freezeCategoryNode(root);
  });
}

type MutableCategoryNode = Omit<CategoryNode, "children"> & {
  children: Map<string, MutableCategoryNode>;
};

function freezeCategoryNode(node: MutableCategoryNode): CategoryNode {
  return {
    ...node,
    children: Array.from(node.children.values(), freezeCategoryNode),
  };
}

function indexCategories(nodes: CategoryNode[]) {
  const result = new Map<string, CategoryNode>();
  const visit = (node: CategoryNode) => {
    result.set(node.key, node);
    node.children.forEach(visit);
  };
  nodes.forEach(visit);
  return result;
}

function flattenApis(groups: ApiGroup[]): ApiItem[] {
  return groups.flatMap((group) =>
    group.apis.map((api) => ({
      ...api,
      groupCode: group.code,
      groupTitle: group.title,
    })),
  );
}

function apiMatchesCategory(api: ApiItem, category: CategoryNode) {
  return (
    api.groupCode === category.groupCode &&
    category.path.every((segment, index) => api.category_path[index] === segment)
  );
}

function apiSearchText(api: ApiItem) {
  return [
    api.api_name,
    api.display_name,
    api.description,
    api.groupTitle,
    ...api.category_path,
    ...api.referenced_by.flatMap((reference) => [reference.item_code, reference.item_name]),
    ...api.source_replica_asset_keys,
  ]
    .join(" ")
    .toLocaleLowerCase("zh-CN");
}

function toggleSetItem(current: Set<string>, value: string) {
  const next = new Set(current);
  if (next.has(value)) {
    next.delete(value);
  } else {
    next.add(value);
  }
  return next;
}
