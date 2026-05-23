import { FormEvent } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import type {
  DataDimensionCategoryRead,
  DataJobRead,
  DataOverviewDatasetRead,
  DataProviderCatalogItemRead,
  DataProviderCatalogRead,
  DataProviderWithHealthRead,
} from "@/types/datahub";

import { type ProviderConfigForm } from "./data-format";
import { DataSourceCapabilityPanel } from "./data-source-capability-panel";
import { DataSourceImpactPanel } from "./data-source-impact-panel";
import { DataSourceProviderHealthPill, authTypeText, providerTypeText } from "./data-source-provider-status";
import { DataSourceSummary } from "./data-source-summary";
import { DataSourceWorkbench } from "./data-source-workbench";

type DataSourcePanelProps = {
  catalog: DataProviderCatalogRead | null;
  datasets: DataOverviewDatasetRead[];
  dimensions: DataDimensionCategoryRead[];
  jobs: DataJobRead[];
  providers: DataProviderWithHealthRead[];
  selectedProviderCode: string;
  providerConfigForm: ProviderConfigForm;
  providerConfigErrors: Record<string, string>;
  isSavingProvider: boolean;
  isTestingAllProviders: boolean;
  retryingJobId: string | null;
  testingProviderCode: string | null;
  onProviderChange: (code: string | null) => void;
  onProviderConfigChange: (key: string, value: string) => void;
  onRetryJob: (job: DataJobRead) => void;
  onSaveProvider: (event: FormEvent<HTMLFormElement>) => void;
  onTestAllProviders: () => void;
  onTestProvider: (code: string) => void;
};

type ProviderGroup = {
  key: string;
  title: string;
  description: string;
  providers: DataProviderCatalogItemRead[];
};

export function DataSourcePanel({
  catalog,
  datasets,
  dimensions,
  jobs,
  providers,
  selectedProviderCode,
  providerConfigForm,
  providerConfigErrors,
  isSavingProvider,
  isTestingAllProviders,
  retryingJobId,
  testingProviderCode,
  onRetryJob,
  onProviderChange,
  onProviderConfigChange,
  onSaveProvider,
  onTestAllProviders,
  onTestProvider,
}: DataSourcePanelProps) {
  if (!catalog) {
    return null;
  }

  const providerItems = buildProviderList(catalog);
  const activeProvider =
    providerItems.find((provider) => provider.code === selectedProviderCode) ??
    providerItems.find((provider) => isPublicProvider(provider)) ??
    providerItems[0] ??
    null;
  const activeProviderRecord = activeProvider
    ? providers.find((provider) => provider.code === activeProvider.code)
    : undefined;
  const providerGroups = buildProviderGroups(providerItems);

  return (
    <div className="flex flex-col gap-5">
      <DataSourceSummary
        isTestingAllProviders={isTestingAllProviders}
        onTestAllProviders={onTestAllProviders}
        providerItems={providerItems}
        providers={providers}
      />

      <section className="grid gap-5 xl:grid-cols-[320px_minmax(0,1fr)]" aria-label="数据源操作工作台">
        <aside className="flex flex-col gap-4" aria-labelledby="data-source-directory-heading">
          <div className="flex flex-col gap-1">
            <h4 className="text-sm font-semibold text-foreground" id="data-source-directory-heading">
              数据源目录
            </h4>
            <p className="text-xs leading-5 text-muted-foreground">
              先选择数据源，再完成配置、探活和影响处置。
            </p>
          </div>
          {providerGroups.map((group) => (
            <ProviderListGroup
              activeProviderCode={activeProvider?.code ?? ""}
              group={group}
              key={group.key}
              onProviderChange={onProviderChange}
              providers={providers}
            />
          ))}
        </aside>

        {activeProvider ? (
          <ProviderOperationsPanel
            catalog={catalog}
            dimensions={dimensions}
            isSavingProvider={isSavingProvider}
            isTestingProvider={testingProviderCode === activeProvider.code}
            onProviderConfigChange={onProviderConfigChange}
            onRetryJob={onRetryJob}
            onSaveProvider={onSaveProvider}
            onTestProvider={() => onTestProvider(activeProvider.code)}
            provider={activeProvider}
            providerConfigErrors={providerConfigErrors}
            providerConfigForm={providerConfigForm}
            relatedDatasets={datasets.filter((dataset) =>
              isDatasetRelatedToProvider(dataset, activeProvider.code),
            )}
            recentJobs={jobs.filter((job) => job.provider_code === activeProvider.code).slice(0, 5)}
            providerRecord={activeProviderRecord}
            retryingJobId={retryingJobId}
          />
        ) : (
          <EmptyState title="暂无可管理数据源">
            当前目录中没有可管理的数据源。
          </EmptyState>
        )}
      </section>
    </div>
  );
}

function ProviderListGroup({
  activeProviderCode,
  group,
  providers,
  onProviderChange,
}: {
  activeProviderCode: string;
  group: ProviderGroup;
  providers: DataProviderWithHealthRead[];
  onProviderChange: (code: string | null) => void;
}) {
  return (
    <section className="flex flex-col gap-2" aria-labelledby={`provider-group-${group.key}`}>
      <div className="flex flex-col gap-1">
        <div className="flex items-center justify-between gap-2">
          <h4 className="text-sm font-semibold text-foreground" id={`provider-group-${group.key}`}>
            {group.title}
          </h4>
          <span className="shrink-0 whitespace-nowrap">
            <StatusPill tone="neutral">{formatGroupProviderCount(group.providers.length)}</StatusPill>
          </span>
        </div>
        <p className="text-xs leading-5 text-muted-foreground">{group.description}</p>
      </div>
      <div className="flex flex-col gap-2">
        {group.providers.map((provider) => (
          <ProviderListButton
            isActive={activeProviderCode === provider.code}
            key={provider.code}
            onSelect={() => onProviderChange(provider.code)}
            provider={provider}
            providerRecord={providers.find((item) => item.code === provider.code)}
          />
        ))}
      </div>
    </section>
  );
}

function ProviderListButton({
  provider,
  providerRecord,
  isActive,
  onSelect,
}: {
  provider: DataProviderCatalogItemRead;
  providerRecord: DataProviderWithHealthRead | undefined;
  isActive: boolean;
  onSelect: () => void;
}) {
  return (
    <Button
      aria-pressed={isActive}
      aria-label={`管理 ${provider.name}`}
      className="min-h-24 w-full justify-start border-border bg-background px-3 py-3 text-left shadow-none transition-[background-color,border-color,box-shadow] data-[state=selected]:border-primary/70 data-[state=selected]:bg-primary/5 data-[state=selected]:shadow-sm data-[state=selected]:ring-1 data-[state=selected]:ring-primary/20 hover:bg-muted/40"
      data-state={isActive ? "selected" : "idle"}
      onClick={onSelect}
      type="button"
      variant="outline"
    >
      <span className="flex min-w-0 flex-1 flex-col gap-2">
        <span className="flex items-center justify-between gap-2">
          <span className="truncate text-sm font-semibold">{provider.name}</span>
          <DataSourceProviderHealthPill providerRecord={providerRecord} />
        </span>
        <span className="flex flex-wrap gap-2">
          <Badge variant="outline">{providerTypeText(provider.provider_type)}</Badge>
          <Badge variant="secondary">{authTypeText(provider.auth_type)}</Badge>
          <Badge variant="secondary">{provider.supported_datasets.length} 个数据项</Badge>
        </span>
      </span>
    </Button>
  );
}

function ProviderOperationsPanel({
  catalog,
  dimensions,
  provider,
  providerRecord,
  providerConfigForm,
  providerConfigErrors,
  relatedDatasets,
  isSavingProvider,
  isTestingProvider,
  retryingJobId,
  onProviderConfigChange,
  onRetryJob,
  onSaveProvider,
  onTestProvider,
  recentJobs,
}: {
  catalog: DataProviderCatalogRead;
  dimensions: DataDimensionCategoryRead[];
  provider: DataProviderCatalogItemRead;
  providerRecord: DataProviderWithHealthRead | undefined;
  providerConfigForm: ProviderConfigForm;
  providerConfigErrors: Record<string, string>;
  relatedDatasets: DataOverviewDatasetRead[];
  isSavingProvider: boolean;
  isTestingProvider: boolean;
  retryingJobId: string | null;
  onProviderConfigChange: (key: string, value: string) => void;
  onRetryJob: (job: DataJobRead) => void;
  onSaveProvider: (event: FormEvent<HTMLFormElement>) => void;
  onTestProvider: () => void;
  recentJobs: DataJobRead[];
}) {
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <DataSourceWorkbench
        isSavingProvider={isSavingProvider}
        isTestingProvider={isTestingProvider}
        onProviderConfigChange={onProviderConfigChange}
        onSaveProvider={onSaveProvider}
        onTestProvider={onTestProvider}
        provider={provider}
        providerConfigErrors={providerConfigErrors}
        providerConfigForm={providerConfigForm}
        providerRecord={providerRecord}
      />

      <DataSourceImpactPanel
        catalog={catalog}
        dimensions={dimensions}
        onRetryJob={onRetryJob}
        provider={provider}
        recentJobs={recentJobs}
        relatedDatasets={relatedDatasets}
        retryingJobId={retryingJobId}
      />

      <section className="flex flex-col gap-3 rounded-md border border-border bg-background p-4" aria-label="低频能力信息">
        <DataSourceCapabilityPanel catalog={catalog} provider={provider} />
      </section>
    </div>
  );
}

function isDatasetRelatedToProvider(dataset: DataOverviewDatasetRead, providerCode: string) {
  return (
    dataset.primary_provider_code === providerCode ||
    dataset.fallback_provider_codes.includes(providerCode)
  );
}

function buildProviderList(catalog: DataProviderCatalogRead): DataProviderCatalogItemRead[] {
  return [...catalog.providers].sort((left, right) => {
    if (isPublicProvider(left) && !isPublicProvider(right)) {
      return -1;
    }
    if (!isPublicProvider(left) && isPublicProvider(right)) {
      return 1;
    }
    return left.name.localeCompare(right.name);
  });
}

function buildProviderGroups(providers: DataProviderCatalogItemRead[]): ProviderGroup[] {
  const groups = [
    {
      key: "public",
      title: "公开数据源",
      description: "可直接从公开接口或公开网页获取，适合作为补充、校验和轻量研究来源。",
      providers: providers.filter((provider) => isPublicProvider(provider)),
    },
    {
      key: "authorized",
      title: "需授权数据源",
      description: "需要 Token、API Key 或账号授权，适合作为主数据源或稳定商业数据入口。",
      providers: providers.filter((provider) => !isPublicProvider(provider)),
    },
  ];

  return groups.filter((group) => group.providers.length > 0);
}

function isPublicProvider(provider: DataProviderCatalogItemRead) {
  return provider.auth_type === "none";
}

function formatGroupProviderCount(count: number) {
  return `${count} 个数据源`;
}
