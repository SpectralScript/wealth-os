"use client";

import { FormEvent, useEffect, useState } from "react";

import { Alert, AlertDescription } from "@/components/ui/alert";
import { Card, CardContent } from "@/components/ui/card";
import { StatusPill } from "@/components/ui/status-pill";
import {
  fetchAshareBootstrapStatus,
  fetchDataJobs,
  fetchDataOverview,
  fetchDataProviderCatalog,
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
  DataOverviewRead,
  DataProviderCatalogRead,
  DataProviderWithHealthRead,
  DataQualityIssueRead,
  DataSourceSelectionRead,
} from "@/types/datahub";

import {
  buildProviderConfigForm,
  defaultBootstrapForm,
  defaultManualSyncForm,
  inputToConfigValue,
  parseSymbolList,
  selectedCodesForDataset,
  type BootstrapForm,
  type ManualSyncForm,
  type ProviderConfigForm,
} from "./data-format";
import { DataHealthPanel } from "./data-health-panel";
import { DataJobPanel } from "./data-job-panel";
import { DataOverviewPanel } from "./data-overview-panel";
import { DataQualityPanel } from "./data-quality-panel";
import { DataSourcePanel } from "./data-source-panel";
import { DataSyncPanel } from "./data-sync-panel";
import { DataWorkspaceFrame } from "./data-workspace-frame";

type LoadState =
  | { status: "idle"; error?: undefined }
  | { status: "loading"; error?: undefined }
  | { status: "ready"; error?: undefined }
  | { status: "error"; error: string };

export type DataHubWorkspace = "overview" | "sources" | "sync" | "quality";

type DataCenterProps = {
  accessToken: string | null;
  showIntro?: boolean;
  workspace?: DataHubWorkspace;
};

async function fetchDataCenterSnapshot(accessToken: string) {
  const [overview, providers, jobs, qualityIssues, bootstrap, providerCatalog, sourceSelections] =
    await Promise.all([
      fetchDataOverview(accessToken),
      fetchDataProviders(accessToken),
      fetchDataJobs(accessToken, { limit: 20 }),
      fetchDataQualityIssues(accessToken, { statusFilter: "OPEN", limit: 20 }),
      fetchAshareBootstrapStatus(accessToken),
      fetchDataProviderCatalog(accessToken),
      fetchDataSourceSelections(accessToken),
    ]);
  return { overview, providers, jobs, qualityIssues, bootstrap, providerCatalog, sourceSelections };
}

function buildManualSyncPayload(
  form: ManualSyncForm,
  selectedProviderCodes: string[],
): DataJobRunRequest {
  const params: Record<string, unknown> = {};
  if (form.start) {
    params.start = form.start;
  }
  if (form.end) {
    params.end = form.end;
  }

  return {
    job_code: `manual_${form.dataset}_sync`,
    provider_code: selectedProviderCodes[0] ?? "tushare",
    dataset: form.dataset,
    market: form.market.trim() || "CN_A",
    symbols: parseSymbolList(form.symbols),
    job_type: "manual_sync",
    execute_now: true,
    params,
  };
}

export function DataCenter({
  accessToken,
  showIntro = true,
  workspace = "overview",
}: DataCenterProps) {
  const [overview, setOverview] = useState<DataOverviewRead | null>(null);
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
        setOverview(snapshot.overview);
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
            error: error instanceof Error ? error.message : "DataHub 数据加载失败。",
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
    setManualSyncForm((current) => ({ ...current, dataset: code }));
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
      setRunMessage(`${provider.name} 连接配置已保存。`);
    } catch (error: unknown) {
      setRunError(error instanceof Error ? error.message : "连接配置保存失败。");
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
      setRunMessage(`${selectedDataset.name} 来源策略已保存。`);
    } catch (error: unknown) {
      setRunError(error instanceof Error ? error.message : "来源策略保存失败。");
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
      const job = await runDataJob(
        accessToken,
        buildManualSyncPayload(manualSyncForm, selectedProviderCodes),
      );
      const [nextOverview, nextJobs, nextQualityIssues] = await Promise.all([
        fetchDataOverview(accessToken),
        fetchDataJobs(accessToken, { limit: 20 }),
        fetchDataQualityIssues(accessToken, { statusFilter: "OPEN", limit: 20 }),
      ]);
      setOverview(nextOverview);
      setJobs(nextJobs);
      setQualityIssues(nextQualityIssues);
      setRunMessage(
        `同步任务完成：读取 ${job.records_fetched} 条，新增 ${job.records_inserted} 条，更新 ${job.records_updated} 条。`,
      );
    } catch (error: unknown) {
      setRunError(error instanceof Error ? error.message : "同步任务执行失败。");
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
      const completed = result.steps.filter((step) => step.status === "completed").length;
      setRunMessage(`数据初始化完成：${completed} / ${result.steps.length} 个步骤完成。`);
    } catch (error: unknown) {
      setRunError(error instanceof Error ? error.message : "数据初始化失败。");
    } finally {
      setIsRunningBootstrap(false);
    }
  }

  if (!accessToken) {
    return (
      <Card>
        <CardContent className="p-6 text-sm text-muted-foreground">
          请先登录后查看 DataHub 数据控制面。
        </CardContent>
      </Card>
    );
  }

  const isReady = state.status === "ready";

  return (
    <section className="flex flex-col gap-6">
      {showIntro ? (
        <Card className="bg-card/90 shadow-panel">
          <CardContent className="p-6">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <StatusPill tone="degraded">数据治理</StatusPill>
                <h1 className="mt-4 text-3xl font-semibold text-foreground">DataHub 数据控制面</h1>
                <p className="mt-3 max-w-3xl text-sm leading-6 text-muted-foreground">
                  统一管理数据源、同步任务、质量问题和数据集可用状态，确保研究、交易和复盘使用一致数据。
                </p>
              </div>
              <div className="text-right text-sm text-muted-foreground">
                <p className="font-medium text-foreground">待处理质量问题</p>
                <p className="mt-1 text-2xl font-semibold text-foreground">{qualityIssues.length}</p>
              </div>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {workspace === "overview" ? (
        <DataWorkspaceFrame
          badge={
            overview ? (
              <StatusPill tone={overview.summary.degraded_dataset_count > 0 ? "degraded" : "ok"}>
                {overview.summary.degraded_dataset_count} 个数据集处于降级状态
              </StatusPill>
            ) : null
          }
          description="按数据集统一呈现来源策略、同步结果、质量状态和服务可用性。"
          title="数据概览"
        >
          <DataOverviewPanel overview={overview} />
        </DataWorkspaceFrame>
      ) : null}

      {workspace === "sources" ? (
        <DataWorkspaceFrame
          badge={
            providerCatalog ? (
              <StatusPill tone="neutral">{providerCatalog.providers.length} 个候选数据源</StatusPill>
            ) : null
          }
          description="统一维护数据源连接、来源策略和可用性状态。"
          title="数据源管理"
        >
          <DataSourcePanel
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
          <DataHealthPanel providers={providers} isReady={isReady} />
        </DataWorkspaceFrame>
      ) : null}

      {workspace === "sync" ? (
        <DataWorkspaceFrame
          badge={<StatusPill tone={jobs.length > 0 ? "ok" : "neutral"}>{jobs.length} 条任务记录</StatusPill>}
          description="统一执行数据初始化、按需同步，并查看最近任务执行结果。"
          title="数据同步"
        >
          <DataSyncPanel
            bootstrap={bootstrap}
            bootstrapForm={bootstrapForm}
            isRunningBootstrap={isRunningBootstrap}
            isRunningJob={isRunningJob}
            manualSyncForm={manualSyncForm}
            onBootstrapChange={(patch) => setBootstrapForm((current) => ({ ...current, ...patch }))}
            onManualSyncChange={(patch) => setManualSyncForm((current) => ({ ...current, ...patch }))}
            onRunBootstrap={handleRunBootstrap}
            onRunDataJob={handleRunDataJob}
          />
          <DataJobPanel jobs={jobs} isReady={isReady} />
        </DataWorkspaceFrame>
      ) : null}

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
        <div className="rounded-md border border-border bg-muted/20 p-4 text-sm text-muted-foreground">
          正在加载 DataHub 数据...
        </div>
      ) : null}

      {state.status === "error" ? (
        <Alert className="border-danger/25 text-danger">
          <AlertDescription>{state.error}</AlertDescription>
        </Alert>
      ) : null}

      {workspace === "quality" ? (
        <DataWorkspaceFrame
          badge={
            <StatusPill tone={qualityIssues.length > 0 ? "degraded" : "ok"}>
              {qualityIssues.length} 个待处理问题
            </StatusPill>
          }
          description="统一跟踪数据完整性、时效性和一致性问题。"
          title="质量监控"
        >
          <DataQualityPanel qualityIssues={qualityIssues} isReady={isReady} />
        </DataWorkspaceFrame>
      ) : null}
    </section>
  );
}
