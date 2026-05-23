import { FormEvent, useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { DatePicker } from "@/components/ui/date-picker";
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
import { StatusPill } from "@/components/ui/status-pill";
import { formatChinaDateTime } from "@/lib/time";
import type {
  DataDimensionCategoryRead,
  DataDimensionItemRead,
  DataDimensionSchemaFieldRead,
  DataOverviewDatasetRead,
  DataOverviewRead,
  DataProviderCatalogRead,
  DataProviderWithHealthRead,
} from "@/types/datahub";

import {
  canRunManualSync,
  defaultProviderCodeForDataset,
  isExecuteNowSupported,
  jobStatusText,
  providerCodesForDataset,
  providerDisplayName,
  toneForDatasetStatus,
  type ManualSyncForm,
  type SyncExecutionMode,
} from "./data-format";
import { DataSection } from "./data-workspace-frame";

type DataOverviewPanelProps = {
  overview: DataOverviewRead | null;
  providerCatalog?: DataProviderCatalogRead | null;
  providers?: DataProviderWithHealthRead[];
  manualSyncForms?: Record<string, ManualSyncForm>;
  isRunningJob?: boolean;
  savingSourceDimensionCode?: string | null;
  onManualSyncChange?: (datasetCode: string, patch: Partial<ManualSyncForm>) => void;
  onRunDataJob?: (event: FormEvent<HTMLFormElement>, datasetCode: string) => void;
  onSourceChange?: (dimensionCode: string, providerCode: string) => void;
};

export function DataOverviewPanel({
  overview,
  providerCatalog = null,
  providers = [],
  manualSyncForms = {},
  isRunningJob = false,
  savingSourceDimensionCode = null,
  onManualSyncChange,
  onRunDataJob,
  onSourceChange,
}: DataOverviewPanelProps) {
  const [openCategories, setOpenCategories] = useState<Set<string> | null>(null);
  const [openItems, setOpenItems] = useState<Set<string> | null>(null);

  if (!overview) {
    return null;
  }

  const expandedCategories =
    openCategories ??
    new Set(overview.dimensions.slice(0, 2).map((category) => category.code));
  const expandedItems =
    openItems ??
    new Set(
      overview.dimensions
        .slice(0, 1)
        .flatMap((category) => category.items.slice(0, 1).map((item) => item.code)),
    );

  return (
    <>
      <DataSection title="指标摘要">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <Metric label="数据项" value={overview.summary.data_dimension_count} />
          <Metric label="数据源" value={overview.summary.data_source_count} />
          <Metric label="质量问题" value={overview.summary.open_quality_issue_count} />
          <Metric label="运行中任务" value={overview.summary.running_job_count} />
        </div>
      </DataSection>

      <DataSection
        description="每个数据项直接展示主备源、最近同步、质量阻断和按需同步参数。"
        title="同步配置与状态"
      >
        <div className="grid gap-3 xl:grid-cols-2">
          {overview.datasets.map((dataset) => (
            <DatasetSyncCard
              dataset={dataset}
              form={manualSyncForms[dataset.code]}
              isRunningJob={isRunningJob}
              key={dataset.code}
              providerCatalog={providerCatalog}
              providers={providers}
              onManualSyncChange={onManualSyncChange}
              onRunDataJob={onRunDataJob}
            />
          ))}
        </div>
      </DataSection>

      <DataSection title="数据项清单">
        <div className="flex flex-wrap gap-2 text-sm text-muted-foreground">
          <span>{overview.summary.data_dimension_count} 个数据项</span>
          <span>{overview.dimensions.length} 类数据类型</span>
        </div>
        <div className="flex flex-col gap-3">
          {overview.dimensions.map((category) => (
            <DimensionCategory
              category={category}
              isOpen={expandedCategories.has(category.code)}
              key={category.code}
              onToggle={() => setOpenCategories(toggleCode(expandedCategories, category.code))}
              openItems={expandedItems}
              onToggleItem={(itemCode) => setOpenItems(toggleCode(expandedItems, itemCode))}
              savingSourceDimensionCode={savingSourceDimensionCode}
              onSourceChange={onSourceChange}
            />
          ))}
        </div>
      </DataSection>
    </>
  );
}

function DatasetSyncCard({
  dataset,
  form,
  providerCatalog,
  providers,
  isRunningJob,
  onManualSyncChange,
  onRunDataJob,
}: {
  dataset: DataOverviewDatasetRead;
  form: ManualSyncForm | undefined;
  providerCatalog: DataProviderCatalogRead | null;
  providers: DataProviderWithHealthRead[];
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
  const executionMode =
    executeNowSupported && currentForm.executionMode === "execute_now" ? "execute_now" : "queued";
  const canSubmit = Boolean(
    onRunDataJob &&
      canRunManualSync({
        ...currentForm,
        providerCode: selectedProviderCode,
        executionMode,
      }),
  );
  const latestJob = dataset.latest_job;

  return (
    <Card className="bg-background shadow-none">
      <CardContent className="flex flex-col gap-4 p-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h4 className="text-base font-semibold text-foreground">{dataset.name}</h4>
              <StatusPill tone={toneForDatasetStatus(dataset.status)}>
                {jobStatusText(dataset.status)}
              </StatusPill>
            </div>
            <p className="mt-1 text-sm leading-6 text-muted-foreground">{dataset.status_reason}</p>
          </div>
          <StatusPill tone={dataset.open_quality_issue_count > 0 ? "degraded" : "ok"}>
            {dataset.open_quality_issue_count} 个质量问题
          </StatusPill>
        </div>

        <div className="grid gap-2 md:grid-cols-2">
          <SyncMetric label="主数据源" value={dataset.primary_provider_name ?? "未配置"} />
          <SyncMetric label="备用源" value={formatFallbackProviders(dataset.fallback_provider_names)} />
          <SyncMetric label="最近成功" value={formatDateTime(dataset.latest_success_at)} />
          <SyncMetric label="数据日期" value={dataset.latest_data_at ?? "尚无记录"} />
          <SyncMetric label="最近任务" value={latestJob ? jobStatusText(latestJob.status) : "尚无记录"} />
          <SyncMetric label="质量阻断" value={dataset.worst_quality_severity ?? "暂无严重级别"} />
        </div>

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
                    <SelectItem disabled={!executeNowSupported} value="execute_now">
                      立即执行
                    </SelectItem>
                    <SelectItem value="queued">排队任务</SelectItem>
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
          </div>
          <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-xs leading-5 text-muted-foreground">
              {executionMode === "execute_now"
                ? "立即执行：可写入当前数据仓库。"
                : "排队执行：等待后台 worker 消费任务。"}
            </p>
            <Button
              className="self-start sm:self-auto"
              disabled={isRunningJob || !canSubmit}
              type="submit"
            >
              {isRunningJob
                ? `${dataset.name}同步中...`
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

function SyncMetric({ label, value }: { label: string; value: string }) {
  return (
    <Card className="bg-muted/20 shadow-none">
      <CardContent className="p-3">
        <p className="text-xs text-muted-foreground">{label}</p>
        <p className="mt-1 truncate text-sm font-medium text-foreground">{value}</p>
      </CardContent>
    </Card>
  );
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

function formatFallbackProviders(providerNames: string[]) {
  return providerNames.length > 0 ? providerNames.join("、") : "暂无";
}

function DimensionCategory({
  category,
  isOpen,
  onToggle,
  openItems,
  onToggleItem,
  savingSourceDimensionCode,
  onSourceChange,
}: {
  category: DataDimensionCategoryRead;
  isOpen: boolean;
  onToggle: () => void;
  openItems: Set<string>;
  onToggleItem: (code: string) => void;
  savingSourceDimensionCode: string | null;
  onSourceChange?: (dimensionCode: string, providerCode: string) => void;
}) {
  return (
    <Card className="overflow-hidden bg-surface shadow-none">
      <Button
        aria-expanded={isOpen}
        className="flex h-auto w-full justify-between rounded-none px-4 py-3 text-left"
        onClick={onToggle}
        type="button"
        variant="ghost"
      >
        <span>
          <span className="block font-semibold text-foreground">{category.name}</span>
          <span className="mt-1 block text-xs leading-5 text-muted-foreground">
            {category.description}
          </span>
        </span>
        <span className="flex shrink-0 items-center gap-2 text-xs text-muted-foreground">
          {category.items.length} 项
          {isOpen ? <ChevronDown /> : <ChevronRight />}
        </span>
      </Button>
      {isOpen ? (
        <CardContent className="flex flex-col gap-3 border-t border-border p-3">
          {category.items.map((item) => (
            <DimensionItem
              isOpen={openItems.has(item.code)}
              item={item}
              key={item.code}
              isSavingSource={savingSourceDimensionCode === item.code}
              onSourceChange={onSourceChange}
              onToggle={() => onToggleItem(item.code)}
            />
          ))}
        </CardContent>
      ) : null}
    </Card>
  );
}

function DimensionItem({
  item,
  isOpen,
  isSavingSource,
  onSourceChange,
  onToggle,
}: {
  item: DataDimensionItemRead;
  isOpen: boolean;
  isSavingSource: boolean;
  onSourceChange?: (dimensionCode: string, providerCode: string) => void;
  onToggle: () => void;
}) {
  const selectedSource = item.sources.find((source) => source.configured) ?? item.sources[0];

  return (
    <Card className="overflow-hidden bg-background shadow-none">
      <Button
        aria-expanded={isOpen}
        className="flex h-auto w-full justify-between rounded-none px-4 py-3 text-left"
        onClick={onToggle}
        type="button"
        variant="ghost"
      >
        <span className="min-w-0">
          <span className="flex flex-wrap items-center gap-2">
            <span className="font-semibold text-foreground">{item.name}</span>
            <StatusPill tone={item.importance === "核心" ? "ok" : "neutral"}>
              {item.importance}
            </StatusPill>
            <span className="text-xs text-muted-foreground">{item.update_frequency}</span>
          </span>
          <span className="mt-1 block text-xs leading-5 text-muted-foreground">
            {item.description}
          </span>
        </span>
        {isOpen ? <ChevronDown /> : <ChevronRight />}
      </Button>
      {isOpen ? (
        <CardContent className="grid gap-4 border-t border-border p-4 xl:grid-cols-[1.1fr_1.4fr_0.8fr]">
          <div className="flex flex-col gap-3 text-sm">
            <MetaLine label="最新更新" value={formatDateTime(item.latest_updated_at)} />
            <MetaLine label="触发模式" value={item.update_trigger} />
            <MetaLine label="更新频率" value={item.update_frequency} />
            <MetaLine label="主键" value={item.primary_key.join(" + ")} />
            {item.time_field ? <MetaLine label="时间字段" value={item.time_field} /> : null}
          </div>

          <div>
            <p className="text-sm font-medium text-foreground">内部 Schema</p>
            <div className="mt-2 grid gap-2 sm:grid-cols-2">
              {item.schema_fields.map((field) => (
                <SchemaField key={field.key} field={field} />
              ))}
            </div>
          </div>

          <div className="flex flex-col gap-3">
            <Field>
              <FieldLabel htmlFor={`data-source-${item.code}`}>数据源</FieldLabel>
              <Select
                disabled={isSavingSource || item.sources.length === 0}
                onValueChange={(providerCode) => onSourceChange?.(item.code, providerCode)}
                value={selectedSource?.code ?? ""}
              >
                <SelectTrigger aria-label={`${item.name}数据源`} id={`data-source-${item.code}`}>
                  <SelectValue placeholder="选择数据源" />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {item.sources.map((source) => (
                      <SelectItem key={source.code} value={source.code}>
                        {source.name}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
              {selectedSource ? (
                <FieldDescription>
                  {isSavingSource
                    ? "正在保存数据源..."
                    : `${selectedSource.name}（${sourceRoleText(selectedSource.role)}）`}
                </FieldDescription>
              ) : null}
            </Field>
            <Alert>
              <AlertDescription className="text-xs leading-5">
                {item.provider_mappings.map((mapping) => (
                  <div key={`${item.code}-${mapping.provider_code}-${mapping.provider_api}`}>
                    {mapping.provider_name} / {mapping.provider_api}
                  </div>
                ))}
              </AlertDescription>
            </Alert>
          </div>
        </CardContent>
      ) : null}
    </Card>
  );
}

function SchemaField({ field }: { field: DataDimensionSchemaFieldRead }) {
  return (
    <Card className="bg-muted/20 shadow-none">
      <CardContent className="p-3">
        <div className="flex items-center justify-between gap-2">
          <span className="font-mono text-xs font-semibold text-foreground">{field.key}</span>
          <span className="text-xs text-muted-foreground">{field.data_type}</span>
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

function MetaLine({ label, value }: { label: string; value: string }) {
  return (
    <Card className="bg-muted/20 shadow-none">
      <CardContent className="p-3 text-sm">
        <span className="text-muted-foreground">{label}：</span>{" "}
        <span className="font-medium text-foreground">{value}</span>
      </CardContent>
    </Card>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return (
    <Card className="bg-muted/20 shadow-none">
      <CardContent className="p-3">
        <p className="text-xs text-muted-foreground">{label}</p>
        <p className="mt-2 text-2xl font-semibold text-foreground">{value}</p>
      </CardContent>
    </Card>
  );
}

function toggleCode(current: Set<string>, code: string) {
  return () => {
    const next = new Set(current);
    if (next.has(code)) {
      next.delete(code);
    } else {
      next.add(code);
    }
    return next;
  };
}

function formatDateTime(value: string | null) {
  return formatChinaDateTime(value);
}

function sourceRoleText(role: string) {
  const roleText: Record<string, string> = {
    fallback: "备用",
    primary: "主源",
    recommended: "推荐",
  };
  return roleText[role] ?? role;
}
