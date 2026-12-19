"use client";

import { ContentLayout } from "@/components/ui/content-layout";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowLeft,
  BookOpenText,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  Database,
  Search,
  SearchCode,
} from "lucide-react";
import Link from "next/link";
import type { LucideIcon } from "lucide-react";
import { lazy, Suspense, useDeferredValue, useEffect, useMemo, useRef, useState } from "react";
import type { MouseEventHandler, ReactNode } from "react";

import { InlineGroup } from "@/components/layout/inline-group";
import { ListDetailButton } from "@/components/layout/list-detail-button";
import { WorkspaceSplit } from "@/components/layout/page-layout";
import { useListDetail } from "@/components/layout/use-list-detail";
import { Alert, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import { DataPlatformWorkspaceFrame } from "@/features/data-platform/data-platform-workspace-frame";
import {
  StandardDataItemDetailsDialog,
} from "@/features/data-platform/standard-data-item-dialogs";
import type { StandardDataManagementFeature } from "@/features/data-platform/standard-data-item-management";
import { StandardDataStorageStrategyDetails } from "@/features/data-platform/standard-data-storage-strategy";
import {
  DataPlatformEmptyState,
  DataPlatformErrorState,
} from "@/features/data-platform/data-platform-presenters";
import { useDataPlatformClient } from "@/features/data-platform/use-data-platform-client";
import { dataPlatformQueryKeys } from "@/lib/data-platform-query-keys";
import { cn } from "@/lib/utils";
import type { StandardDataItemRead } from "@/types/data-platform";

const StandardDataItemManagement = lazy(() =>
  import("./standard-data-item-management").then((module) => ({
    default: module.StandardDataItemManagement,
  })),
);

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
  initialFactors,
}: {
  initialFeature?: string;
  initialItemCode?: string;
  initialFactors?: string[];
} = {}) {
  const { client, isAuthenticated } = useDataPlatformClient();
  const [query, setQuery] = useState("");
  const [categoryKey, setCategoryKey] = useState("all");
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set());
  const [selectedCode, setSelectedCode] = useState<string | null>(initialItemCode ?? null);
  const { pane, openPane, listRef, detailRef } = useListDetail(initialItemCode ? "detail" : "list");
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

  const showingDetail = pane === "detail" && selectedItem !== null;

  if (!isAuthenticated || !client) {
    return <LoginRequiredState>登录后才能查看标准数据目录。</LoginRequiredState>;
  }

  return (
    <DataPlatformWorkspaceFrame
      description="查看数据的统一口径与字段。准备或查询数据时，以可用的固定版本为准。"
      title="标准数据"
    >
      <Card className="overflow-hidden" density={catalogQuery.data ? "flush" : "default"}>
        <CardHeader layout="section" className={cn(showingDetail && "hidden xl:flex")}>
          <Field className="grid gap-2 xl:grid-cols-[minmax(16rem,32rem)_minmax(0,1fr)] xl:items-center xl:gap-4">
            <div className="relative">
              <Search
                aria-hidden="true"
                className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
              />
              <Input
                aria-describedby="standard-data-search-hint"
                aria-label="搜索标准数据"
                className="pl-9"
                onChange={(event) => {
                  setQuery(event.target.value);
                  setCategoryKey("all");
                  openPane("list", false);
                }}
                placeholder="搜索标准数据"
                type="search"
                value={query}
              />
            </div>
            <FieldDescription className="xl:nth-last-2:mt-0" id="standard-data-search-hint">
              可跨分类搜索名称、字段或接口，例如市盈率、daily_basic。
            </FieldDescription>
          </Field>
        </CardHeader>

        {catalogQuery.isPending ? (
          <CardContent className="flex min-h-80 items-center justify-center p-6">
            <LoadingState>正在加载标准数据目录…</LoadingState>
          </CardContent>
        ) : null}
        {catalogQuery.isError ? (
          <CardContent>
            <DataPlatformErrorState
              error={catalogQuery.error}
              onRetry={() => void catalogQuery.refetch()}
            />
          </CardContent>
        ) : null}
        {catalogQuery.isSuccess ? (
          <WorkspaceSplit asChild columns="catalog" className="items-stretch gap-0 xl:h-[min(48rem,max(28rem,calc(100dvh-13rem)))]"><CardContent className="p-0">
            <nav
              aria-label="标准数据分类"
              className={cn("max-h-52 min-h-0 overflow-y-auto border-b bg-muted/25 px-3 pb-3 pt-1 md:max-h-96 md:border-b-0 md:border-r xl:max-h-none",
                showingDetail && "hidden xl:block")}
            >
              <div className="flex min-h-11 items-center justify-between gap-2 px-2">
                <div className="min-w-0">
                  <p className="text-xs font-medium">分类</p>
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
                aria-pressed={categoryKey === "all"}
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
              ref={listRef}
              tabIndex={-1}
              className={cn("max-h-96 min-h-0 scroll-mt-20 overflow-y-auto xl:max-h-none xl:border-r",
                showingDetail && "hidden xl:block")}
            >
              <div className="sticky top-0 z-10 flex min-h-12 items-center border-b bg-card px-4 text-sm font-medium text-muted-foreground" role="status">
                {filteredItems.length} 项{deferredQuery ? "搜索结果" : "标准数据"}
              </div>
              {filteredItems.length > 0 ? (
                <div className="flex flex-col p-2">
                  {filteredItems.map((item) => (
                    <ListDetailButton
                      key={item.code}
                      selected={selectedItem?.code === item.code}
                      onClick={() => {
                        setSelectedCode(item.code);
                        openPane("detail");
                      }}
                    >
                      <span className="flex min-w-0 flex-1 flex-col gap-1">
                        <span className="flex items-center gap-2">
                          <Database aria-hidden="true" className="size-3.5 shrink-0" />
                          <span className="line-clamp-2">{item.name}</span>
                        </span>
                        <span className="break-all font-mono text-xs font-normal text-muted-foreground">
                          {item.code}
                        </span>
                      </span>
                    </ListDetailButton>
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
                />
              )}
            </section>

            <section
              aria-label="标准数据详情"
              ref={detailRef}
              tabIndex={-1}
              className={cn("min-h-0 min-w-0 scroll-mt-20 p-4 sm:p-5 md:col-span-2 xl:col-auto xl:overflow-y-auto xl:p-6",
                !showingDetail && "hidden xl:block")}
            >
              <Button className="-ml-2 mb-3 xl:hidden" variant="ghost" size="sm" type="button"
                onClick={() => openPane("list")}><ArrowLeft aria-hidden="true" data-icon="inline-start" />返回数据目录</Button>
              {selectedItem ? (
                <StandardDataDetails
                  initialFeature={
                    selectedItem.code === initialItemCode
                      ? normalizeDialogFeature(initialFeature)
                      : null
                  }
                  initialFactors={selectedItem.code === initialItemCode ? initialFactors : undefined}
                  item={selectedItem}
                  key={selectedItem.code}
                />
              ) : (
                <Alert>
                  <AlertTitle>暂无可显示的详情</AlertTitle>
                </Alert>
              )}
            </section>
          </CardContent></WorkspaceSplit>
        ) : null}
      </Card>
    </DataPlatformWorkspaceFrame>
  );
}

function StandardDataDetails({
  initialFeature,
  initialFactors,
  item,
}: {
  initialFeature: "details" | StandardDataManagementFeature | null;
  initialFactors?: string[];
  item: StandardDataItemRead;
}) {
  const [activeFeature, setActiveFeature] = useState<
    "details" | StandardDataManagementFeature | null
  >(initialFeature);
  const managementTrigger = useRef<HTMLElement | null>(null);
  const persisted = item.update_policy.storage_mode === "persisted";
  const managementFeature =
    persisted && activeFeature && activeFeature !== "details" ? activeFeature : null;

  return (
    <div className="flex flex-col gap-6">
      <ContentLayout spacing="compact">
        <p className="text-xs text-muted-foreground">{item.category_path.join(" / ")}</p>
        <h2 className="text-[1.375rem] font-semibold leading-tight tracking-tight">{item.name}</h2>
        <p className="text-sm leading-6 text-muted-foreground">{item.description}</p>
        <p className="font-mono text-xs text-muted-foreground">{item.code}</p>
      </ContentLayout>

      <DetailsBlock title="一行数据代表什么">
        <p className="text-sm leading-6">{item.grain}</p>
        {item.storage_strategy ? null : (
          <p className="mt-2 text-sm text-muted-foreground">
            唯一键：<span className="font-mono">{item.primary_key.join(" + ")}</span>
          </p>
        )}
      </DetailsBlock>

      {item.storage_strategy ? (
        <DetailsBlock title="主键与分区规则">
          <StandardDataStorageStrategyDetails item={item} />
        </DetailsBlock>
      ) : null}

      <DetailsBlock title="更新方式">
        <ContentLayout layout="pair" spacing="compact">
          <Definition label="更新频率" value={item.update_policy.cadence} />
          <Definition
            label="保存方式"
            value={persisted ? "固定数据版本" : item.update_policy.storage_mode === "registered_document"
              ? "按来源登记原始证据" : "按来源缓存观察数据"}
          />
        </ContentLayout>
        <p className="mt-3 text-sm leading-6 text-muted-foreground">
          {item.update_policy.description}
        </p>
      </DetailsBlock>

      <DetailsBlock title="固定来源">
        <p className="mb-3 text-sm leading-6 text-muted-foreground">
          {item.fusion_strategy}
        </p>
        <InlineGroup align="stretch">
          {item.sources.map((source) => (
            <Button asChild size="sm" variant="outline" key={`${source.connector_code}:${source.api_name}`}>
              <Link href={`/data/sources?connector=${encodeURIComponent(source.connector_code)}`}>
                {source.package_name} · {source.api_name} · {sourceRoleLabel(source.role)}
              </Link>
            </Button>
          ))}
        </InlineGroup>
      </DetailsBlock>

      <DetailsBlock title="管理与查看">
        <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
          {item.code === "cn_a_daily_bars" && <FeatureButton
            icon={BookOpenText}
            label="输入配置与版本锁定"
            onClick={(event) => { managementTrigger.current = event.currentTarget; setActiveFeature("inputs"); }}
          />}
          {item.code === "cn_a_daily_bars" && <FeatureButton
            icon={Database}
            label="数据准备"
            onClick={(event) => { managementTrigger.current = event.currentTarget; setActiveFeature("prepare"); }}
          />}
          <FeatureButton
            icon={BookOpenText}
            label="数据详情"
            onClick={(event) => { managementTrigger.current = event.currentTarget; setActiveFeature("details"); }}
          />
          {persisted ? <FeatureButton
            icon={Database}
            label="固定数据版本"
            onClick={(event) => { managementTrigger.current = event.currentTarget; setActiveFeature("storage"); }}
          /> : null}
          {persisted ? <FeatureButton
            icon={SearchCode}
            label="查询预览"
            onClick={(event) => { managementTrigger.current = event.currentTarget; setActiveFeature("access"); }}
          /> : null}
        </div>
      </DetailsBlock>

      <StandardDataItemDetailsDialog
        item={item}
        onOpenChange={(open) => {
          if (!open) setActiveFeature(null);
        }}
        open={activeFeature === "details"}
        returnFocusRef={managementTrigger}
      />
      {managementFeature ? (
        <Suspense fallback={<LoadingState>正在打开数据管理…</LoadingState>}>
          <StandardDataItemManagement
            activeFeature={managementFeature}
            initialFactors={initialFactors}
            item={item}
            onFeatureChange={setActiveFeature}
            returnFocusRef={managementTrigger}
          />
        </Suspense>
      ) : null}
    </div>
  );
}

function normalizeDialogFeature(
  feature: string | undefined,
): "details" | StandardDataManagementFeature | null {
  if (
    feature === "details" ||
    feature === "storage" ||
    feature === "access" ||
    feature === "prepare" ||
    feature === "inputs"
  ) {
    return feature;
  }
  return null;
}

function FeatureButton({
  icon: Icon,
  label,
  onClick,
}: {
  icon: LucideIcon;
  label: string;
  onClick: MouseEventHandler<HTMLButtonElement>;
}) {
  return (
    <Button
      className="h-auto min-w-0 justify-start gap-3 whitespace-normal px-3 py-3 text-left"
      onClick={onClick}
      type="button"
      variant="outline"
    >
      <Icon aria-hidden="true" className="size-4 shrink-0" />
      <span className="min-w-0">{label}</span>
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
        aria-expanded={node.children.length ? isExpanded : undefined}
        aria-pressed={selectedKey === node.key}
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
