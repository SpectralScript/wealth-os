"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { type MouseEvent, useEffect, useMemo, useRef, useState } from "react";

import { WorkspaceBoardControls, WorkspaceBoardInfo } from "@/components/layout/workspace-board-controls";
import { WorkspaceBoardHeader, WorkspaceBoardName } from "@/components/layout/workspace-board-layout";
import { type WorkspaceBoardColumn, WorkspaceBoardTable } from "@/components/layout/workspace-board-table";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { FieldGroup } from "@/components/ui/field";
import { SelectField } from "@/components/ui/select-field";
import { useSession } from "@/features/auth/session-context";
import { MetricChartButton } from "@/features/metrics/metric-history";
import { fetchFactorCatalog } from "@/lib/api/factor-catalog";
import type { OpenApiSchemas } from "@/types/openapi.generated";

import {
  ALL_FACTORS,
  DEFAULT_FACTOR_PAGE_SIZE,
  FACTOR_CATALOG_PATH,
  FACTOR_PAGE_SIZES,
  type FactorCatalogQuery,
  type FactorParameters,
  factorCatalogHref,
  factorCatalogQueryString,
  factorDetailHref,
  factorObjectFilterLabels,
  factorObjectLabels,
  factorStatuses,
  isFactorObjectFilter,
  isFactorSortColumn,
  matchesFactorObject,
  parseFactorCatalogQuery,
  parseFactorParameters,
  parseFactorSelection,
} from "./factor-catalog-query";
import { FactorDetailWorkspace } from "./factor-detail-workspace";
import {
  FactorObjectTags,
  FactorStatus,
  FactorUsageTags,
  factorCategoryLabel,
  factorCoverageLabel,
  factorPresentationStatus,
  factorUsageLabels,
} from "./factor-presentation";
import { FactorReadError } from "./factor-read-error";
import { FactorWorkspaceFrame } from "./factor-workspace-frame";

type Catalog = OpenApiSchemas["FactorCatalogRead"];
type Entry = OpenApiSchemas["FactorCatalogEntryRead"];
type WindowTemplate = OpenApiSchemas["FactorWindowTemplateRead"];
type CatalogProps = { initialQuery?: FactorCatalogQuery; initialFactor?: string | null; initialParameters?: FactorParameters };
type SortColumn = NonNullable<FactorCatalogQuery["sort"]>["column"];

const initialView = parseFactorCatalogQuery(new URLSearchParams());
const statusOptions = { [ALL_FACTORS]: "全部状态", ...factorStatuses };
const objectOptions = { [ALL_FACTORS]: "全部对象", ...factorObjectFilterLabels };
const catalogDescription = "查找因子并查看计算口径、研究含义和使用状态。";
const defaultFilters = { group: ALL_FACTORS, category: ALL_FACTORS, status: ALL_FACTORS, object: ALL_FACTORS } as const;

function CatalogActions() {
  return <MetricChartButton title="因子与指标图表">指标图表</MetricChartButton>;
}

export function FactorCatalogWorkspace({ initialQuery = initialView, initialFactor = null, initialParameters }: CatalogProps) {
  const { accessToken, user } = useSession();
  const catalog = useQuery({
    queryKey: ["factor-catalog", user?.id],
    queryFn: ({ signal }) => fetchFactorCatalog(accessToken!, signal),
    enabled: Boolean(accessToken),
    retry: false,
  });

  if (accessToken && catalog.data) {
    return <CatalogResults key={JSON.stringify([user?.id, initialQuery, initialFactor, initialParameters])}
      catalog={catalog.data} initialQuery={initialQuery} initialFactor={initialFactor} initialParameters={initialParameters} />;
  }
  return <FactorWorkspaceFrame active={FACTOR_CATALOG_PATH} title="因子目录" description={catalogDescription} actions={<CatalogActions />}>
    <Card><CardContent>
      {catalog.isError ? <FactorReadError error={catalog.error} retry={() => void catalog.refetch()} />
        : <LoadingState>正在读取因子目录</LoadingState>}
    </CardContent></Card>
  </FactorWorkspaceFrame>;
}

function normalizeSearch(value: string) {
  return value.normalize("NFKC").toLowerCase().replace(/[\s_-]+/g, "");
}

function targetForEntry(entry: Entry) {
  const name = entry.factor_id || entry.definition?.name || entry.coverage.code;
  const parameters = entry.is_default_definition ? undefined : {
    window: entry.window ?? undefined,
    valueTransform: entry.value_transform ?? undefined,
  };
  return { name, parameters };
}

function catalogRow(entry: Entry, template: WindowTemplate | undefined, related: Entry[], periodFields: ReadonlySet<string>,
  missingInputs?: string[]) {
  const { category, coverage, definition, object_types: objects } = entry;
  const status = factorPresentationStatus(definition, missingInputs);
  const { name, code: identifier, formula: calculation } = coverage;
  const meaning = definition?.meaning?.trim() || "";
  const scope = definition ? coverage.note.trim() : "";
  const reason = status === "waiting" ? missingInputs?.join("、") : definition ? definition.availability_reason : coverage.note;
  const tags = coverage.usage_tags ?? [];
  const consolidated = [entry, ...related].flatMap((row) => row.consolidated ?? [])
    .filter((item) => !periodFields.has(item.previous))
    .map((item) => ({
      ...item,
      search: [item.previous, item.previous_code, item.previous_label, item.previous_category.code,
        item.previous_category.name, item.previous_category.group_name]
        .flatMap((value) => value ? [normalizeSearch(value)] : []),
    }));
  return {
    id: definition?.name ?? identifier,
    target: targetForEntry(entry),
    factorId: entry.factor_id,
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
    objects,
    windowLabels: template?.variants.map((item) => item.label) ?? [],
    consolidated,
    search: [
      name, identifier, entry.factor_id, definition?.name, definition?.description, calculation, meaning, scope,
      reason, category.code, category.name, category.group_name, factorStatuses[status],
      ...tags.map((tag) => factorUsageLabels[tag]),
      ...objects.map((object) => factorObjectLabels[object]),
      ...(template?.variants.flatMap(({ value, label, name, field, code }) => [value, label, name, field, code]) ?? []),
      ...related.flatMap(({ coverage: item }) => [item.formula, item.note]),
    ].flatMap((value) => value ? [normalizeSearch(value)] : []),
  };
}

type CatalogRow = ReturnType<typeof catalogRow>;

function initialSelection(categories: Catalog["categories"], view: FactorCatalogQuery): FactorCatalogQuery {
  const category = categories.find(({ code }) => code === view.category);
  const group = categories.find(({ group_code }) => group_code === view.group);
  return {
    ...view,
    group: group && (!category || category.group_code === group.group_code) ? group.group_code : ALL_FACTORS,
    category: category?.code ?? ALL_FACTORS,
  };
}

function CatalogResults({ catalog, initialQuery, initialFactor, initialParameters }: {
  catalog: Catalog; initialQuery: FactorCatalogQuery; initialFactor: string | null; initialParameters?: FactorParameters;
}) {
  const { categories, entries, window_templates: templates, research_card_counts: researchCardCounts,
    evaluation_missing_inputs: missingInputs } = catalog;
  const [view, setView] = useState(() => initialSelection(categories, initialQuery));
  const [activeFactor, setActiveFactor] = useState(initialFactor);
  const [activeParameters, setActiveParameters] = useState(initialParameters);
  const trigger = useRef<HTMLAnchorElement | null>(null);
  const searchInput = useRef<HTMLInputElement | null>(null);
  const activeEntry = activeFactor ? entries.find((entry) => {
    if ((entry.definition?.name ?? entry.coverage.code) === activeFactor) return true;
    if (entry.factor_id !== activeFactor) return false;
    if (!activeParameters?.window && !activeParameters?.valueTransform) return entry.is_default_definition;
    return (!activeParameters.window || entry.window === activeParameters.window)
      && (!activeParameters.valueTransform || entry.value_transform === activeParameters.valueTransform);
  }) : undefined;
  const { rows, counts, availability } = useMemo(() => {
    const counts = new Map<string, number>();
    const availability = { supported: 0, waiting: 0, unsupported: 0 };
    const byField = new Map(entries.map((entry) => [entry.definition?.name, entry]));
    const templateByField = new Map((templates ?? []).flatMap((template) =>
      template.variants.map(({ field }) => [field, template] as const)));
    const periodFields = new Set(templateByField.keys());
    const rows = entries.flatMap((entry) => {
      const field = entry.definition?.name ?? "";
      const template = templateByField.get(field);
      if (template && template.default_field !== field && byField.has(template.default_field)) return [];
      const related = template?.variants.flatMap((item) => {
        const sibling = byField.get(item.field);
        return sibling && sibling !== entry ? [sibling] : [];
      }) ?? [];
      counts.set(entry.category.code, (counts.get(entry.category.code) ?? 0) + 1);
      const row = catalogRow(entry, template, related, periodFields, missingInputs?.[field]);
      availability[row.status] += 1;
      return [row];
    });
    return { rows, counts, availability };
  }, [entries, templates, missingInputs]);
  const groups = new Map(categories.map(({ group_code, group_name }) => [group_code, group_name]));
  const selectedGroup = groups.get(view.group);
  const grouped = categories.filter(({ group_code }) => view.group === ALL_FACTORS || group_code === view.group);
  const selected = grouped.find(({ code }) => code === view.category);
  const terms = view.search.normalize("NFKC").trim().split(/\s+/).filter(Boolean).map(normalizeSearch).filter(Boolean);
  const inScope = (category: Entry["category"]) => (view.group === ALL_FACTORS || category.group_code === view.group)
    && (!selected || category.code === selected.code);
  const matches = (values: string[]) => terms.every((term) => values.some((value) => value.includes(term)));
  const matching = rows.filter((row) =>
    (view.status === ALL_FACTORS || row.status === view.status)
    && matchesFactorObject(row.objects, view.object)
    && ((inScope(row.category) && matches([...row.search, ...row.consolidated.flatMap((item) => item.search)]))
      || (terms.length > 0 && row.consolidated.some((item) => inScope(item.previous_category) && matches(item.search)))));
  const pageIndex = Math.min(view.page, Math.max(0, Math.ceil(matching.length / view.pageSize) - 1));
  const catalogQuery = factorCatalogQueryString({ ...view, page: pageIndex });
  const researchCount = selected ? researchCardCounts[selected.code] ?? 0 : 0;
  const summary = matching.length === rows.length ? `共 ${rows.length} 项因子` : `显示 ${matching.length} / ${rows.length} 项因子`;
  const emptyCategory = (selectedGroup || selected) && !rows.some(({ category }) => inScope(category));

  useEffect(() => {
    const href = activeFactor ? factorDetailHref(activeFactor, catalogQuery, activeParameters) : factorCatalogHref(catalogQuery);
    const current = window.location.pathname + window.location.search;
    if (window.location.pathname === FACTOR_CATALOG_PATH && current !== href) {
      window.history.replaceState(window.history.state, "", href);
    }
  }, [activeFactor, activeParameters, catalogQuery]);

  useEffect(() => {
    function syncFactor() {
      if (window.location.pathname === FACTOR_CATALOG_PATH) {
        const params = new URLSearchParams(window.location.search);
        setActiveFactor(parseFactorSelection(params.get("factor")));
        setActiveParameters(parseFactorParameters(params));
      }
    }
    window.addEventListener("popstate", syncFactor);
    return () => window.removeEventListener("popstate", syncFactor);
  }, []);

  function openFactor(event: MouseEvent<HTMLAnchorElement>, name: string, parameters?: FactorParameters) {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    trigger.current = event.currentTarget;
    window.history.pushState({ factorDialog: true }, "", factorDetailHref(name, catalogQuery, parameters));
    setActiveFactor(name);
    setActiveParameters(parameters);
  }

  function changeFactor(name: string) {
    const selected = entries.find((entry) => entry.definition?.name === name);
    const template = templates?.find((item) => item.variants.some((variant) => variant.field === name));
    const period = template?.variants.find((variant) => variant.field === name)?.value;
    const representative = template && entries.find((entry) => entry.definition?.name === template.default_field);
    const target = selected ? targetForEntry(selected) : representative?.factor_id && period
      ? { name: representative.factor_id, parameters: { window: period, valueTransform: representative.value_transform ?? undefined } }
      : { name, parameters: undefined };
    window.history.replaceState(window.history.state, "", factorDetailHref(target.name, catalogQuery, target.parameters));
    setActiveFactor(target.name);
    setActiveParameters(target.parameters);
  }

  function closeFactor() {
    if (window.history.state?.factorDialog) {
      window.history.back();
    } else {
      window.history.replaceState(null, "", factorCatalogHref(catalogQuery));
      setActiveFactor(null);
      setActiveParameters(undefined);
    }
  }

  function update(changes: Partial<FactorCatalogQuery>) {
    setView((current) => ({ ...current, page: 0, ...changes }));
  }

  const activeFilters = [
    ...(selectedGroup ? [{ id: "group", label: selectedGroup, remove: () => update({ group: ALL_FACTORS }) }] : []),
    ...(selected ? [{ id: "category", label: factorCategoryLabel(selected), remove: () => update({ category: ALL_FACTORS }) }] : []),
    ...(view.status !== ALL_FACTORS
      ? [{ id: "status", label: statusOptions[view.status], remove: () => update({ status: ALL_FACTORS }) }] : []),
    ...(view.object !== ALL_FACTORS
      ? [{ id: "object", label: objectOptions[view.object], remove: () => update({ object: ALL_FACTORS }) }] : []),
  ];

  return <FactorWorkspaceFrame active={FACTOR_CATALOG_PATH} title="因子目录" description={catalogDescription} actions={<CatalogActions />}>
    {rows.length ? <Card variant="flat" density="compact">
      <CardContent className="grid grid-cols-2 gap-1 sm:grid-cols-4 sm:gap-2" role="group" aria-label="全目录因子状态筛选">
        {([ALL_FACTORS, "supported", "waiting", "unsupported"] as const).map((status) => (
          <Button key={status} type="button" variant={view.status === status ? "secondary" : "ghost"}
            aria-pressed={view.status === status} onClick={() => update({ status })}
            className="h-auto min-h-16 min-w-0 flex-col items-start gap-1 whitespace-normal rounded-md px-3 py-2 text-left">
            <span className="text-xl font-semibold leading-none tabular-nums">
              {status === ALL_FACTORS ? rows.length : availability[status]}
            </span>
            {status === ALL_FACTORS ? <span className="text-xs">全部因子</span> : <FactorStatus status={status} />}
          </Button>
        ))}
      </CardContent>
    </Card> : null}
    <Card className="overflow-hidden">
      <WorkspaceBoardHeader title="因子列表" id="factor-list-title" description={selected?.description}
        actions={selected && researchCount > 0 ? <Button asChild size="sm" variant="outline">
          <Link href={`/quant/factors/research?code=${selected.code}`}>查看 {researchCount} 张研究卡片</Link>
        </Button> : undefined} />
      <WorkspaceBoardControls
        search={{ label: "搜索因子", placeholder: "名称、英文标识、周期或关键词", value: view.search, maxLength: 160,
          onChange: (search) => update({ search }), inputRef: searchInput }}
        filters={{
          active: activeFilters,
          clear: () => update(defaultFilters),
          content: <FieldGroup layout="filters" className="lg:grid-cols-4">
            <SelectField id="factor-group" label="因子大类" value={view.group}
              options={[{ value: ALL_FACTORS, label: "全部大类" }, ...Array.from(groups, ([value, label]) => ({ value, label }))]}
              onChange={(group) => update({
                group,
                category: group === ALL_FACTORS || selected?.group_code === group ? view.category : ALL_FACTORS,
              })}
            />
            <SelectField id="factor-category" label="因子类别" value={view.category}
              options={[{ value: ALL_FACTORS, label: "全部类别" }, ...grouped.map((category) => ({
                value: category.code,
                label: `${factorCategoryLabel(category)}（${counts.get(category.code) ?? 0}）`,
              }))]}
              onChange={(category) => update({ category })}
            />
            <SelectField id="factor-object" label="适用对象" value={view.object} options={objectOptions}
              description="市场板块包含市场整体指标和按指数成分集合计算的指标。"
              onChange={(object) => update({ object: isFactorObjectFilter(object) ? object : ALL_FACTORS })}
            />
            <SelectField id="factor-availability" label="因子状态" value={view.status} options={statusOptions}
              onChange={(status) => update({ status: status as FactorCatalogQuery["status"] })}
            />
          </FieldGroup>,
        }}
        status={!matching.length ? summary : undefined}
      />
      {matching.length ? (
        <WorkspaceBoardTable label="因子列表" rows={matching} rowKey={(row) => row.id} columns={catalogColumns(catalogQuery, openFactor)}
          summary={summary}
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
        {emptyCategory ? <EmptyState title="当前分类暂无计算定义"
          action={<Button type="button" size="sm" variant="outline"
            onClick={() => update({ ...defaultFilters, search: "" })}>查看全部因子</Button>} />
          : rows.length ? <EmptyState title="没有符合条件的因子"
            action={<Button type="button" size="sm" variant="outline"
              onClick={() => update({ ...defaultFilters, search: "" })}>清除筛选</Button>} />
            : <EmptyState title="当前源码未登记因子">请核对当前 WealthQuant 公共因子目录。</EmptyState>}
      </CardContent>}
    </Card>
    {activeFactor ? <FactorDetailWorkspace name={activeFactor} entry={activeEntry} selection={activeParameters}
      onSelect={changeFactor} onClose={closeFactor}
      onRestoreFocus={() => {
        if (trigger.current?.isConnected) trigger.current.focus();
        else searchInput.current?.focus();
      }} /> : null}
  </FactorWorkspaceFrame>;
}

function catalogColumns(catalogQuery: string, openFactor: (event: MouseEvent<HTMLAnchorElement>, name: string, parameters?: FactorParameters) => void): WorkspaceBoardColumn<CatalogRow, SortColumn | "object" | "window" | "calculation" | "meaning">[] {
  return [
    {
      id: "name", label: "因子名称", value: (row) => row.name,
      render: ({ target, coverage, name }) => <WorkspaceBoardName name={name} link={{
        href: factorDetailHref(target.name, catalogQuery, target.parameters), label: factorCoverageLabel(coverage),
        onClick: (event) => openFactor(event, target.name, target.parameters),
      }} />,
    },
    {
      id: "identifier", label: "英文标识", value: (row) => row.identifier, cellClassName: "min-w-36 max-w-48 whitespace-normal",
      render: ({ identifier, factorId, consolidated }) => <div className="grid justify-items-start gap-1 text-xs leading-snug [overflow-wrap:anywhere]">
        <span className="font-medium tabular-nums">{identifier}</span>
        {factorId ? <span className="text-muted-foreground">{factorId}</span> : null}
        {consolidated.length ? <WorkspaceBoardInfo label={`归并 ${consolidated.length} 项`} title="已归并口径"
          triggerLabel={`查看 ${identifier} 已归并口径`} align="start">
          <ul className="grid gap-2">{consolidated.map((item) => <li key={item.previous}>
            <Link className="font-medium text-primary underline-offset-4 hover:underline"
              href={factorDetailHref(item.previous, catalogQuery)} prefetch={false} onClick={(event) => openFactor(event, item.previous)}>
              {[item.previous_code, item.previous_label].filter(Boolean).join(" · ") || item.previous}
            </Link>
            <p className="text-xs text-muted-foreground">{item.reason}</p>
          </li>)}</ul>
        </WorkspaceBoardInfo> : null}
      </div>,
    },
    {
      id: "category", label: "类别", value: (row) => row.category.code, detail: true,
      cellClassName: "min-w-24 max-w-44 whitespace-normal",
      render: ({ category }) => <div className="grid gap-1 text-xs leading-snug">
        <span className="tabular-nums text-muted-foreground">{category.code}</span><span>{category.name}</span>
      </div>,
    },
    {
      id: "object", label: "适用对象", cellClassName: "min-w-24 max-w-44",
      render: ({ objects }) => <FactorObjectTags objects={objects} />,
    },
    {
      id: "window", label: "周期", detail: true, cellClassName: "min-w-24 max-w-40 whitespace-normal",
      render: ({ windowLabels }) => <p className="text-xs leading-relaxed" title={windowLabels.join("、") || undefined}>
        {windowLabels.length > 3 ? `${windowLabels.slice(0, 2).join("、")}等 ${windowLabels.length} 种` : windowLabels.join("、") || "—"}
      </p>,
    },
    {
      id: "calculation", label: "计算口径", cellClassName: "min-w-48 max-w-64 whitespace-normal",
      render: ({ calculation }) => <p className="text-xs leading-relaxed [overflow-wrap:anywhere]">{calculation || "—"}</p>,
    },
    {
      id: "meaning", label: "含义与适用范围", detail: true, cellClassName: "min-w-44 max-w-64 whitespace-normal",
      render: ({ meaning, scope, tags }) => <div className="grid gap-1.5 text-xs leading-relaxed text-muted-foreground">
        {meaning ? <p className="[overflow-wrap:anywhere]">{meaning}</p> : null}
        {scope ? <p className="[overflow-wrap:anywhere]">{scope}</p> : null}
        <FactorUsageTags tags={tags} />
        {!meaning && !scope && !tags.length ? <span aria-label="未登记含义">—</span> : null}
      </div>,
    },
    {
      id: "status", label: "状态", value: (row) => factorStatuses[row.status], cellClassName: "min-w-28 max-w-48 whitespace-normal",
      render: ({ status, reason }) => <div className="grid justify-items-start gap-1.5">
        <FactorStatus status={status} />
        {reason ? <p className="text-xs leading-relaxed text-muted-foreground [overflow-wrap:anywhere]">{reason}</p> : null}
      </div>,
    },
  ];
}
