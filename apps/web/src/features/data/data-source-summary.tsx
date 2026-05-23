import { Activity, CheckCircle2, Database, PlayCircle, ShieldCheck, type LucideIcon } from "lucide-react";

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
    <section className="flex flex-col gap-3" aria-labelledby="data-source-summary-heading">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <h4 className="text-sm font-semibold text-foreground" id="data-source-summary-heading">
          运行摘要
        </h4>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            disabled={isTestingAllProviders}
            onClick={onTestAllProviders}
            size="sm"
            type="button"
            variant="outline"
          >
            <PlayCircle data-icon="inline-start" />
            {isTestingAllProviders ? "检查中..." : "检查全部"}
          </Button>
          <StatusPill tone="neutral">{formatProviderCount(providerItems.length)}</StatusPill>
        </div>
      </div>
      <div className="grid gap-3 md:grid-cols-4">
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

function formatProviderCount(count: number) {
  return `${count} 个候选数据源`;
}
