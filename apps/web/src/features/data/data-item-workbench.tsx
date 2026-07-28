import { FormEvent, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ArrowRight, AlertTriangle, CheckCircle2, Database, Search, ShieldCheck } from "lucide-react";

import { ActionList } from "@/components/layout/action-list";
import { EvidenceList, type EvidenceListItem } from "@/components/layout/evidence-list";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
import { EmptyActionGroup, EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Separator } from "@/components/ui/separator";
import { StatusPill } from "@/components/ui/status-pill";
import { fetchDataItemRecords } from "@/lib/api/data";
import type {
  DataDimensionCategoryRead,
  DataDimensionItemRead,
  DataDimensionProviderMappingRead,
  DataDimensionSchemaFieldRead,
  DataDimensionSourceRead,
  DataItemRecordListRead,
  DataItemRecordRead,
  DataOverviewDatasetRead,
  DataOverviewRead,
  DataProviderCatalogRead,
  DataProviderWithHealthRead,
  DataQualityIssueRead,
} from "@/types/datahub";

import {
  canRunManualSync,
  dataTypeText,
  datasetLabel,
  datasetRequiresDateRange,
  defaultProviderCodeForDataset,
  formatDateTime,
  isExecuteNowSupported,
  isRawOnlyDataset,
  issueStatusText,
  issueTypeText,
  jobStatusText,
  jobTypeText,
  providerCodesForDataset,
  providerDisplayName,
  providerMappingStatusText,
  severityText,
  toneForDatasetStatus,
  toneForSeverity,
  usesDataProductPipeline,
  type ManualSyncForm,
  type SyncExecutionMode,
} from "./data-format";
import {
  allCategoriesValue,
  allImportancesValue,
  allIssueTypesValue,
  allQualityStatusesValue,
  allStatusesValue,
  buildDataItemQueueCounts,
  buildDimensionActionItem,
  buildDimensionStatusCounts,
  firstDatasetCodeForDimension,
  filterDimensionItems,
  flattenDimensionItems,
  queueFilterToFilterState,
  type DataItemQueueFilter,
} from "./data-dimension-filters";
import { DataMetric, DataSection } from "./data-workspace-frame";

export type DataItemPanelProps = {
  accessToken?: string | null;
  initialDatasetCode?: string | null;
  initialItemCode?: string | null;
  overview: DataOverviewRead | null;
  providerCatalog?: DataProviderCatalogRead | null;
  providers?: DataProviderWithHealthRead[];
  qualityIssues?: DataQualityIssueRead[];
  manualSyncForms?: Record<string, ManualSyncForm>;
  isRunningJob?: boolean;
  resolvingQualityIssueId?: string | null;
  savingSourceDimensionCode?: string | null;
  onManualSyncChange?: (datasetCode: string, patch: Partial<ManualSyncForm>) => void;
  onRunDataJob?: (event: FormEvent<HTMLFormElement>, datasetCode: string) => void;
  onResolveQualityIssue?: (issueId: string) => void;
  onSourceChange?: (dimensionCode: string, providerCode: string) => void;
};

const unconfiguredSourceValue = "__unconfigured_source__";

export function DataItemWorkbench({
  accessToken = null,
  initialDatasetCode = null,
  initialItemCode = null,
  overview,
  providerCatalog = null,
  providers = [],
  qualityIssues = [],
  manualSyncForms = {},
  isRunningJob = false,
  resolvingQualityIssueId = null,
  savingSourceDimensionCode = null,
  onManualSyncChange,
  onRunDataJob,
  onResolveQualityIssue,
  onSourceChange,
}: DataItemPanelProps) {
  const [query, setQuery] = useState("");
  const [categoryFilter, setCategoryFilter] = useState(allCategoriesValue);
  const [importanceFilter, setImportanceFilter] = useState(allImportancesValue);
  const [issueTypeFilter, setIssueTypeFilter] = useState(allIssueTypesValue);
  const [qualityStatusFilter, setQualityStatusFilter] = useState(allQualityStatusesValue);
  const [showMoreFilters, setShowMoreFilters] = useState(false);
  const [statusFilter, setStatusFilter] = useState(
    initialItemCode || initialDatasetCode ? allStatusesValue : "attention",
  );
  const [selectedItemCode, setSelectedItemCode] = useState<string | null>(initialItemCode);
  const [selectedDatasetCode, setSelectedDatasetCode] = useState<string | null>(null);
  const [recordPreview, setRecordPreview] = useState<DataItemRecordListRead | null>(null);
  const [isLoadingRecordPreview, setIsLoadingRecordPreview] = useState(false);
  const [recordPreviewError, setRecordPreviewError] = useState<string | null>(null);

  const allItems = useMemo(() => flattenDimensionItems(overview?.dimensions ?? []), [overview]);
  const filteredItems = useMemo(
    () =>
      filterDimensionItems(allItems, {
        query,
        categoryFilter,
        statusFilter,
        importanceFilter,
        issueTypeFilter,
        qualityStatusFilter,
      }),
    [
      allItems,
      categoryFilter,
      importanceFilter,
      issueTypeFilter,
      qualityStatusFilter,
      query,
      statusFilter,
    ],
  );

  useEffect(() => {
    if (filteredItems.length === 0) {
      setSelectedItemCode(null);
      return;
    }
    if (!selectedItemCode || !filteredItems.some(({ item }) => item.code === selectedItemCode)) {
      setSelectedItemCode(filteredItems[0].item.code);
    }
  }, [filteredItems, selectedItemCode]);

  useEffect(() => {
    if (initialItemCode && allItems.some(({ item }) => item.code === initialItemCode)) {
      setSelectedItemCode(initialItemCode);
    }
  }, [allItems, initialItemCode]);

  useEffect(() => {
    if (!initialDatasetCode || initialItemCode) {
      return;
    }
    const initialDatasetItem = allItems.find(({ item }) =>
      item.dataset_codes.includes(initialDatasetCode),
    );
    if (initialDatasetItem) {
      setSelectedItemCode(initialDatasetItem.item.code);
    }
  }, [allItems, initialDatasetCode, initialItemCode]);

  const selected =
    filteredItems.find(({ item }) => item.code === selectedItemCode) ?? filteredItems[0] ?? null;
  const hasDataItems = allItems.length > 0;
  const statusCounts = buildDimensionStatusCounts(allItems);
  const queueCounts = buildDataItemQueueCounts(allItems);
  const selectedDatasets = useMemo(
    () => (selected ? datasetsForDimension(selected.item, overview?.datasets ?? []) : []),
    [overview?.datasets, selected],
  );
  const selectedDataset =
    selectedDatasets.find((dataset) => dataset.code === selectedDatasetCode) ??
    selectedDatasets[0] ??
    null;

  useEffect(() => {
    if (!selected?.item) {
      setSelectedDatasetCode(null);
      return;
    }
    setSelectedDatasetCode((current) => {
      if (initialDatasetCode && selected.item.dataset_codes.includes(initialDatasetCode)) {
        return initialDatasetCode;
      }
      if (current && selected.item.dataset_codes.includes(current)) {
        return current;
      }
      return firstDatasetCodeForDimension(selected.item, overview?.datasets ?? []);
    });
  }, [initialDatasetCode, overview?.datasets, selected?.item]);

  useEffect(() => {
    if (!accessToken || !selectedDataset || !isRawOnlyDataset(selectedDataset.code)) {
      setRecordPreview(null);
      setRecordPreviewError(null);
      setIsLoadingRecordPreview(false);
      return;
    }

    let isCancelled = false;
    setIsLoadingRecordPreview(true);
    setRecordPreviewError(null);

    void fetchDataItemRecords(accessToken, selectedDataset.code, {
      limit: 5,
      providerCode: selectedDataset.primary_provider_code ?? undefined,
    })
      .then((result) => {
        if (!isCancelled) {
          setRecordPreview(result);
        }
      })
      .catch((error: unknown) => {
        if (!isCancelled) {
          setRecordPreviewError(
            error instanceof Error ? error.message : "标准化记录加载失败。",
          );
        }
      })
      .finally(() => {
        if (!isCancelled) {
          setIsLoadingRecordPreview(false);
        }
      });

    return () => {
      isCancelled = true;
    };
  }, [accessToken, selectedDataset]);

  if (!overview) {
    return null;
  }

  return (
    <>
      <DataSection title="指标摘要">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <DataMetric label="数据项" value={overview.summary.data_dimension_count} />
          <DataMetric label="可用" value={statusCounts.ready} />
          <DataMetric label="降级/失败" value={statusCounts.attention} />
          <DataMetric label="质量问题" value={overview.summary.open_quality_issue_count} />
        </div>
      </DataSection>

      <DataSection
        description="围绕单个数据项完成可用性诊断、来源切换、按需同步和字段映射核验。"
        title="数据项工作台"
      >
        <div className="grid gap-4 xl:grid-cols-[360px_1fr]">
          <Card className="bg-background shadow-none">
            <CardContent className="flex flex-col gap-4 p-4">
              <DataItemFilters
                categories={overview.dimensions}
                categoryFilter={categoryFilter}
                importanceFilter={importanceFilter}
                issueTypeFilter={issueTypeFilter}
                queueCounts={queueCounts}
                qualityStatusFilter={qualityStatusFilter}
                query={query}
                showMoreFilters={showMoreFilters}
                statusFilter={statusFilter}
                onCategoryFilterChange={setCategoryFilter}
                onImportanceFilterChange={(value) => {
                  setImportanceFilter(value);
                  setStatusFilter(allStatusesValue);
                }}
                onIssueTypeFilterChange={setIssueTypeFilter}
                onQualityStatusFilterChange={setQualityStatusFilter}
                onQueryChange={(value) => {
                  setQuery(value);
                  if (value.trim()) {
                    setStatusFilter(allStatusesValue);
                  }
                }}
                onQueueFilterChange={(filter) => {
                  setQuery("");
                  setCategoryFilter(allCategoriesValue);
                  setImportanceFilter(allImportancesValue);
                  setIssueTypeFilter(allIssueTypesValue);
                  const nextFilters = queueFilterToFilterState(filter, {
                    query,
                    categoryFilter,
                    statusFilter,
                    importanceFilter,
                    qualityStatusFilter,
                    issueTypeFilter,
                  });
                  setStatusFilter(nextFilters.statusFilter);
                  setQualityStatusFilter(nextFilters.qualityStatusFilter);
                }}
                onShowMoreFiltersChange={setShowMoreFilters}
                onStatusFilterChange={setStatusFilter}
              />
              <Separator />
              <div className="flex items-center justify-between gap-3 text-xs text-muted-foreground">
                <span>
                  当前显示 {filteredItems.length} / {allItems.length} 个数据项
                </span>
              </div>
              <div className="flex flex-col gap-2" aria-label="数据项列表" id="data-item-list">
                {filteredItems.length > 0 ? (
                  filteredItems.map(({ category, item }) => (
                    <DimensionListButton
                      category={category}
                      isActive={selected?.item.code === item.code}
                      item={item}
                      key={item.code}
                      onSelect={() => setSelectedItemCode(item.code)}
                    />
                  ))
                ) : (
                  <EmptyState title="没有匹配的数据项"
                    action={
                      <EmptyActionGroup label="数据项筛选恢复路径">
                        <Button
                          onClick={() => {
                            setQuery("");
                            setCategoryFilter(allCategoriesValue);
                            setImportanceFilter(allImportancesValue);
                            setIssueTypeFilter(allIssueTypesValue);
                            setQualityStatusFilter(allQualityStatusesValue);
                            setStatusFilter(allStatusesValue);
                          }}
                          type="button"
                          variant="outline"
                        >
                          清空筛选
                        </Button>
                      </EmptyActionGroup>
                    }
                  >
                    请调整搜索关键词、数据类型、可用状态或质量状态。
                  </EmptyState>
                )}
              </div>
            </CardContent>
          </Card>

          {selected ? (
            <DimensionDetail
              category={selected.category}
              item={selected.item}
              datasets={selectedDatasets}
              qualityIssues={qualityIssuesForDimension(selected.item, qualityIssues)}
              selectedDatasetCode={selectedDatasetCode}
              recordPreview={recordPreview}
              isLoadingRecordPreview={isLoadingRecordPreview}
              recordPreviewError={recordPreviewError}
              providerCatalog={providerCatalog}
              providers={providers}
              manualSyncForms={manualSyncForms}
              isRunningJob={isRunningJob}
              resolvingQualityIssueId={resolvingQualityIssueId}
              isSavingSource={savingSourceDimensionCode === selected.item.code}
              onManualSyncChange={onManualSyncChange}
              onRunDataJob={onRunDataJob}
              onResolveQualityIssue={onResolveQualityIssue}
              onSelectedDatasetChange={setSelectedDatasetCode}
              onSourceChange={onSourceChange}
            />
          ) : (
            <Card className="bg-background shadow-none">
              <CardContent className="p-6">
                <EmptyState title={hasDataItems ? "请选择数据项" : "暂无可选数据项"}
                  action={
                    hasDataItems ? (
                      <Button asChild size="sm" variant="outline">
                        <a href="#data-item-list">查看数据项清单</a>
                      </Button>
                    ) : (
                      <EmptyActionGroup label="数据项目录恢复路径">
                        <Button asChild size="sm">
                          <Link href="/data/sources">管理数据源</Link>
                        </Button>
                        <Button asChild size="sm" variant="outline">
                          <Link href="/data/runs">查看同步任务</Link>
                        </Button>
                      </EmptyActionGroup>
                    )
                  }
                >
                  {hasDataItems
                    ? "从左侧清单选择一个数据项后查看来源、同步和字段映射。"
                    : "当前目录还没有可选择的数据项，请先检查数据源目录或同步任务。"}
                </EmptyState>
              </CardContent>
            </Card>
          )}
        </div>
      </DataSection>
    </>
  );
}

function DataItemFilters({
  categories,
  categoryFilter,
  importanceFilter,
  issueTypeFilter,
  queueCounts,
  qualityStatusFilter,
  query,
  showMoreFilters,
  statusFilter,
  onCategoryFilterChange,
  onImportanceFilterChange,
  onIssueTypeFilterChange,
  onQualityStatusFilterChange,
  onQueryChange,
  onQueueFilterChange,
  onShowMoreFiltersChange,
  onStatusFilterChange,
}: {
  categories: DataDimensionCategoryRead[];
  categoryFilter: string;
  importanceFilter: string;
  issueTypeFilter: string;
  queueCounts: ReturnType<typeof buildDataItemQueueCounts>;
  qualityStatusFilter: string;
  query: string;
  showMoreFilters: boolean;
  statusFilter: string;
  onCategoryFilterChange: (value: string) => void;
  onImportanceFilterChange: (value: string) => void;
  onIssueTypeFilterChange: (value: string) => void;
  onQualityStatusFilterChange: (value: string) => void;
  onQueryChange: (value: string) => void;
  onQueueFilterChange: (value: DataItemQueueFilter) => void;
  onShowMoreFiltersChange: (value: boolean) => void;
  onStatusFilterChange: (value: string) => void;
}) {
  const importances = Array.from(
    new Set(categories.flatMap((category) => category.items.map((item) => item.importance))),
  ).filter(Boolean);
  const issueTypes = Array.from(
    new Set(
      categories.flatMap((category) =>
        category.items.flatMap((item) => qualitySummaryForItem(item).issue_types),
      ),
    ),
  ).filter(Boolean);

  return (
    <div className="flex flex-col gap-3">
      <div className="grid gap-2 sm:grid-cols-2">
        <Button onClick={() => onQueueFilterChange("all")} type="button" variant="outline">
          全部 {queueCounts.total}
        </Button>
        <Button onClick={() => onQueueFilterChange("attention")} type="button" variant="outline">
          需处理 {queueCounts.attention}
        </Button>
        <Button onClick={() => onQueueFilterChange("not_configured")} type="button" variant="outline">
          未配置 {queueCounts.notConfigured}
        </Button>
        <Button onClick={() => onQueueFilterChange("with_issues")} type="button" variant="outline">
          有质量问题 {queueCounts.withIssues}
        </Button>
      </div>
      <Field>
        <FieldLabel htmlFor="data-item-search">搜索数据项</FieldLabel>
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            aria-label="搜索数据项"
            className="pl-9"
            id="data-item-search"
            onChange={(event) => onQueryChange(event.target.value)}
            placeholder="输入名称、字段、来源或描述"
            value={query}
          />
        </div>
      </Field>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-1">
        <Field>
          <FieldLabel htmlFor="data-item-category-filter">数据类型</FieldLabel>
          <Select onValueChange={onCategoryFilterChange} value={categoryFilter}>
            <SelectTrigger aria-label="数据类型" id="data-item-category-filter">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value={allCategoriesValue}>全部类型</SelectItem>
                {categories.map((category) => (
                  <SelectItem key={category.code} value={category.code}>
                    {category.name}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        </Field>
        <Field>
          <FieldLabel htmlFor="data-item-status-filter">可用状态</FieldLabel>
          <Select onValueChange={onStatusFilterChange} value={statusFilter}>
            <SelectTrigger aria-label="可用状态" id="data-item-status-filter">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value={allStatusesValue}>全部状态</SelectItem>
                <SelectItem value="ready">可用</SelectItem>
                <SelectItem value="attention">降级/失败</SelectItem>
                <SelectItem value="not_configured">未配置</SelectItem>
              </SelectGroup>
            </SelectContent>
          </Select>
        </Field>
      </div>
      <Button
        onClick={() => onShowMoreFiltersChange(!showMoreFilters)}
        type="button"
        variant="outline"
      >
        {showMoreFilters ? "收起筛选" : "更多筛选"}
      </Button>
      {showMoreFilters ? (
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-1">
        <Field>
          <FieldLabel htmlFor="data-item-importance-filter">重要级别</FieldLabel>
          <Select onValueChange={onImportanceFilterChange} value={importanceFilter}>
            <SelectTrigger aria-label="重要级别" id="data-item-importance-filter">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value={allImportancesValue}>全部级别</SelectItem>
                {importances.map((importance) => (
                  <SelectItem key={importance} value={importance}>
                    {importance}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        </Field>
        <Field>
          <FieldLabel htmlFor="data-item-quality-filter">质量状态</FieldLabel>
          <Select onValueChange={onQualityStatusFilterChange} value={qualityStatusFilter}>
            <SelectTrigger aria-label="质量状态" id="data-item-quality-filter">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value={allQualityStatusesValue}>全部质量</SelectItem>
                <SelectItem value="with_issues">有质量问题</SelectItem>
                <SelectItem value="blocking">阻断/失败问题</SelectItem>
                <SelectItem value="clean">无质量问题</SelectItem>
              </SelectGroup>
            </SelectContent>
          </Select>
        </Field>
        <Field>
          <FieldLabel htmlFor="data-item-issue-type-filter">问题类型</FieldLabel>
          <Select onValueChange={onIssueTypeFilterChange} value={issueTypeFilter}>
            <SelectTrigger aria-label="问题类型" id="data-item-issue-type-filter">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value={allIssueTypesValue}>全部问题</SelectItem>
                {issueTypes.map((issueType) => (
                  <SelectItem key={issueType} value={issueType}>
                    {issueTypeText(issueType)}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
        </Field>
      </div>
      ) : null}
    </div>
  );
}

function DimensionListButton({
  category,
  item,
  isActive,
  onSelect,
}: {
  category: DataDimensionCategoryRead;
  item: DataDimensionItemRead;
  isActive: boolean;
  onSelect: () => void;
}) {
  return (
    <Button
      aria-pressed={isActive}
      className="h-auto min-h-28 w-full justify-start border-border bg-background px-3 py-3 text-left shadow-none data-[state=selected]:border-primary/70 data-[state=selected]:bg-primary/5 data-[state=selected]:ring-1 data-[state=selected]:ring-primary/20 hover:bg-muted/40"
      data-state={isActive ? "selected" : "idle"}
      onClick={onSelect}
      type="button"
      variant="outline"
    >
      <span className="flex min-w-0 flex-1 flex-col gap-2">
        <span className="flex items-start justify-between gap-2">
          <span className="min-w-0">
            <span className="block truncate text-sm font-semibold">{item.name}</span>
            <span className="mt-1 block truncate text-xs text-muted-foreground">{category.name}</span>
          </span>
          <StatusPill tone={toneForDatasetStatus(item.status)}>
            {jobStatusText(item.status)}
          </StatusPill>
        </span>
        <span className="line-clamp-2 text-xs leading-5 text-muted-foreground">
          {item.description}
        </span>
        <span className="grid gap-1 text-xs leading-5 text-muted-foreground">
          <span className="truncate">主源：{item.primary_provider_name ?? "未配置"}</span>
          <span className="truncate">
            最近同步：{formatDateTime(item.latest_job?.finished_at ?? item.latest_updated_at)}
          </span>
        </span>
        <span className="flex flex-wrap gap-2">
          <Badge variant="secondary">{item.importance}</Badge>
          <Badge variant="outline">{item.update_frequency}</Badge>
          <Badge variant={item.open_quality_issue_count > 0 ? "destructive" : "secondary"}>
            {item.open_quality_issue_count} 个质量问题
          </Badge>
        </span>
      </span>
    </Button>
  );
}

function DimensionDetail({
  category,
  item,
  datasets,
  qualityIssues,
  selectedDatasetCode,
  recordPreview,
  isLoadingRecordPreview,
  recordPreviewError,
  providerCatalog,
  providers,
  manualSyncForms,
  isRunningJob,
  resolvingQualityIssueId,
  isSavingSource,
  onManualSyncChange,
  onRunDataJob,
  onResolveQualityIssue,
  onSelectedDatasetChange,
  onSourceChange,
}: {
  category: DataDimensionCategoryRead;
  item: DataDimensionItemRead;
  datasets: DataOverviewDatasetRead[];
  qualityIssues: DataQualityIssueRead[];
  selectedDatasetCode: string | null;
  recordPreview: DataItemRecordListRead | null;
  isLoadingRecordPreview: boolean;
  recordPreviewError: string | null;
  providerCatalog: DataProviderCatalogRead | null;
  providers: DataProviderWithHealthRead[];
  manualSyncForms: Record<string, ManualSyncForm>;
  isRunningJob: boolean;
  resolvingQualityIssueId: string | null;
  isSavingSource: boolean;
  onManualSyncChange?: (datasetCode: string, patch: Partial<ManualSyncForm>) => void;
  onRunDataJob?: (event: FormEvent<HTMLFormElement>, datasetCode: string) => void;
  onResolveQualityIssue?: (issueId: string) => void;
  onSelectedDatasetChange?: (datasetCode: string) => void;
  onSourceChange?: (dimensionCode: string, providerCode: string) => void;
}) {
  const selectedSource = item.sources.find((source) => source.configured);
  const sourceSelectValue = selectedSource?.code ?? unconfiguredSourceValue;
  const [isTechnicalOpen, setIsTechnicalOpen] = useState(false);
  const selectedDataset =
    datasets.find((dataset) => dataset.code === selectedDatasetCode) ?? datasets[0] ?? null;

  return (
    <Card className="bg-background shadow-none">
      <CardContent className="flex flex-col gap-5 p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h4 className="text-lg font-semibold text-foreground">{item.name}</h4>
              <StatusPill tone={toneForDatasetStatus(item.status)}>
                {jobStatusText(item.status)}
              </StatusPill>
              <Badge variant="outline">{category.name}</Badge>
            </div>
            <p className="mt-2 text-sm leading-6 text-muted-foreground">{item.description}</p>
          </div>
          <div className="w-full lg:w-72">
            <Field>
              <FieldLabel htmlFor={`data-source-${item.code}`}>{item.name}数据源</FieldLabel>
              <Select
                disabled={isSavingSource || item.sources.length === 0}
                onValueChange={(providerCode) => {
                  if (providerCode !== unconfiguredSourceValue) {
                    onSourceChange?.(item.code, providerCode);
                  }
                }}
                value={sourceSelectValue}
              >
                <SelectTrigger aria-label={`${item.name}数据源`} id={`data-source-${item.code}`}>
                  <SelectValue placeholder="选择数据源" />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {selectedSource ? null : (
                      <SelectItem disabled value={unconfiguredSourceValue}>
                        选择数据源
                      </SelectItem>
                    )}
                    {item.sources.map((source) => (
                      <SelectItem key={source.code} value={source.code}>
                        {source.name}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
              <FieldDescription>
                {isSavingSource
                  ? "正在保存数据源..."
                  : selectedSource
                    ? `${selectedSource.name}（${sourceRoleText(selectedSource.role)}）`
                    : item.sources.length > 0
                      ? "尚未保存主数据源，请选择一个数据源后保存。"
                      : "暂无可选数据源"}
              </FieldDescription>
            </Field>
          </div>
        </div>

        <Alert>
          <ShieldCheck />
          <AlertDescription>{item.status_reason}</AlertDescription>
        </Alert>

        <DimensionActionGuidance item={item} />
        <DimensionQualityDiagnosis item={item} />

        <EvidenceList
          emptyTitle="暂无维度证据"
          gridClassName="md:grid-cols-2 xl:grid-cols-4"
          items={dimensionEvidenceItems(item, selectedSource)}
        />

        <section className="flex flex-col gap-3" id={`sources-${item.code}`} aria-label="数据源覆盖">
          <SectionTitle icon={Database} title="数据源覆盖" />
          <div className="flex flex-wrap gap-2">
            {item.sources.map((source) => (
              <Button
                asChild
                key={source.code}
                size="sm"
                variant={source.configured ? "default" : "outline"}
              >
                <a
                  aria-label={`查看 ${source.name} 数据源`}
                  href={`/data/sources/${encodeURIComponent(source.code)}`}
                >
                  {source.name}（{sourceRoleText(source.role)}）
                  <ArrowRight className="size-4" />
                </a>
              </Button>
            ))}
          </div>
        </section>

        <section className="flex flex-col gap-3" aria-labelledby={`quality-${item.code}`}>
          <SectionTitle icon={AlertTriangle} id={`quality-${item.code}`} title="质量问题线索" />
          {qualityIssues.length > 0 ? (
            <div className="grid gap-2">
              {qualityIssues.map((issue) => (
                <QualityIssueCard
                  issue={issue}
                  isResolving={resolvingQualityIssueId === issue.id}
                  key={issue.id}
                  onResolve={onResolveQualityIssue}
                />
              ))}
            </div>
          ) : (
            <EmptyState title="暂无关联质量问题"
              action={
                <EmptyActionGroup label="质量问题复查路径">
                  <Button asChild size="sm">
                    <a href={`#latest-job-${item.code}`}>检查同步证据</a>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <a href={`#data-source-${item.code}`}>复查主数据源</a>
                  </Button>
                </EmptyActionGroup>
              }
            >
              当前数据项没有待处理质量问题。继续核对最近同步和主数据源，确认数据仍可用于交易前判断。
            </EmptyState>
          )}
        </section>

        <section className="flex flex-col gap-3" aria-labelledby={`latest-job-${item.code}`}>
          <SectionTitle icon={Database} id={`latest-job-${item.code}`} title="最近同步证据" />
          {item.latest_job ? (
            <LatestJobEvidence item={item} />
          ) : (
            <EmptyState title="暂无同步证据"
              action={
                <EmptyActionGroup label="同步证据恢复路径">
                  <Button asChild size="sm">
                    <a href={`#datasets-${item.code}`}>执行同步</a>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/data/runs">查看同步任务</Link>
                  </Button>
                </EmptyActionGroup>
              }
            >
              当前数据项还没有可追溯的同步任务记录。
            </EmptyState>
          )}
        </section>

        <section className="flex flex-col gap-3" aria-labelledby={`datasets-${item.code}`}>
          <SectionTitle icon={Database} id={`datasets-${item.code}`} title="同步操作" />
          {!item.primary_provider_code ? (
            <EmptyState title="请先配置主数据源"
              action={
                <EmptyActionGroup label="主数据源恢复路径">
                  <Button asChild size="sm">
                    <a href={`#data-source-${item.code}`}>选择主数据源</a>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/data/sources">管理数据源</Link>
                  </Button>
                </EmptyActionGroup>
              }
            >
              保存主数据源后，系统会刷新关联同步数据和执行数据源。
            </EmptyState>
          ) : datasets.length > 0 ? (
            <div className="flex flex-col gap-3">
              <Field>
                <FieldLabel htmlFor={`sync-dataset-${item.code}`}>同步数据</FieldLabel>
                <Select
                  onValueChange={(datasetCode) => onSelectedDatasetChange?.(datasetCode)}
                  value={selectedDataset?.code ?? ""}
                >
                  <SelectTrigger aria-label="同步数据" id={`sync-dataset-${item.code}`}>
                    <SelectValue placeholder="选择同步数据" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      {datasets.map((dataset) => (
                        <SelectItem key={dataset.code} value={dataset.code}>
                          {dataset.name}
                        </SelectItem>
                      ))}
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>
              {selectedDataset ? (
                <DatasetSyncForm
                  dataset={selectedDataset}
                  form={manualSyncForms[selectedDataset.code]}
                  itemCanSync={item.can_sync}
                  syncDisabledReason={item.sync_disabled_reason}
                  isRunningJob={isRunningJob}
                  key={selectedDataset.code}
                  providerCatalog={providerCatalog}
                  providers={providers}
                  onManualSyncChange={onManualSyncChange}
                  onRunDataJob={onRunDataJob}
                />
              ) : null}
            </div>
          ) : (
            <EmptyState title="暂无可执行同步数据"
              action={
                <EmptyActionGroup label="同步数据集恢复路径">
                  <Button asChild size="sm">
                    <a href={`#sources-${item.code}`}>检查数据源覆盖</a>
                  </Button>
                  <Button asChild size="sm" variant="outline">
                    <Link href="/data/sources">管理数据源</Link>
                  </Button>
                </EmptyActionGroup>
              }
            >
              当前数据项还没有映射到可执行的数据集。
            </EmptyState>
          )}
          {selectedDataset && isRawOnlyDataset(selectedDataset.code) ? (
            <DataItemRecordPreview
              error={recordPreviewError}
              isLoading={isLoadingRecordPreview}
              records={recordPreview?.items ?? []}
              total={recordPreview?.total ?? 0}
            />
          ) : null}
        </section>

        <section className="flex flex-col gap-3">
          <Button
            onClick={() => setIsTechnicalOpen((current) => !current)}
            type="button"
            variant="outline"
          >
            {isTechnicalOpen ? "收起技术详情" : "查看技术详情"}
          </Button>
          {isTechnicalOpen ? (
            <div className="flex flex-col gap-3" aria-labelledby={`schema-${item.code}`}>
              <SectionTitle icon={Database} id={`schema-${item.code}`} title="字段与来源映射" />
              <div className="grid gap-4 xl:grid-cols-[1fr_0.9fr]">
                <div className="grid gap-2 sm:grid-cols-2">
                  {item.schema_fields.map((field) => (
                    <SchemaField key={field.key} field={field} />
                  ))}
                </div>
                <div className="flex flex-col gap-2">
                  {item.provider_mappings.map((mapping) => (
                    <ProviderMapping
                      key={`${mapping.provider_code}-${mapping.provider_api}`}
                      mapping={mapping}
                    />
                  ))}
                </div>
              </div>
            </div>
          ) : null}
        </section>
      </CardContent>
    </Card>
  );
}

function DimensionQualityDiagnosis({ item }: { item: DataDimensionItemRead }) {
  const summary = qualitySummaryForItem(item);

  return (
    <section className="flex flex-col gap-3" aria-labelledby={`quality-diagnosis-${item.code}`}>
      <SectionTitle icon={ShieldCheck} id={`quality-diagnosis-${item.code}`} title="质量诊断" />
      <Card className="bg-muted/20 shadow-none">
        <CardContent className="grid gap-3 p-3 sm:grid-cols-2 xl:grid-cols-4">
          <DiagnosisValue
            label="推荐处置"
            value={qualitySuggestedActionText(summary.suggested_action)}
          />
          <DiagnosisValue
            label="最严重级别"
            value={summary.worst_severity ? severityText(summary.worst_severity) : "暂无"}
          />
          <DiagnosisValue
            label="影响数据集"
            value={formatAffectedDatasets(summary.affected_datasets)}
          />
          <DiagnosisValue
            label="影响标的"
            value={summary.affected_symbols.join("、") || "暂无"}
          />
        </CardContent>
      </Card>
    </section>
  );
}

function DiagnosisValue({ label, value }: { label: string; value: string }) {
  return (
    <p className="text-sm leading-6 text-foreground">
      {label}：{value}
    </p>
  );
}

function DimensionActionGuidance({ item }: { item: DataDimensionItemRead }) {
  const guidance = buildDimensionActionItem(item);

  return (
    <section className="flex flex-col gap-3" aria-labelledby={`next-action-${item.code}`}>
      <SectionTitle icon={ShieldCheck} id={`next-action-${item.code}`} title="下一步动作" />
      <ActionList items={[guidance]} />
    </section>
  );
}

function LatestJobEvidence({ item }: { item: DataDimensionItemRead }) {
  const latestJob = item.latest_job;
  if (!latestJob) {
    return null;
  }

  return (
    <Card className="bg-muted/20 shadow-none">
      <CardContent className="flex flex-col gap-4 p-3">
        <div className="flex flex-col gap-3 md:flex-row md:items-start md:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <p className="break-all font-mono text-xs font-semibold text-foreground">
                {latestJob.job_code}
              </p>
              <StatusPill tone={toneForDatasetStatus(latestJob.status)}>
                {jobStatusText(latestJob.status)}
              </StatusPill>
            </div>
            <p className="mt-2 text-xs leading-5 text-muted-foreground">
              {jobTypeText(latestJob.job_type)} · {datasetLabel(latestJob.dataset)} ·{" "}
              {latestJob.provider_code}
              {latestJob.market ? ` / ${latestJob.market}` : ""}
            </p>
          </div>
          <p className="text-xs text-muted-foreground">
            完成时间 {formatDateTime(latestJob.finished_at ?? latestJob.started_at)}
          </p>
        </div>
        <EvidenceList
          className="border-0 bg-transparent p-0"
          emptyTitle="暂无最近运行证据"
          gridClassName="sm:grid-cols-3"
          items={latestJobEvidenceItems(latestJob)}
        />
        {latestJob.error_message ? (
          <Alert variant="destructive">
            <AlertDescription>{latestJob.error_message}</AlertDescription>
          </Alert>
        ) : null}
      </CardContent>
    </Card>
  );
}

function dimensionEvidenceItems(
  item: DataDimensionItemRead,
  selectedSource: DataDimensionSourceRead | undefined,
): EvidenceListItem[] {
  return [
    { label: "最新更新", value: formatDateTime(item.latest_updated_at) },
    { label: "主键", value: item.primary_key.join(" + ") },
    { label: "触发模式", value: item.update_trigger },
    { label: "主数据源", value: item.primary_provider_name ?? sourceName(selectedSource) },
  ];
}

function latestJobEvidenceItems(
  latestJob: NonNullable<DataDimensionItemRead["latest_job"]>,
): EvidenceListItem[] {
  return [
    { label: "抓取", value: `抓取 ${latestJob.records_fetched}` },
    {
      label: "写入结果",
      value: `写入 ${latestJob.records_inserted} / 更新 ${latestJob.records_updated} / 失败 ${latestJob.records_failed}`,
    },
    { label: "任务标的", value: latestJob.symbols.join("、") || "全量/未指定" },
  ];
}

function QualityIssueCard({
  issue,
  isResolving,
  onResolve,
}: {
  issue: DataQualityIssueRead;
  isResolving: boolean;
  onResolve?: (issueId: string) => void;
}) {
  const canResolve = issue.status !== "RESOLVED" && Boolean(onResolve);

  return (
    <Card className="bg-muted/20 shadow-none">
      <CardContent className="flex flex-col gap-3 p-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <p className="text-sm font-semibold text-foreground">{issueTypeText(issue.issue_type)}</p>
            <Badge variant="outline">{datasetLabel(issue.dataset)}</Badge>
            {issue.symbol ? <Badge variant="secondary">{issue.symbol}</Badge> : null}
          </div>
          <p className="mt-2 text-sm leading-6 text-muted-foreground">{issue.description}</p>
          <p className="mt-1 text-xs text-muted-foreground">
            {issueStatusText(issue.status)} · 发现时间 {formatDateTime(issue.created_at)}
          </p>
        </div>
        <div className="flex shrink-0 flex-col items-start gap-2 sm:items-end">
          <StatusPill tone={toneForSeverity(issue.severity)}>
            {severityText(issue.severity)}
          </StatusPill>
          {canResolve ? (
            <Button
              disabled={isResolving}
              onClick={() => onResolve?.(issue.id)}
              size="sm"
              type="button"
              variant="outline"
            >
              <CheckCircle2 className="size-4" />
              {isResolving ? "处理中..." : "标记已处理"}
            </Button>
          ) : null}
        </div>
      </CardContent>
    </Card>
  );
}

function DatasetSyncForm({
  dataset,
  form,
  providerCatalog,
  providers,
  itemCanSync = true,
  syncDisabledReason = null,
  isRunningJob,
  onManualSyncChange,
  onRunDataJob,
}: {
  dataset: DataOverviewDatasetRead;
  form: ManualSyncForm | undefined;
  providerCatalog: DataProviderCatalogRead | null;
  providers: DataProviderWithHealthRead[];
  itemCanSync?: boolean;
  syncDisabledReason?: string | null;
  isRunningJob: boolean;
  onManualSyncChange?: (datasetCode: string, patch: Partial<ManualSyncForm>) => void;
  onRunDataJob?: (event: FormEvent<HTMLFormElement>, datasetCode: string) => void;
}) {
  const selectedProviderCode =
    form?.providerCode || defaultProviderCodeForDataset(dataset, providerCatalog);
  const currentForm: ManualSyncForm = {
    ...form,
    dataset: dataset.code,
    providerCode: selectedProviderCode,
    executionMode: form?.executionMode ?? "execute_now",
    market: form?.market ?? dataset.market ?? "CN_A",
    symbols: form?.symbols ?? "",
    start: form?.start ?? "",
    end: form?.end ?? "",
  };
  const providerOptions = buildProviderOptions({
    catalog: providerCatalog,
    dataset,
    providerCode: selectedProviderCode,
    providers,
  });
  const executeNowSupported = isExecuteNowSupported(dataset.code, selectedProviderCode);
  const requiresDateRange = datasetRequiresDateRange(dataset.code);
  const rawOnly = isRawOnlyDataset(dataset.code);
  const dataProductPipeline = usesDataProductPipeline(dataset.code);
  const executionMode =
    executeNowSupported && currentForm.executionMode === "execute_now" && !rawOnly
      ? "execute_now"
      : "queued";
  const canSubmit = Boolean(
    itemCanSync &&
      onRunDataJob &&
      canRunManualSync({
        ...currentForm,
        providerCode: selectedProviderCode,
        executionMode,
      }),
  );

  return (
    <Card className="bg-muted/10 shadow-none">
      <CardContent className="flex flex-col gap-4 p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h5 className="text-sm font-semibold text-foreground">{dataset.name}</h5>
              <StatusPill tone={toneForDatasetStatus(dataset.status)}>
                {jobStatusText(dataset.status)}
              </StatusPill>
              {rawOnly ? <Badge variant="outline">原始抓取</Badge> : null}
            </div>
            <p className="mt-1 text-xs leading-5 text-muted-foreground">{dataset.status_reason}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Badge variant="secondary">数据日期：{dataset.latest_data_at ?? "暂无"}</Badge>
            <Badge variant={dataset.open_quality_issue_count > 0 ? "destructive" : "secondary"}>
              {dataset.open_quality_issue_count} 个质量问题
            </Badge>
          </div>
        </div>

        {!itemCanSync && syncDisabledReason ? (
          <Alert>
            <AlertDescription>{syncDisabledReason}</AlertDescription>
          </Alert>
        ) : null}

        <form onSubmit={(event) => void onRunDataJob?.(event, dataset.code)}>
          <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            <Field>
              <FieldLabel htmlFor={`manual-sync-provider-${dataset.code}`}>执行数据源</FieldLabel>
              <Select
                disabled={providerOptions.length === 0}
                onValueChange={(value) => onManualSyncChange?.(dataset.code, { providerCode: value })}
                value={selectedProviderCode}
              >
                <SelectTrigger
                  aria-label={`${dataset.name}执行数据源`}
                  id={`manual-sync-provider-${dataset.code}`}
                >
                  <SelectValue placeholder="选择数据源" />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {providerOptions.map((provider) => (
                      <SelectItem key={provider.code} value={provider.code}>
                        {provider.label}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>
            <Field>
              <FieldLabel htmlFor={`manual-sync-execution-${dataset.code}`}>执行方式</FieldLabel>
              <Select
                onValueChange={(value) =>
                  onManualSyncChange?.(dataset.code, {
                    executionMode: value as SyncExecutionMode,
                  })
                }
                value={executionMode}
              >
                <SelectTrigger
                  aria-label={`${dataset.name}执行方式`}
                  id={`manual-sync-execution-${dataset.code}`}
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    <SelectItem disabled={!executeNowSupported || rawOnly} value="execute_now">
                      立即执行
                    </SelectItem>
                    <SelectItem value="queued">
                      {dataProductPipeline ? "数据产品 Pipeline" : "排队任务"}
                    </SelectItem>
                  </SelectGroup>
                </SelectContent>
              </Select>
            </Field>
            <Field>
              <FieldLabel htmlFor={`manual-sync-market-${dataset.code}`}>市场代码</FieldLabel>
              <Input
                aria-label={`${dataset.name}市场代码`}
                id={`manual-sync-market-${dataset.code}`}
                onChange={(event) => onManualSyncChange?.(dataset.code, { market: event.target.value })}
                value={currentForm.market}
              />
            </Field>
            <Field>
              <FieldLabel htmlFor={`manual-sync-symbols-${dataset.code}`}>证券代码</FieldLabel>
              <Input
                aria-label={`${dataset.name}证券代码`}
                id={`manual-sync-symbols-${dataset.code}`}
                onChange={(event) => onManualSyncChange?.(dataset.code, { symbols: event.target.value })}
                placeholder="600000.SH,000001.SZ"
                value={currentForm.symbols}
              />
            </Field>
            {requiresDateRange ? (
              <>
                <Field>
                  <FieldLabel htmlFor={`manual-sync-start-${dataset.code}`}>开始日期</FieldLabel>
                  <DatePicker
                    aria-label={`${dataset.name}开始日期`}
                    id={`manual-sync-start-${dataset.code}`}
                    onChange={(value) => onManualSyncChange?.(dataset.code, { start: value })}
                    value={currentForm.start}
                  />
                </Field>
                <Field>
                  <FieldLabel htmlFor={`manual-sync-end-${dataset.code}`}>结束日期</FieldLabel>
                  <DatePicker
                    aria-label={`${dataset.name}结束日期`}
                    id={`manual-sync-end-${dataset.code}`}
                    onChange={(value) => onManualSyncChange?.(dataset.code, { end: value })}
                    value={currentForm.end}
                  />
                </Field>
              </>
            ) : null}
          </div>
          <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-xs leading-5 text-muted-foreground">
              {rawOnly
                ? "原始抓取：保存上游返回和 lineage，等待 adapter/worker 标准化。"
                : dataProductPipeline
                ? "异步 Pipeline：依次保存 Raw、标准化分区、质量检查和可复现 Snapshot。"
                : executionMode === "execute_now"
                ? "立即执行：可写入当前数据仓库。"
                : "排队执行：等待后台 worker 消费任务。"}
            </p>
            <Button
              className="self-start sm:self-auto"
              disabled={isRunningJob || !canSubmit}
              type="submit"
            >
              {isRunningJob
                ? rawOnly
                  ? `${dataset.name}抓取中...`
                  : dataProductPipeline
                  ? `${dataset.name}提交中...`
                  : `${dataset.name}同步中...`
                : rawOnly
                  ? `${dataset.name}创建原始抓取任务`
                  : dataProductPipeline
                  ? `${dataset.name}提交 Pipeline`
                  : executionMode === "execute_now"
                  ? `${dataset.name}立即同步`
                  : `${dataset.name}创建排队任务`}
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}

function DataItemRecordPreview({
  records,
  total,
  isLoading,
  error,
}: {
  records: DataItemRecordRead[];
  total: number;
  isLoading: boolean;
  error: string | null;
}) {
  return (
    <section className="flex flex-col gap-3" aria-labelledby="data-item-record-preview">
      <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
        <SectionTitle icon={Database} id="data-item-record-preview" title="标准化记录预览" />
        <p className="text-xs text-muted-foreground">最近 {records.length} / {total} 条</p>
      </div>
      {error ? (
        <Alert variant="destructive">
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : isLoading ? (
        <LoadingState>系统正在读取最近落库的数据项记录。</LoadingState>
      ) : records.length > 0 ? (
        <div className="grid gap-2">
          {records.map((record) => (
            <DataItemRecordPreviewCard key={record.id} record={record} />
          ))}
        </div>
      ) : (
        <EmptyState title="暂无标准化记录"
          action={
            <EmptyActionGroup label="标准化记录恢复路径">
              <Button asChild size="sm">
                <Link href="/data/runs">查看同步任务</Link>
              </Button>
              <Button asChild size="sm" variant="outline">
                <Link href="/data/sources">检查数据源</Link>
              </Button>
            </EmptyActionGroup>
          }
        >
          完成原始抓取并等待 worker 标准化后，这里会展示最近记录。
        </EmptyState>
      )}
    </section>
  );
}

function DataItemRecordPreviewCard({ record }: { record: DataItemRecordRead }) {
  return (
    <Card className="bg-background shadow-none">
      <CardContent className="flex flex-col gap-3 p-3">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="secondary">{record.provider_code}</Badge>
            <span className="break-all font-mono text-xs text-muted-foreground">
              {record.key_hash}
            </span>
          </div>
          <dl className="grid grid-cols-[auto_1fr] gap-x-2 gap-y-1 text-xs text-muted-foreground">
            <dt>生效</dt>
            <dd>{formatDateTime(record.effective_at)}</dd>
            <dt>市场已知</dt>
            <dd>{formatDateTime(record.known_at)}</dd>
            <dt>系统入库</dt>
            <dd>{formatDateTime(record.ingested_at)}</dd>
          </dl>
        </div>
        <div className="grid gap-3 md:grid-cols-2">
          <RecordObjectView title="记录主键" value={record.record_key} />
          <RecordObjectView title="记录值" value={record.values} />
        </div>
      </CardContent>
    </Card>
  );
}

function RecordObjectView({ title, value }: { title: string; value: Record<string, unknown> }) {
  const items = recordEvidenceItems(value);
  return (
    <div className="rounded-md border border-border bg-muted/20 p-3">
      <p className="text-xs font-medium text-muted-foreground">{title}</p>
      <EvidenceList
        className="mt-2 border-0 bg-transparent p-0"
        emptyDescription="原始记录中暂未返回可展示字段。"
        emptyTitle={`暂无${title}`}
        itemClassName="font-mono text-xs"
        items={items}
      />
    </div>
  );
}

function recordEvidenceItems(value: Record<string, unknown>): EvidenceListItem[] {
  return Object.entries(value).map(([key, item]) => ({
    label: key,
    value: formatRecordValue(item),
  }));
}

function formatRecordValue(value: unknown): string {
  if (value === null || value === undefined) {
    return "暂无";
  }
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  if (Array.isArray(value)) {
    return value.length > 0 ? value.map(formatRecordValue).join("、") : "无";
  }
  if (typeof value === "object") {
    const entries = Object.entries(value as Record<string, unknown>);
    return entries.length > 0
      ? entries.map(([key, item]) => `${key}：${formatRecordValue(item)}`).join("；")
      : "无";
  }
  return String(value);
}

function SectionTitle({
  icon: Icon,
  id,
  title,
}: {
  icon: typeof Database;
  id?: string;
  title: string;
}) {
  return (
    <div className="flex items-center gap-2">
      <Icon className="size-4 text-muted-foreground" />
      <h5 className="text-sm font-semibold text-foreground" id={id}>
        {title}
      </h5>
    </div>
  );
}

function SchemaField({ field }: { field: DataDimensionSchemaFieldRead }) {
  return (
    <Card className="bg-muted/20 shadow-none">
      <CardContent className="p-3">
        <div className="flex items-center justify-between gap-2">
          <span className="font-mono text-xs font-semibold text-foreground">{field.key}</span>
          <span className="text-xs text-muted-foreground">{dataTypeText(field.data_type)}</span>
        </div>
        <div className="mt-2 text-sm text-foreground">{field.label}</div>
        <div className="mt-1 text-xs text-muted-foreground">
          {field.nullable ? "可为空" : "必填"}
          {field.description ? ` · ${field.description}` : ""}
        </div>
      </CardContent>
    </Card>
  );
}

function ProviderMapping({ mapping }: { mapping: DataDimensionProviderMappingRead }) {
  return (
    <Card className="bg-muted/20 shadow-none">
      <CardContent className="p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm font-medium text-foreground">
            {mapping.provider_name} / {mapping.provider_api}
          </p>
          <Badge variant="outline">{providerMappingStatusText(mapping.status)}</Badge>
        </div>
        <div className="mt-3 grid gap-2">
          {Object.entries(mapping.field_map).slice(0, 8).map(([sourceField, targetField]) => (
            <div
              className="flex items-center justify-between gap-3 rounded-md border border-border bg-background px-2 py-1.5 text-xs"
              key={`${mapping.provider_code}-${sourceField}-${targetField}`}
            >
              <span className="font-mono text-muted-foreground">{sourceField}</span>
              <span className="font-mono font-medium text-foreground">{targetField}</span>
            </div>
          ))}
        </div>
        {mapping.notes ? (
          <p className="mt-3 text-xs leading-5 text-muted-foreground">{mapping.notes}</p>
        ) : null}
      </CardContent>
    </Card>
  );
}

function datasetsForDimension(
  item: DataDimensionItemRead,
  datasets: DataOverviewDatasetRead[],
) {
  const datasetCodes = new Set(item.dataset_codes);
  return datasets.filter((dataset) => datasetCodes.has(dataset.code));
}

function qualityIssuesForDimension(
  item: DataDimensionItemRead,
  qualityIssues: DataQualityIssueRead[],
) {
  const datasetCodes = new Set(item.dataset_codes);
  return qualityIssues.filter((issue) => datasetCodes.has(issue.dataset));
}

function qualitySummaryForItem(item: DataDimensionItemRead) {
  return item.quality_summary ?? {
    open_issue_count: item.open_quality_issue_count,
    worst_severity: null,
    issue_types: [],
    affected_datasets: item.open_quality_issue_count > 0 ? item.dataset_codes : [],
    affected_symbols: [],
    latest_issue_at: null,
    suggested_action: item.open_quality_issue_count > 0 ? "sync" : "none",
    blocking: ["blocked", "failed"].includes(item.status),
  };
}

function formatAffectedDatasets(datasetCodes: string[]) {
  return datasetCodes.map((datasetCode) => datasetLabel(datasetCode)).join("、") || "暂无";
}

function qualitySuggestedActionText(action: string) {
  const labels: Record<string, string> = {
    check_source: "检查数据源",
    configure_source: "配置主源",
    none: "无需处置",
    resolve_issue: "处理质量问题",
    sync: "补跑同步",
  };
  return labels[action] ?? action;
}

function buildProviderOptions({
  catalog,
  dataset,
  providerCode,
  providers,
}: {
  catalog: DataProviderCatalogRead | null;
  dataset: DataOverviewDatasetRead;
  providerCode: string;
  providers: DataProviderWithHealthRead[];
}) {
  const codes = providerCodesForDataset(dataset, catalog);
  const optionCodes = new Set([...codes, providerCode].filter(Boolean));

  return [...optionCodes].map((code) => {
    const provider = providers.find((item) => item.code === code);
    const status = provider
      ? provider.is_active
        ? jobStatusText((provider.health?.status ?? "ready").toLowerCase())
        : "已停用"
      : "未注册";
    const role = providerRoleText(dataset, code, codes);

    return {
      code,
      label: `${providerDisplayName(code, catalog, providers)}（${role} · ${status}）`,
    };
  });
}

function providerRoleText(
  dataset: DataOverviewDatasetRead,
  code: string,
  orderedCodes: string[],
) {
  if (dataset.primary_provider_code === code) {
    return "主源";
  }
  if (dataset.fallback_provider_codes.includes(code)) {
    return "备用源";
  }
  if (orderedCodes.includes(code)) {
    return "推荐源";
  }
  return "手动选择";
}

function sourceRoleText(role: string) {
  const roleText: Record<string, string> = {
    fallback: "备用",
    primary: "主源",
    recommended: "推荐",
  };
  return roleText[role] ?? role;
}

function sourceName(source: DataDimensionSourceRead | undefined) {
  return source?.name ?? "未配置";
}
