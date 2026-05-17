"use client";

import { FormEvent, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import {
  fetchAshareBootstrapStatus,
  fetchDataJobs,
  fetchDataProviders,
  fetchDataQualityIssues,
  runAshareBootstrap,
  runDataJob,
} from "@/lib/api-client";
import type {
  AshareBootstrapStatusRead,
  DataJobRead,
  DataJobRunRequest,
  DataProviderWithHealthRead,
  DataQualityIssueRead,
} from "@/types/datahub";

type LoadState =
  | { status: "idle"; error?: undefined }
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type DataCenterProps = {
  accessToken: string | null;
};

type ManualSyncForm = {
  dataset: string;
  market: string;
  symbols: string;
  start: string;
  end: string;
};

type BootstrapForm = {
  symbols: string;
  start: string;
  end: string;
};

const defaultManualSyncForm: ManualSyncForm = {
  dataset: "cn_a_daily_bars",
  market: "CN_A",
  symbols: "",
  start: "",
  end: "",
};

const defaultBootstrapForm: BootstrapForm = {
  symbols: "",
  start: "",
  end: "",
};

const datasetOptions = [
  { value: "cn_a_instruments", label: "A 股证券信息" },
  { value: "cn_a_trade_calendar", label: "A 股交易日历" },
  { value: "cn_a_daily_bars", label: "A 股日 K 数据" },
  { value: "cn_a_adj_factors", label: "A 股复权因子" },
  { value: "cn_a_finance_basic", label: "A 股基础财务" },
] as const;

function toneForHealth(status: string | null | undefined): StatusTone {
  const normalized = status?.toUpperCase();
  if (normalized === "OK" || normalized === "HEALTHY") {
    return "ok";
  }
  if (normalized === "FAILED" || normalized === "ERROR" || normalized === "DOWN") {
    return "failed";
  }
  if (normalized === "STALE" || normalized === "DEGRADED" || normalized === "WARNING") {
    return "degraded";
  }
  return "neutral";
}

function toneForSeverity(severity: string): StatusTone {
  const normalized = severity.toLowerCase();
  if (normalized === "error" || normalized === "critical") {
    return "failed";
  }
  if (normalized === "warning") {
    return "degraded";
  }
  return "neutral";
}

function formatDateTime(value: string | null) {
  return value ? new Date(value).toLocaleString("zh-CN") : "尚无记录";
}

function datasetLabel(dataset: string) {
  return datasetOptions.find((option) => option.value === dataset)?.label ?? dataset;
}

function jobStatusText(status: string) {
  const labels: Record<string, string> = {
    completed: "已完成",
    degraded: "需关注",
    failed: "失败",
    healthy: "正常",
    ok: "正常",
    pending: "等待中",
    running: "同步中",
    stale: "需更新",
    warning: "需关注",
  };
  return labels[status] ?? status;
}

function issueStatusText(status: string) {
  const labels: Record<string, string> = {
    OPEN: "待处理",
    open: "待处理",
    resolved: "已处理",
    RESOLVED: "已处理",
  };
  return labels[status] ?? status;
}

function issueTypeText(issueType: string) {
  const labels: Record<string, string> = {
    MISSING_DAILY_BAR: "缺少日 K",
    STALE_DATA: "行情滞后",
  };
  return labels[issueType] ?? issueType;
}

function jobTypeText(jobType: string) {
  const labels: Record<string, string> = {
    manual_sync: "手动同步",
    scheduled_sync: "定时同步",
  };
  return labels[jobType] ?? jobType;
}

function bootstrapStepLabel(stepCode: string, fallback: string) {
  const labels: Record<string, string> = {
    cn_a_adj_factors: "A 股复权因子",
    cn_a_daily_bars: "A 股日 K",
    cn_a_finance_basic: "A 股基础财务",
    cn_a_instruments: "A 股证券信息",
    cn_a_trade_calendar: "A 股交易日历",
    provider_check: "行情连接检查",
  };
  return labels[stepCode] ?? fallback;
}

function bootstrapStepMessage(stepCode: string, message: string | null) {
  if (stepCode === "provider_check") {
    return "行情连接可用。";
  }
  return message;
}

function parseSymbolList(value: string) {
  return value
    .split(/[\s,，]+/)
    .map((symbol) => symbol.trim())
    .filter(Boolean);
}

function buildManualSyncPayload(form: ManualSyncForm): DataJobRunRequest {
  const params: Record<string, unknown> = {};
  if (form.start) {
    params.start = form.start;
  }
  if (form.end) {
    params.end = form.end;
  }

  return {
    job_code: `manual_${form.dataset}_sync`,
    provider_code: "tushare",
    dataset: form.dataset,
    market: form.market.trim() || "CN_A",
    symbols: parseSymbolList(form.symbols),
    job_type: "manual_sync",
    execute_now: true,
    params,
  };
}

function datasetRequiresDateRange(dataset: string) {
  return ["cn_a_trade_calendar", "cn_a_daily_bars", "cn_a_adj_factors"].includes(dataset);
}

function datasetRequiresSymbols(dataset: string) {
  return ["cn_a_daily_bars", "cn_a_adj_factors", "cn_a_finance_basic"].includes(dataset);
}

function canRunManualSync(form: ManualSyncForm) {
  if (datasetRequiresDateRange(form.dataset) && (!form.start || !form.end)) {
    return false;
  }
  if (datasetRequiresSymbols(form.dataset) && parseSymbolList(form.symbols).length === 0) {
    return false;
  }
  return true;
}

function canRunBootstrap(form: BootstrapForm, bootstrap: AshareBootstrapStatusRead | null) {
  return Boolean(
    bootstrap?.tushare_token_configured &&
      form.start &&
      form.end &&
      parseSymbolList(form.symbols).length > 0,
  );
}

async function fetchDataCenterSnapshot(accessToken: string) {
  const [providers, jobs, qualityIssues, bootstrap] = await Promise.all([
    fetchDataProviders(accessToken),
    fetchDataJobs(accessToken, { limit: 20 }),
    fetchDataQualityIssues(accessToken, { statusFilter: "OPEN", limit: 20 }),
    fetchAshareBootstrapStatus(accessToken),
  ]);
  return { providers, jobs, qualityIssues, bootstrap };
}

function ProviderCard({ provider }: { provider: DataProviderWithHealthRead }) {
  const health = provider.health;
  return (
    <article className="rounded-lg border border-border bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-sm font-semibold text-foreground">{provider.name}</p>
          <p className="mt-1 text-xs text-muted-foreground">行情连接</p>
        </div>
        <StatusPill tone={toneForHealth(health?.status)}>
          {health?.status ? jobStatusText(health.status.toLowerCase()) : provider.is_active ? "未检查" : "停用"}
        </StatusPill>
      </div>
      <div className="mt-4 space-y-1 text-sm text-muted-foreground">
        <p>用途：行情和基础资料同步</p>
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

function JobCard({ job }: { job: DataJobRead }) {
  return (
    <article className="rounded-lg border border-border bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-sm font-semibold text-foreground">{datasetLabel(job.dataset)}</p>
          <p className="mt-1 text-xs text-muted-foreground">
            {job.provider_code} · {job.market ?? "默认市场"}
          </p>
        </div>
        <StatusPill tone={job.status === "completed" ? "ok" : "neutral"}>
          {jobStatusText(job.status)}
        </StatusPill>
      </div>
      <div className="mt-4 grid gap-2 text-sm text-muted-foreground sm:grid-cols-2">
        <p>同步方式：{jobTypeText(job.job_type)}</p>
        <p>抓取：{job.records_fetched}</p>
        <p>写入：{job.records_inserted}</p>
        <p>失败：{job.records_failed}</p>
      </div>
      {job.error_message ? <p className="mt-3 text-sm text-danger">{job.error_message}</p> : null}
    </article>
  );
}

function IssueCard({ issue }: { issue: DataQualityIssueRead }) {
  return (
    <article className="rounded-lg border border-warning/30 bg-warning/5 p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-sm font-semibold text-foreground">{issueTypeText(issue.issue_type)}</p>
          <p className="mt-1 text-xs text-muted-foreground">
            {datasetLabel(issue.dataset)} / {issue.symbol ?? issue.market ?? "-"}
          </p>
        </div>
        <StatusPill tone={toneForSeverity(issue.severity)}>{issue.severity}</StatusPill>
      </div>
      <p className="mt-4 text-sm leading-6 text-foreground">{issue.description}</p>
      <p className="mt-2 text-xs text-muted-foreground">
        {issueStatusText(issue.status)} · 发现时间 {formatDateTime(issue.created_at)}
      </p>
    </article>
  );
}

function BootstrapPanel({
  bootstrap,
  form,
  isRunning,
  onChange,
  onRun,
}: {
  bootstrap: AshareBootstrapStatusRead | null;
  form: BootstrapForm;
  isRunning: boolean;
  onChange: (patch: Partial<BootstrapForm>) => void;
  onRun: (event: FormEvent<HTMLFormElement>) => void;
}) {
  const completedCount = bootstrap?.steps.filter((step) => step.status === "completed").length ?? 0;
  return (
    <section className="space-y-4 rounded-lg border border-border bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-foreground">A 股初次同步</h2>
          <p className="mt-1 text-sm text-muted-foreground">选择常看的股票和日期范围，准备日常观察所需数据。</p>
        </div>
        <StatusPill tone={bootstrap?.tushare_token_configured ? "ok" : "failed"}>
          {bootstrap?.tushare_token_configured
            ? "行情连接已就绪"
            : "需要完成行情连接"}
        </StatusPill>
      </div>

      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {bootstrap?.steps.map((step, index) => (
          <article key={step.step_code} className="rounded-md border border-border bg-surface p-3">
            <div className="flex items-center justify-between gap-3">
              <p className="text-sm font-medium text-foreground">
                {index + 1}. {bootstrapStepLabel(step.step_code, step.label)}
              </p>
              <StatusPill tone={step.status === "completed" ? "ok" : "neutral"}>
                {jobStatusText(step.status)}
              </StatusPill>
            </div>
            {step.dataset ? (
              <p className="mt-2 text-xs text-muted-foreground">
                {step.dataset} · 写入 {step.records_inserted} / 更新 {step.records_updated}
              </p>
            ) : null}
            {bootstrapStepMessage(step.step_code, step.message) ? (
              <p className="mt-2 text-xs text-muted-foreground">
                {bootstrapStepMessage(step.step_code, step.message)}
              </p>
            ) : null}
          </article>
        ))}
      </div>

      <form
        className="grid gap-3 md:grid-cols-2 xl:grid-cols-[1.4fr_0.8fr_0.8fr_auto] xl:items-end"
        onSubmit={(event) => void onRun(event)}
      >
        <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
          初次同步证券代码
          <Input
            onChange={(event) => onChange({ symbols: event.target.value })}
            placeholder="600000.SH,000001.SZ"
            value={form.symbols}
          />
        </label>
        <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
          初次同步开始日期
          <Input
            onChange={(event) => onChange({ start: event.target.value })}
            type="date"
            value={form.start}
          />
        </label>
        <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
          初次同步结束日期
          <Input
            onChange={(event) => onChange({ end: event.target.value })}
            type="date"
            value={form.end}
          />
        </label>
        <Button disabled={isRunning || !canRunBootstrap(form, bootstrap)} type="submit">
          {isRunning ? "同步中..." : "开始同步"}
        </Button>
      </form>
      <p className="text-xs text-muted-foreground">
        已完成 {completedCount} / {bootstrap?.steps.length ?? 6} 个步骤。
      </p>
    </section>
  );
}

export function DataCenter({ accessToken }: DataCenterProps) {
  const [providers, setProviders] = useState<DataProviderWithHealthRead[]>([]);
  const [jobs, setJobs] = useState<DataJobRead[]>([]);
  const [qualityIssues, setQualityIssues] = useState<DataQualityIssueRead[]>([]);
  const [bootstrap, setBootstrap] = useState<AshareBootstrapStatusRead | null>(null);
  const [bootstrapForm, setBootstrapForm] = useState<BootstrapForm>(defaultBootstrapForm);
  const [isRunningBootstrap, setIsRunningBootstrap] = useState(false);
  const [manualSyncForm, setManualSyncForm] = useState<ManualSyncForm>(defaultManualSyncForm);
  const [isRunningJob, setIsRunningJob] = useState(false);
  const [runMessage, setRunMessage] = useState<string | null>(null);
  const [runError, setRunError] = useState<string | null>(null);
  const [state, setState] = useState<LoadState>({ status: "idle" });

  useEffect(() => {
    let mounted = true;

    async function loadDataCenter() {
      if (!accessToken) {
        setState({ status: "idle" });
        return;
      }

      setState({ status: "loading" });
      try {
        const snapshot = await fetchDataCenterSnapshot(accessToken);
        if (!mounted) {
          return;
        }
        setProviders(snapshot.providers);
        setJobs(snapshot.jobs);
        setQualityIssues(snapshot.qualityIssues);
        setBootstrap(snapshot.bootstrap);
        setState({ status: "ready" });
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
        error: error instanceof Error ? error.message : "行情数据加载失败。",
          });
        }
      }
    }

    void loadDataCenter();

    return () => {
      mounted = false;
    };
  }, [accessToken]);

  async function handleRunDataJob(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken) {
      return;
    }

    setIsRunningJob(true);
    setRunMessage(null);
    setRunError(null);
    try {
      const job = await runDataJob(accessToken, buildManualSyncPayload(manualSyncForm));
      const [nextJobs, nextQualityIssues] = await Promise.all([
        fetchDataJobs(accessToken, { limit: 20 }),
        fetchDataQualityIssues(accessToken, { statusFilter: "OPEN", limit: 20 }),
      ]);
      setJobs(nextJobs);
      setQualityIssues(nextQualityIssues);
      setRunMessage(
        `同步已完成：抓取 ${job.records_fetched} 条，写入 ${job.records_inserted} 条，更新 ${job.records_updated} 条。`,
      );
    } catch (error: unknown) {
      setRunError(error instanceof Error ? error.message : "同步执行失败。");
    } finally {
      setIsRunningJob(false);
    }
  }

  async function handleRunBootstrap(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken) {
      return;
    }

    setIsRunningBootstrap(true);
    setRunMessage(null);
    setRunError(null);
    try {
      const result = await runAshareBootstrap(accessToken, {
        symbols: parseSymbolList(bootstrapForm.symbols),
        start: bootstrapForm.start,
        end: bootstrapForm.end,
      });
      const [nextBootstrap, nextJobs, nextQualityIssues] = await Promise.all([
        fetchAshareBootstrapStatus(accessToken),
        fetchDataJobs(accessToken, { limit: 20 }),
        fetchDataQualityIssues(accessToken, { statusFilter: "OPEN", limit: 20 }),
      ]);
      setBootstrap(nextBootstrap);
      setJobs(nextJobs);
      setQualityIssues(nextQualityIssues);
      const completed = result.steps.filter((step) => step.status === "completed").length;
      setRunMessage(`初次同步完成：${completed} / ${result.steps.length} 个步骤完成。`);
    } catch (error: unknown) {
      setRunError(error instanceof Error ? error.message : "初次同步失败。");
    } finally {
      setIsRunningBootstrap(false);
    }
  }

  if (!accessToken) {
    return (
      <section className="rounded-lg border border-border bg-white p-6 text-sm text-muted-foreground shadow-sm">
        请先登录后查看行情同步。
      </section>
    );
  }

  return (
    <section className="space-y-6">
      <div className="rounded-lg border border-border bg-white/90 p-6 shadow-panel">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <StatusPill tone="degraded">数据准备</StatusPill>
            <h1 className="mt-4 text-3xl font-semibold text-foreground">行情同步</h1>
            <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
              管理行情连接、同步记录和质量提醒，确保自选股、组合和策略判断使用可靠数据。
            </p>
          </div>
          <div className="text-right text-sm text-muted-foreground">
            <p className="font-medium text-foreground">开放问题</p>
            <p className="mt-1 text-2xl font-semibold text-foreground">{qualityIssues.length}</p>
          </div>
        </div>
      </div>

      <BootstrapPanel
        bootstrap={bootstrap}
        form={bootstrapForm}
        isRunning={isRunningBootstrap}
        onChange={(patch) => setBootstrapForm((current) => ({ ...current, ...patch }))}
        onRun={handleRunBootstrap}
      />

      <form
        className="grid gap-3 rounded-lg border border-border bg-white p-4 shadow-sm md:grid-cols-2 xl:grid-cols-[1.1fr_0.7fr_1.2fr_0.8fr_0.8fr_auto] xl:items-end"
        onSubmit={(event) => void handleRunDataJob(event)}
      >
        <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
          同步内容
          <select
            className="h-10 w-full rounded-md border border-border bg-surface px-3 text-sm text-foreground outline-none transition focus:border-primary focus:ring-2 focus:ring-primary/15"
            onChange={(event) =>
              setManualSyncForm((current) => ({ ...current, dataset: event.target.value }))
            }
            value={manualSyncForm.dataset}
          >
            {datasetOptions.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
          市场代码
          <Input
            onChange={(event) =>
              setManualSyncForm((current) => ({ ...current, market: event.target.value }))
            }
            value={manualSyncForm.market}
          />
        </label>
        <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
          证券代码
          <Input
            onChange={(event) =>
              setManualSyncForm((current) => ({ ...current, symbols: event.target.value }))
            }
            placeholder="600000.SH,000001.SZ"
            value={manualSyncForm.symbols}
          />
        </label>
        <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
          开始日期
          <Input
            onChange={(event) =>
              setManualSyncForm((current) => ({ ...current, start: event.target.value }))
            }
            type="date"
            value={manualSyncForm.start}
          />
        </label>
        <label className="flex flex-col gap-2 text-sm font-medium text-foreground">
          结束日期
          <Input
            onChange={(event) =>
              setManualSyncForm((current) => ({ ...current, end: event.target.value }))
            }
            type="date"
            value={manualSyncForm.end}
          />
        </label>
        <Button
          disabled={isRunningJob || !canRunManualSync(manualSyncForm)}
          type="submit"
        >
          {isRunningJob ? "同步中..." : "立即同步"}
        </Button>
      </form>

      {runError ? (
        <div className="rounded-lg border border-danger/25 bg-white p-5 text-sm text-danger shadow-sm">
          {runError}
        </div>
      ) : null}

      {runMessage ? (
        <div className="rounded-lg border border-success/25 bg-white p-5 text-sm text-success shadow-sm">
          {runMessage}
        </div>
      ) : null}

      {state.status === "loading" ? (
        <div className="rounded-lg border border-border bg-white p-5 text-sm text-muted-foreground shadow-sm">
          正在加载行情同步...
        </div>
      ) : null}

      {state.status === "error" ? (
        <div className="rounded-lg border border-danger/25 bg-white p-5 text-sm text-danger shadow-sm">
          {state.error}
        </div>
      ) : null}

      <section className="space-y-4">
        <h2 className="text-lg font-semibold text-foreground">行情连接</h2>
        <div className="grid gap-4 lg:grid-cols-2">
          {providers.map((provider) => (
            <ProviderCard key={provider.id} provider={provider} />
          ))}
        </div>
        {state.status === "ready" && providers.length === 0 ? (
          <p className="rounded-lg border border-border bg-white p-5 text-sm text-muted-foreground shadow-sm">
            尚未添加行情连接。
          </p>
        ) : null}
      </section>

      <section className="space-y-4">
        <h2 className="text-lg font-semibold text-foreground">最近同步</h2>
        <div className="grid gap-4 lg:grid-cols-2">
          {jobs.map((job) => (
            <JobCard job={job} key={job.id} />
          ))}
        </div>
        {state.status === "ready" && jobs.length === 0 ? (
          <p className="rounded-lg border border-border bg-white p-5 text-sm text-muted-foreground shadow-sm">
            暂无同步记录。
          </p>
        ) : null}
      </section>

      <section className="space-y-4">
        <h2 className="text-lg font-semibold text-foreground">行情质量提醒</h2>
        <div className="grid gap-4 lg:grid-cols-2">
          {qualityIssues.map((issue) => (
            <IssueCard issue={issue} key={issue.id} />
          ))}
        </div>
        {state.status === "ready" && qualityIssues.length === 0 ? (
          <p className="rounded-lg border border-border bg-white p-5 text-sm text-muted-foreground shadow-sm">
            暂无待处理的行情质量提醒。
          </p>
        ) : null}
      </section>
    </section>
  );
}
