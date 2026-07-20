import { type FormEvent } from "react";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyActionGroup, EmptyState } from "@/components/ui/feedback-state";
import { StatusPill } from "@/components/ui/status-pill";
import type {
  DataProviderCatalogItemRead,
  DataProviderCatalogRead,
  DataProviderWithHealthRead,
} from "@/types/datahub";

import { type ProviderConfigForm } from "./data-format";
import {
  authTypeText,
  DataSourceProviderHealthPill,
  isPublicProvider,
  providerTypeText,
} from "./data-source-provider-status";
import { DataSourceSummary } from "./data-source-summary";
import { DataSourceWorkbench } from "./data-source-workbench";

type DataSourcePanelProps = {
  accessToken: string | null;
  catalog: DataProviderCatalogRead | null;
  providers: DataProviderWithHealthRead[];
  selectedProviderCode: string;
  providerConfigForm: ProviderConfigForm;
  providerConfigErrors: Record<string, string>;
  isSavingProvider: boolean;
  isTestingAllProviders: boolean;
  testingProviderCode: string | null;
  onProviderChange: (code: string | null) => void;
  onProviderConfigChange: (key: string, value: string) => void;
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
  accessToken,
  catalog,
  providers,
  selectedProviderCode,
  providerConfigForm,
  providerConfigErrors,
  isSavingProvider,
  isTestingAllProviders,
  testingProviderCode,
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
  const emptyProviderAction = (
    <EmptyActionGroup label="数据源目录恢复路径">
      <Button asChild size="sm">
        <Link href="/data/items">配置数据项主源</Link>
      </Button>
      <Button asChild size="sm" variant="outline">
        <Link href="/data/runs">查看同步任务</Link>
      </Button>
    </EmptyActionGroup>
  );

  return (
    <div className="flex flex-col gap-5">
      <DataSourceSummary
        isTestingAllProviders={isTestingAllProviders}
        onTestAllProviders={onTestAllProviders}
        providerItems={providerItems}
        providers={providers}
      />

      <section className="flex flex-col gap-4" aria-label="数据源控制台">
        <div className="grid gap-4 xl:grid-cols-[minmax(260px,0.38fr)_minmax(0,1fr)]">
          <section
            className="flex min-w-0 flex-col gap-4 rounded-md border border-border bg-background p-4"
            aria-labelledby="data-source-directory-heading"
          >
            <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
              <div className="min-w-0">
                <h4 className="text-sm font-semibold text-foreground" id="data-source-directory-heading">
                  数据源目录
                </h4>
                <p className="mt-1 text-xs leading-5 text-muted-foreground">
                  选择数据源后维护配置、接口和健康状态。
                </p>
              </div>
              <StatusPill tone="neutral">{providerItems.length} 个数据源</StatusPill>
            </div>
            <div className="flex flex-col gap-4">
              {providerGroups.map((group) => (
                <ProviderListGroup
                  activeProviderCode={activeProvider?.code ?? ""}
                  group={group}
                  key={group.key}
                  onProviderChange={onProviderChange}
                  providers={providers}
                />
              ))}
            </div>
          </section>

          {activeProvider ? (
            <ProviderOperationsPanel
              accessToken={accessToken}
              isSavingProvider={isSavingProvider}
              isTestingProvider={testingProviderCode === activeProvider.code}
              onProviderConfigChange={onProviderConfigChange}
              onSaveProvider={onSaveProvider}
              onTestProvider={() => onTestProvider(activeProvider.code)}
              provider={activeProvider}
              providerConfigErrors={providerConfigErrors}
              providerConfigForm={providerConfigForm}
              providerRecord={activeProviderRecord}
            />
          ) : (
            <EmptyState title="暂无可管理数据源" action={emptyProviderAction}>
              暂无可管理数据源。先确认数据源目录是否随版本加载，再回到数据项配置主源；如果刚完成同步，查看同步任务确认是否生成上游证据。
            </EmptyState>
          )}
        </div>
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
  const availableCount = group.providers.filter((provider) =>
    providers.some((item) => item.code === provider.code && item.health?.status === "OK"),
  ).length;

  return (
    <section className="flex flex-col gap-2" aria-labelledby={`provider-group-${group.key}`}>
      <div className="flex flex-col gap-1 px-1">
        <div className="flex items-center justify-between gap-3">
          <h4 className="text-sm font-semibold text-foreground" id={`provider-group-${group.key}`}>
            {group.title}
          </h4>
          <span className="shrink-0 whitespace-nowrap">
            <StatusPill tone={availableCount > 0 ? "ok" : "neutral"}>
              {availableCount}/{group.providers.length} 可用
            </StatusPill>
          </span>
        </div>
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
      className="h-auto min-h-[92px] w-full items-start justify-start whitespace-normal border-border bg-background px-3 py-3 text-left leading-normal shadow-none transition-[background-color,border-color,box-shadow] data-[state=selected]:border-primary/70 data-[state=selected]:bg-primary/5 data-[state=selected]:shadow-sm data-[state=selected]:ring-1 data-[state=selected]:ring-primary/20 hover:bg-muted/40"
      data-state={isActive ? "selected" : "idle"}
      onClick={onSelect}
      type="button"
      variant="outline"
    >
      <span className="grid w-full min-w-0 grid-cols-[auto_minmax(0,1fr)_auto] items-start gap-x-3 gap-y-2">
        <span
          aria-hidden="true"
          className="col-start-1 row-span-2 mt-1.5 size-2 shrink-0 rounded-full bg-muted-foreground data-[state=selected]:bg-primary"
          data-state={isActive ? "selected" : "idle"}
        />
        <span className="col-start-2 min-w-0">
          <span className="block truncate text-sm font-semibold leading-5">{provider.name}</span>
          <span className="mt-0.5 block truncate text-xs leading-4 text-muted-foreground">
            {provider.code}
          </span>
        </span>
        <span className="col-start-3 shrink-0 justify-self-end">
          <DataSourceProviderHealthPill providerRecord={providerRecord} />
        </span>
        <span className="col-span-2 col-start-2 flex min-w-0 flex-wrap items-center gap-1.5">
          <Badge variant="outline">{providerTypeText(provider.provider_type)}</Badge>
          <Badge variant="secondary">{authTypeText(provider.auth_type)}</Badge>
          <Badge variant="secondary">{provider.supported_datasets.length} 项</Badge>
        </span>
      </span>
    </Button>
  );
}

function ProviderOperationsPanel({
  accessToken,
  provider,
  providerRecord,
  providerConfigForm,
  providerConfigErrors,
  isSavingProvider,
  isTestingProvider,
  onProviderConfigChange,
  onSaveProvider,
  onTestProvider,
}: {
  accessToken: string | null;
  provider: DataProviderCatalogItemRead;
  providerRecord: DataProviderWithHealthRead | undefined;
  providerConfigForm: ProviderConfigForm;
  providerConfigErrors: Record<string, string>;
  isSavingProvider: boolean;
  isTestingProvider: boolean;
  onProviderConfigChange: (key: string, value: string) => void;
  onSaveProvider: (event: FormEvent<HTMLFormElement>) => void;
  onTestProvider: () => void;
}) {
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <DataSourceWorkbench
        accessToken={accessToken}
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
    </div>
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
