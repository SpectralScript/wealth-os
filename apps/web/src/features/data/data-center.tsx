"use client";

import { FormEvent, useEffect, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { DatePicker } from "@/components/ui/date-picker";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { StatusPill, type StatusTone } from "@/components/ui/status-pill";
import {
  fetchAshareBootstrapStatus,
  fetchDataProviderCatalog,
  fetchDataJobs,
  fetchDataProviders,
  fetchDataQualityIssues,
  fetchDataSourceSelections,
  runAshareBootstrap,
  runDataJob,
  saveDataProviderConfig,
  saveDataSourceSelections,
} from "@/lib/api-client";
import type {
  AshareBootstrapStatusRead,
  DataJobRead,
  DataJobRunRequest,
  DataProviderCatalogRead,
  DataProviderWithHealthRead,
  DataQualityIssueRead,
  DataSourceSelectionRead,
} from "@/types/datahub";

type LoadState =
  | { status: "idle"; error?: undefined }
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

type DataCenterProps = {
  accessToken: string | null;
  showIntro?: boolean;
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

type ProviderConfigForm = Record<string, string>;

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

function valueToInput(value: unknown) {
  if (Array.isArray(value)) {
    return value.join(",");
  }
  if (value === null || value === undefined) {
    return "";
  }
  return String(value);
}

function inputToConfigValue(value: string, fieldType: string) {
  if (fieldType === "number") {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : value;
  }
  if (fieldType === "string_list") {
    return parseSymbolList(value);
  }
  return value;
}

function buildProviderConfigForm(
  catalog: DataProviderCatalogRead | null,
  providers: DataProviderWithHealthRead[],
  providerCode: string,
): ProviderConfigForm {
  const catalogProvider = catalog?.providers.find((provider) => provider.code === providerCode);
  const providerRecord = providers.find((provider) => provider.code === providerCode);
  if (!catalogProvider) {
    return {};
  }

  return Object.fromEntries(
    catalogProvider.config_schema.map((field) => [
      field.key,
      valueToInput(providerRecord?.config[field.key] ?? field.default),
    ]),
  );
}

function selectedCodesForDataset(
  catalog: DataProviderCatalogRead | null,
  selections: DataSourceSelectionRead[],
  datasetCode: string,
) {
  const dataset = catalog?.datasets.find((item) => item.code === datasetCode);
  const selectedCodes = selections
    .filter(
      (selection) =>
        selection.dataset === datasetCode &&
        (dataset?.market === null || selection.market === dataset?.market) &&
        selection.is_enabled,
    )
    .sort((left, right) => left.priority - right.priority)
    .map((selection) => selection.provider_code);

  if (selectedCodes.length > 0) {
    return selectedCodes;
  }

  return dataset?.recommended_providers.slice(0, 1) ?? [];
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
  const [providers, jobs, qualityIssues, bootstrap, providerCatalog, sourceSelections] =
    await Promise.all([
      fetchDataProviders(accessToken),
      fetchDataJobs(accessToken, { limit: 20 }),
      fetchDataQualityIssues(accessToken, { statusFilter: "OPEN", limit: 20 }),
      fetchAshareBootstrapStatus(accessToken),
      fetchDataProviderCatalog(accessToken),
      fetchDataSourceSelections(accessToken),
    ]);
  return { providers, jobs, qualityIssues, bootstrap, providerCatalog, sourceSelections };
}

function ProviderCard({ provider }: { provider: DataProviderWithHealthRead }) {
  const health = provider.health;
  return (
    <Card>
      <CardContent className="p-5">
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
      </CardContent>
    </Card>
  );
}

function JobCard({ job }: { job: DataJobRead }) {
  return (
    <Card>
      <CardContent className="p-5">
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
      </CardContent>
    </Card>
  );
}

function IssueCard({ issue }: { issue: DataQualityIssueRead }) {
  return (
    <Card className="border-warning/30 bg-warning/5">
      <CardContent className="p-5">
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
      </CardContent>
    </Card>
  );
}

function DataSourceConfigPanel({
  catalog,
  providers,
  selections,
  selectedProviderCode,
  selectedDatasetCode,
  providerConfigForm,
  selectedProviderCodes,
  isSavingProvider,
  isSavingSelection,
  onProviderChange,
  onDatasetChange,
  onProviderConfigChange,
  onToggleSelection,
  onSaveProvider,
  onSaveSelection,
}: {
  catalog: DataProviderCatalogRead | null;
  providers: DataProviderWithHealthRead[];
  selections: DataSourceSelectionRead[];
  selectedProviderCode: string;
  selectedDatasetCode: string;
  providerConfigForm: ProviderConfigForm;
  selectedProviderCodes: string[];
  isSavingProvider: boolean;
  isSavingSelection: boolean;
  onProviderChange: (code: string) => void;
  onDatasetChange: (code: string) => void;
  onProviderConfigChange: (key: string, value: string) => void;
  onToggleSelection: (code: string, checked: boolean) => void;
  onSaveProvider: (event: FormEvent<HTMLFormElement>) => void;
  onSaveSelection: (event: FormEvent<HTMLFormElement>) => void;
}) {
  if (!catalog) {
    return null;
  }

  const selectedProvider =
    catalog.providers.find((provider) => provider.code === selectedProviderCode) ??
    catalog.providers[0];
  const selectedDataset =
    catalog.datasets.find((dataset) => dataset.code === selectedDatasetCode) ??
    catalog.datasets[0];
  const selectedProviderRecord = providers.find((provider) => provider.code === selectedProvider.code);
  const availableProviders = catalog.providers.filter((provider) =>
    provider.supported_datasets.includes(selectedDataset.code),
  );
  const currentSelections = selections
    .filter(
      (selection) =>
        selection.dataset === selectedDataset.code &&
        (selectedDataset.market === null || selection.market === selectedDataset.market) &&
        selection.is_enabled,
    )
    .sort((left, right) => left.priority - right.priority);
  const currentSourceText =
    currentSelections.length > 0
      ? currentSelections.map((selection) => selection.provider_name).join("、")
      : "尚未选择";

  return (
    <Card>
      <CardContent className="space-y-5 p-5">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-semibold text-foreground">数据源配置</h2>
          <p className="mt-1 max-w-3xl text-sm leading-6 text-muted-foreground">
            配置数据源连接字段，并为不同数据类型选择一个或多个来源，支持主用、备用和交叉校验。
          </p>
        </div>
        <StatusPill tone="neutral">{catalog.providers.length} 个候选源</StatusPill>
      </div>

      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {catalog.providers.map((provider) => (
          <article className="rounded-md border border-border bg-surface p-3" key={provider.code}>
            <div className="flex items-start justify-between gap-3">
              <div>
                <p className="text-sm font-semibold text-foreground">{provider.name}</p>
                <p className="mt-1 text-xs text-muted-foreground">
                  {provider.region} · {provider.auth_type}
                </p>
              </div>
              <StatusPill tone={provider.auth_type === "none" ? "neutral" : "degraded"}>
                {provider.auth_type === "none" ? "公开源" : "需配置"}
              </StatusPill>
            </div>
            <p className="mt-3 text-xs leading-5 text-muted-foreground">{provider.description}</p>
          </article>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-[1fr_1fr]">
        <form className="space-y-3 rounded-md border border-border bg-muted/20 p-4" onSubmit={(event) => void onSaveProvider(event)}>
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="flex flex-col gap-2">
              <Label>配置数据源</Label>
              <Select onValueChange={onProviderChange} value={selectedProvider.code}>
                <SelectTrigger aria-label="配置数据源">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {catalog.providers.map((provider) => (
                    <SelectItem key={provider.code} value={provider.code}>
                      {provider.name}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="rounded-md border border-border bg-muted/30 p-3 text-xs leading-5 text-muted-foreground">
              <p>状态：{selectedProviderRecord?.is_active ? "已启用" : "未注册或停用"}</p>
              <p>类型：{selectedProvider.provider_type}</p>
            </div>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            {selectedProvider.config_schema.map((field) => (
              <Label className="flex flex-col gap-2" key={field.key}>
                {selectedProvider.name} {field.label}
                <Input
                  onChange={(event) => onProviderConfigChange(field.key, event.target.value)}
                  placeholder={valueToInput(field.default)}
                  value={providerConfigForm[field.key] ?? ""}
                />
              </Label>
            ))}
          </div>
          {selectedProvider.notes ? (
            <p className="text-xs leading-5 text-muted-foreground">{selectedProvider.notes}</p>
          ) : null}
          <Button disabled={isSavingProvider} type="submit">
            {isSavingProvider ? "保存中..." : "保存数据源配置"}
          </Button>
        </form>

        <form className="space-y-3 rounded-md border border-border bg-muted/20 p-4" onSubmit={(event) => void onSaveSelection(event)}>
          <div className="flex flex-col gap-2">
            <Label>数据类型</Label>
            <Select onValueChange={onDatasetChange} value={selectedDataset.code}>
              <SelectTrigger aria-label="数据类型">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {catalog.datasets.map((dataset) => (
                  <SelectItem key={dataset.code} value={dataset.code}>
                    {dataset.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="rounded-md border border-border bg-muted/30 p-3 text-sm text-muted-foreground">
            当前来源：{currentSourceText}
          </div>
          <div className="grid gap-2 sm:grid-cols-2">
            {availableProviders.map((provider) => (
              <Label
                className="flex items-center gap-2 rounded-md border border-border bg-surface px-3 py-2 text-sm font-medium text-foreground"
                key={provider.code}
              >
                <Checkbox
                  checked={selectedProviderCodes.includes(provider.code)}
                  id={`data-source-${provider.code}`}
                  onCheckedChange={(checked) => onToggleSelection(provider.code, checked === true)}
                />
                {provider.name}
              </Label>
            ))}
          </div>
          <p className="text-xs leading-5 text-muted-foreground">{selectedDataset.description}</p>
          <Button disabled={isSavingSelection || selectedProviderCodes.length === 0} type="submit">
            {isSavingSelection ? "保存中..." : "保存数据源选择"}
          </Button>
        </form>
      </div>
      </CardContent>
    </Card>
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
    <Card>
      <CardContent className="space-y-4 p-5">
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
        <Label className="flex flex-col gap-2">
          初次同步证券代码
          <Input
            onChange={(event) => onChange({ symbols: event.target.value })}
            placeholder="600000.SH,000001.SZ"
            value={form.symbols}
          />
        </Label>
        <Label className="flex flex-col gap-2">
          初次同步开始日期
          <DatePicker
            aria-label="初次同步开始日期"
            onChange={(value) => onChange({ start: value })}
            value={form.start}
          />
        </Label>
        <Label className="flex flex-col gap-2">
          初次同步结束日期
          <DatePicker
            aria-label="初次同步结束日期"
            onChange={(value) => onChange({ end: value })}
            value={form.end}
          />
        </Label>
        <Button disabled={isRunning || !canRunBootstrap(form, bootstrap)} type="submit">
          {isRunning ? "同步中..." : "开始同步"}
        </Button>
      </form>
      <p className="text-xs text-muted-foreground">
        已完成 {completedCount} / {bootstrap?.steps.length ?? 6} 个步骤。
      </p>
      </CardContent>
    </Card>
  );
}

export function DataCenter({ accessToken, showIntro = true }: DataCenterProps) {
  const [providers, setProviders] = useState<DataProviderWithHealthRead[]>([]);
  const [jobs, setJobs] = useState<DataJobRead[]>([]);
  const [qualityIssues, setQualityIssues] = useState<DataQualityIssueRead[]>([]);
  const [bootstrap, setBootstrap] = useState<AshareBootstrapStatusRead | null>(null);
  const [providerCatalog, setProviderCatalog] = useState<DataProviderCatalogRead | null>(null);
  const [sourceSelections, setSourceSelections] = useState<DataSourceSelectionRead[]>([]);
  const [selectedProviderCode, setSelectedProviderCode] = useState("tushare");
  const [selectedDatasetCode, setSelectedDatasetCode] = useState("cn_a_daily_bars");
  const [providerConfigForm, setProviderConfigForm] = useState<ProviderConfigForm>({});
  const [selectedProviderCodes, setSelectedProviderCodes] = useState<string[]>([]);
  const [isSavingProvider, setIsSavingProvider] = useState(false);
  const [isSavingSelection, setIsSavingSelection] = useState(false);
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
        setProviderCatalog(snapshot.providerCatalog);
        setSourceSelections(snapshot.sourceSelections);
        const nextProviderCode = snapshot.providerCatalog.providers[0]?.code ?? "tushare";
        const nextDatasetCode = snapshot.providerCatalog.datasets[0]?.code ?? "cn_a_daily_bars";
        setSelectedProviderCode(nextProviderCode);
        setSelectedDatasetCode(nextDatasetCode);
        setProviderConfigForm(
          buildProviderConfigForm(snapshot.providerCatalog, snapshot.providers, nextProviderCode),
        );
        setSelectedProviderCodes(
          selectedCodesForDataset(snapshot.providerCatalog, snapshot.sourceSelections, nextDatasetCode),
        );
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

  function handleProviderChange(code: string) {
    setSelectedProviderCode(code);
    setProviderConfigForm(buildProviderConfigForm(providerCatalog, providers, code));
  }

  function handleDatasetChange(code: string) {
    setSelectedDatasetCode(code);
    setSelectedProviderCodes(selectedCodesForDataset(providerCatalog, sourceSelections, code));
  }

  function handleToggleSelection(code: string, checked: boolean) {
    setSelectedProviderCodes((current) => {
      if (checked) {
        return current.includes(code) ? current : [...current, code];
      }
      return current.filter((providerCode) => providerCode !== code);
    });
  }

  async function handleSaveProviderConfig(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken || !providerCatalog) {
      return;
    }

    const catalogProvider = providerCatalog.providers.find(
      (provider) => provider.code === selectedProviderCode,
    );
    if (!catalogProvider) {
      return;
    }

    setIsSavingProvider(true);
    setRunError(null);
    setRunMessage(null);
    try {
      const config = Object.fromEntries(
        catalogProvider.config_schema.map((field) => [
          field.key,
          inputToConfigValue(providerConfigForm[field.key] ?? "", field.field_type),
        ]),
      );
      const provider = await saveDataProviderConfig(accessToken, catalogProvider.code, {
        name: catalogProvider.name,
        provider_type: catalogProvider.provider_type,
        is_active: true,
        config,
      });
      setProviders((current) => {
        const others = current.filter((item) => item.code !== provider.code);
        return [...others, provider].sort((left, right) => left.code.localeCompare(right.code));
      });
      setRunMessage(`${provider.name} 配置已保存。`);
    } catch (error: unknown) {
      setRunError(error instanceof Error ? error.message : "数据源配置保存失败。");
    } finally {
      setIsSavingProvider(false);
    }
  }

  async function handleSaveSourceSelection(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken || !providerCatalog) {
      return;
    }

    const selectedDataset = providerCatalog.datasets.find(
      (dataset) => dataset.code === selectedDatasetCode,
    );
    if (!selectedDataset) {
      return;
    }

    setIsSavingSelection(true);
    setRunError(null);
    setRunMessage(null);
    try {
      const result = await saveDataSourceSelections(accessToken, {
        items: selectedProviderCodes.map((providerCode, index) => ({
          dataset: selectedDataset.code,
          market: selectedDataset.market,
          provider_code: providerCode,
          priority: index + 1,
          is_enabled: true,
          purpose: index === 0 ? "primary" : "fallback",
          config: {},
          notes: null,
        })),
      });
      setSourceSelections((current) => {
        const unrelated = current.filter(
          (selection) =>
            selection.dataset !== selectedDataset.code ||
            (selectedDataset.market !== null && selection.market !== selectedDataset.market),
        );
        return [...unrelated, ...result.items];
      });
      setRunMessage(`${selectedDataset.name} 数据源选择已保存。`);
    } catch (error: unknown) {
      setRunError(error instanceof Error ? error.message : "数据源选择保存失败。");
    } finally {
      setIsSavingSelection(false);
    }
  }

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
      <Card>
        <CardContent className="p-6 text-sm text-muted-foreground">
          请先登录后查看行情同步。
        </CardContent>
      </Card>
    );
  }

  return (
    <section className="space-y-6">
      {showIntro ? (
        <Card className="bg-card/90 shadow-panel">
          <CardContent className="p-6">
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
          </CardContent>
        </Card>
      ) : null}

      <BootstrapPanel
        bootstrap={bootstrap}
        form={bootstrapForm}
        isRunning={isRunningBootstrap}
        onChange={(patch) => setBootstrapForm((current) => ({ ...current, ...patch }))}
        onRun={handleRunBootstrap}
      />

      <DataSourceConfigPanel
        catalog={providerCatalog}
        providers={providers}
        providerConfigForm={providerConfigForm}
        selectedDatasetCode={selectedDatasetCode}
        selectedProviderCode={selectedProviderCode}
        selectedProviderCodes={selectedProviderCodes}
        selections={sourceSelections}
        isSavingProvider={isSavingProvider}
        isSavingSelection={isSavingSelection}
        onDatasetChange={handleDatasetChange}
        onProviderChange={handleProviderChange}
        onProviderConfigChange={(key, value) =>
          setProviderConfigForm((current) => ({ ...current, [key]: value }))
        }
        onSaveProvider={handleSaveProviderConfig}
        onSaveSelection={handleSaveSourceSelection}
        onToggleSelection={handleToggleSelection}
      />

      <Card>
        <CardContent className="p-4">
          <form
            className="grid gap-3 md:grid-cols-2 xl:grid-cols-[1.1fr_0.7fr_1.2fr_0.8fr_0.8fr_auto] xl:items-end"
            onSubmit={(event) => void handleRunDataJob(event)}
          >
            <div className="flex flex-col gap-2">
              <Label>同步内容</Label>
              <Select
                onValueChange={(value) =>
                  setManualSyncForm((current) => ({ ...current, dataset: value }))
                }
                value={manualSyncForm.dataset}
              >
                <SelectTrigger aria-label="同步内容">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {datasetOptions.map((option) => (
                    <SelectItem key={option.value} value={option.value}>
                      {option.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <Label className="flex flex-col gap-2">
              市场代码
              <Input
                onChange={(event) =>
                  setManualSyncForm((current) => ({ ...current, market: event.target.value }))
                }
                value={manualSyncForm.market}
              />
            </Label>
            <Label className="flex flex-col gap-2">
              证券代码
              <Input
                onChange={(event) =>
                  setManualSyncForm((current) => ({ ...current, symbols: event.target.value }))
                }
                placeholder="600000.SH,000001.SZ"
                value={manualSyncForm.symbols}
              />
            </Label>
            <Label className="flex flex-col gap-2">
              开始日期
              <DatePicker
                aria-label="开始日期"
                onChange={(value) =>
                  setManualSyncForm((current) => ({ ...current, start: value }))
                }
                value={manualSyncForm.start}
              />
            </Label>
            <Label className="flex flex-col gap-2">
              结束日期
              <DatePicker
                aria-label="结束日期"
                onChange={(value) =>
                  setManualSyncForm((current) => ({ ...current, end: value }))
                }
                value={manualSyncForm.end}
              />
            </Label>
            <Button
              disabled={isRunningJob || !canRunManualSync(manualSyncForm)}
              type="submit"
            >
              {isRunningJob ? "同步中..." : "立即同步"}
            </Button>
          </form>
        </CardContent>
      </Card>

      {runError ? (
        <Alert className="border-danger/25 text-danger">
          <AlertDescription>{runError}</AlertDescription>
        </Alert>
      ) : null}

      {runMessage ? (
        <Alert className="border-success/25 text-success">
          <AlertDescription>{runMessage}</AlertDescription>
        </Alert>
      ) : null}

      {state.status === "loading" ? (
        <Card>
          <CardContent className="p-5 text-sm text-muted-foreground">正在加载行情同步...</CardContent>
        </Card>
      ) : null}

      {state.status === "error" ? (
        <Alert className="border-danger/25 text-danger">
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      ) : null}

      <section className="space-y-4">
        <h2 className="text-lg font-semibold text-foreground">行情连接</h2>
        <div className="grid gap-4 lg:grid-cols-2">
          {providers.map((provider) => (
            <ProviderCard key={provider.id} provider={provider} />
          ))}
        </div>
        {state.status === "ready" && providers.length === 0 ? (
          <Card>
            <CardContent className="p-5 text-sm text-muted-foreground">
              尚未添加行情连接。
            </CardContent>
          </Card>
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
          <Card>
            <CardContent className="p-5 text-sm text-muted-foreground">暂无同步记录。</CardContent>
          </Card>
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
          <Card>
            <CardContent className="p-5 text-sm text-muted-foreground">
              暂无待处理的行情质量提醒。
            </CardContent>
          </Card>
        ) : null}
      </section>
    </section>
  );
}
