import { type FormEvent, type ReactNode } from "react";
import Link from "next/link";
import {
  Activity,
  Braces,
  ChevronDown,
  KeyRound,
  PlayCircle,
  Settings2,
  type LucideIcon,
} from "lucide-react";

import { EvidenceList, type EvidenceListItem } from "@/components/layout/evidence-list";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyActionGroup, EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import type {
  DataProviderCatalogItemRead,
  DataProviderRawApiRead,
  DataProviderWithHealthRead,
} from "@/types/datahub";

import {
  configurableProviderFields,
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
  providerHealthText,
  providerTypeText,
} from "./data-source-provider-status";
import { EtfHoldingsImportWorkbench } from "./etf-holdings-import-workbench";
import { GicsImportWorkbench } from "./gics-import-workbench";

type DataSourceWorkbenchProps = {
  accessToken: string | null;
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
  accessToken,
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
  const rawApis = availableRawApis(provider.raw_apis ?? []);

  return (
    <section
      aria-labelledby="current-data-source-workbench-heading"
      className="flex min-w-0 flex-col gap-4"
    >
      <div className="flex flex-col gap-3 border-b border-border pb-3 sm:flex-row sm:items-end sm:justify-between">
        <div className="min-w-0">
          <h4 className="text-sm font-semibold text-foreground" id="current-data-source-workbench-heading">
            数据源档案
          </h4>
          <p className="mt-1 text-xs leading-5 text-muted-foreground">
            围绕当前数据源维护配置、验证连接并查看接口证据。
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
          <EvidenceList
            className="border-x-0 border-b-0 bg-transparent p-4"
            emptyTitle="暂无供应商档案"
            gridClassName="md:grid-cols-3"
            items={providerProfileEvidenceItems(provider, rawApis)}
          />
        </div>

        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(320px,0.72fr)]">
          <WorkbenchSection
            action={
              <Button className="self-start sm:self-auto" disabled={isSavingProvider} type="submit">
                <Settings2 data-icon="inline-start" />
                {isSavingProvider ? "保存中..." : "保存配置"}
              </Button>
            }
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

          <WorkbenchSection icon={Activity} title="探活证据">
            <ProviderHealthEvidence providerRecord={providerRecord} />
          </WorkbenchSection>
        </div>

        <ProviderRawApiSection rawApis={rawApis} />
      </form>
      {provider.code === "sp_global_gics" ? (
        <GicsImportWorkbench accessToken={accessToken} providerRecord={providerRecord} />
      ) : null}
      {provider.code === "official_etf_disclosure" ? (
        <EtfHoldingsImportWorkbench accessToken={accessToken} providerRecord={providerRecord} />
      ) : null}
    </section>
  );
}

function providerProfileEvidenceItems(
  provider: DataProviderCatalogItemRead,
  rawApis: ProviderRawApi[],
): EvidenceListItem[] {
  return [
    { label: "数据项覆盖", value: `${provider.supported_datasets.length} 个` },
    { label: "原始接口", value: `${rawApis.length} 个` },
    { label: "配置方式", value: authTypeText(provider.auth_type) },
  ];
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
  const statusMessage = healthStatusMessage(providerRecord);

  return (
    <div className="overflow-hidden rounded-md border border-border bg-muted/10">
      <div className="border-b border-border bg-background px-3 py-3">
        <p className="text-xs text-muted-foreground">健康状态</p>
        <p className="mt-1 text-base font-semibold text-foreground">
          {providerHealthText(providerRecord)}
        </p>
      </div>
      <EvidenceList
        className="border-0 bg-transparent p-3"
        emptyTitle="暂无健康证据"
        gridClassName="sm:grid-cols-2 xl:grid-cols-3"
        items={providerHealthEvidenceItems(providerRecord)}
      />
      <div className="border-t border-border px-3 py-3">
        <p className="text-xs text-muted-foreground">状态说明</p>
        <p className="mt-1 text-sm font-medium leading-6 text-foreground">{statusMessage}</p>
      </div>
    </div>
  );
}

function providerHealthEvidenceItems(
  providerRecord: DataProviderWithHealthRead | undefined,
): EvidenceListItem[] {
  const health = providerRecord?.health;
  const latency = health?.latency_ms == null ? "暂无记录" : `${health.latency_ms} ms`;

  return [
    { label: "检查时间", value: formatDateTime(health?.checked_at ?? null) },
    { label: "最近成功", value: formatDateTime(health?.last_success_at ?? null) },
    { label: "最近失败", value: formatDateTime(health?.last_failure_at ?? null) },
    { label: "延迟", value: latency },
    { label: "失败类型", value: failureKindText(health?.details) },
  ];
}

type ProviderRawApi = {
  apiName: string;
  name: string;
  categories: string[];
  executionModes: string[];
  fields: string[];
  markets: string[];
  params: string[];
  permissionLevels: string[];
  statuses: string[];
  updateFrequency: string;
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
      className={`flex min-w-0 flex-col gap-3 rounded-md border border-border bg-card p-4 ${className ?? ""}`}
      aria-label="原始数据接口"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <DataSourceSectionTitle icon={Braces} title="可用原始数据接口" />
          <p className="mt-2 text-xs leading-5 text-muted-foreground">
            仅展示当前已接入或可原始抓取的上游接口；展开接口查看类别、权限、频率和原始参数。
          </p>
        </div>
        <Badge className="self-start" variant="secondary">
          {rawApis.length} 个接口
        </Badge>
      </div>
      {rawApis.length > 0 ? (
        <ul className="max-h-[520px] divide-y divide-border overflow-x-hidden overflow-y-auto rounded-md border border-border bg-background">
          {rawApis.map((rawApi) => (
            <li className="min-w-0" key={rawApi.apiName}>
              <details className="group min-w-0">
                <summary className="grid min-w-0 cursor-pointer list-none gap-3 overflow-hidden px-3 py-3 transition-colors hover:bg-muted/40 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,0.9fr)_minmax(0,auto)_auto] lg:items-center">
                  <div className="min-w-0">
                    <span className="block break-words font-mono text-sm font-semibold leading-6 text-foreground">
                      {rawApi.apiName}
                    </span>
                    <span className="mt-0.5 block break-words text-xs text-muted-foreground">
                      {rawApi.name}
                    </span>
                  </div>
                  <div className="min-w-0 break-words text-sm leading-6 text-muted-foreground">
                    {rawApi.categories.join("、")} · {rawApi.updateFrequency}
                  </div>
                  <div className="flex min-w-0 flex-wrap gap-2">
                    {rawApi.statuses.map((status) => (
                      <Badge key={status} variant="secondary">
                        {rawApiStatusText(status)}
                      </Badge>
                    ))}
                    <Badge variant="outline">
                      {rawApi.markets.length > 0 ? rawApi.markets.join("、") : "通用市场"}
                    </Badge>
                  </div>
                  <ChevronDown className="size-4 justify-self-start text-muted-foreground transition-transform group-open:rotate-180 lg:justify-self-end" />
                </summary>
                <div className="border-t border-border bg-muted/10 px-3 py-3">
                  <EvidenceList
                    className="border-0 bg-transparent p-0"
                    emptyTitle="暂无接口参数"
                    gridClassName="md:grid-cols-4"
                    items={rawApiEvidenceItems(rawApi)}
                  />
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
        <EmptyState title="暂无可用原始接口"
          action={
            <EmptyActionGroup label="原始接口恢复路径">
              <Button asChild size="sm">
                <Link href="/data/items">配置同步数据</Link>
              </Button>
              <Button asChild size="sm" variant="outline">
                <Link href="/data/runs">查看同步任务</Link>
              </Button>
            </EmptyActionGroup>
          }
        >
          当前数据源还没有已接入或可原始抓取的上游接口。
        </EmptyState>
      )}
    </section>
  );
}

function rawApiEvidenceItems(rawApi: ProviderRawApi): EvidenceListItem[] {
  return [
    { label: "接入状态", value: rawApi.statuses.map(rawApiStatusText).join("、") },
    {
      label: "市场",
      value: rawApi.markets.length > 0 ? rawApi.markets.join("、") : "通用市场",
    },
    { label: "类别", value: rawApi.categories.join("、") },
    { label: "权限", value: rawApi.permissionLevels.join("、") },
    { label: "执行方式", value: rawApi.executionModes.map(rawApiExecutionModeText).join("、") },
    { label: "更新频率", value: rawApi.updateFrequency },
    { label: "输入参数", value: rawApi.params.length > 0 ? rawApi.params.join("、") : "无" },
    {
      label: "输出字段",
      value: rawApi.fields.length > 0 ? rawApi.fields.join("、") : "按上游返回",
    },
  ];
}

function availableRawApis(rawApis: DataProviderRawApiRead[]): ProviderRawApi[] {
  const apiMap = new Map<string, ProviderRawApi>();
  for (const rawApi of rawApis) {
    if (!rawApi.provider_api || !isRawApiCurrentlyUsable(rawApi.status)) {
      continue;
    }
    const api =
      apiMap.get(rawApi.provider_api) ??
      {
        apiName: rawApi.provider_api,
        name: rawApi.name,
        categories: [],
        executionModes: [],
        fields: [],
        markets: [],
        params: [],
        permissionLevels: [],
        statuses: [],
        updateFrequency: rawApi.update_frequency,
        notes: [],
      };
    addUnique(api.categories, rawApi.category);
    addUnique(api.executionModes, rawApi.execution_mode);
    for (const field of rawApi.fields) {
      addUnique(api.fields, field);
    }
    if (rawApi.market) {
      addUnique(api.markets, rawApi.market);
    }
    for (const param of rawApi.params) {
      addUnique(api.params, param);
    }
    addUnique(api.permissionLevels, rawApiPermissionText(rawApi.permission_level));
    addUnique(api.statuses, rawApi.status);
    if (rawApi.notes) {
      addUnique(api.notes, rawApi.notes);
    }
    apiMap.set(rawApi.provider_api, api);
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
    raw_fetch: "原始抓取",
    manual: "手动接入",
  };
  return labels[mode] ?? mode;
}

function rawApiPermissionText(permissionLevel: string) {
  const labels: Record<string, string> = {
    public: "公开",
    points: "积分/Token",
    separate_permission: "独立权限",
    unknown: "未知",
  };
  return labels[permissionLevel] ?? permissionLevel;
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
