"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import { WorkspaceBoardControls, WorkspaceBoardInfo } from "@/components/layout/workspace-board-controls";
import { WorkspaceBoardFrame, WorkspaceBoardHeader } from "@/components/layout/workspace-board-layout";
import { type WorkspaceBoardColumn, WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { useSession } from "@/features/auth/session-context";
import { MetricChartButton } from "@/features/metrics/metric-history";
import { fetchFactorCatalog } from "@/lib/api/factor-catalog";
import { factorComparisonHref } from "@/lib/api/factor-comparisons";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import {
  ALL_FACTORS,
  DEFAULT_FACTOR_PAGE_SIZE,
  FACTOR_CATALOG_PATH,
  FACTOR_PAGE_SIZES,
  type FactorCatalogQuery,
  factorCatalogHref,
  factorCatalogQueryString,
  factorDetailHref,
  factorStatuses,
  isFactorSortColumn,
  parseFactorCatalogQuery,
} from "./factor-catalog-query";
import {
  FactorStatus,
  FactorUsageTags,
  factorCategoryLabel,
  factorCoverageLabel,
  factorPresentationStatus,
  factorUsageLabels,
} from "./factor-presentation";
import { FactorReadError } from "./factor-read-error";

type Catalog = OpenApiSchemas["FactorCatalogRead"];
type Entry = OpenApiSchemas["FactorCatalogEntryRead"];
type CatalogProps = { initialQuery?: FactorCatalogQuery };
type SortColumn = NonNullable<FactorCatalogQuery["sort"]>["column"];

const initialView = parseFactorCatalogQuery(new URLSearchParams());
const statusOptions = { [ALL_FACTORS]: "全部状态", ...factorStatuses };
const catalogDescription = "查找因子的计算口径、研究含义与使用状态。";

function CatalogActions() {
  return <>
    <MetricChartButton title="因子与指标图表">指标图表</MetricChartButton>
    <Button asChild size="sm" variant="outline"><Link href="/quant/factors/research">因子研究卡片</Link></Button>
    <Button asChild size="sm" variant="outline"><Link href={factorComparisonHref()}>比较已保存评估</Link></Button>
  </>;
}

export function FactorCatalogWorkspace({ initialQuery = initialView }: CatalogProps) {
  const { accessToken, user } = useSession();
  const catalog = useQuery({
    queryKey: ["factor-catalog", user?.id],
    queryFn: ({ signal }) => fetchFactorCatalog(accessToken!, signal),
    enabled: Boolean(accessToken),
    retry: false,
  });

  if (accessToken && catalog.data) {
    return <CatalogResults key={JSON.stringify([user?.id, initialQuery])} catalog={catalog.data} initialQuery={initialQuery} />;
  }
  return <WorkspaceBoardFrame title="因子目录" description={catalogDescription} actions={<CatalogActions />}>
    <Card><CardContent>
      {catalog.isError ? <FactorReadError error={catalog.error} retry={() => void catalog.refetch()} />
        : <LoadingState>正在读取因子目录</LoadingState>}
    </CardContent></Card>
  </WorkspaceBoardFrame>;
}

function normalizeSearch(value: string) {
  return value.normalize("NFKC").toLowerCase().replace(/[\s_-]+/g, "");
}

function catalogRow(entry: Entry) {
  const { category, coverage, definition } = entry;
  const status = factorPresentationStatus(coverage, definition);
  const { name, code: identifier, formula: calculation } = coverage;
  const meaning = definition?.meaning?.trim() || "";
  const scope = status === "missing" ? "" : coverage.note.trim();
  const reason = status === "missing" ? coverage.note : definition?.availability_reason;
  const tags = coverage.usage_tags ?? [];
  const consolidated = (entry.consolidated ?? []).map((item) => ({
    ...item,
    search: [item.previous, item.previous_code, item.previous_label, item.previous_category.code,
      item.previous_category.name, item.previous_category.group_name]
      .flatMap((value) => value ? [normalizeSearch(value)] : []),
  }));
  return {
    id: definition?.name ?? identifier,
    category,
    definition,
    coverage,
    status,
    name,
    identifier,
    calculation,
    meaning: meaning !== calculation ? meaning : "",
    scope: scope !== calculation && scope !== meaning ? scope : "",
    reason,
    tags,
    consolidated,
    search: [
      name, identifier, definition?.name, definition?.description, calculation, meaning, scope,
      reason, category.code, category.name, category.group_name, factorStatuses[status],
      ...tags.map((tag) => factorUsageLabels[tag]),
    ].flatMap((value) => value ? [normalizeSearch(value)] : []),
  };
}

type CatalogRow = ReturnType<typeof catalogRow>;

function initialSelection(categories: Catalog["categories"], view: FactorCatalogQuery): FactorCatalogQuery {
  const category = categories.find(({ code }) => code === view.category);
  const group = categories.find(({ group_code }) => group_code === view.group);
  return { ...view, group: category?.group_code ?? group?.group_code ?? ALL_FACTORS, category: category?.code ?? ALL_FACTORS };
}

function CatalogResults({ catalog, initialQuery }: { catalog: Catalog; initialQuery: FactorCatalogQuery }) {
  const { categories, entries, research_card_counts: researchCardCounts } = catalog;
  const [view, setView] = useState(() => initialSelection(categories, initialQuery));
  const { rows, counts } = useMemo(() => {
    const counts = new Map<string, number>();
    for (const entry of entries) counts.set(entry.category.code, (counts.get(entry.category.code) ?? 0) + 1);
    return { rows: entries.map(catalogRow), counts };
  }, [entries]);
  const groups = [...new Map(categories.map(({ group_code, group_name }) => [group_code, group_name]))];
  const grouped = categories.filter(({ group_code }) => view.group === ALL_FACTORS || group_code === view.group);
  const selected = grouped.find(({ code }) => code === view.category);
  const terms = view.search.normalize("NFKC").trim().split(/\s+/).filter(Boolean).map(normalizeSearch).filter(Boolean);
  const inScope = (category: Entry["category"]) => (view.group === ALL_FACTORS || category.group_code === view.group)
    && (!selected || category.code === selected.code);
  const matches = (values: string[]) => terms.every((term) => values.some((value) => value.includes(term)));
  const scope = rows.filter(({ category }) => inScope(category));
  const matching = (terms.length ? rows : scope).filter((row) =>
    (view.status === ALL_FACTORS || row.status === view.status)
    && ((inScope(row.category) && matches([...row.search, ...row.consolidated.flatMap((item) => item.search)]))
      || (terms.length > 0 && row.consolidated.some((item) => inScope(item.previous_category) && matches(item.search)))));
  const pageIndex = Math.min(view.page, Math.max(0, Math.ceil(matching.length / view.pageSize) - 1));
  const catalogQuery = factorCatalogQueryString({ ...view, page: pageIndex });
  const researchCount = selected ? researchCardCounts[selected.code] ?? 0 : 0;

  useEffect(() => {
    const href = factorCatalogHref(catalogQuery);
    const current = window.location.pathname + window.location.search;
    if (window.location.pathname === FACTOR_CATALOG_PATH && current !== href) {
      window.history.replaceState(null, "", href);
    }
  }, [catalogQuery]);

  function update(changes: Partial<FactorCatalogQuery>) {
    setView((current) => ({ ...current, page: 0, ...changes }));
  }

  const activeFilters = [
    ...(selected ? [{ id: "category", label: factorCategoryLabel(selected), remove: () => update({ category: ALL_FACTORS }) }] : []),
    ...(view.status !== ALL_FACTORS
      ? [{ id: "status", label: statusOptions[view.status], remove: () => update({ status: ALL_FACTORS }) }] : []),
  ];
  const selectedDescription = selected ? selected.description : undefined;

  return <Tabs value={view.group} onValueChange={(group) => update({ group, category: ALL_FACTORS })} activationMode="manual">
    <WorkspaceBoardFrame title="因子目录" description={catalogDescription} actions={<CatalogActions />}
      navigation={groups.length ? <TabsList aria-label="因子大类" className="border-b-0">
        <TabsTrigger value={ALL_FACTORS}>全部因子</TabsTrigger>
        {groups.map(([code, title]) => <TabsTrigger key={code} value={code}>{title}</TabsTrigger>)}
      </TabsList> : undefined}>
      <TabsContent value={view.group} className="mt-0">
        <Card density="flush">
          <WorkspaceBoardHeader title="因子列表" id="factor-list-title" description={selectedDescription}
            actions={selected && researchCount > 0 ? <Button asChild size="sm" variant="outline">
              <Link href={`/quant/factors/research?code=${selected.code}`}>查看 {researchCount} 张研究卡片</Link>
            </Button> : undefined} />
          <WorkspaceBoardControls
            search={{ label: "搜索因子", placeholder: "名称、英文标识或关键词", value: view.search, maxLength: 160, onChange: (search) => update({ search }) }}
            filters={{
              active: activeFilters,
              clear: () => update({ category: ALL_FACTORS, status: ALL_FACTORS }),
              content: <FieldGroup layout="filters" className="sm:grid-cols-2 lg:max-w-2xl">
                <SelectField id="factor-category" label="因子类别" value={selected?.code ?? ALL_FACTORS}
                  options={[{ value: ALL_FACTORS, label: "全部类别" }, ...grouped.map((category) => ({
                    value: category.code,
                    label: `${factorCategoryLabel(category)}（${counts.get(category.code) ?? 0}）`,
                  }))]}
                  onChange={(category) => update({ category })}
                />
                <SelectField id="factor-availability" label="因子状态" value={view.status} options={statusOptions}
                  onChange={(status) => update({ status: status as FactorCatalogQuery["status"] })}
                />
              </FieldGroup>,
            }}
            status={matching.length === scope.length ? `共 ${scope.length} 项因子` : `匹配 ${matching.length} 项，当前范围共 ${scope.length} 项`}
          />
          {matching.length ? (
            <WorkspaceBoardTable label="因子列表" rows={matching} rowKey={(row) => row.id} columns={catalogColumns(catalogQuery)}
              className="min-w-[58rem] table-fixed [&_td]:whitespace-normal [&_td]:px-3 [&_td]:py-2 [&_td]:align-top [&_th]:px-3"
              containerClassName="max-h-[min(35rem,46dvh)]"
              pageSize={DEFAULT_FACTOR_PAGE_SIZE} pageSizeOptions={FACTOR_PAGE_SIZES} showPagination
              controlledPageSize={view.pageSize} pageIndex={pageIndex} onPageChange={(page) => update({ page })}
              onPageSizeChange={(pageSize) => update({ pageSize })}
              controlledSort={{
                value: view.sort,
                onChange: ({ column, direction }) => {
                  if (isFactorSortColumn(column)) update({ sort: { column, direction } });
                },
              }} resetKey={catalogQuery}
            />
          ) : <CardContent className="p-[var(--panel-inset)]">
            {scope.length ? <EmptyState title="没有符合条件的因子"
              action={<Button type="button" size="sm" variant="outline"
                onClick={() => update({ search: "", status: ALL_FACTORS })}>清除筛选</Button>} />
              : view.group !== ALL_FACTORS || selected ? <EmptyState title="当前分类暂无计算定义"
                action={<Button type="button" size="sm" variant="outline"
                  onClick={() => update({ group: ALL_FACTORS, category: ALL_FACTORS, search: "", status: ALL_FACTORS })}>查看全部因子</Button>} />
              : <EmptyState title="当前源码未登记因子">请核对当前 WealthQuant 公共因子目录。</EmptyState>}
          </CardContent>}
        </Card>
      </TabsContent>
    </WorkspaceBoardFrame>
  </Tabs>;
}

function catalogColumns(catalogQuery: string): WorkspaceBoardColumn<CatalogRow, SortColumn | "calculation" | "meaning">[] {
  return [
    {
      id: "name", label: "因子名称", value: (row) => row.name, className: "w-[15%]", cellClassName: "py-2 align-top",
      render: ({ definition, coverage, name, category }) => definition
        ? <Link className="block break-words text-sm font-semibold leading-snug text-primary underline-offset-4 hover:underline"
          aria-label={factorCoverageLabel(coverage)}
          href={factorDetailHref(definition.name, category.code, catalogQuery)}>{name}</Link>
        : <span className="block break-words text-sm font-semibold leading-snug text-foreground">{name}</span>,
    },
    {
      id: "identifier", label: "英文标识", value: (row) => row.identifier, className: "w-[14%]",
      render: ({ identifier, consolidated }) => <div className="grid justify-items-start gap-1 text-xs leading-snug [overflow-wrap:anywhere]">
        <span className="font-mono">{identifier}</span>
        {consolidated.length ? <WorkspaceBoardInfo label={`归并 ${consolidated.length} 项`} title="已归并口径"
          triggerLabel={`查看 ${identifier} 已归并口径`} align="start">
          <ul className="grid gap-2">{consolidated.map((item) => <li key={item.previous}>
            <Link className="font-medium text-primary underline-offset-4 hover:underline"
              href={factorDetailHref(item.previous, item.previous_category.code, catalogQuery)}>
              {[item.previous_code, item.previous_label].filter(Boolean).join(" · ") || item.previous}
            </Link>
            <p className="text-xs text-muted-foreground">{item.reason}</p>
          </li>)}</ul>
        </WorkspaceBoardInfo> : null}
      </div>,
    },
    {
      id: "category", label: "类别", value: (row) => row.category.code, className: "w-[12%]",
      render: ({ category }) => <div className="grid gap-1 text-xs leading-snug">
        <span className="font-mono text-muted-foreground">{category.code}</span><span>{category.name}</span>
      </div>,
    },
    {
      id: "calculation", label: "计算口径", className: "w-[22%]",
      render: ({ calculation }) => <p className="text-xs leading-relaxed [overflow-wrap:anywhere]">{calculation || "—"}</p>,
    },
    {
      id: "meaning", label: "含义与适用范围", className: "w-[22%]",
      render: ({ meaning, scope, tags }) => <div className="grid gap-1.5 text-xs leading-relaxed text-muted-foreground">
        {meaning ? <p className="[overflow-wrap:anywhere]">{meaning}</p> : null}
        {scope ? <p className="[overflow-wrap:anywhere]">{scope}</p> : null}
        <FactorUsageTags tags={tags} />
        {!meaning && !scope && !tags.length ? <span aria-label="未登记含义">—</span> : null}
      </div>,
    },
    {
      id: "status", label: "状态", value: (row) => factorStatuses[row.status], className: "w-[15%]",
      render: ({ status, reason }) => <div className="grid justify-items-start gap-1.5">
        <FactorStatus status={status} />
        {reason && status !== "fixed" ? <p className="text-xs leading-relaxed text-muted-foreground [overflow-wrap:anywhere]">{reason}</p> : null}
      </div>,
    },
  ];
}
