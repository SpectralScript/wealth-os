import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { RefreshCw, RotateCcw } from "lucide-react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { EmptyState, LoadingState } from "@/components/ui/feedback-state";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { fetchDataJobWorkbench } from "@/lib/api-client";
import type { DataJobRead, DataJobWorkbenchRead } from "@/types/datahub";

import { datasetLabel, formatDateTime, jobStatusText, jobTypeText } from "./data-format";
import { DataSection } from "./data-workspace-frame";

type RunFilters = {
  search: string;
  dataset: string;
  providerCode: string;
  statusFilter: string;
  jobType: string;
};

type DataRunPanelProps = {
  accessToken: string | null;
  jobs: DataJobRead[];
  isReady: boolean;
  retryingJobId: string | null;
  onRetryJob: (job: DataJobRead) => Promise<void> | void;
};

const defaultFilters: RunFilters = {
  search: "",
  dataset: "all",
  providerCode: "all",
  statusFilter: "all",
  jobType: "all",
};
const workbenchPageSize = 50;

export function DataRunPanel({
  accessToken,
  jobs,
  isReady,
  retryingJobId,
  onRetryJob,
}: DataRunPanelProps) {
  const [filters, setFilters] = useState<RunFilters>(defaultFilters);
  const [searchDraft, setSearchDraft] = useState(defaultFilters.search);
  const [pageOffset, setPageOffset] = useState(0);
  const [workbench, setWorkbench] = useState<DataJobWorkbenchRead | null>(null);
  const [selectedJobId, setSelectedJobId] = useState<string | null>(jobs[0]?.id ?? null);
  const [isLoadingWorkbench, setIsLoadingWorkbench] = useState(false);
  const [workbenchError, setWorkbenchError] = useState<string | null>(null);
  const visibleJobs = workbench?.items ?? jobs;
  const selectedJob =
    visibleJobs.find((job) => job.id === selectedJobId) ?? visibleJobs[0] ?? null;

  const loadWorkbench = useCallback(
    async (nextFilters: RunFilters, nextOffset: number) => {
      if (!accessToken) {
        return;
      }
      setIsLoadingWorkbench(true);
      setWorkbenchError(null);
      try {
        const result = await fetchDataJobWorkbench(accessToken, {
          limit: workbenchPageSize,
          offset: nextOffset,
          search: nextFilters.search.trim() || undefined,
          dataset: valueOrUndefined(nextFilters.dataset),
          providerCode: valueOrUndefined(nextFilters.providerCode),
          statusFilter: valueOrUndefined(nextFilters.statusFilter),
          jobType: valueOrUndefined(nextFilters.jobType),
        });
        setWorkbench(result);
        setSelectedJobId((current) =>
          result.items.some((job) => job.id === current) ? current : result.items[0]?.id ?? null,
        );
      } catch (error: unknown) {
        setWorkbenchError(error instanceof Error ? error.message : "运行记录加载失败。");
      } finally {
        setIsLoadingWorkbench(false);
      }
    },
    [accessToken],
  );

  useEffect(() => {
    void loadWorkbench(defaultFilters, 0);
  }, [loadWorkbench]);

  function handleFilterChange(patch: Partial<RunFilters>) {
    const nextFilters = { ...filters, ...patch };
    setFilters(nextFilters);
    setPageOffset(0);
    void loadWorkbench(nextFilters, 0);
  }

  function handleSearchSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const nextFilters = { ...filters, search: searchDraft };
    setFilters(nextFilters);
    setPageOffset(0);
    void loadWorkbench(nextFilters, 0);
  }

  function handleClearFilters() {
    setFilters(defaultFilters);
    setSearchDraft(defaultFilters.search);
    setPageOffset(0);
    void loadWorkbench(defaultFilters, 0);
  }

  async function handleRefresh() {
    await loadWorkbench(filters, pageOffset);
  }

  async function handleRetryJob(job: DataJobRead) {
    await onRetryJob(job);
    await loadWorkbench(filters, pageOffset);
  }

  async function handlePageChange(nextOffset: number) {
    setPageOffset(nextOffset);
    await loadWorkbench(filters, nextOffset);
  }

  function handleShowFailedJobs() {
    const nextFilters = { ...filters, statusFilter: "failed" };
    setFilters(nextFilters);
    setPageOffset(0);
    void loadWorkbench(nextFilters, 0);
  }

  return (
    <DataSection
      description="查看 DataHub 同步任务的执行状态、来源、参数和写入统计，并对失败任务进行处置。"
      title="运行工作台"
    >
      <div className="flex flex-col gap-5">
        <RunSummaryStrip jobs={visibleJobs} workbench={workbench} />
        <div className="grid gap-4 xl:grid-cols-[280px_minmax(0,1fr)]">
          <RunAttentionQueue
            jobs={visibleJobs}
            onSelectJob={setSelectedJobId}
            onShowFailedJobs={handleShowFailedJobs}
            selectedJobId={selectedJob?.id ?? null}
            summary={workbench?.summary ?? null}
          />
          <div className="flex min-w-0 flex-col gap-4">
            <RunJobFilters
              filters={filters}
              jobs={visibleJobs}
              onClearFilters={handleClearFilters}
              onFilterChange={handleFilterChange}
              onRefresh={handleRefresh}
              onSearchChange={setSearchDraft}
              onSearchSubmit={handleSearchSubmit}
              searchDraft={searchDraft}
            />
            {workbenchError ? (
              <Alert className="border-danger/25 text-danger">
                <AlertDescription>
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <span>{workbenchError}</span>
                    <Button onClick={handleRefresh} size="sm" type="button" variant="outline">
                      重新加载运行记录
                    </Button>
                  </div>
                </AlertDescription>
              </Alert>
            ) : null}
            {isLoadingWorkbench ? <LoadingState>正在刷新运行记录...</LoadingState> : null}
            <RunJobTable
              jobs={visibleJobs}
              limit={workbench?.limit ?? workbenchPageSize}
              offset={workbench?.offset ?? pageOffset}
              onPageChange={handlePageChange}
              onSelectJob={setSelectedJobId}
              selectedJobId={selectedJob?.id ?? null}
              total={workbench?.total ?? visibleJobs.length}
            />
            {isReady && visibleJobs.length === 0 ? (
              <EmptyState
                title={hasActiveFilters(filters) ? "没有符合筛选条件的同步记录" : "暂无同步记录"}
              >
                {hasActiveFilters(filters) ? (
                  <Button onClick={handleClearFilters} size="sm" type="button" variant="outline">
                    清空筛选
                  </Button>
                ) : (
                  "完成一次同步后，这里会展示真实运行记录。"
                )}
              </EmptyState>
            ) : null}
            <RunJobDetail
              job={selectedJob}
              onRetryJob={handleRetryJob}
              retryingJobId={retryingJobId}
            />
          </div>
        </div>
      </div>
    </DataSection>
  );
}

function RunSummaryStrip({
  jobs,
  workbench,
}: {
  jobs: DataJobRead[];
  workbench: DataJobWorkbenchRead | null;
}) {
  const fallbackSummary = useMemo(
    () => ({
      running_count: jobs.filter((job) => ["running", "syncing"].includes(job.status)).length,
      failed_count: jobs.filter((job) => job.status === "failed").length,
      queued_count: jobs.filter((job) => ["queued", "pending"].includes(job.status)).length,
      completed_count: jobs.filter((job) => job.status === "completed").length,
      latest_success_at:
        jobs
          .filter((job) => job.status === "completed" && job.finished_at)
          .map((job) => job.finished_at)
          .sort()
          .at(-1) ?? null,
    }),
    [jobs],
  );
  const summary = workbench?.summary ?? fallbackSummary;

  return (
    <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
      <RunMetric
        label="运行中"
        tone={summary.running_count > 0 ? "degraded" : "ok"}
        value={summary.running_count}
      />
      <RunMetric
        label="待处置失败"
        tone={summary.failed_count > 0 ? "failed" : "ok"}
        value={summary.failed_count}
      />
      <RunMetric
        label="排队中"
        tone={summary.queued_count > 0 ? "neutral" : "ok"}
        value={summary.queued_count}
      />
      <RunMetric
        label="最近成功"
        tone={summary.latest_success_at ? "ok" : "neutral"}
        value={summary.latest_success_at ? formatDateTime(summary.latest_success_at) : "暂无"}
      />
    </div>
  );
}

function RunMetric({
  label,
  value,
  tone,
}: {
  label: string;
  value: number | string;
  tone: StatusTone;
}) {
  return (
    <div className="min-h-24 rounded-md border border-border bg-background p-4">
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm text-muted-foreground">{label}</p>
        <StatusPill tone={tone}>{typeof value === "number" ? value : "状态"}</StatusPill>
      </div>
      <p className="mt-3 break-words text-xl font-semibold text-foreground">{value}</p>
    </div>
  );
}

function RunAttentionQueue({
  jobs,
  summary,
  selectedJobId,
  onSelectJob,
  onShowFailedJobs,
}: {
  jobs: DataJobRead[];
  summary: DataJobWorkbenchRead["summary"] | null;
  selectedJobId: string | null;
  onSelectJob: (jobId: string) => void;
  onShowFailedJobs: () => void;
}) {
  const attentionJobs = [...jobs]
    .filter((job) => ["failed", "running", "syncing", "queued", "pending"].includes(job.status))
    .sort((left, right) => attentionPriority(left.status) - attentionPriority(right.status))
    .slice(0, 6);

  return (
    <section className="flex flex-col gap-3 rounded-md border border-border bg-background p-4">
      <div>
        <h4 className="text-sm font-semibold text-foreground">处置队列</h4>
        <p className="mt-1 text-xs leading-5 text-muted-foreground">
          优先查看失败、运行中和排队任务。
        </p>
      </div>
      {attentionJobs.length > 0 ? (
        <div className="flex flex-col gap-2">
          {attentionJobs.map((job) => (
            <Button
              className="h-auto justify-start whitespace-normal px-3 py-2 text-left"
              key={job.id}
              onClick={() => onSelectJob(job.id)}
              type="button"
              variant={selectedJobId === job.id ? "secondary" : "outline"}
            >
              <span className="flex min-w-0 flex-col gap-1">
                <span className="font-medium">{datasetLabel(job.dataset)}</span>
                <span className="text-xs text-muted-foreground">
                  {job.provider_code} · {jobStatusText(job.status)}
                  {job.error_message ? ` · ${job.error_message}` : ""}
                </span>
              </span>
            </Button>
          ))}
        </div>
      ) : summary?.failed_count ? (
        <EmptyState title="当前页没有失败任务">
          <div className="flex flex-col items-center gap-3">
            <span>当前范围内有 {summary.failed_count} 个失败任务，但不在当前页。</span>
            <Button onClick={onShowFailedJobs} size="sm" type="button" variant="outline">
              查看失败任务
            </Button>
          </div>
        </EmptyState>
      ) : (
        <EmptyState title="暂无待处置任务">
          当前筛选范围内没有失败、运行中或排队任务。
        </EmptyState>
      )}
    </section>
  );
}

function RunJobFilters({
  filters,
  searchDraft,
  jobs,
  onFilterChange,
  onSearchChange,
  onSearchSubmit,
  onRefresh,
  onClearFilters,
}: {
  filters: RunFilters;
  searchDraft: string;
  jobs: DataJobRead[];
  onFilterChange: (patch: Partial<RunFilters>) => void;
  onSearchChange: (value: string) => void;
  onSearchSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onRefresh: () => void;
  onClearFilters: () => void;
}) {
  const datasets = uniqueOptions(jobs.map((job) => job.dataset));
  const providers = uniqueOptions(jobs.map((job) => job.provider_code));
  const jobTypes = uniqueOptions(jobs.map((job) => job.job_type));

  return (
    <form className="rounded-md border border-border bg-background p-4" onSubmit={onSearchSubmit}>
      <FieldGroup className="grid gap-3 md:grid-cols-2 2xl:grid-cols-[minmax(180px,1.2fr)_repeat(4,minmax(120px,1fr))_auto]">
        <Field>
          <FieldLabel htmlFor="run-search">搜索任务</FieldLabel>
          <Input
            id="run-search"
            onChange={(event) => onSearchChange(event.target.value)}
            placeholder="任务编码、错误、数据源"
            value={searchDraft}
          />
        </Field>
        <RunSelect
          label="同步数据"
          onValueChange={(value) => onFilterChange({ dataset: value })}
          options={datasets.map((value) => ({ value, label: datasetLabel(value) }))}
          value={filters.dataset}
        />
        <RunSelect
          label="数据源"
          onValueChange={(value) => onFilterChange({ providerCode: value })}
          options={providers.map((value) => ({ value, label: value }))}
          value={filters.providerCode}
        />
        <RunSelect
          label="任务状态"
          onValueChange={(value) => onFilterChange({ statusFilter: value })}
          options={[
            { value: "failed", label: "失败" },
            { value: "running", label: "运行中" },
            { value: "queued", label: "排队中" },
            { value: "completed", label: "已完成" },
          ]}
          value={filters.statusFilter}
        />
        <RunSelect
          label="任务类型"
          onValueChange={(value) => onFilterChange({ jobType: value })}
          options={jobTypes.map((value) => ({ value, label: jobTypeText(value) }))}
          value={filters.jobType}
        />
        <div className="flex items-end gap-2 md:col-span-2 2xl:col-span-1">
          <Button type="submit" variant="outline">
            查询
          </Button>
          <Button
            aria-label="刷新运行记录"
            onClick={onRefresh}
            size="icon"
            type="button"
            variant="outline"
          >
            <RefreshCw />
          </Button>
          <Button onClick={onClearFilters} type="button" variant="ghost">
            清空
          </Button>
        </div>
      </FieldGroup>
    </form>
  );
}

function RunSelect({
  label,
  value,
  onValueChange,
  options,
}: {
  label: string;
  value: string;
  onValueChange: (value: string) => void;
  options: { value: string; label: string }[];
}) {
  const id = `run-filter-${label}`;
  return (
    <Field>
      <FieldLabel htmlFor={id}>{label}</FieldLabel>
      <Select onValueChange={onValueChange} value={value}>
        <SelectTrigger aria-label={label} id={id}>
          <SelectValue placeholder={`选择${label}`} />
        </SelectTrigger>
        <SelectContent>
          <SelectGroup>
            <SelectItem value="all">全部</SelectItem>
            {options.map((option) => (
              <SelectItem key={option.value} value={option.value}>
                {option.label}
              </SelectItem>
            ))}
          </SelectGroup>
        </SelectContent>
      </Select>
    </Field>
  );
}

function RunJobTable({
  jobs,
  total,
  limit,
  offset,
  selectedJobId,
  onSelectJob,
  onPageChange,
}: {
  jobs: DataJobRead[];
  total: number;
  limit: number;
  offset: number;
  selectedJobId: string | null;
  onSelectJob: (jobId: string) => void;
  onPageChange: (offset: number) => void;
}) {
  const hasPreviousPage = offset > 0;
  const hasNextPage = offset + limit < total;
  const pageStart = total === 0 ? 0 : offset + 1;
  const pageEnd = Math.min(offset + limit, total);

  return (
    <div className="overflow-hidden rounded-md border border-border bg-background">
      <div className="flex flex-col gap-3 border-b border-border px-4 py-3 text-sm text-muted-foreground lg:flex-row lg:items-center lg:justify-between">
        <span>当前显示 {jobs.length} / {total} 条任务</span>
        {total > limit ? (
          <div className="flex items-center gap-2">
            <span>
              第 {pageStart}-{pageEnd} 条
            </span>
            <Button
              disabled={!hasPreviousPage}
              onClick={() => onPageChange(Math.max(offset - limit, 0))}
              size="sm"
              type="button"
              variant="outline"
            >
              上一页
            </Button>
            <Button
              disabled={!hasNextPage}
              onClick={() => onPageChange(offset + limit)}
              size="sm"
              type="button"
              variant="outline"
            >
              下一页
            </Button>
          </div>
        ) : null}
      </div>
      {jobs.length > 0 ? (
        <div className="overflow-x-auto">
          <Table className="min-w-[860px]">
            <TableHeader>
              <TableRow>
                <TableHead>同步数据</TableHead>
                <TableHead>状态</TableHead>
                <TableHead>数据源</TableHead>
                <TableHead>任务类型</TableHead>
                <TableHead>耗时</TableHead>
                <TableHead>写入/更新/失败</TableHead>
                <TableHead>操作</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {jobs.map((job) => (
                <TableRow
                  className={selectedJobId === job.id ? "bg-muted/40" : undefined}
                  key={job.id}
                >
                  <TableCell>{datasetLabel(job.dataset)}</TableCell>
                  <TableCell>
                    <StatusPill tone={toneForJob(job.status)}>
                      {jobStatusText(job.status)}
                    </StatusPill>
                  </TableCell>
                  <TableCell>{job.provider_code} · {job.market ?? "默认市场"}</TableCell>
                  <TableCell>{jobTypeText(job.job_type)}</TableCell>
                  <TableCell>{formatJobDuration(job)}</TableCell>
                  <TableCell>
                    {job.records_inserted} / {job.records_updated} / {job.records_failed}
                  </TableCell>
                  <TableCell>
                    <Button
                      onClick={() => onSelectJob(job.id)}
                      size="sm"
                      type="button"
                      variant="outline"
                    >
                      查看 {datasetLabel(job.dataset)}
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      ) : null}
    </div>
  );
}

function RunJobDetail({
  job,
  retryingJobId,
  onRetryJob,
}: {
  job: DataJobRead | null;
  retryingJobId: string | null;
  onRetryJob: (job: DataJobRead) => void;
}) {
  if (!job) {
    return (
      <div className="rounded-md border border-border bg-background p-4">
        <EmptyState title="选择一条任务查看参数、错误和血缘信息。">
          任务详情会展示真实运行参数和写入线索。
        </EmptyState>
      </div>
    );
  }

  return (
    <section className="rounded-md border border-border bg-background p-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h4 className="text-base font-semibold text-foreground">任务详情</h4>
          <p className="mt-1 text-sm text-muted-foreground">{job.job_code}</p>
        </div>
        {job.status === "failed" ? (
          <Button
            disabled={retryingJobId === job.id}
            onClick={() => onRetryJob(job)}
            size="sm"
            type="button"
            variant="outline"
          >
            <RotateCcw />
            重试 {datasetLabel(job.dataset)}
          </Button>
        ) : null}
      </div>
      <dl className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        <DetailItem label="同步数据" value={datasetLabel(job.dataset)} />
        <DetailItem label="数据源" value={`${job.provider_code} · ${job.market ?? "默认市场"}`} />
        <DetailItem label="任务类型" value={jobTypeText(job.job_type)} />
        <DetailItem label="开始时间" value={formatDateTime(job.started_at)} />
        <DetailItem label="结束时间" value={formatDateTime(job.finished_at)} />
        <DetailItem label="耗时" value={formatJobDuration(job)} />
        <DetailItem label="证券代码" value={job.symbols.length > 0 ? job.symbols.join("、") : "全部"} />
        <DetailItem
          label="读取/新增/更新/失败"
          value={`${job.records_fetched} / ${job.records_inserted} / ${job.records_updated} / ${job.records_failed}`}
        />
        <DetailItem label="错误信息" value={job.error_message ?? "无"} />
      </dl>
      <div className="mt-4 grid gap-3 lg:grid-cols-2">
        <JsonBlock label="运行参数" value={job.params} />
        <JsonBlock label="血缘信息" value={job.lineage} />
      </div>
    </section>
  );
}

function DetailItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-md border border-border bg-muted/10 px-3 py-2">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-1 break-words text-sm font-medium text-foreground">{value}</dd>
    </div>
  );
}

function JsonBlock({ label, value }: { label: string; value: Record<string, unknown> }) {
  return (
    <div className="rounded-md border border-border bg-muted/10 p-3">
      <p className="text-xs text-muted-foreground">{label}</p>
      <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap break-words text-xs leading-5 text-foreground">
        {JSON.stringify(value, null, 2)}
      </pre>
    </div>
  );
}

function valueOrUndefined(value: string) {
  return value === "all" ? undefined : value;
}

function hasActiveFilters(filters: RunFilters) {
  return Boolean(
    filters.search.trim() ||
      filters.dataset !== "all" ||
      filters.providerCode !== "all" ||
      filters.statusFilter !== "all" ||
      filters.jobType !== "all",
  );
}

function uniqueOptions(values: string[]) {
  return [...new Set(values.filter(Boolean))].sort((left, right) => left.localeCompare(right));
}

function attentionPriority(status: string) {
  if (status === "failed") {
    return 0;
  }
  if (status === "running" || status === "syncing") {
    return 1;
  }
  return 2;
}

function toneForJob(status: string): StatusTone {
  if (status === "completed") {
    return "ok";
  }
  if (status === "failed") {
    return "failed";
  }
  if (["running", "syncing", "queued", "pending"].includes(status)) {
    return "degraded";
  }
  return "neutral";
}

function formatJobDuration(job: DataJobRead) {
  if (!job.started_at || !job.finished_at) {
    return job.started_at ? "运行中" : "未开始";
  }
  const milliseconds = new Date(job.finished_at).getTime() - new Date(job.started_at).getTime();
  if (!Number.isFinite(milliseconds) || milliseconds < 0) {
    return "未知";
  }
  const seconds = Math.round(milliseconds / 1000);
  if (seconds < 60) {
    return `${seconds} 秒`;
  }
  return `${Math.floor(seconds / 60)} 分 ${seconds % 60} 秒`;
}
