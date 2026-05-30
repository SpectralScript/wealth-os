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
  detail: string;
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
      className="overflow-hidden rounded-md border border-border bg-muted/10"
      aria-labelledby="data-source-summary-heading"
    >
      <div className="flex flex-col gap-3 border-b border-border bg-background px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <h4 className="text-sm font-semibold text-foreground" id="data-source-summary-heading">
            运行摘要
          </h4>
          <p className="mt-1 text-xs leading-5 text-muted-foreground">
            用最少指标判断数据源是否已接入、可用、需要处置。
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
      <div className="grid divide-y divide-border md:grid-cols-4 md:divide-x md:divide-y-0">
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
    <div className="flex min-h-[92px] items-start gap-3 bg-card px-4 py-3">
      <StatusPill tone={item.tone}>
        <Icon />
      </StatusPill>
      <div className="min-w-0">
        <p className="text-xs text-muted-foreground">{item.label}</p>
        <p className="mt-1 text-xl font-semibold leading-7 text-foreground">{item.value}</p>
        <p className="mt-1 text-xs leading-5 text-muted-foreground">{item.detail}</p>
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
      detail: "已注册 / 候选数据源",
      label: "接入覆盖",
      value: `${registeredCount}/${providerItems.length}`,
      tone: providerItems.length === 0 ? "neutral" : registeredCount === providerItems.length ? "ok" : "degraded",
    },
    {
      icon: CheckCircle2,
      detail: "健康状态为可用",
      label: "当前可用",
      value: `${availableCount}/${providerItems.length}`,
      tone: providerItems.length === 0 ? "neutral" : availableCount > 0 ? "ok" : "degraded",
    },
    {
      icon: Activity,
      detail: "未注册、停用或异常",
      label: "待处置",
      value: `${treatmentCount}`,
      tone: treatmentCount > 0 ? "degraded" : "ok",
    },
    {
      icon: Clock3,
      detail: "最近一次检查时间",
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
