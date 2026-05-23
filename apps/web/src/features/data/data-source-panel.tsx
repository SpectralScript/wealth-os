import { FormEvent } from "react";
import {
  Activity,
  CheckCircle2,
  Database,
  KeyRound,
  type LucideIcon,
  PlayCircle,
  Settings2,
  ShieldCheck,
} from "lucide-react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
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
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import type {
  DataDatasetCatalogItemRead,
  DataProviderCatalogItemRead,
  DataProviderCatalogRead,
  DataProviderWithHealthRead,
  DataSourceSelectionRead,
} from "@/types/datahub";

import {
  configurableProviderFields,
  formatDateTime,
  jobStatusText,
  toneForHealth,
  valueToInput,
  type ProviderConfigForm,
} from "./data-format";

type DataSourcePanelProps = {
  catalog: DataProviderCatalogRead | null;
  providers: DataProviderWithHealthRead[];
  selectedProviderCode: string;
  providerConfigForm: ProviderConfigForm;
  providerConfigErrors: Record<string, string>;
  isSavingProvider: boolean;
  savingSourceDatasetCode: string | null;
  testingProviderCode: string | null;
  sourceSelections: DataSourceSelectionRead[];
  onProviderChange: (code: string | null) => void;
  onProviderConfigChange: (key: string, value: string) => void;
  onPrimaryProviderChange: (datasetCode: string, providerCode: string) => void;
  onSaveProvider: (event: FormEvent<HTMLFormElement>) => void;
  onTestProvider: (code: string) => void;
};

type ProviderGroup = {
  key: string;
  title: string;
  description: string;
  providers: DataProviderCatalogItemRead[];
};

type SummaryItem = {
  icon: LucideIcon;
  label: string;
  value: string;
  tone: StatusTone;
};

export function DataSourcePanel({
  catalog,
  providers,
  selectedProviderCode,
  providerConfigForm,
  providerConfigErrors,
  isSavingProvider,
  savingSourceDatasetCode,
  testingProviderCode,
  sourceSelections,
  onProviderChange,
  onProviderConfigChange,
  onPrimaryProviderChange,
  onSaveProvider,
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
  const summaryItems = buildSummaryItems(providerItems, providers);

  return (
    <div className="flex flex-col gap-5">
      <section className="flex flex-col gap-3" aria-labelledby="data-source-summary-heading">
        <div className="flex items-center justify-between gap-3">
          <h4 className="text-sm font-semibold text-foreground" id="data-source-summary-heading">
            运行摘要
          </h4>
          <StatusPill tone="neutral">{formatProviderCount(providerItems.length)}</StatusPill>
        </div>
        <div className="grid gap-3 md:grid-cols-4">
          {summaryItems.map((item) => (
            <SummaryMetric item={item} key={item.label} />
          ))}
        </div>
      </section>

      <section className="grid gap-5 xl:grid-cols-[320px_1fr]" aria-label="数据源操作工作台">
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

        {activeProvider ? (
          <ProviderOperationsPanel
            catalog={catalog}
            isSavingProvider={isSavingProvider}
            isTestingProvider={testingProviderCode === activeProvider.code}
            onProviderConfigChange={onProviderConfigChange}
            onPrimaryProviderChange={onPrimaryProviderChange}
            onSaveProvider={onSaveProvider}
            onTestProvider={() => onTestProvider(activeProvider.code)}
            provider={activeProvider}
            providerConfigErrors={providerConfigErrors}
            providerConfigForm={providerConfigForm}
            providerRecord={activeProviderRecord}
            savingSourceDatasetCode={savingSourceDatasetCode}
            sourceSelections={sourceSelections}
            providers={providers}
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

function SummaryMetric({ item }: { item: SummaryItem }) {
  const Icon = item.icon;

  return (
    <div className="rounded-md border border-border bg-muted/20 p-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs text-muted-foreground">{item.label}</span>
        <StatusPill tone={item.tone}>
          <Icon />
        </StatusPill>
      </div>
      <p className="mt-2 text-xl font-semibold text-foreground">{item.value}</p>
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
          <ProviderHealthPill providerRecord={providerRecord} />
        </span>
        <span className="flex flex-wrap gap-2">
          <Badge variant="outline">{providerTypeText(provider.provider_type)}</Badge>
          <Badge variant="secondary">{authTypeText(provider.auth_type)}</Badge>
          <Badge variant="secondary">{provider.supported_datasets.length} 个数据项目</Badge>
        </span>
      </span>
    </Button>
  );
}

function ProviderOperationsPanel({
  catalog,
  provider,
  providerRecord,
  providerConfigForm,
  providerConfigErrors,
  providers,
  savingSourceDatasetCode,
  sourceSelections,
  isSavingProvider,
  isTestingProvider,
  onProviderConfigChange,
  onPrimaryProviderChange,
  onSaveProvider,
  onTestProvider,
}: {
  catalog: DataProviderCatalogRead;
  provider: DataProviderCatalogItemRead;
  providerRecord: DataProviderWithHealthRead | undefined;
  providerConfigForm: ProviderConfigForm;
  providerConfigErrors: Record<string, string>;
  providers: DataProviderWithHealthRead[];
  savingSourceDatasetCode: string | null;
  sourceSelections: DataSourceSelectionRead[];
  isSavingProvider: boolean;
  isTestingProvider: boolean;
  onProviderConfigChange: (key: string, value: string) => void;
  onPrimaryProviderChange: (datasetCode: string, providerCode: string) => void;
  onSaveProvider: (event: FormEvent<HTMLFormElement>) => void;
  onTestProvider: () => void;
}) {
  const health = providerRecord?.health;
  const configFields = configurableProviderFields(provider);

  return (
    <form
      aria-label={`${provider.name} 配置`}
      className="flex flex-col gap-5 rounded-md border border-border bg-background p-4"
      noValidate
      onSubmit={(event) => void onSaveProvider(event)}
    >
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h4 className="text-lg font-semibold text-foreground">{provider.name} 数据源档案</h4>
            <ProviderHealthPill providerRecord={providerRecord} />
          </div>
          <p className="mt-2 text-sm leading-6 text-muted-foreground">{provider.description}</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Badge variant="outline">{providerTypeText(provider.provider_type)}</Badge>
            <Badge variant="secondary">{authTypeText(provider.auth_type)}</Badge>
            <Badge variant="secondary">{provider.supported_datasets.length} 个数据项目</Badge>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button disabled={isTestingProvider} onClick={onTestProvider} type="button" variant="outline">
            <PlayCircle data-icon="inline-start" />
            {isTestingProvider ? "测试中..." : "测试连接"}
          </Button>
        </div>
      </div>

      <Alert>
        <ShieldCheck />
        <AlertDescription>{nextProviderActionText(provider, providerRecord)}</AlertDescription>
      </Alert>

      <Separator />

      <div className="flex flex-col gap-5">
        <section className="flex flex-col gap-3" aria-label="连接配置">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <SectionTitle icon={KeyRound} title="连接配置" />
            <Button className="self-start sm:self-auto" disabled={isSavingProvider} type="submit">
              <Settings2 data-icon="inline-start" />
              {isSavingProvider ? "保存中..." : "保存配置"}
            </Button>
          </div>
          {configFields.length > 0 ? (
            <FieldGroup className="gap-3">
              {configFields.map((field) => {
                const inputId = `provider-${provider.code}-${field.key}`;

                return (
                  <Field data-invalid={Boolean(providerConfigErrors[field.key])} key={field.key}>
                    <FieldLabel htmlFor={inputId}>
                      {provider.name} {field.label}
                    </FieldLabel>
                    <Input
                      aria-invalid={Boolean(providerConfigErrors[field.key])}
                      id={inputId}
                      onChange={(event) => onProviderConfigChange(field.key, event.target.value)}
                      placeholder={valueToInput(field.default)}
                      required={field.required}
                      type={field.secret || field.field_type === "password" ? "password" : "text"}
                      value={providerConfigForm[field.key] ?? ""}
                    />
                    {field.description ? (
                      <FieldDescription>{field.description}</FieldDescription>
                    ) : null}
                    <FieldError>{providerConfigErrors[field.key]}</FieldError>
                  </Field>
                );
              })}
            </FieldGroup>
          ) : (
            <EmptyState title="无需配置">
              无需填写 Token 或 SDK 包名，系统使用内置 {provider.name} 运行时。
            </EmptyState>
          )}
          {provider.notes ? (
            <p className="text-xs leading-5 text-muted-foreground">{provider.notes}</p>
          ) : null}
        </section>

        <section className="flex flex-col gap-3" aria-label="数据项目覆盖">
          <SectionTitle icon={Database} title="支持的数据项目" />
          <div className="flex flex-wrap gap-2">
            {provider.supported_datasets.map((dataset) => (
              <Badge key={dataset} variant="outline">
                {datasetLabel(dataset)}
              </Badge>
            ))}
          </div>
        </section>

        <SourceStrategyPanel
          catalog={catalog}
          provider={provider}
          providers={providers}
          savingDatasetCode={savingSourceDatasetCode}
          selections={sourceSelections}
          onPrimaryProviderChange={onPrimaryProviderChange}
        />

        <section className="flex flex-col gap-3" aria-label="探活证据">
          <SectionTitle icon={Activity} title="探活证据" />
          <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
            <HealthEvidence label="注册状态" value={providerRecord ? "已注册" : "未注册"} />
            <HealthEvidence label="健康状态" value={providerHealthText(providerRecord)} />
            <HealthEvidence label="检查时间" value={formatDateTime(health?.checked_at ?? null)} />
            <HealthEvidence label="最近成功" value={formatDateTime(health?.last_success_at ?? null)} />
            <HealthEvidence label="延迟" value={health?.latency_ms == null ? "暂无记录" : `${health.latency_ms} ms`} />
            <HealthEvidence label="状态说明" value={healthStatusMessage(providerRecord)} />
          </div>
        </section>
      </div>
    </form>
  );
}

function SourceStrategyPanel({
  catalog,
  provider,
  providers,
  savingDatasetCode,
  selections,
  onPrimaryProviderChange,
}: {
  catalog: DataProviderCatalogRead;
  provider: DataProviderCatalogItemRead;
  providers: DataProviderWithHealthRead[];
  savingDatasetCode: string | null;
  selections: DataSourceSelectionRead[];
  onPrimaryProviderChange: (datasetCode: string, providerCode: string) => void;
}) {
  const datasets = catalog.datasets.filter(
    (dataset) =>
      provider.supported_datasets.includes(dataset.code) &&
      dataset.recommended_providers.length > 0,
  );

  return (
    <section className="flex flex-col gap-3" aria-label="数据项目来源策略">
      <div className="flex flex-col gap-1">
        <SectionTitle icon={ShieldCheck} title="数据项目来源策略" />
        <p className="text-xs leading-5 text-muted-foreground">
          当前数据源可覆盖的数据项目，可以在这里调整主源；备用源会按现有启用顺序保留。
        </p>
      </div>
      {datasets.length > 0 ? (
        <FieldGroup className="gap-3">
          {datasets.map((dataset) => (
            <SourceStrategyField
              catalog={catalog}
              dataset={dataset}
              key={dataset.code}
              providers={providers}
              savingDatasetCode={savingDatasetCode}
              selections={selections}
              onPrimaryProviderChange={onPrimaryProviderChange}
            />
          ))}
        </FieldGroup>
      ) : (
        <EmptyState title="暂无可配置来源策略">
          当前数据源暂未关联可直接切换的数据项目。
        </EmptyState>
      )}
    </section>
  );
}

function SourceStrategyField({
  catalog,
  dataset,
  providers,
  savingDatasetCode,
  selections,
  onPrimaryProviderChange,
}: {
  catalog: DataProviderCatalogRead;
  dataset: DataDatasetCatalogItemRead;
  providers: DataProviderWithHealthRead[];
  savingDatasetCode: string | null;
  selections: DataSourceSelectionRead[];
  onPrimaryProviderChange: (datasetCode: string, providerCode: string) => void;
}) {
  const currentSelections = selectionsForDataset(selections, dataset);
  const primaryProviderCode =
    currentSelections.find((selection) => selection.purpose === "primary")?.provider_code ??
    currentSelections[0]?.provider_code ??
    dataset.recommended_providers[0] ??
    "";
  const fallbackProviderCodes = currentSelections
    .filter((selection) => selection.provider_code !== primaryProviderCode)
    .map((selection) => selection.provider_code);
  const selectId = `source-strategy-${dataset.code}`;
  const isSaving = savingDatasetCode === dataset.code;

  return (
    <Field className="rounded-md border border-border bg-muted/10 p-3">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <FieldLabel htmlFor={selectId}>
            <span>{dataset.name}</span>
            <span className="sr-only">主数据源</span>
          </FieldLabel>
          <FieldDescription className="mt-1">
            {dataset.category} · {dataset.market ?? "跨市场"} · {dataset.description}
          </FieldDescription>
          <div className="mt-2 flex flex-wrap gap-2">
            <Badge variant="secondary">
              当前主源：{providerNameByCode(primaryProviderCode, catalog)}
            </Badge>
            <Badge variant="outline">
              备用源：{formatFallbackProviders(fallbackProviderCodes, catalog)}
            </Badge>
          </div>
        </div>
        <div className="w-full lg:w-64">
          <Select
            disabled={isSaving}
            onValueChange={(value) => {
              if (value !== primaryProviderCode) {
                onPrimaryProviderChange(dataset.code, value);
              }
            }}
            value={primaryProviderCode}
          >
            <SelectTrigger aria-label={`${dataset.name}主数据源`} id={selectId}>
              <SelectValue placeholder="选择主数据源" />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                {dataset.recommended_providers.map((providerCode) => (
                  <SelectItem key={providerCode} value={providerCode}>
                    {providerNameByCode(providerCode, catalog)}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
          <p className="mt-2 text-xs leading-5 text-muted-foreground">
            {isSaving ? "正在保存来源策略..." : sourceProviderStatusText(primaryProviderCode, providers)}
          </p>
        </div>
      </div>
    </Field>
  );
}

function SectionTitle({ icon: Icon, title }: { icon: LucideIcon; title: string }) {
  return (
    <div className="flex items-center gap-2">
      <Icon className="size-4 text-muted-foreground" />
      <h5 className="text-sm font-semibold text-foreground">{title}</h5>
    </div>
  );
}

function selectionsForDataset(
  selections: DataSourceSelectionRead[],
  dataset: DataDatasetCatalogItemRead,
) {
  return selections
    .filter(
      (selection) =>
        selection.dataset === dataset.code &&
        selection.market === dataset.market &&
        selection.is_enabled,
    )
    .sort((left, right) => left.priority - right.priority);
}

function providerNameByCode(providerCode: string, catalog: DataProviderCatalogRead) {
  return catalog.providers.find((provider) => provider.code === providerCode)?.name ?? providerCode;
}

function formatFallbackProviders(providerCodes: string[], catalog: DataProviderCatalogRead) {
  if (providerCodes.length === 0) {
    return "暂无";
  }
  return providerCodes.map((providerCode) => providerNameByCode(providerCode, catalog)).join("、");
}

function sourceProviderStatusText(
  providerCode: string,
  providers: DataProviderWithHealthRead[],
) {
  const providerRecord = providers.find((provider) => provider.code === providerCode);
  return `当前主源状态：${providerHealthText(providerRecord)}`;
}

function HealthEvidence({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border border-border bg-muted/10 px-3 py-2">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-1 truncate text-sm font-medium text-foreground">{value}</p>
    </div>
  );
}

function ProviderHealthPill({
  providerRecord,
}: {
  providerRecord: DataProviderWithHealthRead | undefined;
}) {
  const tone = providerRecord
    ? toneForHealth(providerRecord.health?.status ?? (providerRecord.is_active ? "READY" : null))
    : "neutral";

  return <StatusPill tone={tone}>{providerHealthText(providerRecord)}</StatusPill>;
}

function providerHealthText(providerRecord: DataProviderWithHealthRead | undefined) {
  if (!providerRecord) {
    return "未注册";
  }
  if (!providerRecord.is_active) {
    return "已停用";
  }
  if (!providerRecord.health) {
    return "未测试";
  }
  return jobStatusText(providerRecord.health.status.toLowerCase());
}

function nextProviderActionText(
  provider: DataProviderCatalogItemRead,
  providerRecord: DataProviderWithHealthRead | undefined,
) {
  if (!providerRecord) {
    return provider.auth_type === "none"
      ? "先测试连接，系统会自动注册公开数据源。"
      : "先保存配置，再测试连接。";
  }
  if (!providerRecord.is_active) {
    return "该数据源已停用，请保存配置重新启用后再测试连接。";
  }
  if (!providerRecord.health) {
    return "配置已保存，请执行测试连接。";
  }
  const status = providerRecord.health.status.toUpperCase();
  if (["FAILED", "ERROR", "DOWN"].includes(status)) {
    return "查看失败原因，修正配置后重新测试。";
  }
  if (["STALE", "DEGRADED", "WARNING"].includes(status)) {
    return "数据源需要关注，建议重新测试或切换备用源。";
  }
  return "可作为数据项目主源或备用源。";
}

function healthStatusMessage(providerRecord: DataProviderWithHealthRead | undefined) {
  if (!providerRecord) {
    return "暂无探活记录";
  }
  return providerRecord.health?.failure_reason ?? providerRecord.health?.message ?? "暂无说明";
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

function buildSummaryItems(
  providerItems: DataProviderCatalogItemRead[],
  providers: DataProviderWithHealthRead[],
): SummaryItem[] {
  const availableCount = providers.filter((provider) => provider.health?.status === "OK").length;
  const treatmentCount = providerItems.filter((provider) => providerNeedsTreatment(provider, providers)).length;
  const latestCheckedAt = providers
    .map((provider) => provider.health?.checked_at ?? null)
    .filter((value): value is string => Boolean(value))
    .sort()
    .at(-1);

  return [
    {
      icon: ShieldCheck,
      label: "治理状态",
      value: governanceStatusText(providerItems, providers),
      tone: governanceStatusTone(providerItems, providers),
    },
    {
      icon: CheckCircle2,
      label: "可用数据源",
      value: `${availableCount}/${providerItems.length}`,
      tone: availableCount > 0 ? "ok" : "degraded",
    },
    {
      icon: Activity,
      label: "需处理项",
      value: `${treatmentCount}`,
      tone: treatmentCount > 0 ? "degraded" : "ok",
    },
    {
      icon: Database,
      label: "最近探活",
      value: formatDateTime(latestCheckedAt ?? null),
      tone: "neutral",
    },
  ];
}

function providerNeedsTreatment(
  provider: DataProviderCatalogItemRead,
  providers: DataProviderWithHealthRead[],
) {
  const record = providers.find((item) => item.code === provider.code);
  return !record || !record.is_active || record.health?.status !== "OK";
}

function governanceStatusText(
  providerItems: DataProviderCatalogItemRead[],
  providers: DataProviderWithHealthRead[],
) {
  const treatmentCount = providerItems.filter((provider) => providerNeedsTreatment(provider, providers)).length;
  if (providerItems.length === 0) {
    return "暂无数据源";
  }
  if (treatmentCount === 0) {
    return "全部就绪";
  }
  return `需处理 ${treatmentCount} 项`;
}

function governanceStatusTone(
  providerItems: DataProviderCatalogItemRead[],
  providers: DataProviderWithHealthRead[],
): StatusTone {
  const treatmentCount = providerItems.filter((provider) => providerNeedsTreatment(provider, providers)).length;
  if (providerItems.length === 0) {
    return "neutral";
  }
  return treatmentCount > 0 ? "degraded" : "ok";
}

function isPublicProvider(provider: DataProviderCatalogItemRead) {
  return provider.auth_type === "none";
}

function formatProviderCount(count: number) {
  return `${count} 个候选数据源`;
}

function formatGroupProviderCount(count: number) {
  return `${count} 个数据源`;
}

function providerTypeText(providerType: string) {
  const labels: Record<string, string> = {
    announcement: "公告资讯",
    global: "全球补充",
    market_data: "行情数据",
    primary: "主要来源",
    public: "公开来源",
  };

  return labels[providerType] ?? "自定义类型";
}

function authTypeText(authType: string) {
  const labels: Record<string, string> = {
    api_key: "API Key",
    custom: "自定义认证",
    none: "无需认证",
    token: "Token",
  };

  return labels[authType] ?? "自定义认证";
}

function datasetLabel(dataset: string) {
  const labels: Record<string, string> = {
    cn_a_adj_factors: "A 股复权因子",
    cn_a_daily_bars: "A 股日 K",
    cn_a_finance_basic: "A 股基础财务",
    cn_a_instruments: "A 股证券信息",
    cn_a_trade_calendar: "A 股交易日历",
  };

  return labels[dataset] ?? dataset;
}
