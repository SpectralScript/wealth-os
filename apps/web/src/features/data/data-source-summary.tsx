import { Activity, CheckCircle2, Clock3, PlayCircle, PlugZap, type LucideIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import type {
  DataProviderCatalogItemRead,
  DataProviderWithHealthRead,
} from "@/types/datahub";

import { formatDateTime } from "./data-format";

type DataSourceSummaryProps = {
  isTestingAllProviders: boolean;
  onTestAllProviders: () => void;
  providerItems: DataProviderCatalogItemRead[];
  providers: DataProviderWithHealthRead[];
};

type SummaryItem = {
  icon: LucideIcon;
  label: string;
  value: string;
  tone: StatusTone;
};

export function DataSourceSummary({
  isTestingAllProviders,
  onTestAllProviders,
  providerItems,
  providers,
}: DataSourceSummaryProps) {
  const summaryItems = buildSummaryItems(providerItems, providers);

  return (
    <section
      className="flex flex-col gap-3 rounded-md border border-border bg-background px-4 py-3"
      aria-labelledby="data-source-summary-heading"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex min-w-0 flex-col gap-1">
          <h4 className="text-sm font-semibold text-foreground" id="data-source-summary-heading">
            数据源指挥中心
          </h4>
          <p className="text-xs leading-5 text-muted-foreground">
            先判断整体健康，再选择数据源处理配置、探活和接口证据。
          </p>
        </div>
        <Button
          className="self-start sm:self-auto"
          disabled={isTestingAllProviders}
          onClick={onTestAllProviders}
          size="sm"
          type="button"
          variant="outline"
        >
          <PlayCircle data-icon="inline-start" />
          {isTestingAllProviders ? "检查中..." : "检查全部"}
        </Button>
      </div>
      <div className="grid min-w-0 gap-2 sm:grid-cols-2 xl:grid-cols-4">
        {summaryItems.map((item) => (
          <SummaryMetric item={item} key={item.label} />
        ))}
      </div>
    </section>
  );
}

function SummaryMetric({ item }: { item: SummaryItem }) {
  const Icon = item.icon;

  return (
    <div className="flex min-h-14 items-center gap-2 rounded-md border border-border bg-muted/20 px-3 py-2">
      <StatusPill tone={item.tone}>
        <Icon />
      </StatusPill>
      <div className="min-w-0">
        <p className="text-xs text-muted-foreground">{item.label}</p>
        <p className="truncate text-sm font-semibold text-foreground">{item.value}</p>
      </div>
    </div>
  );
}

function buildSummaryItems(
  providerItems: DataProviderCatalogItemRead[],
  providers: DataProviderWithHealthRead[],
): SummaryItem[] {
  const registeredCount = providerItems.filter((provider) =>
    providers.some((record) => record.code === provider.code),
  ).length;
  const availableCount = providerItems.filter((provider) =>
    providers.some((record) => record.code === provider.code && record.health?.status === "OK"),
  ).length;
  const treatmentCount = providerItems.filter((provider) => providerNeedsTreatment(provider, providers)).length;
  const latestCheckedAt = providers
    .map((provider) => provider.health?.checked_at ?? null)
    .filter((value): value is string => Boolean(value))
    .sort()
    .at(-1);

  return [
    {
      icon: PlugZap,
      label: "接入覆盖",
      value: `${registeredCount}/${providerItems.length}`,
      tone: providerItems.length === 0 ? "neutral" : registeredCount === providerItems.length ? "ok" : "degraded",
    },
    {
      icon: CheckCircle2,
      label: "当前可用",
      value: `${availableCount}/${providerItems.length}`,
      tone: providerItems.length === 0 ? "neutral" : availableCount > 0 ? "ok" : "degraded",
    },
    {
      icon: Activity,
      label: "待处置",
      value: `${treatmentCount}`,
      tone: treatmentCount > 0 ? "degraded" : "ok",
    },
    {
      icon: Clock3,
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
