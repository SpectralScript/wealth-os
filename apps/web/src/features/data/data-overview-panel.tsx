import { useState } from "react";
import { ChevronDown, ChevronRight } from "lucide-react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Field, FieldDescription, FieldLabel } from "@/components/ui/field";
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
  DataOverviewRead,
} from "@/types/datahub";

import { DataSection } from "./data-workspace-frame";

type DataOverviewPanelProps = {
  overview: DataOverviewRead | null;
  savingSourceDimensionCode?: string | null;
  onSourceChange?: (dimensionCode: string, providerCode: string) => void;
};

export function DataOverviewPanel({
  overview,
  savingSourceDimensionCode = null,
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
          <Metric label="数据项目" value={overview.summary.data_dimension_count} />
          <Metric label="数据源" value={overview.summary.data_source_count} />
          <Metric label="质量问题" value={overview.summary.open_quality_issue_count} />
          <Metric label="运行中任务" value={overview.summary.running_job_count} />
        </div>
      </DataSection>

      <DataSection title="数据项目目录">
        <div className="flex flex-wrap gap-2 text-sm text-muted-foreground">
          <span>{overview.summary.data_dimension_count} 个数据项目</span>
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
