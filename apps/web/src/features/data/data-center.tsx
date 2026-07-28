"use client";

import { FormEvent, useEffect, useState } from "react";

import { PageIntroCard } from "@/components/layout/page-intro-card";
import { PageStack } from "@/components/layout/page-layout";
import { workflowDefinitions } from "@/components/layout/workflow-definitions";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Card, CardContent } from "@/components/ui/card";
import { LoadingState } from "@/components/ui/feedback-state";
import { useNotifications } from "@/components/ui/notification";
import { StatusPill } from "@/components/ui/status-pill";
import { LoginRequiredState } from "@/features/auth/login-required-state";
import {
  fetchAshareBootstrapStatus,
  fetchDataJobs,
  fetchDataOverview,
  fetchDataProviderCatalog,
  fetchDataProviders,
  fetchDataQualityIssues,
  fetchDataWorkspaceOverview,
  resolveDataQualityIssue,
  runAshareBootstrap,
  runDataJob,
  saveDataDimensionSourceSelections,
  saveDataProviderConfig,
  testAllDataProviderConnections,
  testDataProviderConnection,
} from "@/lib/api/data";
import type {
  AshareBootstrapStatusRead,
  DataJobRead,
  DataJobRunRequest,
  DataOverviewRead,
  DataProviderCatalogRead,
  DataProviderHealthRead,
  DataProviderWithHealthRead,
  DataQualityIssueRead,
} from "@/types/datahub";

import {
  buildProviderConfigForm,
  configurableProviderFields,
  defaultBootstrapForm,
  defaultManualSyncForm,
  defaultProviderCodeForDataset,
  datasetRequiresDateRange,
  inputToConfigValue,
  isExecuteNowSupported,
  isRawOnlyDataset,
  jobStatusText,
  parseSymbolList,
  syncExecutionModeForProvider,
  usesDataProductPipeline,
  type BootstrapForm,
  type ManualSyncForm,
  type ProviderConfigForm,
} from "./data-format";
import { DataBootstrapPanel } from "./data-bootstrap-panel";
import { DataItemPanel } from "./data-item-panel";
import { DataRunPanel } from "./data-run-panel";
import { DataSourcePanel } from "./data-source-panel";
import { DataWorkspaceFrame } from "./data-workspace-frame";

type LoadState =
  | { status: "idle"; error?: undefined }
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

export type DataHubWorkspace = "items" | "sources" | "runs";

const legacyWorkspaceDefinitions: Record<
  DataHubWorkspace,
  { label: string; description: string }
> = {
  items: {
    label: "数据项管理",
    description: "查看数据口径、可用状态、质量问题、来源和版本。",
  },
  sources: {
    label: "数据源管理",
    description: "配置数据源，核对覆盖能力、健康状态和主备关系。",
  },
  runs: {
    label: "同步与运行记录",
    description: "跟踪同步任务、失败原因、重试和写入结果。",
  },
};

type DataCenterProps = {
  accessToken: string | null;
  initialDatasetCode?: string | null;
  initialItemCode?: string | null;
  initialProviderCode?: string | null;
  showIntro?: boolean;
  workspace?: DataHubWorkspace;
};

async function fetchDataCenterSnapshot(
  accessToken: string,
  workspace: DataHubWorkspace,
) {
  try {
    const projection = await fetchDataWorkspaceOverview(accessToken, workspace);
    return {
      overview: projection.overview,
      providers: projection.providers,
      jobs: projection.jobs,
      qualityIssues: projection.quality_issues,
      bootstrap: projection.bootstrap,
      providerCatalog: projection.provider_catalog,
    };
  } catch {
    // 兼容尚未部署 workspace projection 的旧 API，升级完成后仍保持可恢复。
  }
  const [overview, providers, jobs, qualityIssues, bootstrap, providerCatalog] =
    await Promise.all([
      fetchDataOverview(accessToken),
      fetchDataProviders(accessToken),
      fetchDataJobs(accessToken, { limit: 20 }),
      fetchDataQualityIssues(accessToken, { statusFilter: "OPEN", limit: 20 }),
      fetchAshareBootstrapStatus(accessToken),
      fetchDataProviderCatalog(accessToken),
    ]);
  return { overview, providers, jobs, qualityIssues, bootstrap, providerCatalog };
}

function formatConnectionTestNotification(code: string, health: DataProviderHealthRead) {
  const detailParts = [health.failure_reason ?? health.message];
  if (health.latency_ms != null) {
    detailParts.push(`延迟 ${health.latency_ms} ms`);
  }

  const details = detailParts
    .filter((part): part is string => Boolean(part))
    .map((part) => `${part.replace(/[。.]$/, "")}。`)
    .join("");
  return `${code} 连接测试完成：${jobStatusText(health.status.toLowerCase())}。${details}`;
}

function formatProviderConfigSaveNotification(provider: DataProviderWithHealthRead) {
  if (!provider.health) {
    return `${provider.name} 配置已保存，请测试连接。`;
  }
  const action =
    provider.next_action ||
    provider.health.failure_reason ||
    provider.health.message ||
    "请查看探活证据后决定下一步处置。";
  return `${provider.name} 配置已保存，探活状态：${jobStatusText(provider.health.status.toLowerCase())}。${toSentence(action)}`;
}

function providerConfigSaveNotificationVariant(provider: DataProviderWithHealthRead) {
  const status = provider.health?.status.toUpperCase();
  return status && ["OK", "HEALTHY", "READY"].includes(status) ? "success" : "info";
}

function toSentence(value: string) {
  return `${value.trim().replace(/[。.]$/, "")}。`;
}

function buildManualSyncPayload(form: ManualSyncForm): DataJobRunRequest {
  const rawOnly = isRawOnlyDataset(form.dataset);
  const params: Record<string, unknown> = {};
  if (datasetRequiresDateRange(form.dataset) && form.start) {
    params.start = form.start;
  }
  if (datasetRequiresDateRange(form.dataset) && form.end) {
    params.end = form.end;
  }

  return {
    job_code: rawOnly ? `manual_${form.dataset}_raw_fetch` : `manual_${form.dataset}_sync`,
    provider_code: form.providerCode,
    dataset: form.dataset,
    market: form.market.trim() || "CN_A",
    symbols: parseSymbolList(form.symbols),
    job_type: rawOnly ? "raw_fetch" : "manual_sync",
    execute_now: rawOnly ? false : form.executionMode === "execute_now",
    params,
  };
}

function formatDataJobRunNotification(job: DataJobRead, queuedMessage: string, completedPrefix: string) {
  return job.status === "queued"
    ? queuedMessage
    : `${completedPrefix}：读取 ${job.records_fetched} 条，新增 ${job.records_inserted} 条，更新 ${job.records_updated} 条。`;
}

function buildManualSyncFormForDataset(
  dataset: DataOverviewRead["datasets"][number] | undefined,
  providerCatalog: DataProviderCatalogRead | null,
  current?: ManualSyncForm,
): ManualSyncForm {
  const datasetCode = dataset?.code ?? current?.dataset ?? defaultManualSyncForm.dataset;
  const providerCode =
    current?.providerCode || defaultProviderCodeForDataset(dataset, providerCatalog);
  const executionMode =
    current?.executionMode === "execute_now" && !isExecuteNowSupported(datasetCode, providerCode)
      ? "queued"
      : current?.executionMode ?? syncExecutionModeForProvider(datasetCode, providerCode);

  return {
    ...defaultManualSyncForm,
    ...current,
    dataset: datasetCode,
    providerCode,
    executionMode,
    market: current?.market ?? dataset?.market ?? defaultManualSyncForm.market,
  };
}

function buildManualSyncForms(
  overview: DataOverviewRead,
  providerCatalog: DataProviderCatalogRead | null,
  current: Record<string, ManualSyncForm> = {},
) {
  return Object.fromEntries(
    overview.datasets.map((dataset) => [
      dataset.code,
      buildManualSyncFormForDataset(dataset, providerCatalog, current[dataset.code]),
    ]),
  );
}

function buildManualSyncFormsWithDefaultProviders(
  overview: DataOverviewRead,
  providerCatalog: DataProviderCatalogRead | null,
  current: Record<string, ManualSyncForm> = {},
) {
  return Object.fromEntries(
    overview.datasets.map((dataset) => {
      const providerCode = defaultProviderCodeForDataset(dataset, providerCatalog);
      return [
        dataset.code,
        buildManualSyncFormForDataset(dataset, providerCatalog, {
          ...current[dataset.code],
          providerCode,
          executionMode: syncExecutionModeForProvider(dataset.code, providerCode),
        }),
      ];
    }),
  );
}

export function DataCenter({
  accessToken,
  initialDatasetCode = null,
  initialItemCode = null,
  initialProviderCode = null,
  showIntro = true,
  workspace = "items",
}: DataCenterProps) {
  const { notify } = useNotifications();
  const [overview, setOverview] = useState<DataOverviewRead | null>(null);
  const [providers, setProviders] = useState<DataProviderWithHealthRead[]>([]);
  const [jobs, setJobs] = useState<DataJobRead[]>([]);
  const [qualityIssues, setQualityIssues] = useState<DataQualityIssueRead[]>([]);
  const [bootstrap, setBootstrap] = useState<AshareBootstrapStatusRead | null>(null);
  const [providerCatalog, setProviderCatalog] = useState<DataProviderCatalogRead | null>(null);
  const [selectedProviderCode, setSelectedProviderCode] = useState("tushare");
  const [providerConfigForm, setProviderConfigForm] = useState<ProviderConfigForm>({});
  const [providerConfigErrors, setProviderConfigErrors] = useState<Record<string, string>>({});
  const [isSavingProvider, setIsSavingProvider] = useState(false);
  const [testingProviderCode, setTestingProviderCode] = useState<string | null>(null);
  const [isTestingAllProviders, setIsTestingAllProviders] = useState(false);
  const [retryingJobId, setRetryingJobId] = useState<string | null>(null);
  const [savingSourceDimensionCode, setSavingSourceDimensionCode] = useState<string | null>(null);
  const [resolvingQualityIssueId, setResolvingQualityIssueId] = useState<string | null>(null);
  const [bootstrapForm, setBootstrapForm] = useState<BootstrapForm>(defaultBootstrapForm);
  const [isRunningBootstrap, setIsRunningBootstrap] = useState(false);
  const [manualSyncForms, setManualSyncForms] = useState<Record<string, ManualSyncForm>>({});
  const [isRunningJob, setIsRunningJob] = useState(false);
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
        const snapshot = await fetchDataCenterSnapshot(accessToken, workspace);
        if (!mounted) {
          return;
        }
        setOverview(snapshot.overview);
        setProviders(snapshot.providers);
        setJobs(snapshot.jobs);
        setQualityIssues(snapshot.qualityIssues);
        setBootstrap(snapshot.bootstrap);
        setProviderCatalog(snapshot.providerCatalog);
        if (snapshot.providerCatalog) {
          const nextProviderCode =
            snapshot.providerCatalog.providers.find(
              (provider) => provider.code === initialProviderCode,
            )?.code ??
            snapshot.providerCatalog.providers.find(
              (provider) => provider.auth_type === "none",
            )?.code ??
            snapshot.providerCatalog.providers[0]?.code ??
            "";
          setSelectedProviderCode(nextProviderCode);
          setProviderConfigForm(
            buildProviderConfigForm(
              snapshot.providerCatalog,
              snapshot.providers,
              nextProviderCode,
            ),
          );
        }
        if (snapshot.overview) {
          setManualSyncForms(
            buildManualSyncForms(snapshot.overview, snapshot.providerCatalog),
          );
        }
        setState({ status: "ready" });
      } catch (error: unknown) {
        if (mounted) {
          setState({
            status: "error",
            error: error instanceof Error ? error.message : "数据加载失败。",
          });
        }
      }
    }

    void loadDataCenter();

    return () => {
      mounted = false;
    };
  }, [accessToken, initialProviderCode, workspace]);

  function handleProviderChange(code: string | null) {
    const nextCode = code ?? "";
    setSelectedProviderCode(nextCode);
    setProviderConfigForm(buildProviderConfigForm(providerCatalog, providers, nextCode));
    setProviderConfigErrors({});
  }

  async function handleSaveProviderConfig(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken || !providerCatalog) {
      return;
    }

    const catalogProvider = providerCatalog.providers.find((provider) => provider.code === selectedProviderCode);
    if (!catalogProvider) {
      return;
    }

    const providerRecord = providers.find((provider) => provider.code === catalogProvider.code);
    const missingField = configurableProviderFields(catalogProvider).find(
      (field) =>
        field.required &&
        !(providerConfigForm[field.key] ?? "").trim() &&
        !(field.secret && providerRecord?.configured_secret_keys.includes(field.key)),
    );
    if (missingField) {
      setProviderConfigErrors({
        [missingField.key]: `请填写 ${catalogProvider.name} ${missingField.label}。`,
      });
      notify({ message: "请先补全必填配置。", variant: "error" });
      return;
    }

    setIsSavingProvider(true);
    try {
      const config = Object.fromEntries(
        configurableProviderFields(catalogProvider).map((field) => [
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
      setProviderConfigErrors({});
      setProviders((current) => {
        const others = current.filter((item) => item.code !== provider.code);
        return [...others, provider].sort((left, right) => left.code.localeCompare(right.code));
      });
      setProviderConfigForm(buildProviderConfigForm(providerCatalog, [provider], provider.code));
      notify({
        message: formatProviderConfigSaveNotification(provider),
        variant: providerConfigSaveNotificationVariant(provider),
      });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "连接配置保存失败。",
        variant: "error",
      });
    } finally {
      setIsSavingProvider(false);
    }
  }

  async function handleTestProviderConnection(code: string) {
    if (!accessToken) {
      return;
    }

    setTestingProviderCode(code);
    try {
      const health = await testDataProviderConnection(accessToken, code);
      const nextProviders = await fetchDataProviders(accessToken);
      setProviders(nextProviders);
      notify({ message: formatConnectionTestNotification(code, health), variant: "success" });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "连接测试失败。",
        variant: "error",
      });
    } finally {
      setTestingProviderCode(null);
    }
  }

  async function handleTestAllProviderConnections() {
    if (!accessToken) {
      return;
    }

    setIsTestingAllProviders(true);
    try {
      const healthChecks = await testAllDataProviderConnections(accessToken);
      const nextProviders = await fetchDataProviders(accessToken);
      setProviders(nextProviders);
      const okCount = healthChecks.filter((health) => health.status.toUpperCase() === "OK").length;
      notify({
        message: `全部数据源检查完成：${okCount} 个可用，${healthChecks.length - okCount} 个需处理。`,
        variant: "success",
      });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "批量连接测试失败。",
        variant: "error",
      });
    } finally {
      setIsTestingAllProviders(false);
    }
  }

  async function handleSelectDimensionSource(dimensionCode: string, providerCode: string) {
    if (!accessToken || !overview) {
      return;
    }

    const selectedDimension = overview.dimensions
      .flatMap((category) => category.items)
      .find((dimension) => dimension.code === dimensionCode);
    if (!selectedDimension) {
      return;
    }

    setSavingSourceDimensionCode(dimensionCode);
    try {
      await saveDataDimensionSourceSelections(accessToken, selectedDimension.code, {
        provider_codes: [providerCode],
      });
      const nextOverview = await fetchDataOverview(accessToken);
      setOverview(nextOverview);
      setManualSyncForms((current) =>
        buildManualSyncFormsWithDefaultProviders(nextOverview, providerCatalog, current),
      );
      notify({ message: `${selectedDimension.name} 数据源选择已保存。`, variant: "success" });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "数据源选择保存失败。",
        variant: "error",
      });
    } finally {
      setSavingSourceDimensionCode(null);
    }
  }

  function handleManualSyncChange(datasetCode: string, patch: Partial<ManualSyncForm>) {
    setManualSyncForms((current) => {
      const dataset = overview?.datasets.find((item) => item.code === datasetCode);
      const currentForm = current[datasetCode] ?? buildManualSyncFormForDataset(dataset, providerCatalog);
      const fallbackProviderCode = defaultProviderCodeForDataset(dataset, providerCatalog);
      const providerCode =
        patch.providerCode ??
        (currentForm.providerCode || fallbackProviderCode);
      const providerChanged = patch.providerCode !== undefined || (!currentForm.providerCode && providerCode);
      const requestedExecutionMode =
        patch.executionMode ??
        (providerChanged
          ? syncExecutionModeForProvider(datasetCode, providerCode)
          : currentForm.executionMode);
      const executionMode =
        requestedExecutionMode === "execute_now" &&
        !isExecuteNowSupported(datasetCode, providerCode)
          ? "queued"
          : requestedExecutionMode;

      return {
        ...current,
        [datasetCode]: {
          ...currentForm,
          ...patch,
          dataset: datasetCode,
          providerCode,
          executionMode,
          market: patch.market ?? currentForm.market ?? dataset?.market ?? defaultManualSyncForm.market,
        },
      };
    });
  }

  async function handleRunDataJob(event: FormEvent<HTMLFormElement>, datasetCode: string) {
    event.preventDefault();
    if (!accessToken) {
      return;
    }

    setIsRunningJob(true);
    try {
      const dataset = overview?.datasets.find((item) => item.code === datasetCode);
      const form =
        manualSyncForms[datasetCode] ?? buildManualSyncFormForDataset(dataset, providerCatalog);
      const providerCode =
        form.providerCode || defaultProviderCodeForDataset(dataset, providerCatalog);
      const executionMode =
        form.executionMode === "execute_now" &&
        !isExecuteNowSupported(form.dataset, providerCode)
          ? "queued"
          : form.executionMode;
      const payload = buildManualSyncPayload({ ...form, providerCode, executionMode });
      const job = await runDataJob(accessToken, payload);
      const [nextOverview, nextJobs, nextQualityIssues] = await Promise.all([
        fetchDataOverview(accessToken),
        fetchDataJobs(accessToken, { limit: 20 }),
        fetchDataQualityIssues(accessToken, { statusFilter: "OPEN", limit: 20 }),
      ]);
      setOverview(nextOverview);
      setJobs(nextJobs);
      setQualityIssues(nextQualityIssues);
      setManualSyncForms((current) => buildManualSyncForms(nextOverview, providerCatalog, current));
      notify({
        message: payload.job_type === "raw_fetch"
          ? "原始抓取任务已排队：等待 worker 执行。"
          : usesDataProductPipeline(payload.dataset)
          ? "数据产品 Pipeline 已提交：可在运行记录或数据产品工作区跟踪。"
          : !payload.execute_now
          ? "同步任务已排队：等待 worker 执行。"
          : formatDataJobRunNotification(
              job,
              "同步任务已排队：等待 worker 执行。",
              "同步任务完成",
            ),
        variant: "success",
      });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "同步任务执行失败。",
        variant: "error",
      });
    } finally {
      setIsRunningJob(false);
    }
  }

  async function handleRetryDataJob(job: DataJobRead) {
    if (!accessToken) {
      return;
    }

    setRetryingJobId(job.id);
    try {
      const payload: DataJobRunRequest = {
        job_code: `retry_${job.job_code}`,
        provider_code: job.provider_code,
        dataset: job.dataset,
        market: job.market,
        symbols: job.symbols,
        job_type: job.job_type,
        execute_now: isExecuteNowSupported(job.dataset, job.provider_code),
        params: job.params,
      };
      const retriedJob = await runDataJob(accessToken, payload);
      const [nextOverview, nextJobs, nextQualityIssues] = await Promise.all([
        fetchDataOverview(accessToken),
        fetchDataJobs(accessToken, { limit: 20 }),
        fetchDataQualityIssues(accessToken, { statusFilter: "OPEN", limit: 20 }),
      ]);
      setOverview(nextOverview);
      setJobs(nextJobs);
      setQualityIssues(nextQualityIssues);
      setManualSyncForms((current) => buildManualSyncForms(nextOverview, providerCatalog, current));
      notify({
        message: usesDataProductPipeline(job.dataset)
          ? "失败任务已重新提交为数据产品 Pipeline，可在运行记录中继续跟踪。"
          : formatDataJobRunNotification(
              retriedJob,
              "失败任务已重新提交：等待 worker 执行。",
              "失败任务重试完成",
            ),
        variant: "success",
      });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "失败任务重试失败。",
        variant: "error",
      });
    } finally {
      setRetryingJobId(null);
    }
  }

  async function handleResolveQualityIssue(issueId: string) {
    if (!accessToken) {
      return;
    }

    setResolvingQualityIssueId(issueId);
    try {
      await resolveDataQualityIssue(accessToken, issueId);
      const [nextOverview, nextQualityIssues] = await Promise.all([
        fetchDataOverview(accessToken),
        fetchDataQualityIssues(accessToken, { statusFilter: "OPEN", limit: 20 }),
      ]);
      setOverview(nextOverview);
      setQualityIssues(nextQualityIssues);
      setManualSyncForms((current) => buildManualSyncForms(nextOverview, providerCatalog, current));
      notify({ message: "质量问题已标记为处理完成。", variant: "success" });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "质量问题处理失败。",
        variant: "error",
      });
    } finally {
      setResolvingQualityIssueId(null);
    }
  }

  async function handleRunBootstrap(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!accessToken) {
      return;
    }

    setIsRunningBootstrap(true);
    try {
      const result = await runAshareBootstrap(accessToken, {
        symbols: parseSymbolList(bootstrapForm.symbols),
        start: bootstrapForm.start,
        end: bootstrapForm.end,
      });
      const [nextOverview, nextBootstrap, nextJobs, nextQualityIssues] = await Promise.all([
        fetchDataOverview(accessToken),
        fetchAshareBootstrapStatus(accessToken),
        fetchDataJobs(accessToken, { limit: 20 }),
        fetchDataQualityIssues(accessToken, { statusFilter: "OPEN", limit: 20 }),
      ]);
      setOverview(nextOverview);
      setBootstrap(nextBootstrap);
      setJobs(nextJobs);
      setQualityIssues(nextQualityIssues);
      setManualSyncForms((current) => buildManualSyncForms(nextOverview, providerCatalog, current));
      const completed = result.steps.filter((step) => step.status === "completed").length;
      notify({
        message: `数据初始化完成：${completed} / ${result.steps.length} 个步骤完成。`,
        variant: "success",
      });
    } catch (error: unknown) {
      notify({
        message: error instanceof Error ? error.message : "数据初始化失败。",
        variant: "error",
      });
    } finally {
      setIsRunningBootstrap(false);
    }
  }

  if (!accessToken) {
    return (
      <Card>
        <CardContent className="p-6">
          <LoginRequiredState>请先登录后查看数据。</LoginRequiredState>
        </CardContent>
      </Card>
    );
  }

  const isReady = state.status === "ready";
  const activeWorkspace = workspace;

  return (
    <PageStack>
      {showIntro ? (
        <PageIntroCard
          actionItems={[
            { href: "/data/items", label: "配置数据项" },
            { href: "/data/runs", label: "查看同步任务" },
            { href: "/data/sources", label: "检查数据源" },
          ]}
          actionsLabel="数据快捷入口"
          aside={(
            <>
              <p className="font-medium text-foreground">待处理质量问题</p>
              <p className="mt-1 text-xl font-semibold text-foreground">{qualityIssues.length}</p>
            </>
          )}
          description={workflowDefinitions.data.description}
          title={workflowDefinitions.data.title}
        />
      ) : null}

      {activeWorkspace === "items" ? (
        <DataWorkspaceFrame
          badge={
            overview ? (
              <StatusPill tone="neutral">
                {overview.summary.data_dimension_count} 个数据项
              </StatusPill>
            ) : null
          }
          description={legacyWorkspaceDefinitions[activeWorkspace].description}
          title={legacyWorkspaceDefinitions[activeWorkspace].label}
        >
          <DataBootstrapPanel
            bootstrap={bootstrap}
            bootstrapForm={bootstrapForm}
            isRunningBootstrap={isRunningBootstrap}
            onBootstrapChange={(patch) => setBootstrapForm((current) => ({ ...current, ...patch }))}
            onRunBootstrap={handleRunBootstrap}
          />
          <DataItemPanel
            accessToken={accessToken}
            initialDatasetCode={initialDatasetCode}
            initialItemCode={initialItemCode}
            overview={overview}
            providerCatalog={providerCatalog}
            providers={providers}
            qualityIssues={qualityIssues}
            manualSyncForms={manualSyncForms}
            isRunningJob={isRunningJob}
            resolvingQualityIssueId={resolvingQualityIssueId}
            savingSourceDimensionCode={savingSourceDimensionCode}
            onSourceChange={handleSelectDimensionSource}
            onManualSyncChange={handleManualSyncChange}
            onRunDataJob={handleRunDataJob}
            onResolveQualityIssue={handleResolveQualityIssue}
          />
        </DataWorkspaceFrame>
      ) : null}

      {activeWorkspace === "sources" ? (
        <DataWorkspaceFrame
          description={legacyWorkspaceDefinitions[activeWorkspace].description}
          title={legacyWorkspaceDefinitions[activeWorkspace].label}
        >
          <DataSourcePanel
            accessToken={accessToken}
            catalog={providerCatalog}
            providers={providers}
            providerConfigForm={providerConfigForm}
            providerConfigErrors={providerConfigErrors}
            selectedProviderCode={selectedProviderCode}
            isSavingProvider={isSavingProvider}
            isTestingAllProviders={isTestingAllProviders}
            testingProviderCode={testingProviderCode}
            onProviderChange={handleProviderChange}
            onProviderConfigChange={(key, value) =>
              {
                setProviderConfigForm((current) => ({ ...current, [key]: value }));
                setProviderConfigErrors((current) => {
                  if (!current[key]) {
                    return current;
                  }
                  const next = { ...current };
                  delete next[key];
                  return next;
                });
              }
            }
            onSaveProvider={handleSaveProviderConfig}
            onTestAllProviders={handleTestAllProviderConnections}
            onTestProvider={handleTestProviderConnection}
          />
        </DataWorkspaceFrame>
      ) : null}

      {activeWorkspace === "runs" ? (
        <DataWorkspaceFrame
          badge={<StatusPill tone="neutral">{jobs.length} 条任务记录</StatusPill>}
          description={legacyWorkspaceDefinitions[activeWorkspace].description}
          title={legacyWorkspaceDefinitions[activeWorkspace].label}
        >
          <DataRunPanel
            accessToken={accessToken}
            jobs={jobs}
            isReady={isReady}
            onRetryJob={handleRetryDataJob}
            retryingJobId={retryingJobId}
          />
        </DataWorkspaceFrame>
      ) : null}

      {state.status === "loading" ? (
        <LoadingState>正在加载数据...</LoadingState>
      ) : null}

      {state.status === "error" ? (
        <Alert className="border-danger/25 text-danger">
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      ) : null}

    </PageStack>
  );
}
