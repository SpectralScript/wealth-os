import { AlertTriangle, RotateCcw, ShieldCheck } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/feedback-state";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type {
  DataDimensionCategoryRead,
  DataDimensionItemRead,
  DataJobRead,
  DataOverviewDatasetRead,
  DataProviderCatalogItemRead,
  DataProviderCatalogRead,
} from "@/types/datahub";

import {
  datasetLabel,
  jobStatusText,
  jobTypeText,
  toneForDatasetStatus,
} from "./data-format";
import { DataSourceSectionTitle } from "./data-source-section";

type DataSourceImpactPanelProps = {
  catalog: DataProviderCatalogRead;
  dimensions: DataDimensionCategoryRead[];
  provider: DataProviderCatalogItemRead;
  relatedDatasets: DataOverviewDatasetRead[];
  recentJobs: DataJobRead[];
  retryingJobId: string | null;
  onRetryJob: (job: DataJobRead) => void;
};

export function DataSourceImpactPanel({
  catalog,
  dimensions,
  provider,
  relatedDatasets,
  recentJobs,
  retryingJobId,
  onRetryJob,
}: DataSourceImpactPanelProps) {
  return (
    <section
      aria-labelledby="data-source-impact-heading"
      className="flex flex-col gap-5 rounded-md border border-border bg-background p-4"
    >
      <div className="flex flex-col gap-1">
        <h4 className="text-sm font-semibold text-foreground" id="data-source-impact-heading">
          影响与处置
        </h4>
        <p className="text-xs leading-5 text-muted-foreground">
          聚合依赖、SLA 风险和最近失败任务，避免在配置区里查找处置入口。
        </p>
      </div>
      <ProviderDependencyPanel
        catalog={catalog}
        dimensions={dimensions}
        provider={provider}
      />
      <ProviderGovernancePanel datasets={relatedDatasets} dimensions={dimensions} />
      <ProviderRecentJobsPanel
        jobs={recentJobs}
        onRetryJob={onRetryJob}
        retryingJobId={retryingJobId}
      />
    </section>
  );
}

function ProviderGovernancePanel({
  datasets,
  dimensions,
}: {
  datasets: DataOverviewDatasetRead[];
  dimensions: DataDimensionCategoryRead[];
}) {
  const staleDatasets = datasets.filter((dataset) => dataset.status === "stale");
  const blockedDatasets = datasets.filter((dataset) =>
    ["blocked", "failed"].includes(dataset.status),
  );
  const degradedDatasets = datasets.filter((dataset) => dataset.status === "degraded");
  const actionDatasets = [...blockedDatasets, ...staleDatasets, ...degradedDatasets].filter(
    (dataset, index, list) => list.findIndex((item) => item.code === dataset.code) === index,
  );

  return (
    <section className="flex flex-col gap-3" aria-label="SLA 治理">
      <div className="flex flex-col gap-1">
        <DataSourceSectionTitle icon={AlertTriangle} title="SLA 治理" />
        <p className="text-xs leading-5 text-muted-foreground">
          按当前数据源关联的数据项聚合过期、阻断和质量风险。
        </p>
      </div>
      <div className="grid gap-2 sm:grid-cols-3">
        <GovernanceMetric label="关联数据项" value={datasets.length} tone="neutral" />
        <GovernanceMetric label="过期数据项" value={staleDatasets.length} tone={staleDatasets.length > 0 ? "degraded" : "ok"} />
        <GovernanceMetric label="阻断数据项" value={blockedDatasets.length} tone={blockedDatasets.length > 0 ? "failed" : "ok"} />
      </div>
      {actionDatasets.length > 0 ? (
        <div className="grid gap-2">
          {actionDatasets.map((dataset) => (
            <GovernanceActionItem
              dataset={dataset}
              dimensions={dimensions}
              key={dataset.code}
            />
          ))}
        </div>
      ) : (
        <EmptyState title="暂无治理风险">
          当前数据源关联的数据项没有过期、阻断或降级风险。
        </EmptyState>
      )}
    </section>
  );
}

function GovernanceActionItem({
  dataset,
  dimensions,
}: {
  dataset: DataOverviewDatasetRead;
  dimensions: DataDimensionCategoryRead[];
}) {
  const dimensionItem = dimensionItemForDataset(dataset.code, dimensions);

  return (
    <div className="rounded-md border border-border bg-muted/10 p-3">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <p className="text-sm font-medium text-foreground">{dataset.name}</p>
          <p className="mt-1 text-xs leading-5 text-muted-foreground">
            {dataset.freshness_reason || dataset.status_reason}
          </p>
        </div>
        <div className="flex shrink-0 flex-wrap gap-2">
          <StatusPill tone={toneForDatasetStatus(dataset.status)}>
            {jobStatusText(dataset.status)}
          </StatusPill>
          {dataset.sla_hours ? (
            <Badge variant="outline">SLA：{dataset.sla_hours} 小时</Badge>
          ) : null}
          {dimensionItem ? (
            <Button asChild size="sm" type="button" variant="outline">
              <a href={`/data/items/${dimensionItem.code}`}>处理 {dataset.name}</a>
            </Button>
          ) : null}
        </div>
      </div>
    </div>
  );
}

function dimensionItemForDataset(
  datasetCode: string,
  dimensions: DataDimensionCategoryRead[],
) {
  return dimensions
    .flatMap((category) => category.items)
    .find((item) => item.dataset_codes.includes(datasetCode));
}

function GovernanceMetric({
  label,
  value,
  tone,
}: {
  label: string;
  value: number;
  tone: StatusTone;
}) {
  return (
    <div className="rounded-md border border-border bg-muted/10 px-3 py-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs text-muted-foreground">{label}</span>
        <StatusPill tone={tone}>{value}</StatusPill>
      </div>
    </div>
  );
}

function ProviderRecentJobsPanel({
  jobs,
  retryingJobId,
  onRetryJob,
}: {
  jobs: DataJobRead[];
  retryingJobId: string | null;
  onRetryJob: (job: DataJobRead) => void;
}) {
  const failureSummaries = summarizeJobFailures(jobs);

  return (
    <section className="flex flex-col gap-3" aria-label="最近任务">
      <div className="flex flex-col gap-1">
        <DataSourceSectionTitle icon={RotateCcw} title="最近任务" />
        <p className="text-xs leading-5 text-muted-foreground">
          当前数据源最近的同步任务；失败任务可直接用原参数重新提交。
        </p>
      </div>
      {jobs.length > 0 ? (
        <div className="flex flex-col gap-3">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>同步数据</TableHead>
                <TableHead>状态</TableHead>
                <TableHead>任务类型</TableHead>
                <TableHead>写入/更新/失败</TableHead>
                <TableHead>操作</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {jobs.map((job) => (
                <TableRow key={job.id}>
                  <TableCell>
                    <span className="font-medium">{datasetLabel(job.dataset)}</span>
                    <p className="mt-1 text-xs text-muted-foreground">{job.market ?? "默认市场"}</p>
                  </TableCell>
                  <TableCell>
                    <StatusPill tone={toneForJobStatus(job.status)}>
                      {jobStatusText(job.status)}
                    </StatusPill>
                  </TableCell>
                  <TableCell>{jobTypeText(job.job_type)}</TableCell>
                  <TableCell>
                    {job.records_inserted} / {job.records_updated} / {job.records_failed}
                    {job.error_message ? (
                      <p className="mt-1 text-xs text-danger">{job.error_message}</p>
                    ) : null}
                  </TableCell>
                  <TableCell>
                    {job.status === "failed" ? (
                      <Button
                        disabled={retryingJobId === job.id}
                        onClick={() => onRetryJob(job)}
                        size="sm"
                        type="button"
                        variant="outline"
                      >
                        <RotateCcw data-icon="inline-start" />
                        {retryingJobId === job.id ? "重试中..." : `重试 ${datasetLabel(job.dataset)}`}
                      </Button>
                    ) : (
                      <span className="text-xs text-muted-foreground">无需操作</span>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          {failureSummaries.length > 0 ? (
            <section className="flex flex-col gap-2" aria-label="失败原因聚合">
              <DataSourceSectionTitle icon={AlertTriangle} title="失败原因聚合" />
              <div className="grid gap-2">
                {failureSummaries.map((summary) => (
                  <div
                    className="flex items-center justify-between gap-3 rounded-md border border-border bg-muted/10 px-3 py-2"
                    key={summary.reason}
                  >
                    <div className="min-w-0">
                      <p className="text-sm text-foreground">{summary.reason}</p>
                      <p className="mt-1 text-xs text-muted-foreground">
                        影响数据项：{summary.datasets.join("、")}
                      </p>
                    </div>
                    <Badge variant="outline">{summary.count} 次</Badge>
                  </div>
                ))}
              </div>
            </section>
          ) : null}
        </div>
      ) : (
        <EmptyState title="暂无任务记录">
          当前数据源还没有同步任务记录。
        </EmptyState>
      )}
    </section>
  );
}

function summarizeJobFailures(jobs: DataJobRead[]) {
  const summaries = new Map<string, { count: number; datasets: Set<string> }>();
  for (const job of jobs) {
    if (job.status !== "failed") {
      continue;
    }
    const reason = job.error_message?.trim() || "未记录失败原因。";
    const summary = summaries.get(reason) ?? { count: 0, datasets: new Set<string>() };
    summary.count += 1;
    summary.datasets.add(datasetLabel(job.dataset));
    summaries.set(reason, summary);
  }
  return [...summaries.entries()].map(([reason, summary]) => ({
    reason,
    count: summary.count,
    datasets: [...summary.datasets],
  }));
}

function ProviderDependencyPanel({
  catalog,
  dimensions,
  provider,
}: {
  catalog: DataProviderCatalogRead;
  dimensions: DataDimensionCategoryRead[];
  provider: DataProviderCatalogItemRead;
}) {
  const dependencies = providerDependencies(provider.code, dimensions);

  return (
    <section className="flex flex-col gap-3" aria-label="依赖此数据源的数据项">
      <div className="flex flex-col gap-1">
        <DataSourceSectionTitle icon={ShieldCheck} title="依赖此数据源的数据项" />
        <p className="text-xs leading-5 text-muted-foreground">
          当前数据源被哪些数据项作为主源或备用源使用；调整主源请进入数据项管理。
        </p>
      </div>
      {dependencies.length > 0 ? (
        <div className="grid gap-3">
          {dependencies.map((dependency) => (
            <ProviderDependencyItem
              catalog={catalog}
              dependency={dependency}
              key={dependency.item.code}
            />
          ))}
        </div>
      ) : (
        <EmptyState title="暂无依赖数据项">
          当前数据源还没有被数据项配置为主源或备用源。
        </EmptyState>
      )}
    </section>
  );
}

type ProviderDependency = {
  category: DataDimensionCategoryRead;
  item: DataDimensionItemRead;
  role: "primary" | "fallback" | "candidate";
};

function ProviderDependencyItem({
  catalog,
  dependency,
}: {
  catalog: DataProviderCatalogRead;
  dependency: ProviderDependency;
}) {
  const datasets = dependency.item.dataset_codes
    .map((code) => catalog.datasets.find((dataset) => dataset.code === code)?.name ?? code)
    .join("、");

  return (
    <div className="rounded-md border border-border bg-muted/10 p-3">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <p className="text-sm font-semibold text-foreground">{dependency.item.name}</p>
          <p className="mt-1 text-xs leading-5 text-muted-foreground">
            {dependency.category.name} · {datasets || "暂无关联同步数据"}
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            <Badge variant={dependency.role === "primary" ? "default" : "outline"}>
              {providerDependencyRoleText(dependency.role)}
            </Badge>
            {dependency.item.primary_provider_name ? (
              <Badge variant="secondary">当前主源：{dependency.item.primary_provider_name}</Badge>
            ) : null}
          </div>
        </div>
        <Button asChild className="self-start" size="sm" type="button" variant="outline">
          <a href={`/data/items/${dependency.item.code}`}>查看{dependency.item.name}</a>
        </Button>
      </div>
    </div>
  );
}

function providerDependencies(
  providerCode: string,
  dimensions: DataDimensionCategoryRead[],
): ProviderDependency[] {
  return dimensions.flatMap((category) =>
    category.items.flatMap((item) => {
      const role = providerDependencyRole(providerCode, item);
      return role ? [{ category, item, role }] : [];
    }),
  );
}

function providerDependencyRole(
  providerCode: string,
  item: DataDimensionItemRead,
): ProviderDependency["role"] | null {
  if (item.primary_provider_code === providerCode) {
    return "primary";
  }
  if (item.fallback_provider_codes.includes(providerCode)) {
    return "fallback";
  }
  const source = item.sources.find((candidate) => candidate.code === providerCode);
  if (!source) {
    return null;
  }
  if (source.role === "primary") {
    return "primary";
  }
  if (source.role === "fallback") {
    return "fallback";
  }
  return "candidate";
}

function providerDependencyRoleText(role: ProviderDependency["role"]) {
  if (role === "primary") {
    return "作为主源";
  }
  if (role === "fallback") {
    return "作为备用源";
  }
  return "候选来源";
}

function toneForJobStatus(status: string): StatusTone {
  if (status === "completed") {
    return "ok";
  }
  if (status === "failed") {
    return "failed";
  }
  if (status === "running" || status === "queued") {
    return "neutral";
  }
  return "degraded";
}
