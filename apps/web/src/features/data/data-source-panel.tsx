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
  DataDimensionCategoryRead,
  DataProviderCatalogRead,
  DataProviderWithHealthRead,
} from "@/types/datahub";

import { valueToInput, type ProviderConfigForm } from "./data-format";
import { DataSection } from "./data-workspace-frame";

type DataSourcePanelProps = {
  catalog: DataProviderCatalogRead | null;
  dimensions: DataDimensionCategoryRead[];
  providers: DataProviderWithHealthRead[];
  selectedProviderCode: string;
  selectedDimensionCode: string;
  providerConfigForm: ProviderConfigForm;
  selectedProviderCodes: string[];
  isSavingProvider: boolean;
  isSavingSelection: boolean;
  onProviderChange: (code: string) => void;
  onDimensionChange: (code: string) => void;
  onProviderConfigChange: (key: string, value: string) => void;
  onToggleSelection: (code: string, checked: boolean) => void;
  onSaveProvider: (event: FormEvent<HTMLFormElement>) => void;
  onSaveSelection: (event: FormEvent<HTMLFormElement>) => void;
};

export function DataSourcePanel({
  catalog,
  dimensions,
  providers,
  selectedProviderCode,
  selectedDimensionCode,
  providerConfigForm,
  selectedProviderCodes,
  isSavingProvider,
  isSavingSelection,
  onProviderChange,
  onDimensionChange,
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
  const dimensionOptions = dimensions.flatMap((category) =>
    category.items.map((item) => ({ category, item })),
  );
  const selectedDimension =
    dimensionOptions.find(({ item }) => item.code === selectedDimensionCode) ??
    dimensionOptions[0];
  const selectedProviderRecord = providers.find((provider) => provider.code === selectedProvider.code);
  const availableProviders =
    selectedDimension?.item.sources.map((source) => ({
      ...source,
      catalogProvider: catalog.providers.find((provider) => provider.code === source.code),
    })) ?? [];
  const currentSelections = selectedDimension?.item.sources.filter((source) => source.configured) ?? [];
  const currentSourceText =
    currentSelections.length > 0
      ? currentSelections.map((selection) => selection.name).join("、")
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
        description="维护数据源连接配置，并按二级数据维度定义主数据源、备用数据源和校验来源。"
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
              <Label>数据维度</Label>
              <Select onValueChange={onDimensionChange} value={selectedDimension?.item.code}>
                <SelectTrigger aria-label="数据维度">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {dimensionOptions.map(({ category, item }) => (
                    <SelectItem key={item.code} value={item.code}>
                      {category.name} / {item.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="rounded-md border border-border bg-muted/30 p-3 text-sm text-muted-foreground">
              当前数据源：{currentSourceText}
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
              {availableProviders.map((source) => (
                <Label
                  className="flex items-center gap-2 rounded-md border border-border bg-surface px-3 py-2 text-sm font-medium text-foreground"
                  key={source.code}
                >
                  <Checkbox
                    checked={selectedProviderCodes.includes(source.code)}
                    id={`data-source-${source.code}`}
                    onCheckedChange={(checked) => onToggleSelection(source.code, checked === true)}
                  />
                  {source.catalogProvider?.name ?? source.name}
                </Label>
              ))}
            </div>
            <p className="text-xs leading-5 text-muted-foreground">
              {selectedDimension?.item.description}
            </p>
            <Button className="self-start" disabled={isSavingSelection || selectedProviderCodes.length === 0} type="submit">
              {isSavingSelection ? "保存中..." : "保存来源策略"}
            </Button>
          </form>
        </div>
      </DataSection>
    </>
  );
}
