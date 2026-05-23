import { FormEvent } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Database,
  KeyRound,
  type LucideIcon,
  PlayCircle,
  RotateCcw,
  Settings2,
  ShieldCheck,
} from "lucide-react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/feedback-state";
import { Field, FieldDescription, FieldError, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Separator } from "@/components/ui/separator";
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
  DataProviderWithHealthRead,
} from "@/types/datahub";

import {
  configurableProviderFields,
  formatDateTime,
  jobStatusText,
  jobTypeText,
  toneForDatasetStatus,
  toneForHealth,
  valueToInput,
  type ProviderConfigForm,
} from "./data-format";

type DataSourcePanelProps = {
  catalog: DataProviderCatalogRead | null;
  datasets: DataOverviewDatasetRead[];
  dimensions: DataDimensionCategoryRead[];
  jobs: DataJobRead[];
  providers: DataProviderWithHealthRead[];
  selectedProviderCode: string;
  providerConfigForm: ProviderConfigForm;
  providerConfigErrors: Record<string, string>;
  isSavingProvider: boolean;
  isTestingAllProviders: boolean;
  retryingJobId: string | null;
  testingProviderCode: string | null;
  onProviderChange: (code: string | null) => void;
  onProviderConfigChange: (key: string, value: string) => void;
  onRetryJob: (job: DataJobRead) => void;
  onSaveProvider: (event: FormEvent<HTMLFormElement>) => void;
  onTestAllProviders: () => void;
  onTestProvider: (code: string) => void;
};

type ProviderGroup = {
  key: string;
  title: string;
  description: string;
  providers: DataProviderCatalogItemRead[];
};

type SummaryItem = {
  icon: LucideIcon;
  label: string;
  value: string;
  tone: StatusTone;
};

export function DataSourcePanel({
  catalog,
  datasets,
  dimensions,
  jobs,
  providers,
  selectedProviderCode,
  providerConfigForm,
  providerConfigErrors,
  isSavingProvider,
  isTestingAllProviders,
  retryingJobId,
  testingProviderCode,
  onRetryJob,
  onProviderChange,
  onProviderConfigChange,
  onSaveProvider,
  onTestAllProviders,
  onTestProvider,
}: DataSourcePanelProps) {
  if (!catalog) {
    return null;
  }

  const providerItems = buildProviderList(catalog);
  const activeProvider =
    providerItems.find((provider) => provider.code === selectedProviderCode) ??
    providerItems.find((provider) => isPublicProvider(provider)) ??
    providerItems[0] ??
    null;
  const activeProviderRecord = activeProvider
    ? providers.find((provider) => provider.code === activeProvider.code)
    : undefined;
  const providerGroups = buildProviderGroups(providerItems);
  const summaryItems = buildSummaryItems(providerItems, providers);

  return (
    <div className="flex flex-col gap-5">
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

      <section className="grid gap-5 xl:grid-cols-[320px_1fr]" aria-label="数据源操作工作台">
        <div className="flex flex-col gap-4">
          {providerGroups.map((group) => (
            <ProviderListGroup
              activeProviderCode={activeProvider?.code ?? ""}
              group={group}
              key={group.key}
              onProviderChange={onProviderChange}
              providers={providers}
            />
          ))}
        </div>

        {activeProvider ? (
          <ProviderOperationsPanel
            catalog={catalog}
            dimensions={dimensions}
            isSavingProvider={isSavingProvider}
            isTestingProvider={testingProviderCode === activeProvider.code}
            onProviderConfigChange={onProviderConfigChange}
            onRetryJob={onRetryJob}
            onSaveProvider={onSaveProvider}
            onTestProvider={() => onTestProvider(activeProvider.code)}
            provider={activeProvider}
            providerConfigErrors={providerConfigErrors}
            providerConfigForm={providerConfigForm}
            relatedDatasets={datasets.filter((dataset) =>
              isDatasetRelatedToProvider(dataset, activeProvider.code),
            )}
            recentJobs={jobs.filter((job) => job.provider_code === activeProvider.code).slice(0, 5)}
            providerRecord={activeProviderRecord}
            retryingJobId={retryingJobId}
          />
        ) : (
          <EmptyState title="暂无可管理数据源">
            当前目录中没有可管理的数据源。
          </EmptyState>
        )}
      </section>
    </div>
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

function ProviderListGroup({
  activeProviderCode,
  group,
  providers,
  onProviderChange,
}: {
  activeProviderCode: string;
  group: ProviderGroup;
  providers: DataProviderWithHealthRead[];
  onProviderChange: (code: string | null) => void;
}) {
  return (
    <section className="flex flex-col gap-2" aria-labelledby={`provider-group-${group.key}`}>
      <div className="flex flex-col gap-1">
        <div className="flex items-center justify-between gap-2">
          <h4 className="text-sm font-semibold text-foreground" id={`provider-group-${group.key}`}>
            {group.title}
          </h4>
          <span className="shrink-0 whitespace-nowrap">
            <StatusPill tone="neutral">{formatGroupProviderCount(group.providers.length)}</StatusPill>
          </span>
        </div>
        <p className="text-xs leading-5 text-muted-foreground">{group.description}</p>
      </div>
      <div className="flex flex-col gap-2">
        {group.providers.map((provider) => (
          <ProviderListButton
            isActive={activeProviderCode === provider.code}
            key={provider.code}
            onSelect={() => onProviderChange(provider.code)}
            provider={provider}
            providerRecord={providers.find((item) => item.code === provider.code)}
          />
        ))}
      </div>
    </section>
  );
}

function ProviderListButton({
  provider,
  providerRecord,
  isActive,
  onSelect,
}: {
  provider: DataProviderCatalogItemRead;
  providerRecord: DataProviderWithHealthRead | undefined;
  isActive: boolean;
  onSelect: () => void;
}) {
  return (
    <Button
      aria-pressed={isActive}
      aria-label={`管理 ${provider.name}`}
      className="min-h-24 w-full justify-start border-border bg-background px-3 py-3 text-left shadow-none transition-[background-color,border-color,box-shadow] data-[state=selected]:border-primary/70 data-[state=selected]:bg-primary/5 data-[state=selected]:shadow-sm data-[state=selected]:ring-1 data-[state=selected]:ring-primary/20 hover:bg-muted/40"
      data-state={isActive ? "selected" : "idle"}
      onClick={onSelect}
      type="button"
      variant="outline"
    >
      <span className="flex min-w-0 flex-1 flex-col gap-2">
        <span className="flex items-center justify-between gap-2">
          <span className="truncate text-sm font-semibold">{provider.name}</span>
          <ProviderHealthPill providerRecord={providerRecord} />
        </span>
        <span className="flex flex-wrap gap-2">
          <Badge variant="outline">{providerTypeText(provider.provider_type)}</Badge>
          <Badge variant="secondary">{authTypeText(provider.auth_type)}</Badge>
          <Badge variant="secondary">{provider.supported_datasets.length} 个数据项</Badge>
        </span>
      </span>
    </Button>
  );
}

function ProviderOperationsPanel({
  catalog,
  dimensions,
  provider,
  providerRecord,
  providerConfigForm,
  providerConfigErrors,
  relatedDatasets,
  isSavingProvider,
  isTestingProvider,
  retryingJobId,
  onProviderConfigChange,
  onRetryJob,
  onSaveProvider,
  onTestProvider,
  recentJobs,
}: {
  catalog: DataProviderCatalogRead;
  dimensions: DataDimensionCategoryRead[];
  provider: DataProviderCatalogItemRead;
  providerRecord: DataProviderWithHealthRead | undefined;
  providerConfigForm: ProviderConfigForm;
  providerConfigErrors: Record<string, string>;
  relatedDatasets: DataOverviewDatasetRead[];
  isSavingProvider: boolean;
  isTestingProvider: boolean;
  retryingJobId: string | null;
  onProviderConfigChange: (key: string, value: string) => void;
  onRetryJob: (job: DataJobRead) => void;
  onSaveProvider: (event: FormEvent<HTMLFormElement>) => void;
  onTestProvider: () => void;
  recentJobs: DataJobRead[];
}) {
  const health = providerRecord?.health;
  const configFields = configurableProviderFields(provider);

  return (
    <form
      aria-label={`${provider.name} 配置`}
      className="flex flex-col gap-5 rounded-md border border-border bg-background p-4"
      noValidate
      onSubmit={(event) => void onSaveProvider(event)}
    >
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h4 className="text-lg font-semibold text-foreground">{provider.name} 数据源档案</h4>
            <ProviderHealthPill providerRecord={providerRecord} />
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
            <SectionTitle icon={KeyRound} title="连接配置" />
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
          <SectionTitle icon={Database} title="支持的数据项" />
          <div className="flex flex-wrap gap-2">
            {provider.supported_datasets.map((dataset) => (
              <Badge key={dataset} variant="outline">
                {datasetLabel(dataset)}
              </Badge>
            ))}
          </div>
        </section>

        <ProviderCapabilityMatrix catalog={catalog} provider={provider} />

        <ProviderDependencyPanel
          catalog={catalog}
          dimensions={dimensions}
          provider={provider}
        />

        <ProviderGovernancePanel datasets={relatedDatasets} />

        <ProviderRecentJobsPanel
          jobs={recentJobs}
          onRetryJob={onRetryJob}
          retryingJobId={retryingJobId}
        />

        <section className="flex flex-col gap-3" aria-label="探活证据">
          <SectionTitle icon={Activity} title="探活证据" />
          <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
            <HealthEvidence label="注册状态" value={providerRecord ? "已注册" : "未注册"} />
            <HealthEvidence label="健康状态" value={providerHealthText(providerRecord)} />
            <HealthEvidence label="检查时间" value={formatDateTime(health?.checked_at ?? null)} />
            <HealthEvidence label="最近成功" value={formatDateTime(health?.last_success_at ?? null)} />
            <HealthEvidence label="最近失败" value={formatDateTime(health?.last_failure_at ?? null)} />
            <HealthEvidence label="延迟" value={health?.latency_ms == null ? "暂无记录" : `${health.latency_ms} ms`} />
            <HealthEvidence label="探活 API" value={healthDetailText(health?.details, "probe_api")} />
            <HealthEvidence label="探活标的" value={healthDetailText(health?.details, "probe_symbol")} />
            <HealthEvidence label="样本数量" value={healthDetailText(health?.details, "sample_count")} />
            <HealthEvidence label="状态说明" value={healthStatusMessage(providerRecord)} />
          </div>
        </section>
      </div>
    </form>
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

function ProviderGovernancePanel({ datasets }: { datasets: DataOverviewDatasetRead[] }) {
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
        <SectionTitle icon={AlertTriangle} title="SLA 治理" />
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
            <div className="rounded-md border border-border bg-muted/10 p-3" key={dataset.code}>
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
                </div>
              </div>
            </div>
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

function ProviderCapabilityMatrix({
  catalog,
  provider,
}: {
  catalog: DataProviderCatalogRead;
  provider: DataProviderCatalogItemRead;
}) {
  if (provider.capabilities.length === 0) {
    return (
      <section className="flex flex-col gap-3" aria-label="能力矩阵">
        <SectionTitle icon={Database} title="能力矩阵" />
        <EmptyState title="暂无能力信息">
          当前数据源还没有维护结构化能力矩阵。
        </EmptyState>
      </section>
    );
  }

  return (
    <section className="flex flex-col gap-3" aria-label="能力矩阵">
      <div className="flex flex-col gap-1">
        <SectionTitle icon={Database} title="能力矩阵" />
        <p className="text-xs leading-5 text-muted-foreground">
          展示当前已接入的数据项和后续扩展计划，用于判断主源、备用源和同步执行方式。
        </p>
      </div>
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>数据项</TableHead>
            <TableHead>市场/类别</TableHead>
            <TableHead>状态</TableHead>
            <TableHead>角色</TableHead>
            <TableHead>Provider API</TableHead>
            <TableHead>执行方式</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {provider.capabilities.map((capability) => (
            <TableRow key={`${provider.code}-${capability.dataset}`}>
              <TableCell>
                <span className="font-medium">
                  {capabilityDatasetName(catalog, capability.dataset)}
                </span>
                {capability.notes ? (
                  <p className="mt-1 text-xs text-muted-foreground">{capability.notes}</p>
                ) : null}
              </TableCell>
              <TableCell>
                {capability.market ?? "通用"} / {capability.category}
              </TableCell>
              <TableCell>
                <StatusPill tone={toneForCapabilityStatus(capability.status)}>
                  {capabilityStatusText(capability.status)}
                </StatusPill>
              </TableCell>
              <TableCell>{capabilityRoleText(capability.role)}</TableCell>
              <TableCell>{capability.provider_api ?? "待定"}</TableCell>
              <TableCell>{capabilityExecutionModeText(capability.execution_mode)}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </section>
  );
}

function capabilityDatasetName(catalog: DataProviderCatalogRead, dataset: string) {
  return catalog.datasets.find((item) => item.code === dataset)?.name ?? datasetLabel(dataset);
}

function capabilityStatusText(status: string) {
  const labels: Record<string, string> = {
    available: "已接入",
    planned: "规划中",
    unavailable: "不可用",
  };
  return labels[status] ?? status;
}

function toneForCapabilityStatus(status: string): StatusTone {
  if (status === "available") {
    return "ok";
  }
  if (status === "planned") {
    return "neutral";
  }
  return "degraded";
}

function capabilityRoleText(role: string) {
  const labels: Record<string, string> = {
    primary: "主源",
    fallback: "备用源",
    candidate: "候选源",
  };
  return labels[role] ?? role;
}

function capabilityExecutionModeText(mode: string) {
  const labels: Record<string, string> = {
    execute_now: "立即执行",
    queued: "排队任务",
    manual: "手动接入",
  };
  return labels[mode] ?? mode;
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
        <SectionTitle icon={RotateCcw} title="最近任务" />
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
              <SectionTitle icon={AlertTriangle} title="失败原因聚合" />
              <div className="grid gap-2">
                {failureSummaries.map((summary) => (
                  <div
                    className="flex items-center justify-between gap-3 rounded-md border border-border bg-muted/10 px-3 py-2"
                    key={summary.reason}
                  >
                    <span className="text-sm text-foreground">{summary.reason}</span>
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
  const counts = new Map<string, number>();
  for (const job of jobs) {
    if (job.status !== "failed") {
      continue;
    }
    const reason = job.error_message?.trim() || "未记录失败原因。";
    counts.set(reason, (counts.get(reason) ?? 0) + 1);
  }
  return [...counts.entries()].map(([reason, count]) => ({ reason, count }));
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
        <SectionTitle icon={ShieldCheck} title="依赖此数据源的数据项" />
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

function SectionTitle({ icon: Icon, title }: { icon: LucideIcon; title: string }) {
  return (
    <div className="flex items-center gap-2">
      <Icon className="size-4 text-muted-foreground" />
      <h5 className="text-sm font-semibold text-foreground">{title}</h5>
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

function isDatasetRelatedToProvider(dataset: DataOverviewDatasetRead, providerCode: string) {
  return (
    dataset.primary_provider_code === providerCode ||
    dataset.fallback_provider_codes.includes(providerCode)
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

function HealthEvidence({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border border-border bg-muted/10 px-3 py-2">
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className="mt-1 truncate text-sm font-medium text-foreground">{value}</p>
    </div>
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

function nextProviderActionText(
  provider: DataProviderCatalogItemRead,
  providerRecord: DataProviderWithHealthRead | undefined,
) {
  if (!providerRecord) {
    return provider.auth_type === "none"
      ? "先测试连接，系统会自动注册公开数据源。"
      : "先保存配置，再测试连接。";
  }
  if (!providerRecord.is_active) {
    return "该数据源已停用，请保存配置重新启用后再测试连接。";
  }
  if (!providerRecord.health) {
    return "配置已保存，请执行测试连接。";
  }
  const status = providerRecord.health.status.toUpperCase();
  if (["FAILED", "ERROR", "DOWN"].includes(status)) {
    return "查看失败原因，修正配置后重新测试。";
  }
  if (["STALE", "DEGRADED", "WARNING"].includes(status)) {
    return "数据源需要关注，建议重新测试或切换备用源。";
  }
  return "可作为数据项主源或备用源。";
}

function healthStatusMessage(providerRecord: DataProviderWithHealthRead | undefined) {
  if (!providerRecord) {
    return "暂无探活记录";
  }
  return providerRecord.health?.failure_reason ?? providerRecord.health?.message ?? "暂无说明";
}

function healthDetailText(details: Record<string, unknown> | undefined, key: string) {
  const value = details?.[key];
  if (value === null || value === undefined || value === "") {
    return "暂无记录";
  }
  return String(value);
}

function buildProviderList(catalog: DataProviderCatalogRead): DataProviderCatalogItemRead[] {
  return [...catalog.providers].sort((left, right) => {
    if (isPublicProvider(left) && !isPublicProvider(right)) {
      return -1;
    }
    if (!isPublicProvider(left) && isPublicProvider(right)) {
      return 1;
    }
    return left.name.localeCompare(right.name);
  });
}

function buildProviderGroups(providers: DataProviderCatalogItemRead[]): ProviderGroup[] {
  const groups = [
    {
      key: "public",
      title: "公开数据源",
      description: "可直接从公开接口或公开网页获取，适合作为补充、校验和轻量研究来源。",
      providers: providers.filter((provider) => isPublicProvider(provider)),
    },
    {
      key: "authorized",
      title: "需授权数据源",
      description: "需要 Token、API Key 或账号授权，适合作为主数据源或稳定商业数据入口。",
      providers: providers.filter((provider) => !isPublicProvider(provider)),
    },
  ];

  return groups.filter((group) => group.providers.length > 0);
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

function isPublicProvider(provider: DataProviderCatalogItemRead) {
  return provider.auth_type === "none";
}

function formatProviderCount(count: number) {
  return `${count} 个候选数据源`;
}

function formatGroupProviderCount(count: number) {
  return `${count} 个数据源`;
}

function providerTypeText(providerType: string) {
  const labels: Record<string, string> = {
    announcement: "公告资讯",
    global: "全球补充",
    market_data: "行情数据",
    primary: "主要来源",
    public: "公开来源",
  };

  return labels[providerType] ?? "自定义类型";
}

function authTypeText(authType: string) {
  const labels: Record<string, string> = {
    api_key: "API Key",
    custom: "自定义认证",
    none: "无需认证",
    token: "Token",
  };

  return labels[authType] ?? "自定义认证";
}

function datasetLabel(dataset: string) {
  const labels: Record<string, string> = {
    cn_a_adj_factors: "A 股复权因子",
    cn_a_daily_bars: "A 股日 K 数据",
    cn_a_finance_basic: "A 股基础财务",
    cn_a_instruments: "A 股证券信息",
    cn_a_trade_calendar: "A 股交易日历",
  };

  return labels[dataset] ?? dataset;
}
