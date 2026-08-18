"use client";

import { useQuery } from "@tanstack/react-query";
import {
  BookOpenText,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  Database,
  Radio,
  Search,
  SearchCode,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useDeferredValue, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { DataPlatformWorkspaceFrame } from "@/features/data-platform/data-platform-workspace-frame";
import {
  LiveStandardDataAccessDialog,
  StandardDataItemDetailsDialog,
} from "@/features/data-platform/standard-data-item-dialogs";
import {
  StandardDataItemManagement,
  type StandardDataManagementFeature,
} from "@/features/data-platform/standard-data-item-management";
import { StandardDataStorageStrategyDetails } from "@/features/data-platform/standard-data-storage-strategy";
import {
  DataPlatformEmptyState,
  DataPlatformErrorState,
} from "@/features/data-platform/data-platform-presenters";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";
import { cn } from "@/lib/utils";
import type { StandardDataItemRead } from "@/types/data-platform";

type CategoryNode = {
  children: CategoryNode[];
  count: number;
  key: string;
  label: string;
  path: string[];
};

const CATEGORY_GUIDE = [
  { label: "股票", description: "A 股基础资料、行情、估值、复权、财务、公司行为和行业分类。" },
  { label: "指数", description: "中国指数行情，以及指数成分和权重。" },
  { label: "基金", description: "公募基金基础资料，以及场内基金和 ETF 行情。" },
  { label: "宏观经济", description: "国内生产总值、物价、采购经理指数等经济指标。" },
  { label: "利率", description: "银行间市场等利率数据。" },
] as const;

const CATEGORY_ORDER = [
  "股票",
  "股票/A 股",
  "股票/A 股/基础数据",
  "股票/A 股/行情数据",
  "股票/A 股/估值数据",
  "股票/A 股/复权数据",
  "股票/A 股/财务数据",
  "股票/A 股/公司行为",
  "股票/A 股/行业分类",
  "指数",
  "指数/中国指数",
  "指数/中国指数/行情数据",
  "指数/中国指数/成分与权重",
  "基金",
  "基金/公募基金",
  "基金/公募基金/基础数据",
  "基金/公募基金/行情数据",
  "宏观经济",
  "宏观经济/中国",
  "宏观经济/中国/经济指标",
  "利率",
  "利率/中国",
  "利率/中国/银行间利率",
] as const;

const CATEGORY_ORDER_BY_KEY = new Map<string, number>(
  CATEGORY_ORDER.map((key, index) => [key, index]),
);

export function DataAssetsWorkspace({
  initialFeature,
  initialItemCode,
}: {
  initialFeature?: string;
  initialItemCode?: string;
} = {}) {
  const { client, isAuthenticated } = useDataPlatformClient();
  const [query, setQuery] = useState("");
  const [categoryKey, setCategoryKey] = useState("all");
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set());
  const [selectedCode, setSelectedCode] = useState<string | null>(initialItemCode ?? null);
  const deferredQuery = useDeferredValue(query.trim().toLocaleLowerCase("zh-CN"));
  const catalogQuery = useQuery({
    enabled: Boolean(client),
    queryFn: ({ signal }) => client!.listStandardData(undefined, signal),
    queryKey: dataPlatformQueryKeys.standardData.list(""),
  });
  const items = useMemo(() => catalogQuery.data?.items ?? [], [catalogQuery.data]);
  const categories = useMemo(() => buildCategoryTree(items), [items]);
  const categoryByKey = useMemo(() => indexCategories(categories), [categories]);
  const selectedCategory = categoryByKey.get(categoryKey);
  useEffect(() => {
    if (categories.length === 0) return;
    setExpanded((current) => {
      if (current.size > 0) return current;
      return new Set(
        categories.flatMap((category) => [
          category.key,
          ...category.children.map((child) => child.key),
        ]),
      );
    });
  }, [categories]);
  const filteredItems = useMemo(() => {
    return items.filter((item) => {
      if (
        selectedCategory &&
        !selectedCategory.path.every((part, index) => item.category_path[index] === part)
      ) {
        return false;
      }
      return !deferredQuery || itemSearchText(item).includes(deferredQuery);
    });
  }, [deferredQuery, items, selectedCategory]);
  const selectedItem =
    filteredItems.find((item) => item.code === selectedCode) ?? filteredItems[0] ?? null;

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能查看标准数据目录。</LoginRequiredState>;
  }

  return (
    <DataPlatformWorkspaceFrame
      description="在这里查找研究和回测可直接使用的数据。平台会统一字段、时间与单位，并保留固定来源和转换证据。"
      title="标准数据"
    >
      <Alert>
        <Database aria-hidden="true" />
        <AlertTitle>目录在 WealthOS，L1—L4 技术事实在 WealthQuant</AlertTitle>
        <AlertDescription>
          持久化数据以 WealthQuant 不可变 Snapshot、manifest 和 Parquet 为准；平台只提供目录、来源控制、权限与结构化运行入口。盘中实时数据仍按次查询且不落入 L1—L4。
        </AlertDescription>
      </Alert>

      <Card className="overflow-hidden">
        <CardHeader className="gap-4 border-b">
          <div>
            <CardTitle>标准数据目录</CardTitle>
            <CardDescription>
              按对象、市场和主题浏览，或直接搜索名称、字段与来源 API。选中数据后，可在右侧查看口径、存储和接入方式。
            </CardDescription>
          </div>
          <div className="relative max-w-xl">
            <Search
              aria-hidden="true"
              className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
            />
            <Input
              aria-label="搜索标准数据"
              className="pl-9"
              onChange={(event) => {
                setQuery(event.target.value);
                setCategoryKey("all");
              }}
              placeholder="搜索名称、字段或 API，例如：市盈率、daily_basic"
              value={query}
            />
          </div>
        </CardHeader>

        {catalogQuery.isPending ? (
          <CardContent className="flex min-h-80 items-center justify-center p-6">
            <LoadingState>正在加载标准数据目录…</LoadingState>
          </CardContent>
        ) : null}
        {catalogQuery.isError ? (
          <CardContent className="p-6">
            <DataPlatformErrorState
              error={catalogQuery.error}
              onRetry={() => void catalogQuery.refetch()}
            />
          </CardContent>
        ) : null}
        {catalogQuery.isSuccess ? (
          <CardContent className="grid min-h-[640px] p-0 lg:h-[calc(100vh-12rem)] lg:max-h-[800px] lg:grid-cols-[264px_300px_minmax(0,1fr)]">
            <nav
              aria-label="标准数据分类"
              className="max-h-72 overflow-y-auto border-b p-3 lg:max-h-none lg:border-b-0 lg:border-r"
            >
              <div className="mb-2 flex items-center justify-between gap-2 px-2">
                <div className="min-w-0">
                  <p className="text-xs font-medium">按分类浏览</p>
                  <p className="mt-0.5 text-xs text-muted-foreground">对象 → 范围 → 主题</p>
                </div>
                <Popover>
                  <PopoverTrigger asChild>
                    <Button className="shrink-0 gap-1.5" size="sm" type="button" variant="ghost">
                      <CircleHelp aria-hidden="true" className="size-3.5" />
                      分类说明
                    </Button>
                  </PopoverTrigger>
                  <PopoverContent
                    align="start"
                    className="w-[min(24rem,calc(100vw-2rem))]"
                    side="right"
                  >
                    <h3 className="text-sm font-semibold">标准数据如何分类</h3>
                    <p className="mt-2 text-sm leading-6 text-muted-foreground">
                      第一层选择数据对象，第二层选择市场或适用范围，第三层选择数据主题。实时和历史数据归在同一个数据对象下，便于一起查找。
                    </p>
                    <div className="mt-3 grid gap-2">
                      {CATEGORY_GUIDE.map((category) => (
                        <div className="text-sm" key={category.label}>
                          <span className="font-medium">{category.label}：</span>
                          <span className="text-muted-foreground">{category.description}</span>
                        </div>
                      ))}
                    </div>
                  </PopoverContent>
                </Popover>
              </div>
              <Button
                className="h-auto w-full justify-between px-2 py-2"
                onClick={() => setCategoryKey("all")}
                size="sm"
                type="button"
                variant={categoryKey === "all" ? "secondary" : "ghost"}
              >
                <span>全部标准数据</span>
                <span className="text-xs text-muted-foreground">{items.length}</span>
              </Button>
              <div className="mt-1 flex flex-col gap-0.5">
                {categories.map((node) => (
                  <CategoryTreeItem
                    expanded={expanded}
                    key={node.key}
                    node={node}
                    onSelect={(selected) => {
                      setCategoryKey(selected.key);
                      if (selected.children.length > 0) {
                        setExpanded((current) => toggleSetItem(current, selected.key));
                      }
                    }}
                    selectedKey={categoryKey}
                  />
                ))}
              </div>
            </nav>

            <section
              aria-label="标准数据列表"
              className="max-h-96 overflow-y-auto border-b lg:max-h-none lg:border-b-0 lg:border-r"
            >
              <div className="sticky top-0 z-10 border-b bg-background px-4 py-3 text-sm text-muted-foreground">
                <span className="block truncate text-foreground">
                  {selectedCategory ? selectedCategory.path.join(" / ") : "全部标准数据"}
                </span>
                <span className="mt-0.5 block">找到 {filteredItems.length} 项标准数据</span>
              </div>
              {filteredItems.length > 0 ? (
                <div className="flex flex-col p-2">
                  {filteredItems.map((item) => (
                    <Button
                      className="h-auto min-w-0 justify-start whitespace-normal px-3 py-3 text-left"
                      key={item.code}
                      onClick={() => setSelectedCode(item.code)}
                      type="button"
                      variant={selectedItem?.code === item.code ? "secondary" : "ghost"}
                    >
                      <span className="flex min-w-0 flex-1 flex-col gap-1">
                        <span className="flex items-center gap-2">
                          {item.update_policy.storage_mode === "persisted" ? (
                            <Database aria-hidden="true" className="size-3.5 shrink-0" />
                          ) : (
                            <Radio aria-hidden="true" className="size-3.5 shrink-0" />
                          )}
                          <span className="line-clamp-2">{item.name}</span>
                        </span>
                        <span className="break-all font-mono text-xs font-normal text-muted-foreground">
                          {item.code}
                        </span>
                      </span>
                    </Button>
                  ))}
                </div>
              ) : (
                <DataPlatformEmptyState
                  action={
                    items.length === 0 ? (
                      <Button onClick={() => void catalogQuery.refetch()} size="sm" type="button">
                        重新加载目录
                      </Button>
                    ) : (
                      <Button
                        onClick={() => {
                          setCategoryKey("all");
                          setQuery("");
                        }}
                        size="sm"
                        type="button"
                        variant="outline"
                      >
                        清除筛选
                      </Button>
                    )
                  }
                  title="没有匹配的标准数据"
                >
                  请调整搜索词或选择其他分类。
                </DataPlatformEmptyState>
              )}
            </section>

            <section aria-label="标准数据详情" className="min-w-0 overflow-y-auto p-5 lg:p-6">
              {selectedItem ? (
                <StandardDataDetails
                  initialFeature={
                    selectedItem.code === initialItemCode
                      ? normalizeDialogFeature(initialFeature)
                      : null
                  }
                  item={selectedItem}
                  key={selectedItem.code}
                />
              ) : (
                <Alert>
                  <AlertTitle>请选择标准数据</AlertTitle>
                  <AlertDescription>从左侧分类或中间列表选择后查看详情。</AlertDescription>
                </Alert>
              )}
            </section>
          </CardContent>
        ) : null}
      </Card>
    </DataPlatformWorkspaceFrame>
  );
}

function StandardDataDetails({
  initialFeature,
  item,
}: {
  initialFeature: "details" | StandardDataManagementFeature | null;
  item: StandardDataItemRead;
}) {
  const persisted = item.update_policy.storage_mode === "persisted";
  const [activeFeature, setActiveFeature] = useState<
    "details" | StandardDataManagementFeature | null
  >(initialFeature);
  const managementFeature =
    activeFeature && activeFeature !== "details" ? activeFeature : null;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3">
        <p className="text-xs text-muted-foreground">{item.category_path.join(" / ")}</p>
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-xl font-semibold tracking-tight">{item.name}</h2>
          <Badge variant={persisted ? "secondary" : "outline"}>
            {persisted ? "WealthQuant L2" : "实时直取"}
          </Badge>
        </div>
        <p className="text-sm leading-6 text-muted-foreground">{item.description}</p>
        <p className="font-mono text-xs text-muted-foreground">{item.code}</p>
      </div>

      <DetailsBlock title="一行数据代表什么">
        <p className="text-sm leading-6">{item.grain}</p>
        <p className="mt-2 text-sm text-muted-foreground">
          唯一键：<span className="font-mono">{item.primary_key.join(" + ")}</span>
        </p>
      </DetailsBlock>

      {persisted && item.storage_strategy ? (
        <DetailsBlock title="主键与分区规则">
          <StandardDataStorageStrategyDetails item={item} />
        </DetailsBlock>
      ) : null}

      <DetailsBlock title="更新方式">
        <div className="grid gap-3 sm:grid-cols-2">
          <Definition label="更新频率" value={item.update_policy.cadence} />
          <Definition
            label="保存方式"
            value={persisted ? "转换为标准数据后保存" : "每次调用获取，不保存"}
          />
        </div>
        <p className="mt-3 text-sm leading-6 text-muted-foreground">
          {item.update_policy.description}
        </p>
      </DetailsBlock>

      <DetailsBlock title="固定来源">
        <p className="mb-3 text-sm leading-6 text-muted-foreground">
          {item.fusion_strategy}
        </p>
        <div className="flex flex-wrap gap-2">
          {item.sources.map((source) => (
            <Badge key={`${source.connector_code}:${source.api_name}`} variant="outline">
              {source.package_name} · {source.api_name} · {sourceRoleLabel(source.role)}
            </Badge>
          ))}
        </div>
      </DetailsBlock>

      <DetailsBlock title="管理与查看">
        <p className="mb-3 text-sm text-muted-foreground">
          每个功能独立打开，不会离开标准数据目录；关闭后仍保留当前分类、搜索和所选数据项。
        </p>
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
          <FeatureButton
            description="字段、来源和转换规则"
            icon={BookOpenText}
            label="数据详情"
            onClick={() => setActiveFeature("details")}
          />
          {persisted ? (
            <>
              <FeatureButton
                description="权威 Snapshot、Parquet 与冻结的 L1 输入"
                icon={Database}
                label="Snapshot 与分区"
                onClick={() => setActiveFeature("storage")}
              />
              <FeatureButton
                description="本地 Python 与平台只读 API"
                icon={SearchCode}
                label="查询与接入"
                onClick={() => setActiveFeature("access")}
              />
            </>
          ) : (
            <FeatureButton
              description="实时预览和三种调用示例"
              icon={SearchCode}
              label="查询与接入"
              onClick={() => setActiveFeature("access")}
            />
          )}
        </div>
      </DetailsBlock>

      <StandardDataItemDetailsDialog
        item={item}
        onOpenChange={(open) => {
          if (!open) setActiveFeature(null);
        }}
        open={activeFeature === "details"}
      />
      {persisted ? (
        <StandardDataItemManagement
          activeFeature={managementFeature}
          item={item}
          onFeatureChange={setActiveFeature}
        />
      ) : (
        <LiveStandardDataAccessDialog
          item={item}
          onOpenChange={(open) => {
            if (!open) setActiveFeature(null);
          }}
          open={activeFeature === "access"}
        />
      )}
    </div>
  );
}

function normalizeDialogFeature(
  feature: string | undefined,
): "details" | StandardDataManagementFeature | null {
  if (
    feature === "details" ||
    feature === "storage" ||
    feature === "access"
  ) {
    return feature;
  }
  return null;
}

function FeatureButton({
  description,
  icon: Icon,
  label,
  onClick,
}: {
  description: string;
  icon: LucideIcon;
  label: string;
  onClick: () => void;
}) {
  return (
    <Button
      className="h-auto min-w-0 justify-start gap-3 whitespace-normal px-3 py-3 text-left"
      onClick={onClick}
      type="button"
      variant="outline"
    >
      <Icon aria-hidden="true" className="size-4 shrink-0" />
      <span className="min-w-0">
        <span className="block text-sm font-medium">{label}</span>
        <span className="mt-0.5 block text-xs font-normal text-muted-foreground">
          {description}
        </span>
      </span>
    </Button>
  );
}

function DetailsBlock({ children, title }: { children: ReactNode; title: string }) {
  return (
    <section>
      <h3 className="mb-3 text-sm font-semibold">{title}</h3>
      {children}
    </section>
  );
}

function Definition({
  label,
  mono = false,
  value,
}: {
  label: string;
  mono?: boolean;
  value: string;
}) {
  return (
    <div className="rounded-lg bg-muted/50 p-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className={cn("mt-1 break-words text-sm", mono && "font-mono text-xs")}>{value}</p>
    </div>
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
  const depth = node.path.length - 1;
  return (
    <div>
      <Button
        className="h-auto w-full justify-between gap-2 py-2 pr-2"
        onClick={() => onSelect(node)}
        style={{ paddingLeft: `${8 + depth * 16}px` }}
        title={categoryDescription(node)}
        type="button"
        variant={selectedKey === node.key ? "secondary" : "ghost"}
      >
        <span className="flex min-w-0 items-center gap-1.5">
          {node.children.length > 0 ? (
            isExpanded ? (
              <ChevronDown aria-hidden="true" className="size-3.5 shrink-0" />
            ) : (
              <ChevronRight aria-hidden="true" className="size-3.5 shrink-0" />
            )
          ) : (
            <span className="w-3.5" />
          )}
          <span className="truncate">{node.label}</span>
        </span>
        <span className="text-xs text-muted-foreground">{node.count}</span>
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

function buildCategoryTree(items: StandardDataItemRead[]) {
  const roots: CategoryNode[] = [];
  for (const item of items) {
    let level = roots;
    const path: string[] = [];
    for (const label of item.category_path) {
      path.push(label);
      const key = path.join("/");
      let node = level.find((candidate) => candidate.key === key);
      if (!node) {
        node = { children: [], count: 0, key, label, path: [...path] };
        level.push(node);
      }
      node.count += 1;
      level = node.children;
    }
  }
  return sortCategoryNodes(roots);
}

function sortCategoryNodes(nodes: CategoryNode[]): CategoryNode[] {
  return nodes
    .map((node) => ({ ...node, children: sortCategoryNodes(node.children) }))
    .sort((left, right) => {
      const leftOrder = CATEGORY_ORDER_BY_KEY.get(left.key) ?? Number.MAX_SAFE_INTEGER;
      const rightOrder = CATEGORY_ORDER_BY_KEY.get(right.key) ?? Number.MAX_SAFE_INTEGER;
      return leftOrder - rightOrder || left.label.localeCompare(right.label, "zh-CN");
    });
}

function categoryDescription(node: CategoryNode) {
  if (node.path.length === 1) {
    return CATEGORY_GUIDE.find((category) => category.label === node.label)?.description;
  }
  if (node.path.length === 2) {
    return `${node.label}范围内的标准数据，共 ${node.count} 项。`;
  }
  return `${node.label}主题，共 ${node.count} 项标准数据。`;
}

function indexCategories(roots: CategoryNode[]) {
  const result = new Map<string, CategoryNode>();
  function visit(node: CategoryNode) {
    result.set(node.key, node);
    node.children.forEach(visit);
  }
  roots.forEach(visit);
  return result;
}

function itemSearchText(item: StandardDataItemRead) {
  return [
    item.code,
    item.name,
    item.description,
    ...item.category_path,
    ...item.fields.flatMap((field) => [field.name, field.display_name, field.description]),
    ...item.sources.flatMap((source) => [
      source.package_name,
      source.api_name,
      source.description,
    ]),
  ]
    .join(" ")
    .toLocaleLowerCase("zh-CN");
}

function sourceRoleLabel(role: string) {
  return (
    {
      component: "必需组合输入",
      primary: "固定来源",
    }[role] ?? role
  );
}

function toggleSetItem(current: Set<string>, key: string) {
  const next = new Set(current);
  if (next.has(key)) {
    next.delete(key);
  } else {
    next.add(key);
  }
  return next;
}
