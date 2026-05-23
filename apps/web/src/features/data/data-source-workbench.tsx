import { FormEvent } from "react";
import { Activity, Database, KeyRound, PlayCircle, Settings2, ShieldCheck } from "lucide-react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Separator } from "@/components/ui/separator";
import type {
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
import {
  DataSourceEvidenceItem,
  DataSourceSectionTitle,
} from "./data-source-section";
import {
  authTypeText,
  DataSourceProviderHealthPill,
  failureKindText,
  healthDetailText,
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
  const health = providerRecord?.health;
  const configFields = configurableProviderFields(provider);

  return (
    <section
      aria-labelledby="current-data-source-workbench-heading"
      className="flex flex-col gap-3 rounded-md border border-border bg-background p-4"
    >
      <div className="flex flex-col gap-1">
        <h4 className="text-sm font-semibold text-foreground" id="current-data-source-workbench-heading">
          当前数据源操作台
        </h4>
        <p className="text-xs leading-5 text-muted-foreground">
          高频操作只保留配置保存、连接测试和探活证据。
        </p>
      </div>

      <form
        aria-label={`${provider.name} 配置`}
        className="flex flex-col gap-5"
        noValidate
        onSubmit={(event) => void onSaveProvider(event)}
      >
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h4 className="text-lg font-semibold text-foreground">{provider.name} 数据源档案</h4>
              <DataSourceProviderHealthPill providerRecord={providerRecord} />
            </div>
            <p className="mt-2 text-sm leading-6 text-muted-foreground">{provider.description}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Badge variant="outline">{providerTypeText(provider.provider_type)}</Badge>
              <Badge variant="secondary">{authTypeText(provider.auth_type)}</Badge>
              <Badge variant="secondary">{provider.supported_datasets.length} 个数据项</Badge>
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
              <DataSourceSectionTitle icon={KeyRound} title="连接配置" />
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
          </section>

          <section className="flex flex-col gap-3" aria-label="数据项覆盖">
            <DataSourceSectionTitle icon={Database} title="支持的数据项" />
            <div className="flex flex-wrap gap-2">
              {provider.supported_datasets.map((dataset) => (
                <Badge key={dataset} variant="outline">
                  {datasetLabel(dataset)}
                </Badge>
              ))}
            </div>
          </section>

          <section className="flex flex-col gap-3" aria-label="探活证据">
            <DataSourceSectionTitle icon={Activity} title="探活证据" />
            <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
              <DataSourceEvidenceItem label="注册状态" value={providerRecord ? "已注册" : "未注册"} />
              <DataSourceEvidenceItem label="健康状态" value={providerHealthText(providerRecord)} />
              <DataSourceEvidenceItem label="检查时间" value={formatDateTime(health?.checked_at ?? null)} />
              <DataSourceEvidenceItem label="最近成功" value={formatDateTime(health?.last_success_at ?? null)} />
              <DataSourceEvidenceItem label="最近失败" value={formatDateTime(health?.last_failure_at ?? null)} />
              <DataSourceEvidenceItem label="延迟" value={health?.latency_ms == null ? "暂无记录" : `${health.latency_ms} ms`} />
              <DataSourceEvidenceItem label="探活 API" value={healthDetailText(health?.details, "probe_api")} />
              <DataSourceEvidenceItem label="探活标的" value={healthDetailText(health?.details, "probe_symbol")} />
              <DataSourceEvidenceItem label="样本数量" value={healthDetailText(health?.details, "sample_count")} />
              <DataSourceEvidenceItem label="失败类型" value={failureKindText(health?.details)} />
              <DataSourceEvidenceItem label="状态说明" value={healthStatusMessage(providerRecord)} />
              <DataSourceEvidenceItem label="处置建议" value={healthDetailText(health?.details, "suggested_action")} />
            </div>
          </section>
        </div>
      </form>
    </section>
  );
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
