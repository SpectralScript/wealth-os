import { type FormEvent, type ReactNode } from "react";
import {
  Activity,
  Braces,
  ChevronDown,
  Database,
  KeyRound,
  PlayCircle,
  Settings2,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import type {
  DataProviderCapabilityRead,
  DataProviderCatalogItemRead,
  DataProviderWithHealthRead,
} from "@/types/datahub";

import {
  configurableProviderFields,
  datasetLabel,
  formatDateTime,
  valueToInput,
  type ProviderConfigForm,
} from "./data-format";
import { DataSourceSectionTitle } from "./data-source-section";
import {
  authTypeText,
  DataSourceProviderHealthPill,
  failureKindText,
  healthStatusMessage,
  nextProviderActionText,
  providerHealthText,
  providerTypeText,
} from "./data-source-provider-status";

type DataSourceWorkbenchProps = {
  isSavingProvider: boolean;
  isTestingProvider: boolean;
  onProviderConfigChange: (key: string, value: string) => void;
  onSaveProvider: (event: FormEvent<HTMLFormElement>) => void;
  onTestProvider: () => void;
  provider: DataProviderCatalogItemRead;
  providerConfigErrors: Record<string, string>;
  providerConfigForm: ProviderConfigForm;
  providerRecord: DataProviderWithHealthRead | undefined;
};

export function DataSourceWorkbench({
  isSavingProvider,
  isTestingProvider,
  onProviderConfigChange,
  onSaveProvider,
  onTestProvider,
  provider,
  providerConfigErrors,
  providerConfigForm,
  providerRecord,
}: DataSourceWorkbenchProps) {
  const configFields = configurableProviderFields(provider);
  const rawApis = availableRawApis(provider.capabilities);

  return (
    <section
      aria-labelledby="current-data-source-workbench-heading"
      className="flex min-w-0 flex-col gap-4"
    >
      <div className="flex flex-col gap-3 border-b border-border pb-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0">
          <h4 className="text-sm font-semibold text-foreground" id="current-data-source-workbench-heading">
            当前数据源操作台
          </h4>
          <p className="mt-1 text-xs leading-5 text-muted-foreground">
            在同一视图完成连接测试、配置维护、接口查看和健康判断。
          </p>
        </div>
        <Button disabled={isTestingProvider} onClick={onTestProvider} type="button" variant="outline">
          <PlayCircle data-icon="inline-start" />
          {isTestingProvider ? "测试中..." : "测试连接"}
        </Button>
      </div>

      <form
        aria-label={`${provider.name} 配置`}
        className="flex flex-col gap-4"
        noValidate
        onSubmit={(event) => void onSaveProvider(event)}
      >
        <div className="overflow-hidden rounded-md border border-border bg-card">
          <div className="flex flex-col gap-4 p-4 lg:flex-row lg:items-start lg:justify-between">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h4 className="text-lg font-semibold leading-7 text-foreground">
                  {provider.name} 数据源档案
                </h4>
                <DataSourceProviderHealthPill providerRecord={providerRecord} />
              </div>
              <p className="mt-2 max-w-3xl text-sm leading-6 text-muted-foreground">
                {provider.description}
              </p>
            </div>
            <div className="flex shrink-0 flex-wrap gap-2">
              <Badge variant="outline">{providerTypeText(provider.provider_type)}</Badge>
              <Badge variant="secondary">{authTypeText(provider.auth_type)}</Badge>
            </div>
          </div>
          <dl className="grid border-t border-border md:grid-cols-3">
            <ProviderFact label="数据项覆盖" value={`${provider.supported_datasets.length} 个`} />
            <ProviderFact label="原始接口" value={`${rawApis.length} 个`} />
            <ProviderFact label="配置方式" value={authTypeText(provider.auth_type)} />
          </dl>
        </div>

        <Alert className="border-primary/20 bg-primary/5">
          <ShieldCheck className="text-primary" />
          <AlertDescription className="text-foreground">
            {nextProviderActionText(provider, providerRecord)}
          </AlertDescription>
        </Alert>

        <div className="grid gap-4 xl:grid-cols-[minmax(0,1.08fr)_minmax(300px,0.92fr)]">
          <WorkbenchSection
            action={
              <Button className="self-start sm:self-auto" disabled={isSavingProvider} type="submit">
                <Settings2 data-icon="inline-start" />
                {isSavingProvider ? "保存中..." : "保存配置"}
              </Button>
            }
            className="xl:col-start-1 xl:row-start-1"
            icon={KeyRound}
            title="连接配置"
          >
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
                        placeholder={
                          field.secret && providerRecord?.configured_secret_keys.includes(field.key)
                            ? `留空沿用已保存 ${field.label}`
                            : valueToInput(field.default)
                        }
                        required={field.required}
                        type={field.secret || field.field_type === "password" ? "password" : "text"}
                        value={providerConfigForm[field.key] ?? ""}
                      />
                      {providerSecretDescription(field, providerRecord) ? (
                        <FieldDescription>{providerSecretDescription(field, providerRecord)}</FieldDescription>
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
          </WorkbenchSection>

          <WorkbenchSection
            action={<Badge variant="secondary">{provider.supported_datasets.length} 个数据项</Badge>}
            className="xl:col-start-2 xl:row-start-1"
            icon={Database}
            title="支持的数据项"
          >
            <div className="flex flex-wrap gap-2">
              {provider.supported_datasets.map((dataset) => (
                <Badge key={dataset} variant="outline">
                  {datasetLabel(dataset)}
                </Badge>
              ))}
            </div>
          </WorkbenchSection>

          <ProviderRawApiSection className="xl:col-start-1 xl:row-start-2" rawApis={rawApis} />

          <WorkbenchSection className="xl:col-start-2 xl:row-start-2" icon={Activity} title="探活证据">
            <ProviderHealthEvidence providerRecord={providerRecord} />
          </WorkbenchSection>
        </div>
      </form>
    </section>
  );
}

function ProviderFact({ label, value }: { label: string; value: string }) {
  return (
    <div className="border-t border-border px-4 py-3 first:border-t-0 md:border-l md:border-t-0 md:first:border-l-0">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-1 text-sm font-semibold text-foreground">{value}</dd>
    </div>
  );
}

function WorkbenchSection({
  action,
  children,
  className,
  icon,
  title,
}: {
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  icon: LucideIcon;
  title: string;
}) {
  return (
    <section className={`flex min-w-0 flex-col gap-3 rounded-md border border-border bg-background p-4 ${className ?? ""}`}>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <DataSourceSectionTitle icon={icon} title={title} />
        {action ? <div className="shrink-0">{action}</div> : null}
      </div>
      {children}
    </section>
  );
}

function ProviderHealthEvidence({
  providerRecord,
}: {
  providerRecord: DataProviderWithHealthRead | undefined;
}) {
  const health = providerRecord?.health;
  const latency = health?.latency_ms == null ? "暂无记录" : `${health.latency_ms} ms`;
  const statusMessage = healthStatusMessage(providerRecord);

  return (
    <div className="overflow-hidden rounded-md border border-border bg-muted/10">
      <div className="border-b border-border bg-background px-3 py-3">
        <p className="text-xs text-muted-foreground">健康状态</p>
        <p className="mt-1 text-base font-semibold text-foreground">
          {providerHealthText(providerRecord)}
        </p>
      </div>
      <dl className="grid gap-0 sm:grid-cols-2 xl:grid-cols-3">
        <HealthEvidenceItem label="检查时间" value={formatDateTime(health?.checked_at ?? null)} />
        <HealthEvidenceItem label="最近成功" value={formatDateTime(health?.last_success_at ?? null)} />
        <HealthEvidenceItem label="最近失败" value={formatDateTime(health?.last_failure_at ?? null)} />
        <HealthEvidenceItem label="延迟" value={latency} />
        <HealthEvidenceItem label="失败类型" value={failureKindText(health?.details)} />
      </dl>
      <div className="border-t border-border px-3 py-3">
        <p className="text-xs text-muted-foreground">状态说明</p>
        <p className="mt-1 text-sm font-medium leading-6 text-foreground">{statusMessage}</p>
      </div>
    </div>
  );
}

function HealthEvidenceItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="border-t border-border px-3 py-2 first:border-t-0 sm:[&:nth-child(-n+2)]:border-t-0 xl:[&:nth-child(-n+3)]:border-t-0">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-1 break-words text-sm font-medium text-foreground">{value}</dd>
    </div>
  );
}

type ProviderRawApi = {
  apiName: string;
  categories: string[];
  datasets: string[];
  executionModes: string[];
  markets: string[];
  statuses: string[];
  notes: string[];
};

function ProviderRawApiSection({
  className,
  rawApis,
}: {
  className?: string;
  rawApis: ProviderRawApi[];
}) {
  return (
    <section
      className={`flex min-w-0 flex-col gap-3 rounded-md border border-border bg-background p-4 ${className ?? ""}`}
      aria-label="原始数据接口"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <DataSourceSectionTitle icon={Braces} title="可用原始数据接口" />
        <Badge className="self-start" variant="secondary">
          {rawApis.length} 个接口
        </Badge>
      </div>
      <div className="flex flex-col gap-1">
        <p className="text-xs leading-5 text-muted-foreground">
          仅展示当前已接入或可原始抓取的上游接口，展开单个接口查看覆盖范围和执行方式。
        </p>
      </div>
      {rawApis.length > 0 ? (
        <ul className="max-h-[360px] divide-y divide-border overflow-y-auto rounded-md border border-border bg-card">
          {rawApis.map((rawApi) => (
            <li key={rawApi.apiName}>
              <details className="group">
                <summary className="flex cursor-pointer list-none items-center gap-3 px-3 py-2.5 transition-colors hover:bg-muted/40">
                  <div className="grid min-w-0 flex-1 gap-1 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center">
                    <span className="break-all font-mono text-sm font-semibold text-foreground">
                      {rawApi.apiName}
                    </span>
                    <span className="truncate text-xs text-muted-foreground">
                      {rawApi.datasets.map(datasetLabel).join("、")}
                    </span>
                  </div>
                  <div className="hidden shrink-0 flex-wrap gap-2 md:flex">
                    {rawApi.statuses.map((status) => (
                      <Badge key={status} variant="secondary">
                        {rawApiStatusText(status)}
                      </Badge>
                    ))}
                    <Badge variant="outline">
                      {rawApi.markets.length > 0 ? rawApi.markets.join("、") : "通用市场"}
                    </Badge>
                  </div>
                  <ChevronDown className="size-4 shrink-0 text-muted-foreground transition-transform group-open:rotate-180" />
                </summary>
                <div className="border-t border-border bg-muted/10 px-3 py-3">
                  <dl className="grid gap-3 text-sm sm:grid-cols-2">
                    <RawApiDetailItem label="覆盖数据项" value={rawApi.datasets.map(datasetLabel).join("、")} />
                    <RawApiDetailItem
                      label="市场"
                      value={rawApi.markets.length > 0 ? rawApi.markets.join("、") : "通用市场"}
                    />
                    <RawApiDetailItem label="类别" value={rawApi.categories.join("、")} />
                    <RawApiDetailItem
                      label="执行方式"
                      value={rawApi.executionModes.map(rawApiExecutionModeText).join("、")}
                    />
                  </dl>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {rawApi.statuses.map((status) => (
                      <Badge key={status} variant="secondary">
                        {rawApiStatusText(status)}
                      </Badge>
                    ))}
                    {rawApi.executionModes.map((mode) => (
                      <Badge key={mode} variant="outline">
                        {rawApiExecutionModeText(mode)}
                      </Badge>
                    ))}
                  </div>
                  {rawApi.notes.length > 0 ? (
                    <p className="mt-3 text-xs leading-5 text-muted-foreground">
                      {rawApi.notes.join("；")}
                    </p>
                  ) : null}
                </div>
              </details>
            </li>
          ))}
        </ul>
      ) : (
        <EmptyState title="暂无可用原始接口">
          当前数据源还没有已接入或可原始抓取的上游接口。
        </EmptyState>
      )}
    </section>
  );
}

function RawApiDetailItem({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-1 break-words text-sm font-medium text-foreground">{value}</dd>
    </div>
  );
}

function availableRawApis(capabilities: DataProviderCapabilityRead[]): ProviderRawApi[] {
  const apiMap = new Map<string, ProviderRawApi>();
  for (const capability of capabilities) {
    if (!capability.provider_api || !isRawApiCurrentlyUsable(capability.status)) {
      continue;
    }
    const api =
      apiMap.get(capability.provider_api) ??
      {
        apiName: capability.provider_api,
        categories: [],
        datasets: [],
        executionModes: [],
        markets: [],
        statuses: [],
        notes: [],
      };
    addUnique(api.categories, capability.category);
    addUnique(api.datasets, capability.dataset);
    addUnique(api.executionModes, capability.execution_mode);
    if (capability.market) {
      addUnique(api.markets, capability.market);
    }
    addUnique(api.statuses, capability.status);
    if (capability.notes) {
      addUnique(api.notes, capability.notes);
    }
    apiMap.set(capability.provider_api, api);
  }
  return [...apiMap.values()].sort((left, right) => left.apiName.localeCompare(right.apiName));
}

function addUnique(values: string[], value: string) {
  if (!values.includes(value)) {
    values.push(value);
  }
}

function isRawApiCurrentlyUsable(status: string) {
  return ["available", "raw_only"].includes(status);
}

function rawApiStatusText(status: string) {
  const labels: Record<string, string> = {
    available: "可用",
    raw_only: "原始抓取",
  };
  return labels[status] ?? status;
}

function rawApiExecutionModeText(mode: string) {
  const labels: Record<string, string> = {
    execute_now: "立即执行",
    queued: "排队执行",
    manual: "手动接入",
  };
  return labels[mode] ?? mode;
}

function providerSecretDescription(
  field: DataProviderCatalogItemRead["config_schema"][number],
  providerRecord: DataProviderWithHealthRead | undefined,
) {
  if (field.secret && providerRecord?.configured_secret_keys.includes(field.key)) {
    return `已保存 ${field.label}，留空表示沿用。`;
  }
  return field.description;
}
