import { FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { StatusPill } from "@/components/ui/status-pill";
import type {
  DataProviderCatalogRead,
  DataProviderWithHealthRead,
  DataSourceSelectionRead,
} from "@/types/datahub";

import { valueToInput, type ProviderConfigForm } from "./data-format";
import { DataSection } from "./data-workspace-frame";

type DataSourcePanelProps = {
  catalog: DataProviderCatalogRead | null;
  providers: DataProviderWithHealthRead[];
  selections: DataSourceSelectionRead[];
  selectedProviderCode: string;
  selectedDatasetCode: string;
  providerConfigForm: ProviderConfigForm;
  selectedProviderCodes: string[];
  isSavingProvider: boolean;
  isSavingSelection: boolean;
  onProviderChange: (code: string) => void;
  onDatasetChange: (code: string) => void;
  onProviderConfigChange: (key: string, value: string) => void;
  onToggleSelection: (code: string, checked: boolean) => void;
  onSaveProvider: (event: FormEvent<HTMLFormElement>) => void;
  onSaveSelection: (event: FormEvent<HTMLFormElement>) => void;
};

export function DataSourcePanel({
  catalog,
  providers,
  selections,
  selectedProviderCode,
  selectedDatasetCode,
  providerConfigForm,
  selectedProviderCodes,
  isSavingProvider,
  isSavingSelection,
  onProviderChange,
  onDatasetChange,
  onProviderConfigChange,
  onToggleSelection,
  onSaveProvider,
  onSaveSelection,
}: DataSourcePanelProps) {
  if (!catalog) {
    return null;
  }

  const selectedProvider =
    catalog.providers.find((provider) => provider.code === selectedProviderCode) ??
    catalog.providers[0];
  const selectedDataset =
    catalog.datasets.find((dataset) => dataset.code === selectedDatasetCode) ??
    catalog.datasets[0];
  const selectedProviderRecord = providers.find((provider) => provider.code === selectedProvider.code);
  const availableProviders = catalog.providers.filter((provider) =>
    provider.supported_datasets.includes(selectedDataset.code),
  );
  const currentSelections = selections
    .filter(
      (selection) =>
        selection.dataset === selectedDataset.code &&
        (selectedDataset.market === null || selection.market === selectedDataset.market) &&
        selection.is_enabled,
    )
    .sort((left, right) => left.priority - right.priority);
  const currentSourceText =
    currentSelections.length > 0
      ? currentSelections.map((selection) => selection.provider_name).join("、")
      : "尚未选择";

  return (
    <>
      <DataSection
        description="查看可接入数据源的授权方式、覆盖范围和用途。"
        title="数据源目录"
      >
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {catalog.providers.map((provider) => (
            <article className="rounded-md border border-border bg-surface p-3" key={provider.code}>
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-sm font-semibold text-foreground">{provider.name}</p>
                  <p className="mt-1 text-xs text-muted-foreground">
                    {provider.region} · {provider.auth_type}
                  </p>
                </div>
                <StatusPill tone={provider.auth_type === "none" ? "neutral" : "degraded"}>
                  {provider.auth_type === "none" ? "公开数据源" : "需要凭证"}
                </StatusPill>
              </div>
              <p className="mt-3 text-xs leading-5 text-muted-foreground">{provider.description}</p>
            </article>
          ))}
        </div>
      </DataSection>

      <DataSection
        description="维护数据源连接配置，并按数据集定义主数据源、备用数据源和校验来源。"
        title="来源策略"
      >
        <div className="grid gap-4 lg:grid-cols-[1fr_1fr]">
          <form className="flex flex-col gap-3 rounded-md border border-border bg-muted/20 p-4" onSubmit={(event) => void onSaveProvider(event)}>
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="flex flex-col gap-2">
                <Label>数据源</Label>
                <Select onValueChange={onProviderChange} value={selectedProvider.code}>
                  <SelectTrigger aria-label="选择数据源">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {catalog.providers.map((provider) => (
                      <SelectItem key={provider.code} value={provider.code}>
                        {provider.name}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>
              <div className="rounded-md border border-border bg-muted/30 p-3 text-xs leading-5 text-muted-foreground">
                <p>启用状态：{selectedProviderRecord?.is_active ? "已启用" : "未注册或停用"}</p>
                <p>类型：{selectedProvider.provider_type}</p>
              </div>
            </div>
            <div className="grid gap-3 sm:grid-cols-2">
              {selectedProvider.config_schema.map((field) => (
                <Label className="flex flex-col gap-2" key={field.key}>
                  {selectedProvider.name} {field.label}
                  <Input
                    onChange={(event) => onProviderConfigChange(field.key, event.target.value)}
                    placeholder={valueToInput(field.default)}
                    value={providerConfigForm[field.key] ?? ""}
                  />
                </Label>
              ))}
            </div>
            {selectedProvider.notes ? (
              <p className="text-xs leading-5 text-muted-foreground">{selectedProvider.notes}</p>
            ) : null}
            <Button className="self-start" disabled={isSavingProvider} type="submit">
              {isSavingProvider ? "保存中..." : "保存连接配置"}
            </Button>
          </form>

          <form className="flex flex-col gap-3 rounded-md border border-border bg-muted/20 p-4" onSubmit={(event) => void onSaveSelection(event)}>
            <div className="flex flex-col gap-2">
              <Label>数据集</Label>
              <Select onValueChange={onDatasetChange} value={selectedDataset.code}>
                <SelectTrigger aria-label="数据集">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {catalog.datasets.map((dataset) => (
                    <SelectItem key={dataset.code} value={dataset.code}>
                      {dataset.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="rounded-md border border-border bg-muted/30 p-3 text-sm text-muted-foreground">
              当前数据源：{currentSourceText}
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
              {availableProviders.map((provider) => (
                <Label
                  className="flex items-center gap-2 rounded-md border border-border bg-surface px-3 py-2 text-sm font-medium text-foreground"
                  key={provider.code}
                >
                  <Checkbox
                    checked={selectedProviderCodes.includes(provider.code)}
                    id={`data-source-${provider.code}`}
                    onCheckedChange={(checked) => onToggleSelection(provider.code, checked === true)}
                  />
                  {provider.name}
                </Label>
              ))}
            </div>
            <p className="text-xs leading-5 text-muted-foreground">{selectedDataset.description}</p>
            <Button className="self-start" disabled={isSavingSelection || selectedProviderCodes.length === 0} type="submit">
              {isSavingSelection ? "保存中..." : "保存来源策略"}
            </Button>
          </form>
        </div>
      </DataSection>
    </>
  );
}
