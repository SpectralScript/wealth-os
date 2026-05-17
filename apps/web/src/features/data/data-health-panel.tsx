import { StatusPill } from "@/components/ui/status-pill";
import type { DataProviderWithHealthRead } from "@/types/datahub";

import { formatDateTime, jobStatusText, toneForHealth } from "./data-format";
import { DataSection } from "./data-workspace-frame";

type DataHealthPanelProps = {
  providers: DataProviderWithHealthRead[];
  isReady: boolean;
};

export function DataHealthPanel({ providers, isReady }: DataHealthPanelProps) {
  return (
    <DataSection
      description="跟踪数据源最近检查、最近成功时间和失败原因。"
      title="数据源健康"
    >
      <div className="grid gap-4 lg:grid-cols-2">
        {providers.map((provider) => (
          <ProviderCard key={provider.id} provider={provider} />
        ))}
      </div>
      {isReady && providers.length === 0 ? (
        <p className="rounded-md border border-border bg-muted/20 p-4 text-sm text-muted-foreground">
          尚未配置可用数据源。
        </p>
      ) : null}
    </DataSection>
  );
}

function ProviderCard({ provider }: { provider: DataProviderWithHealthRead }) {
  const health = provider.health;
  return (
    <article className="rounded-md border border-border bg-surface p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-sm font-semibold text-foreground">{provider.name}</p>
          <p className="mt-1 text-xs text-muted-foreground">数据源健康状态</p>
        </div>
        <StatusPill tone={toneForHealth(health?.status)}>
          {health?.status
            ? jobStatusText(health.status.toLowerCase())
            : provider.is_active
              ? "未检查"
              : "停用"}
        </StatusPill>
      </div>
      <div className="mt-4 flex flex-col gap-1 text-sm text-muted-foreground">
        <p>用途：行情、基础资料和衍生数据同步</p>
        <p>最近检查：{formatDateTime(health?.checked_at ?? null)}</p>
        <p>最近成功：{formatDateTime(health?.last_success_at ?? null)}</p>
        {health?.failure_reason ? (
          <p className="text-amber-700">{health.failure_reason}</p>
        ) : null}
        {health?.message && health.status !== "OK" ? <p>{health.message}</p> : null}
      </div>
    </article>
  );
}
