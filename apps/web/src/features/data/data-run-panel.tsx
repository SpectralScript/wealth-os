import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { CircleX, RefreshCw, RotateCcw } from "lucide-react";
import Link from "next/link";

import { EvidenceList, type EvidenceListItem } from "@/components/layout/evidence-list";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { EmptyActionGroup, EmptyState, LoadingState } from "@/components/ui/feedback-state";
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
import { fetchDataJobWorkbench } from "@/lib/api/data";
import { cancelJobRun } from "@/lib/api/jobs";
import type { DataJobRead, DataJobWorkbenchRead } from "@/types/datahub";

import { datasetLabel, formatDateTime, jobStatusText, jobTypeText } from "./data-format";
import { DataMetric, DataSection } from "./data-workspace-frame";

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
  const [cancellingExecutionId, setCancellingExecutionId] = useState<string | null>(null);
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

  async function handleCancelJob(job: DataJobRead) {
    if (!accessToken || !job.execution) {
      return;
    }
    setCancellingExecutionId(job.execution.id);
    setWorkbenchError(null);
    try {
      await cancelJobRun(accessToken, job.execution.id);
      await loadWorkbench(filters, pageOffset);
    } catch (error: unknown) {
      setWorkbenchError(error instanceof Error ? error.message : "任务取消失败。")
    } finally {
      setCancellingExecutionId(null);
    }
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

  const isEmptyByFilters = hasActiveFilters(filters);
  const emptyRunTitle = isEmptyByFilters ? "没有符合筛选条件的同步记录" : "暂无同步记录";
  const emptyRunDescription = isEmptyByFilters
    ? "请调整任务编码、同步数据、数据源、状态或任务类型。"
    : "完成一次同步后，这里会展示真实运行记录。";
  const filteredDatasetHref =
    filters.dataset !== "all"
      ? `/data/items?dataset=${encodeURIComponent(filters.dataset)}`
      : null;
  const emptyRunAction = isEmptyByFilters ? (
    <EmptyActionGroup label="筛选同步记录恢复路径">
      {filteredDatasetHref ? (
        <Button asChild size="sm">
          <Link href={filteredDatasetHref}>配置这个同步数据</Link>
        </Button>
      ) : null}
      <Button onClick={handleClearFilters} size="sm" type="button" variant="outline">
        清空筛选
      </Button>
    </EmptyActionGroup>
  ) : (
    <EmptyActionGroup label="同步记录恢复路径">
      <Button asChild size="sm">
        <Link href="/data/items">配置同步数据</Link>
      </Button>
      <Button asChild size="sm" variant="outline">
        <Link href="/data/sources">检查数据源</Link>
      </Button>
    </EmptyActionGroup>
  );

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
            <div id="data-run-records">
              <RunJobTable
                jobs={visibleJobs}
                limit={workbench?.limit ?? workbenchPageSize}
                offset={workbench?.offset ?? pageOffset}
                onPageChange={handlePageChange}
                onSelectJob={setSelectedJobId}
                selectedJobId={selectedJob?.id ?? null}
                total={workbench?.total ?? visibleJobs.length}
              />
            </div>
            {isReady && visibleJobs.length === 0 ? (
              <EmptyState action={emptyRunAction} title={emptyRunTitle}>
                {emptyRunDescription}
              </EmptyState>
            ) : null}
            <RunJobDetail
              hasJobs={visibleJobs.length > 0}
              job={selectedJob}
              cancellingExecutionId={cancellingExecutionId}
              onCancelJob={handleCancelJob}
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
      <DataMetric
        label="运行中"
        status={String(summary.running_count)}
        tone={summary.running_count > 0 ? "degraded" : "ok"}
        value={summary.running_count}
      />
      <DataMetric
        label="待处置失败"
        status={String(summary.failed_count)}
        tone={summary.failed_count > 0 ? "failed" : "ok"}
        value={summary.failed_count}
      />
      <DataMetric
        label="排队中"
        status={String(summary.queued_count)}
        tone={summary.queued_count > 0 ? "neutral" : "ok"}
        value={summary.queued_count}
      />
      <DataMetric
        label="最近成功"
        status="状态"
        tone={summary.latest_success_at ? "ok" : "neutral"}
        value={summary.latest_success_at ? formatDateTime(summary.latest_success_at) : "暂无"}
      />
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
        <EmptyState title="当前页没有失败任务"
          action={
            <EmptyActionGroup label="失败任务恢复路径">
              <Button onClick={onShowFailedJobs} size="sm" type="button" variant="outline">
                查看失败任务
              </Button>
              <Button asChild size="sm" variant="outline">
                <a href="#data-run-records">查看运行记录</a>
              </Button>
              <Button asChild size="sm" variant="outline">
                <Link href="/data/items">配置同步数据</Link>
              </Button>
            </EmptyActionGroup>
          }
        >
          当前范围内有 {summary.failed_count} 个失败任务，但不在当前页。
        </EmptyState>
      ) : (
        <EmptyState title="暂无待处置任务"
          action={
            <EmptyActionGroup label="待处置任务恢复路径">
              <Button asChild size="sm">
                <a href="#data-run-records">查看运行记录</a>
              </Button>
              <Button asChild size="sm" variant="outline">
                <Link href="/data/items">配置同步数据</Link>
              </Button>
            </EmptyActionGroup>
          }
        >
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
      <Select name={id} onValueChange={onValueChange} value={value}>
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
                    <div className="flex flex-col items-start gap-1">
                      <StatusPill tone={toneForJob(job.status)}>
                        {jobStatusText(job.status)}
                      </StatusPill>
                      {job.execution ? (
                        <span className="text-xs text-muted-foreground">
                          执行 {job.execution.progress}% · {jobStatusText(job.execution.status)}
                        </span>
                      ) : null}
                    </div>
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
  hasJobs,
  job,
  cancellingExecutionId,
  onCancelJob,
  retryingJobId,
  onRetryJob,
}: {
  hasJobs: boolean;
  job: DataJobRead | null;
  cancellingExecutionId: string | null;
  onCancelJob: (job: DataJobRead) => void;
  retryingJobId: string | null;
  onRetryJob: (job: DataJobRead) => void;
}) {
  if (!job) {
    return (
      <div className="rounded-md border border-border bg-background p-4">
        <EmptyState title={hasJobs ? "选择一条任务查看参数、错误和血缘信息" : "暂无可查看任务详情"}
          action={
            hasJobs ? (
              <Button asChild size="sm" variant="outline">
                <a href="#data-run-records">查看运行记录</a>
              </Button>
            ) : (
              <EmptyActionGroup label="任务详情恢复路径">
                <Button asChild size="sm">
                  <Link href="/data/items">配置同步数据</Link>
                </Button>
                <Button asChild size="sm" variant="outline">
                  <Link href="/data/sources">检查数据源</Link>
                </Button>
              </EmptyActionGroup>
            )
          }
        >
          {hasJobs
            ? "选择一条任务后，这里会展示真实运行参数和写入线索。"
            : "完成同步任务后，这里会展示真实运行参数、错误信息和血缘线索。"}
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
        <div className="flex flex-wrap gap-2">
          {job.execution?.status === "queued" && ["pending", "queued"].includes(job.status) ? (
            <Button
              disabled={cancellingExecutionId === job.execution.id}
              onClick={() => onCancelJob(job)}
              size="sm"
              type="button"
              variant="outline"
            >
              <CircleX />
              取消排队
            </Button>
          ) : null}
          {job.status === "failed" || job.status === "cancelled" ? (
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
      </div>
      <EvidenceList
        className="mt-4 border-0 bg-transparent p-0"
        emptyTitle="暂无任务概览"
        gridClassName="sm:grid-cols-2 xl:grid-cols-3"
        items={jobDetailItems(job)}
      />
      <div className="mt-4 grid gap-3 lg:grid-cols-2">
        <EvidenceList
          emptyTitle="暂无运行参数"
          items={evidenceItems(job.params)}
          title="运行参数"
        />
        <EvidenceList
          emptyTitle="暂无血缘信息"
          items={evidenceItems(job.lineage)}
          title="血缘信息"
        />
      </div>
    </section>
  );
}

function jobDetailItems(job: DataJobRead): EvidenceListItem[] {
  return [
    { label: "同步数据", value: datasetLabel(job.dataset) },
    { label: "数据源", value: `${job.provider_code} · ${job.market ?? "默认市场"}` },
    { label: "任务类型", value: jobTypeText(job.job_type) },
    { label: "执行状态", value: job.execution ? jobStatusText(job.execution.status) : "旧任务未关联" },
    { label: "执行进度", value: job.execution ? `${job.execution.progress}%` : "—" },
    { label: "当前步骤", value: job.execution?.current_step ?? "—" },
    {
      label: "执行尝试",
      value: job.execution ? `${job.execution.attempt} / ${job.execution.max_attempts}` : "—",
    },
    { label: "开始时间", value: formatDateTime(job.started_at) },
    { label: "结束时间", value: formatDateTime(job.finished_at) },
    { label: "耗时", value: formatJobDuration(job) },
    { label: "证券代码", value: job.symbols.length > 0 ? job.symbols.join("、") : "全部" },
    {
      label: "读取/新增/更新/失败",
      value: `${job.records_fetched} / ${job.records_inserted} / ${job.records_updated} / ${job.records_failed}`,
    },
    { label: "错误信息", value: job.error_message ?? "无" },
  ];
}

function evidenceItems(value: Record<string, unknown>): EvidenceListItem[] {
  return Object.entries(value).map(([key, item]) => ({
    label: evidenceKeyText(key),
    value: formatEvidenceValue(item),
  }));
}

function evidenceKeyText(key: string): string {
  const labels: Record<string, string> = {
    adjust: "复权方式",
    end: "结束日期",
    end_date: "结束日期",
    market: "市场",
    period: "周期",
    source: "来源接口",
    start: "开始日期",
    start_date: "开始日期",
    symbol: "证券代码",
    symbols: "证券代码",
    trade_date: "交易日期",
    ts_code: "证券代码",
  };

  return labels[key] ?? key;
}

function formatEvidenceValue(value: unknown): string {
  if (value === null || value === undefined || value === "") {
    return "无";
  }

  if (Array.isArray(value)) {
    return value.length > 0 ? value.map(formatEvidenceValue).join("、") : "无";
  }

  if (typeof value === "boolean") {
    return value ? "是" : "否";
  }

  if (typeof value === "object") {
    return Object.entries(value as Record<string, unknown>)
      .map(([key, item]) => `${evidenceKeyText(key)}：${formatEvidenceValue(item)}`)
      .join("；") || "无";
  }

  return String(value);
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
