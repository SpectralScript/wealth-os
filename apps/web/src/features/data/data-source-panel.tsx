import { FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { StatusPill } from "@/components/ui/status-pill";
import type {
  DataProviderCatalogItemRead,
  DataProviderCatalogRead,
  DataProviderWithHealthRead,
} from "@/types/datahub";

import {
  formatDateTime,
  jobStatusText,
  toneForHealth,
  valueToInput,
  type ProviderConfigForm,
} from "./data-format";
import { DataSection } from "./data-workspace-frame";

type DataSourcePanelProps = {
  catalog: DataProviderCatalogRead | null;
  providers: DataProviderWithHealthRead[];
  selectedProviderCode: string;
  providerConfigForm: ProviderConfigForm;
  isSavingProvider: boolean;
  testingProviderCode: string | null;
  onProviderChange: (code: string | null) => void;
  onProviderConfigChange: (key: string, value: string) => void;
  onSaveProvider: (event: FormEvent<HTMLFormElement>) => void;
  onTestProvider: (code: string) => void;
};

export function DataSourcePanel({
  catalog,
  providers,
  selectedProviderCode,
  providerConfigForm,
  isSavingProvider,
  testingProviderCode,
  onProviderChange,
  onProviderConfigChange,
  onSaveProvider,
  onTestProvider,
}: DataSourcePanelProps) {
  if (!catalog) {
    return null;
  }

  const providerItems = buildProviderList(catalog, providers);
  const selectedProvider = providerItems.find((provider) => provider.code === selectedProviderCode);

  return (
    <DataSection
      description="查看候选数据源的连接状态、最近健康检查和配置入口。数据项目使用哪个数据源，请在数据项目页选择。"
      title="数据源目录"
    >
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {providerItems.map((provider) => (
          <DataSourceCard
            key={provider.code}
            onSelect={() => onProviderChange(provider.code)}
            provider={provider}
            providerRecord={providers.find((item) => item.code === provider.code)}
          />
        ))}
      </div>
      {selectedProvider ? (
        <ProviderConfigDialog
          isSavingProvider={isSavingProvider}
          isTestingProvider={testingProviderCode === selectedProvider.code}
          onClose={() => onProviderChange(null)}
          onProviderConfigChange={onProviderConfigChange}
          onSaveProvider={onSaveProvider}
          onTestProvider={() => onTestProvider(selectedProvider.code)}
          provider={selectedProvider}
          providerConfigForm={providerConfigForm}
        />
      ) : null}
    </DataSection>
  );
}

function DataSourceCard({
  provider,
  providerRecord,
  onSelect,
}: {
  provider: DataProviderCatalogItemRead;
  providerRecord: DataProviderWithHealthRead | undefined;
  onSelect: () => void;
}) {
  const health = providerRecord?.health;

  return (
    <Card className="bg-surface shadow-none">
      <CardContent className="p-3">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-sm font-semibold text-foreground">{provider.name}</p>
          </div>
          <ProviderHealthPill providerRecord={providerRecord} />
        </div>
        <p className="mt-3 text-xs leading-5 text-muted-foreground">{provider.description}</p>
        <div className="mt-3 grid gap-1 text-xs leading-5 text-muted-foreground">
          <p>健康状态：{providerHealthText(providerRecord)}</p>
          <p>检查时间：{formatDateTime(health?.checked_at ?? null)}</p>
          <p>最近成功：{formatDateTime(health?.last_success_at ?? null)}</p>
          <p>延迟：{health?.latency_ms == null ? "暂无记录" : `${health.latency_ms} ms`}</p>
          {health?.failure_reason ? <p>{health.failure_reason}</p> : null}
          {health?.message ? <p>{health.message}</p> : null}
        </div>
        <Button
          aria-label={`配置 ${provider.name}`}
          className="mt-3"
          onClick={onSelect}
          type="button"
          variant="outline"
        >
          配置
        </Button>
      </CardContent>
    </Card>
  );
}

function ProviderConfigDialog({
  provider,
  providerConfigForm,
  isSavingProvider,
  isTestingProvider,
  onClose,
  onProviderConfigChange,
  onSaveProvider,
  onTestProvider,
}: {
  provider: DataProviderCatalogItemRead;
  providerConfigForm: ProviderConfigForm;
  isSavingProvider: boolean;
  isTestingProvider: boolean;
  onClose: () => void;
  onProviderConfigChange: (key: string, value: string) => void;
  onSaveProvider: (event: FormEvent<HTMLFormElement>) => void;
  onTestProvider: () => void;
}) {
  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[85vh] overflow-y-auto sm:max-w-xl">
        <form
          aria-label={`${provider.name} 配置`}
          className="flex flex-col gap-4"
          onSubmit={(event) => void onSaveProvider(event)}
        >
          <DialogHeader>
            <DialogTitle>{provider.name} 配置</DialogTitle>
            <DialogDescription>
              保存配置会自动执行一次连接测试，也可以先手动测试当前配置。
            </DialogDescription>
          </DialogHeader>

          {provider.config_schema.length > 0 ? (
            <FieldGroup className="gap-3">
              {provider.config_schema.map((field) => {
                const inputId = `provider-${provider.code}-${field.key}`;

                return (
                  <Field key={field.key}>
                    <FieldLabel htmlFor={inputId}>
                      {provider.name} {field.label}
                    </FieldLabel>
                    <Input
                      id={inputId}
                      onChange={(event) => onProviderConfigChange(field.key, event.target.value)}
                      placeholder={valueToInput(field.default)}
                      type={field.secret || field.field_type === "password" ? "password" : "text"}
                      value={providerConfigForm[field.key] ?? ""}
                    />
                  </Field>
                );
              })}
            </FieldGroup>
          ) : (
            <EmptyState title="无需配置">
              该数据源暂无必填配置，保存后将按默认连接参数启用。
            </EmptyState>
          )}

          {provider.notes ? (
            <p className="text-xs leading-5 text-muted-foreground">{provider.notes}</p>
          ) : null}
          <DialogFooter className="flex-wrap gap-2 sm:justify-start">
            <Button disabled={isSavingProvider} type="submit">
              {isSavingProvider ? "保存中..." : "保存连接配置"}
            </Button>
            <Button
              disabled={isTestingProvider}
              onClick={onTestProvider}
              type="button"
              variant="outline"
            >
              {isTestingProvider ? "测试中..." : "测试连接"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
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

function buildProviderList(
  catalog: DataProviderCatalogRead,
  providers: DataProviderWithHealthRead[],
): DataProviderCatalogItemRead[] {
  const catalogCodes = new Set(catalog.providers.map((provider) => provider.code));
  const registeredOnlyProviders = providers
    .filter((provider) => !catalogCodes.has(provider.code))
    .map((provider) => ({
      code: provider.code,
      name: provider.name,
      provider_type: provider.provider_type,
      region: "自定义",
      homepage: null,
      auth_type: "custom",
      description: "已注册的数据源，暂未纳入候选数据源目录。",
      supported_datasets: [],
      config_schema: [],
      notes: null,
    }));

  return [...catalog.providers, ...registeredOnlyProviders];
}
